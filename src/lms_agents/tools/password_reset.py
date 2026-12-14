"""Forgotten passwords, reset links and password changes (Phase 65).

A reset link carries a random token in the URL fragment (`/reset-password#token=...`), so
it never reaches a server log or a Referer header. Only a SHA-256 of the token is stored.
A link works once, for an hour, and using it voids the teacher's other open links. At most
three links an hour go to one address, whoever asks.

Asking for a link says nothing about whether an account exists: the endpoint answers the
same way at once and does this work afterwards (`request_reset`). The email never quotes
the account's name, because anyone can type a name into the sign-up form.

A reset or a change ends every older session (`teachers.sessions_valid_after`, checked in
`tools/auth.require_teacher`), and the new session token is issued at that same second.
A reset also proves the person reads the address (`email_verified_at`). A Google-only
account can use a reset link to add a password; that needs the inbox, so it is safe.
"""
from __future__ import annotations

import hashlib
import html
import logging
import secrets
import time
from dataclasses import dataclass

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import account_access
from src.lms_agents.tools.auth import hash_password, verify_password
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.email_sender import Email, send_email

log = logging.getLogger(__name__)

LINK_MINUTES = 60
MAX_LINKS_PER_HOUR = 3
MIN_LENGTH = 8
MAX_BYTES = 72   # bcrypt reads no further than this

# The passwords people reach for first. Not a breach list: a floor.
COMMON = frozenset({
    "password", "password1", "password12", "password123", "passw0rd", "12345678", "123456789",
    "1234567890", "11111111", "00000000", "87654321", "qwertyui", "qwerty123", "iloveyou",
    "abcd1234", "abc12345", "letmein1", "welcome1", "teacher1", "teacher123", "student1",
    "lulialessonlab", "lulia123", "school123", "changeme",
})


class PasswordProblem(ValueError):
    """A new password the teacher must change. The message is for the page."""


class WrongPassword(Exception):
    pass


class NoPassword(Exception):
    """The account signs in with Google only, so there is no current password to check."""


@dataclass(frozen=True)
class PasswordSet:
    teacher_id: str
    email: str
    name: str
    issued_at: float       # the new session token's iat; every older token is void


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def password_problem(password: str, email: str | None = None) -> str | None:
    """What is wrong with a new password, in words for the page, or None."""
    if len(password or "") < MIN_LENGTH:
        return f"Use at least {MIN_LENGTH} characters."
    if len(password.encode("utf-8")) > MAX_BYTES:
        return f"Use at most {MAX_BYTES} characters."
    lowered = password.strip().lower()
    address = normalize_email(email)
    if address and (lowered == address or lowered == address.split("@", 1)[0]):
        return "Don't use your email address as your password."
    if lowered in COMMON or len(set(password)) < 3:
        return "That password is too easy to guess. Try a short phrase."
    return None


def check_new_password(password: str, email: str | None = None) -> None:
    problem = password_problem(password, email)
    if problem:
        raise PasswordProblem(problem)


# ------------------------------------------------------------------ asking for a link

def reset_link(origin: str, token: str) -> str:
    return f"{origin.rstrip('/')}/reset-password#token={token}"


def reset_email(to: str, link: str, *, has_password: bool) -> Email:
    if has_password:
        subject = "Reset your Lulia Lesson Lab password"
        lead = f"Someone asked to reset the password for the Lulia Lesson Lab account {to}."
        action = "Choose a new password"
        quiet = "If it wasn't you, you can ignore this email. Your password stays the same."
    else:
        subject = "Set a password for Lulia Lesson Lab"
        lead = (
            f"Someone asked to set a password for the Lulia Lesson Lab account {to}. "
            "You sign in with Google now; a password lets you sign in with your email too."
        )
        action = "Set a password"
        quiet = "If it wasn't you, you can ignore this email. Nothing changes."
    window = f"The link works once, for the next {LINK_MINUTES} minutes."
    text = f"Hello,\n\n{lead}\n\n{action}:\n{link}\n\n{window}\n{quiet}\n\nLulia Lesson Lab\n"
    page = f"""<!DOCTYPE html><html><body style="margin:0;background:#F5EDE0;font-family:Helvetica,Arial,sans-serif;color:#1C1917">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#FFFFFF;border-radius:14px;padding:32px">
<tr><td style="font-family:Georgia,serif;font-size:24px;color:#D86C52;padding-bottom:16px">Lulia Lesson Lab</td></tr>
<tr><td style="font-size:15px;line-height:1.5;padding-bottom:24px">{html.escape(lead)}</td></tr>
<tr><td style="padding-bottom:24px"><a href="{html.escape(link, quote=True)}" style="display:inline-block;background:#D86C52;color:#FFFFFF;text-decoration:none;font-weight:bold;font-size:15px;padding:12px 22px;border-radius:10px">{html.escape(action)}</a></td></tr>
<tr><td style="font-size:13px;line-height:1.5;color:#78716C">{html.escape(window)}<br>{html.escape(quiet)}</td></tr>
</table></td></tr></table></body></html>"""
    return Email(to=to, subject=subject, text=text, html=page)


