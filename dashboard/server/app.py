"""Canonical AI-LAB API entrypoint. Routes and middleware live in server/server.py."""
from __future__ import annotations

from ai_lab_config import settings
from server.server import app

app.title = "AI-LAB"
app.version = settings.version


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.app:app", host=settings.host, port=settings.port, reload=False)
