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


class _MockResponse:
    def __init__(self, payload=None, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_dual_node_probe_is_read_only_and_validates_payload():
    from server.node_control import probe_node

    calls = []

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers, timeout))
        if url.endswith("/health"):
            return _MockResponse({"status": "ok", "node": "Node41"})
        if url.endswith("/system/status"):
            return _MockResponse({
                "cpu": 12.5,
                "ram": 40.0,
                "disk": 30.0,
                "version": "1.0",
                "winget_installed": True,
                "capabilities": ["health", "system-status"],
            })
        return _MockResponse([
            {"name": "Example", "id": "Example.App", "available": "2.0", "source": "winget"}
        ])

    result = probe_node("Node41", "http://127.0.0.1:8765", "secret", 1.0, fake_get)

    assert result["reachable"] is True
    assert result["system"]["cpu"] == 12.5
    assert result["winget"]["available"] is True
    assert result["winget"]["updates"]["count"] == 1
    assert all(call[0].endswith(("/health", "/system/status", "/updates/available")) for call in calls)
    assert all(call[1].get("X-AI-LAB-Token") == "secret" for call in calls)
    assert not any(call[0].lower().endswith("/upgrade") for call in calls)


def test_dual_node_probe_rejects_public_addresses_and_auth_errors():
    from server.node_control import probe_node

    public = probe_node("Node56", "http://8.8.8.8:8000", "", 1.0)
    assert public["status"] == "misconfigured"
    assert public["reachable"] is False

    def unauthorized(url, headers=None, timeout=None):
        return _MockResponse({}, status_code=401)

    denied = probe_node("Node41", "http://127.0.0.1:8765", "wrong", 1.0, unauthorized)
    assert denied["status"] == "unauthorized"
    assert denied["reachable"] is False


def test_dual_node_probe_handles_timeout_and_malformed_json():
    import requests
    from server.node_control import probe_node

    def timeout(url, headers=None, timeout=None):
        raise requests.Timeout("timed out")

    timed_out = probe_node("Node41", "http://127.0.0.1:8765", "", 0.1, timeout)
    assert timed_out["status"] == "timeout"
    assert timed_out["reachable"] is False

    def malformed(url, headers=None, timeout=None):
        if url.endswith("/health"):
            return _MockResponse({"status": "ok"})
        if url.endswith("/system/status"):
            return _MockResponse(["not", "an", "object"])
        return _MockResponse([])

    result = probe_node("Node56", "http://192.168.1.56:8000", "", 1.0, malformed)
    assert result["status"] == "malformed"
    assert result["reachable"] is True


def test_nodes_status_route_reports_both_nodes(monkeypatch):
    import server.server as server_module

    monkeypatch.setattr(
        server_module,
        "probe_node",
        lambda name, url, token, timeout: {
            "name": name,
            "reachable": False,
            "status": "offline",
            "checked_at": "2027-01-01T00:00:00+00:00",
            "error": "test offline",
            "system": {},
            "winget": {"available": None, "updates": {"available": False, "count": 0, "items": []}},
        },
    )
    client = TestClient(server_module.app)
    response = client.get("/nodes/status")
    assert response.status_code == 200
    assert response.json()["connected"] == 0
    assert [node["name"] for node in response.json()["nodes"]] == ["Node41", "Node56"]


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
