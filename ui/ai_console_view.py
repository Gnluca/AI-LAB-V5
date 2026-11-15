from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit,
                             QPushButton, QComboBox, QLabel, QMessageBox)
from models.message import Message
from core.ollama_service import OllamaError
from core.grounding import (GENERATE, REFUSE_INDEX, finalize_response, plan_response,
                            source_names)
from ui.fonts import sanitize_widget_font


class ChatWorker(QThread):
    chunk_received = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, service, model, messages, options=None, parent=None):
        super().__init__(parent)
        self.service = service
        self.model = model
        self.messages = messages
        self.options = options

    def run(self):
        collected = []
        try:
            for chunk in self.service.chat_stream(self.model, self.messages, self.options):
                collected.append(chunk)
                self.chunk_received.emit(chunk)
            self.completed.emit("".join(collected))
        except Exception as exc:
            self.failed.emit(str(exc))


class AIConsoleView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.conversation = context.default_conversation
        self.worker = None
        self._assistant_buffer = ""
        self._pending_chunks = ()
        self._build_ui()
        self._load_history()
        self.refresh_models()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Modello Ollama:"))
        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(220)
        toolbar.addWidget(self.model_combo)
        refresh = QPushButton("Aggiorna modelli")
        refresh.clicked.connect(self.refresh_models)
        toolbar.addWidget(refresh)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("La conversazione apparirà qui…")
        # Font in punti valido sia sul widget sia sul documento (evita pointSize == -1).
        sanitize_widget_font(self.transcript)
        self.transcript.document().setDefaultFont(self.transcript.font())
        layout.addWidget(self.transcript, 1)
        composer = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Scrivi un messaggio…")
        sanitize_widget_font(self.input)
        self.input.returnPressed.connect(self.send_message)
        composer.addWidget(self.input, 1)
        self.send_button = QPushButton("Invia")
        self.send_button.clicked.connect(self.send_message)
        composer.addWidget(self.send_button)
        layout.addLayout(composer)
        self.status_label = QLabel("Pronto")
        layout.addWidget(self.status_label)

    def _load_history(self):
        for message in self.context.messages.list_for_conversation(self.conversation.id):
            self._append_message(message.role, message.content)

    def _append_message(self, role, content):
        label = {"user": "Tu", "assistant": "AI", "system": "Sistema"}.get(role, role)
        self.transcript.append(f"<b>{label}:</b> {self._html_escape(content)}")
        self.transcript.ensureCursorVisible()

    @staticmethod
    def _html_escape(value):
        return (value.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace("\n", "<br>"))

    def refresh_models(self):
        self.status_label.setText("Connessione a Ollama…")
        try:
            models = self.context.ollama.list_models()
            selected = self.model_combo.currentText()
            self.model_combo.clear()
            self.model_combo.addItems(models)
            if selected in models:
                self.model_combo.setCurrentText(selected)
            elif self.context.settings.default_model in models:
                self.model_combo.setCurrentText(self.context.settings.default_model)
            self.status_label.setText(f"{len(models)} modelli disponibili" if models else
                                      "Nessun modello installato in Ollama")
        except OllamaError as exc:
            self.status_label.setText("Ollama non disponibile")
            self.context.logger.warning(str(exc))

    def _generation_options(self):
        settings = self.context.settings
        return {"temperature": settings.llm_temperature, "num_ctx": settings.llm_num_ctx, "seed": 0}

    def _store_and_show(self, role, content, model=""):
        self.context.messages.create(Message(
            id=None, conversation_id=self.conversation.id, role=role, content=content, model=model))
        self.context.conversations.touch(self.conversation.id)
        self._append_message(role, content)

    def send_message(self):
        text = self.input.text().strip()
        model = self.model_combo.currentText().strip()
        if not text:
            return
        if self.worker is not None and self.worker.isRunning():
            return

        # 1) Retrieval dalla Knowledge Base (tabella artifacts del progetto attivo).
        retrieval = self.context.retriever.retrieve(self.context.default_project.id, text)
        plan = plan_response(text, retrieval, self.context.settings.rag_max_context_chars)
        self.context.logger.info(
            f"RAG: stato={retrieval.status} documenti={retrieval.documents_indexed} "
            f"frammenti_indicizzati={retrieval.chunks_indexed} recuperati={len(retrieval.chunks)} "
            f"azione={plan.action}")

        # 2) Rifiuto deterministico: il modello non viene interpellato.
        if plan.action != GENERATE:
            self._store_and_show("user", text)
            self.input.clear()
            role = "system" if plan.action == REFUSE_INDEX else "assistant"
            self._store_and_show(role, plan.text)
            self.status_label.setText(
                "Knowledge Base non indicizzata" if plan.action == REFUSE_INDEX
                else "Nessun frammento pertinente nella Knowledge Base")
            return

        # 3) Generazione vincolata ai frammenti recuperati.
        if not model:
            QMessageBox.warning(self, "Modello non selezionato",
                                "Installa o seleziona un modello Ollama, poi aggiorna l'elenco.")
            return
        self._store_and_show("user", text, model)
        self.input.clear()
        self.send_button.setEnabled(False)
        self.model_combo.setEnabled(False)
        self.status_label.setText(f"{model}: generazione in corso…")
        self._assistant_buffer = ""
        self._pending_chunks = plan.chunks
        self.transcript.append("<b>AI:</b> ")
        self.worker = ChatWorker(self.context.ollama, model, list(plan.messages),
                                 self._generation_options(), self)
        self.worker.chunk_received.connect(self._on_chunk)
        self.worker.completed.connect(self._on_completed)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def _on_chunk(self, chunk):
        self._assistant_buffer += chunk
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(chunk)
        self.transcript.setTextCursor(cursor)
        self.transcript.ensureCursorVisible()

    def _on_completed(self, response):
        final = finalize_response(response, self._pending_chunks)
        if final.suffix:
            cursor = self.transcript.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText(final.suffix)
            self.transcript.setTextCursor(cursor)
            self.transcript.ensureCursorVisible()
        if final.text.strip():
            self.context.messages.create(Message(
                id=None, conversation_id=self.conversation.id, role="assistant",
                content=final.text, model=self.model_combo.currentText()))
            self.context.conversations.touch(self.conversation.id)
        sources = "; ".join(source_names(self._pending_chunks))
        self.status_label.setText(f"Risposta completata · fonti recuperate: {sources}" if sources
                                  else "Risposta completata")

    def _on_failed(self, error):
        self.status_label.setText("Errore Ollama")
        self.transcript.append(f"<span style='color:#d9534f'><b>Errore:</b> {self._html_escape(error)}</span>")
        self.context.logger.error(error)

    def _worker_finished(self):
        self.send_button.setEnabled(True)
        self.model_combo.setEnabled(True)
        self.input.setFocus()
        self.worker = None

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(3000)
        super().closeEvent(event)
