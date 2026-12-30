from __future__ import annotations

import requests

from adapters.agents.memory_adapter import memory_adapter
from adapters.agents.network_adapter import network_adapter
from adapters.agents.hardware_adapter import hardware_adapter
from adapters.agents.service_adapter import service_adapter

try:
    from .decision_engine import decision_engine
    from .task_queue import task_queue
except ImportError:
    from decision_engine import decision_engine
    from task_queue import task_queue


class Executor:
    def __init__(self, worker_url=None, max_attempts=3, session=None):
        import os

        self.worker_url = worker_url or os.getenv(
            "AI_LAB_WORKER_URL",
            "http://127.0.0.1:8000/worker/execute",
        )
        self.max_attempts = max(1, int(max_attempts))
        self.session = session or requests
        # Capture the active queue at construction time; tests and deployments can replace it.
        self.queue = task_queue

    def execute(self):
        task = self.queue.dequeue()
        if not task:
            return {"status": "idle"}
        agent = decision_engine.select(task)
        if agent is None:
            return {"task": task, "agent": "UnknownAgent", "node": "node41", "status": "unknown_task"}
        if task in {"memory_audit", "memory_report"}:
            return memory_adapter.run(task)
        if task in {"network_scan", "network_report"}:
            return network_adapter.run(task)
        if task in {"hardware_check", "hardware_report"}:
            return hardware_adapter.run(task)
        if task in {"service_check", "service_report"}:
            return service_adapter.run(task)

        # Remote/registry operations are retried a bounded number of times and never fake success.
        last_error = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self.session.post(self.worker_url, json={"task": task}, timeout=30)
                if hasattr(response, "raise_for_status"):
                    response.raise_for_status()
                payload = response.json()
                status = payload.get("status")
                if status not in {"completed", "failed", "unavailable", "not_implemented"}:
                    status = "unavailable"
                return {"task": task, "agent": agent, "node": "node56", "status": status,
                        "worker_response": payload, "attempts": attempt}
            except (OSError, ValueError, requests.RequestException) as exc:
                last_error = str(exc)
        self.queue.enqueue(task)
        return {"task": task, "agent": agent, "node": "node56", "status": "failed",
                "error": last_error, "attempts": self.max_attempts}


executor = Executor()
