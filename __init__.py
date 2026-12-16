"""Pacchetto unificato `resource_discovery` per AI-LAB Resource Discovery Engine.

Garantisce sempre l'esportazione di `ResourceCycle`, `ResourceDiscoveryEngine`, `engine_state`
e dei moduli correlati, con fallback integrato se un file sottomodulo manca o fallisce l'import.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import logging
import threading
from typing import Any

import psutil

logger = logging.getLogger("ai_lab.resource_discovery")


# --- Fallback minimi garantiti in memoria se un sottomodulo non è presente ---
class _FallbackMode(str, Enum):
    ACTIVE = "active"
    BACKGROUND = "background"
    GAMING = "gaming"
    SLEEP = "sleep"
    EMERGENCY = "emergency"

    @classmethod
    def coerce(cls, value: Any) -> "_FallbackMode":
        if isinstance(value, cls):
            return value
        s = str(value or "background").strip().lower()
        for item in cls:
            if item.value == s:
                return item
        return cls.BACKGROUND

    def to_control_center_mode(self) -> str:
        if self in (self.SLEEP, self.EMERGENCY):
            return "sleep"
        return self.value


class _FallbackStateStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {
            "running": False,
            "runtime_mode": "background",
            "gaming_active": False,
            "cpu_load": 0.0,
            "ram_load": 0.0,
            "gpu_load": 0.0,
            "vram_load": 0.0,
            "ollama_online": False,
            "ai_server_online": False,
            "cycles_completed": 0,
            "last_error": None,
        }

    def update(self, **kwargs: Any) -> dict[str, Any]:
        with self._lock:
            self._data.update(kwargs)
            return dict(self._data)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)


class _FallbackEngineStateModule:
    def __init__(self) -> None:
        self.state_store = _FallbackStateStore()


class _FallbackResourceCycle:
    def __init__(
        self,
        control_center: Any | None = None,
        event_bus: Any | None = None,
        state_store: Any | None = None,
        gaming_detector: Any | None = None,
        config: dict[str, Any] | None = None,
        interval_s: float | None = None,
    ) -> None:
        cfg = (config or {}).get("resource_discovery", config or {})
        self.control_center = control_center
        self.event_bus = event_bus or getattr(control_center, "event_bus", None)
        self.state_store = state_store or _FallbackStateStore()
        self.gaming_detector = gaming_detector or getattr(control_center, "gaming_detector", None)
        self.interval_s = max(1.0, float(interval_s if interval_s is not None else cfg.get("scan_interval_s", 30.0)))
        self.running = False
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._current_mode = "background"

    def set_runtime_mode(self, mode: Any, *, source: str = "resource_cycle") -> str:
        val = mode.value if hasattr(mode, "value") else str(mode or "background").strip().lower()
        self._current_mode = val
        self.state_store.update(runtime_mode=val, gaming_active=(val == "gaming"))
        if self.control_center is not None and hasattr(self.control_center, "set_runtime_mode"):
            cc_val = "sleep" if val == "emergency" else val
            try:
                self.control_center.set_runtime_mode(cc_val, source=source)
            except Exception:
                pass
        return val

    def step(self) -> dict[str, Any]:
        cpu = float(psutil.cpu_percent(interval=None))
        ram = float(psutil.virtual_memory().percent)
        st = self.state_store.update(
            cpu_load=cpu,
            ram_load=ram,
            cycles_completed=int(self.state_store.snapshot().get("cycles_completed", 0)) + 1,
        )
        return {"mode": self._current_mode, "state": st}

    def _loop(self) -> None:
        while self.running and not self._stop_event.is_set():
            try:
                self.step()
            except Exception as exc:
                self.state_store.update(last_error=str(exc))
            self._stop_event.wait(self.interval_s)
        self.running = False
        self.state_store.update(running=False)

    def start_background(self) -> None:
        if self.running and self._thread and self._thread.is_alive():
            return
        self.running = True
        self._stop_event.clear()
        self.state_store.update(running=True)
        self._thread = threading.Thread(target=self._loop, name="resource-cycle-fallback", daemon=True)
        self._thread.start()

    def start(self) -> None:
        self.start_background()

    def stop_background(self, timeout: float = 3.0) -> None:
        self.running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout)
        self.state_store.update(running=False)

    def stop(self, timeout: float = 3.0) -> None:
        self.stop_background(timeout=timeout)

    def trigger_now(self) -> None:
        pass

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running and self._thread is not None and self._thread.is_alive(),
            "interval_s": self.interval_s,
            "current_mode": self._current_mode,
            "engine_state": self.state_store.snapshot(),
        }


class _FallbackDiscoveryEngine:
    def __init__(self, config: dict[str, Any] | None = None, event_bus: Any | None = None, base_dir: Any | None = None) -> None:
        self.config = config or {}
        self.event_bus = event_bus
        self.base_dir = base_dir
        self._mode = "background"
        self._running = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def set_mode(self, mode: str) -> None:
        self._mode = str(mode or "background").strip().lower()

    def scan_now(self, force: bool = False) -> dict[str, Any]:
        return {"status": "ok", "force": force, "mode": self._mode, "timestamp": datetime.now(timezone.utc).isoformat()}

    def list_resources(self, kind: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        return []

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False
        self._stop.set()

    def status(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "mode": self._mode,
            "suspended": self._mode in ("gaming", "sleep"),
        }


# --- Import moduli reali con fallback automatico ---
try:
    from . import engine_state  # type: ignore[no-redef]
except Exception as exc:
    logger.warning("Fallback engine_state in resource_discovery.__init__: %s", exc)
    engine_state = _FallbackEngineStateModule()  # type: ignore[assignment]

try:
    from .resource_policy import ResourceMode  # type: ignore[no-redef]
except Exception:
    ResourceMode = _FallbackMode  # type: ignore[misc,assignment]

try:
    from .resource_snapshot import ResourceSnapshot  # type: ignore[no-redef]
except Exception:
    @dataclass
    class ResourceSnapshot:  # type: ignore[no-redef]
        cpu_percent: float = 0.0
        ram_percent: float = 0.0
        gpu_percent: float = 0.0
        vram_percent: float = 0.0
        gaming_active: bool = False
        ollama_online: bool = False
        ai_server_online: bool = False
        collected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

        def to_dict(self) -> dict[str, Any]:
            return dict(self.__dict__)

try:
    from .resource_monitor import ResourceMonitor  # type: ignore[no-redef]
except Exception:
    class ResourceMonitor:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def collect(self, gaming_override: bool = False) -> ResourceSnapshot:
            return ResourceSnapshot(
                cpu_percent=float(psutil.cpu_percent(interval=None)),
                ram_percent=float(psutil.virtual_memory().percent),
                gaming_active=bool(gaming_override),
            )

try:
    from .resource_scheduler import ResourceScheduler  # type: ignore[no-redef]
except Exception:
    class ResourceScheduler:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def evaluate(self, snapshot: ResourceSnapshot) -> Any:
            if snapshot.gaming_active:
                return ResourceMode.GAMING
            return ResourceMode.BACKGROUND

try:
    from .gaming_adapter import GamingAdapter  # type: ignore[no-redef]
except Exception:
    class GamingAdapter:  # type: ignore[no-redef]
        def __init__(self, gaming_detector: Any = None, state_store: Any = None, event_bus: Any = None) -> None:
            self.gaming_detector = gaming_detector

        def is_gaming(self) -> bool:
            if self.gaming_detector is not None and hasattr(self.gaming_detector, "is_gaming_active"):
                return bool(self.gaming_detector.is_gaming_active())
            return False

try:
    from .resource_cycle import ResourceCycle  # type: ignore[no-redef]
except Exception as exc:
    logger.warning("Fallback ResourceCycle in resource_discovery.__init__: %s", exc)
    ResourceCycle = _FallbackResourceCycle  # type: ignore[misc,assignment]

try:
    from .resource_discovery_engine import DiscoveredResource, ResourceDiscoveryEngine  # type: ignore[no-redef]
except Exception as exc:
    logger.warning("Fallback ResourceDiscoveryEngine in resource_discovery.__init__: %s", exc)
    DiscoveredResource = dict  # type: ignore[misc,assignment]
    ResourceDiscoveryEngine = _FallbackDiscoveryEngine  # type: ignore[misc,assignment]

try:
    from .background_runner import BackgroundRunner  # type: ignore[no-redef]
except Exception:
    BackgroundRunner = ResourceCycle  # type: ignore[misc,assignment]

try:
    from .resource_service import ResourceDiscoveryService  # type: ignore[no-redef]
except Exception:
    ResourceDiscoveryService = ResourceDiscoveryEngine  # type: ignore[misc,assignment]

__all__ = [
    "BackgroundRunner",
    "DiscoveredResource",
    "GamingAdapter",
    "ResourceCycle",
    "ResourceDiscoveryEngine",
    "ResourceDiscoveryService",
    "ResourceMode",
    "ResourceMonitor",
    "ResourceScheduler",
    "ResourceSnapshot",
    "engine_state",
]
