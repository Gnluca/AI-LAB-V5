from __future__ import annotations

import inspect
import os
from pathlib import Path
from typing import Optional

from core.control_cycle_manager import (
    ConfigIntegrityHealthCheck,
    ControlCycleManager,
    DatabaseHealthCheck,
    EventBusHealthCheck,
    OllamaHealthCheck,
    RAGRetrieverHealthCheck,
    WorkspaceFoldersHealthCheck,
)
from core.event_bus import EventBus
from core.logging_service import LoggingService
from providers.base_provider import LLMProvider
from providers.ollama_service import OllamaProvider
from core.paths import DATA_DIR, DB_PATH, INITIAL_SCHEMA_PATH, ROOT_DIR
from core.rag_service import KnowledgeRetriever
from core.settings import Settings
from models.conversation import Conversation
from models.project import Project
from storage.artifact_repository import ArtifactRepository
from storage.conversation_repository import ConversationRepository
from storage.database import DatabaseManager
from storage.message_repository import MessageRepository
from storage.project_repository import ProjectRepository
from src.control_center import ControlCenter
from src.memory.memory_manager import MemoryManager


class AppContext:
    """Contesto applicativo centralizzato in core/app_context.py."""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        ollama_base_url: Optional[str] = None,
        health_check_interval_ms: int = 15_000,
        auto_start_health_checks: bool = True,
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

        # 0. LoggingService, Settings ed EventBus
        self.logger: LoggingService = LoggingService()
        self.settings: Settings = Settings()
        self.events: EventBus = EventBus()

        # 1. DatabaseManager da storage/database.py
        self.database: DatabaseManager = DatabaseManager(self.db_path)
        self._initialize_database()

        # 2. Repository di dominio e record predefiniti
        self._initialize_repositories()

        # 3. Servizi core (LLMProvider/OllamaProvider e KnowledgeRetriever con alias)
        self._initialize_services(ollama_base_url=ollama_base_url)

        # Aliases required by control center consumers

        # Il Control Center usa un bus headless (senza Qt); gli eventi di salute sono
        # inoltrati al bus Qt dell'applicazione perché la GUI possa reagire.
        self.memory_manager = MemoryManager()
        self.rag_service = self.retriever
        self.control_center = ControlCenter(
            memory_manager=self.memory_manager,
            rag_service=self.rag_service,
            ollama_url=self.settings.ollama_url,
            default_project_id=self.default_project.id,
        )
        self.event_bus = self.control_center.event_bus
        self.control_center.event_bus.subscribe(
            "health.updated", lambda event: self.events.health_status_changed.emit(event.payload)
        )
        
        # 4. Control Cycle Manager per verifica periodica dello stato applicativo
        headless = os.getenv("AI_LAB_HEADLESS", "0") == "1"
        if not headless:
            self._initialize_control_cycle(
                interval_ms=health_check_interval_ms,
                auto_start=False,
            )
            if auto_start_health_checks:
                self.auto_start()

    def auto_start(self) -> None:
        """Avvia il controllo periodico e il Control Center, se disponibili."""
        control_center = getattr(self, "control_center", None)
        if control_center is not None:
            control_center.start()

        control_cycle = getattr(self, "control_cycle", None)
        if control_cycle is not None:
            control_cycle.start(run_immediately=True)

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
        resolved_url = ollama_base_url if ollama_base_url is not None else self.settings.ollama_url
        resolved_timeout = self.settings.ollama_timeout
        self.llm_provider: LLMProvider = OllamaProvider(
            base_url=resolved_url,
            timeout=resolved_timeout,
        )
        self.ollama: LLMProvider = self.llm_provider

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

        self.retriever: KnowledgeRetriever = instance
        self.knowledge_retriever: KnowledgeRetriever = self.retriever

    def _initialize_control_cycle(self, interval_ms: int = 15_000, auto_start: bool = True) -> None:
        self.control_cycle: ControlCycleManager = ControlCycleManager(
            interval_ms=interval_ms,
            event_bus=self.events,
            logger=self.logger,
        )

        workspace_folders = [
            DATA_DIR,
            ROOT_DIR / "logs",
            ROOT_DIR / "temp",
            ROOT_DIR / "exports",
            ROOT_DIR / "Artifacts",
            ROOT_DIR / "Projects",
        ]

        self.control_center.start()
        self.control_cycle.register_check(OllamaHealthCheck(self.llm_provider))
        self.control_cycle.register_check(
            RAGRetrieverHealthCheck(self.retriever, project_id=self.default_project.id)
        )
        self.control_cycle.register_check(EventBusHealthCheck(self.events))
        self.control_cycle.register_check(WorkspaceFoldersHealthCheck(workspace_folders))
        self.control_cycle.register_check(ConfigIntegrityHealthCheck(self.settings))

        if auto_start:
            self.control_cycle.start(run_immediately=True)

    def get_default_project(self) -> Project:
        return self.default_project

    def get_default_conversation(self) -> Conversation:
        return self.default_conversation

    def get_logger(self) -> LoggingService:
        return self.logger

    def get_llm_provider(self) -> LLMProvider:
        return self.llm_provider

    def get_ollama_service(self) -> LLMProvider:
        return self.ollama

    def get_knowledge_retriever(self) -> KnowledgeRetriever:
        return self.knowledge_retriever

    def get_control_cycle_manager(self) -> ControlCycleManager:
        return self.control_cycle

    @classmethod
    def create(
        cls,
        db_path: Optional[Path | str] = None,
        ollama_base_url: Optional[str] = None,
    ) -> "AppContext":
        return cls(db_path=db_path, ollama_base_url=ollama_base_url)

    def close(self) -> None:
        if getattr(self, "control_center", None) is not None:
            self.control_center.stop()
        if hasattr(self, "control_cycle") and self.control_cycle is not None:
            self.control_cycle.stop()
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