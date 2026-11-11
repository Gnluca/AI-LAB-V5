"""Build the AI-LAB knowledge registry from repository metadata."""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
KNOWLEDGE_ROOT = BASE_DIR / "knowledge"
REGISTRY_FILE = BASE_DIR / "knowledge_registry.json"
SCAN_FOLDERS = ("systems", "nodes", "services", "agents", "projects", "goals")
FIELD_PATTERN = re.compile(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*:\s*(.+?)\s*$")


def empty_registry() -> dict[str, Any]:
    return {
        "meta": {"version": "1.0", "generated_at": None, "entity_count": 0},
        **{folder: [] for folder in SCAN_FOLDERS},
    }


def extract_metadata(path: Path) -> dict[str, str]:
    """Read metadata fields from the first 30 lines of a Markdown file."""
    metadata: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError as exc:
        return {"error": str(exc)}

    for line in lines[:30]:
        match = FIELD_PATTERN.match(line)
        if match:
            metadata[match.group(1).strip()] = match.group(2).strip()
    return metadata


def _valid_record(record: dict[str, Any]) -> bool:
    return bool(
        isinstance(record.get("id"), str)
        and record["id"].strip()
        and isinstance(record.get("name"), str)
        and record["name"].strip()
        and isinstance(record.get("file"), str)
        and record["file"].strip()
    )


def build_registry() -> dict[str, Any]:
    registry = empty_registry()
    seen_ids: set[str] = set()

    for folder in SCAN_FOLDERS:
        folder_path = KNOWLEDGE_ROOT / folder
        if not folder_path.is_dir():
            continue
        for md_file in sorted(folder_path.glob("*.md")):
            metadata = extract_metadata(md_file)
            record = {
                "id": md_file.stem.lower(),
                "name": metadata.get("name", md_file.stem),
                "entity_type": metadata.get("entity_type"),
                "status": metadata.get("status"),
                "file": md_file.name,
            }
            record_id = record["id"]
            if record_id in seen_ids or not _valid_record(record):
                continue
            seen_ids.add(record_id)
            registry[folder].append(record)

    registry["meta"] = {
        "version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "entity_count": sum(len(registry[folder]) for folder in SCAN_FOLDERS),
    }
    return registry


def save_registry(registry: dict[str, Any], output: Path | None = None) -> Path:
    """Publish valid JSON atomically in the same directory as the registry."""
    output = Path(output or REGISTRY_FILE)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(registry, indent=4, ensure_ascii=False) + "\n"
    fd, temporary_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def main() -> Path:
    return save_registry(build_registry())


if __name__ == "__main__":
    main()
