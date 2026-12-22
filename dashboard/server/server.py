"""AI-LAB FastAPI entry point.

Route policy: one active registration per public path. Historical duplicate
implementations are retained only as documented inactive references.
"""
from __future__ import annotations

import hmac
import json
import os
import shutil
import socket
import sys
import re
import time
from urllib.parse import urlsplit
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError

from runtime.knowledge_service import REGISTRY_FILE, get_stats, load_registry
from ai_lab_config import settings
from server.security import is_local, make_write_guard, token_matches

try:
    import psutil
except ModuleNotFoundError:  # optional in the minimal checkout
    class _PsutilFallback:
        @staticmethod
        def cpu_percent(interval=None):
            return 0.0

        @staticmethod
        def virtual_memory():
            class Memory:
                percent = 0.0
                total = 0
            return Memory()

        @staticmethod
        def disk_usage(path):
            return shutil.disk_usage(path)

        @staticmethod
        def boot_time():
            return time.time()

        @staticmethod
        def cpu_count():
            return os.cpu_count() or 1

    psutil = _PsutilFallback()

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
# Data and registries live in the project root (data/, registry/, framework/config/);
# the conversation memory keeps its historical location server/data/memory.json.
DATA_DIR = ROOT_DIR / "data"
REGISTRY_DIR = ROOT_DIR / "registry"
CONFIG_DIR = ROOT_DIR / "framework" / "config"
AGENDA_FILE = ROOT_DIR / "agenda" / "agenda.json"
KNOWLEDGE_REGISTRY = REGISTRY_FILE
MEMORY_FILE = BASE_DIR / "data" / "memory.json"
DATA_DIR.mkdir(parents=True, exist_ok=True)
MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
_STARTED_AT = time.time()
_AGENT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

LAB_NAME = "AI-LAB"
LAB_VERSION = settings.version
PRIMARY_NODE, PRIMARY_IP = "node41", "192.168.1.41"
LEGACY_NODE, LEGACY_IP = "node56", "192.168.1.56"
OLLAMA_MODEL = "llama3.1"


class Prompt(BaseModel):
    text: str


class FactoryRequest(BaseModel):
    name: str
    type: str


class HealthMonitor:
    @staticmethod
    def runtime_metrics() -> dict[str, Any]:
        cpu = round(psutil.cpu_percent(interval=None), 1)
        ram = round(psutil.virtual_memory().percent, 1)
        disk_usage = psutil.disk_usage(Path.cwd().anchor or os.sep)
        disk_percent = getattr(disk_usage, "percent", (disk_usage.used / disk_usage.total * 100) if disk_usage.total else 0)
        disk = round(disk_percent, 1)
        return {"cpu": cpu, "ram": ram, "disk": disk,
                "uptime": max(0, int(time.time() - psutil.boot_time())),
                "runtime_status": "healthy" if cpu < 90 and ram < 90 and disk < 95 else "degraded"}


_health_monitor = HealthMonitor()


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def _memory() -> list[dict[str, Any]]:
    return _read_json(MEMORY_FILE, []) or []


def save_memory(prompt: str, response: str, source: str, category: str, tags: str) -> None:
    records = _memory()
    records.append({"prompt": prompt, "response": response, "source": source,
                    "category": category, "tags": tags,
                    "created_at": datetime.now(timezone.utc).isoformat()})
    _write_json(MEMORY_FILE, records)


def list_memory() -> list[dict[str, Any]]:
    return _memory()


def search_memory(query: str) -> list[dict[str, Any]]:
    query = query.lower()
    return [record for record in _memory() if query in json.dumps(record, ensure_ascii=False).lower()]


def knowledge_registry() -> dict[str, Any]:
    return load_registry()


def knowledge_records() -> list[dict[str, Any]]:
    registry = knowledge_registry()
    records: list[dict[str, Any]] = []
    for key in ("systems", "nodes", "services", "agents", "projects", "goals"):
        records.extend(registry.get(key, []) or [])
    return records


def knowledge_stats() -> dict[str, int]:
    return get_stats()


def ollama_status() -> tuple[str, str]:
    try:
        response = requests.get(f"{settings.ollama_url}/api/tags", timeout=settings.ollama_timeout)
        models = response.json().get("models", []) if response.status_code == 200 else []
        return "online", (models[0].get("name", OLLAMA_MODEL) if models else OLLAMA_MODEL)
    except (OSError, requests.RequestException, ValueError):
        return "offline", "unknown"


