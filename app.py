"""Bootstrap invisibile in background per AI-LAB Studio con Adaptive Resource Mode
e Resource Discovery Engine residente.

Funzionalità integrate:
1. Avvio headless/invisibile in background (nessuna finestra mostrata all'avvio; GUI opzionale solo con ``--gui``).
2. Impostazione automatica della priorità CPU bassa (``BELOW_NORMAL_PRIORITY_CLASS`` su Windows, ``nice(10)`` su POSIX).
3. Gaming Mode automatica via ``GamingDetector`` + ``event_bus.publish("system.mode.changed", ...)``.
4. Sospensione automatica del ``CognitiveCycle`` e del ``ResourceDiscoveryEngine`` durante il gioco e riattivazione alla chiusura.
5. Motore ``ResourceDiscoveryEngine`` residente in background con persistenza stato e scansione on-demand.
6. API HTTP di stato locale (``/status``, ``/mode``, ``/gaming``, ``/health``, ``/discovery/status``, ``/discovery/resources``, ``/discovery/scan``) compatibile con ``E:\AI-Server\server\server.py``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import signal
import sys
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse

import psutil
import requests

from core.app_context import AppContext
from gaming_detector import GamingDetector, load_runtime_config
from resource_discovery_engine import ResourceDiscoveryEngine

logger = logging.getLogger("ai_lab.background")


def set_low_cpu_priority() -> str:
    """Imposta il processo corrente a bassa priorità CPU per non impattare giochi o sistema."""
    proc = psutil.Process(os.getpid())
    try:
        if os.name == "nt":
            below_normal = getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000)
            proc.nice(below_normal)
            return "BELOW_NORMAL_PRIORITY_CLASS"
        proc.nice(10)
        return "nice(10)"
    except Exception as exc:
        logger.warning("Impossibile impostare bassa priorità CPU: %s", exc)
        return f"unchanged ({exc})"


class BackgroundRuntimeManager:
    """Orchestra AppContext/ControlCenter, Gaming Mode e ResourceDiscoveryEngine in background."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        ai_server_url: str | None = None,
        api_host: str | None = None,
        api_port: int | None = None,
    ) -> None:
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.config, self.resolved_config_path = load_runtime_config(config_path)

        rt_cfg = self.config.get("runtime", {})
        api_cfg = rt_cfg.get("status_api", {})

        self.ai_server_url = (
            ai_server_url
            or os.getenv("AI_SERVER_URL")
            or str(api_cfg.get("ai_server_url", "http://127.0.0.1:8000"))
        ).rstrip("/")
        self.api_host = api_host or str(api_cfg.get("host", "127.0.0.1"))
        self.api_port = int(api_port or api_cfg.get("port", 8765))
        self.api_enabled = bool(api_cfg.get("enabled", True))

        self.cpu_priority_label = (
            set_low_cpu_priority() if rt_cfg.get("low_cpu_priority", True) else "normal"
        )

        self.context = AppContext()
        self.control_center = getattr(self.context, "control_center", None)
        self.event_bus = getattr(self.context, "event_bus", None) or getattr(
            self.control_center, "event_bus", None
        )

        if self.control_center is None:
            from control_center import ControlCenter

            self.control_center = ControlCenter(
                event_bus=self.event_bus,
                GAMING_MODE=True,
                config_path=self.resolved_config_path,
                initial_mode=rt_cfg.get("default_mode", "background"),
            )
            self.event_bus = self.control_center.event_bus

        self.gaming_detector: GamingDetector = getattr(
            self.control_center,
            "gaming_detector",
            None,
        ) or GamingDetector(
            config_path=self.resolved_config_path,
            event_bus=self.event_bus,
            auto_create_config=False,
        )

        self.discovery_engine = ResourceDiscoveryEngine(
            config=self.config,
            event_bus=self.event_bus,
            base_dir=Path.cwd(),
        )

        self._stop_event = threading.Event()
        self._httpd: ThreadingHTTPServer | None = None
        self._api_thread: threading.Thread | None = None
        self._last_synced_mode: str | None = None

        self._subscribe_bus()

    def _subscribe_bus(self) -> None:
        if self.event_bus is None:
            return
        subscribe = getattr(self.event_bus, "subscribe", None)
        if callable(subscribe):
            subscribe("system.mode.changed", self._on_mode_changed)

    def _on_mode_changed(self, payload: dict[str, Any] | Any) -> None:
        if not isinstance(payload, dict):
            return
        mode = str(payload.get("mode", "")).strip().lower()
        if not mode:
            return
        self.discovery_engine.set_mode(mode)
        logger.info("Evento system.mode.changed ricevuto -> mode=%s", mode)
        self._notify_ai_server_mode(mode, payload)

    def _probe_ai_server(self) -> dict[str, Any]:
        """Verifica la raggiungibilità di r"E:\AI-Server\server\server.py" (/health e /api/status)."""
        try:
            health_resp = requests.get(f"{self.ai_server_url}/health", timeout=1.5)
            if health_resp.status_code == 200:
                status_data: dict[str, Any] = {}
                try:
                    st = requests.get(f"{self.ai_server_url}/api/status", timeout=1.5)
                    if st.status_code == 200:
                        status_data = st.json()
                except Exception:
                    pass
                return {
                    "connected": True,
                    "url": self.ai_server_url,
                    "status": status_data or health_resp.json(),
                }
        except Exception as exc:
            return {"connected": False, "url": self.ai_server_url, "error": str(exc)}
        return {"connected": False, "url": self.ai_server_url}

    def _notify_ai_server_mode(self, mode: str, payload: dict[str, Any]) -> None:
        """Sincronizza lo stato modalità verso r"E:\AI-Server\server\server.py" senza bloccare."""
        if mode == self._last_synced_mode:
            return
        self._last_synced_mode = mode

        def _push() -> None:
            try:
                requests.post(
                    f"{self.ai_server_url}/runtime/mode",
                    json={
                        "mode": mode,
                        "source": payload.get("source", "ai_lab_studio"),
                        "gaming_active": mode == "gaming",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    timeout=1.5,
                )
            except Exception:
                pass

        threading.Thread(target=_push, name="ai-server-mode-sync", daemon=True).start()

    def set_mode(self, mode: str, source: str = "status_api") -> dict[str, Any]:
        normalized = mode.strip().lower()
        if normalized not in {"active", "background", "gaming", "sleep"}:
            raise ValueError(f"Modalità non valida: {mode}")

        self.discovery_engine.set_mode(normalized)
        if hasattr(self.control_center, "set_runtime_mode"):
            self.control_center.set_runtime_mode(normalized, source=source)
        elif self.event_bus is not None:
            self.event_bus.publish(
                "system.mode.changed",
                {"mode": normalized, "source": source},
            )
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        proc = psutil.Process(os.getpid())
        cc_status = (
            self.control_center.status(refresh=False)
            if hasattr(self.control_center, "status")
            else {}
        )
        current_mode = cc_status.get("runtime_mode", "background")
        gaming_info = self.gaming_detector.status_snapshot()
        discovery_info = self.discovery_engine.status()
        return {
            "service": "AI-LAB-Studio-Background",
            "status": "running" if not self._stop_event.is_set() else "stopping",
            "headless": True,
            "pid": os.getpid(),
            "cpu_priority": self.cpu_priority_label,
            "memory_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
            "started_at": self.started_at,
            "runtime_mode": current_mode,
            "cognitive_cycle_suspended": bool(
                cc_status.get("cycle_suspended", current_mode in ("gaming", "sleep"))
            ),
            "resource_discovery_suspended": bool(discovery_info.get("suspended", False)),
            "gaming_detection": gaming_info,
            "resource_discovery": discovery_info,
            "control_center": cc_status,
            "ai_server": self._probe_ai_server(),
        }

    def _start_status_api(self) -> None:
        if not self.api_enabled:
            return
        manager = self

        class StatusHandler(BaseHTTPRequestHandler):
            def _send_json(self, code: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                if path in ("/", "/status", "/api/status"):
                    self._send_json(200, manager.get_status())
                elif path == "/health":
                    self._send_json(200, {"status": "ok", "mode": manager.get_status()["runtime_mode"]})
                elif path == "/gaming":
                    self._send_json(200, manager.gaming_detector.status_snapshot())
                elif path == "/discovery/status":
                    self._send_json(200, manager.discovery_engine.status())
                elif path == "/discovery/resources":
                    kind = (query.get("kind") or [None])[0]
                    limit_raw = (query.get("limit") or ["200"])[0]
                    try:
                        limit = int(limit_raw)
                    except ValueError:
                        limit = 200
                    items = manager.discovery_engine.list_resources(kind=kind, limit=limit)
                    self._send_json(200, {"count": len(items), "resources": items})
                else:
                    self._send_json(404, {"error": "not_found", "path": path})

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                path = parsed.path
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"

                if path in ("/mode", "/runtime/mode"):
                    try:
                        payload = json.loads(raw.decode("utf-8")) if raw else {}
                        new_mode = str(payload.get("mode", "")).strip()
                        updated = manager.set_mode(new_mode, source="http_api")
                        self._send_json(200, updated)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                    except Exception as exc:
                        self._send_json(500, {"error": str(exc)})
                elif path == "/discovery/scan":
                    try:
                        payload = json.loads(raw.decode("utf-8")) if raw else {}
                        force = bool(payload.get("force", False))
                        scan_res = manager.discovery_engine.scan_now(force=force)
                        self._send_json(200, scan_res)
                    except Exception as exc:
                        self._send_json(500, {"error": str(exc)})
                else:
                    self._send_json(404, {"error": "not_found", "path": path})

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
                logger.debug("StatusAPI: " + format, *args)

        self._httpd = ThreadingHTTPServer((self.api_host, self.api_port), StatusHandler)
        self._api_thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="status-api-server",
            daemon=True,
        )
        self._api_thread.start()
        logger.info("Status API attiva su http://%s:%d/status", self.api_host, self.api_port)

    def start(self) -> None:
        if hasattr(self.control_center, "start"):
            self.control_center.start()

        default_mode = str(self.config.get("runtime", {}).get("default_mode", "background"))
        self.set_mode(default_mode, source="bootstrap")
        self.gaming_detector.start_watcher()
        self.discovery_engine.start()
        self._start_status_api()

        logger.info(
            "Bootstrap in background con Resource Discovery Engine avviato (PID=%d, priority=%s)",
            os.getpid(),
            self.cpu_priority_label,
        )

    def wait_forever(self) -> None:
        while not self._stop_event.is_set():
            self._stop_event.wait(1.0)

    def stop(self) -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        logger.info("Arresto servizio background AI-LAB Studio...")
        self.discovery_engine.stop()
        self.gaming_detector.stop_watcher()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if hasattr(self.control_center, "stop"):
            self.control_center.stop()
        if hasattr(self.context, "close"):
            self.context.close()


def _configure_logging() -> None:
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "background_runtime.log", encoding="utf-8"),
        ],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI-LAB Studio Background Runtime & Resource Discovery")
    parser.add_argument("--config", type=str, default=None, help="Percorso runtime_modes.json")
    parser.add_argument(
        "--ai-server",
        type=str,
        default=None,
        metavar="URL",
        help="URL base del server AI (default: http://127.0.0.1:8000)",
    )
    parser.add_argument("--host", type=str, default=None, help="Host API di stato locale")
    parser.add_argument("--port", type=int, default=None, help="Porta API di stato locale (default 8765)")
    parser.add_argument(
        "--mode",
        choices=("active", "background", "gaming", "sleep"),
        default=None,
        help="Modalità iniziale; sovrascrive il default del file di configurazione",
    )
    parser.add_argument("--gui", action="store_true", help="Avvia opzionalmente anche la finestra Qt")
    args = parser.parse_args(argv)

    _configure_logging()
    manager = BackgroundRuntimeManager(
        config_path=args.config,
        ai_server_url=args.ai_server,
        api_host=args.host,
        api_port=args.port,
    )

    def _handle_sig(_signum: int, _frame: Any) -> None:
        manager.stop()

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    manager.start()

    if args.mode is not None:
        try:
            manager.set_mode(args.mode, source="cli")
        except ValueError as exc:
            parser.error(str(exc))

    if args.gui:
        from PySide6.QtWidgets import QApplication
        from ui.main_window import MainWindow

        qt_app = QApplication(sys.argv)
        window = MainWindow(context=manager.context)
        window.show()
        exit_code = qt_app.exec()
        manager.stop()
        return exit_code

    try:
        manager.wait_forever()
    finally:
        manager.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
