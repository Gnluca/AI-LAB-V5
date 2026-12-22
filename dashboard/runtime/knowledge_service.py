"""Read-only accessors for the canonical AI-LAB knowledge registry."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
REGISTRY_FILE = BASE_DIR.parent / "knowledge" / "knowledge_registry.json"
REGISTRY_KEYS = ("systems", "nodes", "services", "agents", "projects", "goals")


def _empty_registry() -> dict[str, Any]:
    return {"meta": {"version": "1.0", "generated_at": None, "entity_count": 0},
            **{key: [] for key in REGISTRY_KEYS}}


def _normalise_registry(value: Any) -> dict[str, Any]:
    """Return a safe, read-only-compatible registry even when input is partial."""
    if not isinstance(value, dict):
        return _empty_registry()
    registry = _empty_registry()
    if isinstance(value.get("meta"), dict):
        registry["meta"].update(value["meta"])
    for key in REGISTRY_KEYS:
        records = value.get(key, [])
        registry[key] = records if isinstance(records, list) else []
    registry["meta"]["entity_count"] = sum(len(registry[key]) for key in REGISTRY_KEYS)
    return registry


def load_registry() -> dict[str, Any]:
    """Load the canonical registry; malformed or missing JSON becomes an empty snapshot."""
    try:
        value = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return _empty_registry()
    return _normalise_registry(value)


def get_nodes() -> list[Any]:
    return load_registry()["nodes"]


def get_services() -> list[Any]:
    return load_registry()["services"]


def get_agents() -> list[Any]:
    return load_registry()["agents"]


def get_projects() -> list[Any]:
    return load_registry()["projects"]


def get_goals() -> list[Any]:
    return load_registry()["goals"]


def get_stats() -> dict[str, int]:
    registry = load_registry()
    counts = {key: len(registry[key]) for key in REGISTRY_KEYS}
    return {**counts, "total_entities": sum(counts.values())}