def request_reset(email: str, origin: str) -> bool:
    """Email a link if this is an active account and the hourly limit allows. Never raises.

    Runs after the response has gone, so its timing says nothing about the account.
    Returns whether an email was sent (for tests and logs only)."""
    address = normalize_email(email)
    if "@" not in address:
        return False
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT teacher_id, email, account_status, password_hash IS NOT NULL AS has_password
                 FROM teachers WHERE lower(email) = %s""",
            (address,),
        )
        row = cur.fetchone()
        if not row or row["account_status"] != "active":
            conn.rollback()
            return False
        cur.execute(
            """SELECT COUNT(*) AS n FROM password_resets
                WHERE teacher_id = %s AND created_at > NOW() - INTERVAL '1 hour'""",
            (row["teacher_id"],),
        )
        if cur.fetchone()["n"] >= MAX_LINKS_PER_HOUR:
            conn.rollback()
            log.info("password_reset_throttled", extra={"teacher_id": str(row["teacher_id"])})
            return False
        token = secrets.token_urlsafe(32)
        cur.execute(
            """INSERT INTO password_resets (token_hash, teacher_id, expires_at)
               VALUES (%s, %s, NOW() + make_interval(mins => %s))""",
            (_digest(token), row["teacher_id"], LINK_MINUTES),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - background work: log, never raise
        log.error("password_reset_request_failed", extra={"error": type(exc).__name__})
        if conn is not None:
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        return False
    finally:
        if conn is not None:
            conn.close()

    sent = send_email(reset_email(row["email"], reset_link(origin, token), has_password=row["has_password"]))
    log.info("password_reset_requested", extra={"teacher_id": str(row["teacher_id"]), "sent": sent})
    return sent


# ------------------------------------------------------------------ using a link

def link_email(token: str) -> str | None:
    """The address an open link belongs to, so the page can say whose password it sets."""
    if not token:
        return None
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT t.email FROM password_resets r JOIN teachers t USING (teacher_id)
                WHERE r.token_hash = %s AND r.used_at IS NULL AND r.expires_at > NOW()
                  AND t.account_status = 'active'""",
            (_digest(token),),
        )
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        cur.close()
        conn.close()


def _store_password(cur, teacher_id: str, password: str, *, proves_email: bool) -> float:
    """Write the new hash, end older sessions and void open links. Returns the cutoff."""
    cutoff = round(time.time(), 6)
    cur.execute(
        f"""UPDATE teachers
               SET password_hash = %s, password_changed_at = NOW(),
                   sessions_valid_after = to_timestamp(%s)
                   {", email_verified_at = COALESCE(email_verified_at, NOW())" if proves_email else ""}
             WHERE teacher_id = %s""",
        (hash_password(password), cutoff, teacher_id),
    )
    cur.execute(
        "UPDATE password_resets SET used_at = NOW() WHERE teacher_id = %s AND used_at IS NULL",
        (teacher_id,),
    )
    return cutoff


def complete_reset(token: str, password: str) -> PasswordSet | None:
    """Set the password from a link. None when the link is unknown, used, expired or the
    account is paused. Raises PasswordProblem, leaving the link open, for a weak password."""
    if not token:
        return None
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT t.teacher_id, t.email, t.name, t.account_status
                 FROM password_resets r JOIN teachers t USING (teacher_id)
                WHERE r.token_hash = %s AND r.used_at IS NULL AND r.expires_at > NOW()
                FOR UPDATE OF r, t""",
            (_digest(token),),
        )
        row = cur.fetchone()
        if not row or row["account_status"] != "active":
            conn.rollback()
            return None
        check_new_password(password, row["email"])
        teacher_id = str(row["teacher_id"])
        cutoff = _store_password(cur, teacher_id, password, proves_email=True)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    account_access.forget(teacher_id)
    log.info("password_reset_completed", extra={"teacher_id": teacher_id})
    return PasswordSet(teacher_id, row["email"], row["name"], cutoff)


def change_password(teacher_id: str, current: str, new: str) -> PasswordSet:
    """A signed-in teacher changes a password they know. Ends their other sessions.

    Raises NoPassword for a Google-only account (it adds one through an emailed link),
    WrongPassword, or PasswordProblem."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            "SELECT email, name, password_hash FROM teachers WHERE teacher_id = %s::uuid FOR UPDATE",
            (teacher_id,),
        )
        row = cur.fetchone()
        if not row or not row["password_hash"]:
            raise NoPassword()
        if not verify_password(current, row["password_hash"]):
            raise WrongPassword()
        check_new_password(new, row["email"])
        if new == current:
            raise PasswordProblem("Choose a password different from your current one.")
        cutoff = _store_password(cur, teacher_id, new, proves_email=False)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    account_access.forget(teacher_id)
    log.info("password_changed", extra={"teacher_id": teacher_id})
    return PasswordSet(str(teacher_id), row["email"], row["name"], cutoff)
