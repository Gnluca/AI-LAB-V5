"""Memoria vettoriale (vector memory) per ricerca per similarità."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


class VectorMemoryError(ValueError):
    """Errore di dimensione o validazione nella vector memory."""


@dataclass(slots=True)
class VectorEntry:
    """Elemento indicizzato con embedding numerico."""

    entry_id: str
    vector: list[float]
    text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class VectorMemory:
    """Indice vettoriale leggero con similarità del coseno."""

    _entries: dict[str, VectorEntry] = field(default_factory=dict)

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        if len(a) != len(b) or not a:
            raise VectorMemoryError("I vettori devono avere la stessa dimensione non nulla.")
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def upsert(self, entry: VectorEntry) -> None:
        """Inserisce o aggiorna un vettore nell'indice."""
        if not entry.entry_id.strip():
            raise VectorMemoryError("entry_id non può essere vuoto.")
        if not entry.vector:
            raise VectorMemoryError("Il vettore non può essere vuoto.")
        self._entries[entry.entry_id] = entry
        logger.debug("VectorMemory.upsert entry_id=%s dim=%d", entry.entry_id, len(entry.vector))

    def query(self, query_vector: list[float], top_k: int = 5) -> list[tuple[VectorEntry, float]]:
        """Restituisce i top-k elementi più simili tramite cosine similarity."""
        if top_k <= 0:
            return []
        scored: list[tuple[VectorEntry, float]] = []
        for entry in self._entries.values():
            try:
                score = self._cosine_similarity(query_vector, entry.vector)
                scored.append((entry, score))
            except VectorMemoryError as exc:
                logger.warning("Elemento %s saltato per incompatibilità dimensionale: %s", entry.entry_id, exc)
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]