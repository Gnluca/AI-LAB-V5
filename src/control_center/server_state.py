"""Stato condiviso e thread-safe del Control Center."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from threading import RLock
from typing import Any


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ServerState:
    """Snapshot dello stato; ogni accesso concorrente passa da ``update``/``as_dict``."""

    startup_time: datetime = field(default_factory=_now)

    control_center: bool = False

    ollama_online: bool = False
    
    ollama_models: int = 0
    
    ollama_model_names: list[str] = field(default_factory=list)
    
    ollama_loaded_models: list[str] = field(default_factory=list)
    
    ollama_version: str = ""
    
    ollama_latency_ms: float = 0.0
    
    ollama_error: str = ""
    
    runtime_mode: str = "background"
    
    gaming_active: bool = False

    rag_online: bool = False
    
    rag_documents: int = 0
    
    rag_chunks: int = 0
    
    memory_online: bool = False
    
    event_bus_online: bool = False
    

    gpu_available: bool = False
    
    gpu_name: str = ""
    
    gpu_driver: str = ""
    
    cuda_version: str = ""
    
    vram_total_mb: int = 0
    
    vram_free_mb: int = 0
    
    gpu_error: str = ""

    cognitive_cycle: str = "IDLE"
    
    cycles_completed: int = 0
    
    cycles_failed: int = 0
    
    last_cycle_id: str = ""
    

    last_check: datetime | None = None
    last_error: str = ""

    _lock: RLock = field(default_factory=RLock, repr=False, compare=False)

    def update(self, **kwargs: Any) -> None:
        names = {f.name for f in fields(self)} - {"_lock"}
        unknown = set(kwargs) - names
        if unknown:
            raise AttributeError(f"Campi di stato sconosciuti: {sorted(unknown)}")
        with self._lock:
            for key, value in kwargs.items():
                setattr(self, key, value)

    def increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            setattr(self, name, getattr(self, name) + amount)

    def overall_status(self) -> str:
        """STOPPED se fermo; DEGRADED se manca un servizio richiesto; altrimenti OK.

        La GPU assente non degrada lo stato (Ollama può girare su CPU): compare in ``warnings``.
        """
        with self._lock:
            if not self.control_center:
                return "STOPPED"
            required = (self.ollama_online, self.rag_online, self.memory_online, self.event_bus_online)
            return "OK" if all(required) else "DEGRADED"

    def as_dict(self) -> dict[str, Any]:
        with self._lock:
            warnings = []
            if not self.gpu_available:
                warnings.append("GPU NVIDIA non disponibile" + (f": {self.gpu_error}" if self.gpu_error else ""))
            if self.ollama_online and self.ollama_models == 0:
                warnings.append("Ollama online ma nessun modello installato")
            uptime = (_now() - self.startup_time).total_seconds()
            return {
                "status": self.overall_status(),
                "control_center": self.control_center,
                "uptime_seconds": round(uptime, 1),
                "startup_time": self.startup_time.isoformat(),
                "last_check": self.last_check.isoformat() if self.last_check else None,
                "ollama": self.ollama_online,
                "ollama_models": self.ollama_models,
                "ollama_model_names": list(self.ollama_model_names),
                "ollama_loaded_models": list(self.ollama_loaded_models),
                "ollama_version": self.ollama_version,
                "ollama_latency_ms": round(self.ollama_latency_ms, 1),
                "ollama_error": self.ollama_error,
                "rag": self.rag_online,
                "rag_documents": self.rag_documents,
                "rag_chunks": self.rag_chunks,
                "memory": self.memory_online,
                "event_bus": self.event_bus_online,
                "gpu": self.gpu_available,
                "gpu_name": self.gpu_name,
                "gpu_driver": self.gpu_driver,
                "cuda_version": self.cuda_version,
                "vram_total_mb": self.vram_total_mb,
                "vram_free_mb": self.vram_free_mb,
                "gpu_error": self.gpu_error,
                "cognitive_cycle": self.cognitive_cycle,
                "cycles_completed": self.cycles_completed,
                "cycles_failed": self.cycles_failed,
                "last_cycle_id": self.last_cycle_id,
                "warnings": warnings,
                "last_error": self.last_error,
            }
