"""AI-LAB single launcher with isolated production and staging profiles.

Defaults:
  production -> 127.0.0.1:8000
  staging    -> 127.0.0.1:8001

The profile is selected with ``AI_LAB_PROFILE``. State, locks and logs are
profile-specific, so a staging verification cannot stop or overwrite production.
"""
from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from urllib.error import URLError
from urllib.request import Request, urlopen

try:
    import psutil
except ImportError:  # optional; launcher remains usable without it
    psutil = None

ROOT = Path(__file__).resolve().parent
PROFILE = os.getenv("AI_LAB_PROFILE", "production").strip().lower()
if PROFILE not in {"production", "staging"}:
    raise ValueError("AI_LAB_PROFILE deve essere 'production' o 'staging'")

DEFAULT_PORT = 8000 if PROFILE == "production" else 8001
DEFAULT_STATE = ROOT / "data" if PROFILE == "production" else ROOT / "data" / PROFILE
DEFAULT_LOG = ROOT / "logs" / PROFILE
STATE_DIR = Path(os.getenv("AI_LAB_STATE_DIR", str(DEFAULT_STATE))).resolve()
LOG_DIR = Path(os.getenv("AI_LAB_LOG_DIR", str(DEFAULT_LOG))).resolve()
PID_FILE = STATE_DIR / "launcher.pid"
LOCK_FILE = STATE_DIR / "launcher.lock"
GAMING_FILE = STATE_DIR / "gaming_status.json"
_lock_fd = None

API_HOST = os.getenv("AI_LAB_HOST", "127.0.0.1")
API_PORT = int(os.getenv("AI_LAB_PORT", str(DEFAULT_PORT)))
DASHBOARD_HOST = os.getenv("AI_LAB_DASHBOARD_HOST", "127.0.0.1")
DASHBOARD_PORT = int(os.getenv("AI_LAB_DASHBOARD_PORT", "8780" if PROFILE == "production" else "8781"))
ASGI_APP = os.getenv("AI_LAB_ASGI_APP", "server.app:app")
POLL_INTERVAL = max(2, int(os.getenv("AI_LAB_LAUNCHER_POLL", "10")))
GAMING_MODE = os.getenv("AI_LAB_GAMING_MODE", "auto").lower()
GAME_NAMES = {name.strip().lower() for name in os.getenv(
    "AI_LAB_GAME_PROCESS_NAMES", "cs2.exe,valorant.exe,eldenring.exe"
).split(",") if name.strip()}
OPEN_BROWSER = os.getenv("AI_LAB_OPEN_BROWSER", "1") not in {"0", "false", "no"}

_children: dict[str, subprocess.Popen] = {}
_stop = threading.Event()
_logger: logging.Logger | None = None


def logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    value = logging.getLogger(f"ai_lab_launcher.{PROFILE}")
    value.setLevel(logging.INFO)
    value.propagate = False
    handler = RotatingFileHandler(LOG_DIR / "launcher.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    value.addHandler(handler)
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    value.addHandler(console)
    _logger = value
    return value


def endpoint_online(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def api_json(path: str) -> dict:
    try:
        request = Request(f"http://{API_HOST}:{API_PORT}{path}", headers={"Cache-Control": "no-cache"})
        with urlopen(request, timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
            return data if isinstance(data, dict) else {"value": data}
    except (OSError, URLError, ValueError) as exc:
        return {"status": "offline", "error": str(exc)}


def wait_until_online(host: str, port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not _stop.is_set():
        if endpoint_online(host, port):
            return True
        time.sleep(0.2)
    return endpoint_online(host, port)


def running_game() -> tuple[bool, str | None]:
    if GAMING_MODE == "off":
        return False, None
    if GAMING_MODE == "on":
        return True, "forced"
    if psutil is None:
        return False, None
    try:
        for process in psutil.process_iter(["name"]):
            name = (process.info.get("name") or "").lower()
            if name in GAME_NAMES:
                return True, name
    except (psutil.Error, OSError):
        pass
    return False, None


def write_gaming_state(active: bool, process_name: str | None) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"active": active, "mode": GAMING_MODE, "process": process_name,
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "policy": "pause_cognitive_cycle" if active else "normal_cognitive_cycle"}
    tmp = GAMING_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(GAMING_FILE)


def child_command(name: str) -> list[str]:
    if name == "server":
        return [sys.executable, "-m", "uvicorn", ASGI_APP, "--host", API_HOST, "--port", str(API_PORT)]
    if name == "dashboard":
        dashboard = ROOT / "dashboard.py"
        if not dashboard.exists():
            raise FileNotFoundError(f"dashboard non trovato: {dashboard}")
        return [sys.executable, str(dashboard)]
    raise ValueError(name)


def start_child(name: str, host: str, port: int) -> None:
    if endpoint_online(host, port):
        logger().info("%s già attivo su %s:%s; non avvio un duplicato", name, host, port)
        return
    env = os.environ.copy()
    env.update({"PYTHONUNBUFFERED": "1", "AI_LAB_LAUNCHED_BY": "launcher", "AI_LAB_PROFILE": PROFILE,
                "AI_LAB_STATE_DIR": str(STATE_DIR), "AI_LAB_LOG_DIR": str(LOG_DIR),
                  "AI_LAB_DATA_DIR": str(STATE_DIR),
                  "AI_LAB_MASTER_LOOP_ENABLED": "0"})
    kwargs = {"cwd": str(ROOT), "env": env, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
              "text": True, "bufsize": 1}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(child_command(name), **kwargs)
    _children[name] = process
    logger().info("%s avviato pid=%s profile=%s", name, process.pid, PROFILE)

    def forward_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            logger().info("[%s] %s", name, line.rstrip())
        code = process.poll()
        if code not in (None, 0) and not _stop.is_set():
            logger().error("%s terminato inaspettatamente con codice %s", name, code)

    threading.Thread(target=forward_output, name=f"log-{PROFILE}-{name}", daemon=True).start()


def acquire_launcher_lock() -> bool:
    global _lock_fd
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        existing = int(PID_FILE.read_text(encoding="utf-8").strip()) if PID_FILE.exists() else 0
    except (OSError, ValueError):
        existing = 0
    if existing and existing != os.getpid():
        if psutil is not None and psutil.pid_exists(existing):
            logger().warning("launcher %s già attivo pid=%s; nessun duplicato avviato", PROFILE, existing)
            return False
        try:
            PID_FILE.unlink(missing_ok=True)
            LOCK_FILE.unlink(missing_ok=True)
            logger().info("rimosso lock launcher obsoleto pid=%s", existing)
        except OSError as exc:
            logger().warning("impossibile pulire lock launcher obsoleto: %s", exc)
            return False
    try:
        _lock_fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(_lock_fd, str(os.getpid()).encode("ascii"))
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
        return True
    except FileExistsError:
        logger().warning("lock launcher %s già presente; nessun duplicato avviato", PROFILE)
        return False


def remove_pid() -> None:
    global _lock_fd
    try:
        if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    try:
        if _lock_fd is not None:
            os.close(_lock_fd)
            _lock_fd = None
        LOCK_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def monitor() -> None:
    previous_report = previous_game = None
    while not _stop.wait(POLL_INTERVAL):
        report = api_json("/runtime/cognitive-report")
        if report != previous_report:
            logger().info("cognitive-report: %s", json.dumps(report, ensure_ascii=False, sort_keys=True))
            previous_report = report
        game_state = running_game()
        write_gaming_state(*game_state)
        if game_state != previous_game:
            logger().info("gaming mode: %s%s", "attivo" if game_state[0] else "inattivo",
                          f" ({game_state[1]})" if game_state[1] else "")
            previous_game = game_state
        for name, process in list(_children.items()):
            if process.poll() is not None and not _stop.is_set():
                logger().error("%s non è più in esecuzione; codice=%s", name, process.returncode)


def stop_children() -> None:
    if _stop.is_set() and not _children:
        remove_pid()
        return
    logger().info("arresto controllato dei soli processi AI-LAB del profilo %s", PROFILE)
    _stop.set()
    for name, process in list(_children.items()):
        if process.poll() is None:
            logger().info("arresto %s pid=%s", name, process.pid)
            process.terminate()
    deadline = time.monotonic() + 8
    for name, process in list(_children.items()):
        try:
            process.wait(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            logger().error("%s non ha risposto: forzo solo il pid %s", name, process.pid)
            process.kill()
    _children.clear()
    remove_pid()


def handle_signal(signum: int, _frame) -> None:
    logger().info("segnale ricevuto: %s", signum)
    stop_children()


def main() -> int:
    global _logger
    _logger = None
    log = logger()
    if not acquire_launcher_lock():
        return 0
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    log.info("AI-LAB Launcher profile=%s api=%s:%s dashboard=%s:%s", PROFILE, API_HOST, API_PORT, DASHBOARD_HOST, DASHBOARD_PORT)
    try:
        # Pubblica lo stato gaming prima dell'avvio del ciclo.
        write_gaming_state(*running_game())
        start_child("server", API_HOST, API_PORT)
        if not wait_until_online(API_HOST, API_PORT):
            raise RuntimeError(f"API non pronta su {API_HOST}:{API_PORT}")
        if (ROOT / "dashboard.py").exists():
            start_child("dashboard", DASHBOARD_HOST, DASHBOARD_PORT)
        if OPEN_BROWSER and endpoint_online(DASHBOARD_HOST, DASHBOARD_PORT):
            webbrowser.open(f"http://{DASHBOARD_HOST}:{DASHBOARD_PORT}")
        threading.Thread(target=monitor, name=f"ai-lab-monitor-{PROFILE}", daemon=True).start()
        while not _stop.wait(1):
            if all(process.poll() is not None for process in _children.values()) and _children:
                log.error("tutti i processi AI-LAB del profilo %s sono terminati", PROFILE)
                return 1
        return 0
    except Exception:
        log.exception("errore non gestito nel launcher %s", PROFILE)
        return 1
    finally:
        stop_children()


if __name__ == "__main__":
    raise SystemExit(main())
