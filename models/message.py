from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

@dataclass
class Message:
    id: Optional[int]
    conversation_id: int
    role: str
    content: str
    model: str = ""
    created_at: str = ""

    def __post_init__(self):
        if self.role not in {"system", "user", "assistant", "tool"}:
            raise ValueError(f"Ruolo messaggio non valido: {self.role}")
        self.created_at = self.created_at or datetime.now(timezone.utc).isoformat()
