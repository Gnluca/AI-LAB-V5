"""Entrypoint dell'applicazione API (FastAPI) per AI-LAB-Studio."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class ApiConfigurationError(RuntimeError):
    """Sollevata quando l'inizializzazione dell'API incontra un errore."""


def create_app(
    chat_service: Any | None = None,
    conversation_service: Any | None = None,
) -> Any:
    """Crea e configura l'istanza FastAPI delegando la logica al layer `services`.

    Importa esclusivamente da `services` (mai da `database` o `providers`).
    """
    try:
        from fastapi import FastAPI
    except ImportError as exc:
        logger.error("FastAPI non installato nell'ambiente Python: %s", exc)
        raise ApiConfigurationError("FastAPI non disponibile; installare il pacchetto 'fastapi'.") from exc

    try:
        from services.chat_service import ChatService  # type: ignore[import-not-found]
        from services.conversation_service import ConversationService  # type: ignore[import-not-found]
    except Exception as exc:
        logger.warning("Impossibile importare i servizi da 'services': %s", exc)
        ChatService = None
        ConversationService = None

    app = FastAPI(
        title="AI-LAB-Studio API",
        version="0.1.0",
        description="API layer delegato ai servizi applicativi.",
    )

    app.state.chat_service = chat_service or (ChatService() if callable(ChatService) else None)
    app.state.conversation_service = conversation_service or (
        ConversationService() if callable(ConversationService) else None
    )

    @app.get("/health")
    async def healthcheck() -> dict[str, str]:
        """Verifica lo stato operativo dell'API e la presenza dei servizi."""
        services_ready = (
            app.state.chat_service is not None or app.state.conversation_service is not None
        )
        return {
            "status": "ok",
            "services_wired": str(services_ready).lower(),
        }

    logger.info("Applicazione FastAPI inizializzata (services_wired=%s).", app.state.chat_service is not None)
    return app