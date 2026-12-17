"""Master Loop con stato atomico, pausa gaming e lock inter-processo."""
from __future__ import annotations

import json
import logging
import os
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Event

from cognitive_core.cognitive_loop import run_cycle

LOG = logging.getLogger("ai_lab.master_loop")
ROOT = Path(__file__).resolve().parent.parent
PROFILE = os.getenv("AI_LAB_PROFILE", "production").strip().lower()
if PROFILE not in {"production", "staging"}:
    raise ValueError("AI_LAB_PROFILE non valido")
STATE_DIR = Path(os.getenv("AI_LAB_STATE_DIR", str(ROOT / "data" if PROFILE == "production" else ROOT / "data" / PROFILE))).resolve()
GAMING_FILE = STATE_DIR / "gaming_status.json"
STATE_FILE = Path(os.getenv("AI_LAB_MASTER_STATE_FILE", str(STATE_DIR / "master_loop_state.json"))).resolve()
LOOP_STATUS_FILE = Path(os.getenv("AI_LAB_LOOP_STATUS_FILE", str(STATE_DIR / "loop_status.json"))).resolve()
CYCLE_INTERVAL = max(1, int(os.getenv("AI_LAB_CYCLE_INTERVAL", "300")))
GAMING_POLL = max(1, int(os.getenv("AI_LAB_GAMING_POLL", "10")))


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def single_loop_lock():
    """Lock del profilo: tutti i processi devono usare lo stesso STATE_DIR."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = STATE_DIR / "master_loop.lock"
    with lock_path.open("a+b") as lock_file:
        lock_file.seek(0, 2)
        if lock_file.tell() == 0:
            lock_file.write(b"0")
            lock_file.flush()
        lock_file.seek(0)
        acquired = False
        try:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except (OSError, IOError):
                LOG.warning("MasterLoop già posseduto da un altro processo (%s)", lock_path)
            yield acquired
        finally:
            if acquired:
                lock_file.seek(0)
                if os.name == "nt":
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


class MasterLoop:
    def __init__(self, interval=None):
        self.cycle = 0
        self.status = "starting"
        self.interval = max(1, int(CYCLE_INTERVAL if interval is None else interval))
        self.stop_event = Event()

    def stop(self):
        self.stop_event.set()

    def save_state(self, message=""):
        atomic_json(STATE_FILE, {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "profile": PROFILE, "pid": os.getpid(), "cycle": self.cycle,
            "status": self.status, "message": message,
        })

    def _gaming(self) -> dict:
        try:
            data = json.loads(GAMING_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def run(self, max_cycles=None):
        completed = 0
        with single_loop_lock() as owned:
            if not owned:
                self.status = "lock_held"
                return
            self.save_state("MasterLoop avviato")
            while not self.stop_event.is_set() and (max_cycles is None or completed < max_cycles):
                gaming = self._gaming()
                if gaming.get("active"):
                    self.status = "gaming_pause"
                    self.save_state(f"Gioco rilevato: {gaming.get('process') or 'manuale'}")
                    # Rivaluta frequentemente: non aspettare 30 minuti dopo la chiusura del gioco.
                    self.stop_event.wait(GAMING_POLL)
                    continue
                self.cycle += 1
                self.status = "running"
                self.save_state()
                try:
                    result = run_cycle()
                    atomic_json(LOOP_STATUS_FILE, {
                        "status": "online", "profile": PROFILE,
                        "cycle": self.cycle,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "result": result,
                    })
                    self.status = "completed"
                    self.save_state(json.dumps(result, ensure_ascii=False, default=str))
                except Exception as exc:
                    self.status = "error"
                    self.save_state(f"{type(exc).__name__}: {exc}")
                    LOG.error("Errore nel ciclo cognitivo: %s\n%s", exc, traceback.format_exc())
                completed += 1
                if max_cycles is not None and completed >= max_cycles:
                    break
                self.stop_event.wait(self.interval)
            if self.stop_event.is_set():
                self.status = "stopped"
                self.save_state("stop requested")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    MasterLoop().run()
