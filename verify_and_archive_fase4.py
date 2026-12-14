from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from core.app_context import AppContext
from storage.database import DatabaseManager
from storage.project_repository import ProjectRepository
from storage.conversation_repository import ConversationRepository
from storage.message_repository import MessageRepository
from storage.artifact_repository import ArtifactRepository


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_phase4() -> AppContext:
    ctx = AppContext()

    # 1. Verifica percorso database esclusivo
    assert ctx.db_path.name == "ai_lab_studio.sqlite3", f"DB non valido: {ctx.db_path}"
    assert ctx.db_path.parent.name == "data", f"Cartella DB non valida: {ctx.db_path}"

    # 2. Verifica istanze esposte su AppContext
    assert isinstance(ctx.database, DatabaseManager), "self.database non è DatabaseManager"
    assert isinstance(ctx.projects, ProjectRepository), "self.projects non è ProjectRepository"
    assert isinstance(ctx.conversations, ConversationRepository), "self.conversations non è ConversationRepository"
    assert isinstance(ctx.messages, MessageRepository), "self.messages non è MessageRepository"
    assert isinstance(ctx.artifacts, ArtifactRepository), "self.artifacts non è ArtifactRepository"

    # 3. Verifica che la GUI possa essere istanziata senza errori (offscreen smoke check)
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow(context=ctx)
    assert win is not None, "MainWindow non istanziata"
    win.close()

    return ctx


def archive_root_app_context(project_root: Path) -> None:
    root_bridge = project_root / "app_context.py"
    if not root_bridge.exists():
        print("Nessun app_context.py nella root da archiviare.")
        return

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = project_root / ".cleanup-backup" / f"fase4_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    dest = backup_dir / "app_context.py"
    digest = sha256_file(root_bridge)
    shutil.move(str(root_bridge), str(dest))

    manifest = {
        "phase": "Fase 4 Completion",
        "timestamp_utc": ts,
        "archived_files": [
            {
                "original_path": "app_context.py",
                "archived_path": str(dest.relative_to(project_root)),
                "sha256": digest,
            }
        ],
    }
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Archiviato in sicurezza: {dest} (SHA-256: {digest})")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    context = verify_phase4()
    context.close()
    print("Verifica Fase 4 superata (persistenza + smoke test GUI).")
    archive_root_app_context(root)
