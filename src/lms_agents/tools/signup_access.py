"""Who gets into Lulia after signing in with Google.

The order is fixed: Google's permanent id first, then a verified email that matches an
existing account, then the rules for a new person. Sign-up is open in production. If the
Super Admin closes it, a new person waits in `signup_requests` with no teacher row until
they are let in. Someone the admin declined stays out either way.

Linking a Google identity to an account whose password was never proven removes that
password and ends its sessions. Signing up with an email and password proves nothing about
who owns the address, so someone could otherwise register a teacher's email first and keep
a way in after the real owner arrives. A password set through an emailed reset link was
proven (`email_verified_at`), so it stays (Phase 65).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.account_access import forget as forget_account
from src.lms_agents.tools.admin_auth import get_super_admin_emails, is_super_admin
from src.lms_agents.tools.runtime_config import (
    admin_password_login_enabled, signup_email_listed, signups_open_by_default,
)

log = logging.getLogger(__name__)

SIGNUPS_OPEN_KEY = "signups_open"
CONSUMER_GOOGLE_DOMAINS = frozenset({"gmail.com", "googlemail.com"})
SYSTEM_TEACHER = "00000000-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str
    hosted_domain: str | None = None


@dataclass(frozen=True)
class SignInResult:
    status: str                    # ok | pending | declined | suspended | conflict
    teacher_id: str | None = None
    email: str | None = None
    name: str | None = None
    created: bool = False


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def verified_super_admin(email: str | None, hosted_domain: str | None) -> bool:
    """On a company domain the address alone proves nothing: Google's `hd` claim must agree."""
    address = normalize_email(email)
    if address not in get_super_admin_emails() or "@" not in address:
        return False
    domain = address.rsplit("@", 1)[1]
    if domain in CONSUMER_GOOGLE_DOMAINS:
        return True
    return (hosted_domain or "").strip().lower() == domain


def can_administer(email: str | None, google_sub: str | None, hosted_domain: str | None) -> bool:
    """With Google on in production, a super admin must have arrived through Google, even
    while teachers may also sign in with a password."""
    if not is_super_admin(email or ""):
        return False
    if admin_password_login_enabled():
        return True
    return bool(google_sub) and verified_super_admin(email, hosted_domain)


def signups_are_open(cur) -> bool:
    """The Super Admin's switch if it has been used, otherwise the deployment's default."""
    cur.execute("SELECT value FROM platform_settings WHERE key = %s", (SIGNUPS_OPEN_KEY,))
    row = cur.fetchone()
    if not row:
        return signups_open_by_default()
    value = row["value"] if isinstance(row, dict) else row[0]
    return value is True


def may_create_account(cur, email: str) -> bool:
    """For the password sign-up form."""
    address = normalize_email(email)
    cur.execute("SELECT status FROM signup_requests WHERE email = %s", (address,))
    row = cur.fetchone()
    status = (row["status"] if isinstance(row, dict) else row[0]) if row else None
    if status == "declined":
        return False
    return status == "approved" or signup_email_listed(address) or signups_are_open(cur)


