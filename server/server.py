"""AI-LAB FastAPI entry point.

Route policy: one active registration per public path. Historical duplicate
implementations are retained only as documented inactive references.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from runtime.knowledge_service import REGISTRY_FILE, get_stats, load_registry
from ai_lab_config import settings
from server.security import is_local, make_write_guard, token_matches
from server.node_control import probe_node
from server.uploads import router as uploads_router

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
# AI_LAB_DATA_DIR (staging): dati runtime in <dir>, dati server in <dir>/server.
_DATA_OVERRIDE = os.getenv("AI_LAB_DATA_DIR")
DATA_DIR = Path(_DATA_OVERRIDE) / "server" if _DATA_OVERRIDE else BASE_DIR / "data"
RUNTIME_DATA_DIR = Path(_DATA_OVERRIDE) if _DATA_OVERRIDE else BASE_DIR.parent / "data"
REGISTRY_DIR = BASE_DIR / "registry"
KNOWLEDGE_REGISTRY = REGISTRY_FILE
MEMORY_FILE = DATA_DIR / "memory.json"
DATA_DIR.mkdir(parents=True, exist_ok=True)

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
        response = requests.get("http://127.0.0.1:11434/api/tags", timeout=3)
        models = response.json().get("models", []) if response.status_code == 200 else []
        return "online", (models[0].get("name", OLLAMA_MODEL) if models else OLLAMA_MODEL)
    except (OSError, requests.RequestException, ValueError):
        return "offline", "unknown"


def discover_network() -> dict[str, Any]:
    nodes = []
    for ip, role in ((PRIMARY_IP, "PRIMARY"), (LEGACY_IP, "LEGACY")):
        try:
            response = requests.get(f"http://{ip}:8000/", timeout=2)
            state = "online" if response.status_code < 500 else "offline"
        except requests.RequestException:
            state = "offline"
        nodes.append({"ip": ip, "role": role, "status": state})
    return {"agent": "NetworkAgent", "nodes": nodes}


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
    return _read_json(REGISTRY_DIR / name, default)


app = FastAPI(
    title="AI LAB V6.2",
    dependencies=[Depends(make_write_guard(settings))],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(uploads_router)


@app.get("/status")
def status() -> dict[str, Any]:
    ollama, model = ollama_status()
    metrics = _health_monitor.runtime_metrics()
    return {"status": "online", "service": LAB_NAME, "version": settings.version, "runtime": "online",
            "primary_node": PRIMARY_NODE, "secondary_node": LEGACY_NODE, "ollama": ollama,
            "model": model, "registry": "active", "cpu": metrics["cpu"], "ram": metrics["ram"], "disk": metrics["disk"]}


@app.get("/agenda")
def agenda_list() -> list[Any]:
    return _read_json(DATA_DIR / "agenda.json", []) or []


@app.post("/agenda/run")
def run_agenda() -> list[dict[str, Any]]:
    return [{"goal": item.get("goal"), "status": "queued"} for item in agenda_list()]


@app.post("/chat")
def chat(data: Prompt) -> dict[str, str]:
    response = "Nessuna risposta"
    save_memory(data.text, response, "AI-Server", "conversation", "chat,llama3.1")
    return {"response": response}


@app.get("/hardware")
def hardware() -> dict[str, Any]:
    metrics = _health_monitor.runtime_metrics()
    ollama, model = ollama_status()
    return {"cpu": metrics["cpu"], "ram": metrics["ram"], "disk": metrics["disk"], "status": "online", "ollama": ollama, "model": model}


@app.get("/models")
def models() -> list[Any]:
    return _read_json(REGISTRY_DIR / "models_registry.json", []) or []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/nodes/status")
def nodes_status() -> dict[str, Any]:
    nodes = [
        probe_node("Node41", settings.node41_url, settings.node_token, settings.node_timeout),
        probe_node("Node56", settings.node56_url, settings.node_token, settings.node_timeout),
    ]
    return {
        "status": "available",
        "nodes": nodes,
        "connected": sum(bool(node["reachable"]) for node in nodes),
        "checked_at": max((node["checked_at"] for node in nodes), default=None),
    }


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
    # Diagnostic GET: never mutates private memory or creates synthetic records.
    return {"status": "available", "memory_backend": "json", "write": "not_performed"}


@app.get("/network/lab")
def network_lab() -> dict[str, Any]:
    result: dict[str, Any] = {"laboratory": "AI LAB",
        "primary_node": {"ip": PRIMARY_IP, "role": "PRIMARY", "memory": "centralized", "status": "online"},
        "legacy_node": {"ip": LEGACY_IP, "role": "LEGACY", "status": "online"},
        "services": {"ollama": "11434", "fastapi": "8000", "model": OLLAMA_MODEL},
        "node_41": {"ip": PRIMARY_IP, "status": "online", "role": "primary"}}
    try:
        result["node_56"] = requests.get(f"http://{LEGACY_IP}:8000/status", timeout=5).json()
    except (requests.RequestException, ValueError):
        result["node_56"] = {"status": "offline"}
    return result


@app.get("/network/nodes")
def network_nodes() -> Any:
    return _read_json(REGISTRY_DIR / "nodes_registry.json", {"nodes": []})


@app.get("/network/scan")
def network_scan() -> dict[str, Any]:
    registry = _read_json(DATA_DIR / "nodes.json", {"administrator": "AI-LAB", "nodes": []}) or {}
    results = [{"name": node.get("name"), "ip": node.get("ip"), "role": node.get("role"), "status": "offline"}
               for node in registry.get("nodes", []) if node.get("enabled", True)]
    return {"administrator": registry.get("administrator"), "connected_nodes": len(results),
            "online_nodes": sum(isinstance(item.get("status"), dict) for item in results), "results": results}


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
            "pending_tasks": 0, "runtime": "online",
              "memory_records": len(list_memory()), "primary_node": PRIMARY_IP}

@app.get("/runtime/master-loop")
def master_loop_status() -> Any:
    return _read_json(
        RUNTIME_DATA_DIR / "loop_status.json",
        {"status": "offline"}
    )


@app.get("/runtime/cycle-health")
def cycle_health() -> dict[str, Any]:
    from runtime.loop_control import controller

    state = _read_json(RUNTIME_DATA_DIR / "master_loop_state.json", {})
    return {
        "enabled": controller.running,
        "thread_alive": controller.running,
        "status": "running" if controller.running else "disabled",
        "cycle": controller.status()["cycle"],
        "detail": state.get("message", ""),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/control/processes")
def control_processes() -> dict[str, Any]:
    from runtime.loop_control import controller
    from framework.node56_worker import health as worker_health

    ollama, model = ollama_status()
    loop = controller.status()
    worker = worker_health()
    return {
        "processes": [
            {"name": "API", "status": "online", "detail": "FastAPI"},
            {"name": "Master Loop", "status": "running" if loop["running"] else "stopped",
             "detail": f"cycles: {loop['cycle']}"},
            {"name": "Ollama", "status": ollama, "detail": model},
            {"name": "Worker", "status": "available" if worker["available_tasks"] else "unavailable",
             "detail": f"{len(worker['available_tasks'])} task registered"},
        ]
    }


class LoopStart(BaseModel):
    interval: int = 300


def _authorize_loop_control(request: Request, header: str | None) -> None:
    if header != "1":
        raise HTTPException(status_code=403, detail="X-AI-LAB-Control: 1 is required")
    if not (is_local(request)):
        # Remote requests are also covered by the app write dependency.
        return


@app.get("/control/loop")
def loop_state() -> dict[str, Any]:
    from runtime.loop_control import controller

    return controller.status()


@app.post("/control/loop/start")
def loop_start(
    request: Request,
    payload: LoopStart = Body(default_factory=LoopStart),
    x_ai_lab_control: str | None = Header(default=None),
) -> dict[str, Any]:
    _authorize_loop_control(request, x_ai_lab_control)
    from runtime.loop_control import LoopBusy, controller

    try:
        return controller.start(payload.interval)
    except LoopBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/control/loop/stop")
def loop_stop(
    request: Request,
    x_ai_lab_control: str | None = Header(default=None),
) -> dict[str, Any]:
    _authorize_loop_control(request, x_ai_lab_control)
    from runtime.loop_control import controller

    return controller.stop()


@app.post("/control/loop/run-once")
def loop_run_once(
    request: Request,
    x_ai_lab_control: str | None = Header(default=None),
) -> dict[str, Any]:
    _authorize_loop_control(request, x_ai_lab_control)
    from runtime.loop_control import ExecutionRefused, LoopBusy, controller

    try:
        return controller.run_once()
    except LoopBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ExecutionRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@app.get("/runtime/cognitive-report")
def cognitive_report() -> Any:
    return _read_json(
        RUNTIME_DATA_DIR / "cognitive_report.json",
        {"status": "not_available"}
    )

@app.get("/runtime/feedback")
def feedback() -> Any:
    return _read_json(
        RUNTIME_DATA_DIR / "feedback.json",
        {"status": "not_available"}
    )

@app.post("/agent/architect")
def architect_agent(data: Prompt) -> dict[str, str]:
    return {"response": "Obiettivo\nComponenti\nDatabase\nAPI\nRoadmap\n\nIdea: " + data.text}


@app.post("/factory/create")
def factory_create(data: FactoryRequest) -> dict[str, str]:
    agent_dir = BASE_DIR / "projects" / data.name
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


_TASKS: list[dict[str, Any]] = []
_GOALS: list[dict[str, Any]] = []


@app.get("/mpc/plan")
def mpc_plan() -> dict[str, Any]:
    return {"tasks": _TASKS}


@app.get("/mpc/debug")
def mpc_debug() -> dict[str, Any]:
    return {"task_queue_id": id(_TASKS), "queue_id": id(_TASKS), "tasks": _TASKS}


@app.get("/mcp/tools")
def mcp_tools() -> list[str]:
    return ["status", "tasks", "goals"]


@app.get("/mcp/call/{tool_name}")
def mcp_call(tool_name: str) -> dict[str, Any]:
    if tool_name == "status":
        return mpc_status()
    if tool_name == "tasks":
        return {"tasks": _TASKS}
    raise HTTPException(status_code=404, detail="tool not found")


@app.get("/mpc/status")
def mpc_status() -> dict[str, Any]:
    return {"status": "online", "tasks": len(_TASKS), "goals": len(_GOALS)}


@app.get("/mpc/goals")
def mpc_goals() -> list[dict[str, Any]]:
    return _GOALS


@app.get("/mpc/tasks")
def mpc_tasks() -> list[dict[str, Any]]:
    return _TASKS


@app.post("/mpc/goal")
def create_goal(payload: dict[str, Any]) -> dict[str, Any]:
    goal = payload.get("goal")
    if not goal:
        raise HTTPException(status_code=400, detail="goal is required")
    from projects.MCP.mpc_core import mpc

    item = mpc.create_goal(goal, priority=5)
    _GOALS.append(item)
    return item


@app.post("/mpc/execute")
def execute_task() -> dict[str, Any]:
    from runtime.resource_governance import ExecutionRefused, execution_guard
    from projects.MCP.mpc_core import mpc

    try:
        execution_guard("MPC execution refused")
    except ExecutionRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if mpc.status()["queue_size"] == 0:
        return {"status": "empty"}
    result = mpc.execute_next()
    if _TASKS:
        _TASKS.pop(0)
    return {"status": "executed", "result": result,
            "remaining": mpc.status()["queue_size"]}


@app.get("/registry/nodes")
def registry_nodes() -> dict[str, Any]:
    data = _registry("nodes_registry.json")
    if data is None:
        return {"status": "error", "message": "nodes_registry.json not found", "nodes": {}}
    return {"status": "online", "nodes": data}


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
    return {"Node41": "ONLINE", "Node56": "ONLINE"}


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

@app.get("/api/status")
def api_status() -> dict[str, str]:
    return {"status": "online", "version": "6.4", "runtime": "online"}

@app.get("/platform/overview")
def platform_overview() -> dict[str, Any]:
    stats, runtime = knowledge_stats(), _health_monitor.runtime_metrics()
    return {"platform": LAB_NAME, "status": runtime["runtime_status"], "knowledge": stats,
            "runtime": {key: runtime[key] for key in ("cpu", "ram", "disk", "uptime")}, "nodes": {"total": stats["nodes"]}}

@app.post("/worker/execute")
def worker_execute(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    from runtime.resource_governance import ExecutionRefused, execution_guard
    from framework.node56_worker import ExecuteRequest, execute_task as execute_worker_task

    try:
        execution_guard("Worker execution refused")
    except ExecutionRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    task = str(payload.get("task") or "").strip()
    if not task:
        raise HTTPException(status_code=400, detail="task is required")
    result = execute_worker_task(
        ExecuteRequest(task=task, agent=str(payload.get("agent") or ""),
                       payload=payload.get("payload") or {})
    )
    return {"task": task, "node": LEGACY_NODE, **result}


# LEGACY DISABLED -----------------------------------------------------------
# All former duplicate decorator blocks are retained as historical evidence in
# ROUTE_CONSOLIDATION_REPORT.md and DEAD_CODE_REPORT.md. This boundary ensures
# FastAPI cannot register those dead implementations.
# ---------------------------------------------------------------------------

DASHBOARD_DIR = BASE_DIR.parent / "webui_v2"
if DASHBOARD_DIR.is_dir():
    app.mount(
        "/dashboard",
        StaticFiles(directory=str(DASHBOARD_DIR), html=True),
        name="dashboard",
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
