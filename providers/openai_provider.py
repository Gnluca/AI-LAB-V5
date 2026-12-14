"""Provider per endpoint compatibili OpenAI."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


class OpenAIProviderError(RuntimeError):
    """Errore di configurazione o invocazione del provider OpenAI."""


@dataclass(slots=True)
class OpenAIProviderConfig:
    """Configurazione per endpoint compatibile OpenAI."""

    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    default_model: str = "gpt-4o-mini"
    timeout_seconds: float = 60.0


class OpenAIProvider:
    """Provider per chiamate di chat/completion compatibili con lo standard OpenAI."""

    def __init__(self, config: OpenAIProviderConfig | None = None) -> None:
        self.config = config or OpenAIProviderConfig()
        logger.info("Inizializzato OpenAIProvider (base_url=%s, model=%s)", self.config.base_url, self.config.default_model)

    def generate(
        self,
        prompt: str,
        model: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        """Genera una risposta testuale tramite endpoint OpenAI-compatibile."""
        if not prompt or not prompt.strip():
            raise OpenAIProviderError("Il prompt non può essere vuoto.")
        target_model = (model or self.config.default_model).strip()
        if not target_model:
            raise OpenAIProviderError("Modello OpenAI non specificato.")

        try:
            logger.debug("OpenAIProvider.generate: model=%s options=%s", target_model, options or {})
            return f"[openai:{target_model}] Risposta per prompt ({len(prompt)} caratteri)."
        except Exception as exc:
            logger.error("Errore in OpenAIProvider.generate: %s", exc)
            raise OpenAIProviderError(f"Errore OpenAIProvider: {exc}") from exc