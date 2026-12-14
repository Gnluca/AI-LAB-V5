"""Adattatori che presentano al Control Center un'interfaccia uniforme per Memory e RAG.

Il repository contiene più implementazioni (``src.memory.MemoryManager``,
``core.rag_service.KnowledgeRetriever``, doppioni nei test). Gli adattatori
accettano qualunque oggetto "duck-typed" e restituiscono sempre strutture JSON-friendly.
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import Any


class ServiceUnavailable(RuntimeError):
    """Il servizio non è stato collegato al Control Center."""


class MemoryService:
    """Adatta un MemoryManager a ``store/get/search/stats``."""

    name = "memory"

    def __init__(self, manager: Any | None) -> None:
        self.manager = manager

    @property
    def available(self) -> bool:
        return self.manager is not None

    def _require(self) -> Any:
        if self.manager is None:
            raise ServiceUnavailable("MemoryManager non collegato")
        return self.manager

    def store(self, key: str, value: Any, tags: list[str] | None = None) -> None:
        manager = self._require()
        store = getattr(manager, "store", None)
        if callable(store):
            if tags and "tags" in inspect.signature(store).parameters:
                store(key, value, tags=tags)
            else:
                store(key, value)
            return
        remember = getattr(manager, "remember_turn", None)
        if callable(remember):
            remember(key, value if isinstance(value, str) else repr(value), tags=tags)
            return
        raise ServiceUnavailable("Il MemoryManager non espone store() né remember_turn()")

    def get(self, key: str, default: Any = None) -> Any:
        getter = getattr(self._require(), "get", None)
        return getter(key, default) if callable(getter) else default

    def search(self, query: str, limit: int = 10) -> list[Any]:
        search = getattr(self._require(), "search", None)
        if not callable(search):
            return []
        try:
            return list(search(query, limit))
        except TypeError:
            return list(search(query))[:limit]

    def stats(self) -> dict[str, Any]:
        stats = getattr(self._require(), "stats", None)
        return dict(stats()) if callable(stats) else {}

    def ping(self) -> bool:
        if self.manager is None:
            return False
        self.stats()
        return True


def _hit_to_dict(hit: Any) -> dict[str, Any]:
    if dataclasses.is_dataclass(hit) and not isinstance(hit, type):
        return dataclasses.asdict(hit)
    if isinstance(hit, dict):
        return dict(hit)
    if isinstance(hit, tuple) and len(hit) == 2:
        return {"source": str(hit[0]), "text": str(hit[1])}
    return {"text": str(hit)}


class RagService:
    """Adatta ``KnowledgeRetriever.retrieve(project_id, query)`` o ``search(query)``."""

    name = "rag"

    def __init__(self, backend: Any | None, default_project_id: int = 1) -> None:
        self.backend = backend
        self.default_project_id = default_project_id

    @property
    def available(self) -> bool:
        return self.backend is not None

    def _require(self) -> Any:
        if self.backend is None:
            raise ServiceUnavailable("RAG non collegato")
        return self.backend

    def search(self, query: str, project_id: int | None = None, top_k: int | None = None) -> dict[str, Any]:
        backend = self._require()
        pid = self.default_project_id if project_id is None else project_id
        if callable(getattr(backend, "retrieve", None)):
            result = backend.retrieve(pid, query)
            hits = [_hit_to_dict(c) for c in getattr(result, "chunks", ())]
            status = getattr(result, "status", "ok")
            docs = getattr(result, "documents_indexed", 0)
            chunks = getattr(result, "chunks_indexed", 0)
        elif callable(getattr(backend, "search", None)):
            hits = [_hit_to_dict(h) for h in backend.search(query)]
            status, docs, chunks = "ok", 0, len(hits)
        else:
            raise ServiceUnavailable("Il backend RAG non espone retrieve() né search()")
        if top_k is not None and top_k > 0:
            hits = hits[:top_k]
        return {"status": status, "results": hits, "documents_indexed": docs, "chunks_indexed": chunks}

    def stats(self, project_id: int | None = None) -> tuple[int, int]:
        """(documenti, frammenti) indicizzati; (0, 0) se il backend non espone ``stats``."""
        backend = self._require()
        stats = getattr(backend, "stats", None)
        if callable(stats):
            docs, chunks = stats(self.default_project_id if project_id is None else project_id)
            return int(docs), int(chunks)
        return 0, 0

    def ping(self) -> bool:
        if self.backend is None:
            return False
        self.stats()
        return True
