"""Avvio del Control Center come servizio residente.

    python -m src.control_center [--host 127.0.0.1] [--port 8765] [--ollama-url URL]
                                 [--db-path PATH] [--interval 30] [--token SECRET]

Eseguire dalla root del repository. Ctrl+C (o SIGTERM / CTRL_BREAK su Windows) ferma il servizio.
Il token può essere passato anche con la variabile d'ambiente CONTROL_CENTER_TOKEN.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading

from .bootstrap import build_control_center
from .dashboard_api import DEFAULT_HOST, DEFAULT_PORT, create_server
from .ollama_client import DEFAULT_BASE_URL


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="control_center", description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--ollama-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--db-path", default=None)
    parser.add_argument("--interval", type=float, default=30.0, help="secondi tra i controlli di salute")
    parser.add_argument("--token", default=os.environ.get("CONTROL_CENTER_TOKEN"))
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args(argv)

    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("control_center")

    if args.host not in {"127.0.0.1", "localhost", "::1"} and not args.token:
        log.error("Bind su %s senza --token: rifiutato (l'API modifica lo stato). Usare --token.", args.host)
        return 2

    center = build_control_center(args.db_path, args.ollama_url, args.interval)
    server = create_server(center, args.host, args.port, args.token)
    stop = threading.Event()

    def _request_stop(signum: int, _frame: object) -> None:
        log.info("Segnale %s ricevuto: arresto in corso", signum)
        stop.set()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):  # SIGBREAK esiste solo su Windows
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _request_stop)

    center.start()
    thread = threading.Thread(target=server.serve_forever, name="cc-http", daemon=True)
    thread.start()
    log.info("Control Center in ascolto su http://%s:%d/api/health", *server.server_address[:2])
    try:
        while not stop.wait(0.5):
            pass
    finally:
        server.shutdown()
        server.server_close()
        center.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
