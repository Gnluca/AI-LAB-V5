from __future__ import annotations

import importlib
import pkgutil
import threading
from pathlib import Path

import pytest

from src.control_center import (ConfigValidator, ControlCenter, ControlCenterError, EventBus, MemoryService,
                                RagService, ServiceUnavailable, TaskStore)
from src.control_center.tasks import COMPLETED, FAILED, QUEUED

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------- package / import
def test_all_control_center_modules_import_as_package():
    import src.control_center as pkg

    names = [m.name for m in pkgutil.iter_modules(pkg.__path__) if m.name != "__main__"]
    assert {"control_center", "cognitive_cycle", "dashboard_api", "health_monitor", "server_state",
            "task_dispatcher", "event_bus", "services", "tasks", "bootstrap"} <= set(names)
    for name in names:
        importlib.import_module(f"src.control_center.{name}")


def test_no_bare_local_imports_left():
    """Regressione: 'from server_state import ...' non è package-safe."""
    import re

    local = {p.stem for p in (ROOT / "src" / "control_center").glob("*.py")}
    pattern = re.compile(r"^\s*(?:from|import)\s+(%s)\b" % "|".join(sorted(local)), re.M)
    for path in (ROOT / "src" / "control_center").glob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name


def test_control_center_does_not_need_qt_or_flask():
    import sys

    importlib.import_module("src.control_center.bootstrap")
    assert not any(m.startswith(("PyQt6", "PySide6", "flask")) for m in sys.modules if m.split(".")[0] in
                   {"PyQt6", "PySide6", "flask"})


def test_config_validator_matches_real_layout():
    v = ConfigValidator(ROOT)
    assert v.is_valid(), v.missing_required()
    assert not ConfigValidator(ROOT / "nope").is_valid()


# ----------------------------------------------------------------- lifecycle
def test_start_stop_is_idempotent_and_updates_state(center):
    assert center.status()["status"] == "STOPPED"
    center.start()
    center.start()
    assert center.running and center.state.control_center
    center.stop()
    center.stop()
    assert not center.running and not center.state.control_center
    assert not center._monitor_thread.is_alive() and not center._worker_thread.is_alive()


def test_background_loop_populates_state_without_calls(center, helpers):
    center.start()
    assert helpers.wait_for(lambda: center.state.last_check is not None)
    s = center.status()
    assert s["status"] == "OK" and s["ollama"] and s["gpu"] and s["memory"] and s["rag"] and s["event_bus"]
    assert s["ollama_models"] == 2 and s["gpu_name"].startswith("NVIDIA")


def test_stop_interrupts_wait_quickly(make_center):
    import time

    center = make_center(monitor_interval=3600)
    center.start()
    t0 = time.monotonic()
    center.stop()
    assert time.monotonic() - t0 < 2


def test_status_refresh_reflects_changes(center, ollama):
    assert center.status()["ollama"] is True          # prima chiamata: aggiorna
    ollama.online = False
    assert center.status()["ollama"] is True          # cache
    assert center.status(refresh=True)["ollama"] is False


def test_degraded_when_a_service_is_missing(make_center):
    center = make_center(rag_service=None)
    center.start()
    assert center.status(refresh=True)["status"] == "DEGRADED"


# ------------------------------------------------------------------- cycles
def test_submit_cycle_runs_in_worker_and_task_completes(center):
    center.start()
    task = center.submit_cycle("database SQLite")
    assert task.status in {QUEUED, "running", COMPLETED}
    assert task.wait(5)
    done = center.get_task(task.id)
    assert done.status == COMPLETED and done.result["status"] == "completed"
    assert center.state.cognitive_cycle == "COMPLETED" and center.state.cycles_completed == 1
    assert center.state.last_cycle_id == done.result["cycle_id"]


def test_submit_requires_running_center(center):
    with pytest.raises(ControlCenterError):
        center.submit_cycle("x")


def test_failed_cycle_marks_task_and_state(make_center):
    center = make_center(memory_manager=None)
    task = center.run_cycle("x")
    assert task.status == FAILED and task.result["status"] == "failed" and task.error
    assert center.state.cognitive_cycle == "FAILED" and center.state.cycles_failed == 1
    assert center.state.last_error


