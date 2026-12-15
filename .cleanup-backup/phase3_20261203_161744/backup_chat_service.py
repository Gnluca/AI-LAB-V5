"""Servizio applicativo per l'orchestrazione della chat (RAG + Ollama + Persistenza).

Centralizza la logica di gestione dei messaggi, il recupero contestuale dalla
Knowledge Base (``KnowledgeRetriever``), la costruzione del prompt RAG o diretto
e l'invocazione di ``OllamaService``, mantenendo la UI disaccoppiata dai dettagli
di retrieval e persistenza.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from core.grounding import (
    SYSTEM_PROMPT,
    FinalizedResponse,
    finalize_response,
    format_context,
    source_names,
)
from core.ollama_service import (LLMProvider,OllamaProvider,)
from core.rag_service import KnowledgeRetriever, RetrievalResult, RetrievedChunk
from models.message import Message


@dataclass(frozen=True)
class PreparedChatTurn:
    """Rappresenta il piano di generazione pronto per l'invio a Ollama."""

    mode: str  # "rag" oppure "direct"
    messages: List[Dict[str, str]]
    chunks: List[RetrievedChunk]


def build_rag_prompt(question: str, results: Sequence[RetrievedChunk], max_context_chars: int = 6000) -> str:
    """Costruisce il prompt utente arricchito con i frammenti recuperati dal retriever."""
    context, _ = format_context(results, max_chars=max_context_chars)
    return f"CONTESTO:\n{context}\n\nDOMANDA:\n{question.strip()}"


class ChatService:
    """Coordina retrieval dalla Knowledge Base, fallback diretto su Ollama e salvataggio messaggi."""

    def __init__(
        self,
        retriever: KnowledgeRetriever,
        llm_provider: LLMProvider,
        message_repository: Any = None,
        conversation_repository: Any = None,
        logger: Any = None,
        max_context_chars: int = 6000,
    ) -> None:
        self.retriever = retriever
        self.ollama = llm_provider
        self.messages = message_repository
        self.conversations = conversation_repository
        self.logger = logger
        self.max_context_chars = max_context_chars

    def prepare_turn(self, project_id: int, question: str) -> PreparedChatTurn:
        """
        Esegue il retrieval sulla Knowledge Base del progetto e prepara i messaggi per Ollama:
        - se il retriever trova frammenti pertinenti -> costruisce il prompt RAG vincolato;
        - se non trova risultati -> usa direttamente la domanda (fallback sul modello).
        """
        clean_question = (question or "").strip()
        retrieval: RetrievalResult = self.retriever.retrieve(project_id, clean_question)
        results = list(retrieval.chunks) if retrieval and retrieval.chunks else []

        if self.logger is not None:
            self.logger.info(
                f"ChatService retrieval: documenti={getattr(retrieval, 'documents_indexed', 0)} "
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
                return PreparedChatTurn(mode="rag", messages=messages, chunks=list(used_chunks))

        # Fallback diretto: nessun risultato dal retriever -> invia la domanda al modello
        prompt = clean_question
        messages = [{"role": "user", "content": prompt}]
        return PreparedChatTurn(mode="direct", messages=messages, chunks=[])

    def ask(
        self,
        project_id: int,
        question: str,
        model: str,
        options: Optional[Dict[str, Any]] = None,
        conversation_id: Optional[int] = None,
    ) -> str:
        """
        Esegue un turno completo sincrono:
        1. Recupera eventuali risultati dal retriever;
        2. Costruisce il prompt RAG se ci sono risultati, altrimenti usa la domanda diretta;
        3. Interroga Ollama e restituisce la risposta finalizzata.
        """
        turn = self.prepare_turn(project_id, question)

        if conversation_id is not None and self.messages is not None:
            self._save_message(conversation_id, "user", question.strip(), model)

        collected: List[str] = []
        for chunk in self.llm_provider.chat_stream(model, turn.messages, options=options):
            collected.append(chunk)
        raw_response = "".join(collected)

        finalized = self.finalize_turn(raw_response, turn)
        if conversation_id is not None and self.messages is not None and finalized.text.strip():
            self._save_message(conversation_id, "assistant", finalized.text, model)

        return finalized.text

    def stream_ask(
        self,
        project_id: int,
        question: str,
        model: str,
        options: Optional[Dict[str, Any]] = None,
        on_chunk: Optional[Callable[[str], None]] = None,
    ) -> tuple[str, PreparedChatTurn]:
        """
        Variante streaming pensata per l'integrazione con QThread / UI:
        emette ogni chunk tramite ``on_chunk`` e restituisce ``(risposta_grezza, turn)``.
        """
        turn = self.prepare_turn(project_id, question)
        collected: List[str] = []
        for chunk in self.ollama.chat_stream(model, turn.messages, options=options):
            collected.append(chunk)
            if on_chunk is not None:
                on_chunk(chunk)
        return "".join(collected), turn

    def finalize_turn(self, raw_response: str, turn: PreparedChatTurn) -> FinalizedResponse:
        """
        Applica la finalizzazione delle fonti solo quando sono stati usati frammenti RAG;
        in modalità diretta restituisce la risposta del modello così com'è.
        """
        if turn.mode == "rag" and turn.chunks:
            return finalize_response(raw_response, turn.chunks)
        cleaned = (raw_response or "").strip()
        return FinalizedResponse(text=cleaned, suffix="")

    def _save_message(self, conversation_id: int, role: str, content: str, model: str = "") -> None:
        if self.messages is None:
            return
        self.messages.create(
            Message(
                id=None,
                conversation_id=conversation_id,
                role=role,
                content=content,
                model=model,
            )
        )
        if self.conversations is not None:
            self.conversations.touch(conversation_id)
