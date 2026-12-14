"""
AI-LAB-Studio Repository Auditor (Python 3.12+).

Esegue un audit statico completo del repository AI-LAB-Studio tramite `pathlib` e `ast`
senza modificare né eliminare file sorgente, generando:
1. reports/empty_files.md
2. reports/legacy_imports.md
3. reports/duplicate_candidates.md
4. reports/source_of_truth_violations.md
5. reports/rag_memory_validation.md
6. .cleanup-backup/YYYYMMDD_HHMMSS/archive_candidates.json
7. DEPENDENCY_MAP_AUTOGEN.md
8. PROJECT_AUDIT_AUTOGEN.md
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import logging
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger("ai_lab_studio.repository_audit")

EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".cleanup-backup",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        "env",
        "build",
        "dist",
        "node_modules",
        "reports",
    }
)

LEGACY_TARGET_MODULES: frozenset[str] = frozenset(
    {
        "database_manager",
        "chat_service",
        "conversation_service",
        "conversation",
        "message",
        "project",
    }
)

TODO_REGEX = re.compile(r"\b(TODO|FIXME)\b", re.IGNORECASE)

SOURCE_OF_TRUTH_DOMAINS: dict[str, dict[str, Any]] = {
    "Database": {
        "canonical_prefix": "database/database_manager.py",
        "allowed_prefixes": ("database/", "storage/001_initial.sql"),
        "keywords": ("database_manager", "database.py", "repository.py", ".sqlite3", ".db", "001_initial"),
    },
    "Providers": {
        "canonical_prefix": "providers/",
        "allowed_prefixes": ("providers/",),
        "keywords": ("provider.py", "ollama_service.py"),
    },
    "Services": {
        "canonical_prefix": "services/",
        "allowed_prefixes": ("services/",),
        "keywords": ("chat_service.py", "conversation_service.py"),
    },
    "Models": {
        "canonical_prefix": "models/",
        "allowed_prefixes": ("models/",),
        "keywords": ("artifact.py", "conversation.py", "message.py", "project.py", "model_registry.py"),
    },
    "Memory": {
        "canonical_prefix": "src/memory/",
        "allowed_prefixes": ("src/memory/",),
        "keywords": ("memory_manager.py", "working_memory.py", "long_term_memory.py", "vector_memory.py"),
    },
    "RAG": {
        "canonical_prefix": "rag/",
        "allowed_prefixes": ("rag/",),
        "keywords": ("rag_service.py", "grounding.py"),
    },
}


@dataclass(slots=True)
class EmptyFileFinding:
    """Rappresenta un file vuoto, corto (< 10 righe), solo `pass` o con TODO/FIXME."""

    rel_path: str
    size_bytes: int
    total_lines: int
    is_empty: bool
    is_under_10_lines: bool
    is_pass_only: bool
    todo_markers: list[tuple[int, str]] = field(default_factory=list)


@dataclass(slots=True)
class LegacyImportFinding:
    """Singolo import legacy rilevato via AST."""

    rel_path: str
    import_stmt: str
    line: int
    matched_target: str


@dataclass(slots=True)
class DuplicateSymbolFinding:
    """Rilevamento di file, classi o funzioni omonime/duplicate."""

    kind: str  # "file_name" | "class" | "function"
    name: str
    locations: list[str]
    identical_hashes: bool = False


@dataclass(slots=True)
class ArchitectureViolation:
    """Violazione delle regole Source of Truth o Memory/RAG."""

    domain: str
    rel_path: str
    severity: str  # "ERROR" | "WARNING"
    message: str
    line: int | None = None


def configure_logging(verbose: bool = False) -> None:
    """Inizializza logging dettagliato su stdout."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


def iter_repository_files(
    repo_root: Path,
    extensions: tuple[str, ...] | None = None,
) -> Iterable[Path]:
    """Itera ricorsivamente sui file del repository escludendo directory di sistema/build."""
    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(repo_root).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts):
            continue
        if extensions is not None and path.suffix.lower() not in extensions:
            continue
        yield path


def _is_pass_only_module(tree: ast.Module) -> bool:
    """Verifica tramite AST se il modulo contiene solo docstring opzionale e `pass` / `...`."""
    body_stmts: list[ast.stmt] = []
    for idx, stmt in enumerate(tree.body):
        if (
            idx == 0
            and isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        body_stmts.append(stmt)

    if not body_stmts:
        return False

    for stmt in body_stmts:
        if isinstance(stmt, ast.Pass):
            continue
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is Ellipsis
        ):
            continue
        return False
    return True


