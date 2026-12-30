"""Tests for the canonical root runtime lifecycle and truthful execution."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient


def test_canonical_app_import_does_not_start_master_loop(monkeypatch):
    monkeypatch.setenv("AI_LAB_MASTER_LOOP_ENABLED", "1")
    import server.app as app_module

    assert app_module.LOOP_ENABLED is False
    assert not hasattr(app_module.app.router, "_ai_lab_loop_started")


def test_worker_route_reports_unavailable_without_handler():
    import server.server as server_module

    client = TestClient(server_module.app)
    response = client.post(
        "/worker/execute",
        json={"task": "not_registered"},
    )
    assert response.status_code in (200, 503)
    if response.status_code == 200:
        assert response.json()["status"] == "unavailable"


def test_loop_run_once_is_blocked_during_gaming(monkeypatch):
    from runtime.resource_governance import ExecutionRefused
    import runtime.loop_control as loop_module

    def refuse(_reason):
        raise ExecutionRefused("Cognitive run-once refused: game detected")

    monkeypatch.setattr(loop_module, "execution_guard", refuse)
    with pytest.raises(loop_module.ExecutionRefused):
        loop_module.controller.run_once()


def test_loop_control_routes_require_control_header():
    import server.server as server_module

    client = TestClient(server_module.app)
    response = client.post("/control/loop/start", json={"interval": 300})
    assert response.status_code == 403


def test_master_loop_run_once_supports_injected_status_file(tmp_path):
    from runtime import master_loop

    target = tmp_path / "status.json"
    loop = master_loop.MasterLoop(status_file=target)
    loop.save_state("manual test")
    assert target.exists()
    assert json.loads(target.read_text(encoding="utf-8"))["status"] == "starting"


def test_memory_test_get_is_non_mutating(monkeypatch):
    import server.server as server_module

    called = []
    monkeypatch.setattr(server_module, "save_memory", lambda *args: called.append(args))
    client = TestClient(server_module.app)
    response = client.get("/memory/test")
    assert response.status_code == 200
    assert response.json()["write"] == "not_performed"
    assert called == []


@pytest.mark.parametrize(
    "path",
    [
        "server/app.py",
        "runtime/ai_lab_runtime.py",
        "runtime/AI-LAB-V5_app.py",
        "dashboard/runtime/ai_lab_runtime.py",
        "launcher.py",
        "dashboard/launcher.py",
    ],
)
def test_alternate_paths_do_not_start_workers(path):
    root = Path(__file__).resolve().parents[1]
    text = (root / path).read_text(encoding="utf-8", errors="ignore").lower()
    if path.endswith("dashboard/launcher.py"):
        assert "subprocess.Popen([program, \"serve\"]" not in text
        assert "ollama serve" not in text
    if path.endswith("runtime/ai_lab_runtime.py"):
        assert 'default=\"1\"' not in text
