"""Domain model for conversations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from .project import utc_now


@dataclass(slots=True)
class Conversation:
    """A persisted conversation within a project."""

    project_id: str
    title: str = "Nuova conversazione"
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
