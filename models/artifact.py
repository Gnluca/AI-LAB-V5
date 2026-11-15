from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

@dataclass
class Artifact:
    id: Optional[int]
    project_id: int
    conversation_id: Optional[int]
    name: str
    artifact_type: str
    content: str
    file_path: str = ""
    created_at: str = ""

    def __post_init__(self):
        self.created_at = self.created_at or datetime.now(timezone.utc).isoformat()
