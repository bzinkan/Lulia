"""Independent, teacher-initiated Google Drive and Classroom authorization."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from cryptography.fernet import Fernet, InvalidToken

from src.lms_agents.tools import account_access, browser_sessions
from src.lms_agents.tools.db import bind_teacher, get_connection, get_dict_cursor, teacher_scope
from src.lms_agents.tools.runtime_config import TRUTHY, is_production

log = logging.getLogger(__name__)
PROVIDERS = ("drive", "classroom")
STATE_SECONDS = 600
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
CLASSROOM_COURSES_READ = "https://www.googleapis.com/auth/classroom.courses.readonly"
CLASSROOM_WORK_READ = "https://www.googleapis.com/auth/classroom.coursework.students.readonly"
CLASSROOM_SUBMISSIONS_READ = "https://www.googleapis.com/auth/classroom.student-submissions.students.readonly"
CLASSROOM_WORK_WRITE = "https://www.googleapis.com/auth/classroom.coursework.students"
# Asked for only when a teacher copies class lists (Phase 73): the names live in
# Lulia's class list and never reach a model (decision 10).
CLASSROOM_ROSTERS_READ = "https://www.googleapis.com/auth/classroom.rosters.readonly"


class GoogleConnectionError(RuntimeError):
    """Safe error category and message for the UI and refresh worker."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    client_id: str
    client_secret: str
    redirect_uri: str

    @property
    def scopes(self) -> tuple[str, ...]:
        if self.provider == "drive":
            return (DRIVE_FILE,)
        return (CLASSROOM_COURSES_READ, CLASSROOM_WORK_READ)


def provider_config(provider: str, env: Mapping[str, str] | None = None) -> ProviderConfig:
    if provider not in PROVIDERS:
        raise GoogleConnectionError("disabled", "This Google connection is unavailable.")
    env = os.environ if env is None else env
    prefix = f"GOOGLE_{provider.upper()}_INTEGRATION"
    api_url = (env.get("API_URL") or "http://localhost:8000").rstrip("/")
    return ProviderConfig(
        provider=provider,
        client_id=env.get(f"{prefix}_CLIENT_ID", "").strip(),
        client_secret=env.get(f"{prefix}_CLIENT_SECRET", "").strip(),
        redirect_uri=(env.get(f"{prefix}_REDIRECT_URI") or
                      f"{api_url}/api/v1/integrations/google/{provider}/callback").strip(),
    )


def _fernet(env: Mapping[str, str] | None = None) -> Fernet:
    env = os.environ if env is None else env
    try:
        return Fernet(env.get("GOOGLE_INTEGRATION_ENCRYPTION_KEY", "").encode())
    except ValueError as exc:
        raise GoogleConnectionError("unavailable", "Google token encryption is not configured.") from exc


def provider_enabled(provider: str, env: Mapping[str, str] | None = None) -> bool:
    env = os.environ if env is None else env
    if provider not in PROVIDERS:
        return False
    if env.get(f"GOOGLE_{provider.upper()}_INTEGRATION_ENABLED", "").strip().lower() not in TRUTHY:
        return False
    config = provider_config(provider, env)
    other = "classroom" if provider == "drive" else "drive"
    if not config.client_id or not config.client_secret or config.client_id in {
        env.get("GOOGLE_OAUTH_CLIENT_ID", "").strip(), provider_config(other, env).client_id,
    }:
        return False
    try:
        uri = urlsplit(config.redirect_uri)
        _fernet(env)
    except (GoogleConnectionError, ValueError):
        return False
    local = uri.scheme == "http" and uri.hostname in {"localhost", "127.0.0.1", "::1"}
    valid_scheme = uri.scheme == "https" or (local and not is_production(env))
    return bool(valid_scheme and uri.hostname and uri.username is None and
                not uri.query and not uri.fragment and
                uri.path.endswith(f"/integrations/google/{provider}/callback"))


def require_provider(provider: str) -> ProviderConfig:
    if not provider_enabled(provider):
        raise GoogleConnectionError("disabled", "This Google connection is unavailable.")
    return provider_config(provider)


def encrypt_tokens(tokens: dict) -> str:
    return _fernet().encrypt(json.dumps(tokens).encode()).decode()