def test_worker_survives_unexpected_exception(center):
    center.start()
    original = center.cycle.run
    center.cycle.run = lambda **kw: (_ for _ in ()).throw(RuntimeError("boom"))
    bad = center.submit_cycle("a")
    assert bad.wait(5) and bad.status == FAILED and "boom" in bad.error
    center.cycle.run = original
    good = center.submit_cycle("b")
    assert good.wait(5) and good.status == COMPLETED


def test_cycles_are_serialized(center, helpers):
    center.start()
    active, overlap = [0], [False]
    original = center.cycle.run
    lock = threading.Lock()

    def tracked(**kw):
        with lock:
            active[0] += 1
            overlap[0] |= active[0] > 1
        try:
            return original(**kw)
        finally:
            with lock:
                active[0] -= 1

    center.cycle.run = tracked
    tasks = [center.submit_cycle(f"q{i}") for i in range(5)]
    tasks.append(center.run_cycle("sync"))
    assert all(t.wait(10) for t in tasks) and not overlap[0]


def test_stop_fails_queued_tasks_instead_of_leaving_them_pending(center):
    center.start()
    gate = threading.Event()
    original = center.cycle.run
    center.cycle.run = lambda **kw: (gate.wait(5), original(**kw))[1]
    first = center.submit_cycle("blocca")
    queued = center.submit_cycle("in coda")
    stopper = threading.Thread(target=center.stop, kwargs={"timeout": 10})
    stopper.start()
    gate.set()
    stopper.join(10)
    assert first.wait(5) and queued.wait(5)
    assert queued.status in {COMPLETED, FAILED}   # mai bloccato in 'queued'


# -------------------------------------------------------------- componenti
def test_event_bus_pubsub_wildcards_and_errors():
    bus = EventBus(history_size=3)
    seen = []
    bus.subscribe("cycle.*", lambda e: seen.append(e.topic))
    bus.subscribe("*", lambda e: 1 / 0)       # handler difettoso
    unsub = bus.subscribe("a.b", lambda e: seen.append("ab"))
    for t in ("cycle.started", "cycle.phase.started", "other", "a.b"):
        bus.publish(t)
    unsub()
    bus.publish("a.b")
    assert seen == ["cycle.started", "cycle.phase.started", "ab"]
    assert bus.stats()["handler_errors"] == 5 and len(bus.history()) == 3
    assert bus.ping() is True
    with pytest.raises(ValueError):
        bus.publish("")


def test_task_store_evicts_only_finished_tasks():
    store = TaskStore(max_tasks=2)
    a, b = store.create("k"), store.create("k")
    store.complete(a, 1)
    c = store.create("k")
    assert store.get(a.id) is None and store.get(b.id) and store.get(c.id) and len(store) == 2


def test_memory_service_roundtrip_and_unavailable(memory):
    svc = MemoryService(memory)
    svc.store("nota", {"a": 1}, tags=["t"])
    assert svc.get("nota") == {"a": 1} and svc.search("nota")[0]["tags"] == ["t"] and svc.ping()
    with pytest.raises(ServiceUnavailable):
        MemoryService(None).store("k", "v")
    assert MemoryService(None).ping() is False


def test_memory_service_adapts_legacy_store_signature():
    class Legacy:
        def __init__(self):
            self.d = {}

        def store(self, key, value):
            self.d[key] = value

    legacy = Legacy()
    MemoryService(legacy).store("k", "v", tags=["ignorati"])
    assert legacy.d == {"k": "v"}


def test_rag_service_with_real_retriever_and_search_only_backend(retriever):
    out = RagService(retriever).search("database SQLite", top_k=1)
    assert out["status"] == "ok" and len(out["results"]) == 1 and out["results"][0]["source"] == "README.md"
    assert out["documents_indexed"] == 2
    assert RagService(retriever).stats() == (2, 2)

    class SearchOnly:
        def search(self, q):
            return [("doc.txt", "testo"), {"text": "x"}]

    out = RagService(SearchOnly()).search("q")
    assert out["results"][0] == {"source": "doc.txt", "text": "testo"}
    with pytest.raises(ServiceUnavailable):
        RagService(None).search("q")


def test_memory_manager_bounds_and_validation():
    from src.memory import MemoryManager, MemoryManagerError

    m = MemoryManager(max_records=2)
    for i in range(4):
        m.store(f"k{i}", i)
    assert m.get("k0") is None and m.get("k3") == 3 and m.stats()["long_term_records"] == 2
    with pytest.raises(MemoryManagerError):
        m.store("  ", 1)
    m.store("vuoto", "")
    assert m.get("vuoto") == ""
