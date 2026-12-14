"""Teacher-controlled Google connections, independent of Lulia sign-in."""
import logging
import os
from typing import Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from src.lms_agents.tools import browser_sessions, google_connections as connections
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import signin_origins

log = logging.getLogger(__name__)
router = APIRouter(prefix="/integrations/google", tags=["Google connections"])
Provider = Literal["drive", "classroom"]
_PRIVATE_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


class ConnectRequest(BaseModel):
    write: bool = False
    roster: bool = False


class SyncPreference(BaseModel):
    daily_enabled: bool
    timezone: str | None = Field(default=None, min_length=1, max_length=128)


def _teacher_error(exc: connections.GoogleConnectionError) -> HTTPException:
    status = {
        "disabled": 404, "disconnected": 409, "reconnect": 409, "write_required": 409, "roster_required": 409,
        "stale": 409, "invalid_timezone": 422, "unavailable": 503,
    }.get(exc.code, 403)
    return HTTPException(status_code=status, detail={"code": exc.code, "message": str(exc)})


def _cookie_name(provider: Provider) -> str:
    return f"lulia_google_integration_{provider}"


def _cookie_path(provider: Provider) -> str:
    return urlsplit(connections.provider_config(provider).redirect_uri).path


def _settings_redirect(origin: str, provider: Provider, result: str, *, clear_cookie: bool = True) -> RedirectResponse:
    query = urlencode({"google_integration": provider, "google_result": result})
    response = RedirectResponse(f"{origin}/settings?{query}", status_code=303, headers=_PRIVATE_HEADERS)
    if clear_cookie:
        response.delete_cookie(_cookie_name(provider), path=_cookie_path(provider))
    return response


@router.get("")
async def status(teacher_id: str = Depends(require_teacher)):
    states = await run_in_threadpool(connections.list_status, teacher_id)
    return JSONResponse(jsonable_encoder({"providers": states}), headers=_PRIVATE_HEADERS)


@router.post("/{provider}/connect")
@limiter.limit("20/minute")
async def start(
    request: Request, provider: Provider, req: ConnectRequest | None = None, teacher_id: str = Depends(require_teacher),
):
    origins = signin_origins()
    requested = request.headers.get("origin", "").rstrip("/")
    origin = requested if requested in origins else origins[0]
    try:
        url = await run_in_threadpool(
            connections.prepare_authorization, teacher_id, provider, origin,
            bool(req and req.write), bool(req and req.roster), browser_sessions.handoff_digest(request),
        )
    except connections.GoogleConnectionError as exc:
        raise _teacher_error(exc) from exc
    return JSONResponse({"authorization_url": url}, headers=_PRIVATE_HEADERS)


@router.get("/{provider}/authorize")
@limiter.limit("30/minute")
async def authorize(request: Request, provider: Provider, handoff: str = Query(default="", max_length=100)):
    try:
        url, browser_secret = await run_in_threadpool(
            connections.begin_authorization, provider, handoff, browser_sessions.handoff_digest(request))
    except connections.GoogleConnectionError:
        return _settings_redirect(signin_origins()[0], provider, "failed", clear_cookie=False)
    response = RedirectResponse(url, status_code=303, headers=_PRIVATE_HEADERS)
    response.set_cookie(
        _cookie_name(provider), browser_secret, max_age=connections.STATE_SECONDS, httponly=True,
        secure=connections.provider_config(provider).redirect_uri.startswith("https://"),
        samesite="lax", path=_cookie_path(provider),
    )
    return response


@router.get("/{provider}/callback")
@limiter.limit("30/minute")
async def callback(
    request: Request, provider: Provider,
    code: str = Query(default="", max_length=2048),
    state: str = Query(default="", max_length=100),
    error: str = Query(default="", max_length=100),
):
    try:
        attempt = await run_in_threadpool(
            connections.consume_authorization, provider, state, request.cookies.get(_cookie_name(provider), ""),
            browser_sessions.handoff_digest(request),
        )
    except connections.GoogleConnectionError:
        return _settings_redirect(signin_origins()[0], provider, "failed", clear_cookie=False)
    origin = attempt["origin"] if attempt["origin"] in signin_origins() else signin_origins()[0]
    result = "failed"
    try:
        if error in {"admin_policy_enforced", "org_internal", "restricted_client", "access_blocked"}:
            result = "blocked"
        elif error == "access_denied":
            result = "denied"
        elif code and not error:
            await connections.finish_authorization(attempt, code)
            result = "connected"
    except connections.GoogleConnectionError as exc:
        if exc.code in {"blocked", "missing_permissions", "missing_draft_permission", "missing_roster_permission",
                        "offline_access_missing", "account_mismatch"}:
            result = exc.code
        log.info("google_connection_callback_rejected", extra={"provider": provider, "category": exc.code})
    except Exception as exc:  # Google responses can contain confidential values. Keep them out of logs.
        log.warning("google_connection_callback_failed", extra={"provider": provider, "category": type(exc).__name__})
    finally:
        try:
            await run_in_threadpool(connections.clear_authorization, attempt)
        except Exception as exc:
            log.warning("google_connection_state_cleanup_failed", extra={"category": type(exc).__name__})
    return _settings_redirect(origin, provider, result)


@router.patch("/{provider}")
async def set_daily(provider: Provider, req: SyncPreference, teacher_id: str = Depends(require_teacher)):
    try:
        return await run_in_threadpool(
            connections.set_sync_preference, teacher_id, provider, req.daily_enabled, req.timezone,
        )
    except connections.GoogleConnectionError as exc:
        raise _teacher_error(exc) from exc


@router.delete("/{provider}")
async def disconnect(provider: Provider, teacher_id: str = Depends(require_teacher)):
    try:
        revoked = await run_in_threadpool(connections.disconnect, teacher_id, provider)
    except connections.GoogleConnectionError as exc:
        raise _teacher_error(exc) from exc
    return {"disconnected": True, "revoked": revoked}


@router.post("/drive/picker-token")
async def picker_token(teacher_id: str = Depends(require_teacher)):
    key = os.environ.get("GOOGLE_DRIVE_PICKER_DEVELOPER_KEY", "").strip()
    app_id = os.environ.get("GOOGLE_DRIVE_PICKER_APP_ID", "").strip()
    try:
        connections.require_provider("drive")
        if not key or key == "unset" or not app_id.isascii() or not app_id.isdecimal():
            raise connections.GoogleConnectionError("unavailable", "Drive Picker is not configured.")
        access_token = await connections.get_access_token(teacher_id, "drive")
    except connections.GoogleConnectionError as exc:
        raise _teacher_error(exc) from exc
    return JSONResponse(
        {"access_token": access_token, "developer_key": key, "app_id": app_id},
        headers=_PRIVATE_HEADERS,
    )
