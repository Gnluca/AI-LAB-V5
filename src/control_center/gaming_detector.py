"""Rilevamento dinamico della modalità Gaming basato su configurazione esterna e processi attivi.

Carica regole (processi, prefissi e percorsi eseguibili) da configurazione esterna
(JSON/TOML) senza hardcodare titoli specifici nel sorgente, gestisce l'isteresi
alla chiusura del gioco e pubblica gli aggiornamenti su ``event_bus``:

    event_bus.publish("system.mode.changed", {"mode": "gaming" | "background" | "active"})
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any

import psutil

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_CANDIDATES: tuple[str, ...] = (
    "runtime_modes.json",
    "config/runtime_modes.json",
    "gaming_detection.json",
    "config/gaming_detection.json",
    "runtime_modes.toml",
    "config/runtime_modes.toml",
)

DEFAULT_CONFIG_SCHEMA: dict[str, Any] = {
    "runtime": {
        "default_mode": "background",
        "headless_bootstrap": True,
        "low_cpu_priority": True,
        "status_api": {
            "enabled": True,
            "host": "127.0.0.1",
            "port": 8765,
            "ai_server_url": "http://127.0.0.1:8000",
        },
    },
    "gaming_detection": {
        "enabled": True,
        "poll_interval_s": 2.0,
        "restore_delay_s": 3.0,
        "restore_mode": "background",
        "case_sensitive": False,
        "process_names": [],
        "process_prefixes": [],
        "executable_path_keywords": [],
    },
}


def load_runtime_config(config_path: str | Path | None = None) -> tuple[dict[str, Any], Path | None]:
    """Carica l'intera configurazione runtime/gaming da file JSON o TOML."""
    resolved: Path | None = Path(config_path) if config_path is not None else None
    if resolved is None:
        env_path = os.getenv("RUNTIME_MODES_CONFIG") or os.getenv("GAMING_CONFIG_PATH")
        if env_path:
            resolved = Path(env_path)
        else:
            for candidate in DEFAULT_CONFIG_CANDIDATES:
                p = Path(candidate)
                if p.exists():
                    resolved = p
                    break

    merged = {
        "runtime": dict(DEFAULT_CONFIG_SCHEMA["runtime"]),
        "gaming_detection": dict(DEFAULT_CONFIG_SCHEMA["gaming_detection"]),
    }
    merged["runtime"]["status_api"] = dict(DEFAULT_CONFIG_SCHEMA["runtime"]["status_api"])

    if resolved is None or not resolved.exists():
        return merged, resolved

    raw_bytes = resolved.read_bytes()
    if resolved.suffix.lower() == ".toml":
        if tomllib is None:
            raise RuntimeError("tomllib non disponibile per leggere file .toml")
        data = tomllib.loads(raw_bytes.decode("utf-8-sig"))
    else:
        data = json.loads(raw_bytes.decode("utf-8-sig"))

    if isinstance(data, dict):
        if isinstance(data.get("runtime"), dict):
            rt = dict(data["runtime"])
            status_api = rt.pop("status_api", None)
            merged["runtime"].update(rt)
            if isinstance(status_api, dict):
                merged["runtime"]["status_api"].update(status_api)
        if isinstance(data.get("gaming_detection"), dict):
            merged["gaming_detection"].update(data["gaming_detection"])
        elif "process_names" in data or "executable_path_keywords" in data:
            merged["gaming_detection"].update(data)

    return merged, resolved


