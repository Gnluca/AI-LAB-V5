# tests/test_services.py
"""Test base pytest per il layer services/."""

from __future__ import annotations

import importlib
import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "services.chat_service",
        "services.conversation_service",
    ],
)
def test_services_modules_importable(module_name: str) -> None:
    """Verifica che i servizi applicativi in `services/` siano importabili."""
    mod = importlib.import_module(module_name)
    assert mod is not None