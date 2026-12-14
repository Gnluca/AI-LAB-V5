"""Servizio applicativo per la gestione e l'orchestrazione delle conversazioni.

Centralizza la creazione, il recupero, l'aggiornamento e la cancellazione delle
conversazioni, coordinando la persistenza dei messaggi, il retrieval dalla Knowledge
Base e l'interazione in streaming o sincrona con Ollama.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.grounding import (
    SYSTEM_PROMPT,
    FinalizedResponse,
    finalize_response,
    format_context,
)
from core.ollama_service import OllamaService
from core.rag_service import KnowledgeRetriever, RetrievalResult, RetrievedChunk
from models.conversation import Conversation
from models.message import Message


@dataclass(frozen=True)
class PreparedConversationTurn:
    """Rappresenta il piano di generazione pronto per l'invio a Ollama nel contesto di una conversazione."""

    mode: str  # "rag" oppure "direct"
    messages: List[Dict[str, str]]
    chunks: List[RetrievedChunk]
    conversation_id: int


class ConversationService:
    """Coordina il ciclo di vita delle conversazioni, la persistenza e l'orchestrazione RAG + Ollama."""

    def __init__(
        self,
        retriever: KnowledgeRetriever,
        ollama: OllamaService,
        conversation_repository: Any,
        message_repository: Any,
        logger: Optional[Any] = None,
        max_context_chars: int = 6000,
    ) -> None:
        self.retriever = retriever
        self.ollama = ollama
        self.conversations = conversation_repository
        self.messages = message_repository
        self.logger = logger
        self.max_context_chars = max_context_chars

    def get_or_create_default(self, project_id: int) -> Conversation:
        """Restituisce la conversazione predefinita per il progetto o la crea se non esiste."""
        if hasattr(self.conversations, "get_or_create_default"):
            return self.conversations.get_or_create_default(project_id)
        
        items = self.conversations.list_for_project(project_id)
        if items:
            return items[0]
        return self.conversations.create(
            Conversation(id=None, project_id=project_id, title="Conversazione iniziale")
        )

    def prepare_turn(self, project_id: int, conversation_id: int, question: str) -> PreparedConversationTurn:
        """
        Esegue il retrieval sulla Knowledge Base del progetto e prepara i messaggi per Ollama
        associati alla conversazione attiva.
        """
        clean_question = (question or "").strip()
        retrieval: RetrievalResult = self.retriever.retrieve(project_id, clean_question)
        results = list(retrieval.chunks) if retrieval and retrieval.chunks else []

        if self.logger is not None:
            self.logger.info(
                f"ConversationService retrieval: conv_id={conversation_id} "
                f"documenti={getattr(retrieval, 'documents_indexed', 0)} "
                f"frammenti={len(results)} mode={'rag' if results else 'direct'}"
            )

        if results:
            context, used_chunks = format_context(results, max_chars=self.max_context_chars)
            if used_chunks:
                prompt = f"CONTESTO:\n{context}\n\nDOMANDA:\n{clean_question}"
                messages = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ]
                return PreparedConversationTurn(
                    mode="rag", messages=messages, chunks=list(used_chunks), conversation_id=conversation_id
                )

        # Fallback diretto: nessun risultato dal retriever -> invia la domanda al modello
        messages = [{"role": "user", "content": clean_question}]
        return PreparedConversationTurn(
            mode="direct", messages=messages, chunks=[], conversation_id=conversation_id
        )

    def ask(
        self,
        project_id: int,
        conversation_id: int,
        question: str,
        model: str,
        options: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Esegue un turno completo sincrono all'interno di una conversazione:
        1. Salva il messaggio utente;
        2. Prepara il turno RAG o diretto;
        3. Interroga Ollama, salva la risposta dell'assistente e aggiorna il timestamp.
        """
        clean_question = (question or "").strip()
        if not clean_question:
            return ""

        self._save_message(conversation_id, "user", clean_question, model)
        turn = self.prepare_turn(project_id, conversation_id, clean_question)

        collected: List[str] = []
        for chunk in self.ollama.chat_stream(model, turn.messages, options=options):
            collected.append(chunk)
        raw_response = "".join(collected)

        finalized = self.finalize_turn(raw_response, turn)
        if finalized.text.strip():
            self._save_message(conversation_id, "assistant", finalized.text, model)

        self.conversations.touch(conversation_id)
        return finalized.text

    def stream_ask(
        self,
        project_id: int,
        conversation_id: int,
        question: str,
        model: str,
        options: Optional[Dict[str, Any]] = None,
        on_chunk: Optional[Callable[[str], None]] = None,
    ) -> tuple[str, PreparedConversationTurn]:
        """
        Esegue un turno in streaming (es. per UI PyQt6): salva il messaggio utente,
        emette i chunk della risposta via callback e restituisce la risposta grezza e il turno preparato.
        """
        clean_question = (question or "").strip()
        if clean_question:
            self._save_message(conversation_id, "user", clean_question, model)

        turn = self.prepare_turn(project_id, conversation_id, clean_question)
        collected: List[str] = []
        for chunk in self.ollama.chat_stream(model, turn.messages, options=options):
            collected.append(chunk)
            if on_chunk is not None:
                on_chunk(chunk)
        
        self.conversations.touch(conversation_id)
        return "".join(collected), turn

    def finalize_turn(self, raw_response: str, turn: PreparedConversationTurn) -> FinalizedResponse:
        """Finalizza la risposta applicando le regole di grounding se sono stati usati frammenti RAG."""
        if turn.mode == "rag" and turn.chunks:
            return finalize_response(raw_response, turn.chunks)
        cleaned = (raw_response or "").strip()
        return FinalizedResponse(text=cleaned, suffix="")

    def save_assistant_response(self, conversation_id: int, response_text: str, model: str = "") -> None:
        """Salva la risposta finalizzata dell'assistente nella conversazione."""
        cleaned = (response_text or "").strip()
        if cleaned:
            self._save_message(conversation_id, "assistant", cleaned, model)
            self.conversations.touch(conversation_id)

    def _save_message(self, conversation_id: int, role: str, content: str, model: str = "") -> None:
        self.messages.create(
            Message(
                id=None,
                conversation_id=conversation_id,
                role=role,
                content=content,
                model=model,
            )
        )
