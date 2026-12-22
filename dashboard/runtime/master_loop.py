import json
import os
import traceback

from pathlib import Path
from datetime import datetime, timezone
from threading import Event

from cognitive_core.cognitive_loop import run_cycle

BASE_DIR = Path(__file__).resolve().parent.parent

STATE_FILE = Path(
    os.getenv(
        "AI_LAB_MASTER_STATE_FILE",
        str(BASE_DIR / "data" / "master_loop_state.json")
    )
)

CYCLE_INTERVAL = max(
    1,
    int(os.getenv("AI_LAB_CYCLE_INTERVAL", "300"))
)


class MasterLoop:

    def __init__(self, interval=None, status_file=None, log_file=None):
        self.cycle = 0
        self.status = "starting"
        self.interval = max(
            1,
            int(CYCLE_INTERVAL if interval is None else interval)
        )
        self.stop_event = Event()
        self.status_file = Path(status_file) if status_file else None
        self.log_file = Path(log_file) if log_file else None

    def _log(self, line):
        if not self.log_file:
            return
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now(timezone.utc).isoformat()} {line}\n")
        except OSError:
            pass

    def write_loop_status(self, result):
        """Atomically publish loop_status.json (read by /runtime/master-loop)."""
        status_file = self.status_file or (BASE_DIR / "data" / "loop_status.json")
        status_file.parent.mkdir(parents=True, exist_ok=True)
        loop_status = {
            "status": "online",
            "cycle": self.cycle,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "result": result
        }
        tmp = status_file.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(loop_status, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        tmp.replace(status_file)
        return loop_status

    def run_once(self):
        """Run exactly one cognitive cycle and publish its status."""
        self.cycle += 1
        self.status = "running"
        self.save_state()
        try:
            result = run_cycle()
        except Exception as exc:
            self.status = "error"
            self.save_state(f"{type(exc).__name__}: {exc}")
            self._log(f"cycle {self.cycle} error: {exc}")
            raise
        loop_status = self.write_loop_status(result)
        self.status = "completed"
        self.save_state(json.dumps(result, ensure_ascii=False))
        self._log(f"cycle {self.cycle} {result.get('status') if isinstance(result, dict) else result}")
        return loop_status

    def stop(self):
        self.stop_event.set()

    def save_state(self, message=""):

        STATE_FILE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cycle": self.cycle,
            "status": self.status,
            "message": message
        }

        tmp = STATE_FILE.with_suffix(".tmp")

        tmp.write_text(
            json.dumps(
                data,
                indent=2,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        tmp.replace(STATE_FILE)

    def run(self, max_cycles=None):

        completed = 0

        while (
            not self.stop_event.is_set()
            and (
                max_cycles is None
                or completed < max_cycles
            )
        ):

            try:

                self.run_once()

            except KeyboardInterrupt:

                self.stop_event.set()

                self.status = "stopped"

                self.save_state(
                    "manual stop"
                )

                break

            except Exception as exc:

                self.status = "error"

                self.save_state(
                    f"{type(exc).__name__}: {exc}"
                )

                traceback.print_exc()

            completed += 1

            if (
                max_cycles is not None
                and completed >= max_cycles
            ):
                break

            self.stop_event.wait(
                self.interval
            )

        if (
            self.stop_event.is_set()
            and self.status != "error"
        ):
            self.status = "stopped"
            self.save_state(
                "stop requested"
            )


if __name__ == "__main__":
    MasterLoop().run()