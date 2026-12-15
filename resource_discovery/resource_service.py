"""Servizio facade per interrogare lo stato del Resource Discovery Engine e ResourceCycle."""

from __future__ import annotations

from typing import Any

from . import engine_state
from .background_runner import BackgroundRunner
from .resource_cycle import ResourceCycle


class ResourceDiscoveryService:
    """Facade unica per controllo ciclo risorse, stato motore e cambio modalita."""

    def __init__(
        self,
        control_center: Any | None = None,
        config: dict[str, Any] | None = None,
        event_bus: Any | None = None,
    ) -> None:
        self.runner = BackgroundRunner(
            control_center=control_center,
            config=config,
            event_bus=event_bus,
        )

    @property
    def resource_cycle(self) -> ResourceCycle:
        return self.runner.resource_cycle

    def set_runtime_mode(self, mode: str, source: str = "resource_service") -> str:
        return self.runner.set_runtime_mode(mode, source=source)

    def start_background(self) -> None:
        self.runner.start_background()

    def stop_background(self, timeout: float = 3.0) -> None:
        self.runner.stop_background(timeout=timeout)

    def get_state(self) -> dict[str, Any]:
        return engine_state.state_store.snapshot()

    def status(self) -> dict[str, Any]:
        return self.runner.status()
