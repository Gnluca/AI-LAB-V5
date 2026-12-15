"""Collector telemetrico CPU, RAM, GPU/VRAM, Ollama e AI-Server."""

from __future__ import annotations

import logging
import shutil
import subprocess
from typing import Any

import psutil
import requests

from .resource_snapshot import ResourceSnapshot

logger = logging.getLogger("ai_lab.resource_discovery.monitor")

CPU = "CPU"
RAM = "RAM"
GPU = "GPU"
VRAM = "VRAM"
Ollama = "Ollama"
AI_Server = "AI-Server"


class ResourceMonitor:
    """Raccoglie metriche hardware e stato servizi locali senza dipendenze GUI."""

    def __init__(
        self,
        ollama_url: str = "http://127.0.0.1:11434",
        ai_server_url: str = "http://127.0.0.1:8000",
        gaming_detector: Any | None = None,
        timeout_s: float = 1.2,
    ) -> None:
        self.ollama_url = ollama_url.rstrip("/")
        self.ai_server_url = ai_server_url.rstrip("/")
        self.gaming_detector = gaming_detector
        self.timeout_s = float(timeout_s)
        # Prime psutil cpu_percent counter
        psutil.cpu_percent(interval=None)

    def _probe_gpu(self) -> tuple[float, float]:
        if shutil.which("nvidia-smi") is None:
            return 0.0, 0.0
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.5,
            )
            first = out.strip().splitlines()[0]
            parts = [float(x.strip()) for x in first.split(",")]
            gpu_pct = round(parts[0], 2)
            vram_pct = round((parts[1] / parts[2]) * 100.0, 2) if parts[2] > 0 else 0.0
            return gpu_pct, vram_pct
        except Exception:
            return 0.0, 0.0

    def _probe_http(self, url: str) -> bool:
        try:
            resp = requests.get(url, timeout=self.timeout_s)
            return resp.status_code < 500
        except Exception:
            return False

    def collect(self, *, gaming_override: bool | None = None) -> ResourceSnapshot:
        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 2)
        ram_pct = round(float(psutil.virtual_memory().percent), 2)
        gpu_pct, vram_pct = self._probe_gpu()

        if gaming_override is not None:
            gaming_active = bool(gaming_override)
        elif self.gaming_detector is not None and hasattr(self.gaming_detector, "is_gaming"):
            try:
                gaming_active = bool(self.gaming_detector.is_gaming(auto_reload=True, notify=False))
            except Exception:
                gaming_active = False
        else:
            gaming_active = False

        ollama_ok = self._probe_http(f"{self.ollama_url}/api/tags")
        ai_server_ok = self._probe_http(f"{self.ai_server_url}/health")

        return ResourceSnapshot(
            cpu_percent=cpu_pct,
            ram_percent=ram_pct,
            gpu_percent=gpu_pct,
            vram_percent=vram_pct,
            gaming_active=gaming_active,
            ollama_online=ollama_ok,
            ai_server_online=ai_server_ok,
        )
