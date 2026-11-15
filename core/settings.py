from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from typing import Any, Optional

import core.paths
from core.ollama_service import OllamaService
from core.paths import DATA_DIR, DB_PATH

# Compatibilità: completa singolarmente l'API di core.paths se mancante.
_project_root = Path(__file__).resolve().parent.parent
_data_dir = Path(DATA_DIR) if DATA_DIR else _project_root / "data"
_db_path = Path(DB_PATH) if DB_PATH else _data_dir / "ai_lab_studio.sqlite3"

if not hasattr(core.paths, "DATA_DIR"):
    core.paths.DATA_DIR = _data_dir
if not hasattr(core.paths, "DB_PATH"):
    core.paths.DB_PATH = _db_path

if not callable(getattr(core.paths, "ensure_directories", None)):
    def ensure_directories() -> None:
        _data_dir.mkdir(parents=True, exist_ok=True)
        _db_path.parent.mkdir(parents=True, exist_ok=True)

    core.paths.ensure_directories = ensure_directories
else:
    ensure_directories = core.paths.ensure_directories


class Settings:
    """Impostazioni persistite in ``data/settings.json``.

    Compatibilità: la chiave storica ``ollama_host`` è accettata come alias di ``ollama_url``.
    """

    DEFAULTS: dict[str, Any] = {
        "theme": "dark",
        "ollama_url": "http://localhost:11434",
        "ollama_timeout": 180,
        "default_model": "",
        # Fase 6 - retrieval e generazione vincolata alla Knowledge Base
        "rag_top_k": 4,
        "rag_chunk_size": 900,
        "rag_chunk_overlap": 150,
        "rag_min_coverage": 0.5,
        "rag_max_context_chars": 6000,
        "llm_temperature": 0.0,
        "llm_num_ctx": 4096,
    }

    def __init__(self, file_path: Optional[Path | str] = None) -> None:
        if file_path is None:
            ensure_directories()
            self.file_path: Path = core.paths.DATA_DIR / "settings.json"
        else:
            self.file_path = Path(file_path)
            self.file_path.parent.mkdir(parents=True, exist_ok=True)

        self._values: dict[str, Any] = dict(self.DEFAULTS)
        self._ollama_service: Optional[OllamaService] = None

        if self.file_path.exists():
            try:
                loaded = json.loads(self.file_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if "ollama_url" not in loaded and loaded.get("ollama_host"):
                        loaded["ollama_url"] = loaded["ollama_host"]
                    loaded.pop("ollama_host", None)
                    self._values.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass

    def _int(self, key: str, minimum: int) -> int:
        try:
            value = int(self._values.get(key, self.DEFAULTS[key]))
        except (TypeError, ValueError):
            value = int(self.DEFAULTS[key])
        return value if value >= minimum else int(self.DEFAULTS[key])

    def _float(self, key: str, minimum: float, maximum: float) -> float:
        try:
            value = float(self._values.get(key, self.DEFAULTS[key]))
        except (TypeError, ValueError):
            value = float(self.DEFAULTS[key])
        return value if minimum <= value <= maximum else float(self.DEFAULTS[key])

    @property
    def database_path(self) -> Path:
        return Path(core.paths.DB_PATH)

    @property
    def theme(self) -> str:
        return str(self._values.get("theme", "dark"))

    @property
    def ollama_url(self) -> str:
        return str(self._values.get("ollama_url") or self.DEFAULTS["ollama_url"]).rstrip("/")

    @property
    def ollama_timeout(self) -> int:
        return self._int("ollama_timeout", 1)

    @property
    def default_model(self) -> str:
        return str(self._values.get("default_model", ""))

    @property
    def rag_top_k(self) -> int:
        return self._int("rag_top_k", 1)

    @property
    def rag_chunk_size(self) -> int:
        return self._int("rag_chunk_size", 100)

    @property
    def rag_chunk_overlap(self) -> int:
        overlap = self._int("rag_chunk_overlap", 0)
        # L'overlap deve restare inferiore alla dimensione del frammento.
        return overlap if overlap < self.rag_chunk_size else 0

    @property
    def rag_min_coverage(self) -> float:
        value = self._float("rag_min_coverage", 0.0, 1.0)
        return value if value > 0.0 else float(self.DEFAULTS["rag_min_coverage"])

    @property
    def rag_max_context_chars(self) -> int:
        return self._int("rag_max_context_chars", 500)

    @property
    def llm_temperature(self) -> float:
        return self._float("llm_temperature", 0.0, 2.0)

    @property
    def llm_num_ctx(self) -> int:
        return self._int("llm_num_ctx", 512)

    @property
    def ollama_service(self) -> OllamaService:
        """Restituisce l'istanza OllamaService configurata con i parametri correnti."""
        if self._ollama_service is None:
            self._ollama_service = self.create_ollama_service()
        return self._ollama_service

    def create_ollama_service(self) -> OllamaService:
        """Istanzia OllamaService adattandosi dinamicamente alla firma di __init__."""
        sig = inspect.signature(OllamaService.__init__)
        params = sig.parameters
        kwargs: dict[str, Any] = {}

        if "base_url" in params:
            kwargs["base_url"] = self.ollama_url
        elif "url" in params:
            kwargs["url"] = self.ollama_url
        elif "host" in params:
            kwargs["host"] = self.ollama_url

        if "timeout" in params:
            kwargs["timeout"] = self.ollama_timeout

        if kwargs:
            return OllamaService(**kwargs)

        positional = [
            p for name, p in params.items()
            if name != "self" and p.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            )
        ]
        if len(positional) >= 2:
            return OllamaService(self.ollama_url, self.ollama_timeout)
        if len(positional) == 1:
            return OllamaService(self.ollama_url)
        return OllamaService()

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def to_dict(self) -> dict[str, Any]:
        return dict(self._values)

    def set_value(self, key: str, value: Any) -> None:
        if key == "ollama_host":
            key = "ollama_url"
        self._values[key] = value
        if key in ("ollama_url", "ollama_timeout"):
            self._ollama_service = None
        temporary = self.file_path.with_suffix(self.file_path.suffix + ".tmp")
        temporary.write_text(json.dumps(self._values, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.file_path)
