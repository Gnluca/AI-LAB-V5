"""Runner standalone invisibile per AI-LAB Resource Discovery Engine (porta 8765)."""

from __future__ import annotations

import ctypes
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

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from resource_discovery import ResourceCycle, ResourceDiscoveryEngine, engine_state  # noqa: E402


def _hide_console() -> None:
    if os.name != "nt":
        return
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = k32.GetConsoleWindow()
        if hwnd:
            u32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def _setup_logger() -> logging.Logger:
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_dir / "resource_discovery_service.log", encoding="utf-8")],
    )
    return logging.getLogger("ai_lab.discovery_runner")


def main() -> int:
    _hide_console()
    os.chdir(PROJECT_ROOT)
    os.environ["AI_LAB_HEADLESS"] = "1"
    logger = _setup_logger()

    cfg_path = PROJECT_ROOT / "resource_discovery" / "service_config.json"
    cfg: dict[str, Any] = {}
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    rt_cfg = cfg.get("runtime", {})
    api_cfg = rt_cfg.get("status_api", {})
    host = str(api_cfg.get("host", "127.0.0.1"))
    port = int(api_cfg.get("port", 8765))

    proc = psutil.Process(os.getpid())
    try:
        if os.name == "nt":
            proc.nice(getattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000))
    except Exception:
        pass

    cycle = ResourceCycle(state_store=engine_state.state_store, config=cfg)
    engine = ResourceDiscoveryEngine(config=cfg, base_dir=PROJECT_ROOT)
    cycle.start_background()
    engine.start()

    started_at = datetime.now(timezone.utc).isoformat()
    stop_event = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path in ("/api/health", "/health"):
                self._send(200, {"status": "ok", "service": "AILABResourceDiscovery", "started_at": started_at})
            elif parsed.path in ("/api/status", "/status", "/"):
                self._send(
                    200,
                    {
                        "service": "AILABResourceDiscovery",
                        "pid": os.getpid(),
                        "started_at": started_at,
                        "cycle": cycle.status(),
                        "discovery": engine.status(),
                        "engine_state": engine_state.state_store.snapshot(),
                    },
                )
            elif parsed.path == "/discovery/status":
                self._send(200, {"discovery": engine.status(), "cycle": cycle.status()})
            elif parsed.path == "/discovery/resources":
                kind = (qs.get("kind") or [None])[0]
                limit = int((qs.get("limit") or ["200"])[0])
                items = engine.list_resources(kind=kind, limit=limit)
                self._send(200, {"count": len(items), "resources": items})
            else:
                self._send(404, {"error": {"code": "not_found", "message": f"Risorsa inesistente: {parsed.path}"}})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/discovery/scan":
                c_res = cycle.step()
                s_res = engine.scan_now(force=True)
                self._send(200, {"scan": s_res, "cycle": c_res})
            else:
                self._send(404, {"error": {"code": "not_found", "message": f"Risorsa inesistente: {parsed.path}"}})

        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            logger.debug("HTTP: " + fmt, *args)

    httpd = ThreadingHTTPServer((host, port), Handler)
    srv_thread = threading.Thread(target=httpd.serve_forever, name="discovery-http-8765", daemon=True)
    srv_thread.start()
    logger.info("AI-LAB Resource Discovery Engine avviato in background su http://%s:%d", host, port)

    def _on_sig(_s: int, _f: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _on_sig)
    signal.signal(signal.SIGTERM, _on_sig)

    try:
        while not stop_event.is_set():
            stop_event.wait(1.0)
    finally:
        logger.info("Arresto AI-LAB Resource Discovery Engine...")
        cycle.stop_background()
        engine.stop()
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
