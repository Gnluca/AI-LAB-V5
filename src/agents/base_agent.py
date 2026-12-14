"""
Contratto astratto e modelli dati fondamentali per gli agenti di AI-LAB-Studio.

Compatibile per design con:
- providers/ (LLMProvider via duck typing / Protocol)
- rag/ (retrieval & grounding services via Protocol)
- src/memory/ (MemoryManager via Protocol)
"""

from __future__ import annotations

import abc
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

logger = logging.getLogger(__name__)


class AgentError(RuntimeError):
    """Eccezione base per errori nel ciclo di vita o nell'esecuzione di un agente."""


class AgentState(StrEnum):
    """Stati operativi di un agente."""

    IDLE = "idle"
    INITIALIZED = "initialized"
    BUSY = "busy"
    ERROR = "error"
    STOPPED = "stopped"


@runtime_checkable
class ProviderPort(Protocol):
    """Interfaccia minima compatibile con `providers.base_provider.LLMProvider`."""

    @property
    def provider_name(self) -> str: ...

    def is_available(self) -> bool: ...

    def generate(
        self,
        prompt: str,
        model: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> str: ...


@runtime_checkable
class MemoryPort(Protocol):
    """Interfaccia minima compatibile con `src.memory.memory_manager.MemoryManager`."""

    def remember_turn(
        self,
        session_key: str,
        content: str,
        embedding: list[float] | None = None,
        tags: list[str] | None = None,
    ) -> None: ...


@runtime_checkable
class RagPort(Protocol):
    """Interfaccia minima compatibile con i servizi di retrieval/grounding in `rag/`."""

    def retrieve(self, query: str, top_k: int = 5) -> list[Any]: ...


@dataclass(slots=True, frozen=True)
class AgentCapability:
    """Descrive una capacità dichiarata da un agente."""

    name: str
    description: str = ""
    tags: tuple[str, ...] = ()


@dataclass(slots=True)
class AgentContext:
    """
    Contesto condiviso passato all'agente durante l'esecuzione.

    Mantiene riferimenti opzionali ai sottosistemi canonici (`providers/`, `rag/`, `src/memory/`)
    senza creare dipendenze circolari.
    """

    session_id: str = field(default_factory=lambda: str(uuid4()))
    conversation_id: str | None = None
    project_id: str | None = None
    provider: ProviderPort | Any | None = None
    memory: MemoryPort | Any | None = None
    rag: RagPort | Any | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AgentTask:
    """Rappresenta un'unità di lavoro assegnabile a un agente."""

    task_id: str = field(default_factory=lambda: str(uuid4()))
    task_type: str = "generic"
    required_capability: str = "general"
    payload: Any = None
    priority: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AgentResult:
    """Risultato strutturato prodotto dall'esecuzione di un `AgentTask`."""

    task_id: str
    agent_id: str
    success: bool
    output: Any = None
    error: str | None = None
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, float | int | str] = field(default_factory=dict)
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class BaseAgent(abc.ABC):
    """
    Classe base astratta per tutti gli agenti di AI-LAB-Studio.

    Fornisce gestione dello stato, validazione delle capacità, hook di ciclo di vita
    e supporto sia sincrono che asincrono.
    """

    def __init__(
        self,
        agent_id: str,
        role: str,
        capabilities: list[AgentCapability] | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        if not agent_id or not agent_id.strip():
            raise AgentError("`agent_id` non può essere vuoto.")
        if not role or not role.strip():
            raise AgentError("`role` non può essere vuoto.")

        self.agent_id: str = agent_id.strip()
        self.role: str = role.strip()
        self.capabilities: list[AgentCapability] = list(capabilities or [])
        self.config: dict[str, Any] = dict(config or {})
        self._state: AgentState = AgentState.IDLE
        self._logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}[{self.agent_id}]")

    @property
    def state(self) -> AgentState:
        """Restituisce lo stato corrente dell'agente."""
        return self._state

    def capability_names(self) -> set[str]:
        """Restituisce l'insieme normalizzato dei nomi delle capacità supportate."""
        return {cap.name.strip().lower() for cap in self.capabilities if cap.name.strip()}

    def supports(self, capability_name: str) -> bool:
        """Verifica se l'agente supporta una determinata capacità."""
        if not capability_name:
            return False
        return capability_name.strip().lower() in self.capability_names()

    def initialize(self, context: AgentContext | None = None) -> None:
        """Hook di inizializzazione risorse/collegamenti prima dell'esecuzione."""
        self._logger.debug("Inizializzazione agente '%s' (role=%s)", self.agent_id, self.role)
        self._on_initialize(context)
        self._state = AgentState.INITIALIZED

    def shutdown(self) -> None:
        """Hook di chiusura pulita dell'agente."""
        self._logger.debug("Shutdown agente '%s'", self.agent_id)
        self._on_shutdown()
        self._state = AgentState.STOPPED

    def run(self, task: AgentTask, context: AgentContext | None = None) -> AgentResult:
        """
        Esegue un `AgentTask` gestendo transizioni di stato ed eccezioni.
        """
        active_context = context or AgentContext()
        if self._state == AgentState.IDLE:
            self.initialize(active_context)

        self._state = AgentState.BUSY
        self._logger.info(
            "Avvio task '%s' (type=%s, capability=%s) su agente '%s'",
            task.task_id,
            task.task_type,
            task.required_capability,
            self.agent_id,
        )

        try:
            result = self.execute(task=task, context=active_context)
            self._state = AgentState.INITIALIZED if result.success else AgentState.ERROR
            return result
        except Exception as exc:
            self._state = AgentState.ERROR
            self._logger.exception(
                "Errore imprevisto durante esecuzione task '%s' su agente '%s': %s",
                task.task_id,
                self.agent_id,
                exc,
            )
            return AgentResult(
                task_id=task.task_id,
                agent_id=self.agent_id,
                success=False,
                error=str(exc),
            )

    async def arun(self, task: AgentTask, context: AgentContext | None = None) -> AgentResult:
        """
        Versione asincrona di `run` per integrazione con FastAPI / asyncio.
        """
        active_context = context or AgentContext()
        if self._state == AgentState.IDLE:
            self.initialize(active_context)

        self._state = AgentState.BUSY
        self._logger.info(
            "Avvio async task '%s' (type=%s, capability=%s) su agente '%s'",
            task.task_id,
            task.task_type,
            task.required_capability,
            self.agent_id,
        )

        try:
            result = await self.aexecute(task=task, context=active_context)
            self._state = AgentState.INITIALIZED if result.success else AgentState.ERROR
            return result
        except Exception as exc:
            self._state = AgentState.ERROR
            self._logger.exception(
                "Errore imprevisto durante esecuzione async task '%s' su agente '%s': %s",
                task.task_id,
                self.agent_id,
                exc,
            )
            return AgentResult(
                task_id=task.task_id,
                agent_id=self.agent_id,
                success=False,
                error=str(exc),
            )

    def _on_initialize(self, context: AgentContext | None) -> None:
        """Override opzionale nelle sottoclassi per setup personalizzato."""
        return None

    def _on_shutdown(self) -> None:
        """Override opzionale nelle sottoclassi per cleanup personalizzato."""
        return None

    @abc.abstractmethod
    def execute(self, task: AgentTask, context: AgentContext) -> AgentResult:
        """Implementazione sincrona del comportamento dell'agente."""

    async def aexecute(self, task: AgentTask, context: AgentContext) -> AgentResult:
        """
        Implementazione asincrona di default che delega a `execute`.
        Le sottoclassi I/O-bound possono sovrascriverla con `async def aexecute`.
        """
        return self.execute(task=task, context=context)