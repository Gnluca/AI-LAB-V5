from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import logging
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtSignal


class HealthStatus(str, Enum):
    OK = "ok"
    DEGRADED = "degraded"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass
class CheckResult:
    component: str
    status: HealthStatus
    message: str = ""
    latency_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class BaseHealthCheck(ABC):
    """Interfaccia base per estendere il Control Cycle Manager con nuovi controlli."""

    name: str = "unnamed_check"
    enabled: bool = True

    @abstractmethod
    def run_check(self) -> CheckResult:
        """Esegue il controllo fuori dal thread GUI."""
        raise NotImplementedError


class CallableHealthCheck(BaseHealthCheck):
    """Adattatore rapido per registrare funzioni o lambda come controlli."""

    def __init__(self, name: str, fn: Callable[[], CheckResult], enabled: bool = True) -> None:
        self.name = name
        self.fn = fn
        self.enabled = enabled

    def run_check(self) -> CheckResult:
        return self.fn()


class DatabaseHealthCheck(BaseHealthCheck):
    """Verifica la raggiungibilità e la latenza del DatabaseManager SQLite."""

    name = "database"

    def __init__(self, db: Any) -> None:
        self.db = db

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        try:
            self.db.fetch_one("SELECT 1")
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.OK,
                latency_ms=latency,
                message="Database reachable",
            )
        except Exception as ex:
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=str(ex),
            )


class OllamaHealthCheck(BaseHealthCheck):
    """Verifica la disponibilità del provider LLM (OllamaProvider) e il numero di modelli."""

    name = "ollama"

    def __init__(self, provider: Any) -> None:
        self.provider = provider

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        try:
            models = self.provider.list_models()
            latency = (time.perf_counter() - start) * 1000
            count = len(models) if models is not None else 0
            return CheckResult(
                component=self.name,
                status=HealthStatus.OK,
                latency_ms=latency,
                message=f"Ollama reachable ({count} models)",
                details={"models": count},
            )
        except Exception as ex:
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=str(ex),
            )


class RAGRetrieverHealthCheck(BaseHealthCheck):
    """Verifica lo stato del KnowledgeRetriever e dell'indice degli artefatti."""

    name = "rag_retriever"

    def __init__(self, retriever: Any, project_id: int = 1) -> None:
        self.retriever = retriever
        self.project_id = project_id

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        try:
            if self.retriever is None:
                return CheckResult(
                    component=self.name,
                    status=HealthStatus.ERROR,
                    message="KnowledgeRetriever non inizializzato",
                )

            details: Dict[str, Any] = {}
            if hasattr(self.retriever, "stats"):
                docs, chunks = self.retriever.stats(self.project_id)
                details = {"documents": docs, "chunks": chunks}

            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.OK,
                latency_ms=latency,
                message="RAG Retriever operativo",
                details=details,
            )
        except Exception as ex:
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=str(ex),
            )


class EventBusHealthCheck(BaseHealthCheck):
    """Verifica l'integrità dell'istanza EventBus (PyQt6 QObject)."""

    name = "event_bus"

    def __init__(self, event_bus: Any) -> None:
        self.event_bus = event_bus

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        try:
            if self.event_bus is None:
                return CheckResult(
                    component=self.name,
                    status=HealthStatus.ERROR,
                    message="EventBus non inizializzato",
                )

            required_signals = ("message_created", "ollama_status_changed", "artifact_created")
            missing = [sig for sig in required_signals if not hasattr(self.event_bus, sig)]
            latency = (time.perf_counter() - start) * 1000

            if missing:
                return CheckResult(
                    component=self.name,
                    status=HealthStatus.DEGRADED,
                    latency_ms=latency,
                    message=f"Segnali EventBus mancanti: {', '.join(missing)}",
                    details={"missing_signals": missing},
                )

            return CheckResult(
                component=self.name,
                status=HealthStatus.OK,
                latency_ms=latency,
                message="EventBus attivo",
            )
        except Exception as ex:
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=str(ex),
            )


