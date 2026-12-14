"""Memoria a lungo termine (long-term memory) per informazioni persistenti."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


class LongTermMemoryError(RuntimeError):
    """Errore nelle operazioni sulla long-term memory."""


@dataclass(slots=True)
class MemoryRecord:
    """Singolo record persistente nella memoria a lungo termine."""

    record_id: str
    content: str
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass(slots=True)
class LongTermMemory:
    """Archivio strutturato in-memory per record a lungo termine."""

    _records: dict[str, MemoryRecord] = field(default_factory=dict)

    def store(self, record: MemoryRecord) -> None:
        """Salva o aggiorna un record nella long-term memory."""
        if not record.record_id.strip():
            raise LongTermMemoryError("record_id non può essere vuoto.")
        if not record.content.strip():
            raise LongTermMemoryError("content non può essere vuoto.")
        self._records[record.record_id] = record
        logger.info("LongTermMemory.store record_id=%s", record.record_id)

    def get(self, record_id: str) -> MemoryRecord | None:
        """Recupera un record per ID."""
        return self._records.get(record_id)

    def search_by_tag(self, tag: str) -> list[MemoryRecord]:
        """Filtra i record che contengono il tag indicato."""
        normalized = tag.strip().lower()
        if not normalized:
            return []
        return [r for r in self._records.values() if any(t.lower() == normalized for t in r.tags)]

    def search_text(self, query: str, limit: int = 10) -> list[MemoryRecord]:
        """Ricerca testuale (substring, case-insensitive) su id, contenuto e tag; più recenti prima."""
        needle = query.strip().lower()
        if not needle or limit <= 0:
            return []
        hits = [
            r
            for r in self._records.values()
            if needle in r.record_id.lower()
            or needle in r.content.lower()
            or any(needle in t.lower() for t in r.tags)
        ]
        hits.sort(key=lambda r: r.created_at, reverse=True)
        return hits[:limit]

    def trim(self, max_records: int) -> int:
        """Elimina i record più vecchi (ordine di inserimento) oltre ``max_records``; restituisce quanti."""
        removed = 0
        while len(self._records) > max(0, max_records):
            self._records.pop(next(iter(self._records)))
            removed += 1
        return removed

    def count(self) -> int:
        """Numero di record persistiti."""
        return len(self._records)

    def delete(self, record_id: str) -> bool:
        """Elimina un record per ID."""
        existed = self._records.pop(record_id, None) is not None
        if existed:
            logger.info("LongTermMemory.delete record_id=%s", record_id)
        return existed