def decrypt_tokens(encrypted: str) -> dict:
    try:
        tokens = json.loads(_fernet().decrypt(encrypted.encode()))
    except (InvalidToken, ValueError) as exc:
        raise GoogleConnectionError("reconnect", "Reconnect Google to refresh access.") from exc
    if not isinstance(tokens, dict):
        raise GoogleConnectionError("reconnect", "Reconnect Google to refresh access.")
    return tokens


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def authorization_url(
    config: ProviderConfig, state: str, nonce: str, verifier: str, write: bool, roster: bool = False,
) -> str:
    # The consent screen uses Google's canonical name; persisted Classroom grants
    # use its equivalent coursework name, including connections predating this flow.
    scopes = [CLASSROOM_SUBMISSIONS_READ if scope == CLASSROOM_WORK_READ else scope for scope in config.scopes]
    if config.provider == "classroom" and write:
        scopes.append(CLASSROOM_WORK_WRITE)
    if config.provider == "classroom" and roster:
        scopes.append(CLASSROOM_ROSTERS_READ)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({
        "client_id": config.client_id, "redirect_uri": config.redirect_uri,
        "response_type": "code", "scope": " ".join(("openid", "email", *scopes)), "state": state,
        "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "select_account consent",
    })
    return f"{AUTH_URL}?{query}"


def _token_expiration(payload: dict, now: datetime) -> str:
    if not isinstance(payload.get("access_token"), str) or not payload["access_token"]:
        raise GoogleConnectionError("unavailable", "Google did not return a usable token.")
    try:
        lifetime = int(payload["expires_in"])
        if lifetime <= 0 or lifetime > 86400:
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise GoogleConnectionError("unavailable", "Google did not return a usable token.") from exc
    return (now + timedelta(seconds=lifetime)).isoformat()


def _api_scopes(config: ProviderConfig, payload: dict) -> set[str]:
    scopes = set(str(payload.get("scope", "")).split())
    if config.provider == "classroom" and scopes.intersection({CLASSROOM_SUBMISSIONS_READ, CLASSROOM_WORK_WRITE}):
        # Both the canonical teacher-read grant and teacher-write grant authorize coursework reads.
        scopes.add(CLASSROOM_WORK_READ)
    return scopes


def token_from_response(
    config: ProviderConfig, payload: dict, write: bool, now: datetime, *, same_account: Mapping | None = None,
    roster: bool = False,
) -> tuple[dict | None, list[str]]:
    """Return validated credentials, or None to keep an identical existing grant."""
    required = set(config.scopes)
    returned = _api_scopes(config, payload)
    if not required.issubset(returned):
        raise GoogleConnectionError("missing_permissions", "Google did not grant every requested permission.")
    if config.provider == "classroom" and write:
        if CLASSROOM_WORK_WRITE not in returned:
            raise GoogleConnectionError("missing_draft_permission", "Google did not grant Classroom draft permission.")
        required.add(CLASSROOM_WORK_WRITE)
    if config.provider == "classroom" and roster:
        if CLASSROOM_ROSTERS_READ not in returned:
            raise GoogleConnectionError("missing_roster_permission", "Google did not grant permission to see class lists.")
        required.add(CLASSROOM_ROSTERS_READ)
    expires_at = _token_expiration(payload, now)
    refresh_token = payload.get("refresh_token")
    # Google can omit the refresh token on repeat consent. Only reuse the same
    # verified account's current grant when its capabilities match exactly.
    if ("refresh_token" not in payload and same_account and same_account["status"] == "connected"
            and set(same_account["granted_scopes"]) == required):
        saved_refresh = decrypt_tokens(same_account["encrypted_tokens"]).get("refresh_token")
        if isinstance(saved_refresh, str) and saved_refresh:
            return None, sorted(required)
    if not isinstance(refresh_token, str) or not refresh_token:
        raise GoogleConnectionError("offline_access_missing", "Google did not grant offline access. Try connecting again.")
    return {
        "access_token": payload["access_token"],
        "refresh_token": refresh_token,
        "expires_at": expires_at,
    }, sorted(required)


@contextmanager
def _transaction() -> Iterator:
    conn = get_connection()
    try:
        with conn, get_dict_cursor(conn) as cur:
            yield cur
    finally:
        conn.close()


