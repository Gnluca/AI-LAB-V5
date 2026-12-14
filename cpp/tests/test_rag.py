# tests/test_rag.py
"""Test base pytest per il layer rag/."""

from __future__ import annotations

import importlib


def test_rag_modules_importable() -> None:
    """Verifica che `rag.rag_service` e `rag.grounding` siano importabili."""
    rag_svc = importlib.import_module("rag.rag_service")
    grounding = importlib.import_module("rag.grounding")
    assert rag_svc is not None
    assert grounding is not None