class GamingDetector:
    """Rileva l'esecuzione di giochi da configurazione e gestisce switch/ripristino modalità."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        event_bus: Any | None = None,
        auto_create_config: bool = False,
    ) -> None:
        self.event_bus = event_bus
        _, resolved = load_runtime_config(config_path)
        self.config_path = resolved
        self._last_mtime: float | None = None
        self._last_gaming_state: bool | None = None
        self._gaming_ended_at: float | None = None
        self._matched_process: str | None = None
        self._config: dict[str, Any] = dict(DEFAULT_CONFIG_SCHEMA["gaming_detection"])

        self._watcher_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        if self.config_path is not None:
            if not self.config_path.exists() and auto_create_config:
                self._write_default_config(self.config_path)
            self.reload_config(force=True)
        else:
            logger.info("Nessun file di configurazione trovato per GamingDetector; uso default.")

    @staticmethod
    def _write_default_config(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(DEFAULT_CONFIG_SCHEMA, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def reload_config(self, *, force: bool = False) -> bool:
        if self.config_path is None or not self.config_path.exists():
            return False
        try:
            mtime = self.config_path.stat().st_mtime
        except OSError:
            return False
        if not force and self._last_mtime == mtime:
            return False

        try:
            full_cfg, _ = load_runtime_config(self.config_path)
        except Exception as exc:
            logger.error("Errore caricamento configurazione %s: %s", self.config_path, exc)
            return False

        self._config = full_cfg["gaming_detection"]
        self._last_mtime = mtime
        return True

    def _normalize(self, value: str) -> str:
        return value if self._config.get("case_sensitive", False) else value.lower()

    def _matches_process(self, name: str | None, exe: str | None) -> bool:
        if not name and not exe:
            return False

        proc_names = {
            self._normalize(str(item).strip())
            for item in self._config.get("process_names", [])
            if str(item).strip()
        }
        prefixes = tuple(
            self._normalize(str(item).strip())
            for item in self._config.get("process_prefixes", [])
            if str(item).strip()
        )
        path_keywords = tuple(
            self._normalize(str(item).strip())
            for item in self._config.get("executable_path_keywords", [])
            if str(item).strip()
        )

        if name:
            norm_name = self._normalize(name)
            if norm_name in proc_names:
                return True
            if prefixes and norm_name.startswith(prefixes):
                return True

        if exe and path_keywords:
            norm_exe = self._normalize(exe)
            if any(kw in norm_exe for kw in path_keywords):
                return True

        return False

    def is_gaming(self, *, auto_reload: bool = True, notify: bool = False) -> bool:
        """Controlla i processi attivi e gestisce la transizione Gaming <-> Restore Mode."""
        if auto_reload:
            self.reload_config(force=False)

        matched_name: str | None = None
        if self._config.get("enabled", True):
            attrs = ["name", "exe"] if self._config.get("executable_path_keywords") else ["name"]
            for proc in psutil.process_iter(attrs):
                try:
                    info = proc.info
                    if self._matches_process(info.get("name"), info.get("exe")):
                        matched_name = info.get("name") or info.get("exe")
                        break
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
                except Exception:
                    continue

        detected = matched_name is not None
        self._matched_process = matched_name
        now = time.monotonic()

        if detected:
            self._gaming_ended_at = None
            if notify and self.event_bus is not None and self._last_gaming_state is not True:
                self._last_gaming_state = True
                self.event_bus.publish(
                    "system.mode.changed",
                    {
                        "mode": "gaming",
                        "source": "gaming_detector",
                        "gaming_detected": True,
                        "matched_process": matched_name,
                    },
                )
            elif not notify:
                self._last_gaming_state = True
            return True

        # Gioco chiuso: applica restore_delay_s prima di riattivare la modalità normale
        if self._last_gaming_state is True:
            if self._gaming_ended_at is None:
                self._gaming_ended_at = now
            restore_delay = float(self._config.get("restore_delay_s", 3.0))
            if (now - self._gaming_ended_at) < restore_delay:
                return True

            self._last_gaming_state = False
            self._gaming_ended_at = None
            restore_mode = str(self._config.get("restore_mode", "background")).strip().lower() or "background"
            if notify and self.event_bus is not None:
                self.event_bus.publish(
                    "system.mode.changed",
                    {
                        "mode": restore_mode,
                        "source": "gaming_detector",
                        "gaming_detected": False,
                        "restored": True,
                    },
                )
        elif self._last_gaming_state is None:
            self._last_gaming_state = False

        return False

    def start_watcher(self) -> None:
        """Avvia un thread daemon in background che monitora continuamente lo stato gaming."""
        if self._watcher_thread is not None and self._watcher_thread.is_alive():
            return
        self._stop_event.clear()
        self._watcher_thread = threading.Thread(
            target=self._watch_loop,
            name="gaming-mode-watcher",
            daemon=True,
        )
        self._watcher_thread.start()

    def stop_watcher(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        if self._watcher_thread is not None and self._watcher_thread.is_alive():
            self._watcher_thread.join(timeout)

    def _watch_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.is_gaming(auto_reload=True, notify=True)
            except Exception:
                logger.exception("Errore nel loop GamingDetector")
            interval = max(0.5, float(self._config.get("poll_interval_s", 2.0)))
            self._stop_event.wait(interval)

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "enabled": bool(self._config.get("enabled", True)),
            "gaming_active": bool(self._last_gaming_state),
            "matched_process": self._matched_process,
            "restore_mode": self._config.get("restore_mode", "background"),
            "poll_interval_s": self._config.get("poll_interval_s", 2.0),
            "config_path": str(self.config_path) if self.config_path else None,
        }


_DEFAULT_DETECTOR = GamingDetector()


def is_gaming(
    config_path: str | Path | None = None,
    event_bus: Any | None = None,
    notify: bool = False,
) -> bool:
    """Funzione compatibile drop-in che controlla la configurazione e i processi attivi."""
    if config_path is not None or event_bus is not None:
        detector = GamingDetector(config_path=config_path, event_bus=event_bus)
        return detector.is_gaming(auto_reload=True, notify=notify)
    return _DEFAULT_DETECTOR.is_gaming(auto_reload=True, notify=notify)
