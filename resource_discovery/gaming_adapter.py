"""Adattatore tra GamingDetector, engine_state e ResourceCycle."""

from __future__ import annotations

import logging
from typing import Any

from . import engine_state
from .resource_policy import ResourceMode

logger = logging.getLogger("ai_lab.resource_discovery.gaming")


class GamingAdapter:
    """Sincronizza lo stato gaming rilevato con engine_state e il ciclo risorse."""

    def __init__(
        self,
        gaming_detector: Any | None = None,
        state_store: engine_state.EngineStateStore | None = None,
        event_bus: Any | None = None,
    ) -> None:
        self.gaming_detector = gaming_detector
        self.state_store = state_store or engine_state.state_store
        self.event_bus = event_bus
        self._subscribe_bus()

    def _subscribe_bus(self) -> None:
        if self.event_bus is None:
            return
        subscribe = getattr(self.event_bus, "subscribe", None)
        if callable(subscribe):
            subscribe("system.mode.changed", self._on_mode_changed)

    def _on_mode_changed(self, payload: dict[str, Any] | Any) -> None:
        if not isinstance(payload, dict):
            return
        mode_raw = str(payload.get("mode", "")).strip().lower()
        if not mode_raw:
            return
        is_gaming = mode_raw == ResourceMode.GAMING.value
        self.state_store.update(runtime_mode=mode_raw, gaming_active=is_gaming)

    def is_gaming(self) -> bool:
        if self.gaming_detector is not None and hasattr(self.gaming_detector, "is_gaming"):
            try:
                active = bool(self.gaming_detector.is_gaming(auto_reload=True, notify=False))
                self.state_store.update(gaming_active=active)
                return active
            except Exception as exc:
                logger.debug("Controllo gaming_detector fallito: %s", exc)
        return bool(self.state_store.snapshot().get("gaming_active", False))
