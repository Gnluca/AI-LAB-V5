"""Client HTTP minimale per Ollama usato dal Control Center.

Espone solo quello che serve al monitoraggio e al ciclo cognitivo:
``/api/tags`` (modelli installati), ``/api/ps`` (modelli caricati in memoria),
``/api/version`` e ``/api/generate`` (non-streaming).
"""

from __future__ import annotations

import time
from typing import Any

import requests

DEFAULT_BASE_URL = "http://127.0.0.1:11434"


class OllamaError(RuntimeError):
    """Ollama non raggiungibile o risposta non valida."""


class OllamaClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 5.0,
        generate_timeout: float = 180.0,
        session: Any | None = None,
    ) -> None:
        self.base_url = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
        self.timeout = float(timeout)
        self.generate_timeout = float(generate_timeout)
        self._session = session or requests

    def _request(self, method: str, path: str, *, timeout: float, json: Any = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = self._session.request(method, url, timeout=timeout, json=json)
        except requests.RequestException as exc:
            raise OllamaError(f"Ollama non raggiungibile su {self.base_url}: {exc}") from exc
        if response.status_code != 200:
            raise OllamaError(f"{method} {path} -> HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise OllamaError(f"{path}: risposta non JSON") from exc
        if not isinstance(data, dict):
            raise OllamaError(f"{path}: JSON inatteso")
        return data

    @staticmethod
    def _normalize(model: dict[str, Any]) -> dict[str, Any]:
        details = model.get("details") or {}
        return {
            "name": model.get("name") or model.get("model") or "",
            "size": model.get("size", 0),
            "modified_at": model.get("modified_at"),
            "family": details.get("family"),
            "parameter_size": details.get("parameter_size"),
            "quantization": details.get("quantization_level"),
        }

    def models(self) -> list[dict[str, Any]]:
        """Modelli installati (``GET /api/tags``)."""
        data = self._request("GET", "/api/tags", timeout=self.timeout)
        return [self._normalize(m) for m in data.get("models", []) if isinstance(m, dict)]

    def running(self) -> list[dict[str, Any]]:
        """Modelli attualmente caricati in memoria (``GET /api/ps``)."""
        data = self._request("GET", "/api/ps", timeout=self.timeout)
        return [self._normalize(m) for m in data.get("models", []) if isinstance(m, dict)]

    def version(self) -> str:
        return str(self._request("GET", "/api/version", timeout=self.timeout).get("version", ""))

    def ping(self) -> tuple[bool, float]:
        """(raggiungibile, latenza ms) su ``/api/tags``."""
        start = time.perf_counter()
        try:
            self.models()
        except OllamaError:
            return False, (time.perf_counter() - start) * 1000
        return True, (time.perf_counter() - start) * 1000

    def generate(self, model: str, prompt: str, options: dict[str, Any] | None = None) -> str:
        if not model or not prompt:
            raise OllamaError("model e prompt sono obbligatori")
        payload: dict[str, Any] = {"model": model, "prompt": prompt, "stream": False}
        if options:
            payload["options"] = options
        data = self._request("POST", "/api/generate", timeout=self.generate_timeout, json=payload)
        return str(data.get("response", ""))