def node_identity() -> dict[str, Any]:
    """Identity this process answers with on ``GET /``. It is only emitted while the process is alive."""
    return {"service": LAB_NAME, "node_id": settings.node_id, "role": settings.node_role,
            "status": "online", "version": LAB_VERSION, "hostname": socket.gethostname(),
            "port": settings.port, "uptime_seconds": int(time.time() - _STARTED_AT),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "primary_url": None if settings.node_role == "primary" else settings.primary_url,
            "endpoints": {"identity": "/", "health": "/health", "status": "/status", "docs": "/docs"}}


def probe_node(base_url: str, expected_node: str | None = None, timeout: float | None = None) -> dict[str, Any]:
    """Check a remote node through its root endpoint. "online" requires a valid AI-LAB identity."""
    url = base_url.rstrip("/") + "/"
    started = time.perf_counter()
    try:
        response = requests.get(url, timeout=timeout or settings.node_timeout,
                                headers={"Accept": "application/json"}, allow_redirects=False)
    except requests.RequestException as exc:
        return {"status": "offline", "url": url, "error": type(exc).__name__}
    latency = round((time.perf_counter() - started) * 1000, 1)
    base = {"url": url, "latency_ms": latency, "http_status": response.status_code}
    if response.status_code != 200:
        return {**base, "status": "error" if response.status_code >= 500 else "unverified"}
    try:
        data = response.json()
    except ValueError:
        return {**base, "status": "unverified", "error": "root did not return JSON"}
    if not isinstance(data, dict) or data.get("service") != LAB_NAME or data.get("status") != "online":
        return {**base, "status": "unverified", "error": "not an AI-LAB node"}
    if expected_node and str(data.get("node_id", "")).lower() != expected_node:
        return {**base, "status": "unverified", "node_id": data.get("node_id"),
                "error": f"expected {expected_node}"}
    return {**base, "status": "online", "node_id": data.get("node_id"), "role": data.get("role"),
            "version": data.get("version"), "uptime_seconds": data.get("uptime_seconds")}


def node_states() -> dict[str, dict[str, Any]]:
    """Live state of every known node; the local one is online by definition."""
    urls = {PRIMARY_NODE: settings.primary_url, LEGACY_NODE: settings.node56_url}
    states: dict[str, dict[str, Any]] = {}
    for node_id, url in urls.items():
        if node_id == settings.node_id:
            states[node_id] = {"status": "online", "url": url, "local": True}
        else:
            states[node_id] = probe_node(url, node_id)
    return states


def discover_network() -> dict[str, Any]:
    states = node_states()
    roles = ((PRIMARY_NODE, "PRIMARY"), (LEGACY_NODE, "LEGACY"))
    return {"agent": "NetworkAgent",
            "nodes": [{"ip": urlsplit(states[n].get("url", "")).hostname, "node_id": n, "role": r,
                       "status": states[n]["status"]} for n, r in roles]}


def audit_memory() -> dict[str, Any]:
    memory_count, knowledge_count = len(list_memory()), len(knowledge_records())
    return {"agent": "MemoryAgent", "memory_records": memory_count,
            "knowledge_records": knowledge_count,
            "coverage_percent": round((knowledge_count / memory_count) * 100, 2) if memory_count else 0,
            "status": "building"}


def scan_inventory() -> dict[str, Any]:
    assets = [{"path": str(path), "status": "active"} for path in (BASE_DIR, DATA_DIR, REGISTRY_DIR) if path.exists()]
    return {"agent": "InventoryAgent", "status": "online", "count": len(assets), "resources": assets}


def _registry(name: str, default: Any = None) -> Any:
    for folder in (REGISTRY_DIR, CONFIG_DIR):
        value = _read_json(folder / name)
        if value is not None:
            return value
    return default


app = FastAPI(title="AI LAB V6.2", dependencies=[Depends(make_write_guard(settings))])
app.add_middleware(CORSMiddleware, allow_origins=settings.cors, allow_credentials=True,
                   allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])


