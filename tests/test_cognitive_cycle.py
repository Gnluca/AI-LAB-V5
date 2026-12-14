from __future__ import annotations

import pytest

from src.control_center import CognitiveCycle, CognitivePhase, EventBus, MemoryService, RagService, TaskDispatcher
from src.control_center.cognitive_cycle import CognitivePhase as Phase

PHASES = ["observe", "analyze", "plan", "execute", "verify", "learn", "memory"]


def test_phase_enum_matches_spec():
    assert [p.value for p in CognitivePhase] == PHASES


def test_every_phase_runs_and_memory_is_written(center, memory):
    result = center.cycle.run("Quale database usa AI-LAB Studio SQLite?")
    assert result["status"] == "completed", result
    assert list(result["phases"]) == PHASES
    assert all(p["status"] == "ok" for p in result["phases"].values())
    stored = memory.get(f"cycle:{result['cycle_id']}")
    assert stored["status"] == "completed" and stored["query"].startswith("Quale database")


def test_each_phase_invokes_its_service(make_center):
    """Spia sui servizi reali: nessuna fase si limita a restituire il proprio nome."""
    center = make_center()
    calls: list[str] = []
    d = center.dispatcher

    monitor_update, rag_search = center.monitor.update, center.rag.search
    memory_store, publish = center.memory.store, center.event_bus.publish
    center.monitor.update = lambda: (calls.append("monitor.update"), monitor_update())[1]
    center.rag.search = lambda *a, **k: (calls.append("rag.search"), rag_search(*a, **k))[1]
    center.memory.store = lambda *a, **k: (calls.append("memory.store"), memory_store(*a, **k))[1]
    d.event_bus.publish = lambda t, p=None: (calls.append(f"bus:{t}"), publish(t, p))[1]

    # query che non trova nulla nel RAG e un guasto reale (Ollama offline) -> plan/execute/learn lavorano
    center.ollama.online = False
    result = center.cycle.run("zzzz qqqq xxxx")
    assert result["phases"]["analyze"]["output"]["rag"]["status"] == "ok"
    assert "monitor.update" in calls                     # OBSERVE / EXECUTE / VERIFY
    assert calls.count("monitor.update") >= 3            # observe + refresh_health + verify
    assert "rag.search" in calls                         # ANALYZE
    assert "bus:cycle.learned" in calls                  # LEARN
    assert "memory.store" in calls                       # MEMORY
    assert result["phases"]["plan"]["output"]["steps"][0]["action"] == "refresh_health"
    assert result["phases"]["execute"]["output"]["results"][0]["status"] == "ok"
    assert result["phases"]["learn"]["output"]["lessons"]
    assert d.lessons


def test_analyze_uses_rag_hits_and_reports_issues(center):
    result = center.cycle.run("database SQLite")
    analysis = result["phases"]["analyze"]["output"]
    assert analysis["rag"]["results"] and analysis["rag"]["results"][0]["source"] == "README.md"
    assert analysis["healthy"] == (not any(i["severity"] == "error" for i in analysis["issues"]))


def test_empty_query_skips_rag(center):
    out = center.cycle.run("")["phases"]["analyze"]["output"]
    assert out["rag"]["status"] == "skipped"


def test_generate_uses_rag_context_and_first_model(center, ollama):
    result = center.cycle.run("Quale database SQLite usa AI-LAB Studio?", generate=True)
    assert result["status"] == "completed"
    answer = result["phases"]["execute"]["output"]["results"][-1]["output"]
    assert answer["model"] == "llama3.2:3b" and answer["grounded"] is True
    model, prompt = ollama.generate_calls[0]
    assert "CONTESTO" in prompt and "README.md" in prompt


def test_generate_with_explicit_model(center, ollama):
    result = center.cycle.run("database SQLite", generate=True, model="qwen2.5:7b")
    assert ollama.generate_calls[0][0] == "qwen2.5:7b" and result["status"] == "completed"


def test_generate_blocked_when_ollama_offline_is_planned_not_executed(center, ollama):
    ollama.online = False
    result = center.cycle.run("ciao", generate=True)
    plan = result["phases"]["plan"]["output"]
    assert any("Ollama non disponibile" in b for b in plan["blocked"])
    assert all(s["action"] != "generate_answer" for s in plan["steps"])
    assert ollama.generate_calls == []


def test_generate_without_models_fails_verification(make_center):
    from conftest import FakeOllama

    center = make_center(ollama=FakeOllama(models=[]))
    result = center.cycle.run("ciao", generate=True)
    assert result["status"] == "failed" and "verifica fallita" in result["error"]
    assert result["phases"]["memory"]["status"] == "ok"          # il fallimento viene comunque memorizzato


def test_phase_exception_skips_middle_phases_but_still_writes_memory(center, memory):
    def boom(*a, **k):
        raise RuntimeError("piano rotto")

    center.dispatcher.plan = boom
    result = center.cycle.run("x")
    phases = result["phases"]
    assert result["status"] == "failed" and "plan: piano rotto" in result["error"]
    assert phases["plan"]["status"] == "failed"
    assert [phases[p]["status"] for p in ("execute", "verify", "learn")] == ["skipped"] * 3
    assert phases["memory"]["status"] == "ok"
    assert memory.get(f"cycle:{result['cycle_id']}")["status"] == "failed"


def test_rag_failure_does_not_fail_analyze(make_center):
    class BrokenRetriever:
        def retrieve(self, pid, q):
            raise RuntimeError("indice corrotto")

        def stats(self, pid):
            return 0, 0

    result = make_center(rag_service=BrokenRetriever()).cycle.run("qualcosa")
    assert result["phases"]["analyze"]["status"] == "ok"
    assert result["phases"]["analyze"]["output"]["rag"]["status"] == "error"


def test_memory_unavailable_fails_cycle_explicitly(make_center):
    result = make_center(memory_manager=None).cycle.run("x")
    assert result["phases"]["memory"]["status"] == "failed"
    assert result["status"] == "failed" and result["error"].startswith("memory:")


def test_events_are_published_in_order(center):
    center.cycle.run("x")
    topics = [e.topic for e in center.event_bus.history() if e.topic.startswith("cycle.")]
    assert topics[0] == "cycle.started" and topics[-1] == "cycle.finished"
    started = [e.payload["phase"] for e in center.event_bus.history(topic="cycle.phase.started")]
    assert started == PHASES[:-1]   # MEMORY è eseguita fuori dal ciclo di fasi pipeline


def test_unknown_plan_action_is_reported_as_failed(center):
    out = center.dispatcher.execute({"steps": [{"action": "format_disk"}]}, {"rag": {}}, "")
    assert out["results"][0]["status"] == "failed" and "sconosciuta" in out["results"][0]["error"]


def test_lessons_are_bounded():
    from types import SimpleNamespace

    d = TaskDispatcher(SimpleNamespace(), memory=MemoryService(None), rag=RagService(None), lessons_limit=3)
    issue = {"component": "x", "severity": "error", "detail": "d"}
    for i in range(10):
        d.learn(f"c{i}", {"issues": [issue]}, {"checks": []})
    assert len(d.lessons) == 3
