"""Runner headless per avviare ResourceCycle + ControlCenter in background."""

from __future__ import annotations

import logging
import threading
from typing import Any

from . import engine_state
from .resource_cycle import ResourceCycle

logger = logging.getLogger("ai_lab.resource_discovery.runner")


class BackgroundRunner:
    """Gestisce l'avvio e l'arresto residente di ResourceCycle senza finestra GUI."""

    def __init__(
        self,
        control_center: Any | None = None,
        config: dict[str, Any] | None = None,
        event_bus: Any | None = None,
    ) -> None:
        self.control_center = control_center
        self.config = config or {}
        self.event_bus = event_bus or getattr(control_center, "event_bus", None)
        self.state_store = engine_state.state_store
        self.resource_cycle = ResourceCycle(
            control_center=self.control_center,
            event_bus=self.event_bus,
            state_store=self.state_store,
            config=self.config,
        )
        self._stop_event = threading.Event()

    def set_runtime_mode(self, mode: str, source: str = "background_runner") -> str:
        resolved = self.resource_cycle.set_runtime_mode(mode, source=source)
        return resolved.value

    def start_background(self) -> None:
        self._stop_event.clear()
        self.resource_cycle.start()
        logger.info("BackgroundRunner avviato con ResourceCycle residente")

    def stop_background(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        self.resource_cycle.stop_background(timeout=timeout)
        logger.info("BackgroundRunner arrestato")

    def status(self) -> dict[str, Any]:
        return self.resource_cycle.status()
