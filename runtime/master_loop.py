import json
import os
import traceback

from pathlib import Path
from datetime import datetime, timezone
from threading import Event


from cognitive_core.cognitive_loop import run_cycle

BASE_DIR = Path(__file__).resolve().parent.parent
# Il file gaming resta quello di produzione (sola lettura) anche in staging.
GAMING_FILE = BASE_DIR / "data" / "gaming_status.json"
# AI_LAB_DATA_DIR isola stato e report del loop (usato dallo staging su 8001).
DATA_DIR = Path(os.getenv("AI_LAB_DATA_DIR", str(BASE_DIR / "data")))

STATE_FILE = Path(
    os.getenv(
        "AI_LAB_MASTER_STATE_FILE",
        str(DATA_DIR / "master_loop_state.json")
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
        self.status_file = Path(status_file) if status_file is not None else STATE_FILE
        self.log_file = Path(log_file) if log_file is not None else None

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

        target = self.status_file
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")

        tmp.write_text(
            json.dumps(
                data,
                indent=2,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        tmp.replace(target)

    def run_once(self):
        """Execute one guarded cognitive cycle and return its result."""
        from runtime.resource_governance import ExecutionRefused, execution_guard

        self.cycle += 1
        try:
            execution_guard("Cognitive run-once refused")
        except ExecutionRefused as exc:
            self.status = "gaming_pause" if "game" in str(exc).lower() else "refused"
            self.save_state(str(exc))
            return {"status": "refused", "reason": str(exc)}

        self.status = "running"
        self.save_state()
        try:
            result = run_cycle()
            self.status = "completed"
            self.save_state(json.dumps(result, ensure_ascii=False))
            return {"status": "online", "cycle": self.cycle, "result": result}
        except Exception as exc:
            self.status = "error"
            message = f"{type(exc).__name__}: {exc}"
            self.save_state(message)
            return {"status": "error", "error": message}

    def run(self, max_cycles=None):

        completed = 0
        from runtime.resource_governance import ExecutionRefused, execution_guard

        while (
            not self.stop_event.is_set()
            and (
                max_cycles is None
                or completed < max_cycles
            )
        ):

            self.cycle += 1

            try:
                try:
                    execution_guard("Cognitive cycle refused")
                except ExecutionRefused as exc:
                    self.status = "gaming_pause" if "game" in str(exc).lower() else "refused"
                    self.save_state(str(exc))
                    self.stop_event.wait(
                        max(
                            self.interval,
                            int(os.getenv("AI_LAB_GAMING_CYCLE_INTERVAL", "1800")),
                        )
                    )
                    continue

                self.status = "running"
                self.save_state()

                result = run_cycle()

                status_file = DATA_DIR / "loop_status.json"

                status_file.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                loop_status = {
                    "status": "online",
                    "cycle": self.cycle,
                    "timestamp": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "result": result
                }

                with open(
                    status_file,
                    "w",
                    encoding="utf-8"
                ) as f:

                    json.dump(
                        loop_status,
                        f,
                        indent=2,
                        ensure_ascii=False
                    )

                self.status = "completed"

                self.save_state(
                    json.dumps(
                        result,
                        ensure_ascii=False
                    )
                )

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