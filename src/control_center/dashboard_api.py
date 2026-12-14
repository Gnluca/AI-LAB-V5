"""API REST del Control Center (solo libreria standard: nessun Flask/FastAPI).

Endpoint:
    GET  /api/health
    GET  /api/status[?refresh=true]
    GET  /api/ollama/models
    POST /api/cycle/run        {"query", "generate", "model", "wait"}
    GET  /api/task/{id}
    POST /api/memory/store     {"key", "value", "tags"}
    POST /api/rag/search       {"query", "project_id", "top_k"}

``DashboardAPI.handle`` è indipendente dal trasporto (testabile senza socket);
``create_server`` lo espone via ``http.server.ThreadingHTTPServer``.
Default: bind su 127.0.0.1; se ``token`` è impostato serve ``Authorization: Bearer <token>``
(``/api/health`` resta pubblico).
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

from .control_center import ControlCenter, ControlCenterError
from .ollama_client import OllamaError
from .services import ServiceUnavailable

logger = logging.getLogger(__name__)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 1024 * 1024
MAX_QUERY_CHARS = 4000
MAX_KEY_CHARS = 200
WAIT_TIMEOUT_SECONDS = 300.0

Response = tuple[int, dict[str, Any]]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _bad(message: str) -> ApiError:
    return ApiError(400, "bad_request", message)


def _flag(value: Any, name: str) -> bool:
    if isinstance(value, bool):
        return value
    raise _bad(f"'{name}' deve essere booleano")


def _opt_int(value: Any, name: str, minimum: int = 1) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise _bad(f"'{name}' deve essere un intero >= {minimum}")
    return value


def _query_text(body: dict[str, Any], required: bool) -> str:
    query = body.get("query", "")
    if not isinstance(query, str):
        raise _bad("'query' deve essere una stringa")
    query = query.strip()
    if required and not query:
        raise _bad("'query' è obbligatoria")
    if len(query) > MAX_QUERY_CHARS:
        raise _bad(f"'query' supera {MAX_QUERY_CHARS} caratteri")
    return query


class DashboardAPI:
    def __init__(self, center: ControlCenter, token: str | None = None) -> None:
        self.center = center
        self.token = token or None
        # (metodo, regex del path, handler)
        self._routes: list[tuple[str, re.Pattern[str], Callable[..., Response]]] = [
            ("GET", re.compile(r"^/api/health$"), self._health),
            ("GET", re.compile(r"^/api/status$"), self._status),
            ("GET", re.compile(r"^/api/ollama/models$"), self._ollama_models),
            ("POST", re.compile(r"^/api/cycle/run$"), self._cycle_run),
            ("GET", re.compile(r"^/api/task/(?P<task_id>[A-Za-z0-9_-]{1,64})$"), self._task),
            ("POST", re.compile(r"^/api/memory/store$"), self._memory_store),
            ("POST", re.compile(r"^/api/rag/search$"), self._rag_search),
        ]

    # --------------------------------------------------------------- dispatch
    def handle(self, method: str, target: str, body: bytes = b"", headers: dict[str, str] | None = None
               ) -> tuple[int, dict[str, Any], dict[str, str]]:
        """Elabora una richiesta; restituisce (status, JSON, header extra)."""
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        try:
            return self._route(method.upper(), target, body, headers)
        except ApiError as err:
            return err.status, {"error": {"code": err.code, "message": err.message}}, {}
        except Exception:  # noqa: BLE001
            logger.exception("Errore interno su %s %s", method, target)
            return 500, {"error": {"code": "internal_error", "message": "Errore interno"}}, {}

    def _route(self, method: str, target: str, body: bytes, headers: dict[str, str]
               ) -> tuple[int, dict[str, Any], dict[str, str]]:
        parts = urlsplit(target)
        path = parts.path.rstrip("/") or "/"
        allowed: list[str] = []
        for route_method, pattern, handler in self._routes:
            match = pattern.match(path)
            if not match:
                continue
            if route_method != method:
                allowed.append(route_method)
                continue
            if path != "/api/health":
                self._authorize(headers)
            kwargs: dict[str, Any] = dict(match.groupdict())
            if method == "GET":
                kwargs["query"] = {k: v[-1] for k, v in parse_qs(parts.query).items()}
            else:
                kwargs["body"] = self._parse_body(body)
            result = handler(**kwargs)
            status, payload = result[0], result[1]
            extra = result[2] if len(result) > 2 else {}
            return status, payload, extra
        if allowed:
            raise ApiError(405, "method_not_allowed", f"Metodo consentito: {', '.join(sorted(set(allowed)))}")
        raise ApiError(404, "not_found", f"Risorsa inesistente: {path}")

    def _authorize(self, headers: dict[str, str]) -> None:
        if not self.token:
            return
        supplied = headers.get("authorization", "")
        scheme, _, value = supplied.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(value.strip(), self.token):
            raise ApiError(401, "unauthorized", "Token mancante o non valido")

    @staticmethod
    def _parse_body(raw: bytes) -> dict[str, Any]:
        if not raw.strip():
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise _bad(f"JSON non valido: {exc}") from exc
        if not isinstance(data, dict):
            raise _bad("Il body deve essere un oggetto JSON")
        return data

    # --------------------------------------------------------------- handlers
    def _health(self, query: dict[str, str]) -> Response:
        state = self.center.state.as_dict()
        payload = {
            "status": state["status"],
            "uptime_seconds": state["uptime_seconds"],
            "components": {k: state[k] for k in ("control_center", "ollama", "gpu", "memory", "rag", "event_bus")},
        }
        return (200 if self.center.running else 503), payload

    def _status(self, query: dict[str, str]) -> Response:
        refresh = query.get("refresh", "").lower() in {"1", "true", "yes"}
        return 200, self.center.status(refresh=refresh)

    def _ollama_models(self, query: dict[str, str]) -> Response:
        try:
            models = self.center.ollama.models()
        except OllamaError as exc:
            raise ApiError(503, "ollama_unreachable", str(exc)) from exc
        try:
            running = self.center.ollama.running()
        except OllamaError:
            running = []
        return 200, {"online": True, "base_url": self.center.ollama.base_url, "count": len(models),
                     "models": models, "loaded": running}

    def _cycle_run(self, body: dict[str, Any]) -> Response:
        query = _query_text(body, required=False)
        generate = _flag(body.get("generate", False), "generate")
        wait = _flag(body.get("wait", False), "wait")
        model = body.get("model")
        if model is not None and (not isinstance(model, str) or not model.strip()):
            raise _bad("'model' deve essere una stringa non vuota")
        if generate and not query:
            raise _bad("'generate' richiede una 'query'")
        if wait:
            task = self.center.run_cycle(query, generate, model)
            return 200, task.as_dict()
        try:
            task = self.center.submit_cycle(query, generate, model)
        except ControlCenterError as exc:
            raise ApiError(409, "not_running", str(exc)) from exc
        location = f"/api/task/{task.id}"
        return 202, {"task_id": task.id, "status": task.status, "location": location}, {"Location": location}

    def _task(self, task_id: str, query: dict[str, str]) -> Response:
        task = self.center.get_task(task_id)
        if task is None:
            raise ApiError(404, "task_not_found", f"Task inesistente: {task_id}")
        return 200, task.as_dict()

    def _memory_store(self, body: dict[str, Any]) -> Response:
        key = body.get("key")
        if not isinstance(key, str) or not key.strip():
            raise _bad("'key' è obbligatoria (stringa non vuota)")
        if len(key) > MAX_KEY_CHARS:
            raise _bad(f"'key' supera {MAX_KEY_CHARS} caratteri")
        if "value" not in body:
            raise _bad("'value' è obbligatorio")
        tags = body.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise _bad("'tags' deve essere una lista di stringhe")
        try:
            self.center.memory.store(key.strip(), body["value"], tags=tags or None)
        except ServiceUnavailable as exc:
            raise ApiError(503, "memory_unavailable", str(exc)) from exc
        except ValueError as exc:
            raise _bad(str(exc)) from exc
        return 201, {"stored": True, "key": key.strip()}

    def _rag_search(self, body: dict[str, Any]) -> Response:
        query = _query_text(body, required=True)
        project_id = _opt_int(body.get("project_id"), "project_id", minimum=0)
        top_k = _opt_int(body.get("top_k"), "top_k")
        try:
            result = self.center.rag.search(query, project_id=project_id, top_k=top_k)
        except ServiceUnavailable as exc:
            raise ApiError(503, "rag_unavailable", str(exc)) from exc
        return 200, {"query": query, "count": len(result["results"]), **result}


# --------------------------------------------------------------------- HTTP
def _make_handler(api: DashboardAPI) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "AILabControlCenter/1.0"

        def _respond(self, status: int, payload: dict[str, Any] | None, extra: dict[str, str] | None = None) -> None:
            data = b"" if payload is None else json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if data and self.command != "HEAD":
                self.wfile.write(data)

        def _serve(self) -> None:
            length_header = self.headers.get("Content-Length", "0") or "0"
            try:
                length = int(length_header)
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY_BYTES:
                self.close_connection = True
                status = 413 if length > MAX_BODY_BYTES else 400
                self._respond(status, {"error": {"code": "bad_request", "message": "Content-Length non valido o troppo grande"}})
                return
            body = self.rfile.read(length) if length else b""
            status, payload, extra = api.handle(self.command, self.path, body, dict(self.headers.items()))
            self._respond(status, payload, extra)

        def do_GET(self) -> None:  # noqa: N802
            self._serve()

        def do_POST(self) -> None:  # noqa: N802
            self._serve()

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._respond(HTTPStatus.NO_CONTENT, None)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            logger.debug("%s - %s", self.address_string(), format % args)

    return Handler


class ControlCenterServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(center: ControlCenter, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
                  token: str | None = None) -> ControlCenterServer:
    """Crea il server HTTP (porta 0 = effimera). Chiamare ``serve_forever()`` e ``shutdown()``."""
    return ControlCenterServer((host, port), _make_handler(DashboardAPI(center, token)))
