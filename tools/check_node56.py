"""Diagnostica rapida di rete per Node56 (ping TCP + HTTP /status)."""
from __future__ import annotations

import os
import socket
import sys
from urllib.parse import urlparse
import requests


def main() -> int:
    url = os.getenv("AI_LAB_NODE56_URL", "http://192.168.1.56:8000").rstrip("/")
    timeout = float(os.getenv("AI_LAB_NODE_TIMEOUT", "3"))
    parsed = urlparse(url)
    host = parsed.hostname or "192.168.1.56"
    port = parsed.port or 8000

    print(f"== Diagnostica Node56: {url} (timeout={timeout}s)")
    try:
        with socket.create_connection((host, port), timeout=timeout):
            print(f"  [OK] Porta TCP {host}:{port} raggiungibile")
    except OSError as exc:
        print(f"  [KO] Porta TCP {host}:{port} NON raggiungibile: {exc}")
        print("  Verifica: PC Node56 acceso, servizio worker avviato e firewall aperto sulla porta 8000.")
        print("  In alternativa imposta AI_LAB_NODE56_ENABLED=0 nel file .env.")
        return 1

    try:
        r = requests.get(f"{url}/status", timeout=timeout)
        print(f"  [OK] HTTP /status -> {r.status_code}")
        return 0 if r.ok else 1
    except requests.RequestException as exc:
        print(f"  [KO] Errore HTTP /status: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
