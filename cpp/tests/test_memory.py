# tests/test_memory.py
"""Test unitari pytest per il layer src/memory/."""

from __future__ import annotations

import pytest

from src.memory.long_term_memory import LongTermMemory, MemoryRecord
from src.memory.memory_manager import MemoryManager
from src.memory.vector_memory import VectorEntry, VectorMemory
from src.memory.working_memory import WorkingMemory


def test_working_memory_capacity_and_recent() -> None:
    """Verifica il limite di capacità e il recupero degli elementi recenti."""
    wm = WorkingMemory(max_items=2)
    wm.add("t1", "primo")
    wm.add("t2", "secondo")
    wm.add("t3", "terzo")
    recent = wm.recent()
    assert len(recent) == 2
    assert [item["key"] for item in recent] == ["t2", "t3"]


def test_long_term_and_vector_memory_via_manager() -> None:
    """Verifica salvataggio in long-term e ricerca per similarità vettoriale."""
    manager = MemoryManager(
        working=WorkingMemory(max_items=10),
        long_term=LongTermMemory(),
        vector=VectorMemory(),
    )
    manager.remember_turn(
        session_key="doc-1",
        content="Architettura locale con Ollama e GGUF",
        embedding=[1.0, 0.0, 0.0],
        tags=["ollama", "gguf"],
    )
    assert manager.long_term.get("doc-1") is not None
    assert len(manager.long_term.search_by_tag("GGUF")) == 1

    hits = manager.recall_similar([0.9, 0.1, 0.0], top_k=1)
    assert len(hits) == 1
    assert hits[0][0].entry_id == "doc-1"
    assert hits[0][1] == pytest.approx(0.995, rel=1e-2)