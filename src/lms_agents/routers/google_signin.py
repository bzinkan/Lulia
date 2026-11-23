"""Sign in with Google. The flow and its protections are described in tools/google_signin.py."""
import asyncio
import logging
import os
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from src.lms_agents.tools import account_access, google_signin
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import google_signin_configured, signin_origins
from src.lms_agents.tools.signup_access import sign_in_google

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/google", tags=["Auth"])

COOKIE_NAME = "lulia_google_signin"
COOKIE_PATH = "/api/v1/auth/google"


def _choose_origin(requested: str) -> str:
    allowed = signin_origins()
    wanted = (requested or "").strip().rstrip("/")
    return wanted if wanted in allowed else allowed[0]


def _cookie_secure() -> bool:
    api_url = os.environ.get("API_URL") or ""
    return api_url.startswith("https://")


def _back_to_login(origin: str, outcome: str) -> RedirectResponse:
    response = RedirectResponse(f"{origin}/login?{urlencode({'google': outcome})}", status_code=302)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH)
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
        COOKIE_NAME, browser_secret, max_age=google_signin.STATE_SECONDS,
        httponly=True, secure=_cookie_secure(), samesite="lax", path=COOKIE_PATH,
    )
    return response


@router.get("/callback")
@limiter.limit("30/minute")
async def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    """Google sends the browser back here."""
    fallback = signin_origins()[0]
    if not google_signin_configured():
        return _back_to_login(fallback, "error")
    try:
        record = await asyncio.to_thread(google_signin.consume_state, state, request.cookies.get(COOKIE_NAME))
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
        google_signin.issue_login_code, result.teacher_id, result.email, result.name,
    )
    response = RedirectResponse(f"{origin}/auth/done#code={login_code}", status_code=302)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH)
    return response


class ExchangeRequest(BaseModel):
    code: str = Field(min_length=20, max_length=200)


@router.post("/exchange")
@limiter.limit("30/minute")
async def exchange(request: Request, req: ExchangeRequest):
    """Trade the one-time code for a session token."""
    login = await asyncio.to_thread(google_signin.redeem_login_code, req.code)
    if not login:
        raise HTTPException(status_code=401, detail="This sign-in link has expired. Please sign in again.")
    account_access.forget(login["teacher_id"])
    if account_access.account_status(login["teacher_id"]) == "suspended":
        raise HTTPException(status_code=403, detail="account_suspended")
    return {
        "access_token": make_token(login["teacher_id"], login["email"], idp="google"),
        "token_type": "bearer",
        "teacher_id": login["teacher_id"],
        "email": login["email"],
        "name": login["name"],
    }
