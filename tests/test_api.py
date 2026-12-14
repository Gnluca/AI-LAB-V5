from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from src.control_center.dashboard_api import DashboardAPI, MAX_BODY_BYTES, create_server


@pytest.fixture
def api(center) -> DashboardAPI:
    center.start()
    return DashboardAPI(center)


def call(api: DashboardAPI, method: str, path: str, body=None, headers=None):
    raw = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    status, payload, extra = api.handle(method, path, raw, headers)
    return status, payload, extra


# -------------------------------------------------------------------- health
def test_health_ok_and_503_when_stopped(center):
    api = DashboardAPI(center)
    status, body, _ = call(api, "GET", "/api/health")
    assert status == 503 and body["status"] == "STOPPED"
    center.start()
    status, body, _ = call(api, "GET", "/api/health")
    assert status == 200 and body["components"]["control_center"] is True


def test_status_has_ollama_gpu_and_refresh(api, helpers, ollama):
    helpers.wait_for(lambda: api.center.state.last_check is not None)
    status, body, _ = call(api, "GET", "/api/status")
    assert status == 200
    assert body["status"] == "OK" and body["gpu_name"] and body["ollama_models"] == 2
    assert body["vram_total_mb"] == 12282 and body["cuda_version"] == "12.5"
    ollama.online = False
    assert call(api, "GET", "/api/status")[1]["ollama"] is True
    assert call(api, "GET", "/api/status?refresh=true")[1]["ollama"] is False


# -------------------------------------------------------------------- ollama
def test_ollama_models_online_and_offline(api, ollama):
    status, body, _ = call(api, "GET", "/api/ollama/models")
    assert status == 200 and body["count"] == 2 and body["models"][0]["name"] == "llama3.2:3b"
    assert body["loaded"][0]["name"] == "llama3.2:3b"
    ollama.online = False
    status, body, _ = call(api, "GET", "/api/ollama/models")
    assert status == 503 and body["error"]["code"] == "ollama_unreachable"


# --------------------------------------------------------------------- cycle
def test_cycle_run_async_then_poll_task(api, helpers):
    status, body, extra = call(api, "POST", "/api/cycle/run", {"query": "database SQLite"})
    assert status == 202 and extra["Location"] == f"/api/task/{body['task_id']}"
    assert helpers.wait_for(lambda: call(api, "GET", extra["Location"])[1]["status"] == "completed")
    _, task, _ = call(api, "GET", extra["Location"])
    assert task["result"]["status"] == "completed" and list(task["result"]["phases"])[0] == "observe"


def test_cycle_run_wait_returns_result_inline(api):
    status, body, _ = call(api, "POST", "/api/cycle/run", {"query": "database SQLite", "wait": True})
    assert status == 200 and body["status"] == "completed" and body["result"]["phases"]["memory"]["status"] == "ok"


def test_cycle_run_generate(api, ollama):
    status, body, _ = call(api, "POST", "/api/cycle/run",
                           {"query": "Quale database SQLite?", "generate": True, "wait": True, "model": "qwen2.5:7b"})
    assert status == 200 and ollama.generate_calls[0][0] == "qwen2.5:7b"


def test_cycle_run_empty_body_is_valid_health_cycle(api):
    status, body, _ = call(api, "POST", "/api/cycle/run", None)
    assert status == 202 and body["status"] in {"queued", "running", "completed"}


def test_cycle_run_conflict_when_stopped(center):
    status, body, _ = call(DashboardAPI(center), "POST", "/api/cycle/run", {})
    assert status == 409 and body["error"]["code"] == "not_running"


@pytest.mark.parametrize("payload", [
    {"query": 5}, {"generate": "yes"}, {"wait": 1}, {"generate": True}, {"model": ""}, {"query": "x" * 5000},
])
def test_cycle_run_validation(api, payload):
    assert call(api, "POST", "/api/cycle/run", payload)[0] == 400


def test_task_not_found_and_bad_id(api):
    assert call(api, "GET", "/api/task/deadbeef")[0] == 404
    assert call(api, "GET", "/api/task/../etc/passwd")[0] == 404


# ------------------------------------------------------------- memory / rag
def test_memory_store_persists_and_is_used(api, memory):
    status, body, _ = call(api, "POST", "/api/memory/store", {"key": "nota", "value": {"x": [1, 2]}, "tags": ["a"]})
    assert status == 201 and body == {"stored": True, "key": "nota"}
    assert memory.get("nota") == {"x": [1, 2]} and memory.search("nota")[0]["tags"] == ["a"]


