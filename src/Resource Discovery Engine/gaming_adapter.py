"""GamingAdapter per AI-LAB Resource Discovery Engine."""

from __future__ import annotations

from typing import Any


class GamingAdapter:

    def __init__(
        self,
        gaming_detector: Any | None = None,
        state_store: Any | None = None,
        event_bus: Any | None = None,
    ) -> None:

        self.gaming_detector = gaming_detector
        self.state_store = state_store
        self.event_bus = event_bus

    def is_gaming(self) -> bool:

        if self.gaming_detector is None:
            return False

        fn = getattr(
            self.gaming_detector,
            "is_gaming",
            None,
        )

        if callable(fn):
            try:
                return bool(fn())
            except Exception:
                return False

        snapshot = getattr(
            self.gaming_detector,
            "status_snapshot",
            None,
        )

        if callable(snapshot):

            try:
                status = snapshot()

                return bool(
                    status.get(
                        "gaming_active",
                        False,
                    )
                )

            except Exception:
                return False

        return False
