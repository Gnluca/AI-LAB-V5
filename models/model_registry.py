"""Modelli di dominio per la registrazione e gestione dei modelli LLM."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


class ModelRegistryError(ValueError):
    """Errore di validazione o operazione sul registro modelli."""


@dataclass(slots=True)
class ModelSpec:
    """Specifica descrittiva di un modello LLM locale o remoto."""

    model_id: str
    provider: str
    display_name: str
    context_length: int = 4096
    supports_tools: bool = False
    path_or_tag: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.model_id.strip():
            raise ModelRegistryError("Il campo 'model_id' non può essere vuoto.")
        if not self.provider.strip():
            raise ModelRegistryError("Il campo 'provider' non può essere vuoto.")
        if self.context_length <= 0:
            raise ModelRegistryError("Il campo 'context_length' deve essere maggiore di zero.")


@dataclass(slots=True)
class ModelRegistry:
    """Registro in-memory delle specifiche modello senza dipendenze da layer superiori."""

    _models: dict[str, ModelSpec] = field(default_factory=dict)

    def register(self, spec: ModelSpec) -> None:
        """Registra o aggiorna una specifica modello."""
        if not isinstance(spec, ModelSpec):
            raise ModelRegistryError("Attesa un'istanza di ModelSpec.")
        self._models[spec.model_id] = spec
        logger.info("Modello registrato: id=%s provider=%s", spec.model_id, spec.provider)

    def unregister(self, model_id: str) -> bool:
        """Rimuove un modello dal registro se presente."""
        removed = self._models.pop(model_id, None)
        if removed is None:
            logger.warning("Tentativo di rimuovere un modello non presente: %s", model_id)
            return False
        logger.info("Modello rimosso dal registro: %s", model_id)
        return True

    def get(self, model_id: str) -> ModelSpec | None:
        """Restituisce la specifica di un modello o None se non registrato."""
        return self._models.get(model_id)

    def list_models(self, provider: str | None = None) -> list[ModelSpec]:
        """Restituisce l'elenco dei modelli, filtrato opzionalmente per provider."""
        values = list(self._models.values())
        if provider is not None:
            return [m for m in values if m.provider == provider]
        return values