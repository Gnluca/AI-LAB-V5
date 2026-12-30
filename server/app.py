"""Entrypoint FastAPI canonico; nessun ciclo cognitivo parte all'avvio."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi.middleware.cors import CORSMiddleware
from ai_lab_config import settings
from server.server import app

LOG = logging.getLogger("ai_lab.runtime")
ROOT = Path(__file__).resolve().parent.parent
PROFILE = os.getenv("AI_LAB_PROFILE", "production").strip().lower()
if PROFILE not in ("production", "staging"):
    raise ValueError("AI_LAB_PROFILE non valido")
STATE_DIR = Path(os.getenv("AI_LAB_STATE_DIR", str(ROOT / "data" if PROFILE == "production" else ROOT / "data" / PROFILE))).resolve()
# Il Cognitive Core e i worker sono sempre manuali. Questa variabile e' mantenuta
# soltanto per compatibilita: l'app non avvia mai automaticamente il loop.
LOOP_ENABLED = False
app.title = "AI-LAB"
app.version = settings.version

# Non cancellare middleware originali (autenticazione, logging, sicurezza...).
if not any(m.cls is CORSMiddleware for m in app.user_middleware):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

_runtime: dict[str, object] = {"loop": None, "thread": None, "message": "not_started"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "server.app:app",
        host=os.getenv("AI_LAB_HOST", settings.host),
        port=int(os.getenv("AI_LAB_PORT", str(settings.port))),
        reload=False,
        workers=1,
    )
