"""Policy e modalita operative per il Resource Discovery Engine."""

from __future__ import annotations

from enum import Enum


class ResourceMode(str, Enum):
    ACTIVE = "active"
    BACKGROUND = "background"
    GAMING = "gaming"
    SLEEP = "sleep"
    EMERGENCY = "emergency"

    @classmethod
    def coerce(cls, value: "ResourceMode | str") -> "ResourceMode":
        if isinstance(value, cls):
            return value
        normalized = str(value).strip().lower()
        return cls(normalized)

    def to_control_center_mode(self) -> str:
        """Mappa la ResourceMode sulle modalita supportate da ControlCenter."""
        if self == ResourceMode.EMERGENCY:
            return "sleep"
        return self.value
