from core.event_bus import EventBus
from core.logging_service import LoggingService
from core.ollama_service import (LLMProvider,OllamaProvider,)
from core.rag_service import KnowledgeRetriever
from core.settings import Settings
from storage.database import DatabaseManager
from storage.project_repository import ProjectRepository
from storage.conversation_repository import ConversationRepository
from storage.message_repository import MessageRepository
from storage.artifact_repository import ArtifactRepository

class AppContext:
    def __init__(self):
        self._closed = False
        self.settings = Settings()
        self.logger = LoggingService()
        self.events = EventBus()
        self.database = DatabaseManager(self.settings.database_path)
        self.database.initialize()
        self.projects = ProjectRepository(self.database)
        self.conversations = ConversationRepository(self.database)
        self.messages = MessageRepository(self.database)
        self.artifacts = ArtifactRepository(self.database)
        self.llm_provider = OllamaProvider(
            base_url=self.settings.ollama_url,
            timeout=self.settings.ollama_timeout,
        )
        self.retriever = KnowledgeRetriever(
            self.artifacts,
            chunk_size=self.settings.rag_chunk_size,
            chunk_overlap=self.settings.rag_chunk_overlap,
            top_k=self.settings.rag_top_k,
            min_coverage=self.settings.rag_min_coverage,
        )
        self.default_project = self.projects.get_or_create_default()
        self.default_conversation = self.conversations.get_or_create_default(
            self.default_project.id
        )

    def close(self):
        """Close the application resources, safely and only once."""
        if getattr(self, "_closed", False):
            return

        provider_error = None
        try:
            close = getattr(self.llm_provider, "close", None)
            if callable(close):
                close()
        except Exception as exc:
            provider_error = exc

        try:
            self.database.close()
        finally:
            self._closed = True

        if provider_error is not None:
            raise provider_error

    def __enter__(self):
        if getattr(self, "_closed", False):
            raise RuntimeError("Cannot enter a closed AppContext")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False
