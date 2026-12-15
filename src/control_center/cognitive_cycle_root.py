"""Ciclo cognitivo: OBSERVE → ANALYZE → PLAN → EXECUTE → VERIFY → LEARN → MEMORY.

Supporta inoltre l'Adaptive Resource Mode tramite ``RuntimeMode``:
- ``ACTIVE``: piena operatività, nessun throttle, tutte le fasi attive.
- ``BACKGROUND``: esecuzione a priorità ridotta con pacing tra le fasi.
- ``GAMING``: modalità a basso impatto; evita workload pesanti/generativi e applica throttling.
- ``SLEEP``: sospende l'esecuzione di nuovi cicli cognitivi finché non cambia modalità.

Tutti i moduli interessati ricevono l'evento sul bus::

    event_bus.publish("system.mode.changed", {"mode": "gaming"})
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import logging
import time
from typing import Any
import uuid

from task_dispatcher import TaskDispatcher

logger = logging.getLogger(__name__)


class CognitivePhase(Enum):
    OBSERVE = "observe"
    ANALYZE = "analyze"
    PLAN = "plan"
    EXECUTE = "execute"
    VERIFY = "verify"
    LEARN = "learn"
    MEMORY = "memory"


class RuntimeMode(Enum):
    ACTIVE = "active"
    BACKGROUND = "background"
    GAMING = "gaming"
    SLEEP = "sleep"


@dataclass(frozen=True)
class AdaptiveResourcePolicy:
    """Politica di allocazione risorse associata a ciascuna ``RuntimeMode``."""

    mode: RuntimeMode
    allow_cycle: bool = True
    allow_heavy_generation: bool = True
    inter_phase_delay_s: float = 0.0
    max_actions: int | None = None
    skip_learning: bool = False


DEFAULT_RESOURCE_POLICIES: dict[RuntimeMode, AdaptiveResourcePolicy] = {
    RuntimeMode.ACTIVE: AdaptiveResourcePolicy(
        mode=RuntimeMode.ACTIVE,
        allow_cycle=True,
        allow_heavy_generation=True,
        inter_phase_delay_s=0.0,
        max_actions=None,
        skip_learning=False,
    ),
    RuntimeMode.BACKGROUND: AdaptiveResourcePolicy(
        mode=RuntimeMode.BACKGROUND,
        allow_cycle=True,
        allow_heavy_generation=True,
        inter_phase_delay_s=0.15,
        max_actions=3,
        skip_learning=False,
    ),
    RuntimeMode.GAMING: AdaptiveResourcePolicy(
        mode=RuntimeMode.GAMING,
        allow_cycle=True,
        allow_heavy_generation=False,
        inter_phase_delay_s=0.25,
        max_actions=1,
        skip_learning=True,
    ),
    RuntimeMode.SLEEP: AdaptiveResourcePolicy(
        mode=RuntimeMode.SLEEP,
        allow_cycle=False,
        allow_heavy_generation=False,
        inter_phase_delay_s=0.0,
        max_actions=0,
        skip_learning=True,
    ),
}


class AdaptiveResourceController:
    """Gestisce la ``RuntimeMode`` corrente e notifica i moduli tramite ``event_bus``."""

    MODE_CHANGED_TOPIC = "system.mode.changed"

    def __init__(
        self,
        event_bus: Any | None = None,
        initial_mode: RuntimeMode | str = RuntimeMode.ACTIVE,
        policies: dict[RuntimeMode, AdaptiveResourcePolicy] | None = None,
    ) -> None:
        self.event_bus = event_bus
        self._policies = dict(DEFAULT_RESOURCE_POLICIES)
        if policies:
            self._policies.update(policies)
        self._mode = self._coerce_mode(initial_mode)
        self._updated_at = datetime.now(timezone.utc).isoformat()
        self._subscribe_bus()

    @staticmethod
    def _coerce_mode(mode: RuntimeMode | str) -> RuntimeMode:
        if isinstance(mode, RuntimeMode):
            return mode
        normalized = str(mode).strip().lower()
        return RuntimeMode(normalized)

    def _subscribe_bus(self) -> None:
        if self.event_bus is None:
            return
        subscribe = getattr(self.event_bus, "subscribe", None)
        if callable(subscribe):
            subscribe(self.MODE_CHANGED_TOPIC, self._on_mode_changed_event)

    def _on_mode_changed_event(self, payload: dict[str, Any] | Any) -> None:
        if isinstance(payload, dict) and "mode" in payload:
            try:
                new_mode = self._coerce_mode(payload["mode"])
            except ValueError:
                logger.warning("Modalità runtime non valida ricevuta sul bus: %r", payload)
                return
            if new_mode != self._mode:
                self._mode = new_mode
                self._updated_at = datetime.now(timezone.utc).isoformat()

    @property
    def mode(self) -> RuntimeMode:
        return self._mode

    @property
    def policy(self) -> AdaptiveResourcePolicy:
        return self._policies[self._mode]

    def set_mode(
        self,
        mode: RuntimeMode | str,
        *,
        source: str = "manual",
        force_publish: bool = False,
    ) -> RuntimeMode:
        """Aggiorna la modalità runtime e pubblica ``system.mode.changed`` sul bus."""
        new_mode = self._coerce_mode(mode)
        changed = new_mode != self._mode
        self._mode = new_mode
        self._updated_at = datetime.now(timezone.utc).isoformat()

        if (changed or force_publish) and self.event_bus is not None:
            self.event_bus.publish(
                self.MODE_CHANGED_TOPIC,
                {
                    "mode": new_mode.value,
                    "source": source,
                    "updated_at": self._updated_at,
                },
            )
        return self._mode

    def snapshot(self) -> dict[str, Any]:
        p = self.policy
        return {
            "mode": self._mode.value,
            "updated_at": self._updated_at,
            "allow_cycle": p.allow_cycle,
            "allow_heavy_generation": p.allow_heavy_generation,
            "inter_phase_delay_s": p.inter_phase_delay_s,
            "max_actions": p.max_actions,
            "skip_learning": p.skip_learning,
        }


class CognitiveCycle:
    """Esegue le sette fasi in ordine, passando l'output di ciascuna alle successive.

    Se una fase solleva un'eccezione, le fasi intermedie restanti vengono marcate
    ``skipped`` ma MEMORY viene comunque eseguita, così anche i cicli falliti lasciano traccia.

    Integra inoltre l'Adaptive Resource Mode tramite ``RuntimeMode`` e
    ``AdaptiveResourceController`` per modulare o sospendere i cicli in base al carico.
    """

    def __init__(
        self,
        dispatcher: TaskDispatcher,
        event_bus: Any | None = None,
        resource_controller: AdaptiveResourceController | None = None,
        initial_mode: RuntimeMode | str = RuntimeMode.ACTIVE,
    ) -> None:
        self.dispatcher = dispatcher
        self.event_bus = event_bus
        self.resource_controller = resource_controller or AdaptiveResourceController(
            event_bus=event_bus,
            initial_mode=initial_mode,
        )
        self.runtime_mode: str = self.resource_controller.mode.value

    def set_runtime_mode(
        self,
        mode: RuntimeMode | str,
        source: str | None = None,
        force_publish: bool = False,
    ) -> str:
        """Imposta la ``RuntimeMode`` ed emette ``system.mode.changed`` su ``event_bus``."""
        resolved = self.resource_controller.set_mode(
            mode,
            source=source or "cognitive_cycle",
            force_publish=force_publish,
        )
        self.runtime_mode = resolved.value
        return self.runtime_mode

    def _publish(self, topic: str, payload: dict[str, Any]) -> None:
        if self.event_bus is not None:
            self.event_bus.publish(topic, payload)

    def run(
        self,
        query: str,
        generate: bool = False,
        model: str | None = None,
    ) -> dict[str, Any]:
        clean_query = query.strip()
        cycle_id = uuid.uuid4().hex[:12]
        started_at = datetime.now(timezone.utc).isoformat()
        t0 = time.perf_counter()

        if self.runtime_mode in (
            "gaming",
            "sleep",
        ):
            return {
                "cycle_id": "skipped",
                "status": "skipped",
                "reason": self.runtime_mode,
            }

        policy = self.resource_controller.policy
        active_mode = policy.mode

        if not policy.allow_cycle:
            phases = {
                phase.value: {"status": "skipped", "duration_ms": 0.0}
                for phase in CognitivePhase
            }
            result = {
                "cycle_id": cycle_id,
                "query": clean_query,
                "runtime_mode": active_mode.value,
                "status": "suspended",
                "reason": f"Ciclo sospeso in modalità {active_mode.value}",
                "started_at": started_at,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "phases": phases,
            }
            self._publish(
                "cycle.skipped",
                {
                    "cycle_id": cycle_id,
                    "runtime_mode": active_mode.value,
                    "reason": result["reason"],
                },
            )
            return result

        effective_generate = bool(generate and policy.allow_heavy_generation)

        ctx: dict[str, Any] = {
            "runtime_mode": active_mode.value,
            "effective_generate": effective_generate,
            "max_actions": policy.max_actions,
        }
        phases: dict[str, Any] = {}
        failure: str | None = None

        self._publish(
            "cycle.started",
            {
                "cycle_id": cycle_id,
                "query": clean_query,
                "runtime_mode": active_mode.value,
            },
        )

        def _plan_step(c: dict[str, Any]) -> dict[str, Any]:
            plan_out = self.dispatcher.plan(
                c["analyze"],
                effective_generate,
                model,
                clean_query,
            )
            if (
                policy.max_actions is not None
                and isinstance(plan_out, dict)
                and isinstance(plan_out.get("actions"), list)
            ):
                plan_out = dict(plan_out)
                plan_out["actions"] = plan_out["actions"][: policy.max_actions]
            return plan_out

        pipeline = [
            (CognitivePhase.OBSERVE, lambda: self.dispatcher.observe(clean_query)),
            (CognitivePhase.ANALYZE, lambda: self.dispatcher.analyze(ctx["observe"], clean_query)),
            (CognitivePhase.PLAN, lambda: _plan_step(ctx)),
            (CognitivePhase.EXECUTE, lambda: self.dispatcher.execute(ctx["plan"], clean_query)),
            (CognitivePhase.VERIFY, lambda: self.dispatcher.verify(ctx["execute"], ctx["plan"])),
            (CognitivePhase.LEARN, lambda: self.dispatcher.learn(ctx["verify"], ctx["execute"], clean_query)),
        ]

        for phase, fn in pipeline:
            name = phase.value
            if failure is not None:
                phases[name] = {"status": "skipped", "duration_ms": 0.0}
                continue

            if phase is CognitivePhase.LEARN and policy.skip_learning:
                phases[name] = {
                    "status": "skipped",
                    "reason": f"learning disabilitato in modalità {active_mode.value}",
                    "duration_ms": 0.0,
                }
                ctx[name] = {"lessons": []}
                continue

            if policy.inter_phase_delay_s > 0 and phases:
                time.sleep(policy.inter_phase_delay_s)

            self._publish(
                "cycle.phase.started",
                {
                    "cycle_id": cycle_id,
                    "phase": name,
                    "runtime_mode": active_mode.value,
                },
            )
            p0 = time.perf_counter()
            try:
                out = fn()
                ctx[name] = out
                dur = round((time.perf_counter() - p0) * 1000, 2)
                phases[name] = {"status": "ok", "duration_ms": dur, "output": out}
                self._publish(
                    "cycle.phase.finished",
                    {
                        "cycle_id": cycle_id,
                        "phase": name,
                        "status": "ok",
                        "duration_ms": dur,
                        "runtime_mode": active_mode.value,
                    },
                )
            except Exception as exc:
                logger.exception("Fase %s fallita (cycle %s)", name, cycle_id)
                dur = round((time.perf_counter() - p0) * 1000, 2)
                failure = f"{name}: {exc}"
                phases[name] = {"status": "failed", "duration_ms": dur, "error": str(exc)}
                self._publish(
                    "cycle.phase.finished",
                    {
                        "cycle_id": cycle_id,
                        "phase": name,
                        "status": "failed",
                        "duration_ms": dur,
                        "error": str(exc),
                        "runtime_mode": active_mode.value,
                    },
                )

        verify_out = ctx.get("verify")
        if failure is None and isinstance(verify_out, dict) and not verify_out.get("ok", True):
            issues = verify_out.get("issues") or []
            failure = "verifica fallita: " + ", ".join(str(c) for c in issues)

        status = "failed" if failure is not None else "completed"
        summary: dict[str, Any] = {
            "cycle_id": cycle_id,
            "query": clean_query,
            "runtime_mode": active_mode.value,
            "status": status,
            "started_at": started_at,
            "actions": (ctx.get("plan") or {}).get("actions", []),
            "results": (ctx.get("execute") or {}).get("results", []),
            "checks": [
                c["check"]
                for c in (verify_out or {}).get("checks", [])
                if isinstance(c, dict) and "check" in c
            ],
            "lessons": (ctx.get("learn") or {}).get("lessons", []),
        }
        if failure is not None:
            summary["error"] = failure

        # Fase MEMORY (eseguita anche se le fasi precedenti hanno fallito)
        m0 = time.perf_counter()
        self._publish(
            "cycle.phase.started",
            {
                "cycle_id": cycle_id,
                "phase": CognitivePhase.MEMORY.value,
                "runtime_mode": active_mode.value,
            },
        )
        try:
            remember_fn = getattr(self.dispatcher, "remember", None)
            if callable(remember_fn):
                mem_out = remember_fn(f"cycle:{cycle_id}", summary)
            else:
                mem_out = {"stored": False, "reason": "memoria non disponibile"}
            dur = round((time.perf_counter() - m0) * 1000, 2)
            phases[CognitivePhase.MEMORY.value] = {
                "status": "ok",
                "duration_ms": dur,
                "output": mem_out,
            }
            self._publish(
                "cycle.phase.finished",
                {
                    "cycle_id": cycle_id,
                    "phase": CognitivePhase.MEMORY.value,
                    "status": "ok",
                    "duration_ms": dur,
                    "runtime_mode": active_mode.value,
                },
            )
        except Exception as exc:
            logger.exception("Fase memory fallita (cycle %s)", cycle_id)
            dur = round((time.perf_counter() - m0) * 1000, 2)
            phases[CognitivePhase.MEMORY.value] = {
                "status": "failed",
                "duration_ms": dur,
                "error": str(exc),
            }
            if failure is None:
                failure = f"memory: {exc}"
                status = "failed"
            self._publish(
                "cycle.phase.finished",
                {
                    "cycle_id": cycle_id,
                    "phase": CognitivePhase.MEMORY.value,
                    "status": "failed",
                    "duration_ms": dur,
                    "error": str(exc),
                    "runtime_mode": active_mode.value,
                },
            )

        result = {
            "cycle_id": cycle_id,
            "query": clean_query,
            "runtime_mode": active_mode.value,
            "status": status,
            "started_at": started_at,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "phases": phases,
            "summary": summary,
        }
        if failure is not None:
            result["error"] = failure

        self._publish(
            "cycle.finished",
            {
                "cycle_id": cycle_id,
                "status": status,
                "runtime_mode": active_mode.value,
                "duration_ms": result["duration_ms"],
            },
        )
        return result