@pytest.mark.parametrize("payload", [
    {}, {"key": "k"}, {"value": 1}, {"key": "", "value": 1}, {"key": 3, "value": 1},
    {"key": "k", "value": 1, "tags": "x"}, {"key": "k" * 300, "value": 1},
])
def test_memory_store_validation(api, payload):
    assert call(api, "POST", "/api/memory/store", payload)[0] == 400


def test_memory_store_503_when_not_wired(make_center):
    center = make_center(memory_manager=None)
    center.start()
    status, body, _ = call(DashboardAPI(center), "POST", "/api/memory/store", {"key": "k", "value": 1})
    assert status == 503 and body["error"]["code"] == "memory_unavailable"


def test_rag_search_returns_ranked_chunks(api):
    status, body, _ = call(api, "POST", "/api/rag/search", {"query": "Quale database SQLite usa AI-LAB Studio?"})
    assert status == 200 and body["count"] >= 1 and body["results"][0]["source"] == "README.md"
    assert body["documents_indexed"] == 2


def test_rag_search_validation_and_unavailable(api, make_center):
    assert call(api, "POST", "/api/rag/search", {})[0] == 400
    assert call(api, "POST", "/api/rag/search", {"query": "x", "top_k": 0})[0] == 400
    assert call(api, "POST", "/api/rag/search", {"query": "x", "project_id": "1"})[0] == 400
    center = make_center(rag_service=None)
    center.start()
    status, body, _ = call(DashboardAPI(center), "POST", "/api/rag/search", {"query": "x"})
    assert status == 503 and body["error"]["code"] == "rag_unavailable"


# ------------------------------------------------------------ errori / auth
def test_unknown_route_wrong_method_bad_json(api):
    assert call(api, "GET", "/api/nope")[0] == 404
    status, body, _ = call(api, "GET", "/api/cycle/run")
    assert status == 405 and "POST" in body["error"]["message"]
    assert call(api, "POST", "/api/health")[0] == 405
    assert call(api, "POST", "/api/memory/store", b"{not json")[0] == 400
    assert call(api, "POST", "/api/memory/store", b"[1,2]")[0] == 400


def test_internal_errors_do_not_leak_details(api):
    api.center.status = lambda refresh=False: (_ for _ in ()).throw(RuntimeError("segreto interno"))
    status, body, _ = call(api, "GET", "/api/status")
    assert status == 500 and "segreto" not in json.dumps(body)


def test_bearer_token_protects_everything_but_health(center):
    center.start()
    api = DashboardAPI(center, token="s3cret")
    assert call(api, "GET", "/api/health")[0] == 200
    assert call(api, "GET", "/api/status")[0] == 401
    assert call(api, "GET", "/api/status", headers={"Authorization": "Bearer wrong"})[0] == 401
    assert call(api, "GET", "/api/status", headers={"authorization": "Bearer s3cret"})[0] == 200
    assert call(api, "POST", "/api/memory/store", {"key": "k", "value": 1})[0] == 401


# ------------------------------------------------- HTTP reale (socket, porta 0)
@pytest.fixture
def http(center):
    center.start()
    server = create_server(center, port=0, token=None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    yield base
    server.shutdown()
    server.server_close()


def fetch(url, method="GET", body=None, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"null"), resp.headers
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"null"), err.headers


def test_http_end_to_end_like_postman(http, helpers):
    status, body, headers = fetch(f"{http}/api/health")
    assert status == 200 and headers["Content-Type"].startswith("application/json")

    status, body, _ = fetch(f"{http}/api/memory/store", "POST", {"key": "k", "value": "v"})
    assert status == 201

    status, body, headers = fetch(f"{http}/api/cycle/run", "POST", {"query": "database SQLite"})
    assert status == 202 and headers["Location"].endswith(body["task_id"])
    assert helpers.wait_for(lambda: fetch(f"{http}/api/task/{body['task_id']}")[1]["status"] == "completed")

    status, body, _ = fetch(f"{http}/api/rag/search", "POST", {"query": "database SQLite"})
    assert status == 200 and body["count"] >= 1
    assert fetch(f"{http}/api/ollama/models")[1]["count"] == 2
    assert fetch(f"{http}/api/missing")[0] == 404
    assert fetch(f"{http}/api/rag/search", "POST", b"xx")[0] == 400


def test_http_options_preflight_and_oversized_body(http):
    req = urllib.request.Request(f"{http}/api/status", method="OPTIONS")
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.status == 204 and resp.headers["Access-Control-Allow-Methods"]
    status, body, _ = fetch(f"{http}/api/memory/store", "POST", b"x" * (MAX_BODY_BYTES + 1))
    assert status == 413
