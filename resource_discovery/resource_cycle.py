"""Ciclo residente in background per monitoraggio risorse e adattamento runtime_mode."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from . import engine_state
from .gaming_adapter import GamingAdapter
from .resource_monitor import ResourceMonitor
from .resource_policy import ResourceMode
from .resource_scheduler import ResourceScheduler
from .resource_snapshot import ResourceSnapshot

logger = logging.getLogger("ai_lab.resource_discovery.cycle")


class ResourceCycle:
    """Ciclo background continuo che raccoglie snapshot, valuta la policy e aggiorna ControlCenter."""

    def __init__(
        self,
        control_center: Any | None = None,
        monitor: ResourceMonitor | None = None,
        scheduler: ResourceScheduler | None = None,
        state_store: engine_state.EngineStateStore | None = None,
        gaming_detector: Any | None = None,
        event_bus: Any | None = None,
        config: dict[str, Any] | None = None,
        interval_s: float | None = None,
    ) -> None:
        cfg = (config or {}).get("resource_discovery", config or {})
        self.control_center = control_center
        self.event_bus = event_bus or getattr(control_center, "event_bus", None)
        self.state_store = state_store or engine_state.state_store

        detector = gaming_detector or getattr(control_center, "gaming_detector", None)
        self.gaming_adapter = GamingAdapter(
            gaming_detector=detector,
            state_store=self.state_store,
            event_bus=self.event_bus,
        )
        self.monitor = monitor or ResourceMonitor(
            ollama_url=str(
        cfg.get(
        "ollama_url","http://127.0.0.1:11434")),
            ai_server_url=str(
        cfg.get(
        "ai_server_url","http://127.0.0.1:8000")),
            gaming_detector=detector,
        )
        self.scheduler = scheduler or ResourceScheduler(config=config)

        raw_interval = interval_s if interval_s is not None else cfg.get("scan_interval_s", 30.0)
        self.interval_s: float = max(1.0, float(raw_interval))
        self.auto_apply_mode: bool = bool(cfg.get("auto_apply_mode", True))

        self.running: bool = False
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_snapshot: ResourceSnapshot | None = None
        self._current_mode: ResourceMode = ResourceMode.BACKGROUND

    def set_runtime_mode(self, mode: ResourceMode | str, *, source: str = "resource_cycle") -> ResourceMode:
        """Aggiorna la modalita runtime su ResourceCycle, engine_state e ControlCenter."""
        resolved = ResourceMode.coerce(mode)
        self._current_mode = resolved
        cc_mode = resolved.to_control_center_mode()

        self.state_store.update(
            runtime_mode=resolved.value,
            gaming_active=(resolved == ResourceMode.GAMING),
        )

        if self.control_center is not None and hasattr(self.control_center, "set_runtime_mode"):
            try:
                current_cc = getattr(self.control_center, "runtime_mode", None)
                current_cc_val = current_cc.value if hasattr(current_cc, "value") else str(current_cc)
                if current_cc_val != cc_mode:
                    self.control_center.set_runtime_mode(cc_mode, source=source)
            except Exception as exc:
                logger.warning("Impossibile propagare runtime_mode=%s a ControlCenter: %s", cc_mode, exc)
        elif self.event_bus is not None and hasattr(self.event_bus, "publish"):
            self.event_bus.publish(
                "system.mode.changed",
                {"mode": cc_mode, "resource_mode": resolved.value, "source": source},
            )

        return resolved

    def step(self) -> dict[str, Any]:
        """Esegue un singolo ciclo di raccolta telemetria, valutazione policy e sync stato."""
        gaming_now = self.gaming_adapter.is_gaming()
        snapshot = self.monitor.collect(gaming_override=gaming_now)
        self._last_snapshot = snapshot

        evaluated_mode = self.scheduler.evaluate(snapshot)
        prev_cycles = int(self.state_store.snapshot().get("cycles_completed", 0))

        state_dict = self.state_store.update(
            runtime_mode=evaluated_mode.value,
            gaming_active=snapshot.gaming_active,
            cpu_load=snapshot.cpu_percent,
            ram_load=snapshot.ram_percent,
            gpu_load=snapshot.gpu_percent,
            vram_load=snapshot.vram_percent,
            ollama_online=snapshot.ollama_online,
            ai_server_online=snapshot.ai_server_online,
            cycles_completed=prev_cycles + 1,
            last_error=None,
        )

        if self.auto_apply_mode and evaluated_mode != self._current_mode:
            self.set_runtime_mode(evaluated_mode, source="resource_cycle")
        else:
            self._current_mode = evaluated_mode

        if self.event_bus is not None and hasattr(self.event_bus, "publish"):
            try:
                self.event_bus.publish(
                    "resource.cycle.updated",
                    {
                        "mode": evaluated_mode.value,
                        "snapshot": snapshot.to_dict(),
                        "state": state_dict,
                    },
                )
            except Exception:
                logger.exception("Errore pubblicazione evento resource.cycle.updated")

        return {
            "mode": evaluated_mode.value,
            "snapshot": snapshot.to_dict(),
            "state": state_dict,
        }

    def _background_loop(self) -> None:
        """Loop residente in background che esegue il ciclo continuo senza GUI."""
        logger.info("ResourceCycle._background_loop avviato (interval=%.1fs)", self.interval_s)
        while self.running and not self._stop_event.is_set():
            try:
                self.step()
            except Exception as exc:
                logger.exception("Errore nel _background_loop di ResourceCycle")
                self.state_store.update(last_error=str(exc))

            self._wake_event.wait(timeout=self.interval_s)
            self._wake_event.clear()

        self.running = False
        self.state_store.update(running=False)
        logger.info("ResourceCycle._background_loop terminato")

    def start_background(self) -> None:
        """Avvia ResourceCycle in un thread daemon residente in background."""
        if self.running and self._thread is not None and self._thread.is_alive():
            return
        self.running = True
        self._stop_event.clear()
        self._wake_event.clear()
        self.state_store.update(running=True)
        self._thread = threading.Thread(
            target=self._background_loop,
            name="resource-cycle-background",
            daemon=True,
        )
        self._thread.start()

    def start(self) -> None:
        """Alias standard compatibile con il lifecycle dei servizi (chiama start_background)."""
        self.start_background()

    def stop_background(self, timeout: float = 3.0) -> None:
        """Arresta in modo pulito il loop residente di ResourceCycle."""
        self.running = False
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            if self._thread is not threading.current_thread():
                self._thread.join(timeout)
        self.state_store.update(running=False)

    def stop(self, timeout: float = 3.0) -> None:
        """Alias standard compatibile con stop_background."""
        self.stop_background(timeout=timeout)

    def trigger_now(self) -> None:
        """Risveglia immediatamente _background_loop per una valutazione anticipata."""
        self._wake_event.set()

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running and self._thread is not None and self._thread.is_alive(),
            "interval_s": self.interval_s,
            "auto_apply_mode": self.auto_apply_mode,
            "current_mode": self._current_mode.value,
            "last_snapshot": self._last_snapshot.to_dict() if self._last_snapshot else None,
            "engine_state": self.state_store.snapshot(),
        }
