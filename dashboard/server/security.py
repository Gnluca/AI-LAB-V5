"""Request validation: who may change things on this node."""
from __future__ import annotations

import hmac
from typing import Any

from fastapi import Header, HTTPException, Request

# GET routes that write data.
WRITING_GET = {"/memory/test"}
# Routes with their own token check.
OWN_CHECK = {"/sync/identity"}


def is_local(request: Request) -> bool:
    """Same machine: loopback, or a browser using this server's own LAN address."""
    host = request.client.host if request.client else None
    server_host = (request.scope.get("server") or (None,))[0]
    return host is not None and (host in ("127.0.0.1", "::1") or host == server_host)


def token_matches(token: str | None, settings: Any) -> bool:
    given = (token or "").encode()
    return any(expected and hmac.compare_digest(given, expected.encode())
               for expected in (settings.api_token, settings.node_token))


def make_write_guard(settings: Any):
    """When AI_LAB_API_TOKEN is set, writes coming from another computer need it."""
    def guard(request: Request, x_ai_lab_token: str | None = Header(default=None)) -> None:
        if not settings.api_token or request.url.path in OWN_CHECK:
            return
        if request.method in ("GET", "HEAD", "OPTIONS") and request.url.path not in WRITING_GET:
            return
        if not (is_local(request) or token_matches(x_ai_lab_token, settings)):
            raise HTTPException(status_code=401, detail="Token mancante o non valido (AI_LAB_API_TOKEN)")
    return guard
