"""Root/heartbeat, node probing, identity sync and the fixes found in the audit."""
import importlib
import json
import sys

import pytest
import requests

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def load(monkeypatch):
    """Import a fresh server module with the given node environment."""
    def _load(**env):
        for key in ("AI_LAB_NODE_ID", "AI_LAB_NODE_ROLE", "AI_LAB_NODE_TOKEN", "AI_LAB_NODE56_URL", "AI_LAB_PRIMARY_URL"):
            monkeypatch.delenv(key, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        for name in [m for m in sys.modules if m in ("ai_lab_config", "server.server", "server.app", "server")]:
            del sys.modules[name]
        return importlib.import_module("server.server")
    return _load


class Resp:
    def __init__(self, code=200, data=None, bad_json=False):
        self.status_code, self._data, self._bad = code, data, bad_json

    def json(self):
        if self._bad:
            raise ValueError("no json")
        return self._data


def identity(node="node56", **kw):
    return {"service": "AI-LAB", "node_id": node, "role": "secondary", "status": "online", "version": "7.2.0", **kw}


def test_root_returns_identity_for_probes_and_redirects_browsers(load):
    srv = load(AI_LAB_NODE_ID="node56", AI_LAB_NODE_ROLE="secondary")
    client = TestClient(srv.app)
    body = client.get("/", follow_redirects=False)
    assert body.status_code == 200
    data = body.json()
    assert data["service"] == "AI-LAB" and data["node_id"] == "node56" and data["status"] == "online"
    assert data["role"] == "secondary" and data["primary_url"].endswith(":8000") and data["uptime_seconds"] >= 0
    browser = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"}, follow_redirects=False)
    assert browser.status_code == 307 and browser.headers["location"] == "/dashboard/"


def test_primary_identity_has_no_primary_url(load):
    srv = load()
    assert TestClient(srv.app).get("/").json()["primary_url"] is None


def test_probe_node_online_requires_valid_identity(load, monkeypatch):
    srv = load()
    seen = {}

    def fake_get(url, **kw):
        seen["url"], seen["kw"] = url, kw
        return Resp(200, identity())

    monkeypatch.setattr(srv.requests, "get", fake_get)
    result = srv.probe_node("http://192.168.1.56:8000", "node56")
    assert result["status"] == "online" and result["node_id"] == "node56" and seen["url"] == "http://192.168.1.56:8000/"
    assert seen["kw"]["allow_redirects"] is False


@pytest.mark.parametrize("response,expected", [
    (Resp(200, identity(node="node99")), "unverified"),              # another node answers on that IP
    (Resp(200, {"hello": "world"}), "unverified"),                   # some other web service
    (Resp(200, identity(status="starting")), "unverified"),
    (Resp(200, bad_json=True), "unverified"),
    (Resp(307, None), "unverified"),                                  # old root: redirect only
    (Resp(503, None), "error"),
])
def test_probe_node_does_not_overreport(load, monkeypatch, response, expected):
    srv = load()
    monkeypatch.setattr(srv.requests, "get", lambda *a, **k: response)
    assert srv.probe_node("http://x:8000", "node56")["status"] == expected


def test_probe_node_offline_on_network_error(load, monkeypatch):
    srv = load()

    def boom(*a, **k):
        raise requests.ConnectTimeout("t")

    monkeypatch.setattr(srv.requests, "get", boom)
    result = srv.probe_node("http://192.168.1.56:8000", "node56")
    assert result["status"] == "offline" and result["error"] == "ConnectTimeout"


def test_node41_reports_node56_live_not_hardcoded(load, monkeypatch):
    srv = load(AI_LAB_NODE_ID="node41")
    client = TestClient(srv.app)
    monkeypatch.setattr(srv.requests, "get", lambda *a, **k: Resp(200, identity()))
    assert client.get("/network/node56").json()["status"] == "online"
    assert client.get("/agent/labmanager/nodes").json() == {"Node41": "ONLINE", "Node56": "ONLINE"}
    lab = client.get("/network/lab").json()
    assert lab["status"] == "online" and lab["legacy_node"]["status"] == "online"

    def boom(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(srv.requests, "get", boom)
    assert client.get("/agent/labmanager/nodes").json() == {"Node41": "ONLINE", "Node56": "OFFLINE"}
    lab = client.get("/network/lab").json()
    assert lab["status"] == "degraded" and lab["legacy_node"]["status"] == "offline"
    nodes = client.get("/agent/network/discover").json()["nodes"]
    assert [(n["node_id"], n["status"]) for n in nodes] == [("node41", "online"), ("node56", "offline")]
    assert nodes[1]["ip"] == "192.168.1.56"


def test_node56_sees_node41_through_primary_url(load, monkeypatch):
    srv = load(AI_LAB_NODE_ID="node56", AI_LAB_PRIMARY_URL="http://10.0.0.1:8000")
    monkeypatch.setattr(srv.requests, "get", lambda url, **k: Resp(200, identity("node41")) if "10.0.0.1" in url else Resp(500))
    states = srv.node_states()
    assert states["node56"]["local"] is True and states["node41"]["status"] == "online"


def test_network_scan_uses_real_state(load, monkeypatch):
    srv = load(AI_LAB_NODE_ID="node41")
    monkeypatch.setattr(srv.requests, "get", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    scan = TestClient(srv.app).get("/network/scan").json()
    assert scan["connected_nodes"] == 2 and scan["online_nodes"] == 1   # only the local node


def test_sync_identity_stores_payload_and_enforces_token(load, tmp_path, monkeypatch):
    srv = load(AI_LAB_NODE_ID="node56", AI_LAB_NODE_TOKEN="s3cret")
    monkeypatch.setattr(srv, "DATA_DIR", tmp_path)
    client = TestClient(srv.app)
    payload = {"node": "NODE41", "role": "PRIMARY", "ip": "192.168.1.41"}
    assert client.post("/sync/identity", json=payload).status_code == 401
    assert client.post("/sync/identity", json=payload, headers={"X-AI-LAB-Token": "bad"}).status_code == 401
    ok = client.post("/sync/identity", json=payload, headers={"X-AI-LAB-Token": "s3cret"})
    assert ok.status_code == 200 and ok.json()["status"] == "accepted"
    assert json.loads((tmp_path / "primary_identity.json").read_text())["node"] == "NODE41"
    assert client.post("/sync/identity", json={"node": ""}, headers={"X-AI-LAB-Token": "s3cret"}).status_code == 422


def test_sync_identity_open_when_no_token_configured(load, tmp_path, monkeypatch):
    srv = load(AI_LAB_NODE_ID="node56")
    monkeypatch.setattr(srv, "DATA_DIR", tmp_path)
    assert TestClient(srv.app).post("/sync/identity", json={"node": "NODE41"}).status_code == 200


def test_worker_execute_does_not_fake_success(load):
    srv = load(AI_LAB_NODE_ID="node56")
    result = TestClient(srv.app).post("/worker/execute", json={"task": "node_sync"}).json()
    assert result["status"] == "unavailable" and result["node"] == "node56"
    assert TestClient(srv.app).post("/worker/execute", json={}).status_code == 422


@pytest.mark.parametrize("name", ["../evil", "..\\evil", "a/b", "", ".hidden", "x" * 65, "a b"])
def test_factory_create_rejects_path_traversal(load, name):
    srv = load()
    assert TestClient(srv.app).post("/factory/create", json={"name": name, "type": "t"}).status_code == 422


def test_registries_resolve_to_real_files(load):
    client = TestClient(load().app)
    assert client.get("/knowledge/stats").json()["total_entities"] > 0
    assert client.get("/registry/node41").json().get("node_id") == "node41"
    assert client.get("/registry/node56").json().get("node_id") == "node56"
    assert client.get("/registry/nodes").json()["status"] == "online"
    assert len(client.get("/agenda").json()) > 0


def test_runtime_entrypoint_imports_the_app_object(load):
    load()  # purge cached server modules so server.app can configure a fresh, not-yet-started app
    sys.modules.pop("server.app", None)
    import runtime.ai_lab_runtime as rt
    from fastapi import FastAPI

    assert callable(rt.main)
    from server.app import app
    assert isinstance(app, FastAPI)


# Deployment-specific modules that nothing imports yet; migrate them before using them.
KNOWN_RESIDUAL = {
    "diagnostics.py", "database/chat.py", "deployment/deploy_manager.py", "framework/tool/generate_node56_fingerprint.py",
    "identity/export_identity.py", "projects/NetworkAgent/settings.py", "server/database.py", "server/inventory.py",
    "server/memory.py",
}


def test_no_hardcoded_drive_paths_in_active_code():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    skip = {"legacy", "framework/runtime", ".venv", "_rimossi/"}
    offenders = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        if any(rel.startswith(s) for s in skip) or rel.startswith("tests/") or rel in KNOWN_RESIDUAL:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "E:/AI-Server" in text or "E:\\AI-Server" in text or 'disk_usage("E:' in text:
            offenders.append(rel)
    assert not offenders, offenders
