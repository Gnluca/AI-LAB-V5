from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QFileDialog, QMessageBox)
from models.artifact import Artifact

# Estensioni testuali importabili nella Knowledge Base (colonna artifacts.content).
TEXT_EXTENSIONS = (".txt", ".md", ".rst", ".py", ".json", ".csv", ".sql", ".log",
                   ".yaml", ".yml", ".ini", ".toml", ".cfg")
MAX_IMPORT_BYTES = 2 * 1024 * 1024


class ArtifactsView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        layout = QVBoxLayout(self)
        title = QLabel("Artifacts · Knowledge Base")
        title.setStyleSheet("font-size:18pt;font-weight:700;")
        layout.addWidget(title)
        toolbar = QHBoxLayout()
        import_button = QPushButton("Importa documento…")
        import_button.clicked.connect(self.import_document)
        toolbar.addWidget(import_button)
        self.delete_button = QPushButton("Elimina selezionato")
        self.delete_button.clicked.connect(self.delete_selected)
        toolbar.addWidget(self.delete_button)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)
        self.items = QListWidget()
        layout.addWidget(self.items)
        self.refresh()

    def refresh(self):
        self.items.clear()
        for artifact in self.context.artifacts.list_for_project(self.context.default_project.id):
            item = QListWidgetItem(f"{artifact.name}  ·  {artifact.artifact_type}  ·  {artifact.created_at}")
            item.setToolTip(artifact.file_path or artifact.content[:500])
            item.setData(Qt.ItemDataRole.UserRole, artifact.id)
            self.items.addItem(item)
        has_items = self.items.count() > 0
        if not has_items:
            self.items.addItem("Nessun artifact salvato.")
        self.delete_button.setEnabled(has_items)

    @staticmethod
    def _read_text(path):
        data = path.read_bytes()
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("Codifica del file non riconosciuta (attesi UTF-8 o Windows-1252).")

    def import_document(self):
        pattern = " ".join(f"*{ext}" for ext in TEXT_EXTENSIONS)
        files, _ = QFileDialog.getOpenFileNames(
            self, "Importa documenti nella Knowledge Base", "", f"Documenti di testo ({pattern})")
        errors = []
        imported = 0
        for name in files:
            path = Path(name)
            try:
                if path.suffix.lower() not in TEXT_EXTENSIONS:
                    raise ValueError("estensione non supportata")
                if path.stat().st_size > MAX_IMPORT_BYTES:
                    raise ValueError("file superiore a 2 MB")
                content = self._read_text(path)
                if not content.strip():
                    raise ValueError("file vuoto")
                artifact = self.context.artifacts.create(Artifact(
                    id=None, project_id=self.context.default_project.id, conversation_id=None,
                    name=path.name, artifact_type=path.suffix.lower().lstrip("."),
                    content=content, file_path=str(path)))
                self.context.events.artifact_created.emit(artifact)
                imported += 1
            except (OSError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
        if imported:
            self.context.logger.info(f"Knowledge Base: importati {imported} documenti")
        if errors:
            QMessageBox.warning(self, "Importazione incompleta", "\n".join(errors))
        self.refresh()

    def delete_selected(self):
        item = self.items.currentItem()
        artifact_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if artifact_id is None:
            return
        self.context.artifacts.delete(artifact_id)
        self.refresh()
