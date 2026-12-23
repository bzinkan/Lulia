"""Sign in with Google. The flow and its protections are described in tools/google_signin.py."""
import asyncio
import logging
import os
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from src.lms_agents.tools import account_access, browser_sessions, google_signin
from src.lms_agents.routers.auth import TokenResponse, _session
from src.lms_agents.tools.db import get_connection, set_identity_context, set_teacher_context
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import google_signin_configured, is_production, signin_origins
from src.lms_agents.tools.signup_access import sign_in_google

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/google", tags=["Auth"])


def _cookie_name() -> str:
    return "__Host-lulia_google_signin" if is_production() else "lulia_google_signin"


def _choose_origin(requested: str) -> str:
    allowed = signin_origins()
    wanted = (requested or "").strip().rstrip("/")
    return wanted if wanted in allowed else allowed[0]


def _cookie_secure() -> bool:
    api_url = os.environ.get("API_URL") or ""
    return is_production() or api_url.startswith("https://")


def _back_to_login(origin: str, outcome: str) -> RedirectResponse:
    response = RedirectResponse(f"{origin}/login?{urlencode({'google': outcome})}", status_code=302)
    response.delete_cookie(_cookie_name(), path="/", secure=_cookie_secure(), httponly=True)
    return response


@router.get("/start")
@limiter.limit("20/minute")
async def start(request: Request, origin: str = ""):
    """Send the browser to Google."""
    if not google_signin_configured():
        raise HTTPException(status_code=404, detail="Google sign-in is not set up")
    chosen = _choose_origin(origin)
    try:
        url, browser_secret = await asyncio.to_thread(google_signin.begin_sign_in, chosen)
    except Exception as exc:  # noqa: BLE001 - Redis down: fail closed, with a page the teacher can read
        log.error("google_signin_start_failed", extra={"error": type(exc).__name__})
        return _back_to_login(chosen, "error")
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        _cookie_name(), browser_secret, max_age=google_signin.STATE_SECONDS,
        httponly=True, secure=_cookie_secure(), samesite="lax", path="/",
    )
    return response


@router.get("/callback")
@limiter.limit("30/minute")
async def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    """Google sends the browser back here."""
    set_identity_context()
    fallback = signin_origins()[0]
    if not google_signin_configured():
        return _back_to_login(fallback, "error")
    try:
        record = await asyncio.to_thread(google_signin.consume_state, state, request.cookies.get(_cookie_name()))
    except Exception as exc:  # noqa: BLE001
        log.warning("google_signin_bad_state", extra={"error": type(exc).__name__})
        return _back_to_login(fallback, "error")

    origin = record["origin"]
    if error or not code:
        return _back_to_login(origin, "cancelled")

    try:
        identity = await asyncio.to_thread(google_signin.finish_sign_in, code, record)
    except Exception as exc:  # noqa: BLE001 - never echo Google's answer to the page
        log.warning("google_signin_failed", extra={"error": type(exc).__name__})
        return _back_to_login(origin, "error")

    conn = get_connection()
    try:
        result = sign_in_google(conn, identity)
    except Exception as exc:  # noqa: BLE001
        log.error("google_signin_account_failed", extra={"error": type(exc).__name__})
        return _back_to_login(origin, "error")
    finally:
        conn.close()

    if result.status != "ok":
        return _back_to_login(origin, result.status)

    login_code = await asyncio.to_thread(
        google_signin.issue_login_code, result.teacher_id, result.email, result.name, origin,
        request.cookies[_cookie_name()], created=result.created,
    )
    # Keep the initiating browser's proof until the dashboard exchanges the code.
    return RedirectResponse(f"{origin}/auth/done#code={login_code}", status_code=302)


class ExchangeRequest(BaseModel):
    code: str = Field(min_length=20, max_length=200)


@router.post("/exchange", response_model=TokenResponse, response_model_exclude_none=True)
@limiter.limit("30/minute")
async def exchange(request: Request, req: ExchangeRequest, response: Response):
    """Trade the one-time code for a session token."""
    set_identity_context()
    await browser_sessions.login_guard(request)
    login = await asyncio.to_thread(google_signin.redeem_login_code, req.code, request.cookies.get(_cookie_name()))
    if not login:
        raise HTTPException(status_code=401, detail="This sign-in link has expired. Please sign in again.")
    if not browser_sessions.legacy_local_request(request) and login.get("origin") != request.headers.get("origin"):
        raise HTTPException(status_code=403, detail="sign_in_origin_mismatch")
    response.delete_cookie(_cookie_name(), path="/", secure=_cookie_secure(), httponly=True)
    set_teacher_context(login["teacher_id"])
    account_access.forget(login["teacher_id"])
    state = await asyncio.to_thread(account_access.account_status, login["teacher_id"])
    if state == "suspended":
        raise HTTPException(status_code=403, detail="account_suspended")
    if state != "active":
        raise HTTPException(status_code=503, detail="account_status_unavailable")
    return await _session(request, response, login["teacher_id"], login["email"], login["name"],
                          issued_at=login.get("iat"), idp="google", created=login.get("created") is True)
