"""AI-LAB Runtime entrypoint.

Modalita':
  * PRODUZIONE  - porta 8000 (default, comportamento invariato)
  * STAGING     - qualsiasi altra porta (es. 8001), isolata dalla produzione:
                  dati copiati in una cartella separata, Master Loop spento
                  (salvo AI_LAB_MASTER_LOOP=1), bind solo su 127.0.0.1.

Uso:
  python runtime/ai_lab_runtime.py                 # produzione, porta 8000
  python runtime/ai_lab_runtime.py --port 8001     # staging
  set AI_LAB_PORT=8001 && python runtime/ai_lab_runtime.py

Variabili d'ambiente: AI_LAB_PORT, AI_LAB_HOST, AI_LAB_MASTER_LOOP,
AI_LAB_DATA_DIR / AI_LAB_STATE_DIR / AI_LAB_PROFILE (impostate in automatico
in staging; lette da server, master_loop e cognitive_core).
"""
from datetime import datetime
import argparse
import importlib.util
import os
import shutil
import socket
import sys
import threading

import requests
import uvicorn

PROD_PORT = 8000

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MCP = os.path.join(ROOT, "projects", "MCP")

for p in [ROOT, MCP]:
    if p not in sys.path:
        sys.path.insert(0, p)

MASTER_LOOP_PATH = os.path.join(ROOT, "runtime", "master_loop.py")

LAB_STATUS = {"runtime": False, "ollama": False}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="AI-LAB Runtime")
    parser.add_argument("--port", type=int,
                        default=int(os.getenv("AI_LAB_PORT", str(PROD_PORT))),
                        help="porta di ascolto (default 8000 = produzione)")
    parser.add_argument("--host", default=os.getenv("AI_LAB_HOST"),
                        help="indirizzo di bind (default: 0.0.0.0 in produzione, 127.0.0.1 in staging)")
    parser.add_argument("--master-loop", dest="master_loop", choices=["0", "1"],
                        default=os.getenv("AI_LAB_MASTER_LOOP"),
                        help="forza Master Loop acceso/spento (default: on in produzione, off in staging)")
    return parser.parse_args(argv)


def port_in_use(port, host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def prepare_staging_data(port):
    """Crea una copia isolata dei dati di produzione (sola lettura sull'origine).

    Compatibile con i profili V5: se AI_LAB_STATE_DIR e' gia' impostata
    (es. data/staging) viene usata come cartella di staging. Imposta anche
    AI_LAB_PROFILE=staging, cosi' master_loop e cognitive_core scrivono
    solo li' e non toccano mai <root>/data.
    """
    prod_data = os.path.realpath(os.path.join(ROOT, "data"))
    staging = os.path.realpath(os.getenv("AI_LAB_STATE_DIR")
                               or os.path.join(ROOT, f"data_staging_{port}"))
    if staging == prod_data:
        raise SystemExit(f"[ERRORE] la cartella di staging coincide con i dati di produzione: {staging}")
    os.environ["AI_LAB_PROFILE"] = "staging"
    os.environ["AI_LAB_DATA_DIR"] = staging
    os.environ["AI_LAB_STATE_DIR"] = staging
    if not os.path.isdir(staging):
        os.makedirs(staging)
        # Niente lock/pid/stato gaming della produzione e niente cartelle di staging annidate.
        skip = shutil.ignore_patterns("*.lock", "*.pid", "*.tmp", "gaming_status.json",
                                      "staging", "data_staging_*")
        for src, dst in ((os.path.join(ROOT, "data"), staging),
                         (os.path.join(ROOT, "server", "data"), os.path.join(staging, "server"))):
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True, ignore=skip)
        print(f"[STAGING] dati copiati in {staging}")
    else:
        print(f"[STAGING] dati esistenti riutilizzati: {staging}")
    return staging


def load_master_loop():
    if not os.path.exists(MASTER_LOOP_PATH):
        return None
    spec = importlib.util.spec_from_file_location("master_loop", MASTER_LOOP_PATH)
    if spec and spec.loader:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.MasterLoop
    return None


def load_app():
    try:
        from server.app import app  # entrypoint canonico (stesso del launcher)
    except ImportError:
        from server import app
    return app


def banner(mode, host, port):
    print("=" * 60)
    print("AI-LAB RUNTIME v6.3")
    print("=" * 60)
    print(f"Modo      : {mode}")
    print(f"Bind      : {host}:{port}")
    print(f"Boot Time : {datetime.now()}")
    print("=" * 60)


def check_ollama():
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=3)
        if r.status_code == 200:
            LAB_STATUS["ollama"] = True
            print("[OK] Ollama")
        else:
            print("[WARN] Ollama")
    except Exception as e:
        print(f"[WARN] Ollama : {e}")


def startup_checks():
    LAB_STATUS["runtime"] = True
    print("[OK] Runtime")
    check_ollama()
    print()
    if all(LAB_STATUS.values()):
        print("[ONLINE] AI-LAB READY")
    else:
        print("[DEGRADED] AI-LAB")


def start_master_loop(master_loop_cls):
    try:
        if master_loop_cls is None:
            print("[MASTER LOOP] modulo non presente nel checkout; loop disabilitato")
            return
        master_loop_cls().run()
    except Exception as e:
        print(f"[MASTER LOOP ERROR] {e}")


def main(argv=None):
    args = parse_args(argv)
    port = args.port
    staging = port != PROD_PORT
    host = args.host or ("127.0.0.1" if staging else "0.0.0.0")
    loop_enabled = (args.master_loop == "1") if args.master_loop is not None else (not staging)

    if port_in_use(port):
        print(f"[INFO] AI-LAB gia' avviato sulla porta {port}")
        return 0

    # Deve avvenire PRIMA dell'import di server e master_loop (leggono l'env all'import).
    if staging:
        prepare_staging_data(port)

    # Con l'app V5 il Master Loop e' gestito dal lifespan di server.app: la
    # variabile deve essere impostata PRIMA dell'import dell'app.
    os.environ["AI_LAB_MASTER_LOOP_ENABLED"] = "1" if loop_enabled else "0"
    app = load_app()
    app_manages_loop = hasattr(sys.modules.get("server.app"), "ai_lab_lifespan")
    master_loop_cls = load_master_loop() if (loop_enabled and not app_manages_loop) else None

    banner("STAGING" if staging else "PRODUZIONE", host, port)
    startup_checks()

    print()
    if loop_enabled and app_manages_loop:
        print("[MASTER LOOP] gestito dall'app V5 (lifespan di server.app)")
    elif loop_enabled:
        print("Starting Master Loop...")
        print()
        threading.Thread(target=start_master_loop, args=(master_loop_cls,), daemon=True).start()
    else:
        print("[MASTER LOOP] disabilitato in staging (AI_LAB_MASTER_LOOP=1 per attivarlo)")

    print("Starting AI-LAB API...")
    print()
    uvicorn.run(app, host=host, port=port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
