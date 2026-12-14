"""Registro dei task (esecuzioni di cicli cognitivi) interrogabile via API."""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

QUEUED = "queued"
RUNNING = "running"
COMPLETED = "completed"
FAILED = "failed"
FINAL_STATES = frozenset({COMPLETED, FAILED})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Task:
    kind: str
    params: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = QUEUED
    created_at: str = field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    result: Any = None
    error: str = ""
    # Evento di completamento: permette a chi chiama con wait=true di bloccarsi senza polling.
    _done: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "params": self.params,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "result": self.result,
            "error": self.error,
        }

    def wait(self, timeout: float | None = None) -> bool:
        return self._done.wait(timeout)


class TaskStore:
    """Dizionario limitato (FIFO sui task conclusi) e thread-safe."""

    def __init__(self, max_tasks: int = 500) -> None:
        self._lock = threading.RLock()
        self._tasks: OrderedDict[str, Task] = OrderedDict()
        self._max = max(1, int(max_tasks))

    def create(self, kind: str, params: dict[str, Any] | None = None) -> Task:
        task = Task(kind=kind, params=dict(params or {}))
        with self._lock:
            self._tasks[task.id] = task
            while len(self._tasks) > self._max:
                victim = next((k for k, t in self._tasks.items() if t.status in FINAL_STATES), None)
                if victim is None:
                    break
                del self._tasks[victim]
        return task

    def get(self, task_id: str) -> Task | None:
        with self._lock:
            return self._tasks.get(task_id)

    def mark_running(self, task: Task) -> None:
        with self._lock:
            task.status = RUNNING
            task.started_at = _now()

    def complete(self, task: Task, result: Any) -> None:
        with self._lock:
            task.status = COMPLETED
            task.result = result
            task.finished_at = _now()
        task._done.set()

    def fail(self, task: Task, error: str, result: Any = None) -> None:
        with self._lock:
            task.status = FAILED
            task.error = error
            task.result = result
            task.finished_at = _now()
        task._done.set()

    def __len__(self) -> int:
        with self._lock:
            return len(self._tasks)
