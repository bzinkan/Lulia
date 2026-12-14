"""Revocable dashboard sessions. Only the browser holds the random cookie value.

The dashboard and API have separate origins. The public files site is a
same-site sibling, so SameSite cookies alone cannot authorize a request.
Every browser call needs the dashboard origin and a non-simple request header.
Only /auth/me can bootstrap a tab's in-memory CSRF value. A stale tab must
never act as a different teacher after the browser's cookie changes.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from src.lms_agents.tools.redis_client import get_redis
from src.lms_agents.tools.runtime_config import is_production, signin_origins

CSRF = "X-Lulia-CSRF"
CLIENT = "X-Lulia-Client"
SESSION_SECONDS = 12 * 3600
ADMIN_SECONDS = 3600
_PREFIX = "lulia:web:v1:"


def cookie_name() -> str:
    return "__Host-lulia" if is_production() else "lulia_dev_session"


def dashboard_origins() -> list[str]:
    origins = signin_origins()
    if not is_production() and not os.getenv("SIGNIN_ORIGINS") and not os.getenv("DASHBOARD_URL"):
        origins = ["http://localhost:3000", "http://localhost:3001"]
    return [o for o in origins if o not in {"*", "null"} and (not is_production() or o.startswith("https://"))]


class SessionCors:
    """A hosted activity can submit answers, with no credentialed API access."""
    def __init__(self, app, *, allow_origins, files_endpoint):
        from starlette.middleware.cors import CORSMiddleware
        files = urlsplit(files_endpoint)
        self.files = f"{files.scheme}://{files.netloc}" if files.netloc else None
        self.dashboard = CORSMiddleware(
            app, allow_origins=allow_origins, allow_credentials=True, allow_methods=["*"],
            allow_headers=["*"], expose_headers=["x-request-id", "content-disposition", CSRF])
        self.activity = CORSMiddleware(
            app, allow_origins=[self.files] if self.files else [], allow_credentials=False,
            allow_methods=["POST"], allow_headers=["Content-Type"])

    async def __call__(self, scope, receive, send):
        from starlette.datastructures import Headers
        if (scope["type"] == "http" and self.files and scope["method"] in {"POST", "OPTIONS"}
                and Headers(scope=scope).get("origin") == self.files
                and re.fullmatch(r"/api/v1/interactive/[a-fA-F0-9-]{36}/submit", scope["path"])):
            return await self.activity(scope, receive, send)
        return await self.dashboard(scope, receive, send)


def legacy_local_request(request: Request) -> bool:
    """Compatibility for local command-line and test clients only."""
    return (not is_production() and "origin" not in request.headers and CLIENT not in request.headers
            and cookie_name() not in request.cookies and "sec-fetch-site" not in request.headers)


def check_client(request: Request) -> str:
    origin = request.headers.get("origin")
    if (origin not in dashboard_origins() or request.headers.get(CLIENT) != "dashboard"
            or "authorization" in request.headers or "x-admin-token" in request.headers):
        raise HTTPException(status_code=403, detail="dashboard_required")
    return origin


async def login_guard(request: Request) -> None:
    # Before sign-in there is no session to bind. Both checks are enforced
    # before account creation, password writes and one-time code consumption.
    if not legacy_local_request(request):
        check_client(request)


def _key(token: str) -> str:
    return _PREFIX + hashlib.sha256(token.encode()).hexdigest()


def handoff_digest(request: Request) -> str | None:
    """A one-way session reference. Never send the dashboard cookie to Google."""
    token = request.cookies.get(cookie_name())
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def handoff_is_current(digest: str, teacher_id: str, origin: str, valid_after: float | None) -> bool:
    """A Strict cookie may be absent on the cross-site OAuth return."""
    if not re.fullmatch("[0-9a-f]{64}", digest):
        return False
    try:
        raw = get_redis().get(_PREFIX + digest)
        payload = json.loads(raw) if raw else {}
        return (payload.get("sub") == teacher_id and payload.get("origin") == origin
                and payload.get("iat", 0) >= (valid_after or 0))
    except Exception:
        return False


def _store(token: str, payload: dict, previous: str | None) -> None:
    store = get_redis()
    if previous:
        store.delete(_key(previous))
    if not store.setex(_key(token), SESSION_SECONDS, json.dumps(payload)):
        raise RuntimeError("session write failed")


async def _run(operation, *args):
    try:
        return await run_in_threadpool(operation, *args)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="session_store_unavailable") from exc


async def issue(request: Request, response: Response, teacher_id: str, idp: str, issued_at: float) -> None:
    origin = check_client(request)
    token = secrets.token_urlsafe(32)
    payload = {"sub": str(teacher_id), "idp": idp, "iat": issued_at,
               "origin": origin, "csrf": secrets.token_urlsafe(32)}
    await _run(_store, token, payload, request.cookies.get(cookie_name()))
    response.set_cookie(cookie_name(), token, max_age=SESSION_SECONDS, path="/",
                        secure=is_production(), httponly=True, samesite="strict")
    response.headers[CSRF] = payload["csrf"]
    response.headers["Cache-Control"] = "private, no-store"


def _load(token: str) -> dict | None:
    raw = get_redis().get(_key(token))
    return json.loads(raw) if raw else None


def _file_read(request: Request, origin: str) -> bool:
    # Media elements and browser download navigations cannot attach custom
    # headers. The file handler also checks the signed session-bound grant.
    if request.method != "GET" or not re.fullmatch(r"/api/v1/assignments/files/[A-Za-z0-9_=-]+", request.url.path):
        return False
    if origin not in dashboard_origins():
        return False
    if "origin" in request.headers:
        return request.headers["origin"] == origin
    if request.headers.get("sec-fetch-site") not in {"same-site", "same-origin"}:
        return False
    if "referer" in request.headers:
        ref = urlsplit(request.headers["referer"])
        return f"{ref.scheme}://{ref.netloc}" == origin
    return request.headers.get("sec-fetch-mode") in {"navigate", "no-cors"}


async def read(request: Request) -> dict:
    token = request.cookies.get(cookie_name())
    if not token:
        raise HTTPException(status_code=401, detail="session_ended")
    session = await _run(_load, token)
    if not session or not session.get("origin") or not session.get("sub") or not session.get("csrf"):
        raise HTTPException(status_code=401, detail="session_ended")
    if _file_read(request, session["origin"]):
        request.state.web_session = session
        return session
    if check_client(request) != session["origin"]:
        raise HTTPException(status_code=401, detail="session_ended")
    if request.method != "GET" or request.url.path != "/api/v1/auth/me" or CSRF in request.headers:
        supplied = request.headers.get(CSRF, "")
        if not hmac.compare_digest(supplied.encode(), session["csrf"].encode()):
            raise HTTPException(status_code=403, detail="session_mismatch")
    request.state.web_session = session
    return session


async def end(request: Request, response: Response) -> None:
    # An old tab cannot terminate the new account's session. An unavailable
    # store cannot be treated as a successful logout.
    check_client(request)
    token = request.cookies.get(cookie_name())
    if token:
        await read(request)
        await _run(lambda: get_redis().delete(_key(token)))
    response.delete_cookie(cookie_name(), path="/", httponly=True, secure=is_production(), samesite="strict")
    response.headers["Cache-Control"] = "private, no-store"


async def elevate(request: Request) -> None:
    # Update only a still-live teacher session. Never recreate a revoked one.
    key = _key(request.cookies[cookie_name()])
    updated = dict(request.state.web_session, admin_until=time.time() + ADMIN_SECONDS)
    if not await _run(lambda: get_redis().set(key, json.dumps(updated), xx=True, keepttl=True)):
        raise HTTPException(status_code=401, detail="session_ended")
