from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

@dataclass
class Artifact:
    id: Optional[int] = None
    conversation_id: Optional[int] = None
    title: str = "Artifact"
    file_type: str = "code"  # code, docx, pdf, pptx, zip
    file_path: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())