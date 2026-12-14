"""
Motore di instradamento deterministico (`TaskRouter`) per AI-LAB-Studio.

Seleziona l'agente più idoneo per ciascun `AgentTask` usando regole esplicite,
capacità dichiarate e priorità registrate, senza dipendere da inferenza AI.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from .agent_registry import AgentRegistry
from .base_agent import AgentError, AgentTask, BaseAgent

logger = logging.getLogger(__name__)


class TaskRoutingError(AgentError):
    """Sollevata quando nessun agente idoneo può gestire il task."""


@dataclass(slots=True, frozen=True)
class RoutingRule:
    """Regola esplicita di instradamento basata su `task_type`."""

    task_type: str
    target_agent_id: str | None = None
    fallback_capability: str | None = None


class TaskRouter:
    """Instrada `AgentTask` verso gli agenti registrati in `AgentRegistry`."""

    def __init__(self, registry: AgentRegistry) -> None:
        self._registry = registry
        self._rules: dict[str, RoutingRule] = {}
        logger.info("Inizializzato TaskRouter.")

    def add_rule(self, rule: RoutingRule) -> None:
        """Aggiunge o aggiorna una regola di routing per `rule.task_type`."""
        key = rule.task_type.strip().lower()
        if not key:
            raise TaskRoutingError("`rule.task_type` non può essere vuoto.")
        self._rules[key] = rule
        logger.info(
            "Regola routing registrata: task_type='%s' -> agent='%s' (fallback_cap='%s')",
            key,
            rule.target_agent_id,
            rule.fallback_capability,
        )

    def remove_rule(self, task_type: str) -> bool:
        """Rimuove una regola di routing esistente."""
        return self._rules.pop(task_type.strip().lower(), None) is not None

    def route(self, task: AgentTask) -> BaseAgent:
        """
        Determina l'agente destinatario per `task` secondo il seguente ordine:
        1. `preferred_agent_id` nei metadati del task (se presente e abilitato).
        2. `RoutingRule` esplicita registrata per `task.task_type`.
        3. Match su `task.required_capability` ordinato per priorità nel registry.
        """
        preferred_id = task.metadata.get("preferred_agent_id")
        if isinstance(preferred_id, str) and preferred_id.strip():
            reg = self._registry.get_registration(preferred_id.strip())
            if reg is not None and reg.enabled:
                logger.debug(
                    "Task '%s' instradato a preferred_agent_id='%s'",
                    task.task_id,
                    reg.agent.agent_id,
                )
                return reg.agent

        rule = self._rules.get(task.task_type.strip().lower())
        if rule is not None:
            if rule.target_agent_id:
                reg = self._registry.get_registration(rule.target_agent_id)
                if reg is not None and reg.enabled:
                    logger.debug(
                        "Task '%s' instradato via regola a '%s'",
                        task.task_id,
                        reg.agent.agent_id,
                    )
                    return reg.agent

            if rule.fallback_capability:
                fallback_candidates = self._registry.find_by_capability(
                    rule.fallback_capability,
                    only_enabled=True,
                )
                if fallback_candidates:
                    logger.debug(
                        "Task '%s' instradato via fallback_capability='%s' a '%s'",
                        task.task_id,
                        rule.fallback_capability,
                        fallback_candidates[0].agent_id,
                    )
                    return fallback_candidates[0]

        candidates = self._registry.find_by_capability(
            task.required_capability,
            only_enabled=True,
        )
        if candidates:
            selected = candidates[0]
            logger.debug(
                "Task '%s' instradato via capability='%s' a '%s'",
                task.task_id,
                task.required_capability,
                selected.agent_id,
            )
            return selected

        logger.error(
            "Routing fallito per task '%s' (type='%s', capability='%s').",
            task.task_id,
            task.task_type,
            task.required_capability,
        )
        raise TaskRoutingError(
            f"Nessun agente disponibile per task '{task.task_id}' "
            f"(type='{task.task_type}', capability='{task.required_capability}')."
        )