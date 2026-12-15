"""Snapshot telemetrico delle risorse hardware e dei servizi locali."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class ResourceSnapshot:
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    gpu_percent: float = 0.0
    vram_percent: float = 0.0
    gaming_active: bool = False
    ollama_online: bool = False
    ai_server_online: bool = False
    collected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
