"""
Teacher auth — bcrypt password hashing + JWT session tokens.

Public:
  hash_password(plaintext) -> str           # for /auth/register
  verify_password(plaintext, hashed) -> bool# for /auth/login
  make_token(teacher_id, email) -> str      # JWT for the client
  decode_token(token) -> dict | None        # for require_teacher
  require_teacher                           # FastAPI dependency
                                              -> teacher_id (str)

Dev bypass:
  Set DEV_AUTH_BYPASS=1 to allow the legacy `?teacher_id=<uuid>`
  query/form/json fallback when no Authorization header is present.
  OFF when unset — a deploy that forgets the variable fails closed.
  docker-compose.yml turns it on for the local api service.

Boot guard:
  validate_auth_config() (called from main.py startup) refuses to start a
  production/staging process when JWT_SECRET is unset or the bypass is on,
  and logs a warning for the same conditions everywhere else.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from starlette.concurrency import run_in_threadpool

from src.lms_agents.tools.account_access import account_state, cached_account_state, session_is_current
from src.lms_agents.tools.db import PoolExhausted

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

JWT_ALG = "HS256"
JWT_EXP_HOURS = int(os.environ.get("JWT_EXP_HOURS", "168"))  # 7 days


def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if secret:
        return secret
    # Dev fallback — DERIVE from DB password so it's stable per dev box.
    # Production never reaches this line: validate_auth_config() refuses to
    # boot a prod/staging process without JWT_SECRET.
    fallback = os.environ.get("DB_PASSWORD", "devpassword") + "_lulia_jwt_dev"
    return fallback


_TRUTHY = ("1", "true", "yes", "on")


def _dev_bypass_enabled() -> bool:
    """Legacy `?teacher_id=` fallback. OFF unless DEV_AUTH_BYPASS is explicitly
    truthy. An unset variable (a cloud deploy that forgot it) must fail closed,
    never open — before 2026-11 unset meant ON and every anonymous request
    resolved to the seed teacher."""
    return (os.environ.get("DEV_AUTH_BYPASS") or "0").strip().lower() in _TRUTHY


def _deployment_env() -> str:
    """Normalized deployment name: ENVIRONMENT (what the .env files set) first,
    then ENV (what the exception handler historically read)."""
    return (os.environ.get("ENVIRONMENT") or os.environ.get("ENV") or "").strip().lower()


_PROD_LIKE = ("production", "prod", "staging", "stage")


def is_prod_like_env() -> bool:
    return _deployment_env() in _PROD_LIKE


def validate_auth_config() -> list[str]:
    """Boot-time guard against the two fail-open misconfigurations.

    Returns the list of problems found. In a prod-like environment any problem
    raises RuntimeError so the process never serves traffic misconfigured;
    elsewhere each problem is logged as a warning and startup continues.
    """
    problems: list[str] = []
    if not os.environ.get("JWT_SECRET"):
        problems.append(
            "JWT_SECRET is unset; session tokens are signed with a key derived from DB_PASSWORD"
        )
    if _dev_bypass_enabled():
        problems.append(
            "DEV_AUTH_BYPASS is on; requests without a bearer token resolve to a "
            "teacher_id from the query string, or to the seed teacher"
        )
    if problems and is_prod_like_env():
        raise RuntimeError(
            f"Refusing to start with ENVIRONMENT={_deployment_env()!r}: " + "; ".join(problems)
        )
    for problem in problems:
        log.warning("auth_config_warning", extra={"problem": problem})
    return problems


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plaintext: str) -> str:
    return _pwd_context.hash(plaintext)


def verify_password(plaintext: str, hashed: str) -> bool:
    if not plaintext or not hashed:
        return False
    try:
        return _pwd_context.verify(plaintext, hashed)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------

def make_token(teacher_id: str, email: str, *, idp: str | None = None, issued_at: int | None = None) -> str:
    """Issue a session JWT. `idp` records how the person proved who they are.

    `issued_at` (epoch seconds) lets a password change issue the new token at exactly the
    moment it ended the older ones, on the same clock."""
    now = datetime.fromtimestamp(issued_at, timezone.utc) if issued_at else datetime.now(timezone.utc)
    payload = {
        "sub": str(teacher_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=JWT_EXP_HOURS)).timestamp()),
    }
    if idp:
        payload["idp"] = idp
    return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALG)


def decode_token(token: str) -> Optional[dict]:
    """Verify + decode. Returns claims dict or None on any error."""
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=[JWT_ALG])
    except JWTError as e:
        log.debug(f"[Auth] JWT decode failed: {e}")
        return None


# ---------------------------------------------------------------------------
# require_teacher — the FastAPI dependency every protected route uses
# ---------------------------------------------------------------------------

# `auto_error=False` lets us fall through to the dev-bypass path before 401-ing.
_bearer = HTTPBearer(auto_error=False)


async def require_teacher(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> str:
    """
    Resolve the authenticated teacher_id for this request.

    Order of resolution:
      1. `Authorization: Bearer <jwt>` header (production path).
      2. DEV_AUTH_BYPASS=1: legacy `teacher_id` from query string / form /
         json body. Keeps existing dashboard + scripts working while we
         migrate every route to real auth.
      3. Otherwise → 401.

    Returns the teacher_id (str). Routers that need extra claims should
    call `decode_token(creds.credentials)` themselves.
    """
    # Path 1: Bearer token
    if creds and creds.credentials:
        claims = decode_token(creds.credentials)
        if claims and claims.get("sub"):
            teacher_id = str(claims["sub"])
            # A session token outlives a suspension or a password change unless it is checked here.
            state = cached_account_state(teacher_id)
            if state is None:
                try:
                    state = await run_in_threadpool(account_state, teacher_id)
                except PoolExhausted as exc:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="database_busy"
                    ) from exc
            if state.status == "suspended":
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="account_suspended")
            if not session_is_current(state, claims.get("iat")):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="session_ended",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return teacher_id
        # Header was present but invalid — fail loudly even in dev.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Path 2: dev bypass (legacy teacher_id param)
    if _dev_bypass_enabled():
        # Query string
        qs_tid = request.query_params.get("teacher_id")
        if qs_tid:
            return qs_tid
        # Form body — only if already buffered (avoid re-reading streams)
        try:
            ct = (request.headers.get("content-type") or "").lower()
            if "application/x-www-form-urlencoded" in ct or "multipart/form-data" in ct:
                form = await request.form()
                form_tid = form.get("teacher_id")
                if form_tid:
                    return str(form_tid)
        except Exception:
            pass
        # JSON body — peek without consuming the request stream
        try:
            ct = (request.headers.get("content-type") or "").lower()
            if "application/json" in ct:
                body_bytes = await request.body()
                if body_bytes:
                    import json as _json
                    body = _json.loads(body_bytes)
                    if isinstance(body, dict):
                        body_tid = body.get("teacher_id")
                        if body_tid:
                            # Stash so downstream `await request.json()` works
                            # by re-parsing from the cached body.
                            return str(body_tid)
        except Exception:
            pass
        # Last-ditch dev fallback: the seed teacher.
        return "00000000-0000-0000-0000-000000000001"

    # Path 3: hard fail
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def assert_owner_or_403(authenticated_teacher_id: str, resource_teacher_id: str) -> None:
    """Raise 403 if the authenticated teacher doesn't own the resource.
    Use after `require_teacher` for every CRUD on a tenant-scoped resource.
    """
    if str(authenticated_teacher_id) != str(resource_teacher_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this resource",
        )
