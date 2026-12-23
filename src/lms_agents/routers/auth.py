"""Teacher registration, login, profile and password management."""
import asyncio
import re
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, EmailStr, Field

from src.lms_agents.config.feature_flags import browser_assistant_enabled, create_video_enabled, report_share_extension_ids

from src.lms_agents.tools import browser_sessions, password_reset
from src.lms_agents.tools.admin_auth import is_super_admin
from src.lms_agents.tools.auth import hash_password, make_token, require_teacher, verify_password
from src.lms_agents.tools.db import get_connection, set_identity_context
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import (
    google_signin_configured, password_signin_enabled, signin_origins,
)
from src.lms_agents.tools.signup_access import SYSTEM_TEACHER, can_administer, may_create_account
from src.lms_agents.tools.standards_match import STATE_NAMES

router = APIRouter(prefix="/auth", tags=["Auth"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    # Two-letter state code (e.g. "OH"). Drives the default standards framework:
    # a teacher's state standards become the automatic default for their classes
    # unless they switch to custom or national. Optional so Google-OAuth signups
    # and existing rows aren't blocked; the onboarding/settings UI can set it later.
    state_code: str | None = Field(None, min_length=2, max_length=2)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str | None = None
    token_type: str = "cookie"
    teacher_id: str
    email: str
    name: str
    new_teacher: Literal[True] | None = None


class MeResponse(BaseModel):
    teacher_id: str
    email: str
    name: str
    tier: str | None = None
    state_code: str | None = None
    onboarding_complete: bool | None = None
    school_name: str | None = None
    workspace_environment: str | None = None
    is_super_admin: bool = False
    browser_assistant_enabled: bool = False
    humanities_sources_enabled: bool = False
    create_video_enabled: bool = False
    browser_assistant_extension_ids: list[str] = Field(default_factory=list)
    has_password: bool = False
    signs_in_with_google: bool = False


class StateRequest(BaseModel):
    state_code: str = Field(min_length=2, max_length=2)


class ForgotRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    origin: str = Field("", max_length=200)


class LinkRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ResetRequest(LinkRequest):
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)
USE_GOOGLE = "Please use Continue with Google."
LINK_EXPIRED = "This link has expired or was already used. Please ask for a new one."


def _require_passwords() -> None:
    if not password_signin_enabled():
        raise HTTPException(status_code=403, detail=USE_GOOGLE)


def _choose_origin(requested: str) -> str:
    """Reset links go back to a site people sign in from, never to an address a caller names."""
    allowed = signin_origins()
    wanted = (requested or "").strip().rstrip("/")
    return wanted if wanted in allowed else allowed[0]


async def _session(request: Request, response: Response, teacher_id: str, email: str, name: str,
                   *, issued_at: float | None = None, idp: str = "password", created: bool = False) -> TokenResponse:
    # Creation belongs to this response only. Never persist it in the session or infer it from onboarding.
    result = TokenResponse(teacher_id=teacher_id, email=email, name=name)
    if created and teacher_id != SYSTEM_TEACHER and not is_super_admin(email):
        result.new_teacher = True
    if browser_sessions.legacy_local_request(request):
        result.access_token = make_token(teacher_id, email, idp=idp, issued_at=issued_at)
        result.token_type = "bearer"
    else:
        await browser_sessions.issue(request, response, teacher_id, idp, issued_at or time.time())
    return result


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    await browser_sessions.end(request, response)


@router.get("/providers")
async def providers():
    """Which ways of signing in this deployment offers. Public."""
    return {"google": google_signin_configured(), "password": password_signin_enabled()}


@router.post("/register", response_model=TokenResponse, response_model_exclude_none=True)
@limiter.limit("10/minute")
async def register(request: Request, req: RegisterRequest, response: Response):
    """Create a new teacher and start a fresh session."""
    set_identity_context()
    _require_passwords()
    await browser_sessions.login_guard(request)
    email = req.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Invalid email")
    problem = password_reset.password_problem(req.password, email)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    password_hash = await asyncio.to_thread(hash_password, req.password)

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        if not may_create_account(cur, email):
            raise HTTPException(status_code=403, detail="New accounts aren't available right now.")
        cur.execute("SELECT teacher_id FROM teachers WHERE email = %s", (email,))
        if cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail="An account already uses this email. Sign in, or reset your password.",
            )

        teacher_id = str(uuid4())
        state_code = (req.state_code or "").strip().upper() or None
        cur.execute(
            """INSERT INTO teachers
                 (teacher_id, email, name, password_hash, auth_provider,
                  state_code, credits_purchased, clip_previews_used_this_month)
               VALUES (%s::uuid, %s, %s, %s, 'email', %s, 0, 0)""",
            (teacher_id, email, req.name.strip(), password_hash, state_code),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    return await _session(request, response, teacher_id, email, req.name.strip(), created=True)


@router.post("/login", response_model=TokenResponse, response_model_exclude_none=True)
@limiter.limit("20/minute")
async def login(request: Request, req: LoginRequest, response: Response):
    """Verify email/password and rotate the browser session."""
    set_identity_context()
    started = time.time()
    _require_passwords()
    await browser_sessions.login_guard(request)
    email = req.email.strip().lower()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        # Wait for a concurrent password reset that holds the row lock. A
        # login started before a later change is also denied by the cutoff.
        cur.execute(
            """SELECT teacher_id, email, name, password_hash, account_status
               FROM teachers WHERE email = %s FOR SHARE""",
            (email,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    good = bool(row and row.get("password_hash")) and await asyncio.to_thread(
        verify_password, req.password, row["password_hash"],
    )
    if not good:
        # Same response shape for "no such user" and "wrong password" so
        # callers can't enumerate accounts.
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if row.get("account_status") == "suspended":
        raise HTTPException(status_code=403, detail="account_suspended")

    if row.get("account_status") != "active":
        raise HTTPException(status_code=403, detail="account_unavailable")
    return await _session(request, response, str(row["teacher_id"]), row["email"], row["name"], issued_at=started)


# ---------------------------------------------------------------------------
# Forgotten and changed passwords (Phase 65)
# ---------------------------------------------------------------------------

@router.post("/password/forgot")
@limiter.limit("5/minute")
async def forgot_password(request: Request, req: ForgotRequest, background: BackgroundTasks):
    """Email a reset link. The answer is the same, and immediate, whether or not the
    address has an account; the work happens after the response."""
    _require_passwords()
    await browser_sessions.login_guard(request)
    set_identity_context()
    background.add_task(password_reset.request_reset, req.email, _choose_origin(req.origin))
    return {"ok": True}


@router.post("/password/reset/check")
@limiter.limit("20/minute")
async def check_reset_link(request: Request, req: LinkRequest):
    """Is this link still good? Lets the page say so before the teacher types anything."""
    set_identity_context()
    _require_passwords()
    await browser_sessions.login_guard(request)
    email = await asyncio.to_thread(password_reset.link_email, req.token)
    return {"valid": bool(email), "email": email}


@router.post("/password/reset", response_model=TokenResponse, response_model_exclude_none=True)
@limiter.limit("10/minute")
async def reset_password(request: Request, req: ResetRequest, response: Response):
    """Set a new password from an emailed link, end every older session, sign in."""
    set_identity_context()
    _require_passwords()
    await browser_sessions.login_guard(request)
    try:
        done = await asyncio.to_thread(password_reset.complete_reset, req.token, req.password)
    except password_reset.PasswordProblem as problem:
        raise HTTPException(status_code=400, detail=str(problem))
    if not done:
        raise HTTPException(status_code=410, detail=LINK_EXPIRED)
    return await _session(request, response, done.teacher_id, done.email, done.name, issued_at=done.issued_at)


@router.post("/password/change", response_model=TokenResponse, response_model_exclude_none=True)
@limiter.limit("10/minute")
async def change_password(
    request: Request, req: ChangePasswordRequest, response: Response, teacher_id: str = Depends(require_teacher),
):
    """Change a known password. Other devices are signed out; this one gets a new token."""
    _require_passwords()
    await browser_sessions.login_guard(request)
    try:
        done = await asyncio.to_thread(
            password_reset.change_password, teacher_id, req.current_password, req.new_password,
        )
    except password_reset.NoPassword:
        raise HTTPException(status_code=409, detail="no_password")
    except password_reset.WrongPassword:
        raise HTTPException(status_code=400, detail="Your current password is not right.")
    except password_reset.PasswordProblem as problem:
        raise HTTPException(status_code=400, detail=str(problem))
    return await _session(request, response, done.teacher_id, done.email, done.name, issued_at=done.issued_at)


@router.get("/me", response_model=MeResponse)
async def me(request: Request, response: Response, teacher_id: str = Depends(require_teacher)):
    """Return the current authenticated teacher's profile."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT teacher_id, email, name, tier, state_code, school_name, onboarding_complete, workspace_environment,
                      google_sub, google_hd, password_hash IS NOT NULL AS has_password
               FROM teachers WHERE teacher_id = %s::uuid""",
            (teacher_id,),
        )
        row = cur.fetchone()
        from src.lms_agents.tools.humanities_sources import pilot_enabled
        entitled = bool(row) and browser_assistant_enabled(teacher_id, cur=cur)
        source_pilot = bool(row) and pilot_enabled(teacher_id, cur=cur)
        video_enabled = bool(row) and create_video_enabled(teacher_id, cur=cur)
    finally:
        cur.close()
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Teacher not found")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    if session := getattr(request.state, "web_session", None):
        response.headers[browser_sessions.CSRF] = session["csrf"]
        response.headers["Vary"] = "Origin, Cookie"
    return MeResponse(
        teacher_id=str(row["teacher_id"]),
        email=row["email"],
        name=row["name"],
        tier=row.get("tier"),
        state_code=row.get("state_code"),
        onboarding_complete=row.get("onboarding_complete"),
        school_name=row.get("school_name"),
        workspace_environment=row.get("workspace_environment"),
        is_super_admin=can_administer(row["email"], row.get("google_sub"), row.get("google_hd")),
        browser_assistant_enabled=entitled,
        humanities_sources_enabled=source_pilot,
        create_video_enabled=video_enabled,
        browser_assistant_extension_ids=report_share_extension_ids(pilot_teacher=True) if entitled else [],
        has_password=bool(row.get("has_password")),
        signs_in_with_google=bool(row.get("google_sub")),
    )


@router.put("/me/state")
async def set_state(req: StateRequest, teacher_id: str = Depends(require_teacher)):
    """The teacher's state, changed in Settings (Phase 141).

    It names the standards Lulia reaches for first from now on. Nothing already made is rewritten: units, taught
    marks and sheets keep the standards they were made with. `standards_loaded` says whether Lulia has that
    state's list, so the page can say when it will use national standards instead.
    """
    code = req.state_code.strip().upper()
    if code not in STATE_NAMES:
        raise HTTPException(status_code=400, detail="Choose a state from the list.")
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("UPDATE teachers SET state_code = %s WHERE teacher_id = %s::uuid", (code, teacher_id))
        if cur.rowcount != 1:
            raise HTTPException(status_code=404, detail="Teacher not found")
        cur.execute(
            """SELECT EXISTS (SELECT 1 FROM standards_frameworks
                               WHERE tier = 'state' AND state_code = %s AND is_active = true) AS loaded""",
            (code,),
        )
        loaded = bool(cur.fetchone()["loaded"])
        conn.commit()
    finally:
        cur.close()
        conn.close()
    return {"state_code": code, "standards_loaded": loaded}
