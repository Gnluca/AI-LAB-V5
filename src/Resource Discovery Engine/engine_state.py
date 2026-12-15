"""Stato condiviso e thread-safe per il Resource Discovery Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any


@dataclass
class EngineState:
    """Stato corrente delle risorse di sistema e della modalita runtime."""

    runtime_mode: str = "background"
    gaming_active: bool = False
    cpu_load: float = 0.0
    ram_load: float = 0.0
    gpu_load: float = 0.0
    vram_load: float = 0.0
    ollama_online: bool = False
    ai_server_online: bool = False
    running: bool = False
    cycles_completed: int = 0
    last_updated: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EngineStateStore:
    """Contenitore thread-safe per lo stato corrente e compatibilita con variabili di modulo."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = EngineState()

    def update(self, **kwargs: Any) -> dict[str, Any]:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._state, key):
                    setattr(self._state, key, value)
            self._state.last_updated = datetime.now(timezone.utc).isoformat()
            snapshot = self._state.to_dict()
        _sync_module_globals(snapshot)
        return snapshot

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._state.to_dict()


runtime_mode: str = "background"
gaming_active: bool = False
cpu_load: float = 0.0
ram_load: float = 0.0
gpu_load: float = 0.0
vram_load: float = 0.0
ollama_online: bool = False
ai_server_online: bool = False

state_store = EngineStateStore()


def _sync_module_globals(data: dict[str, Any]) -> None:
    global runtime_mode, gaming_active, cpu_load, ram_load, gpu_load, vram_load, ollama_online, ai_server_online
    runtime_mode = str(data.get("runtime_mode", runtime_mode))
    gaming_active = bool(data.get("gaming_active", gaming_active))
    cpu_load = float(data.get("cpu_load", cpu_load))
    ram_load = float(data.get("ram_load", ram_load))
    gpu_load = float(data.get("gpu_load", gpu_load))
    vram_load = float(data.get("vram_load", vram_load))
    ollama_online = bool(data.get("ollama_online", ollama_online))
    ai_server_online = bool(data.get("ai_server_online", ai_server_online))