class WorkspaceFoldersHealthCheck(BaseHealthCheck):
    """Verifica esistenza e permessi di scrittura delle cartelle di lavoro."""

    name = "workspace_folders"

    def __init__(self, folders: List[Path], create_missing: bool = True) -> None:
        self.folders = [Path(f) for f in folders]
        self.create_missing = create_missing

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        missing: List[str] = []
        not_writable: List[str] = []

        for folder in self.folders:
            try:
                if not folder.exists():
                    if self.create_missing:
                        folder.mkdir(parents=True, exist_ok=True)
                    else:
                        missing.append(str(folder))
                        continue

                if not folder.is_dir():
                    missing.append(str(folder))
                    continue

                probe = folder / ".ccm_write_probe"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
            except Exception:
                not_writable.append(str(folder))

        latency = (time.perf_counter() - start) * 1000
        if not_writable:
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=f"Cartelle non scrivibili: {', '.join(not_writable)}",
                details={"not_writable": not_writable, "missing": missing},
            )
        if missing:
            return CheckResult(
                component=self.name,
                status=HealthStatus.DEGRADED,
                latency_ms=latency,
                message=f"Cartelle mancanti: {', '.join(missing)}",
                details={"missing": missing},
            )

        return CheckResult(
            component=self.name,
            status=HealthStatus.OK,
            latency_ms=latency,
            message=f"Verificate {len(self.folders)} cartelle di lavoro",
        )


class ConfigIntegrityHealthCheck(BaseHealthCheck):
    """Verifica validità e completezza della configurazione applicativa (Settings)."""

    name = "config_integrity"

    def __init__(self, settings: Any) -> None:
        self.settings = settings

    def run_check(self) -> CheckResult:
        start = time.perf_counter()
        try:
            if self.settings is None:
                return CheckResult(
                    component=self.name,
                    status=HealthStatus.ERROR,
                    message="Settings non inizializzato",
                )

            data = self.settings.to_dict() if hasattr(self.settings, "to_dict") else {}
            required_keys = ("theme", "ollama_url", "ollama_timeout", "rag_top_k", "rag_chunk_size")
            missing = [k for k in required_keys if k not in data]

            issues: List[str] = []
            if missing:
                issues.append(f"chiavi mancanti: {', '.join(missing)}")
            if not getattr(self.settings, "ollama_url", "").startswith(("http://", "https://")):
                issues.append("ollama_url non valido")
            if getattr(self.settings, "ollama_timeout", 0) <= 0:
                issues.append("ollama_timeout non valido")

            latency = (time.perf_counter() - start) * 1000
            if issues:
                return CheckResult(
                    component=self.name,
                    status=HealthStatus.DEGRADED,
                    latency_ms=latency,
                    message=f"Anomalie configurazione ({'; '.join(issues)})",
                    details={"issues": issues},
                )

            return CheckResult(
                component=self.name,
                status=HealthStatus.OK,
                latency_ms=latency,
                message="Configurazione integra",
            )
        except Exception as ex:
            latency = (time.perf_counter() - start) * 1000
            return CheckResult(
                component=self.name,
                status=HealthStatus.ERROR,
                latency_ms=latency,
                message=str(ex),
            )


class _CycleWorkerSignals(QObject):
    finished = pyqtSignal(list)  # List[CheckResult]


class _CycleWorker(QRunnable):
    def __init__(self, checks: List[BaseHealthCheck], logger: Any) -> None:
        super().__init__()
        self.checks = checks
        self.logger = logger
        self.signals = _CycleWorkerSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        results: List[CheckResult] = []
        for check in self.checks:
            if not getattr(check, "enabled", True):
                continue
            try:
                results.append(check.run_check())
            except Exception as ex:
                if self.logger and hasattr(self.logger, "error"):
                    self.logger.error(f"[CCM] Eccezione imprevista in '{check.name}': {ex}", exc_info=True)
                results.append(
                    CheckResult(
                        component=check.name,
                        status=HealthStatus.ERROR,
                        message=str(ex),
                    )
                )
        self.signals.finished.emit(results)


