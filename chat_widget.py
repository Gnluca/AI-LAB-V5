"""Widget di chat riutilizzabile basato su PyQt6.

Fornisce l'interfaccia grafica per la conversazione interattiva (transcript,
campo di input, pulsante invio e selettore modelli), delegando la logica di business
e lo streaming ad AppContext, ConversationService e ChatWorker.
"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.ollama_service import OllamaError
from core.grounding import finalize_response, source_names
from ui.fonts import sanitize_widget_font


class ChatWorker(QThread):
    """Worker in background per gestire lo streaming asincrono con Ollama senza bloccare la GUI."""

    chunk_received = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, service: Any, model: str, messages: list[dict[str, str]], options: dict | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self.model = model
        self.messages = messages
        self.options = options

    def run(self) -> None:
        collected: list[str] = []
        try:
            for chunk in self.service.chat_stream(self.model, self.messages, options=self.options):
                collected.append(chunk)
                self.chunk_received.emit(chunk)
            self.completed.emit("".join(collected))
        except Exception as exc:
            self.failed.emit(str(exc))


class ChatWidget(QWidget):
    """Widget principale della chat integrabile in qualsiasi vista o finestra di AI-LAB Studio."""

    def __init__(self, context: Any, conversation_id: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.conversation_id = conversation_id or getattr(context, "default_conversation", None)
        self.worker: ChatWorker | None = None
        self._assistant_buffer = ""
        self._pending_chunks = ()
        self._build_ui()
        self._load_history()
        self.refresh_models()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Toolbar superiore (Modello e aggiornamento)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Modello Ollama:"))
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(220)
        toolbar.addWidget(self.model_combo)

        refresh_button = QPushButton("Aggiorna modelli")
        refresh_button.clicked.connect(self.refresh_models)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        # Transcript della conversazione
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("La conversazione apparirà qui…")
        sanitize_widget_font(self.transcript)
        self.transcript.document().setDefaultFont(self.transcript.font())
        layout.addWidget(self.transcript, 1)

        # Area di composizione messaggio
        composer = QHBoxLayout()
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Scrivi un messaggio…")
        sanitize_widget_font(self.input_field)
        self.input_field.returnPressed.connect(self.send_message)
        composer.addWidget(self.input_field, 1)

        self.send_button = QPushButton("Invia")
        self.send_button.clicked.connect(self.send_message)
        composer.addWidget(self.send_button)
        layout.addLayout(composer)

        # Barra di stato locale
        self.status_label = QLabel("Pronto")
        layout.addWidget(self.status_label)

    def _load_history(self) -> None:
        if not self.conversation_id or not hasattr(self.context, "messages"):
            return
        conv_id = getattr(self.conversation_id, "id", self.conversation_id)
        for message in self.context.messages.list_for_conversation(conv_id):
            self._append_message(message.role, message.content)

    def _append_message(self, role: str, content: str) -> None:
        label = {"user": "Tu", "assistant": "AI", "system": "Sistema"}.get(role, role)
        self.transcript.append(f"<b>{label}:</b> {self._html_escape(content)}")
        self.transcript.ensureCursorVisible()

    @staticmethod
    def _html_escape(value: str) -> str:
        return (
            (value or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )

    def refresh_models(self) -> None:
        self.status_label.setText("Connessione a Ollama…")
        try:
            models = self.context.ollama.list_models()
            selected = self.model_combo.currentText()
            self.model_combo.clear()
            self.model_combo.addItems(models)
            if selected in models:
                self.model_combo.setCurrentText(selected)
            elif getattr(self.context.settings, "default_model", "") in models:
                self.model_combo.setCurrentText(self.context.settings.default_model)
            self.status_label.setText(
                f"{len(models)} modelli disponibili" if models else "Nessun modello installato in Ollama"
            )
        except OllamaError as exc:
            self.status_label.setText("Ollama non disponibile")
            if hasattr(self.context, "logger"):
                self.context.logger.warning(str(exc))

    def _generation_options(self) -> dict[str, Any]:
        settings = getattr(self.context, "settings", None)
        if settings is None:
            return {"temperature": 0.0, "num_ctx": 4096, "seed": 0}
        return {
            "temperature": getattr(settings, "llm_temperature", 0.0),
            "num_ctx": getattr(settings, "llm_num_ctx", 4096),
            "seed": 0,
        }

    def _store_and_show(self, role: str, content: str, model: str = "") -> None:
        conv_id = getattr(self.conversation_id, "id", self.conversation_id)
        if hasattr(self.context, "messages") and conv_id is not None:
            self.context.messages.create(
                Message(
                    id=None,
                    conversation_id=conv_id,
                    role=role,
                    content=content,
                    model=model,
                )
            )
        if hasattr(self.context, "conversations") and conv_id is not None:
            self.context.conversations.touch(conv_id)
        self._append_message(role, content)

    def send_message(self) -> None:
        text = self.input_field.text().strip()
        model = self.model_combo.currentText().strip()
        if not text:
            return
        if self.worker is not None and self.worker.isRunning():
            return

        project_id = getattr(getattr(self.context, "default_project", None), "id", 1)
        max_chars = getattr(getattr(self.context, "settings", None), "rag_max_context_chars", 6000)

        # 1) Retrieval dalla Knowledge Base ed elaborazione piano di chat
        retrieval = self.context.retriever.retrieve(project_id, text)
        from core.grounding import plan_response, GENERATE
        plan = plan_response(text, retrieval, max_chars)

        if hasattr(self.context, "logger"):
            self.context.logger.info(
                f"ChatWidget RAG: stato={retrieval.status} documenti={retrieval.documents_indexed} "
                f"frammenti={retrieval.chunks_indexed} recuperati={len(retrieval.chunks)} azione={plan.action}"
            )

        # 2) Gestione rifiuti o fallback diretti se previsti
        if plan.action not in (GENERATE, "generate_direct"):
            self._store_and_show("user", text)
            self.input_field.clear()
            role = "system" if plan.action == "refuse_index" else "assistant"
            self._store_and_show(role, plan.text)
            self.status_label.setText("Nessun frammento pertinente nella Knowledge Base")
            return

        if not model:
            QMessageBox.warning(self, "Modello non selezionato", "Seleziona un modello Ollama prima di inviare il messaggio.")
            return

        self._store_and_show("user", text, model)
        self.input_field.clear()
        self.send_button.setEnabled(False)
        self.model_combo.setEnabled(False)
        self.status_label.setText(f"{model}: generazione in corso…")

        self._assistant_buffer = ""
        self._pending_chunks = plan.chunks
        self.transcript.append("<b>AI:</b> ")

        self.worker = ChatWorker(
            self.context.ollama,
            model,
            list(plan.messages),
            self._generation_options(),
            self,
        )
        self.worker.chunk_received.connect(self._on_chunk)
        self.worker.completed.connect(self._on_completed)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def _on_chunk(self, chunk: str) -> None:
        self._assistant_buffer += chunk
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(chunk)
        self.transcript.setTextCursor(cursor)
        self.transcript.ensureCursorVisible()

    def _on_completed(self, response: str) -> None:
        final = finalize_response(response, self._pending_chunks)
        if final.suffix:
            cursor = self.transcript.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText(final.suffix)
            self.transcript.setTextCursor(cursor)
            self.transcript.ensureCursorVisible()

        conv_id = getattr(self.conversation_id, "id", self.conversation_id)
        if final.text.strip() and hasattr(self.context, "messages") and conv_id is not None:
            self.context.messages.create(
                Message(
                    id=None,
                    conversation_id=conv_id,
                    role="assistant",
                    content=final.text,
                    model=self.model_combo.currentText(),
                )
            )
            if hasattr(self.context, "conversations"):
                self.context.conversations.touch(conv_id)

        sources = "; ".join(source_names(self._pending_chunks))
        self.status_label.setText(f"Risposta completata · fonti: {sources}" if sources else "Risposta completata")

    def _on_failed(self, error: str) -> None:
        self.status_label.setText("Errore Ollama")
        self.transcript.append(f"<span style='color:#d9534f'><b>Errore:</b> {self._html_escape(error)}</span>")
        if hasattr(self.context, "logger"):
            self.context.logger.error(error)

    def _worker_finished(self) -> None:
        self.send_button.setEnabled(True)
        self.model_combo.setEnabled(True)
        self.input_field.setFocus()
        self.worker = None
