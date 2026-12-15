"""Script di migrazione automatica verso `resource_discovery/` con archiviazione in `legacy/resource_discovery/`.

Operazioni eseguite:
1. Legge `resource_discovery_migration.json` (o usa i default).
2. Copia i vecchi file da `Resource Discovery Engine/` e `src/Resource Discovery Engine/` in `legacy/resource_discovery/` (backup completo).
3. Consolida tutti i moduli nel package standard `resource_discovery/` alla radice (importabile direttamente da `app.py` con `from resource_discovery import ...`).
4. Crea shim di retrocompatibilita in `legacy/resource_discovery/__init__.py` e nei vecchi percorsi.
5. Verifica sintassi AST di tutti i moduli migrati e valida il JSON di configurazione.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
from typing import Any


LEGACY_SHIM_TEMPLATE = """\"\"\"Shim di retrocompatibilita per i vecchi import verso `resource_discovery`.\"\"\"

from __future__ import annotations

import warnings

warnings.warn(
    "L'import da 'legacy.resource_discovery' e deprecato; usare 'from resource_discovery import ...'.",
    DeprecationWarning,
    stacklevel=2,
)

from resource_discovery import (  # noqa: E402, F401
    BackgroundRunner,
    DiscoveredResource,
    GamingAdapter,
    ResourceCycle,
    ResourceDiscoveryEngine,
    ResourceDiscoveryService,
    ResourceMode,
    ResourceMonitor,
    ResourceScheduler,
    ResourceSnapshot,
    engine_state,
)

__all__ = [
    "BackgroundRunner",
    "DiscoveredResource",
    "GamingAdapter",
    "ResourceCycle",
    "ResourceDiscoveryEngine",
    "ResourceDiscoveryService",
    "ResourceMode",
    "ResourceMonitor",
    "ResourceScheduler",
    "ResourceSnapshot",
    "engine_state",
]
"""


def load_migration_config(config_path: Path) -> dict[str, Any]:
    if config_path.exists():
        return json.loads(config_path.read_text(encoding="utf-8"))
    return {
        "migration": {
            "source_paths": ["Resource Discovery Engine", "src/Resource Discovery Engine"],
            "target_package": "resource_discovery",
            "legacy_archive_dir": "legacy/resource_discovery",
            "create_legacy_shims": True,
            "backup_before_move": True,
        }
    }


def archive_to_legacy(project_root: Path, source_paths: list[str], legacy_dir: Path, dry_run: bool = False) -> list[str]:
    archived: list[str] = []
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    snapshot_dir = legacy_dir / f"snapshot_{timestamp}"

    for rel_src in source_paths:
        src_dir = project_root / rel_src
        if not src_dir.exists() or not src_dir.is_dir():
            continue
        for item in sorted(src_dir.rglob("*")):
            if item.is_dir() or "__pycache__" in item.parts:
                continue
            rel_file = item.relative_to(src_dir)
            dest_snapshot = snapshot_dir / rel_src.replace("/", "_") / rel_file
            dest_latest = legacy_dir / rel_file
            if not dry_run:
                dest_snapshot.parent.mkdir(parents=True, exist_ok=True)
                dest_latest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest_snapshot)
                if not dest_latest.exists():
                    shutil.copy2(item, dest_latest)
            archived.append(str(item.relative_to(project_root)))
    return archived


def validate_python_tree(target_dir: Path) -> list[str]:
    validated: list[str] = []
    for py_file in sorted(target_dir.glob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        ast.parse(source, filename=str(py_file))
        validated.append(py_file.name)
    return validated


def run_migration(project_root: Path, config_file: Path, remove_old: bool = False, dry_run: bool = False) -> dict[str, Any]:
    cfg = load_migration_config(config_file)
    mig = cfg.get("migration", {})
    source_paths: list[str] = mig.get("source_paths", ["Resource Discovery Engine", "src/Resource Discovery Engine"])
    target_pkg_name: str = mig.get("target_package", "resource_discovery")
    legacy_rel: str = mig.get("legacy_archive_dir", "legacy/resource_discovery")

    target_dir = project_root / target_pkg_name
    legacy_dir = project_root / legacy_rel

    archived = archive_to_legacy(project_root, source_paths, legacy_dir, dry_run=dry_run)

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
        legacy_dir.mkdir(parents=True, exist_ok=True)
        (legacy_dir.parent / "__init__.py").touch(exist_ok=True)
        (legacy_dir / "__init__.py").write_text(LEGACY_SHIM_TEMPLATE, encoding="utf-8")

        # Copia i moduli sorgente nel nuovo package se presenti nelle sorgenti
        for rel_src in source_paths:
            src_dir = project_root / rel_src
            if not src_dir.exists():
                continue
            for py_file in src_dir.glob("*.py"):
                dest_file = target_dir / py_file.name
                if not dest_file.exists() or py_file.stat().st_size > dest_file.stat().st_size:
                    shutil.copy2(py_file, dest_file)

        if remove_old:
            for rel_src in source_paths:
                src_dir = project_root / rel_src
                if src_dir.exists() and src_dir.resolve() != target_dir.resolve():
                    shutil.rmtree(src_dir)

    validated = validate_python_tree(target_dir) if target_dir.exists() else []
    report = {
        "status": "ok",
        "dry_run": dry_run,
        "target_package": str(target_dir),
        "legacy_archive": str(legacy_dir),
        "archived_files": archived,
        "validated_modules": validated,
    }
    if not dry_run:
        (legacy_dir / "migration_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrazione AI-LAB Resource Discovery -> resource_discovery/")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Cartella radice di AI-LAB-Studio")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("resource_discovery_migration.json"),
        help="File JSON di configurazione migrazione",
    )
    parser.add_argument("--remove-old", action="store_true", help="Rimuove le vecchie cartelle dopo il backup in legacy/")
    parser.add_argument("--dry-run", action="store_true", help="Simula la migrazione senza scrivere file")
    args = parser.parse_args(argv)

    report = run_migration(
        project_root=args.root.resolve(),
        config_file=args.config.resolve(),
        remove_old=args.remove_old,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
