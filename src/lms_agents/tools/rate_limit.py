"""Shared rate-limiter wiring for FastAPI endpoints.

Why a wrapper:
    slowapi's `Limiter` must be instantiated exactly once and attached to the
    FastAPI app's state so every router that decorates an endpoint with
    `@limiter.limit(...)` sees the same instance. Importing a module-level
    `limiter` here gives every router a shared handle while keeping the
    initialization logic (Redis vs. in-memory, env-driven disable, key
    function) in one place.

Storage:
    - Default: in-memory (per-process). Fine on a single task for dev + MVP.
    - Set RATE_LIMIT_STORAGE_URI=redis://host:6379 in prod so all Fargate
      tasks share counters. Otherwise a busy attacker just sprays across
      tasks and bypasses the limit.

Key function:
    - If an authenticated teacher is on the request (future), prefer
      `teacher:{id}`. For now we key on client IP. X-Forwarded-For is read only
      when TRUSTED_PROXY_HOPS says how many proxies we run (1 behind the ALB),
      counting from the right: anything further left is whatever the client sent.

Disable switch:
    - RATE_LIMIT_ENABLED=false turns all limits off (useful for load tests
      and local dev where hammering your own API is fine).
"""
from __future__ import annotations

import os

from fastapi import Request
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address


def _client_key(request: Request) -> str:
    # Each trusted proxy appends the address it saw, so the client is the entry
    # that many places from the right. A left-most read could be forged per request.
    try:
        hops = int(os.environ.get("TRUSTED_PROXY_HOPS", "0"))
    except ValueError:
        hops = 0
    if hops > 0:
        chain = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return get_remote_address(request)


def _storage_uri() -> str:
    # slowapi uses the `limits` lib; "memory://" is the in-process default.
    return os.environ.get("RATE_LIMIT_STORAGE_URI", "memory://")


_enabled = os.environ.get("RATE_LIMIT_ENABLED", "true").lower() == "true"

limiter = Limiter(
    key_func=_client_key,
    storage_uri=_storage_uri(),
    enabled=_enabled,
    # Global default — any endpoint NOT explicitly decorated still gets a
    # generous cap so a runaway client can't melt an un-annotated route.
    default_limits=["600/minute"],
)


__all__ = ["limiter", "RateLimitExceeded"]