def set_signups_open(conn, is_open: bool, admin_email: str) -> None:
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO platform_settings (key, value, updated_at, updated_by)
           VALUES (%s, %s, NOW(), %s)
           ON CONFLICT (key) DO UPDATE
              SET value = EXCLUDED.value, updated_at = NOW(), updated_by = EXCLUDED.updated_by""",
        (SIGNUPS_OPEN_KEY, Json(bool(is_open)), admin_email),
    )
    cur.close()


def _finish(row: dict, *, created: bool = False) -> SignInResult:
    if row["account_status"] != "active":
        return SignInResult("suspended", email=row["email"])
    return SignInResult("ok", str(row["teacher_id"]), row["email"], row["name"], created=created)


def _record_waiting(cur, identity: GoogleIdentity, email: str) -> None:
    cur.execute(
        """INSERT INTO signup_requests (email, name, google_sub, status, source)
           VALUES (%s, %s, %s, 'pending', 'google')
           ON CONFLICT (email) DO UPDATE
              SET name = COALESCE(EXCLUDED.name, signup_requests.name),
                  google_sub = COALESCE(EXCLUDED.google_sub, signup_requests.google_sub),
                  attempts = signup_requests.attempts + 1,
                  last_attempt_at = NOW()""",
        (email, identity.name or None, identity.sub),
    )


def _create_teacher(cur, identity: GoogleIdentity, email: str) -> dict | None:
    cur.execute(
        """INSERT INTO teachers
             (teacher_id, email, name, auth_provider, google_sub, google_hd,
              credits_purchased, clip_previews_used_this_month, last_active_at, email_verified_at)
           VALUES (%s::uuid, %s, %s, 'google', %s, %s, 0, 0, NOW(), NOW())
           ON CONFLICT DO NOTHING
           RETURNING teacher_id, email, name, account_status""",
        (str(uuid4()), email, (identity.name or email.split("@")[0])[:120], identity.sub, identity.hosted_domain),
    )
    return cur.fetchone()


def sign_in_google(conn, identity: GoogleIdentity) -> SignInResult:
    """Decide what this verified Google identity may do. Commits on success."""
    email = normalize_email(identity.email)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            "SELECT teacher_id, email, name, account_status FROM teachers WHERE google_sub = %s",
            (identity.sub,),
        )
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE teachers SET google_hd = %s WHERE teacher_id = %s", (identity.hosted_domain, row["teacher_id"]))
            conn.commit()
            return _finish(row)

        cur.execute(
            """SELECT teacher_id, email, name, account_status, google_sub,
                      email_verified_at IS NOT NULL AS proven
                 FROM teachers WHERE lower(email) = %s FOR UPDATE""",
            (email,),
        )
        row = cur.fetchone()
        if row:
            if row["google_sub"] and row["google_sub"] != identity.sub:
                conn.rollback()
                log.warning("google_signin_conflict", extra={"teacher_id": str(row["teacher_id"])})
                return SignInResult("conflict", email=email)
            if row["proven"]:
                cur.execute(
                    """UPDATE teachers SET google_sub = %s, google_hd = %s, auth_provider = 'google'
                        WHERE teacher_id = %s""",
                    (identity.sub, identity.hosted_domain, row["teacher_id"]),
                )
            else:
                # An unproven password may be someone else's: remove it and end its sessions.
                cur.execute(
                    """UPDATE teachers
                          SET google_sub = %s, google_hd = %s, auth_provider = 'google', password_hash = NULL,
                              email_verified_at = NOW(), sessions_valid_after = to_timestamp(%s)
                        WHERE teacher_id = %s""",
                    (identity.sub, identity.hosted_domain, time.time(), row["teacher_id"]),
                )
                cur.execute(
                    "UPDATE password_resets SET used_at = NOW() WHERE teacher_id = %s AND used_at IS NULL",
                    (row["teacher_id"],),
                )
            conn.commit()
            forget_account(str(row["teacher_id"]))
            return _finish(row)

        cur.execute("SELECT request_id, status FROM signup_requests WHERE email = %s FOR UPDATE", (email,))
        request = cur.fetchone()
        super_admin = verified_super_admin(email, identity.hosted_domain)

        if request and request["status"] == "declined" and not super_admin:
            _record_waiting(cur, identity, email)
            conn.commit()
            return SignInResult("declined", email=email)

        allowed = (
            super_admin
            or signup_email_listed(email)
            or signups_are_open(cur)
            or bool(request and request["status"] == "approved")
        )
        if not allowed:
            _record_waiting(cur, identity, email)
            conn.commit()
            return SignInResult("pending", email=email)

        row = _create_teacher(cur, identity, email)
        if row is None:     # another sign-in made the row a moment ago
            conn.rollback()
            cur.execute(
                "SELECT teacher_id, email, name, account_status FROM teachers WHERE google_sub = %s",
                (identity.sub,),
            )
            row = cur.fetchone()
            if not row:
                return SignInResult("conflict", email=email)
            return _finish(row)
        if request:
            cur.execute(
                """UPDATE signup_requests
                      SET status = 'approved', teacher_id = %s, google_sub = %s, last_attempt_at = NOW(),
                          decided_at = COALESCE(decided_at, NOW()), decided_by = COALESCE(decided_by, 'automatic')
                    WHERE request_id = %s""",
                (row["teacher_id"], identity.sub, request["request_id"]),
            )
        conn.commit()
        return _finish(row, created=True)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
