"""Monitoraggio di Ollama, GPU NVIDIA, Memory, RAG ed Event Bus."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .ollama_client import OllamaClient, OllamaError
from .server_state import ServerState

logger = logging.getLogger(__name__)

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]

_GPU_QUERY = "name,memory.total,memory.free,driver_version"
_CUDA_RE = re.compile(r"CUDA Version:\s*([0-9.]+)")


def _default_runner(cmd: list[str]) -> "subprocess.CompletedProcess[str]":
    kwargs: dict[str, Any] = {}
    if os.name == "nt":  # evita il flash della finestra console quando il servizio gira in background
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False, **kwargs)


def find_nvidia_smi() -> str | None:
    """Percorso di nvidia-smi: PATH, poi le posizioni standard su Windows."""
    found = shutil.which("nvidia-smi")
    if found:
        return found
    candidates = [
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _to_int(text: str) -> int:
    try:
        return int(float(text))
    except (TypeError, ValueError):  # es. "[N/A]"
        return 0


class HealthMonitor:
    """Aggiorna ``ServerState`` interrogando i servizi collegati.

    Ogni ``check_*`` è isolato: un'eccezione in uno non impedisce gli altri.
    """

    def __init__(
        self,
        state: ServerState,
        ollama: OllamaClient | None = None,
        memory: Any | None = None,
        rag: Any | None = None,
        event_bus: Any | None = None,
        runner: Runner | None = None,
        nvidia_smi_path: str | None = None,
    ) -> None:
        self.state = state
        self.ollama = ollama or OllamaClient()
        self.memory = memory
        self.rag = rag
        self.event_bus = event_bus
        self._runner = runner or _default_runner
        self._nvidia_smi_path = nvidia_smi_path

    def update(self) -> ServerState:
        errors: list[str] = []
        for check in (self.check_ollama, self.check_gpu, self.check_memory, self.check_rag, self.check_event_bus):
            try:
                check()
            except Exception as exc:  # noqa: BLE001
                logger.exception("Check %s fallito", check.__name__)
                errors.append(f"{check.__name__}: {exc}")
        self.state.update(last_check=datetime.now(timezone.utc))
        if errors:
            self.state.update(last_error="; ".join(errors))
        if self.event_bus is not None:
            self.event_bus.publish("health.updated", self.state.as_dict())
        return self.state

    # ------------------------------------------------------------------ Ollama
    def check_ollama(self) -> bool:
        try:
            start = time.perf_counter()
            models = self.ollama.models()
            latency = (time.perf_counter() - start) * 1000
        except OllamaError as exc:
            self.state.update(
                ollama_online=False, ollama_models=0, ollama_model_names=[],
                ollama_loaded_models=[], ollama_error=str(exc), last_error=str(exc),
            )
            return False

        # Versione e modelli caricati sono informativi: il loro fallimento non rende Ollama "offline".
        version, loaded = "", []
        try:
            version = self.ollama.version()
        except OllamaError:
            pass
        try:
            loaded = [m["name"] for m in self.ollama.running()]
        except OllamaError:
            pass
        self.state.update(
            ollama_online=True,
            ollama_models=len(models),
            ollama_model_names=[m["name"] for m in models],
            ollama_loaded_models=loaded,
            ollama_version=version,
            ollama_latency_ms=latency,
            ollama_error="",
        )
        return True

    # --------------------------------------------------------------------- GPU
    def check_gpu(self) -> bool:
        exe = self._nvidia_smi_path or find_nvidia_smi()
        if not exe:
            self._gpu_unavailable("nvidia-smi non trovato")
            return False
        try:
            result = self._runner([exe, f"--query-gpu={_GPU_QUERY}", "--format=csv,noheader,nounits"])
        except (OSError, subprocess.SubprocessError) as exc:
            self._gpu_unavailable(f"esecuzione nvidia-smi fallita: {exc}")
            return False
        if result.returncode != 0 or not result.stdout.strip():
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            self._gpu_unavailable(detail[0] if detail else f"nvidia-smi exit code {result.returncode}")
            return False

        # Prima GPU = principale. rsplit perché il nome potrebbe contenere virgole.
        first = result.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in first.rsplit(",", 3)]
        if len(parts) != 4:
            self._gpu_unavailable(f"output nvidia-smi non interpretabile: {first!r}")
            return False
        name, total, free, driver = parts

        cuda = ""
        try:
            plain = self._runner([exe])
            match = _CUDA_RE.search(plain.stdout or "")
            cuda = match.group(1) if match else ""
        except (OSError, subprocess.SubprocessError):
            pass

        self.state.update(
            gpu_available=True, gpu_name=name, gpu_driver=driver, cuda_version=cuda,
            vram_total_mb=_to_int(total), vram_free_mb=_to_int(free), gpu_error="",
        )
        return True

    def _gpu_unavailable(self, reason: str) -> None:
        self.state.update(
            gpu_available=False, gpu_name="", gpu_driver="", cuda_version="",
            vram_total_mb=0, vram_free_mb=0, gpu_error=reason,
        )

    # --------------------------------------------- Memory / RAG / Event Bus
    def check_memory(self) -> bool:
        online = False
        if self.memory is not None:
            try:
                online = bool(self.memory.ping())
            except Exception as exc:  # noqa: BLE001
                self.state.update(last_error=f"memory: {exc}")
        self.state.update(memory_online=online)
        return online

    def check_rag(self) -> bool:
        online = False
        if self.rag is not None:
            try:
                docs, chunks = self.rag.stats()
                self.state.update(rag_documents=docs, rag_chunks=chunks)
                online = True
            except Exception as exc:  # noqa: BLE001
                self.state.update(last_error=f"rag: {exc}")
        self.state.update(rag_online=online)
        return online

    def check_event_bus(self) -> bool:
        online = False
        if self.event_bus is not None:
            try:
                ping = getattr(self.event_bus, "ping", None)
                online = bool(ping()) if callable(ping) else True
            except Exception as exc:  # noqa: BLE001
                self.state.update(last_error=f"event_bus: {exc}")
        self.state.update(event_bus_online=online)
        return online
