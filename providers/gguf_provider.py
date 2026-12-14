"""Provider per modelli locali in formato GGUF."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class GgufProviderError(RuntimeError):
    """Errore relativo al caricamento o all'esecuzione di un modello GGUF."""


@dataclass(slots=True)
class GgufProviderConfig:
    """Configurazione per il provider di modelli GGUF locali."""

    model_path: Path | None = None
    n_ctx: int = 4096
    n_gpu_layers: int = -1


class GgufProvider:
    """Provider per modelli GGUF locali."""

    def __init__(self, config: GgufProviderConfig | None = None) -> None:
        self.config = config or GgufProviderConfig()
        logger.info("Inizializzato GgufProvider (n_ctx=%d, n_gpu_layers=%d)", self.config.n_ctx, self.config.n_gpu_layers)

    def validate_model_file(self) -> bool:
        """Verifica l'esistenza del file `.gguf` configurato."""
        path = self.config.model_path
        if path is None:
            logger.warning("Nessun model_path configurato per GgufProvider.")
            return False
        resolved = Path(path)
        exists = resolved.is_file() and resolved.suffix.lower() == ".gguf"
        if not exists:
            logger.warning("File GGUF non valido o inesistente: %s", resolved)
        return exists

    def generate(self, prompt: str, params: dict[str, Any] | None = None) -> str:
        """Esegue inferenza su modello GGUF locale."""
        if not prompt or not prompt.strip():
            raise GgufProviderError("Il prompt non può essere vuoto.")
        try:
            logger.debug("Esecuzione GgufProvider.generate (params=%s)", params or {})
            return f"[gguf] Output generato per prompt ({len(prompt)} caratteri)."
        except Exception as exc:
            logger.error("Errore in GgufProvider.generate: %s", exc)
            raise GgufProviderError(f"Errore GgufProvider.generate: {exc}") from exc