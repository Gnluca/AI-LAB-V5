"""Best-effort Windows/Linux gaming process detection."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone

try:
    import psutil
except ImportError:
    psutil = None


DEFAULT_GAMES = (
    "cs2.exe",
    "valorant.exe",
    "valorant-win64-shipping.exe",
    "eldenring.exe",
    "r5apex.exe",
    "fortniteclient-win64-shipping.exe",
)


@dataclass(frozen=True)
class GamingStatus:
    active: bool
    process: str | None
    uncertain: bool
    timestamp: str


class GamingDetector:
    def __init__(self, games=None):
        configured = os.getenv(
            "AI_LAB_GAME_PROCESSES",
            os.getenv("AI_LAB_GAME_PROCESS_NAMES", ""),
        )
        selected = games if games is not None else (
            configured.split(",") if configured.strip() else DEFAULT_GAMES
        )
        self.games = {
            str(name).strip().lower()
            for name in selected
            if str(name).strip()
        }

    def detect(self) -> GamingStatus:
        if psutil is None:
            return GamingStatus(
                active=False,
                process=None,
                uncertain=True,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        try:
            for process in psutil.process_iter(["name"]):
                name = (process.info.get("name") or "").lower()
                if name in self.games:
                    return GamingStatus(
                        active=True,
                        process=name,
                        uncertain=False,
                        timestamp=datetime.now(timezone.utc).isoformat(),
                    )
        except (psutil.Error, OSError):
            return GamingStatus(
                active=False,
                process=None,
                uncertain=True,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        return GamingStatus(
            active=False,
            process=None,
            uncertain=False,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
