from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass
class Project:
    id: Optional[int]
    name: str
    description: str = ""
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self):
        now = utc_now()
        self.created_at = self.created_at or now
        self.updated_at = self.updated_at or now
