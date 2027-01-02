"""Configurazione centralizzata AI-LAB e launcher unico."""
from __future__ import annotations
import os
from dataclasses import dataclass

def _float(name: str, default: float) -> float:
    try: return float(os.getenv(name, default))
    except (TypeError, ValueError): return default

def _int(name: str, default: int) -> int:
    try: return int(os.getenv(name, default))
    except (TypeError, ValueError): return default

@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("AI_LAB_HOST", "127.0.0.1")
    port: int = _int("AI_LAB_PORT", 8000)
    version: str = os.getenv("AI_LAB_VERSION", "7.3.0")
    dashboard_host: str = os.getenv("AI_LAB_DASHBOARD_HOST", "127.0.0.1")
    dashboard_port: int = _int("AI_LAB_DASHBOARD_PORT", 8780)
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.1")
    ollama_timeout: float = _float("OLLAMA_TIMEOUT", 3.0)
    node41_url: str = os.getenv("AI_LAB_NODE41_URL", "http://127.0.0.1:8765").rstrip("/")
    node56_url: str = os.getenv("AI_LAB_NODE56_URL", "http://192.168.1.56:8000").rstrip("/")
    node_timeout: float = _float("AI_LAB_NODE_TIMEOUT", 3.0)
    launcher_poll: int = _int("AI_LAB_LAUNCHER_POLL", 10)
    gaming_mode: str = os.getenv("AI_LAB_GAMING_MODE", "auto").lower()
    gaming_cycle_interval: int = _int("AI_LAB_GAMING_CYCLE_INTERVAL", 1800)
    cycle_interval: int = _int("AI_LAB_CYCLE_INTERVAL", 300)
    master_loop_enabled: bool = os.getenv("AI_LAB_MASTER_LOOP_ENABLED", "0").lower() in {"1", "true", "yes", "on"}
    api_token: str = os.getenv("AI_LAB_API_TOKEN", "")
    node_token: str = os.getenv("AI_LAB_NODE_TOKEN", "")
    cors_origins: str = os.getenv("AI_LAB_CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000")
    @property
    def cors(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()] or ["http://127.0.0.1:8000"]
settings = Settings()
