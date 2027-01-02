"""Manual Master Loop start/stop/run-once controller."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from runtime.resource_governance import ExecutionRefused, execution_guard
from runtime.worker_lock import WorkerLock


ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = Path(os.getenv("AI_LAB_STATE_DIR", os.getenv("AI_LAB_DATA_DIR", str(ROOT / "data")))).resolve()


class LoopBusy(RuntimeError):
    pass


class LoopController:
    def __init__(self):
        self._guard = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._loop = None
        self._busy = False
        self.interval = max(1, int(os.getenv("AI_LAB_CYCLE_INTERVAL", "300")))
        self.last_error: str | None = None
        self.paused_by: str | None = None
        self._lock = WorkerLock(STATE_DIR / "cognitive_worker.lock")

    def _master(self):
        if self._loop is None:
            from runtime.master_loop import MasterLoop

            self._loop = MasterLoop(interval=self.interval)
        return self._loop

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "busy": self._busy,
            "cycle": self._loop.cycle if self._loop else 0,
            "interval_seconds": self.interval,
            "paused_by_game": self.paused_by,
            "last_error": self.last_error,
        }

    def start(self, interval: int | None = None) -> dict[str, Any]:
        with self._guard:
            if self.running or self._busy:
                raise LoopBusy("The Master Loop is already active")
            if not self._lock.acquire():
                raise LoopBusy("Another cognitive process is active")
            if interval:
                self.interval = max(10, int(interval))
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run,
                daemon=True,
                name="master-loop",
            )
            self._thread.start()
        return self.status()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    execution_guard("Cognitive cycle refused")
                    self.paused_by = None
                    self._cycle()
                except ExecutionRefused as exc:
                    self.paused_by = str(exc)
                    self.last_error = str(exc)
                self._stop.wait(self.interval)
        finally:
            self._lock.release()

    def _cycle(self):
        self._busy = True
        try:
            result = self._master().run_once()
            self.last_error = None
            return result
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {"status": "error", "error": self.last_error}
        finally:
            self._busy = False

    def stop(self) -> dict[str, Any]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        return {**self.status(), "stop_requested": True}

    def run_once(self) -> dict[str, Any]:
        with self._guard:
            if self.running or self._busy:
                raise LoopBusy("Stop the Master Loop before running one cycle")
            if not self._lock.acquire():
                raise LoopBusy("Another cognitive process is active")
            try:
                execution_guard("Cognitive run-once refused")
            except ExecutionRefused:
                self._lock.release()
                raise
            self._busy = True
        try:
            return self._cycle()
        finally:
            self._busy = False
            self._lock.release()


controller = LoopController()