def _lock_teacher(cur, teacher_id: str) -> None:
    cur.execute("SELECT account_status FROM teachers WHERE teacher_id = %s FOR UPDATE", (teacher_id,))
    row = cur.fetchone()
    if not row or row["account_status"] == "suspended":
        raise GoogleConnectionError("disconnected", "This Lulia account cannot connect Google.")


def _connection(cur, teacher_id: str, provider: str, *, for_update: bool = False):
    lock = " FOR UPDATE" if for_update else ""
    cur.execute(
        "SELECT * FROM google_integration_connections WHERE teacher_id = %s AND provider = %s" + lock,
        (teacher_id, provider),
    )
    return cur.fetchone()


def public_status(enabled: bool, row: Mapping | None = None) -> dict:
    row = row or {}
    status = row.get("status", "disconnected")
    connected = status == "connected"
    return {
        "enabled": enabled, "connected": connected, "email": row.get("email"),
        "daily_enabled": row.get("daily_enabled", False), "timezone": row.get("timezone") or "UTC",
        "last_success_at": row.get("last_success_at"), "status": status,
        "can_write": connected and CLASSROOM_WORK_WRITE in (row.get("granted_scopes") or []),
        "can_read_rosters": connected and CLASSROOM_ROSTERS_READ in (row.get("granted_scopes") or []),
    }


def list_status(teacher_id: str) -> dict:
    enabled = {provider: provider_enabled(provider) for provider in PROVIDERS}
    # Previously connected teachers can still disconnect after a rollout pause.
    with _transaction() as cur:
        cur.execute(
            "SELECT provider, email, daily_enabled, timezone, last_success_at, status, granted_scopes "
            "FROM google_integration_connections WHERE teacher_id = %s",
            (teacher_id,),
        )
        rows = {row["provider"]: row for row in cur.fetchall()}
    return {provider: public_status(enabled[provider], rows.get(provider)) for provider in PROVIDERS}