def _extract_import_entries(tree: ast.AST) -> list[tuple[int, str, str]]:
    """Estrae `(linea, testo_import, modulo_base)` da un albero AST."""
    entries: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                stmt_str = f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
                entries.append((node.lineno, stmt_str, alias.name))
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            mod = node.module or ""
            names_str = ", ".join(
                f"{a.name} as {a.asname}" if a.asname else a.name for a in node.names
            )
            stmt_str = f"from {prefix}{mod} import {names_str}"
            if node.level == 0 and node.module:
                entries.append((node.lineno, stmt_str, node.module))
            else:
                for alias in node.names:
                    entries.append((node.lineno, stmt_str, alias.name))
    return entries


def analyze_repository(repo_root: Path) -> dict[str, Any]:
    """Esegue tutte le analisi statiche sul repository e restituisce i risultati aggregati."""
    py_files = list(iter_repository_files(repo_root, extensions=(".py",)))
    all_files = list(iter_repository_files(repo_root))

    empty_findings: list[EmptyFileFinding] = []
    legacy_imports: list[LegacyImportFinding] = []
    sot_violations: list[ArchitectureViolation] = []
    rag_memory_findings: list[ArchitectureViolation] = []
    dependency_graph: dict[str, set[str]] = defaultdict(set)

    files_by_name: dict[str, list[Path]] = defaultdict(list)
    classes_by_name: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    funcs_by_name: dict[str, list[tuple[str, int, str]]] = defaultdict(list)

    parse_errors: list[str] = []

    logger.info("Trovati %d file totali e %d file Python da analizzare.", len(all_files), len(py_files))

    for file_path in all_files:
        rel_path = file_path.relative_to(repo_root).as_posix()
        files_by_name[file_path.name].append(file_path)

        # Controllo file completamente vuoti anche non Python
        if file_path.suffix.lower() != ".py":
            size_bytes = file_path.stat().st_size
            if size_bytes == 0:
                empty_findings.append(
                    EmptyFileFinding(
                        rel_path=rel_path,
                        size_bytes=0,
                        total_lines=0,
                        is_empty=True,
                        is_under_10_lines=False,
                        is_pass_only=False,
                    )
                )

    for py_path in py_files:
        rel_path = py_path.relative_to(repo_root).as_posix()
        size_bytes = py_path.stat().st_size

        try:
            source = py_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.error("Errore lettura file %s: %s", rel_path, exc)
            parse_errors.append(f"{rel_path}: {exc}")
            continue

        lines = source.splitlines()
        total_lines = len(lines)
        todo_markers: list[tuple[int, str]] = [
            (idx, line.strip())
            for idx, line in enumerate(lines, start=1)
            if TODO_REGEX.search(line)
        ]

        tree: ast.Module | None = None
        try:
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError as exc:
            logger.warning("SyntaxError durante parsing AST di %s (riga %s): %s", rel_path, exc.lineno, exc.msg)
            parse_errors.append(f"{rel_path}:{exc.lineno}: SyntaxError ({exc.msg})")

        is_empty = size_bytes == 0 or total_lines == 0 or source.strip() == ""
        is_under_10 = not is_empty and total_lines < 10
        is_pass_only = bool(tree is not None and not is_empty and _is_pass_only_module(tree))

        if is_empty or is_under_10 or is_pass_only or todo_markers:
            empty_findings.append(
                EmptyFileFinding(
                    rel_path=rel_path,
                    size_bytes=size_bytes,
                    total_lines=total_lines,
                    is_empty=is_empty,
                    is_under_10_lines=is_under_10,
                    is_pass_only=is_pass_only,
                    todo_markers=todo_markers,
                )
            )

        if tree is None:
            continue

        # 2. Legacy Imports & 7. Dependency Graph
        module_name = rel_path[:-3].replace("/", ".")
        if module_name.endswith(".__init__"):
            module_name = module_name[:-9]

        import_entries = _extract_import_entries(tree)
        for line_no, stmt_str, imported_mod in import_entries:
            dependency_graph[module_name].add(imported_mod)

            top_mod = imported_mod.split(".", 1)[0]
            leaf_mod = imported_mod.rsplit(".", 1)[-1]
            matched_target: str | None = None
            if top_mod in LEGACY_TARGET_MODULES:
                matched_target = top_mod
            elif leaf_mod in LEGACY_TARGET_MODULES and not imported_mod.startswith("models.") and not imported_mod.startswith("services.") and not imported_mod.startswith("database."):
                matched_target = leaf_mod

            if matched_target is not None:
                legacy_imports.append(
                    LegacyImportFinding(
                        rel_path=rel_path,
                        import_stmt=stmt_str,
                        line=line_no,
                        matched_target=matched_target,
                    )
                )

            # 5. Memory/RAG Validation sugli import
            if rel_path.startswith("src/memory/"):
                forbidden = {"api", "ui", "widgets", "providers"}
                if top_mod.lower() in forbidden:
                    rag_memory_findings.append(
                        ArchitectureViolation(
                            domain="Memory",
                            rel_path=rel_path,
                            severity="ERROR",
                            line=line_no,
                            message=f"`src/memory/` non deve importare `{top_mod}` ({stmt_str}).",
                        )
                    )

            if rel_path.startswith("rag/"):
                if top_mod.lower() in {"api", "ui", "widgets"}:
                    rag_memory_findings.append(
                        ArchitectureViolation(
                            domain="RAG",
                            rel_path=rel_path,
                            severity="ERROR",
                            line=line_no,
                            message=f"`rag/` non deve dipendere dal layer UI/API `{top_mod}` ({stmt_str}).",
                        )
                    )

        # 3. Raccolta classi e funzioni top-level per analisi duplicati
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                dump_hash = hashlib.sha256(ast.dump(node, include_attributes=False).encode("utf-8")).hexdigest()
                classes_by_name[node.name].append((rel_path, node.lineno, dump_hash))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                dump_hash = hashlib.sha256(ast.dump(node, include_attributes=False).encode("utf-8")).hexdigest()
                funcs_by_name[node.name].append((rel_path, node.lineno, dump_hash))

    # 3. Costruzione lista duplicati
    duplicate_findings: list[DuplicateSymbolFinding] = []
    for fname, paths in sorted(files_by_name.items()):
        if fname == "__init__.py" or len(paths) < 2:
            continue
        hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        duplicate_findings.append(
            DuplicateSymbolFinding(
                kind="file_name",
                name=fname,
                locations=[p.relative_to(repo_root).as_posix() for p in paths],
                identical_hashes=(len(hashes) == 1),
            )
        )

    for cls_name, occs in sorted(classes_by_name.items()):
        if len(occs) < 2:
            continue
        hashes = {h for _, _, h in occs}
        duplicate_findings.append(
            DuplicateSymbolFinding(
                kind="class",
                name=cls_name,
                locations=[f"{p}:{ln}" for p, ln, _ in occs],
                identical_hashes=(len(hashes) == 1),
            )
        )

    for fn_name, occs in sorted(funcs_by_name.items()):
        if fn_name.startswith("__") and fn_name.endswith("__"):
            continue
        if len(occs) < 2:
            continue
        hashes = {h for _, _, h in occs}
        duplicate_findings.append(
            DuplicateSymbolFinding(
                kind="function",
                name=fn_name,
                locations=[f"{p}:{ln}" for p, ln, _ in occs],
                identical_hashes=(len(hashes) == 1),
            )
        )

    # 4. Source Of Truth Validation
    sot_doc = repo_root / "SOURCE_OF_TRUTH.md"
    if not sot_doc.exists():
        sot_violations.append(
            ArchitectureViolation(
                domain="Governance",
                rel_path="SOURCE_OF_TRUTH.md",
                severity="WARNING",
                message="File `SOURCE_OF_TRUTH.md` non trovato nella root del repository.",
            )
        )

    for domain, rules in SOURCE_OF_TRUTH_DOMAINS.items():
        canonical_target = repo_root / rules["canonical_prefix"]
        if not canonical_target.exists():
            sot_violations.append(
                ArchitectureViolation(
                    domain=domain,
                    rel_path=rules["canonical_prefix"],
                    severity="ERROR",
                    message=f"Percorso canonico mancante per {domain}: `{rules['canonical_prefix']}`.",
                )
            )

        allowed_prefixes: tuple[str, ...] = rules["allowed_prefixes"]
        keywords: tuple[str, ...] = rules["keywords"]
        for file_path in all_files:
            rel_path = file_path.relative_to(repo_root).as_posix()
            if rel_path.startswith("tests/") or rel_path.startswith("docs/") or rel_path.startswith("tools/"):
                continue
            if any(rel_path == p or rel_path.startswith(p) for p in allowed_prefixes):
                continue
            lower_name = file_path.name.lower()
            if any(kw in lower_name for kw in keywords):
                sot_violations.append(
                    ArchitectureViolation(
                        domain=domain,
                        rel_path=rel_path,
                        severity="ERROR",
                        message=(
                            f"File `{rel_path}` fuori dal percorso Source of Truth "
                            f"`{rules['canonical_prefix']}`."
                        ),
                    )
                )

    # 5. Controlli strutturali Memory/RAG
    for doc_name in ("MEMORY_ARCHITECTURE.md", "RAG_ARCHITECTURE.md"):
        if not (repo_root / doc_name).exists():
            rag_memory_findings.append(
                ArchitectureViolation(
                    domain="Documentation",
                    rel_path=doc_name,
                    severity="WARNING",
                    message=f"Documento architetturale `{doc_name}` assente nella root.",
                )
            )

    rag_dir = repo_root / "rag"
    if rag_dir.exists():
        rag_files = [p.name for p in rag_dir.glob("*.py")]
        if "rag_service.py" not in rag_files:
            rag_memory_findings.append(
                ArchitectureViolation(
                    domain="RAG",
                    rel_path="rag/",
                    severity="WARNING",
                    message="Manca modulo di retrieval/orchestration (`rag/rag_service.py`).",
                )
            )
        if "grounding.py" not in rag_files:
            rag_memory_findings.append(
                ArchitectureViolation(
                    domain="RAG",
                    rel_path="rag/",
                    severity="WARNING",
                    message="Manca modulo di grounding (`rag/grounding.py`).",
                )
            )

    return {
        "total_files": len(all_files),
        "python_files": len(py_files),
        "parse_errors": parse_errors,
        "empty_findings": empty_findings,
        "legacy_imports": legacy_imports,
        "duplicate_findings": duplicate_findings,
        "sot_violations": sot_violations,
        "rag_memory_findings": rag_memory_findings,
        "dependency_graph": dependency_graph,
    }


