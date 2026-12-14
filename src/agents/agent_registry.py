"""
Registro centrale degli agenti (`AgentRegistry`) per AI-LAB-Studio.

Gestisce registrazione, disattivazione, ricerca per ID, ruolo e capacità
senza dipendenze verso layer superiori.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .base_agent import AgentError, BaseAgent

logger = logging.getLogger(__name__)


class AgentRegistryError(AgentError):
    """Eccezione sollevata per operazioni non valide su `AgentRegistry`."""


@dataclass(slots=True)
class AgentRegistration:
    """Metadati associati a un agente registrato."""

    agent: BaseAgent
    enabled: bool = True
    priority: int = 0
    registered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    tags: set[str] = field(default_factory=set)
    metadata: dict[str, Any] = field(default_factory=dict)


class AgentRegistry:
    """Catalogo thread-safe logico degli agenti disponibili nel sistema."""

    def __init__(self) -> None:
        self._entries: dict[str, AgentRegistration] = {}
        logger.info("Inizializzato AgentRegistry.")

    def register(
        self,
        agent: BaseAgent,
        *,
        enabled: bool = True,
        priority: int = 0,
        tags: set[str] | None = None,
        metadata: dict[str, Any] | None = None,
        overwrite: bool = False,
    ) -> AgentRegistration:
        """Registra un'istanza `BaseAgent` nel catalogo."""
        if not isinstance(agent, BaseAgent):
            raise AgentRegistryError("L'oggetto registrato deve ereditare da `BaseAgent`.")

        agent_id = agent.agent_id
        if agent_id in self._entries and not overwrite:
            raise AgentRegistryError(
                f"Agente '{agent_id}' già registrato. Impostare `overwrite=True` per sostituirlo."
            )

        registration = AgentRegistration(
            agent=agent,
            enabled=enabled,
            priority=priority,
            tags=set(tags or ()),
            metadata=dict(metadata or {}),
        )
        self._entries[agent_id] = registration
        logger.info(
            "Registrato agente id='%s' role='%s' enabled=%s priority=%d",
            agent_id,
            agent.role,
            enabled,
            priority,
        )
        return registration

    def unregister(self, agent_id: str) -> bool:
        """Rimuove un agente dal registro eseguendone prima `shutdown()`."""
        entry = self._entries.pop(agent_id, None)
        if entry is None:
            logger.warning("Tentativo di rimuovere agente inesistente: '%s'", agent_id)
            return False

        try:
            entry.agent.shutdown()
        except Exception as exc:
            logger.warning("Errore durante shutdown di '%s' in unregister: %s", agent_id, exc)

        logger.info("Agente '%s' rimosso dal registro.", agent_id)
        return True

    def set_enabled(self, agent_id: str, enabled: bool) -> None:
        """Abilita o disabilita un agente registrato."""
        entry = self._entries.get(agent_id)
        if entry is None:
            raise AgentRegistryError(f"Agente '{agent_id}' non trovato.")
        entry.enabled = enabled
        logger.info("Stato abilitazione agente '%s' impostato a %s", agent_id, enabled)

    def get(self, agent_id: str) -> BaseAgent | None:
        """Restituisce l'istanza `BaseAgent` per ID oppure `None`."""
        entry = self._entries.get(agent_id)
        return entry.agent if entry is not None else None

    def get_registration(self, agent_id: str) -> AgentRegistration | None:
        """Restituisce l'oggetto `AgentRegistration` completo."""
        return self._entries.get(agent_id)

    def list_agents(self, *, only_enabled: bool = True) -> list[BaseAgent]:
        """Restituisce gli agenti ordinati per priorità decrescente e `agent_id`."""
        entries = [
            entry
            for entry in self._entries.values()
            if not only_enabled or entry.enabled
        ]
        entries.sort(key=lambda item: (-item.priority, item.agent.agent_id))
        return [entry.agent for entry in entries]

    def find_by_capability(
        self,
        capability: str,
        *,
        only_enabled: bool = True,
    ) -> list[BaseAgent]:
        """Restituisce gli agenti che dichiarano `capability`, ordinati per priorità."""
        if not capability or not capability.strip():
            return []
        return [
            agent
            for agent in self.list_agents(only_enabled=only_enabled)
            if agent.supports(capability)
        ]

    def find_by_role(self, role: str, *, only_enabled: bool = True) -> list[BaseAgent]:
        """Restituisce gli agenti corrispondenti a `role`."""
        target_role = role.strip().lower()
        if not target_role:
            return []
        return [
            agent
            for agent in self.list_agents(only_enabled=only_enabled)
            if agent.role.lower() == target_role
        ]

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, agent_id: object) -> bool:
        return isinstance(agent_id, str) and agent_id in self._entries