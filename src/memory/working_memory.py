"""Memoria di lavoro (working memory) per contesto attivo di sessione o agente."""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


class WorkingMemoryError(RuntimeError):
    """Errore nelle operazioni sulla working memory."""


@dataclass(slots=True)
class WorkingMemory:
    """Buffer a capacità limitata per il contesto attivo a breve termine."""

    max_items: int = 50
    _items: deque[dict[str, Any]] = field(init=False)

    def __post_init__(self) -> None:
        if self.max_items <= 0:
            raise WorkingMemoryError("max_items deve essere maggiore di zero.")
        self._items = deque(maxlen=self.max_items)
        logger.info("Inizializzata WorkingMemory (max_items=%d)", self.max_items)

    def add(self, key: str, value: Any) -> None:
        """Aggiunge un elemento alla working memory."""
        if not key or not key.strip():
            raise WorkingMemoryError("La chiave di memoria non può essere vuota.")
        self._items.append({"key": key.strip(), "value": value})
        logger.debug("WorkingMemory.add key=%s (size=%d)", key, len(self._items))

    def recent(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Restituisce gli elementi più recenti in ordine cronologico."""
        items = list(self._items)
        if limit is None:
            return items
        if limit <= 0:
            return []
        return items[-limit:]

    def clear(self) -> None:
        """Svuota la working memory."""
        self._items.clear()
        logger.info("WorkingMemory svuotata.")