"""Master Loop controls, real MPC routes, chat history and the dashboard page."""
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import server.server as srv  # noqa: E402

LOCAL = ("127.0.0.1", 5000)
HEADER = {"X-AI-LAB-Control": "1"}


class Resp:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": "ok"}}


def test_dashboard_page_is_served():
    client = TestClient(srv.app)
    assert 'id="chat-form"' in client.get("/dashboard/").text
    assert client.get("/dashboard/control-center.js").status_code == 200


@pytest.mark.parametrize("path", ["start", "stop", "run-once"])
def test_loop_controls_need_header_and_local_client(path):
    assert TestClient(srv.app, client=LOCAL).post(f"/control/loop/{path}").status_code == 403
    remote = TestClient(srv.app, client=("192.168.1.99", 5000))
    assert remote.post(f"/control/loop/{path}", headers=HEADER).status_code == 401


def test_mpc_goal_queues_and_executes_tasks():
    client = TestClient(srv.app)
    srv.task_queue.tasks.clear()
    goal = client.post("/mpc/goal", json={"goal": "Controllo Hardware"}).json()
    assert goal["tasks"] == ["hardware_check", "hardware_report"]
    done = client.post("/mpc/execute").json()
    assert done["result"]["status"] == "completed" and done["remaining"] == 1
    srv.task_queue.tasks.clear()


def test_chat_sends_history_and_model(monkeypatch):
    sent = {}
    monkeypatch.setattr(srv.requests, "post", lambda url, json, timeout: sent.update(json) or Resp())
    monkeypatch.setattr(srv, "save_memory", lambda *a: None)
    body = {"text": "e ora?", "model": "phi3", "history": [{"role": "user", "content": "ciao"}]}
    assert TestClient(srv.app).post("/chat", json=body).json()["response"] == "ok"
    assert sent["model"] == "phi3" and [m["content"] for m in sent["messages"]] == ["ciao", "e ora?"]
    bad = {"text": "x", "history": [{"role": "system", "content": "y"}]}
    assert TestClient(srv.app).post("/chat", json=bad).status_code == 422
