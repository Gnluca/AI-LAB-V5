from __future__ import annotations

import io
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import uploads


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_LAB_DATA_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(uploads.router)
    return TestClient(app)


def send(client, name, data, headers=None):
    return client.post(
        "/api/uploads",
        params={"name": name},
        content=data,
        headers=headers if headers is not None else {"X-AI-LAB-Control": "1"},
    )


def zip_bytes():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", "safe")
    return buffer.getvalue()


def test_upload_and_no_overwrite(client, tmp_path):
    assert send(client, "note.md", b"hello").status_code == 201
    assert send(client, "note.md", b"again").json()["name"] == "note (2).md"
    assert (tmp_path / "uploads" / "note.md").read_bytes() == b"hello"
    assert len(client.get("/api/uploads").json()["files"]) == 2


@pytest.mark.parametrize("extension", [".zip", ".txt", ".md", ".py", ".html"])
def test_supported_file_types_upload_and_download(client, extension):
    content = zip_bytes() if extension == ".zip" else b"plain text"
    uploaded = send(client, f"document{extension}", content)
    assert uploaded.status_code == 201
    response = client.get(f"/api/uploads/{uploaded.json()['name']}")
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_rejected_uploads(client, tmp_path):
    assert send(client, "x.exe", b"x").status_code == 415
    assert send(client, "x.py", b"\xff").status_code == 422
    assert send(client, "x.zip", b"notzip").status_code == 422
    assert send(client, "x.py", b"print(1)", headers={}).status_code == 403
    assert not (tmp_path / "uploads").exists() or not list((tmp_path / "uploads").iterdir())


def test_zip_path_traversal_rejected(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.txt", "x")
    assert send(client, "unsafe.zip", buffer.getvalue()).status_code == 422


def test_upload_limit(client, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_BYTES", 4)
    assert send(client, "large.txt", b"12345").status_code == 413


def test_remote_upload_and_download_rejected(client):
    headers = {"Host": "evil.example", "X-AI-LAB-Control": "1"}
    assert send(client, "x.md", b"x", headers=headers).status_code == 403
    assert client.get("/api/uploads/x.md", headers={"Host": "evil.example"}).status_code == 403


def test_download_path_traversal_rejected(client, tmp_path):
    (tmp_path / "private.md").write_text("private", encoding="utf-8")
    assert client.get("/api/uploads/%2E%2E%2Fprivate.md").status_code == 404


def test_canonical_dashboard_serves_upload_api(tmp_path, monkeypatch):
    from server.server import app

    monkeypatch.setenv("AI_LAB_DATA_DIR", str(tmp_path))
    client = TestClient(app)
    dashboard = client.get("/dashboard/")
    assert dashboard.status_code == 200
    assert 'id="upload-file"' in dashboard.text

    uploaded = send(client, "notes.txt", b"project notes")
    assert uploaded.status_code == 201
    downloaded = client.get(f"/api/uploads/{uploaded.json()['name']}")
    assert downloaded.status_code == 200
    assert downloaded.content == b"project notes"
