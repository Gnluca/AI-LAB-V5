"""Coordinatore unificato per working memory, long-term memory e vector memory."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

from .long_term_memory import LongTermMemory, MemoryRecord
from .vector_memory import VectorEntry, VectorMemory
from .working_memory import WorkingMemory

logger = logging.getLogger(__name__)


class MemoryManagerError(RuntimeError):
    """Errore di orchestrazione nel MemoryManager."""


@dataclass(slots=True)
class MemoryManager:
    """Facciata per coordinare memoria breve, memoria persistente e ricerca vettoriale."""

    working: WorkingMemory = field(default_factory=WorkingMemory)
    long_term: LongTermMemory = field(default_factory=LongTermMemory)
    vector: VectorMemory = field(default_factory=VectorMemory)
    max_records: int = 10_000  # limite del servizio residente: i record più vecchi vengono scartati
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    def remember_turn(
        self,
        session_key: str,
        content: str,
        embedding: list[float] | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Registra un turno/informazione nella working memory e opzionalmente in long-term/vector."""
        try:
            self.working.add(session_key, content)
            if tags:
                record = MemoryRecord(
                    record_id=session_key,
                    content=content,
                    tags=list(tags),
                    metadata=dict(metadata or {}),
                )
                self.long_term.store(record)
            if embedding is not None:
                entry = VectorEntry(
                    entry_id=session_key,
                    vector=list(embedding),
                    text=content,
                    metadata=dict(metadata or {}),
                )
                self.vector.upsert(entry)
            logger.info("Memoria aggiornata per chiave '%s'.", session_key)
        except Exception as exc:
            logger.error("Errore in MemoryManager.remember_turn (%s): %s", session_key, exc)
            raise MemoryManagerError(f"Impossibile aggiornare la memoria per '{session_key}': {exc}") from exc

    def store(
        self,
        key: str,
        value: Any,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Salva ``value`` (qualsiasi valore JSON-serializzabile) sotto ``key``.

        Scrive in working memory e in long-term memory. Il valore originale è conservato
        in ``metadata["value"]`` e ricostruito da :meth:`get`; ``content`` ne è la forma testuale.
        """
        if not isinstance(key, str) or not key.strip():
            raise MemoryManagerError("La chiave non può essere vuota.")
        text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
        if not text.strip():
            text = "<vuoto>"
        meta = dict(metadata or {})
        meta["value"] = value
        try:
            with self._lock:
                self.working.add(key, value)
                self.long_term.store(
                    MemoryRecord(record_id=key.strip(), content=text, tags=list(tags or []), metadata=meta)
                )
                self.long_term.trim(self.max_records)
        except Exception as exc:
            raise MemoryManagerError(f"Impossibile salvare '{key}': {exc}") from exc

    def get(self, key: str, default: Any = None) -> Any:
        """Valore salvato con :meth:`store`, oppure ``default``."""
        with self._lock:
            record = self.long_term.get(key.strip()) if isinstance(key, str) else None
        if record is None:
            return default
        return record.metadata.get("value", record.content)

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Ricerca testuale nella long-term memory."""
        with self._lock:
            records = self.long_term.search_text(query, limit)
        return [
            {"key": r.record_id, "value": r.metadata.get("value", r.content), "tags": list(r.tags),
             "created_at": r.created_at}
            for r in records
        ]

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "working_items": len(self.working.recent()),
                "long_term_records": self.long_term.count(),
            }

    def recall_similar(self, query_vector: list[float], top_k: int = 5) -> list[tuple[VectorEntry, float]]:
        """Recupera i record vettoriali più rilevanti rispetto a `query_vector`."""
        return self.vector.query(query_vector=query_vector, top_k=top_k)