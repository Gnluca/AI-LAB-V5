"""ControlCenter: servizio residente che orchestra monitor, ciclo cognitivo e servizi.

Integra:
- Adaptive Resource Mode (``ACTIVE``, ``BACKGROUND``, ``GAMING``, ``SLEEP``)
- Rilevamento automatico della Gaming Mode via ``GamingDetector``
- Sospensione automatica del ``CognitiveCycle`` durante il gioco e riattivazione alla chiusura
- Propagazione eventi tramite ``event_bus.publish("system.mode.changed", ...)``
"""

from __future__ import annotations

from enum import Enum
import logging
from pathlib import Path
import queue
import threading
from typing import Any

from .cognitive_cycle import CognitiveCycle
from .event_bus import EventBus
from .health_monitor import HealthMonitor
from .ollama_client import OllamaClient
from .server_state import ServerState
from .services import MemoryService, RagService
from .task_dispatcher import TaskDispatcher
from .tasks import Task, TaskStore

try:
    from gaming_detector import GamingDetector
except ImportError:  # fallback se importato come sottopacchetto
    from .gaming_detector import GamingDetector  # type: ignore[no-redef]

from resource_discovery import (
    ResourceCycle,
    ResourceDiscoveryEngine,
    engine_state,
)

logger = logging.getLogger(__name__)

_STOP = object()


class ControlCenterError(RuntimeError):
    """Operazione non consentita nello stato corrente del Control Center."""


class RuntimeMode(Enum):
    ACTIVE = "active"
    BACKGROUND = "background"
    GAMING = "gaming"
    SLEEP = "sleep"


