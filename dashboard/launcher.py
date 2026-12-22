"""AI-LAB: un solo avvio per API, dashboard, chat, worker, Master Loop e Ollama.

    python launcher.py            avvia tutto
    python launcher.py --check    controlla configurazione e dipendenze, poi esce

La configurazione viene letta da .env (vedi .env.example); le variabili di
ambiente gia' impostate hanno la precedenza.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
NODE_IPS = {"192.168.1.41": "node41", "192.168.1.56": "node56"}


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            value = value.strip().strip('"').strip("'")
            if value:
                os.environ.setdefault(key.strip(), value)


def local_ips() -> set[str]:
    try:
        return set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        return set()


def detect_node() -> None:
    """Pick the node profile from this computer's address, unless configured."""
    node = os.environ.get("AI_LAB_NODE_ID") or next(
        (NODE_IPS[ip] for ip in local_ips() if ip in NODE_IPS), "node41")
    os.environ["AI_LAB_NODE_ID"] = node
    os.environ.setdefault("AI_LAB_NODE_ROLE", "secondary" if node == "node56" else "primary")
    if node == "node56":
        os.environ.setdefault("AI_LAB_HOST", "0.0.0.0")


def validate_config(env: dict[str, str]) -> list[str]:
    errors = []
    for key, low, high in (("AI_LAB_PORT", 1, 65535), ("AI_LAB_CYCLE_INTERVAL", 1, 86400)):
        value = env.get(key)
        if value and not (value.isdigit() and low <= int(value) <= high):
            errors.append(f"{key}={value}: atteso un numero tra {low} e {high}")
    for key in ("OLLAMA_URL", "AI_LAB_NODE56_URL", "AI_LAB_PRIMARY_URL"):
        value = env.get(key)
        if value and (urlsplit(value).scheme not in ("http", "https") or not urlsplit(value).hostname):
            errors.append(f"{key}={value}: URL non valido")
    if env.get("AI_LAB_NODE_ID", "node41").lower() not in ("node41", "node56"):
        errors.append("AI_LAB_NODE_ID deve essere node41 o node56")
    return errors


def missing_modules() -> list[str]:
    return [m for m in ("fastapi", "uvicorn", "requests", "psutil", "pydantic")
            if importlib.util.find_spec(m) is None]


def answers(url: str) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=2):
            return True
    except OSError:
        return False


def start_ollama() -> None:
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    if answers(url + "/api/tags"):
        print("[OK] Ollama gia' attivo")
        return
    program = shutil.which("ollama")
    if not program or urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
        print("[AVVISO] Ollama non raggiungibile: la chat non rispondera'")
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags)
    print("[OK] Avviato 'ollama serve'")


def open_when_ready(base: str) -> None:
    for _ in range(60):
        if answers(base + "/health"):
            webbrowser.open(base + "/dashboard/")
            return
        time.sleep(1)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    os.chdir(ROOT)
    load_env(ROOT / ".env")
    detect_node()
    errors = validate_config(dict(os.environ))
    errors += [f"dipendenza mancante: {m} (eseguire install.bat)" for m in missing_modules()]
    if errors:
        print("Configurazione non valida:", *errors, sep="\n - ")
        return 1
    host = os.environ.get("AI_LAB_HOST", "127.0.0.1")
    port = int(os.environ.get("AI_LAB_PORT") or 8000)
    address = os.environ["AI_LAB_NODE_ID"]
    shown = next((ip for ip, node in NODE_IPS.items() if node == address and ip in local_ips()), "127.0.0.1")
    base = f"http://{shown if host != '127.0.0.1' else host}:{port}"
    print(f"Nodo {address} - dashboard: {base}/dashboard/")
    if host != "127.0.0.1" and not os.environ.get("AI_LAB_API_TOKEN"):
        print("[AVVISO] In rete senza AI_LAB_API_TOKEN: chi raggiunge la porta puo' usare le azioni")
    if "--check" in args:
        print("[OK] Configurazione e dipendenze")
        return 0
    start_ollama()
    if os.environ.get("AI_LAB_OPEN_BROWSER", "1") == "1":
        threading.Thread(target=open_when_ready, args=(base,), daemon=True).start()
    sys.path.insert(0, str(ROOT))
    from runtime.ai_lab_runtime import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
