"""AI-LAB runtime launcher: startup checks, optional master loop, FastAPI server.

Run from the project root:  python -m runtime.ai_lab_runtime
Node role, host and port come from AI_LAB_NODE_ID / AI_LAB_HOST / AI_LAB_PORT (see .env.example).
"""
from __future__ import annotations

import importlib.util
import os
import socket
import sys
from datetime import datetime

import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MCP = os.path.join(ROOT, "projects", "MCP")
for _path in (ROOT, MCP):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from ai_lab_config import settings  # noqa: E402

LAB_STATUS = {"runtime": False, "ollama": False}


def banner() -> None:
    print("=" * 60)
    print(f"AI-LAB RUNTIME v{settings.version}  [{settings.node_id} / {settings.node_role}]")
    print("=" * 60)
    print(f"Boot Time : {datetime.now()}")
    print("=" * 60)


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def check_ollama() -> None:
    try:
        response = requests.get(f"{settings.ollama_url}/api/tags", timeout=settings.ollama_timeout)
        if response.status_code == 200:
            LAB_STATUS["ollama"] = True
            print("[OK] Ollama")
        else:
            print(f"[WARN] Ollama HTTP {response.status_code}")
    except requests.RequestException as exc:
        print(f"[WARN] Ollama : {exc}")


def startup_checks() -> None:
    LAB_STATUS["runtime"] = True
    print("[OK] Runtime")
    check_ollama()
    print()
    print("[ONLINE] AI-LAB READY" if all(LAB_STATUS.values()) else "[DEGRADED] AI-LAB (Ollama non raggiungibile)")


def load_master_loop():
    path = os.path.join(ROOT, "runtime", "master_loop.py")
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("master_loop", path)
    if not (spec and spec.loader):
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MasterLoop


def start_master_loop() -> None:
    try:
        from runtime.loop_control import controller  # shared with /control/loop
        controller.start()
    except Exception as exc:  # the API must stay up even if the loop cannot start
        print(f"[MASTER LOOP ERROR] {exc}")


def main() -> int:
    if port_in_use(settings.port):
        print(f"[INFO] AI-LAB già avviato sulla porta {settings.port}")
        return 0
    banner()
    startup_checks()
    if os.getenv("AI_LAB_MASTER_LOOP_ENABLED", "1") == "1":
        print("\nStarting Master Loop...\n")
        start_master_loop()
    print(f"Starting AI-LAB API on {settings.host}:{settings.port} ...\n")
    import uvicorn
    from server.app import app  # NB: "from server import app" would import the module, not the FastAPI app

    uvicorn.run(app, host=settings.host, port=settings.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
