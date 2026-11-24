"""
Teacher auth — register, login, current-user.

Phase 28: real auth replaces the stub. Email + password creates a teacher
row with a bcrypt password_hash; login returns a JWT the dashboard stores
as the Authorization Bearer token. `/me` round-trips the token to the
teacher record so the dashboard can hydrate the current user on app boot.

Google sign-in lives in `routers/google_signin.py` and issues the same JWT. Once
Google is set up in production, it is the only way in (`password_signin_enabled`).
"""
import os
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, EmailStr, Field

from src.lms_agents.tools.auth import (
    decode_token, hash_password, make_token, require_teacher, verify_password,
)
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import google_signin_configured, password_signin_enabled
from src.lms_agents.tools.signup_access import can_administer, may_create_account, verified_super_admin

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
    access_token: str
    token_type: str = "bearer"
    teacher_id: str
    email: str
    name: str


class MeResponse(BaseModel):
    teacher_id: str
    email: str
    name: str
    tier: str | None = None
    state_code: str | None = None
    onboarding_complete: bool | None = None
    is_super_admin: bool = False
    report_share_synthetic: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)
USE_GOOGLE = "Please use Continue with Google."


@router.get("/providers")
async def providers():
    """Which ways of signing in this deployment offers. Public."""
    return {"google": google_signin_configured(), "password": password_signin_enabled()}


@router.post("/register", response_model=TokenResponse)
@limiter.limit("10/minute")
async def register(request: Request, req: RegisterRequest):
    """
    Email/password registration. Returns a JWT the client stores as
    Authorization Bearer for subsequent API calls.
    """
    if not password_signin_enabled():
        raise HTTPException(status_code=403, detail=USE_GOOGLE)
    email = req.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Invalid email")

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        if not may_create_account(cur, email):
            raise HTTPException(status_code=403, detail="New accounts aren't available right now.")
        cur.execute("SELECT teacher_id FROM teachers WHERE email = %s", (email,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        teacher_id = str(uuid4())
        state_code = (req.state_code or "").strip().upper() or None
        cur.execute(
            """INSERT INTO teachers
                 (teacher_id, email, name, password_hash, auth_provider,
                  state_code, credits_purchased, clip_previews_used_this_month)
               VALUES (%s::uuid, %s, %s, %s, 'email', %s, 0, 0)""",
            (teacher_id, email, req.name.strip(), hash_password(req.password), state_code),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    token = make_token(teacher_id, email)
    return TokenResponse(
        access_token=token, teacher_id=teacher_id,
        email=email, name=req.name.strip(),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit("20/minute")
async def login(request: Request, req: LoginRequest):
    """Verify email/password, return a JWT."""
    if not password_signin_enabled():
        raise HTTPException(status_code=403, detail=USE_GOOGLE)
    email = req.email.strip().lower()
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT teacher_id, email, name, password_hash, account_status
               FROM teachers WHERE email = %s""",
            (email,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if not row or not row.get("password_hash") or not verify_password(req.password, row["password_hash"]):
        # Same response shape for "no such user" and "wrong password" so
        # callers can't enumerate accounts.
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if row.get("account_status") == "suspended":
        raise HTTPException(status_code=403, detail="account_suspended")

    token = make_token(str(row["teacher_id"]), row["email"])
    return TokenResponse(
        access_token=token, teacher_id=str(row["teacher_id"]),
        email=row["email"], name=row["name"],
    )


@router.get("/me", response_model=MeResponse)
async def me(teacher_id: str = Depends(require_teacher)):
    """Return the current authenticated teacher's profile."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT teacher_id, email, name, tier, state_code, onboarding_complete,
                      google_sub, google_hd
               FROM teachers WHERE teacher_id = %s::uuid""",
            (teacher_id,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Teacher not found")
    return MeResponse(
        teacher_id=str(row["teacher_id"]),
        email=row["email"],
        name=row["name"],
        tier=row.get("tier"),
        state_code=row.get("state_code"),
        onboarding_complete=row.get("onboarding_complete"),
        is_super_admin=can_administer(row["email"], row.get("google_sub"), row.get("google_hd")),
        report_share_synthetic=(
            bool(row.get("google_sub")) and verified_super_admin(row["email"], row.get("google_hd"))
        ),
    )