def set_sync_preference(teacher_id: str, provider: str, enabled: bool, zone: str | None) -> dict:
    require_provider(provider)
    if zone is not None:
        try:
            ZoneInfo(zone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise GoogleConnectionError("invalid_timezone", "Choose a valid timezone.") from exc
    with _transaction() as cur:
        cur.execute(
            """UPDATE google_integration_connections
               SET daily_enabled = %s, timezone = COALESCE(%s, timezone), updated_at = now()
               WHERE teacher_id = %s AND provider = %s AND (status = 'connected' OR NOT %s)
               RETURNING email, daily_enabled, timezone, last_success_at, status, granted_scopes""",
            (enabled, zone, teacher_id, provider, enabled),
        )
        row = cur.fetchone()
    if not row:
        raise GoogleConnectionError("disconnected", "Connect Google before scheduling checks.")
    return public_status(True, row)


def prepare_authorization(teacher_id: str, provider: str, origin: str, write: bool, roster: bool = False,
                          session_digest: str | None = None) -> str:
    config = require_provider(provider)
    if is_production() and not session_digest:
        raise GoogleConnectionError("stale", "Start the connection from your dashboard.")
    if write and provider != "classroom":
        raise GoogleConnectionError("denied", "Only Classroom supports draft permission.")
    if roster and provider != "classroom":
        raise GoogleConnectionError("denied", "Only Classroom has class lists.")
    handoff = secrets.token_urlsafe(32)
    with _transaction() as cur:
        _lock_teacher(cur, teacher_id)
        if write or roster:
            active = _connection(cur, teacher_id, provider)
            if not active or active["status"] != "connected":
                raise GoogleConnectionError("disconnected", "Connect Classroom before allowing more access.")
            # Asking for one extra permission keeps the other one the teacher already gave.
            granted = set(active["granted_scopes"] or [])
            write = write or CLASSROOM_WORK_WRITE in granted
            roster = roster or CLASSROOM_ROSTERS_READ in granted
        cur.execute(
            """INSERT INTO google_integration_oauth_attempts
                   (teacher_id, provider, origin, write_requested, roster_requested, handoff_digest,
                    session_digest, expires_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, now() + %s * interval '1 second')
               ON CONFLICT (teacher_id, provider) DO UPDATE
               SET origin = EXCLUDED.origin, write_requested = EXCLUDED.write_requested,
                   roster_requested = EXCLUDED.roster_requested,
                   session_digest = EXCLUDED.session_digest,
                   handoff_digest = EXCLUDED.handoff_digest, expires_at = EXCLUDED.expires_at,
                   state_digest = NULL, browser_digest = NULL, encrypted_verifier = NULL,
                   nonce = NULL, consumed_at = NULL""",
            (teacher_id, provider, origin, write, roster, _digest(handoff), session_digest, STATE_SECONDS),
        )
    return f"{config.redirect_uri.rsplit('/', 1)[0]}/authorize?{urlencode({'handoff': handoff})}"


def begin_authorization(provider: str, handoff: str, session_digest: str | None = None) -> tuple[str, str]:
    config = require_provider(provider)
    if not handoff or (is_production() and not session_digest):
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier, browser = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
    encrypted_verifier = _fernet().encrypt(verifier.encode()).decode()
    with _transaction() as cur:
        cur.execute(
            "SELECT * FROM security.google_begin(%s,%s,%s,%s,%s,%s,%s,%s)",
            (provider, _digest(handoff), session_digest, _digest(state), _digest(browser),
             encrypted_verifier, nonce, STATE_SECONDS),
        )
        attempt = cur.fetchone()
    if not attempt:
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    url = authorization_url(config, state, nonce, verifier, attempt["write_requested"], attempt["roster_requested"])
    return url, browser


def _session_current(attempt: Mapping) -> bool:
    digest = attempt.get("session_digest")
    if not digest:
        return not is_production()  # local bearer tests have no dashboard session
    teacher = str(attempt["teacher_id"])
    with teacher_scope(teacher):
        state = account_access.live_account_state(teacher)
    return bool(state and state.status == "active" and browser_sessions.handoff_is_current(
        digest, teacher, attempt["origin"], state.sessions_valid_after))


def consume_authorization(provider: str, state: str, cookie: str, session_digest: str | None = None) -> Mapping:
    require_provider(provider)
    if not state or not cookie:
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    with _transaction() as cur:
        cur.execute(
            "SELECT * FROM security.google_consume(%s,%s,%s)",
            (provider, _digest(state), _digest(cookie)),
        )
        row = cur.fetchone()
    if not row:
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    if (session_digest and session_digest != row["session_digest"]) or not _session_current(row):
        clear_authorization(row)
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    return row


def clear_authorization(attempt: Mapping) -> None:
    with _transaction() as cur:
        bind_teacher(cur, attempt["teacher_id"])
        cur.execute(
            """DELETE FROM google_integration_oauth_attempts
               WHERE teacher_id = %s AND provider = %s AND state_digest = %s AND consumed_at IS NOT NULL""",
            (attempt["teacher_id"], attempt["provider"], attempt["state_digest"]),
        )


def _verified_identity(claim_token: str, config: ProviderConfig, nonce: str) -> tuple[str, str]:
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token

    google_request = Request()

    def fetch_certificate(url, **kwargs):
        return google_request(url, timeout=12, **kwargs)

    claims = verify_oauth2_token(claim_token, fetch_certificate, config.client_id)
    if not hmac.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise GoogleConnectionError("failed", "Google returned an invalid account confirmation.")
    subject, email = str(claims.get("sub") or ""), str(claims.get("email") or "").strip()
    if not subject or "@" not in email or claims.get("email_verified") not in (True, "true"):
        raise GoogleConnectionError("failed", "Google did not verify this account's email.")
    return subject, email


async def _token_request(data: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(TOKEN_URL, data=data)
        if response.is_server_error or response.status_code == 429:
            raise GoogleConnectionError("unavailable", "Google is temporarily unavailable.")
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleConnectionError("unavailable", "Google is temporarily unavailable.") from exc
    if not isinstance(payload, dict):
        raise GoogleConnectionError("unavailable", "Google returned an invalid response.")
    if response.is_success:
        return payload
    if payload.get("error") == "invalid_grant":
        raise GoogleConnectionError("reconnect", "Google permission expired. Reconnect to continue.")
    if payload.get("error") in {"admin_policy_enforced", "org_internal", "restricted_client", "access_blocked"}:
        raise GoogleConnectionError("blocked", "Your school may need to allow Lulia in Google Workspace.")
    raise GoogleConnectionError("unavailable", "Google could not complete the connection.")


def _store_connection(attempt: Mapping, subject: str, email: str, config: ProviderConfig, payload: dict) -> None:
    teacher_id, provider = str(attempt["teacher_id"]), attempt["provider"]
    if not _session_current(attempt):
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
    with _transaction() as cur:
        bind_teacher(cur, teacher_id)
        _lock_teacher(cur, teacher_id)
        cur.execute(
            """DELETE FROM google_integration_oauth_attempts
               WHERE teacher_id = %s AND provider = %s AND state_digest = %s
                 AND consumed_at IS NOT NULL AND expires_at > now()
               RETURNING 1""",
            (teacher_id, provider, attempt["state_digest"]),
        )
        if not cur.fetchone():
            raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.")
        current = _connection(cur, teacher_id, provider, for_update=True)
        same_account = current if current and current["google_subject"] == subject else None
        roster = bool(attempt.get("roster_requested"))
        if (attempt["write_requested"] or roster) and not same_account:
            raise GoogleConnectionError("account_mismatch", "Choose the Google account already connected to Classroom.")
        tokens, scopes = token_from_response(
            config, payload, attempt["write_requested"], datetime.now(timezone.utc), same_account=same_account,
            roster=roster,
        )
        if tokens is None:
            # A simultaneous refresh may already be rotating the saved token.
            # Preserve its revision and encrypted credentials so it can finish.
            cur.execute(
                """UPDATE google_integration_connections SET email = %s, updated_at = now()
                   WHERE teacher_id = %s AND provider = %s AND email IS DISTINCT FROM %s""",
                (email, teacher_id, provider, email),
            )
            return
        if current and not same_account:
            # The source mappings and cached recommendations belong to the old account.
            cur.execute(
                "DELETE FROM google_integration_connections WHERE teacher_id = %s AND provider = %s",
                (teacher_id, provider),
            )
        revision = str(uuid4())
        cur.execute(
            """INSERT INTO google_integration_connections
                   (teacher_id, provider, google_subject, email, encrypted_tokens, granted_scopes, revision)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (teacher_id, provider) DO UPDATE
               SET email = EXCLUDED.email, encrypted_tokens = EXCLUDED.encrypted_tokens,
                   granted_scopes = EXCLUDED.granted_scopes, revision = EXCLUDED.revision,
                   status = 'connected', updated_at = now()""",
            (teacher_id, provider, subject, email, encrypt_tokens(tokens), scopes, revision),
        )


async def finish_authorization(attempt: Mapping, code: str) -> None:
    config = require_provider(attempt["provider"])
    try:
        verifier = _fernet().decrypt(attempt["encrypted_verifier"].encode()).decode()
    except InvalidToken as exc:
        raise GoogleConnectionError("stale", "This connection link expired. Try connecting again.") from exc
    payload = await _token_request({
        "code": code, "client_id": config.client_id, "client_secret": config.client_secret,
        "redirect_uri": config.redirect_uri, "grant_type": "authorization_code", "code_verifier": verifier,
    })
    claim = payload.get("id_token")
    if not isinstance(claim, str) or not claim:
        raise GoogleConnectionError("failed", "Google returned an invalid account confirmation.")
    subject, email = await asyncio.to_thread(_verified_identity, claim, config, attempt["nonce"])
    await asyncio.to_thread(_store_connection, attempt, subject, email, config, payload)


def _load_connection(teacher_id: str, provider: str):
    with _transaction() as cur:
        return _connection(cur, teacher_id, provider)


def _update_if_current(teacher_id: str, provider: str, row: Mapping, encrypted: str, status: str) -> bool:
    with _transaction() as cur:
        cur.execute(
            """UPDATE google_integration_connections
               SET encrypted_tokens = %s, status = %s, updated_at = now()
               WHERE teacher_id = %s AND provider = %s AND revision = %s AND encrypted_tokens = %s""",
            (encrypted, status, teacher_id, provider, row["revision"], row["encrypted_tokens"]),
        )
        return cur.rowcount == 1


async def get_access_token(
    teacher_id: str, provider: str, require_write: bool = False, *, expected_revision: str | UUID | None = None,
    require_roster: bool = False,
) -> str:
    """Get a current token, never updating an account that changed during a refresh."""
    config = require_provider(provider)
    for _ in range(2):
        row = await asyncio.to_thread(_load_connection, str(teacher_id), provider)
        if not row:
            raise GoogleConnectionError("disconnected", "Connect Google before continuing.")
        if expected_revision is not None and str(row["revision"]) != str(expected_revision):
            raise GoogleConnectionError("stale", "The Google connection changed. Try again.")
        if row["status"] != "connected":
            raise GoogleConnectionError("reconnect", "Reconnect Google to refresh access.")
        if require_write and CLASSROOM_WORK_WRITE not in (row["granted_scopes"] or []):
            raise GoogleConnectionError("write_required", "Allow Classroom draft creation first.")
        if require_roster and CLASSROOM_ROSTERS_READ not in (row["granted_scopes"] or []):
            raise GoogleConnectionError("roster_required", "Allow Lulia to see your Classroom class lists first.")
        now = datetime.now(timezone.utc)
        try:
            tokens = decrypt_tokens(row["encrypted_tokens"])
            expires = datetime.fromisoformat(tokens["expires_at"])
            if expires > now + timedelta(minutes=1):
                return tokens["access_token"]
            refreshed = await _token_request({
                "client_id": config.client_id, "client_secret": config.client_secret,
                "refresh_token": tokens["refresh_token"], "grant_type": "refresh_token",
            })
            granted = set(row["granted_scopes"] or [])
            if "scope" in refreshed and not granted.issubset(_api_scopes(config, refreshed)):
                raise GoogleConnectionError("reconnect", "Google permissions changed. Reconnect to continue.")
            tokens["expires_at"] = _token_expiration(refreshed, now)
            tokens["access_token"] = refreshed["access_token"]
            if isinstance(refreshed.get("refresh_token"), str) and refreshed["refresh_token"]:
                tokens["refresh_token"] = refreshed["refresh_token"]
        except GoogleConnectionError as exc:
            if exc.code != "reconnect":
                raise
            if await asyncio.to_thread(_update_if_current, str(teacher_id), provider, row,
                                       row["encrypted_tokens"], "reconnect"):
                raise
            continue
        except (TypeError, ValueError, KeyError) as exc:
            if await asyncio.to_thread(_update_if_current, str(teacher_id), provider, row,
                                       row["encrypted_tokens"], "reconnect"):
                raise GoogleConnectionError("reconnect", "Reconnect Google to refresh access.") from exc
            continue
        if await asyncio.to_thread(_update_if_current, str(teacher_id), provider, row,
                                   encrypt_tokens(tokens), "connected"):
            return tokens["access_token"]
    raise GoogleConnectionError("stale", "The Google connection changed. Try again.")


def disconnect(teacher_id: str, provider: str) -> bool:
    """Clear local data even if Google's revocation endpoint is unavailable."""
    if provider not in PROVIDERS:
        raise GoogleConnectionError("disabled", "This Google connection is unavailable.")
    with _transaction() as cur:
        _lock_teacher(cur, teacher_id)
        cur.execute(
            "DELETE FROM google_integration_oauth_attempts WHERE teacher_id = %s AND provider = %s",
            (teacher_id, provider),
        )
        cur.execute(
            """DELETE FROM google_integration_connections WHERE teacher_id = %s AND provider = %s
               RETURNING encrypted_tokens""",
            (teacher_id, provider),
        )
        row = cur.fetchone()
        if provider == "drive":
            # The passages Lulia kept from linked Drive files go with the connection (Phase 77).
            cur.execute("DELETE FROM knowledge_sources WHERE teacher_id = %s AND upload_lane = 'google_drive'", (teacher_id,))
        if not row:
            return True
        # Serialize disconnect with new consent for this teacher. Google revokes all tokens
        # for the project, so sending the revocation after concurrent consent risks revoking it.
        try:
            token = decrypt_tokens(row["encrypted_tokens"])["refresh_token"]
            result = httpx.post(REVOKE_URL, data={"token": token}, timeout=5)
            if result.is_success:
                return True
            if result.status_code == 400 and result.json().get("error") == "invalid_token":
                return True
        except (GoogleConnectionError, httpx.HTTPError, AttributeError, KeyError, ValueError, TypeError):
            pass
        log.warning("google_integration_revoke_incomplete", extra={"provider": provider})
        return False
