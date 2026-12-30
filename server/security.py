"""Request validation for mutating AI-LAB endpoints."""
from __future__ import annotations

import hmac
from typing import Any

from fastapi import Header, HTTPException, Request


WRITING_GET = {"/memory/test"}


def is_local(request: Request) -> bool:
    host = request.client.host if request.client else None
    return host in ("127.0.0.1", "::1", "testclient")


def token_matches(token: str | None, settings: Any) -> bool:
    given = (token or "").encode("utf-8")
    return any(
        expected and hmac.compare_digest(given, expected.encode("utf-8"))
        for expected in (getattr(settings, "api_token", ""), getattr(settings, "node_token", ""))
    )


def make_write_guard(settings: Any):
    def guard(
        request: Request,
        x_ai_lab_token: str | None = Header(default=None),
    ) -> None:
        if request.method in ("GET", "HEAD", "OPTIONS") and request.url.path not in WRITING_GET:
            return
        if is_local(request) or token_matches(x_ai_lab_token, settings):
            return
        raise HTTPException(
            status_code=401,
            detail="Authentication required for remote mutating requests",
        )

    return guard