@app.get("/status")
def status() -> dict[str, Any]:
    ollama, model = ollama_status()
    metrics = _health_monitor.runtime_metrics()
    return {"status": "online", "service": LAB_NAME, "version": settings.version, "runtime": "online",
            "primary_node": PRIMARY_NODE, "secondary_node": LEGACY_NODE, "ollama": ollama,
            "model": model, "registry": "active", "cpu": metrics["cpu"], "ram": metrics["ram"], "disk": metrics["disk"]}


@app.get("/agenda")
def agenda_list() -> list[Any]:
    return _read_json(AGENDA_FILE, []) or []


@app.post("/agenda/run")
def run_agenda() -> list[dict[str, Any]]:
    return [{"goal": item.get("goal"), "status": "queued"} for item in agenda_list()]


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=20000)


class ChatRequest(Prompt):
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    model: str = Field(default="", max_length=128)
    include_status: bool = False


def lab_context() -> str:
    """Short live snapshot given to the chat model, so it can answer about the lab."""
    from runtime.loop_control import controller
    snapshot = {"metrics": _health_monitor.runtime_metrics(), "nodes": node_states(),
                "master_loop": controller.status(), "mpc": mpc_status(),
                "memory_records": len(list_memory()), "knowledge": knowledge_stats()}
    return ("Sei l'assistente di AI-LAB. Rispondi in italiano. Non puoi eseguire comandi: per le azioni "
            "indica i controlli della dashboard. Stato reale del server in questo momento (JSON):\n"
            + json.dumps(snapshot, ensure_ascii=False))


@app.get("/chat/models")
def chat_models() -> dict[str, Any]:
    """Models installed in Ollama, for the chat model selector."""
    try:
        response = requests.get(f"{settings.ollama_url}/api/tags", timeout=settings.ollama_timeout)
        response.raise_for_status()
        names = [m["name"] for m in response.json().get("models", [])]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return {"online": False, "default": settings.ollama_model, "models": []}
    return {"online": True, "default": settings.ollama_model, "models": names}


