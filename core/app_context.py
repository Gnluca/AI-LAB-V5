from __future__ import annotations

import inspect
from pathlib import Path
from typing import Optional

from core.logging_service import LoggingService
from core.ollama_service import OllamaService
from core.paths import DB_PATH, INITIAL_SCHEMA_PATH
from core.rag_service import KnowledgeRetriever
from core.settings import Settings
from models.conversation import Conversation
from models.project import Project
from storage.artifact_repository import ArtifactRepository
from storage.conversation_repository import ConversationRepository
from storage.database import DatabaseManager
from storage.message_repository import MessageRepository
from storage.project_repository import ProjectRepository


class AppContext:
    """Contesto applicativo centralizzato in core/app_context.py."""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        ollama_base_url: Optional[str] = None,
    ) -> None:
        resolved_path = Path(db_path) if db_path is not None else DB_PATH

        # Vincolo tassativo: utilizzare esclusivamente data/ai_lab_studio.sqlite3
        if resolved_path.name != "ai_lab_studio.sqlite3":
            raise ValueError(
                f"Database non consentito: {resolved_path}. "
                "Utilizzare esclusivamente 'data/ai_lab_studio.sqlite3'."
            )

        resolved_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path: Path = resolved_path

        # 0. LoggingService e Settings
        self.logger: LoggingService = LoggingService()
        self.settings: Settings = Settings()

        # 1. DatabaseManager da storage/database.py
        self.database: DatabaseManager = DatabaseManager(self.db_path)
        self._initialize_database()

        # 2. Repository di dominio e record predefiniti
        self._initialize_repositories()

        # 3. Servizi core (OllamaService e KnowledgeRetriever con entrambi gli alias)
        self._initialize_services(ollama_base_url=ollama_base_url)

    def _initialize_database(self) -> None:
        if hasattr(self.database, "initialize"):
            init_sig = inspect.signature(self.database.initialize)
            if len(init_sig.parameters) >= 1:
                self.database.initialize(INITIAL_SCHEMA_PATH)
            else:
                self.database.initialize()

    def _initialize_repositories(self) -> None:
        self.projects: ProjectRepository = ProjectRepository(self.database)
        self.default_project: Project = self.projects.get_or_create_default()

        self.conversations: ConversationRepository = ConversationRepository(self.database)
        self.default_conversation: Conversation = self.conversations.get_or_create_default(
            self.default_project.id
        )

        self.messages: MessageRepository = MessageRepository(self.database)
        self.artifacts: ArtifactRepository = ArtifactRepository(self.database)

    def _initialize_services(self, ollama_base_url: Optional[str] = None) -> None:
        # Inizializzazione OllamaService
        ollama_sig = inspect.signature(OllamaService.__init__)
        if ollama_base_url is not None and len(ollama_sig.parameters) > 1:
            self.ollama: OllamaService = OllamaService(ollama_base_url)
        else:
            self.ollama: OllamaService = OllamaService()

        # Inizializzazione KnowledgeRetriever con robustezza sui parametri
        retriever_sig = inspect.signature(KnowledgeRetriever.__init__)
        retriever_params = retriever_sig.parameters
        retriever_kwargs = {}

        if "artifacts" in retriever_params or "artifact_repository" in retriever_params:
            param_name = "artifacts" if "artifacts" in retriever_params else "artifact_repository"
            retriever_kwargs[param_name] = self.artifacts
        elif "db" in retriever_params or "database" in retriever_params:
            param_name = "db" if "db" in retriever_params else "database"
            retriever_kwargs[param_name] = self.database
        if "settings" in retriever_params:
            retriever_kwargs["settings"] = self.settings

        try:
            if retriever_kwargs:
                instance = KnowledgeRetriever(**retriever_kwargs)
            else:
                instance = KnowledgeRetriever()
        except TypeError:
            try:
                instance = KnowledgeRetriever(self.artifacts)
            except TypeError:
                try:
                    instance = KnowledgeRetriever(self.database)
                except TypeError:
                    try:
                        instance = KnowledgeRetriever(self.settings)
                    except TypeError:
                        instance = KnowledgeRetriever()

        # Esposizione di entrambi gli alias per compatibilità
        self.retriever: KnowledgeRetriever = instance
        self.knowledge_retriever: KnowledgeRetriever = self.retriever

    def get_default_project(self) -> Project:
        return self.default_project

    def get_default_conversation(self) -> Conversation:
        return self.default_conversation

    def get_logger(self) -> LoggingService:
        return self.logger

    def get_ollama_service(self) -> OllamaService:
        return self.ollama

    def get_knowledge_retriever(self) -> KnowledgeRetriever:
        return self.knowledge_retriever

    @classmethod
    def create(
        cls,
        db_path: Optional[Path | str] = None,
        ollama_base_url: Optional[str] = None,
    ) -> "AppContext":
        return cls(db_path=db_path, ollama_base_url=ollama_base_url)

    def close(self) -> None:
        if hasattr(self.database, "close"):
            self.database.close()

    def __enter__(self) -> "AppContext":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
