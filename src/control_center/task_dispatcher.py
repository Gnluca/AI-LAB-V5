"""Dispatcher: ogni fase del ciclo cognitivo invoca il servizio corrispondente."""

from __future__ import annotations

import logging
import threading
from collections import deque
from typing import Any

from .ollama_client import OllamaClient, OllamaError
from .services import MemoryService, RagService, ServiceUnavailable

logger = logging.getLogger(__name__)

LOW_VRAM_MB = 1024
MAX_PROMPT_CONTEXT_CHARS = 6000


class TaskDispatcher:
    """Implementa OBSERVE/ANALYZE/PLAN/EXECUTE/VERIFY/LEARN/MEMORY.

    Servizi usati: HealthMonitor (observe, verify, execute), RagService (analyze, execute),
    OllamaClient (execute), EventBus (learn), MemoryService (memory).
    """

    def __init__(
        self,
        monitor: Any,
        rag: RagService | None = None,
        memory: MemoryService | None = None,
        event_bus: Any | None = None,
        ollama: OllamaClient | None = None,
        lessons_limit: int = 100,
    ) -> None:
        self.monitor = monitor
        self.rag = rag or RagService(None)
        self.memory = memory or MemoryService(None)
        self.event_bus = event_bus
        self.ollama = ollama or getattr(monitor, "ollama", None) or OllamaClient()
        self._lessons: deque[dict[str, Any]] = deque(maxlen=max(1, lessons_limit))
        self._lock = threading.Lock()

    @property
    def lessons(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._lessons)

    # ---------------------------------------------------------------- OBSERVE
    def observe(self) -> dict[str, Any]:
        """Aggiorna e restituisce lo stato corrente dei servizi."""
        return self.monitor.update().as_dict()

    # ---------------------------------------------------------------- ANALYZE
    def analyze(self, observation: dict[str, Any], query: str = "") -> dict[str, Any]:
        """Deriva i problemi dallo stato osservato e recupera il contesto dal RAG."""
        issues: list[dict[str, str]] = []
        if not observation.get("ollama"):
            issues.append({"component": "ollama", "severity": "error",
                           "detail": observation.get("ollama_error") or "Ollama non raggiungibile"})
        elif not observation.get("ollama_models"):
            issues.append({"component": "ollama", "severity": "warning", "detail": "nessun modello installato"})
        if not observation.get("gpu"):
            issues.append({"component": "gpu", "severity": "warning",
                           "detail": observation.get("gpu_error") or "GPU non disponibile"})
        elif 0 < observation.get("vram_free_mb", 0) < LOW_VRAM_MB:
            issues.append({"component": "gpu", "severity": "warning",
                           "detail": f"VRAM libera bassa: {observation['vram_free_mb']} MB"})
        for key, label in (("memory", "memory"), ("rag", "rag"), ("event_bus", "event_bus")):
            if not observation.get(key):
                issues.append({"component": label, "severity": "error", "detail": "servizio non collegato o non risponde"})

        rag_result: dict[str, Any] = {"status": "skipped", "results": []}
        if query.strip() and self.rag.available:
            try:
                rag_result = self.rag.search(query)
            except Exception as exc:  # noqa: BLE001 - il RAG non deve far fallire l'analisi
                logger.warning("RAG search fallita: %s", exc)
                rag_result = {"status": "error", "error": str(exc), "results": []}
        return {"issues": issues, "healthy": not any(i["severity"] == "error" for i in issues), "rag": rag_result}

    # ------------------------------------------------------------------- PLAN
    def plan(self, analysis: dict[str, Any], query: str = "", generate: bool = False,
             model: str | None = None) -> dict[str, Any]:
        """Costruisce i passi da eseguire in base ai problemi trovati e alla richiesta."""
        steps: list[dict[str, Any]] = []
        blocked: list[str] = []
        if analysis["issues"]:
            steps.append({"action": "refresh_health", "reason": f"{len(analysis['issues'])} problema/i rilevato/i"})
        if generate:
            ollama_ok = not any(i["component"] == "ollama" and i["severity"] == "error" for i in analysis["issues"])
            if not query.strip():
                blocked.append("generate_answer: query vuota")
            elif not ollama_ok:
                blocked.append("generate_answer: Ollama non disponibile")
            else:
                steps.append({"action": "generate_answer", "reason": "risposta richiesta", "model": model})
        return {"steps": steps, "blocked": blocked}

    # ---------------------------------------------------------------- EXECUTE
    def execute(self, plan: dict[str, Any], analysis: dict[str, Any], query: str = "") -> dict[str, Any]:
        """Esegue i passi pianificati; ogni passo ha un esito indipendente."""
        results: list[dict[str, Any]] = []
        for step in plan["steps"]:
            action = step["action"]
            try:
                if action == "refresh_health":
                    output: Any = self.monitor.update().as_dict()["status"]
                elif action == "generate_answer":
                    output = self._generate_answer(query, analysis, step.get("model"))
                else:
                    raise ValueError(f"azione sconosciuta: {action}")
                results.append({"action": action, "status": "ok", "output": output})
            except Exception as exc:  # noqa: BLE001
                logger.warning("Azione %s fallita: %s", action, exc)
                results.append({"action": action, "status": "failed", "error": str(exc)})
        return {"results": results}

    def _generate_answer(self, query: str, analysis: dict[str, Any], model: str | None) -> dict[str, Any]:
        chosen = model
        if not chosen:
            installed = self.ollama.models()
            if not installed:
                raise OllamaError("nessun modello installato in Ollama")
            chosen = installed[0]["name"]
        chunks = analysis.get("rag", {}).get("results", [])
        context = "\n\n".join(f"[{c.get('source', '?')}] {c.get('text', '')}" for c in chunks)
        context = context[:MAX_PROMPT_CONTEXT_CHARS]
        if context:
            prompt = (f"Rispondi usando solo il contesto seguente. Se non basta, dillo.\n\n"
                      f"CONTESTO:\n{context}\n\nDOMANDA: {query}")
        else:
            prompt = query
        return {"model": chosen, "grounded": bool(context), "response": self.ollama.generate(chosen, prompt)}

    # ----------------------------------------------------------------- VERIFY
    def verify(self, plan: dict[str, Any], execution: dict[str, Any]) -> dict[str, Any]:
        """Controlla che ogni passo sia riuscito e che i servizi siano ancora osservabili."""
        checks = [
            {"check": f"step:{r['action']}", "ok": r["status"] == "ok", **({"error": r["error"]} if "error" in r else {})}
            for r in execution["results"]
        ]
        checks.append({"check": "all_steps_executed", "ok": len(execution["results"]) == len(plan["steps"])})
        state = self.monitor.update().as_dict()
        checks.append({"check": "state_observable", "ok": state["last_check"] is not None})
        return {"ok": all(c["ok"] for c in checks), "checks": checks, "status": state["status"]}

    # ------------------------------------------------------------------ LEARN
    def learn(self, cycle_id: str, analysis: dict[str, Any], verification: dict[str, Any]) -> dict[str, Any]:
        """Registra osservazioni riutilizzabili (fallimenti, problemi ricorrenti) e le pubblica."""
        lessons: list[dict[str, Any]] = []
        for check in verification["checks"]:
            if not check["ok"]:
                lessons.append({"cycle_id": cycle_id, "kind": "failed_check", "detail": check})
        for issue in analysis["issues"]:
            if issue["severity"] == "error":
                lessons.append({"cycle_id": cycle_id, "kind": "component_issue", "detail": issue})
        with self._lock:
            self._lessons.extend(lessons)
        if self.event_bus is not None and lessons:
            self.event_bus.publish("cycle.learned", {"cycle_id": cycle_id, "lessons": lessons})
        return {"lessons": lessons, "total_lessons": len(self.lessons)}

    # ----------------------------------------------------------------- MEMORY
    def remember(self, key: str, value: Any) -> dict[str, Any]:
        """Persiste il riepilogo del ciclo nel MemoryManager."""
        try:
            self.memory.store(key, value, tags=["cognitive_cycle"])
        except ServiceUnavailable as exc:
            return {"stored": False, "key": key, "reason": str(exc)}
        return {"stored": True, "key": key}
