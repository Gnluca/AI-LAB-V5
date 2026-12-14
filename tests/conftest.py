"""Fixture condivise per i test del Control Center (nessuna rete, nessuna GPU, nessun Qt)."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace
from typing import Any

import pytest

from core.rag_service import KnowledgeRetriever
from models.artifact import Artifact
from src.control_center import ControlCenter
from src.memory.memory_manager import MemoryManager

GPU_CSV = "NVIDIA GeForce RTX 4070, 12282, 10240, 556.12\n"
GPU_PLAIN = "| NVIDIA-SMI 556.12   Driver Version: 556.12   CUDA Version: 12.5 |\n"


class FakeOllama:
    """Doppio di OllamaClient con esiti configurabili."""

    base_url = "http://fake-ollama:11434"

    def __init__(self, models: list[str] | None = None, online: bool = True) -> None:
        self.names = ["llama3.2:3b", "qwen2.5:7b"] if models is None else models
        self.online = online
        self.generate_calls: list[tuple[str, str]] = []
        self.ps_fails = False

    def _guard(self) -> None:
        from src.control_center import OllamaError

        if not self.online:
            raise OllamaError("connection refused")

    def models(self) -> list[dict[str, Any]]:
        self._guard()
        return [{"name": n, "size": 1, "modified_at": None, "family": "x",
                 "parameter_size": "3B", "quantization": "Q4"} for n in self.names]

    def running(self) -> list[dict[str, Any]]:
        from src.control_center import OllamaError

        self._guard()
        if self.ps_fails:
            raise OllamaError("ps down")
        return [{"name": self.names[0]}] if self.names else []

    def version(self) -> str:
        self._guard()
        return "0.5.1"

    def generate(self, model: str, prompt: str, options: Any = None) -> str:
        self._guard()
        self.generate_calls.append((model, prompt))
        return f"risposta di {model}"


class FakeArtifactRepo:
    def __init__(self, artifacts: list[Artifact]) -> None:
        self._artifacts = artifacts

    def list_for_project(self, project_id: int) -> list[Artifact]:
        return [a for a in self._artifacts if a.project_id == project_id]


def make_runner(csv: str = GPU_CSV, plain: str = GPU_PLAIN, returncode: int = 0):
    def runner(cmd: list[str]) -> "subprocess.CompletedProcess[str]":
        if any(part.startswith("--query-gpu") for part in cmd):
            return subprocess.CompletedProcess(cmd, returncode, csv if returncode == 0 else "", "" if returncode == 0 else "NVIDIA-SMI has failed")
        return subprocess.CompletedProcess(cmd, returncode, plain, "")

    return runner


@pytest.fixture
def ollama() -> FakeOllama:
    return FakeOllama()


@pytest.fixture
def memory() -> MemoryManager:
    return MemoryManager()


@pytest.fixture
def retriever() -> KnowledgeRetriever:
    docs = [
        Artifact(id=1, project_id=1, conversation_id=None, name="README.md", artifact_type="txt",
                 content="AI-LAB Studio usa SQLite tramite sqlite3, senza ORM. La chat usa Ollama."),
        Artifact(id=2, project_id=1, conversation_id=None, name="ricetta.txt", artifact_type="txt",
                 content="Carbonara: uova, guanciale, pecorino."),
    ]
    return KnowledgeRetriever(FakeArtifactRepo(docs))


@pytest.fixture
def make_center(ollama, memory, retriever):
    """Factory: ControlCenter con servizi finti e GPU simulata. Fermati automaticamente a fine test."""
    created: list[ControlCenter] = []

    def factory(**overrides: Any) -> ControlCenter:
        kwargs: dict[str, Any] = dict(memory_manager=memory, rag_service=retriever, ollama=ollama,
                                      monitor_interval=60.0)
        kwargs.update(overrides)
        center = ControlCenter(**kwargs)
        center.monitor._nvidia_smi_path = "nvidia-smi"
        center.monitor._runner = make_runner()
        created.append(center)
        return center

    yield factory
    for center in created:
        center.stop()


@pytest.fixture
def center(make_center) -> ControlCenter:
    return make_center()


def wait_for(predicate, timeout: float = 5.0) -> bool:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def helpers() -> SimpleNamespace:
    return SimpleNamespace(wait_for=wait_for, make_runner=make_runner)
