#!/usr/bin/env python3
"""Conservative cleanup for the AI-LAB Studio legacy root modules.

Default mode is dry-run. With --apply, files are moved (never deleted) into a
 timestamped .cleanup-backup/<timestamp>/ tree. The script refuses to move a
 Python file when another project file imports its module name.

Run from any directory:
    python cleanup_duplicates.py /path/to/AI-LAB-Studio
    python cleanup_duplicates.py /path/to/AI-LAB-Studio --apply
"""
from __future__ import annotations

import argparse
import ast
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# These are legacy root-level modules whose canonical replacements are already
# present in core/, models/ and storage/. app_context.py is intentionally not in
# this list: app.py still imports it and it is the current composition bridge.
ORPHAN_CANDIDATES = {
    "artifact.py.py",
    "artifact_repository.py",
    "conversation.py",
    "conversation_repository.py",
    "database.py",
    "message.py",
    "message_repository.py",
    "paths.py",
    "project.py",
    "project_repository.py",
}

# SQL files are not treated as safe duplicates: the archive contains an old
# UUID schema and a newer integer-ID schema with different columns.
SCHEMA_CONFLICTS = {"001_initial.sql"}


def python_files(root: Path) -> list[Path]:
    return sorted(
        p for p in root.rglob("*.py")
        if ".cleanup-backup" not in p.parts and "__pycache__" not in p.parts
    )


def module_name(path: Path, root: Path) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    # artifact.py.py is a filename, but its importable stem is artifact.py;
    # it cannot be imported by a normal `import artifact`, so flag it only by
    # exact filename checks and do not invent a false importer.
    return ".".join(parts)


def imported_modules(path: Path, root: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError):
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                found.add(node.module)
            elif node.level > 0:
                # Resolve `from .paths` relative to the importing package so
                # `core.paths` does not falsely block the root `paths.py`.
                package_parts = list(path.relative_to(root).parent.parts)
                if node.level > len(package_parts) + 1:
                    continue
                prefix = package_parts[: len(package_parts) + 1 - node.level]
                if node.module:
                    prefix += node.module.split(".")
                found.add(".".join(prefix))
    return found


def build_importers(root: Path) -> dict[str, list[Path]]:
    importers: dict[str, list[Path]] = {}
    for path in python_files(root):
        for imported in imported_modules(path, root):
            importers.setdefault(imported, []).append(path)
    return importers


def is_imported(candidate: Path, root: Path, importers: dict[str, list[Path]]) -> list[Path]:
    name = module_name(candidate, root)
    # Normal root modules are addressed by their filename stem. A double .py
    # filename is deliberately not considered importable as `artifact`.
    if candidate.name.endswith(".py.py"):
        names = {candidate.name[:-6], name}
    else:
        names = {candidate.stem, name}
    result: list[Path] = []
    for imported_name, paths in importers.items():
        if imported_name in names or any(imported_name.startswith(n + ".") for n in names):
            result.extend(paths)
    return sorted(set(result))


def print_plan(root: Path, importers: dict[str, list[Path]]) -> tuple[list[Path], list[tuple[Path, list[Path]]]]:
    safe: list[Path] = []
    blocked: list[tuple[Path, list[Path]]] = []
    for name in sorted(ORPHAN_CANDIDATES):
        path = root / name
        if not path.exists():
            continue
        users = is_imported(path, root, importers)
        if users:
            blocked.append((path, users))
        else:
            safe.append(path)

    print(f"Progetto: {root}")
    print("\n[SAFE ORPHANS] nessun import rilevato; con --apply saranno ARCHIVIATI:")
    for p in safe:
        print(f"  - {p.relative_to(root)}")
    if blocked:
        print("\n[BLOCKED] non toccati perché risultano importati:")
        for p, users in blocked:
            print(f"  - {p.relative_to(root)}")
            for user in users:
                print(f"      usato da {user.relative_to(root)}")
    print("\n[PRESERVED BY DESIGN]")
    print("  - app_context.py: app.py lo importa ancora")
    print("  - core/, models/, storage/: canonici secondo README.md")
    print("  - root/001_initial.sql e storage/001_initial.sql: schema diversi; decisione manuale")
    print("  - __pycache__/*.pyc: eliminabili separatamente come artefatti generati")
    return safe, blocked


def archive_generated(root: Path, backup: Path, apply: bool) -> int:
    generated = sorted(
        p for p in root.rglob("*")
        if p.is_file() and (p.suffix == ".pyc" or "__pycache__" in p.parts)
        and ".cleanup-backup" not in p.parts
    )
    if generated:
        print("\n[GENERATED FILES]")
        for p in generated:
            print(f"  - {'ARCHIVE' if apply else 'would archive'} {p.relative_to(root)}")
            if apply:
                target = backup / p.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(target))
        if apply:
            for directory in sorted({p.parent for p in generated}, reverse=True):
                if directory.exists() and not any(directory.iterdir()):
                    directory.rmdir()
    return len(generated)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory AI-LAB-Studio")
    parser.add_argument("--apply", action="store_true", help="archive files; default is dry-run")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    if not (root / "README.md").exists() or not (root / "core").is_dir():
        parser.error(f"directory non riconosciuta: {root}")

    importers = build_importers(root)
    safe, _ = print_plan(root, importers)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = root / ".cleanup-backup" / timestamp
    if args.apply:
        backup.mkdir(parents=True, exist_ok=True)
        for path in safe:
            target = backup / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))
            print(f"ARCHIVED {path.relative_to(root)} -> {target.relative_to(root)}")
    generated_count = archive_generated(root, backup, args.apply)
    if args.apply:
        print(f"\nBackup reversibile: {backup}")
        print("Ripristino: ricopiare i file dal backup nelle rispettive posizioni.")
    else:
        print("\nDRY-RUN: nessun file modificato. Aggiungere --apply per archiviare i candidati e i .pyc.")
    print(f"Candidati Python: {len(safe)}; artefatti generati: {generated_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
