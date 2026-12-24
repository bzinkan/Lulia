"""Sign in with Google: the OpenID Connect redirect flow.

This asks only for name, email and profile. Classroom and Drive access is a separate
consent in `tools/google_auth.py`, so signing in never asks a teacher for their classes.

Each attempt keeps its state, nonce and PKCE verifier in Redis for ten minutes, and uses
them once. The state is tied to the browser that started it by an HttpOnly cookie. After
Google answers, the browser gets a one-time code good for a minute, in the URL fragment,
which the same browser trades for an HttpOnly session cookie. The one-time
code alone cannot create a session on a different browser.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import urlencode

import httpx

from src.lms_agents.tools.redis_client import get_redis
from src.lms_agents.tools.signup_access import GoogleIdentity

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = "openid email profile"
STATE_SECONDS = 600
CODE_SECONDS = 60

_STATE_PREFIX = "google_signin:state:"
_CODE_PREFIX = "google_signin:code:"


class GoogleSignInError(Exception):
    """The attempt failed. The message is for logs, never for the page."""


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def client_id() -> str:
    return (os.environ.get("GOOGLE_OAUTH_CLIENT_ID") or "").strip()


def client_secret() -> str:
    return (os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET") or "").strip()


def redirect_uri() -> str:
    explicit = (os.environ.get("GOOGLE_SIGNIN_REDIRECT") or "").strip()
    if explicit:
        return explicit
    base = (os.environ.get("API_URL") or "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auth/google/callback"


def begin_sign_in(origin: str) -> tuple[str, str]:
    """Return Google's URL and the secret the browser must hold until it comes back."""
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    browser_secret = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    record = {"nonce": nonce, "verifier": verifier, "browser": _digest(browser_secret), "origin": origin}
    get_redis().setex(_STATE_PREFIX + _digest(state), STATE_SECONDS, json.dumps(record))
    query = urlencode({
        "client_id": client_id(),
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    return f"{AUTH_URL}?{query}", browser_secret


def consume_state(state: str, browser_secret: str | None) -> dict:
    """Use the attempt once. A replayed, expired or foreign state stops here."""
    if not state:
        raise GoogleSignInError("missing state")
    raw = get_redis().getdel(_STATE_PREFIX + _digest(state))
    if not raw:
        raise GoogleSignInError("unknown or used state")
    record = json.loads(raw)
    if not hmac.compare_digest(record["browser"], _digest(browser_secret or "")):
        raise GoogleSignInError("state belongs to another browser")
    return record


def exchange_code(code: str, verifier: str) -> str:
    response = httpx.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": client_id(),
            "client_secret": client_secret(),
            "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
        timeout=15,
    )
    if response.status_code != 200:
        raise GoogleSignInError(f"token exchange returned {response.status_code}")
    id_token_value = response.json().get("id_token")
    if not id_token_value:
        raise GoogleSignInError("no id token")
    return id_token_value


def _verify_with_google(token: str) -> dict:
    """Signature, audience, expiry and issuer, against Google's published keys."""
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(token, Request(), client_id())


def identity_from_claims(claims: dict, nonce: str) -> GoogleIdentity:
    if claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
        raise GoogleSignInError("wrong issuer")
    if claims.get("aud") != client_id():
        raise GoogleSignInError("wrong audience")
    if not hmac.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise GoogleSignInError("wrong nonce")
    if claims.get("email_verified") not in (True, "true"):
        raise GoogleSignInError("email not verified")
    sub, email = str(claims.get("sub") or ""), str(claims.get("email") or "").strip().lower()
    if not sub or "@" not in email:
        raise GoogleSignInError("missing identity")
    return GoogleIdentity(
        sub=sub,
        email=email,
        name=str(claims.get("name") or "").strip()[:120],
        hosted_domain=(str(claims["hd"]).strip().lower() if claims.get("hd") else None),
    )


def finish_sign_in(code: str, record: dict) -> GoogleIdentity:
    token = exchange_code(code, record["verifier"])
    return identity_from_claims(_verify_with_google(token), record["nonce"])


def _login_key(code: str, browser_secret: str) -> str:
    return _CODE_PREFIX + _digest(browser_secret + ":" + code)


def issue_login_code(teacher_id: str, email: str, name: str, origin: str, browser_secret: str,
                     *, created: bool = False) -> str:
    code = secrets.token_urlsafe(32)
    payload = {"teacher_id": teacher_id, "email": email, "name": name, "origin": origin, "iat": time.time()}
    if created:
        payload["created"] = True
    get_redis().setex(_login_key(code, browser_secret), CODE_SECONDS, json.dumps(payload))
    return code


def redeem_login_code(code: str, browser_secret: str | None) -> dict | None:
    if not code or not browser_secret:
        return None
    raw = get_redis().getdel(_login_key(code, browser_secret))
    return json.loads(raw) if raw else None
