"""Valutatore delle soglie di carico per selezionare la ResourceMode ottimale."""

from __future__ import annotations

from typing import Any

from .resource_policy import ResourceMode
from .resource_snapshot import ResourceSnapshot


class ResourceScheduler:
    """Determina la modalita runtime in base a gaming, CPU, RAM e GPU."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = (config or {}).get("resource_discovery", config or {})
        thresholds = cfg.get("thresholds", {})
        self.cpu_emergency_pct: float = float(thresholds.get("cpu_emergency_pct", 90.0))
        self.ram_emergency_pct: float = float(thresholds.get("ram_emergency_pct", 92.0))
        self.cpu_background_pct: float = float(thresholds.get("cpu_background_pct", 60.0))
        self.gpu_background_pct: float = float(thresholds.get("gpu_background_pct", 70.0))
        self.default_idle_mode: ResourceMode = ResourceMode.coerce(
            cfg.get("default_idle_mode", "background")
        )

    def evaluate(self, snapshot: ResourceSnapshot) -> ResourceMode:
        if snapshot.gaming_active:
            return ResourceMode.GAMING
        if (
            snapshot.cpu_percent >= self.cpu_emergency_pct
            or snapshot.ram_percent >= self.ram_emergency_pct
        ):
            return ResourceMode.EMERGENCY
        if (
            snapshot.cpu_percent >= self.cpu_background_pct
            or snapshot.gpu_percent >= self.gpu_background_pct
        ):
            return ResourceMode.BACKGROUND
        return self.default_idle_mode