class ControlCenter:
    """Componenti: HealthMonitor, CognitiveCycle, EventBus, MemoryService, RagService, OllamaClient."""

    def __init__(
        self,
        memory_manager: Any | None = None,
        rag_service: Any | None = None,
        event_bus: Any | None = None,
        ollama: OllamaClient | None = None,
        ollama_url: str | None = None,
        monitor_interval: float = 300.0,
        GAMING_MODE: bool = True,
        default_project_id: int = 1,
        config_path: str | Path | None = None,
        initial_mode: RuntimeMode | str = RuntimeMode.BACKGROUND,
    ) -> None:
        self.running = False
        self.monitor_interval = float(monitor_interval)
        self.gaming_mode_enabled = bool(GAMING_MODE)

        self.state = ServerState()
        self.event_bus = event_bus if event_bus is not None else EventBus()
        self.ollama = ollama or (OllamaClient(ollama_url) if ollama_url else OllamaClient())
        self.memory = (
            memory_manager
            if isinstance(memory_manager, MemoryService)
            else MemoryService(memory_manager)
        )
        self.rag = (
            rag_service
            if isinstance(rag_service, RagService)
            else RagService(rag_service, default_project_id=default_project_id)
        )

        self.monitor = HealthMonitor(
            self.state,
            ollama=self.ollama,
            memory=self.memory,
            rag=self.rag,
            event_bus=self.event_bus,
        )
        self.dispatcher = TaskDispatcher(
            self.monitor,
            rag=self.rag,
            memory=self.memory,
            event_bus=self.event_bus,
            ollama=self.ollama,
        )
        self.cycle = CognitiveCycle(self.dispatcher, self.event_bus)
        self.tasks = TaskStore()

        self._cycle_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._queue: queue.Queue[Any] = queue.Queue()
        self._stop_event = threading.Event()
        self._resume_event = threading.Event()
        self._resume_event.set()  # attivo finché non entra in GAMING / SLEEP

        self._monitor_thread: threading.Thread | None = None
        self._worker_thread: threading.Thread | None = None

        self.runtime_mode = self._coerce_mode(initial_mode)
        self._mode_before_gaming: RuntimeMode = self.runtime_mode
        self.gaming_detector = GamingDetector(
            config_path=config_path,
            event_bus=self.event_bus,
            auto_create_config=False,
        )

        self.engine_state = engine_state

        self.resource_cycle = ResourceCycle(
            control_center=self,
            event_bus=self.event_bus,
        )

        self.discovery_engine = ResourceDiscoveryEngine(
            event_bus=self.event_bus,
        )

        self._subscribe_mode_events()
        self._apply_mode_policy(self.runtime_mode, source="init", publish=False)

    @staticmethod
    def _coerce_mode(mode: RuntimeMode | str) -> RuntimeMode:
        if isinstance(mode, RuntimeMode):
            return mode
        return RuntimeMode(str(mode).strip().lower())

    def _subscribe_mode_events(self) -> None:
        subscribe = getattr(self.event_bus, "subscribe", None)
        if callable(subscribe):
            subscribe("system.mode.changed", self._on_system_mode_changed)

    def _on_system_mode_changed(self, payload: dict[str, Any] | Any) -> None:
        if not isinstance(payload, dict) or "mode" not in payload:
            return
        try:
            incoming = self._coerce_mode(payload["mode"])
        except ValueError:
            logger.warning("Evento system.mode.changed ignorato (mode non valido): %r", payload)
            return

        source = str(payload.get("source", "event_bus"))
        if incoming != self.runtime_mode:
            self._apply_mode_policy(incoming, source=source, publish=False)

    def _apply_mode_policy(
        self,
        new_mode: RuntimeMode,
        *,
        source: str = "control_center",
        publish: bool = True,
    ) -> RuntimeMode:
        prev_mode = self.runtime_mode
        if new_mode == RuntimeMode.GAMING and prev_mode not in (RuntimeMode.GAMING, RuntimeMode.SLEEP):
            self._mode_before_gaming = prev_mode

        self.runtime_mode = new_mode

        # Sospende il CognitiveCycle in GAMING o SLEEP; riattiva automaticamente in ACTIVE / BACKGROUND
        if new_mode in (RuntimeMode.GAMING, RuntimeMode.SLEEP):
            self._resume_event.clear()
            self.state.update(
                runtime_mode=new_mode.value,
                cognitive_cycle="PAUSED_GAMING" if new_mode == RuntimeMode.GAMING else "SLEEPING",
            )
        else:
            self._resume_event.set()
            self.state.update(
                runtime_mode=new_mode.value,
                cognitive_cycle="IDLE",
            )

        set_cycle_mode = getattr(self.cycle, "set_runtime_mode", None)
        if callable(set_cycle_mode):
            set_cycle_mode(new_mode.value, source=source, force_publish=False)

        if publish:
            self.event_bus.publish(
                "system.mode.changed",
                {
                    "mode": new_mode.value,
                    "previous_mode": prev_mode.value,
                    "source": source,
                },
            )
        logger.info("RuntimeMode aggiornata: %s -> %s (source=%s)", prev_mode.value, new_mode.value, source)
        return self.runtime_mode

    def set_runtime_mode(self, mode: RuntimeMode | str, *, source: str = "manual") -> RuntimeMode:
        """Imposta manualmente la modalità runtime e notifica tutti i moduli su event_bus."""
        target = self._coerce_mode(mode)
        return self._apply_mode_policy(target, source=source, publish=True)

    @property
    def is_cycle_suspended(self) -> bool:
        return not self._resume_event.is_set()

    # -------------------------------------------------------------- lifecycle
    def start(self) -> None:
        with self._lifecycle_lock:
            if self.running:
                return
            self._stop_event.clear()
            self.running = True
            self.state.update(control_center=True, runtime_mode=self.runtime_mode.value)
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop, name="cc-monitor", daemon=True
            )
            self._worker_thread = threading.Thread(
                target=self._cycle_worker, name="cc-cycles", daemon=True
            )
            self.resource_cycle.start()
            self.discovery_engine.start()
            self._monitor_thread.start()
            self._worker_thread.start()
            if self.gaming_mode_enabled:
                self.gaming_detector.start_watcher()

        self.event_bus.publish("control_center.started", {"mode": self.runtime_mode.value})
        logger.info(
            "Control Center avviato in background (mode=%s, gaming_auto=%s)",
            self.runtime_mode.value,
            self.gaming_mode_enabled,
        )

    def stop(self, timeout: float = 5.0) -> None:
        with self._lifecycle_lock:
            if not self.running:
                return
            self.running = False
            self._stop_event.set()
            self._resume_event.set()  # sblocca il worker se era in pausa gaming
            self._queue.put(_STOP)
            threads = [self._monitor_thread, self._worker_thread]

        self.gaming_detector.stop_watcher(timeout=timeout)
        for thread in threads:
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout)
        self.state.update(control_center=False)
        self.event_bus.publish("control_center.stopped", {})
        logger.info("Control Center fermato")

    def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self.gaming_mode_enabled:
                    self.gaming_detector.is_gaming(auto_reload=True, notify=True)
                if self.runtime_mode != RuntimeMode.GAMING:
                    self.monitor.update()
            except Exception as exc:  # noqa: BLE001
                logger.exception("Aggiornamento monitor fallito")
                self.state.update(last_error=str(exc))
            self._stop_event.wait(self.monitor_interval)

    def _cycle_worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is _STOP:
                while True:
                    try:
                        leftover = self._queue.get_nowait()
                    except queue.Empty:
                        break
                    if isinstance(leftover, Task):
                        self.tasks.fail(leftover, "Control Center fermato prima dell'esecuzione")
                return

            # Sospensione automatica durante Gaming Mode / Sleep: attende la chiusura del gioco
            while not self._resume_event.is_set() and not self._stop_event.is_set():
                self._resume_event.wait(timeout=0.5)

            if self._stop_event.is_set():
                if isinstance(item, Task):
                    self.tasks.fail(item, "Control Center fermato durante la sospensione")
                return

            self._execute_cycle_task(item)

    # ----------------------------------------------------------------- status
    def status(self, refresh: bool = False) -> dict[str, Any]:
        """Stato corrente inclusivo di RuntimeMode, Gaming Mode e sospensione Cognitive Cycle."""
        if refresh or self.state.last_check is None:
            if self.runtime_mode != RuntimeMode.GAMING:
                self.monitor.update()
        data = self.state.as_dict()
        data.update(
            {
                "runtime_mode": self.runtime_mode.value,
                "cycle_suspended": self.is_cycle_suspended,
                "queued_cycles": self._queue.qsize(),
                "gaming_detector": self.gaming_detector.status_snapshot(),
            }
        )
        return data

    # ----------------------------------------------------------------- cycles
    def _execute_cycle_task(self, task: Task) -> None:
        if self.runtime_mode in (RuntimeMode.GAMING, RuntimeMode.SLEEP):
            self.tasks.fail(
                task,
                f"Cognitive Cycle sospeso: sistema in modalità {self.runtime_mode.value}",
            )
            return

        self.tasks.mark_running(task)
        with self._cycle_lock:
            self.state.update(cognitive_cycle="RUNNING")
            try:
                result = self.cycle.run(**task.params)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Ciclo cognitivo fallito")
                self.state.update(cognitive_cycle="FAILED", last_error=str(exc))
                self.state.increment("cycles_failed")
                self.tasks.fail(task, str(exc))
                return

            if result.get("status") in ("suspended", "skipped"):
                self.state.update(cognitive_cycle="PAUSED_GAMING")
                self.tasks.fail(task, result.get("reason", "Ciclo sospeso"), result)
                return

            ok = result["status"] == "completed"
            self.state.update(
                cognitive_cycle="COMPLETED" if ok else "FAILED",
                last_cycle_id=result["cycle_id"],
                **({} if ok else {"last_error": result["error"]}),
            )
            self.state.increment("cycles_completed" if ok else "cycles_failed")

        if ok:
            self.tasks.complete(task, result)
        else:
            self.tasks.fail(task, result["error"], result)

    def _new_cycle_task(self, query: str, generate: bool, model: str | None) -> Task:
        return self.tasks.create(
            "cognitive_cycle",
            {"query": query, "generate": generate, "model": model},
        )

    def run_cycle(self, query: str = "", generate: bool = False, model: str | None = None) -> Task:
        """Esegue un ciclo in modo sincrono; se in Gaming Mode marca il task come sospeso."""
        task = self._new_cycle_task(query, generate, model)
        self._execute_cycle_task(task)
        return task

    def submit_cycle(self, query: str = "", generate: bool = False, model: str | None = None) -> Task:
        """Accoda un ciclo; se in Gaming Mode resta in attesa e riparte alla chiusura del gioco."""
        if not self.running:
            raise ControlCenterError("Control Center non avviato: chiamare start()")
        task = self._new_cycle_task(query, generate, model)
        self._queue.put(task)
        return task

    def get_task(self, task_id: str) -> Task | None:
        return self.tasks.get(task_id)
