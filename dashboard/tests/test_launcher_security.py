"""Single launcher, configuration checks, write token and process list."""
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
from fastapi import Depends, FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import launcher  # noqa: E402
from server.security import make_write_guard  # noqa: E402


def test_validate_config():
    assert launcher.validate_config({"AI_LAB_PORT": "8000"}) == []
    bad = {"AI_LAB_PORT": "abc", "OLLAMA_URL": "localhost:11434", "AI_LAB_NODE_ID": "x"}
    assert len(launcher.validate_config(bad)) == 3


def test_env_file_does_not_override(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_LAB_PORT", "9000")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    (tmp_path / ".env").write_text("AI_LAB_PORT=1\nOLLAMA_MODEL=qwen2.5:7b\n", encoding="utf-8")
    launcher.load_env(tmp_path / ".env")
    assert launcher.os.environ["AI_LAB_PORT"] == "9000"
    assert launcher.os.environ.pop("OLLAMA_MODEL") == "qwen2.5:7b"


def test_remote_writes_need_token():
    app = FastAPI(dependencies=[Depends(make_write_guard(SimpleNamespace(api_token="s3", node_token="")))])
    app.post("/x")(lambda: {})
    app.get("/x")(lambda: {})
    remote = TestClient(app, client=("192.168.1.9", 1))
    assert remote.get("/x").status_code == 200
    assert remote.post("/x").status_code == 401
    assert remote.post("/x", headers={"X-AI-LAB-Token": "s3"}).status_code == 200
    assert TestClient(app, client=("127.0.0.1", 1)).post("/x").status_code == 200


def test_process_list():
    import server.server as srv

    names = [p["name"] for p in TestClient(srv.app).get("/control/processes").json()["processes"]]
    assert {"API", "Master Loop", "Ollama", "Worker", "Node41", "Node56"} <= set(names)


def test_run_once_completes_a_cycle(monkeypatch):
    from runtime import master_loop

    monkeypatch.setattr(master_loop, "run_cycle", lambda: {"status": "success"})
    monkeypatch.setattr(master_loop, "STATE_FILE", master_loop.STATE_FILE.with_name("test_state.tmp.json"))
    loop = master_loop.MasterLoop(status_file=master_loop.STATE_FILE.with_name("test_status.tmp.json"))
    assert loop.run_once()["result"]["status"] == "success"
    master_loop.STATE_FILE.unlink()
    loop.status_file.unlink()
