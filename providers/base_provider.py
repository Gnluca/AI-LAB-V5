"""Interfaccia ufficiale `LLMProvider` per tutti i provider LLM di AI-LAB-Studio."""

from __future__ import annotations

import abc
import logging
from typing import Any

logger = logging.getLogger(__name__)


class LLMProviderError(RuntimeError):
    """Eccezione sollevata per errori di configurazione o esecuzione di un provider."""


class LLMProvider(abc.ABC):
    """Contratto astratto ufficiale per provider LLM locali e remoti."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Restituisce il nome identificativo del provider."""

    @abc.abstractmethod
    def is_available(self) -> bool:
        """Verifica se il provider è configurato e potenzialmente raggiungibile."""

    @abc.abstractmethod
    def generate(
        self,
        prompt: str,
        model: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        """Esegue una generazione sincrona a partire da un prompt."""

    async def agenerate(
        self,
        prompt: str,
        model: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        """Esegue una generazione asincrona delegando a `generate` per compatibilità."""
        logger.debug("agenerate invocato su provider '%s'", self.provider_name)
        return self.generate(prompt=prompt, model=model, options=options)