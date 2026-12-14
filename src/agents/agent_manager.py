"""
Coordinatore centrale del sottosistema Multi-Agent (`AgentManager`).

Punto unico di accesso per:
- registrazione e lifecycle degli agenti
- instradamento task tramite `TaskRouter`
- iniezione dei sottosistemi condivisi (`provider`, `memory`, `rag`) nel contesto
- esecuzione sincrona e asincrona di task singoli o batch
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from .agent_registry import AgentRegistration, AgentRegistry
from .base_agent import (
    AgentContext,
    AgentError,
    AgentResult,
    AgentTask,
    BaseAgent,
    MemoryPort,
    ProviderPort,
    RagPort,
)
from .task_router import RoutingRule, TaskRouter

logger = logging.getLogger(__name__)


class AgentExecutionError(AgentError):
    """Errore di coordinamento o esecuzione gestito da `AgentManager`."""


class AgentManager:
    """
    Facade principale per il dominio Multi-Agent di AI-LAB-Studio.

    1 Domain (Multi-Agent) = 1 Manager (`AgentManager`) = 1 Source Of Truth.
    """

    def __init__(
        self,
        registry: AgentRegistry | None = None,
        router: TaskRouter | None = None,
        default_provider: ProviderPort | Any | None = None,
        default_memory: MemoryPort | Any | None = None,
        default_rag: RagPort | Any | None = None,
    ) -> None:
        self.registry: AgentRegistry = registry or AgentRegistry()
        self.router: TaskRouter = router or TaskRouter(self.registry)
        self.default_provider = default_provider
        self.default_memory = default_memory
        self.default_rag = default_rag
        logger.info("Inizializzato AgentManager.")

    def register_agent(
        self,
        agent: BaseAgent,
        *,
        enabled: bool = True,
        priority: int = 0,
        tags: set[str] | None = None,
        metadata: dict[str, Any] | None = None,
        overwrite: bool = False,
    ) -> AgentRegistration:
        """Registra un agente nel catalogo gestito."""
        return self.registry.register(
            agent,
            enabled=enabled,
            priority=priority,
            tags=tags,
            metadata=metadata,
            overwrite=overwrite,
        )

    def add_routing_rule(self, rule: RoutingRule) -> None:
        """Configura una regola esplicita sul `TaskRouter`."""
        self.router.add_rule(rule)

    def build_context(
        self,
        *,
        session_id: str | None = None,
        conversation_id: str | None = None,
        project_id: str | None = None,
        provider: ProviderPort | Any | None = None,
        memory: MemoryPort | Any | None = None,
        rag: RagPort | Any | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AgentContext:
        """Costruisce un `AgentContext` popolando i sottosistemi con i default del manager."""
        ctx = AgentContext(
            conversation_id=conversation_id,
            project_id=project_id,
            provider=provider if provider is not None else self.default_provider,
            memory=memory if memory is not None else self.default_memory,
            rag=rag if rag is not None else self.default_rag,
            metadata=dict(metadata or {}),
        )
        if session_id:
            ctx.session_id = session_id
        return ctx

    def dispatch(
        self,
        task: AgentTask,
        context: AgentContext | None = None,
    ) -> AgentResult:
        """Instrada ed esegue un singolo `AgentTask` in modalità sincrona."""
        active_context = context or self.build_context()
        try:
            agent = self.router.route(task)
            return agent.run(task=task, context=active_context)
        except Exception as exc:
            logger.error("Dispatch sincrono fallito per task '%s': %s", task.task_id, exc)
            raise AgentExecutionError(
                f"Impossibile completare il task '{task.task_id}': {exc}"
            ) from exc

    async def adispatch(
        self,
        task: AgentTask,
        context: AgentContext | None = None,
    ) -> AgentResult:
        """Instrada ed esegue un singolo `AgentTask` in modalità asincrona."""
        active_context = context or self.build_context()
        try:
            agent = self.router.route(task)
            return await agent.arun(task=task, context=active_context)
        except Exception as exc:
            logger.error("Dispatch asincrono fallito per task '%s': %s", task.task_id, exc)
            raise AgentExecutionError(
                f"Impossibile completare il task async '{task.task_id}': {exc}"
            ) from exc

    async def adispatch_many(
        self,
        tasks: list[AgentTask],
        context: AgentContext | None = None,
    ) -> list[AgentResult]:
        """Esegue in parallelo una lista di `AgentTask` condividendo o clonando il contesto."""
        if not tasks:
            return []
        active_context = context or self.build_context()
        coroutines = [self.adispatch(task=t, context=active_context) for t in tasks]
        return list(await asyncio.gather(*coroutines))

    def shutdown_all(self) -> None:
        """Arresta ordinatamente tutti gli agenti registrati."""
        for agent in self.registry.list_agents(only_enabled=False):
            try:
                agent.shutdown()
            except Exception as exc:
                logger.warning("Errore in shutdown_all per agente '%s': %s", agent.agent_id, exc)
        logger.info("Tutti gli agenti sono stati arrestati.")