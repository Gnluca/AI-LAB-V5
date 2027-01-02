"""Central configuration for AI-LAB.

Every setting can be overridden with an AI_LAB_* environment variable.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("AI_LAB_HOST", "127.0.0.1")
    port: int = int(os.getenv("AI_LAB_PORT", "8000"))
    version: str = os.getenv("AI_LAB_VERSION", "7.2.0")
    node_id: str = os.getenv("AI_LAB_NODE_ID", "node41").lower()
    node_role: str = os.getenv("AI_LAB_NODE_ROLE", "primary").lower()
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.1")
    ollama_timeout: float = _float("OLLAMA_TIMEOUT", 3.0)
    node56_url: str = os.getenv("AI_LAB_NODE56_URL", "http://192.168.1.56:8000").rstrip("/")
    node_timeout: float = _float("AI_LAB_NODE_TIMEOUT", 3.0)
    master_loop_enabled: bool = os.getenv("AI_LAB_MASTER_LOOP_ENABLED", "0").lower() in {"1", "true", "yes", "on"}
    api_token: str = os.getenv("AI_LAB_API_TOKEN", "")
    node_token: str = os.getenv("AI_LAB_NODE_TOKEN", "")
    cors_origins: str = os.getenv("AI_LAB_CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000")

    @property
    def cors(self) -> list[str]:
        values = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return values or ["http://127.0.0.1:8000"]

    @property
    def primary_url(self) -> str | None:
        configured = os.getenv("AI_LAB_PRIMARY_URL")
        if configured:
            return configured.rstrip("/")
        if self.node_id == "node56":
            return "http://127.0.0.1:8000"
        return None


settings = Settings()
