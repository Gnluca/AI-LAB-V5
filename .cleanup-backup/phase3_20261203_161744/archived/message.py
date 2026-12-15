"""Domain model for chat messages."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from project import utc_now


@dataclass(slots=True)
class Message:
    """A message belonging to a conversation."""

    conversation_id: str
    role: str
    content: str
    id: str = field(default_factory=lambda: str(uuid4()))
    model: str | None = None
    created_at: datetime = field(default_factory=utc_now)