@app.post("/chat")
def chat(data: ChatRequest) -> dict[str, str]:
    """Send a prompt (with optional history) to the local Ollama model and persist the exchange."""
    prompt = data.text.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Il messaggio non può essere vuoto")
    model = data.model.strip() or settings.ollama_model
    messages = [{"role": "system", "content": lab_context()}] if data.include_status else []
    messages += [turn.model_dump() for turn in data.history]
    messages.append({"role": "user", "content": prompt})
    try:
        response = requests.post(
            f"{settings.ollama_url}/api/chat",
            json={"model": model, "messages": messages, "stream": False},
            timeout=max(120.0, settings.ollama_timeout * 20),
        )
        response.raise_for_status()
        payload = response.json()
        answer = str(payload.get("message", {}).get("content", "")).strip()
        if not answer:
            raise ValueError("Ollama ha restituito una risposta vuota")
    except requests.RequestException as exc:
        raise HTTPException(status_code=503, detail=f"Ollama non raggiungibile o modello non disponibile: {exc}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail=f"Risposta Ollama non valida: {exc}") from exc
    save_memory(prompt, answer, "Ollama", "conversation", f"chat,{model}")
    return {"response": answer, "model": model, "provider": "ollama"}


@app.get("/hardware")
def hardware() -> dict[str, Any]:
    metrics = _health_monitor.runtime_metrics()
    ollama, model = ollama_status()
    return {"cpu": metrics["cpu"], "ram": metrics["ram"], "disk": metrics["disk"], "status": "online", "ollama": ollama, "model": model}


@app.get("/models")
def models() -> Any:
    return _read_json(REGISTRY_DIR / "models_registry.json", []) or []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/runtime/health")
def runtime_health() -> dict[str, str]:
    return {"runtime": "online", "server": "online", "dashboard": "online", "status": "healthy"}


@app.get("/memory/list")
def memory_list_api() -> dict[str, Any]:
    records = list_memory()
    return {"count": len(records), "results": records}


@app.get("/memory/search")
def memory_search(q: str) -> dict[str, Any]:
    results = search_memory(q)
    return {"count": len(results), "results": results}


@app.get("/memory/test")
def memory_test() -> dict[str, str]:
    save_memory("Ollama usa la porta 11434", "Configurazione confermata", "AI-Server", "configurazione", "ollama,11434")
    return {"status": "saved"}


@app.get("/network/lab")
def network_lab() -> dict[str, Any]:
    states = node_states()
    node56_state = states[LEGACY_NODE]["status"]
    return {"laboratory": "AI LAB",
            "status": "online" if node56_state == "online" else "degraded",
            "primary_node": {"ip": PRIMARY_IP, "role": "PRIMARY", "memory": "centralized",
                             "status": states[PRIMARY_NODE]["status"]},
            "legacy_node": {"ip": LEGACY_IP, "role": "LEGACY", "status": node56_state},
            "services": {"ollama": "11434", "fastapi": str(settings.port), "model": OLLAMA_MODEL},
            "node_41": {"ip": PRIMARY_IP, "role": "primary", **states[PRIMARY_NODE]},
            "node_56": states[LEGACY_NODE]}


@app.get("/network/node56")
def network_node56() -> dict[str, Any]:
    """Live reachability of Node56 as seen from this node (never a static value)."""
    return {"node": LEGACY_NODE, **node_states()[LEGACY_NODE]}


class IdentityPayload(BaseModel):
    node: str = Field(min_length=1, max_length=64)
    role: str = Field(default="", max_length=64)
    framework: str = Field(default="", max_length=64)
    runtime: str = Field(default="", max_length=64)
    ip: str = Field(default="", max_length=64)


@app.post("/sync/identity")
def sync_identity(data: IdentityPayload, x_ai_lab_token: str | None = Header(default=None)) -> dict[str, str]:
    """Receive the identity pushed by the primary node (runtime/push_identity.py)."""
    if settings.node_token and not hmac.compare_digest(x_ai_lab_token or "", settings.node_token):
        raise HTTPException(status_code=401, detail="invalid node token")
    _write_json(DATA_DIR / "primary_identity.json",
                {**data.model_dump(), "received_at": datetime.now(timezone.utc).isoformat()})
    return {"status": "accepted", "node_id": settings.node_id, "received": data.node}


@app.get("/network/nodes")
def network_nodes() -> Any:
    return _read_json(REGISTRY_DIR / "nodes_registry.json", {"nodes": []})


@app.get("/network/scan")
def network_scan() -> dict[str, Any]:
    registry = _read_json(DATA_DIR / "nodes.json", {"administrator": "AI-LAB", "nodes": []}) or {}
    results = []
    for node in registry.get("nodes", []):
        if not node.get("enabled", True):
            continue
        if str(node.get("name", "")).lower() == settings.node_id:
            state = {"status": "online"}
        else:
            state = probe_node(f"http://{node.get('ip')}:{settings.port}", str(node.get("name", "")).lower())
        results.append({"name": node.get("name"), "ip": node.get("ip"), "role": node.get("role"),
                        "status": state["status"]})
    return {"administrator": registry.get("administrator"), "connected_nodes": len(results),
            "online_nodes": sum(item["status"] == "online" for item in results), "results": results}


@app.get("/knowledge/stats")
def knowledge_stats_route() -> dict[str, int]:
    return knowledge_stats()


@app.get("/knowledge/nodes")
def knowledge_nodes() -> list[Any]:
    return knowledge_registry().get("nodes", []) or []


@app.get("/knowledge/services")
def knowledge_services() -> list[Any]:
    return knowledge_registry().get("services", []) or []


@app.get("/knowledge/projects")
def knowledge_projects() -> list[Any]:
    return knowledge_registry().get("projects", []) or []


@app.get("/knowledge/goals")
def knowledge_goals() -> list[Any]:
    return knowledge_registry().get("goals", []) or []


@app.get("/knowledge/agents")
def knowledge_agents() -> list[Any]:
    return knowledge_registry().get("agents", []) or []


@app.get("/agent/memory/audit")
def memory_audit_route() -> dict[str, Any]:
    return audit_memory()


@app.get("/agent/network/discover")
def network_discover_route() -> dict[str, Any]:
    return discover_network()


@app.get("/agent/labmanager/governance")
def labmanager_governance() -> dict[str, Any]:
    path = BASE_DIR / "ARCHITETTURA.md"
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    return {"agent": "LabManager", "governance": content, "status": "active"}


@app.get("/agent/development/status")
def development_status() -> dict[str, str]:
    return {"agent": "DevelopmentAgent", "status": "online"}


@app.get("/agent/development/audit")
def development_audit() -> dict[str, Any]:
    return {"agent": "DevelopmentAgent", "status": "not_configured"}


@app.get("/agent/network/status")
def network_status() -> dict[str, Any]:
    return {"agent": "NetworkAgent", "status": "online", "nodes": discover_network()["nodes"]}


@app.get("/agent/hardware/status")
def hardware_status() -> dict[str, Any]:
    return {"agent": "HardwareAgent", "status": "online", "hardware": hardware()}


@app.get("/agent/memory/status")
def memory_agent_status() -> dict[str, Any]:
    return {"agent": "MemoryAgent", "status": "active", "records": len(list_memory())}


@app.get("/agent/memory/summary")
def memory_summary() -> dict[str, Any]:
    return {"agent": "MemoryAgent", "records": len(list_memory()), "message": "Memory operational"}


@app.get("/agent/labmanager/status")
def labmanager_status() -> dict[str, Any]:
    return {"agent": "LabManager", "status": "active", "health": "healthy", "active_agents": 6,
            "pending_tasks": 0, "runtime": "online", "memory_records": len(list_memory()), "primary_node": PRIMARY_IP}


@app.post("/agent/architect")
def architect_agent(data: Prompt) -> dict[str, str]:
    return {"response": "Obiettivo\nComponenti\nDatabase\nAPI\nRoadmap\n\nIdea: " + data.text}


@app.post("/factory/create")
def factory_create(data: FactoryRequest) -> dict[str, str]:
    if not _AGENT_NAME.fullmatch(data.name):
        raise HTTPException(status_code=422, detail="name must match [A-Za-z0-9][A-Za-z0-9_-]{0,63}")
    agent_dir = ROOT_DIR / "projects" / data.name
    agent_dir.mkdir(parents=True, exist_ok=True)
    _write_json(agent_dir / "agent.json", {"name": data.name, "type": data.type, "version": "1.0", "status": "created"})
    save_memory(f"Factory create {data.name}", f"Created {data.type}", "Factory", "factory", f"factory,{data.type}")
    return {"status": "created", "name": data.name, "type": data.type, "path": str(agent_dir)}


@app.get("/factory/list")
def factory_list() -> dict[str, Any]:
    agents = search_memory("factory")
    return {"count": len(agents), "agents": agents}


@app.get("/factory/status")
def factory_status() -> dict[str, Any]:
    ollama, model = ollama_status()
    return {"factory": "online", "agents": len(search_memory("factory")), "memory_records": len(list_memory()),
            "primary_node": PRIMARY_IP, "legacy_node": LEGACY_IP, "ollama": ollama, "model": model}


@app.get("/agent/memory/snapshot")
def memory_snapshot() -> dict[str, Any]:
    return {"agent": "MemoryAgent", "memory_records": len(list_memory()), "factory_records": len(search_memory("factory")), "primary_node": PRIMARY_IP, "legacy_node": LEGACY_IP}


@app.get("/agent/memory/build")
def memory_build() -> dict[str, Any]:
    return {"status": "built", "records": len(knowledge_records())}


@app.get("/knowledge/list")
def knowledge_list() -> dict[str, Any]:
    records = knowledge_records()
    return {"count": len(records), "knowledge": records}


@app.get("/knowledge/status")
def knowledge_status() -> dict[str, Any]:
    return {"status": "online", "knowledge_records": len(knowledge_records())}


@app.get("/knowledge/summary")
def knowledge_summary() -> dict[str, Any]:
    registry = knowledge_registry()
    keys = ("hardware", "software", "configuration", "network", "agents", "governance", "projects")
    return {"knowledge_records": len(knowledge_records()), "summary": {key: len(registry.get(key, []) or []) for key in keys}}


@app.get("/agent/memory/rebuild")
def memory_rebuild() -> dict[str, Any]:
    return {"status": "rebuilt", "records": len(knowledge_records())}


@app.get("/agent/inventory/build")
def inventory_build() -> dict[str, Any]:
    return {"status": "built", "records": len(scan_inventory().get("resources", []))}


@app.get("/inventory/list")
def inventory_list() -> dict[str, Any]:
    inventory = scan_inventory().get("resources", [])
    return {"count": len(inventory), "inventory": inventory}


# /mpc/* controls the same MPC core that the cognitive loop uses.
for _extra in (ROOT_DIR, ROOT_DIR / "projects" / "MCP"):
    if str(_extra) not in sys.path:
        sys.path.append(str(_extra))
from projects.MCP.mpc_core import mpc  # noqa: E402
from projects.MCP.executor import executor as _executor  # noqa: E402
from projects.MCP.goals import goal_manager  # noqa: E402
from projects.MCP.task_queue import task_queue  # noqa: E402

_executor.worker_url = f"http://127.0.0.1:{settings.port}/worker/execute"


@app.get("/mpc/plan")
def mpc_plan() -> dict[str, Any]:
    return {"tasks": task_queue.all()}


@app.get("/mpc/debug")
def mpc_debug() -> dict[str, Any]:
    return {"task_queue_id": id(task_queue), "queue_id": id(mpc), "tasks": task_queue.all()}


@app.get("/mcp/tools")
def mcp_tools() -> list[str]:
    return ["status", "tasks", "goals"]


@app.get("/mcp/call/{tool_name}")
def mcp_call(tool_name: str) -> dict[str, Any]:
    if tool_name == "status":
        return mpc_status()
    if tool_name == "tasks":
        return {"tasks": task_queue.all()}
    if tool_name == "goals":
        return {"goals": goal_manager.list_goals()}
    raise HTTPException(status_code=404, detail="tool not found")


@app.get("/mpc/status")
def mpc_status() -> dict[str, Any]:
    return {"status": "online", "tasks": task_queue.size(), "goals": len(goal_manager.list_goals())}


@app.get("/mpc/goals")
def mpc_goals() -> list[dict[str, Any]]:
    return goal_manager.list_goals()


@app.get("/mpc/tasks")
def mpc_tasks() -> list[str]:
    return task_queue.all()


@app.post("/mpc/goal")
def create_goal(payload: dict[str, Any]) -> dict[str, Any]:
    goal = payload.get("goal")
    if not isinstance(goal, str) or not goal.strip():
        raise HTTPException(status_code=400, detail="goal is required")
    try:
        return mpc.create_goal(goal, payload.get("priority", 5))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/mpc/execute")
def execute_task() -> dict[str, Any]:
    if not task_queue.size():
        return {"status": "empty"}
    return {"status": "executed", "result": mpc.execute_next(), "remaining": task_queue.size()}


@app.get("/control/processes")
def processes() -> dict[str, Any]:
    """Live state of every process started by the single launcher."""
    from runtime.loop_control import controller
    from framework.node56_worker import health as worker_health
    ollama, model = ollama_status()
    loop, nodes, tasks = controller.status(), node_states(), worker_health()["available_tasks"]
    items = [("API", "online", f"porta {settings.port}"),
             ("Master Loop", "attivo" if loop["running"] else "fermo", f"cicli: {loop['cycle']}"),
             ("Ollama", ollama, model),
             ("Worker", "online", f"{len(tasks)} task registrati"),
             ("MPC", "online", f"{task_queue.size()} task in coda"),
             ("Node41", nodes[PRIMARY_NODE]["status"], nodes[PRIMARY_NODE].get("url", "")),
             ("Node56", nodes[LEGACY_NODE]["status"], nodes[LEGACY_NODE].get("url", "")),
             ("Memoria", "online", f"{len(list_memory())} record"),
             ("Conoscenza", "online", f"{len(knowledge_records())} record")]
    return {"node": settings.node_id,
            "processes": [{"name": n, "status": st, "detail": d} for n, st, d in items]}


# Master Loop controls -------------------------------------------------------
class LoopStart(BaseModel):
    interval: int = Field(default=300, ge=10, le=86400)


def _authorize_control(request: Request, header: str | None, token: str | None) -> None:
    """The custom header blocks cross-site forms; remote clients also need a token."""
    if header != "1":
        raise HTTPException(status_code=403, detail="header X-AI-LAB-Control: 1 richiesto")
    if not (is_local(request) or token_matches(token, settings)):
        raise HTTPException(status_code=401, detail="Da un altro computer serve AI_LAB_API_TOKEN o AI_LAB_NODE_TOKEN")


def _loop_action(action, *args):
    from runtime.loop_control import LoopBusy
    try:
        return action(*args)
    except LoopBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/control/loop")
def loop_state() -> dict[str, Any]:
    from runtime.loop_control import controller
    return controller.status()


@app.post("/control/loop/start")
def loop_start(request: Request, data: LoopStart = Body(default_factory=LoopStart),
               x_ai_lab_control: str | None = Header(default=None),
               x_ai_lab_token: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize_control(request, x_ai_lab_control, x_ai_lab_token)
    from runtime.loop_control import controller
    return _loop_action(controller.start, data.interval)


@app.post("/control/loop/stop")
def loop_stop(request: Request, x_ai_lab_control: str | None = Header(default=None),
              x_ai_lab_token: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize_control(request, x_ai_lab_control, x_ai_lab_token)
    from runtime.loop_control import controller
    return _loop_action(controller.stop)


@app.post("/control/loop/run-once")
def loop_run_once(request: Request, x_ai_lab_control: str | None = Header(default=None),
                  x_ai_lab_token: str | None = Header(default=None)) -> dict[str, Any]:
    _authorize_control(request, x_ai_lab_control, x_ai_lab_token)
    from runtime.loop_control import controller
    return _loop_action(controller.run_once)


@app.get("/registry/nodes")
def registry_nodes() -> dict[str, Any]:
    data = _registry("nodes_registry.json")
    if data is None:
        return {"status": "error", "message": "nodes_registry.json not found", "nodes": {}}
    return {"status": "online", "nodes": data, "live": {k: v["status"] for k, v in node_states().items()}}


@app.get("/registry/resources")
def registry_resources() -> Any:
    return _registry("resources_registry.json", {"status": "error", "message": "resources_registry.json not found"})


@app.get("/registry/governance")
def registry_governance() -> Any:
    return _registry("governance_registry.json", {"status": "error", "message": "governance_registry.json not found"})


@app.get("/registry/passports")
def registry_passports() -> dict[str, Any]:
    registry_file = _registry("passports_registry.json")
    if registry_file is not None:
        return registry_file
    passport_dir = REGISTRY_DIR / "passports"
    results = []
    for path in passport_dir.glob("*_passport.json") if passport_dir.exists() else []:
        item = _read_json(path)
        if item is not None:
            results.append(item)
    return {"count": len(results), "passports": results} if passport_dir.exists() else {"status": "error", "message": "passports_registry.json not found"}


@app.get("/registry/node41")
def node41_fingerprint() -> Any:
    return _registry("node41_fingerprint.json", {"status": "error", "message": "node41_fingerprint.json not found"})


@app.get("/registry/node56")
def node56_fingerprint() -> Any:
    return _registry("node56_fingerprint.json", {"status": "error", "message": "node56_fingerprint.json not found"})


@app.get("/registry/overview")
def registry_overview() -> dict[str, Any]:
    return {"lab": LAB_NAME, "version": LAB_VERSION, "primary_node": PRIMARY_NODE, "nodes_registered": 2, "resources_registered": 9, "governance": "enabled", "passport_authority": "enabled"}


@app.get("/registry")
def registry() -> dict[str, str]:
    return {"node_id": "NODE41", "name": "Primary Node", "ip": PRIMARY_IP, "role": "MASTER"}


@app.get("/registry/projects")
def registry_projects() -> Any:
    return _registry("projects_registry.json", {"status": "error", "message": "projects registry not found"})


@app.get("/registry/services")
def registry_services() -> Any:
    return _registry("services_registry.json", {"status": "error", "message": "services registry not found"})


@app.get("/registry/storage")
def registry_storage() -> Any:
    return _registry("storage_registry.json", {"status": "error", "message": "storage registry not found"})


@app.get("/registry/summary")
def registry_summary() -> dict[str, Any]:
    return {"registry": "online", **{key: (REGISTRY_DIR / f"{key}_registry.json").exists() for key in ("projects", "models", "services", "storage", "health")}}


@app.get("/registry/health")
def registry_health() -> Any:
    return _registry("health_registry.json", {"status": "error", "message": "health registry not found"})


@app.get("/registry/models")
def registry_models() -> Any:
    return _registry("models_registry.json", {"status": "error", "message": "models registry not found"})


@app.get("/fingerprint")
def fingerprint() -> dict[str, Any]:
    return {"hostname": "NODE41", "cpu_count": psutil.cpu_count(), "memory_gb": round(psutil.virtual_memory().total / 1024**3, 2)}


@app.get("/passport")
def passport() -> dict[str, str]:
    return {"node": "NODE41", "owner": LAB_NAME, "governance": LAB_VERSION, "status": "ACTIVE"}


@app.get("/agent/labmanager/nodes")
def lab_nodes() -> dict[str, str]:
    return {"Node41" if k == PRIMARY_NODE else "Node56": v["status"].upper() for k, v in node_states().items()}


@app.get("/agent/labmanager/events")
def labmanager_events() -> dict[str, list[str]]:
    return {"events": ["Runtime Started", "MemoryAgent Online", "NetworkAgent Online", "Server started", "Factory online", "Memory audit PASS", "Knowledge Base 75%"]}


@app.get("/agent/inventory/audit")
def inventory_audit() -> dict[str, Any]:
    return scan_inventory()


@app.get("/agent/inventory/resources")
def inventory_resources() -> dict[str, Any]:
    return {"agents": ["MemoryAgent", "InventoryAgent", "NetworkAgent", "LabManager"], "factory": "/factory/list", "status": "online"}


@app.get("/agent/knowledge/status")
def agent_knowledge_status() -> dict[str, Any]:
    return {"status": "online", "knowledge_records": len(knowledge_records())}


@app.get("/agent/inventory/status")
def inventory_status() -> dict[str, Any]:
    files = sum(len(files) for _, _, files in os.walk(BASE_DIR))
    return {"agent": "InventoryAgent", "files": files, "modules": 7, "status": "online"}


@app.get("/runtime/master-loop")
def master_loop_status() -> Any:
    return _read_json(DATA_DIR / "loop_status.json", {"status": "offline"})


@app.get("/api/status")
def api_status() -> dict[str, str]:
    return {"status": "online", "version": "6.4", "runtime": "online"}


@app.get("/runtime/cognitive-report")
def cognitive_report() -> Any:
    return _read_json(DATA_DIR / "cognitive_report.json", {"status": "not_available"})


@app.get("/platform/overview")
def platform_overview() -> dict[str, Any]:
    stats, runtime = knowledge_stats(), _health_monitor.runtime_metrics()
    return {"platform": LAB_NAME, "status": runtime["runtime_status"], "knowledge": stats,
            "runtime": {key: runtime[key] for key in ("cpu", "ram", "disk", "uptime")}, "nodes": {"total": stats["nodes"]}}


@app.get("/runtime/feedback")
def feedback() -> Any:
    return _read_json(DATA_DIR / "feedback.json", {"status": "not_available"})


@app.post("/worker/execute")
def worker_execute(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Delegate to the Node56 worker: tasks without a registered handler report "unavailable"."""
    from framework.node56_worker import ExecuteRequest, execute_task
    try:
        request = ExecuteRequest(**{k: payload[k] for k in ("task", "agent", "payload") if k in payload})
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_url=False, include_context=False)) from exc
    return {**execute_task(request), "node": settings.node_id}


# LEGACY DISABLED -----------------------------------------------------------
# All former duplicate decorator blocks are retained as historical evidence in
# ROUTE_CONSOLIDATION_REPORT.md and DEAD_CODE_REPORT.md. This boundary ensures
# FastAPI cannot register those dead implementations.
# ---------------------------------------------------------------------------

# Dashboard UI: same-origin static app, backed by the API documented in /openapi.json.
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
DASHBOARD_DIR = ROOT_DIR / "webui_v2"


class DashboardFiles(StaticFiles):
    """Make the browser revalidate, so an update never mixes new HTML with cached scripts."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


if DASHBOARD_DIR.is_dir():
    app.mount("/dashboard", DashboardFiles(directory=str(DASHBOARD_DIR), html=True), name="dashboard")

@app.get("/", include_in_schema=False)
def root(request: Request):
    """Node identity/heartbeat. Browsers (Accept: text/html) are sent to the dashboard;
    every other client, including the peer node's probe, receives the JSON identity."""
    if "text/html" in request.headers.get("accept", "") and DASHBOARD_DIR.is_dir():
        return RedirectResponse(url="/dashboard/")
    return node_identity()


if __name__ == "__main__":  # python -m server.server (from the project root)
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