def write_reports(repo_root: Path, results: dict[str, Any]) -> Path:
    """Scrive tutti i report Markdown e il manifest JSON di archiviazione sicura."""
    reports_dir = repo_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    ts_human = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    ts_folder = now_utc.strftime("%Y%m%d_%H%M%S")

    empty_findings: list[EmptyFileFinding] = results["empty_findings"]
    legacy_imports: list[LegacyImportFinding] = results["legacy_imports"]
    duplicate_findings: list[DuplicateSymbolFinding] = results["duplicate_findings"]
    sot_violations: list[ArchitectureViolation] = results["sot_violations"]
    rag_memory_findings: list[ArchitectureViolation] = results["rag_memory_findings"]
    dependency_graph: dict[str, set[str]] = results["dependency_graph"]
    parse_errors: list[str] = results["parse_errors"]

    # 1. reports/empty_files.md
    empty_lines = [
        "# Empty, Short, Stub & TODO Files Report",
        "",
        f"Generato il: **{ts_human}**",
        "",
        "## Riepilogo",
        f"- File vuoti: **{sum(1 for f in empty_findings if f.is_empty)}**",
        f"- File < 10 righe: **{sum(1 for f in empty_findings if f.is_under_10_lines)}**",
        f"- File solo `pass`: **{sum(1 for f in empty_findings if f.is_pass_only)}**",
        f"- File con TODO/FIXME: **{sum(1 for f in empty_findings if f.todo_markers)}**",
        "",
        "## Dettaglio",
        "",
    ]
    if not empty_findings:
        empty_lines.append("_Nessuna anomalia rilevata._")
    else:
        for item in empty_findings:
            tags: list[str] = []
            if item.is_empty:
                tags.append("EMPTY")
            if item.is_under_10_lines:
                tags.append("<10_LINES")
            if item.is_pass_only:
                tags.append("PASS_ONLY")
            if item.todo_markers:
                tags.append(f"TODO/FIXME({len(item.todo_markers)})")
            empty_lines.append(
                f"- `{item.rel_path}` — `{', '.join(tags)}` ({item.size_bytes} B, {item.total_lines} righe)"
            )
            for line_no, marker_text in item.todo_markers:
                empty_lines.append(f"  - Riga {line_no}: `{marker_text}`")
    (reports_dir / "empty_files.md").write_text("\n".join(empty_lines) + "\n", encoding="utf-8")

    # 2. reports/legacy_imports.md (Formato richiesto)
    legacy_lines = [
        "# Legacy Imports Report",
        "",
        f"Generato il: **{ts_human}**",
        "",
    ]
    if not legacy_imports:
        legacy_lines.append("_Nessun import legacy rilevato._")
    else:
        for imp in legacy_imports:
            legacy_lines.extend(
                [
                    "FILE:",
                    imp.rel_path,
                    "",
                    "IMPORT:",
                    imp.import_stmt,
                    "",
                    "LINEA:",
                    str(imp.line),
                    "",
                    "---",
                    "",
                ]
            )
    (reports_dir / "legacy_imports.md").write_text("\n".join(legacy_lines).rstrip() + "\n", encoding="utf-8")

    # 3. reports/duplicate_candidates.md
    dup_lines = [
        "# Duplicate Candidates Report",
        "",
        f"Generato il: **{ts_human}**",
        "",
    ]
    if not duplicate_findings:
        dup_lines.append("_Nessun duplicato rilevato._")
    else:
        for dup in duplicate_findings:
            match_label = "AST/Hash IDENTICO" if dup.identical_hashes else "Stesso nome (implementazione diversa)"
            dup_lines.append(f"### [{dup.kind}] `{dup.name}` — {match_label}")
            for loc in dup.locations:
                dup_lines.append(f"- `{loc}`")
            dup_lines.append("")
    (reports_dir / "duplicate_candidates.md").write_text("\n".join(dup_lines).rstrip() + "\n", encoding="utf-8")

    # 4. reports/source_of_truth_violations.md
    sot_lines = [
        "# Source Of Truth Violations Report",
        "",
        f"Generato il: **{ts_human}**",
        "",
    ]
    if not sot_violations:
        sot_lines.append("_Nessuna violazione Source of Truth rilevata._")
    else:
        for v in sot_violations:
            sot_lines.append(f"- **[{v.severity}] [{v.domain}]** `{v.rel_path}`: {v.message}")
    (reports_dir / "source_of_truth_violations.md").write_text("\n".join(sot_lines) + "\n", encoding="utf-8")

    # 5. reports/rag_memory_validation.md
    rm_lines = [
        "# Memory & RAG Architecture Validation Report",
        "",
        f"Generato il: **{ts_human}**",
        "",
    ]
    if not rag_memory_findings:
        rm_lines.append("_Nessuna anomalia architetturale rilevata su `src/memory/` e `rag/`._")
    else:
        for v in rag_memory_findings:
            line_suffix = f" (riga {v.line})" if v.line is not None else ""
            rm_lines.append(f"- **[{v.severity}] [{v.domain}]** `{v.rel_path}`{line_suffix}: {v.message}")
    (reports_dir / "rag_memory_validation.md").write_text("\n".join(rm_lines) + "\n", encoding="utf-8")

    # 6. .cleanup-backup/YYYYMMDD_HHMMSS/archive_candidates.json (nessuno spostamento file)
    backup_dir = repo_root / ".cleanup-backup" / ts_folder
    backup_dir.mkdir(parents=True, exist_ok=True)
    archive_candidates: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    for v in sot_violations:
        candidate_path = repo_root / v.rel_path
        if candidate_path.is_file() and v.rel_path not in seen_paths:
            seen_paths.add(v.rel_path)
            archive_candidates.append(
                {
                    "path": v.rel_path,
                    "reason": v.message,
                    "domain": v.domain,
                    "action": "review_and_archive_only",
                }
            )

    for dup in duplicate_findings:
        if dup.kind == "file_name":
            for loc in dup.locations:
                if "/" not in loc and loc not in seen_paths and (repo_root / loc).is_file():
                    seen_paths.add(loc)
                    archive_candidates.append(
                        {
                            "path": loc,
                            "reason": f"Duplicato nella root di `{dup.name}` ({', '.join(dup.locations)})",
                            "domain": "RootDuplicate",
                            "action": "review_and_archive_only",
                        }
                    )

    manifest_path = backup_dir / "archive_candidates.json"
    manifest_payload = {
        "generated_at": ts_human,
        "repository_root": str(repo_root),
        "dry_run": True,
        "files_moved": 0,
        "candidates_count": len(archive_candidates),
        "candidates": archive_candidates,
    }
    manifest_path.write_text(json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 7. DEPENDENCY_MAP_AUTOGEN.md
    dep_lines = [
        "# DEPENDENCY_MAP_AUTOGEN",
        "",
        f"Generato il: **{ts_human}**",
        "",
    ]
    for mod in sorted(dependency_graph.keys()):
        deps = sorted(dependency_graph[mod])
        dep_lines.append("```text")
        dep_lines.append(mod)
        dep_lines.append(" ↓")
        if deps:
            for d in deps:
                dep_lines.append(f" {d}")
        else:
            dep_lines.append(" (nessuna dipendenza)")
        dep_lines.append("```")
        dep_lines.append("")
    (repo_root / "DEPENDENCY_MAP_AUTOGEN.md").write_text("\n".join(dep_lines).rstrip() + "\n", encoding="utf-8")

    # 8. PROJECT_AUDIT_AUTOGEN.md
    errors_count = (
        len(parse_errors)
        + sum(1 for v in sot_violations if v.severity == "ERROR")
        + sum(1 for v in rag_memory_findings if v.severity == "ERROR")
    )
    warnings_count = (
        sum(1 for v in sot_violations if v.severity == "WARNING")
        + sum(1 for v in rag_memory_findings if v.severity == "WARNING")
        + len(empty_findings)
    )

    penalty = (
        errors_count * 4
        + len(legacy_imports) * 2
        + len(duplicate_findings) * 2
        + len(empty_findings) * 1
    )
    score = max(0, min(100, 100 - penalty))

    audit_lines = [
        "# PROJECT_AUDIT_AUTOGEN",
        "",
        f"Generato il: **{ts_human}**",
        "",
        "## Metriche Principali",
        f"- **File analizzati (totali / Python):** {results['total_files']} / {results['python_files']}",
        f"- **Errori rilevati:** {errors_count}",
        f"- **Warning rilevati:** {warnings_count}",
        f"- **Duplicati rilevati:** {len(duplicate_findings)}",
        f"- **Import legacy rilevati:** {len(legacy_imports)}",
        f"- **Score repository:** **{score}/100**",
        "",
        "## Artefatti Generati",
        "- `reports/empty_files.md`",
        "- `reports/legacy_imports.md`",
        "- `reports/duplicate_candidates.md`",
        "- `reports/source_of_truth_violations.md`",
        "- `reports/rag_memory_validation.md`",
        f"- `.cleanup-backup/{ts_folder}/archive_candidates.json`",
        "- `DEPENDENCY_MAP_AUTOGEN.md`",
        "- `PROJECT_AUDIT_AUTOGEN.md`",
    ]
    (repo_root / "PROJECT_AUDIT_AUTOGEN.md").write_text("\n".join(audit_lines) + "\n", encoding="utf-8")

    return manifest_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Analizza gli argomenti da riga di comando."""
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="AI-LAB-Studio Repository Auditor")
    parser.add_argument(
        "--root",
        type=Path,
        default=default_root,
        help="Percorso della root del repository AI-LAB-Studio.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Abilita logging dettagliato.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entrypoint principale dello script."""
    if sys.version_info < (3, 12):
        print(
            f"Errore: richiesto Python 3.12+, versione corrente {sys.version.split()[0]}",
            file=sys.stderr,
        )
        return 2

    args = parse_args(argv)
    configure_logging(verbose=args.verbose)
    repo_root = args.root.resolve()

    if not repo_root.is_dir():
        logger.error("Directory repository non valida: %s", repo_root)
        return 1

    logger.info("Avvio AI-LAB-Studio Repository Auditor su: %s", repo_root)
    results = analyze_repository(repo_root)
    manifest_path = write_reports(repo_root, results)
    logger.info("Audit completato in modalità sola lettura. Manifest salvato in: %s", manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())