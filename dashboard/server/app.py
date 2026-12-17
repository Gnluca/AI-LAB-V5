"""Canonical AI-LAB API entrypoint."""
from __future__ import annotations

from fastapi.middleware.cors import CORSMiddleware

from ai_lab_config import settings
from server.server import app

app.title = "AI-LAB"
app.version = settings.version
# The consolidated server owns the routes; this middleware applies the canonical policy.
app.user_middleware.clear()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.app:app", host=settings.host, port=settings.port, reload=False)
