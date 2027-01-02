"""Compatibilita: delega al canonicamente side-effect-free server.app."""
from __future__ import annotations

from ai_lab_config import settings
from server.app import app

app.title = "AI-LAB"
app.version = settings.version
