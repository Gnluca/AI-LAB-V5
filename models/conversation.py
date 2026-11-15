from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

@dataclass
class Conversation:
    id: Optional[int]
    project_id: int
    title: str = "Nuova conversazione"
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self):
        now = datetime.now(timezone.utc).isoformat()
        self.created_at = self.created_at or now
        self.updated_at = self.updated_at or now
