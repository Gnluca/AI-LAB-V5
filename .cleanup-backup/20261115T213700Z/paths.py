"""Centralized filesystem paths for AI-LAB Studio."""

from __future__ import annotations

from pathlib import Path
from typing import Union


PathLike = Union[str, Path]


class Paths:
    """Owns the application directories and creates them on construction.

    ``base_dir`` defaults to the project directory rather than the current
    working directory, making launches from shortcuts and other directories
    behave consistently.
    """

    def __init__(self, base_dir: PathLike | None = None) -> None:
        self.base_dir = Path(base_dir).expanduser().resolve() if base_dir else Path(__file__).resolve().parent.parent
        self.data = self.base_dir / "data"
        self.logs = self.base_dir / "logs"
        self.temp = self.base_dir / "temp"
        self.artifacts = self.base_dir / "artifacts"
        self.exports = self.base_dir / "exports"
        self.ensure_directories()

    @property
    def settings_file(self) -> Path:
        return self.data / "settings.json"

    @property
    def log_file(self) -> Path:
        return self.logs / "ai_lab_studio.log"

    def ensure_directories(self) -> None:
        """Create every runtime directory, including the base directory."""
        for directory in (self.base_dir, self.data, self.logs, self.temp, self.artifacts, self.exports):
            directory.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        return f"Paths(base_dir={str(self.base_dir)!r})"
