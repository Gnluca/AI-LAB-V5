"""Entrypoint FastAPI canonico; gestisce MasterLoop tramite lifespan."""
from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread

from fastapi.middleware.cors import CORSMiddleware
from ai_lab_config import settings
from server.server import app

LOG = logging.getLogger("ai_lab.runtime")
ROOT = Path(__file__).resolve().parent.parent
PROFILE = os.getenv("AI_LAB_PROFILE", "production").strip().lower()
if PROFILE not in ("production", "staging"):
    raise ValueError("AI_LAB_PROFILE non valido")
STATE_DIR = Path(os.getenv("AI_LAB_STATE_DIR", str(ROOT / "data" if PROFILE == "production" else ROOT / "data" / PROFILE))).resolve()
# Per la produzione usare i dati canonici. Lo staging non avvia il loop per default.
LOOP_ENABLED = os.getenv("AI_LAB_MASTER_LOOP_ENABLED", "1" if PROFILE == "production" else "0").lower() in {"1", "true", "yes", "on"}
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

_original_lifespan = app.router.lifespan_context
_runtime: dict[str, object] = {"loop": None, "thread": None, "message": "not_started"}


def _read_state() -> dict:
    state_file = STATE_DIR / "master_loop_state.json"
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


@app.get("/runtime/cycle-health")
def cycle_health() -> dict:
    """Stato ATTUALE del thread, senza usare il vecchio flag online del report."""
    thread = _runtime["thread"]
    running = isinstance(thread, Thread) and thread.is_alive()
    state = _read_state()
    return {
        "profile": PROFILE,
        "enabled": LOOP_ENABLED,
        "thread_alive": running,
        "status": state.get("status", "not_started") if running else ("disabled" if not LOOP_ENABLED else "not_running"),
        "state_timestamp": state.get("timestamp"),
        "cycle": state.get("cycle"),
        "detail": _runtime["message"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@asynccontextmanager
async def ai_lab_lifespan(application):
    loop = None
    thread = None
    # Mantieni tutte le fasi startup/shutdown del server originale.
    async with _original_lifespan(application) as original_state:
        if LOOP_ENABLED:
            try:
                from runtime.master_loop import MasterLoop
                loop = MasterLoop()
                thread = Thread(target=loop.run, name=f"ai-lab-master-{PROFILE}", daemon=True)
                _runtime.update(loop=loop, thread=thread, message="started")
                thread.start()
                LOG.info("MasterLoop avviato per profilo %s", PROFILE)
            except Exception as exc:
                _runtime.update(loop=None, thread=None, message=f"startup_error: {exc}")
                LOG.exception("Impossibile avviare MasterLoop")
        else:
            _runtime["message"] = "disabled_by_configuration"
        try:
            yield original_state
        finally:
            if loop is not None:
                loop.stop()
            if thread is not None:
                thread.join(timeout=10)
                if thread.is_alive():
                    LOG.warning("MasterLoop non terminato entro il timeout: verificare run_cycle()")
            _runtime.update(loop=None, thread=None, message="stopped")


app.router.lifespan_context = ai_lab_lifespan

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "server.app:app",
        host=os.getenv("AI_LAB_HOST", settings.host),
        port=int(os.getenv("AI_LAB_PORT", str(settings.port))),
        reload=False,
        workers=1,
    )
