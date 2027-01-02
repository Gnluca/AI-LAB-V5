"""Read-only Dual Node adapter for Node41 and Node56."""
from __future__ import annotations

import ipaddress
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlsplit

import requests


def validate_node_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL nodo non valida")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("URL nodo deve essere senza credenziali o query string")
    host = parsed.hostname.lower()
    if host not in {"localhost"}:
        try:
            address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError("Hostname nodo non consentito") from exc
        if not (address.is_private or address.is_loopback):
            raise ValueError("Solo indirizzi LAN o loopback sono consentiti")
    if parsed.port is not None and not (1 <= parsed.port <= 65535):
        raise ValueError("Porta nodo non valida")
    return value


def _safe_updates(payload: Any) -> dict[str, Any]:
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get("updates", payload.get("items", payload.get("packages", [])))
        if not isinstance(items, list):
            items = []
    else:
        items = []
    cleaned = []
    for item in items[:100]:
        if not isinstance(item, dict):
            continue
        cleaned.append({
            key: item[key]
            for key in ("name", "id", "current", "available", "source", "version")
            if key in item
        })
    return {"available": bool(cleaned), "count": len(cleaned), "items": cleaned}


def probe_node(
    name: str,
    base_url: str,
    token: str,
    timeout: float,
    get: Callable[..., Any] = requests.get,
) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        base_url = validate_node_url(base_url)
    except ValueError as exc:
        return {"name": name, "reachable": False, "status": "misconfigured",
                "checked_at": checked_at, "error": str(exc),
                "system": {}, "winget": {"available": None, "updates": {"available": False, "count": 0, "items": []}}}

    headers = {"Accept": "application/json"}
    if token:
        headers["X-AI-LAB-Token"] = token

    result: dict[str, Any] = {
        "name": name,
        "reachable": False,
        "status": "unreachable",
        "checked_at": checked_at,
        "error": None,
        "system": {},
        "winget": {"available": None, "updates": {"available": False, "count": 0, "items": []}},
    }

    try:
        health = get(f"{base_url}/health", headers=headers, timeout=timeout)
        if health.status_code == 401:
            result["error"] = "Autenticazione rifiutata"
            result["status"] = "unauthorized"
            return result
        health.raise_for_status()
        health_payload = health.json()
        if not isinstance(health_payload, dict):
            result["error"] = "Risposta /health malformata"
            result["status"] = "malformed"
            return result
        result["reachable"] = True
        result["status"] = "online"
        result["health"] = health_payload

        system = get(f"{base_url}/system/status", headers=headers, timeout=timeout)
        if system.status_code == 401:
            result["error"] = "Autenticazione rifiutata su /system/status"
            result["status"] = "unauthorized"
            result["reachable"] = False
            return result
        system.raise_for_status()
        system_payload = system.json()
        if not isinstance(system_payload, dict):
            raise ValueError("Risposta /system/status malformata")
        result["system"] = {
            "cpu": system_payload.get("cpu"),
            "ram": system_payload.get("ram", system_payload.get("memory")),
            "disk": system_payload.get("disk"),
            "uptime": system_payload.get("uptime"),
            "version": system_payload.get("version"),
            "capabilities": system_payload.get("capabilities", []),
        }
        winget_value = system_payload.get("winget_installed")
        if isinstance(winget_value, bool):
            result["winget"]["available"] = winget_value

        updates = get(f"{base_url}/updates/available", headers=headers, timeout=timeout)
        if updates.status_code == 401:
            result["error"] = "Autenticazione rifiutata su /updates/available"
            result["status"] = "unauthorized"
            result["reachable"] = False
            return result
        updates.raise_for_status()
        updates_payload = updates.json()
        if not isinstance(updates_payload, (dict, list)):
            raise ValueError("Risposta /updates/available malformata")
        result["winget"]["updates"] = _safe_updates(updates_payload)
        if isinstance(updates_payload, dict) and isinstance(updates_payload.get("winget_available"), bool):
            result["winget"]["available"] = updates_payload["winget_available"]
    except requests.Timeout:
        result["error"] = "Timeout durante il controllo"
        result["status"] = "timeout"
    except requests.RequestException as exc:
        result["error"] = f"Errore di rete: {exc.__class__.__name__}"
        result["status"] = "offline"
    except (ValueError, TypeError) as exc:
        result["error"] = str(exc)
        result["status"] = "malformed"
    return result
