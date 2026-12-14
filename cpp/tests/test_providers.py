# tests/test_providers.py
"""Test base pytest per il layer providers/."""

from __future__ import annotations

import importlib
import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "providers.base_provider",
        "providers.ollama_provider",
        "providers.lmstudio_provider",
        "providers.gguf_provider",
        "providers.openai_provider",
    ],
)
def test_provider_modules_importable(module_name: str) -> None:
    """Verifica che i moduli provider siano importabili senza errori."""
    mod = importlib.import_module(module_name)
    assert mod is not None