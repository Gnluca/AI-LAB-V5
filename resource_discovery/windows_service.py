"""Servizio globale di Windows (SCM) e runner invisibile in background per AI-LAB Resource Discovery Engine.

Modalità supportate:
1. Servizio globale Windows nativo (pywin32 `win32serviceutil.ServiceFramework`):
   - Nome servizio: `AILABResourceDiscovery`
   - Avvio automatico all'accensione di Windows (`Automatic`, sessione 0 senza finestra a schermo)
   - Comandi CLI: `install`, `start`, `stop`, `restart`, `remove`, `debug`
2. Esecuzione invisibile standalone (`--headless` / `pythonw.exe` / Task Scheduler):
   - Nessuna console o GUI a schermo, priorità CPU `BELOW_NORMAL_PRIORITY_CLASS`, log su file.
"""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import signal
import sys
import threading
from typing import Any

# Assicura che la radice del progetto sia nel sys.path anche quando avviato da C:\Windows\System32 (SCM)
SERVICE_FILE = Path(__file__).resolve()
PACKAGE_DIR = SERVICE_FILE.parent
PROJECT_ROOT = PACKAGE_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import BackgroundRuntimeManager  # noqa: E402

SERVICE_NAME = "AILABResourceDiscovery"
SERVICE_DISPLAY_NAME = "AI-LAB Resource Discovery Engine"
SERVICE_DESCRIPTION = (
    "Servizio globale in background per AI-LAB Resource Discovery Engine, "
    "monitoraggio risorse, Gaming Detection e sincronizzazione Control Center."
)
DEFAULT_CONFIG_PATH = PACKAGE_DIR / "service_config.json"


def hide_console_window() -> None:
    """Nasconde immediatamente l'eventuale finestra console su Windows."""
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = kernel32.GetConsoleWindow()
        if hwnd:
            user32.ShowWindow(hwnd, 0)  # SW_HIDE = 0
    except Exception:
        pass


def configure_service_logging(project_root: Path = PROJECT_ROOT) -> logging.Logger:
    log_dir = project_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "resource_discovery_service.log"

    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=[logging.FileHandler(log_file, encoding="utf-8")],
        )
    return logging.getLogger("ai_lab.windows_service")


def resolve_config_path(explicit: str | Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    if DEFAULT_CONFIG_PATH.exists():
        return DEFAULT_CONFIG_PATH
    fallback = PROJECT_ROOT / "resource_discovery_migration.json"
    if fallback.exists():
        return fallback
    return PACKAGE_DIR / "runtime_modes.json"


def run_headless_daemon(config_path: str | Path | None = None, mode: str | None = None) -> int:
    """Esegue il motore completamente invisibile in background senza finestra né console."""
    hide_console_window()
    os.chdir(PROJECT_ROOT)
    os.environ["AI_LAB_HEADLESS"] = "1"
    logger = configure_service_logging(PROJECT_ROOT)

    cfg_path = resolve_config_path(config_path)
    manager = BackgroundRuntimeManager(config_path=cfg_path)

    stop_once = threading.Event()

    def _shutdown(_signum: int | None = None, _frame: Any = None) -> None:
        if not stop_once.is_set():
            stop_once.set()
            manager.stop_background()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    manager.start_background()
    if mode:
        manager.set_runtime_mode(mode, source="service_cli")

    logger.info(
        "AI-LAB Resource Discovery Engine attivo in background (root=%s, config=%s)",
        PROJECT_ROOT,
        cfg_path,
    )
    try:
        manager.wait_forever()
    finally:
        _shutdown()
    return 0


try:
    import servicemanager
    import win32event
    import win32service
    import win32serviceutil

    HAS_PYWIN32 = True
except ImportError:
    HAS_PYWIN32 = False


if HAS_PYWIN32:

    class AILABResourceDiscoveryWindowsService(win32serviceutil.ServiceFramework):
        """Implementazione nativa del Windows Service Control Manager (SCM)."""

        _svc_name_ = SERVICE_NAME
        _svc_display_name_ = SERVICE_DISPLAY_NAME
        _svc_description_ = SERVICE_DESCRIPTION

        def __init__(self, args: list[str]) -> None:
            super().__init__(args)
            self._stop_event = win32event.CreateEvent(None, 0, 0, None)
            self._manager: BackgroundRuntimeManager | None = None
            self._logger = configure_service_logging(PROJECT_ROOT)

        def SvcStop(self) -> None:  # noqa: N802
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            self._logger.info("Ricevuto comando SvcStop dal Service Control Manager.")
            if self._manager is not None:
                try:
                    self._manager.stop_background()
                except Exception:
                    self._logger.exception("Errore durante stop_background nel servizio Windows")
            win32event.SetEvent(self._stop_event)

        def SvcDoRun(self) -> None:  # noqa: N802
            os.chdir(PROJECT_ROOT)
            os.environ["AI_LAB_HEADLESS"] = "1"
            servicemanager.LogMsg(
                servicemanager.EVENTLOG_INFORMATION_TYPE,
                servicemanager.PYS_SERVICE_STARTED,
                (self._svc_name_, f"Avvio {SERVICE_DISPLAY_NAME} in {PROJECT_ROOT}"),
            )
            self.ReportServiceStatus(win32service.SERVICE_START_PENDING)
            try:
                cfg_path = resolve_config_path(None)
                self._manager = BackgroundRuntimeManager(config_path=cfg_path)
                self._manager.start_background()
                self.ReportServiceStatus(win32service.SERVICE_RUNNING)
                self._logger.info("Servizio Windows %s avviato con successo.", self._svc_name_)
                win32event.WaitForSingleObject(self._stop_event, win32event.INFINITE)
            except Exception as exc:
                self._logger.exception("Errore fatale nel servizio Windows %s", self._svc_name_)
                servicemanager.LogErrorMsg(f"{self._svc_name_} errore: {exc}")
            finally:
                if self._manager is not None:
                    self._manager.stop_background()
                self.ReportServiceStatus(win32service.SERVICE_STOPPED)
                servicemanager.LogMsg(
                    servicemanager.EVENTLOG_INFORMATION_TYPE,
                    servicemanager.PYS_SERVICE_STOPPED,
                    (self._svc_name_, ""),
                )


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)

    # Se avviato dal Windows Service Control Manager senza argomenti
    if HAS_PYWIN32 and not raw_args:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(AILABResourceDiscoveryWindowsService)
        servicemanager.StartServiceCtrlDispatcher()
        return 0

    if raw_args and raw_args[0] == "--headless":
        parser = argparse.ArgumentParser(description="Runner invisibile AI-LAB Resource Discovery Engine")
        parser.add_argument("--headless", action="store_true")
        parser.add_argument("--config", type=str, default=None)
        parser.add_argument("--mode", type=str, default=None)
        parsed = parser.parse_args(raw_args)
        return run_headless_daemon(config_path=parsed.config, mode=parsed.mode)

    if HAS_PYWIN32:
        win32serviceutil.HandleCommandLine(AILABResourceDiscoveryWindowsService, argv=[sys.argv[0], *raw_args])
        return 0

    # Fallback se pywin32 non è installato: avvio diretto invisibile
    return run_headless_daemon()


if __name__ == "__main__":
    raise SystemExit(main())
