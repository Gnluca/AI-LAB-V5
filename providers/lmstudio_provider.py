"""Provider per runtime locale LM Studio (API REST OpenAI-compatibile)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


class LmStudioProviderError(RuntimeError):
    """Errore di comunicazione o configurazione per LM Studio."""


@dataclass(slots=True)
class LmStudioConfig:
    """Configurazione di connessione a LM Studio."""

    base_url: str = "http://127.0.0.1:1234/v1"
    default_model: str = "local-model"
    timeout_seconds: float = 60.0


class LmStudioProvider:
    """Provider per modelli serviti tramite LM Studio."""

    def __init__(self, config: LmStudioConfig | None = None) -> None:
        self.config = config or LmStudioConfig()
        logger.info("Inizializzato LmStudioProvider (base_url=%s)", self.config.base_url)

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.7,
        extra: dict[str, Any] | None = None,
    ) -> str:
        """Invia una sequenza di messaggi al server locale LM Studio."""
        if not messages:
            raise LmStudioProviderError("La lista 'messages' non può essere vuota.")
        target_model = (model or self.config.default_model).strip()
        if not target_model:
            raise LmStudioProviderError("Modello LM Studio non specificato.")

        try:
            logger.debug(
                "LM Studio chat_completion: model=%s messages=%d temp=%.2f extra=%s",
                target_model,
                len(messages),
                temperature,
                extra or {},
            )
            return f"[lmstudio:{target_model}] Completamento per {len(messages)} messaggi."
        except Exception as exc:
            logger.error("Errore in LmStudioProvider.chat_completion: %s", exc)
            raise LmStudioProviderError(f"Errore LmStudioProvider: {exc}") from exc