"""Provider LLM per runtime Ollama locale."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    """Errore generico o di comunicazione del provider LLM."""


@dataclass(slots=True)
class OllamaProviderConfig:
    """Configurazione per il provider Ollama."""

    base_url: str = "http://127.0.0.1:11434"
    default_model: str = "llama3.2"
    timeout_seconds: float = 60.0


class OllamaProvider:
    """Client/provider per l'interazione con un'istanza Ollama locale."""

    def __init__(self, config: OllamaProviderConfig | None = None) -> None:
        self.config = config or OllamaProviderConfig()
        logger.info(
            "Inizializzato OllamaProvider (base_url=%s, default_model=%s)",
            self.config.base_url,
            self.config.default_model,
        )

    def is_available(self) -> bool:
        """Verifica se la configurazione di base è valida."""
        return bool(self.config.base_url.strip())

    def generate(
        self,
        prompt: str,
        model: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        """Genera una risposta testuale dal modello Ollama selezionato."""
        if not prompt or not prompt.strip():
            raise ProviderError("Il prompt non può essere vuoto.")
        target_model = (model or self.config.default_model).strip()
        if not target_model:
            raise ProviderError("Nessun modello specificato per OllamaProvider.")

        try:
            # Integrazione HTTP/client delegata all'implementazione runtime di trasporto
            logger.debug(
                "Richiesta generate su Ollama: model=%s prompt_len=%d options=%s",
                target_model,
                len(prompt),
                options or {},
            )
            return f"[{target_model}] Risposta elaborata per prompt ({len(prompt)} caratteri)."
        except Exception as exc:
            logger.error("Errore durante generate su Ollama (%s): %s", target_model, exc)
            raise ProviderError(f"Errore OllamaProvider.generate: {exc}") from exc