class ControlCycleManager(QObject):
    """Orchestratore periodico e non bloccante per i controlli di stato PyQt6."""

    cycle_started = pyqtSignal()
    cycle_completed = pyqtSignal(dict)          # Dict[str, CheckResult]
    status_changed = pyqtSignal(str, object)    # (component_name, CheckResult)

    def __init__(
        self,
        interval_ms: int = 15_000,
        event_bus: Any = None,
        logger: Any = None,
        thread_pool: Optional[QThreadPool] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.interval_ms = max(1_000, int(interval_ms))
        self.event_bus = event_bus
        self.logger = logger or logging.getLogger("ai_lab_studio")
        self.thread_pool = thread_pool or QThreadPool.globalInstance()

        self._checks: Dict[str, BaseHealthCheck] = {}
        self._last_results: Dict[str, CheckResult] = {}
        self._in_flight: bool = False
        self._stopping: bool = False

        self._timer = QTimer(self)
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self.trigger_cycle)

    @property
    def is_running(self) -> bool:
        return self._timer.isActive()

    @property
    def last_results(self) -> Dict[str, CheckResult]:
        return dict(self._last_results)

    def register_check(self, check: BaseHealthCheck, replace: bool = True) -> None:
        if not replace and check.name in self._checks:
            raise ValueError(f"Controllo già registrato: {check.name}")
        self._checks[check.name] = check

    def unregister_check(self, name: str) -> None:
        self._checks.pop(name, None)

    def set_interval(self, interval_ms: int) -> None:
        self.interval_ms = max(1_000, int(interval_ms))
        self._timer.setInterval(self.interval_ms)

    def start(self, run_immediately: bool = True) -> None:
        self._stopping = False
        if not self._timer.isActive():
            self._timer.start()
            self._log_info(f"[CCM] ControlCycleManager avviato (intervallo={self.interval_ms} ms)")
        if run_immediately:
            self.trigger_cycle()

    def stop(self) -> None:
        self._stopping = True
        if self._timer.isActive():
            self._timer.stop()
            self._log_info("[CCM] ControlCycleManager arrestato")

    def trigger_cycle(self) -> None:
        if self._stopping or self._in_flight:
            return
        active_checks = [c for c in self._checks.values() if getattr(c, "enabled", True)]
        if not active_checks:
            return

        self._in_flight = True
        self.cycle_started.emit()

        worker = _CycleWorker(active_checks, self.logger)
        worker.signals.finished.connect(self._on_cycle_finished)
        self.thread_pool.start(worker)

    def _on_cycle_finished(self, results: List[CheckResult]) -> None:
        self._in_flight = False
        if self._stopping:
            return

        snapshot: Dict[str, CheckResult] = {}
        for res in results:
            prev = self._last_results.get(res.component)
            self._last_results[res.component] = res
            snapshot[res.component] = res

            self._log_result(res)

            if prev is None or prev.status != res.status:
                self.status_changed.emit(res.component, res)
                self._notify_event_bus(res)

        self.cycle_completed.emit(snapshot)

    def _log_result(self, res: CheckResult) -> None:
        line = f"[CCM] {res.component} -> {res.status.value.upper()} ({res.latency_ms:.1f} ms): {res.message}"
        if res.status == HealthStatus.ERROR:
            self._log_error(line)
        elif res.status == HealthStatus.DEGRADED:
            self._log_warning(line)
        else:
            self._log_info(line)

    def _log_info(self, msg: str) -> None:
        if hasattr(self.logger, "info"):
            self.logger.info(msg)

    def _log_warning(self, msg: str) -> None:
        if hasattr(self.logger, "warning"):
            self.logger.warning(msg)

    def _log_error(self, msg: str) -> None:
        if hasattr(self.logger, "error"):
            self.logger.error(msg)

    def _notify_event_bus(self, res: CheckResult) -> None:
        if self.event_bus is None:
            return
        try:
            if hasattr(self.event_bus, "health_status_changed"):
                self.event_bus.health_status_changed.emit(res)
            if res.component == "ollama" and hasattr(self.event_bus, "ollama_status_changed"):
                self.event_bus.ollama_status_changed.emit(res.status == HealthStatus.OK, res.message)
        except Exception as ex:
            self._log_error(f"[CCM] Errore emissione segnale EventBus: {ex}")