"""Start/stop/run-once control for the cognitive Master Loop.

One shared controller, used by the API (/control/loop) and by runtime.ai_lab_runtime,
so that the same process never runs two loops.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from runtime.gaming_detector import GamingDetector
from runtime.worker_lock import WorkerLock

ROOT = Path(__file__).resolve().parents[1]


class LoopBusy(RuntimeError):
    """Another loop or cycle is already active."""


class LoopController:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._loop = None
        self._busy = False
        self.gaming = GamingDetector()
        self.interval = max(1, int(os.getenv("AI_LAB_CYCLE_INTERVAL", "300")))
        self.last_error: str | None = None
        self.paused_by: str | None = None
        # Same lock file as runtime/cognitive_worker.py
        self._lock = WorkerLock(ROOT / "data" / "cognitive_worker.lock")

    def _master(self):
        if self._loop is None:
            from runtime.master_loop import MasterLoop
            self._loop = MasterLoop(interval=self.interval)
        return self._loop

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def status(self) -> dict[str, Any]:
        return {"running": self.running, "busy": self._busy,
                "cycle": self._loop.cycle if self._loop else 0,
                "interval_seconds": self.interval, "paused_by_game": self.paused_by,
                "last_error": self.last_error}

    def start(self, interval: int | None = None) -> dict[str, Any]:
        with self._guard:
            if self.running or self._busy:
                raise LoopBusy("Il Master Loop è già attivo")
            if not self._lock.acquire():
                raise LoopBusy("Un altro processo sta eseguendo il ciclo cognitivo")
            if interval:
                self.interval = max(10, int(interval))
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True, name="master-loop")
            self._thread.start()
        return self.status()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                game = self.gaming.detect()
                self.paused_by = game.process
                if not game.active:
                    self._cycle()
                self._stop.wait(self.interval)
        finally:
            self._lock.release()

    def _cycle(self):
        self._busy = True
        try:
            result = self._master().run_once()
            self.last_error = None
            return result
        except Exception as exc:  # the API must stay up even if a cycle fails
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {"status": "error", "error": self.last_error}
        finally:
            self._busy = False

    def stop(self) -> dict[str, Any]:
        """Request a stop; a cycle already in progress finishes first."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        return {**self.status(), "stop_requested": True}

    def run_once(self) -> dict[str, Any]:
        with self._guard:
            if self.running or self._busy:
                raise LoopBusy("Fermare il Master Loop prima di eseguire un ciclo singolo")
            if not self._lock.acquire():
                raise LoopBusy("Un altro processo sta eseguendo il ciclo cognitivo")
            self._busy = True
        try:
            return self._cycle()
        finally:
            self._lock.release()


controller = LoopController()
