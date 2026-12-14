"""Composizione del Control Center in modalità headless (senza Qt)."""

from __future__ import annotations

import logging
from pathlib import Path

from .control_center import ControlCenter

logger = logging.getLogger(__name__)


def build_control_center(
    db_path: str | Path | None = None,
    ollama_url: str | None = None,
    monitor_interval: float = 30.0,
) -> ControlCenter:
    """Crea un ControlCenter collegato a MemoryManager reale e RAG sul database dell'applicazione.

    Se il database o il retriever non sono utilizzabili il servizio parte comunque,
    con ``rag`` = false in /api/status, invece di fallire all'avvio.
    """
    from src.memory.memory_manager import MemoryManager

    retriever, project_id = None, 1
    try:
        from core.paths import DB_PATH
        from core.rag_service import KnowledgeRetriever
        from storage.artifact_repository import ArtifactRepository
        from storage.database import DatabaseManager
        from storage.project_repository import ProjectRepository

        database = DatabaseManager(db_path or DB_PATH)
        database.initialize()
        project_id = ProjectRepository(database).get_or_create_default().id
        retriever = KnowledgeRetriever(ArtifactRepository(database))
    except Exception:  # noqa: BLE001
        logger.exception("RAG non inizializzato: il servizio parte senza retriever")

    return ControlCenter(
        memory_manager=MemoryManager(),
        rag_service=retriever,
        ollama_url=ollama_url,
        monitor_interval=monitor_interval,
        default_project_id=project_id,
    )
