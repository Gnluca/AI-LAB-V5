"""
Legacy compatibility wrapper.

Source Of Truth:
providers.ollama_service
"""

from providers.ollama_service import (
    LLMProvider,
    LLMProviderError,
    OllamaError,
    OllamaProvider,
)

# Alias di compatibilità per il codice legacy
OllamaService = OllamaProvider

__all__ = [
    "LLMProvider",
    "LLMProviderError",
    "OllamaError",
    "OllamaProvider",
    "OllamaService",
]