"""
Multi-Agent Foundation package for AI-LAB-Studio.

Espone i contratti base e i componenti di orchestrazione:
- BaseAgent, AgentCapability, AgentContext, AgentTask, AgentResult
- AgentRegistry, AgentRegistration
- TaskRouter, RoutingRule
- AgentManager
"""

from __future__ import annotations

from .agent_manager import AgentExecutionError, AgentManager
from .agent_registry import AgentRegistration, AgentRegistry, AgentRegistryError
from .base_agent import (
    AgentCapability,
    AgentContext,
    AgentError,
    AgentResult,
    AgentState,
    AgentTask,
    BaseAgent,
)
from .task_router import RoutingRule, TaskRouter, TaskRoutingError

__all__ = [
    "AgentCapability",
    "AgentContext",
    "AgentError",
    "AgentExecutionError",
    "AgentManager",
    "AgentRegistration",
    "AgentRegistry",
    "AgentRegistryError",
    "AgentResult",
    "AgentState",
    "AgentTask",
    "BaseAgent",
    "RoutingRule",
    "TaskRouter",
    "TaskRoutingError",
]