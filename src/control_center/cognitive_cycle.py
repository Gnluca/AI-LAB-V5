"""Ciclo cognitivo: OBSERVE → ANALYZE → PLAN → EXECUTE → VERIFY → LEARN → MEMORY."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from .task_dispatcher import TaskDispatcher

logger = logging.getLogger(__name__)


class CognitivePhase(Enum):
    OBSERVE = "observe"
    ANALYZE = "analyze"
    PLAN = "plan"
    EXECUTE = "execute"
    VERIFY = "verify"
    LEARN = "learn"
    MEMORY = "memory"


class CognitiveCycle:
    """Esegue le sette fasi in ordine, passando l'output di ciascuna alle successive.

    Se una fase solleva un'eccezione, le fasi intermedie restanti vengono marcate
    ``skipped`` ma MEMORY viene comunque eseguita, così anche i cicli falliti lasciano traccia.
    """

    def __init__(
        self,
        dispatcher: TaskDispatcher,
        event_bus: Any | None = None,
        initial_mode: str = "active",
    ) -> None:
        self.dispatcher = dispatcher
        self.event_bus = event_bus if event_bus is not None else dispatcher.event_bus
        self.runtime_mode: str = str(initial_mode).strip().lower()

    def set_runtime_mode(
        self,
        mode: str,
        source: str | None = None,
        force_publish: bool = False,
    ) -> str:
        normalized = str(mode.value if hasattr(mode, "value") else mode).strip().lower()
        changed = normalized != self.runtime_mode
        self.runtime_mode = normalized
        if (changed or force_publish) and self.event_bus is not None:
            self.event_bus.publish(
                "system.mode.changed",
                {
                    "mode": normalized,
                    "source": source or "cognitive_cycle",
                },
            )
        return self.runtime_mode

    def _publish(self, topic: str, payload: dict[str, Any]) -> None:
        if self.event_bus is not None:
            self.event_bus.publish(topic, payload)

    def run(self, query: str = "", generate: bool = False, model: str | None = None) -> dict[str, Any]:
        if self.runtime_mode in (
            "gaming",
            "sleep",
        ):
            return {
                "cycle_id": "skipped",
                "status": "skipped",
                "reason": self.runtime_mode,
            }

        query = (query or "").strip()
        cycle_id = uuid.uuid4().hex[:12]
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        d = self.dispatcher
        ctx: dict[str, Any] = {}
        phases: dict[str, dict[str, Any]] = {}
        failure = ""

        self._publish("cycle.started", {"cycle_id": cycle_id, "query": query})

        # (fase, callable che usa il contesto accumulato)
        pipeline = [
            (CognitivePhase.OBSERVE, lambda: d.observe()),
            (CognitivePhase.ANALYZE, lambda: d.analyze(ctx["observe"], query)),
            (CognitivePhase.PLAN, lambda: d.plan(ctx["analyze"], query, generate, model)),
            (CognitivePhase.EXECUTE, lambda: d.execute(ctx["plan"], ctx["analyze"], query)),
            (CognitivePhase.VERIFY, lambda: d.verify(ctx["plan"], ctx["execute"])),
            (CognitivePhase.LEARN, lambda: d.learn(cycle_id, ctx["analyze"], ctx["verify"])),
        ]

        for phase, fn in pipeline:
            name = phase.value
            if failure:
                phases[name] = {"status": "skipped", "duration_ms": 0.0}
                continue
            self._publish("cycle.phase.started", {"cycle_id": cycle_id, "phase": name})
            p0 = time.perf_counter()
            try:
                output = fn()
                ctx[name] = output
                phases[name] = {
                    "status": "ok",
                    "duration_ms": round((time.perf_counter() - p0) * 1000, 2),
                    "output": output,
                }
            except Exception as exc:  # noqa: BLE001
                logger.exception("Fase %s fallita (cycle %s)", name, cycle_id)
                failure = f"{name}: {exc}"
                phases[name] = {
                    "status": "failed",
                    "duration_ms": round((time.perf_counter() - p0) * 1000, 2),
                    "error": str(exc),
                }
            self._publish(
                "cycle.phase.finished",
                {"cycle_id": cycle_id, "phase": name, "status": phases[name]["status"]},
            )

        verify = ctx.get("verify")
        if not failure and verify is not None and not verify["ok"]:
            failure = "verifica fallita: " + ", ".join(c["check"] for c in verify["checks"] if not c["ok"])
        status = "failed" if failure else "completed"

        summary = {
            "cycle_id": cycle_id,
            "query": query,
            "status": status,
            "error": failure,
            "started_at": started.isoformat(),
            "issues": len(ctx.get("analyze", {}).get("issues", [])),
            "actions": [r["action"] for r in ctx.get("execute", {}).get("results", [])],
            "lessons": len(ctx.get("learn", {}).get("lessons", [])),
        }
        p0 = time.perf_counter()
        try:
            out = d.remember(f"cycle:{cycle_id}", summary)
            phases[CognitivePhase.MEMORY.value] = {
                "status": "ok" if out["stored"] else "failed",
                "duration_ms": round((time.perf_counter() - p0) * 1000, 2),
                "output": out,
                **({} if out["stored"] else {"error": out.get("reason", "memoria non disponibile")}),
            }
        except Exception as exc:  # noqa: BLE001
            logger.exception("Fase memory fallita (cycle %s)", cycle_id)
            phases[CognitivePhase.MEMORY.value] = {
                "status": "failed",
                "error": str(exc),
                "duration_ms": round((time.perf_counter() - p0) * 1000, 2),
            }
        if not failure and phases["memory"]["status"] == "failed":
            failure, status = f"memory: {phases['memory']['error']}", "failed"

        result = {
            "cycle_id": cycle_id,
            "query": query,
            "status": status,
            "error": failure,
            "started_at": started.isoformat(),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "phases": phases,
        }
        self._publish("cycle.finished", {"cycle_id": cycle_id, "status": status, "error": failure})
        return result
