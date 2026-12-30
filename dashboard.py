"""
AI-LAB-V5
Dashboard locale di monitoraggio

Dashboard indipendente per:
- Monitoraggio CPU
- Monitoraggio RAM
- Verifica AI-Server
- Stato applicazione

Avvio:
    python dashboard.py
"""

import os
import socket
from datetime import datetime

import psutil
import uvicorn
import json
from pathlib import Path
from urllib.request import urlopen

from fastapi import FastAPI
from fastapi.responses import HTMLResponse


# =====================================================
# CONFIGURAZIONE
# =====================================================

DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = int(os.getenv("AI_LAB_DASHBOARD_PORT", "8780"))

AI_SERVER_HOST = os.getenv(
    "AI_SERVER_HOST",
    "127.0.0.1"
)

AI_SERVER_PORT = int(
    os.getenv("AI_SERVER_PORT", "8000")
)


app = FastAPI(
    title="AI-LAB-V5 Dashboard",
    version="1.0.0"
)


# =====================================================
# MONITORAGGIO SERVER
# =====================================================

def check_server(host, port):
    """Controlla se una porta TCP Ã¨ raggiungibile."""

    try:
        with socket.create_connection(
            (host, port),
            timeout=1
        ):
            return True

    except (OSError, TimeoutError):
        return False


# =====================================================
# MONITORAGGIO RISORSE
# =====================================================

def get_system_status():

    memory = psutil.virtual_memory()

    cpu = psutil.cpu_percent(interval=0.1)

    server_online = check_server(
        AI_SERVER_HOST,
        AI_SERVER_PORT
    )

    cognitive = {"status": "not_available"}
    try:
        with urlopen(f"http://{AI_SERVER_HOST}:{AI_SERVER_PORT}/runtime/cognitive-report", timeout=2) as response:
            cognitive = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        cognitive = {"status": "offline", "error": str(exc)}
    gaming = {"active": False}
    gaming_path = Path(__file__).resolve().parent / "data" / "gaming_status.json"
    try:
        if gaming_path.exists(): gaming = json.loads(gaming_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {
        "application": "AI-LAB-V5",
        "dashboard": "online",
        "server": (
            "reachable"
            if server_online
            else "offline"
        ),
        "server_host": AI_SERVER_HOST,
        "server_port": AI_SERVER_PORT,
        "cpu_percent": cpu,
        "ram_percent": memory.percent,
        "ram_total_gb": round(
            memory.total / (1024 ** 3), 2
        ),
        "ram_used_gb": round(
            memory.used / (1024 ** 3), 2
        ),
        "cognitive_report": cognitive,
        "gaming_mode": gaming,
        "timestamp": datetime.now().isoformat()
    }


# =====================================================
# API
# =====================================================

@app.get("/api/status")
def api_status():

    return get_system_status()


@app.get("/health")
def health():

    return {
        "status": "ok",
        "service": "dashboard"
    }


# =====================================================
# INTERFACCIA WEB
# =====================================================

HTML = """
<!DOCTYPE html>
<html lang="it">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1">

<title>AI-LAB-V5 Dashboard</title>

<style>

body {
    background: #101827;
    color: white;
    font-family: Arial, sans-serif;
    margin: 0;
    padding: 30px;
}

h1 {
    color: #38bdf8;
}

.container {
    max-width: 1100px;
    margin: auto;
}

.grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit, minmax(220px, 1fr));
    gap: 20px;
}

.card {
    background: #1e293b;
    padding: 25px;
    border-radius: 12px;
}

.value {
    font-size: 30px;
    color: #38bdf8;
}

.online {
    color: #22c55e;
}

.offline {
    color: #ef4444;
}

.progress {
    width: 100%;
    height: 12px;
    background: #334155;
    border-radius: 8px;
    overflow: hidden;
}

.bar {
    height: 100%;
    background: #38bdf8;
    width: 0%;
    transition: width .4s;
}

small {
    color: #94a3b8;
}

</style>

</head>

<body>

<div class="container">

<h1>AI-LAB-V5 Control Dashboard</h1>

<p>Monitoraggio locale del sistema</p>

<div class="grid">

<div class="card">
<h3>Dashboard</h3>
<div class="value online" id="dashboard">
Connessione...
</div>
</div>

<div class="card">
<h3>AI-Server</h3>
<div class="value" id="server">
Controllo...
</div>
<small id="serverAddress"></small>
</div>

<div class="card">
<h3>CPU</h3>
<div class="value" id="cpu">0%</div>
<div class="progress">
<div class="bar" id="cpuBar"></div>
</div>
</div>

<div class="card">
<h3>Memoria RAM</h3>
<div class="value" id="ram">0%</div>
<div class="progress">
<div class="bar" id="ramBar"></div>
</div>
<p id="ramDetail"></p>
</div>

</div>

<p>
<small id="updated">
Aggiornamento in corso...
</small>
</p>

</div>

<script>

function setText(id, value) {
    document.getElementById(id).textContent = value;
}

function setProgress(id, value) {
    const percent = Math.max(
        0,
        Math.min(100, Number(value) || 0)
    );

    document.getElementById(id).style.width =
        percent + "%";
}

async function updateDashboard() {

    try {

        const response = await fetch(
            "/api/status",
            {cache: "no-store"}
        );

        if (!response.ok) {
            throw new Error("Errore HTTP " + response.status);
        }

        const data = await response.json();

        setText("dashboard", "ONLINE");

        const server = document.getElementById("server");

        if (data.server === "reachable") {
            server.textContent = "RAGGIUNGIBILE";
            server.className = "value online";
        } else {
            server.textContent = "OFFLINE";
            server.className = "value offline";
        }

        setText(
            "serverAddress",
            data.server_host + ":" + data.server_port
        );

        setText("cpu", data.cpu_percent + "%");
        setText("ram", data.ram_percent + "%");

        setProgress("cpuBar", data.cpu_percent);
        setProgress("ramBar", data.ram_percent);

        setText(
            "ramDetail",
            data.ram_used_gb +
            " GB / " +
            data.ram_total_gb +
            " GB"
        );

        setText(
            "updated",
            "Ultimo aggiornamento: " +
            new Date(data.timestamp).toLocaleString("it-IT")
        );

    } catch (error) {

        setText("dashboard", "NON DISPONIBILE");

        setText(
            "updated",
            "Errore di comunicazione: " + error.message
        );
    }
}

updateDashboard();

setInterval(() => {
    if (!document.hidden) updateDashboard();
}, 10000);

document.addEventListener("visibilitychange", () => {
    if (!document.hidden) updateDashboard();
});

</script>

</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def dashboard():

    return HTML


# =====================================================
# AVVIO
# =====================================================

if __name__ == "__main__":

    print("AI-LAB-V5 Dashboard")

    print(
        f"Dashboard: "
        f"http://{DASHBOARD_HOST}:{DASHBOARD_PORT}"
    )

    uvicorn.run(
        app,
        host=DASHBOARD_HOST,
        port=DASHBOARD_PORT,
        log_level="info"
    )
