"""Is this account allowed in right now, and which of its sessions still count?

A session token lasts a week, so a suspension has to be checked on the request, not at
sign-in. So does a password change or reset (Phase 65): it ends every session token
issued before it (`teachers.sessions_valid_after`), so whoever had the old password, or
a device left signed in, is out. The answer is held for a few seconds per teacher, which
keeps this to about one small query per active teacher every half minute. The same query
records when the teacher was last here, at most once every ten minutes, so "active" can
mean real use.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from src.lms_agents.tools.db import PoolExhausted, get_connection

log = logging.getLogger(__name__)

CACHE_SECONDS = 30
MAX_CACHED = 5000


@dataclass(frozen=True)
class AccountState:
    status: str | None                     # 'active', 'suspended', or None when unknown
    sessions_valid_after: int | None = None  # epoch seconds; older session tokens are void


_UNKNOWN = AccountState(None)
_cache: dict[str, tuple[float, AccountState]] = {}
_pending_reads: dict[str, object] = {}
_lock = threading.Lock()


def account_state(teacher_id: str, *, clock=time.monotonic) -> AccountState:
    """Read the account's status and session cutoff without caching a stale lookup."""
    while True:
        now = clock()
        with _lock:
            hit = _cache.get(teacher_id)
            if hit and hit[0] > now:
                return hit[1]
            read = _pending_reads.setdefault(teacher_id, object())

        state = None
        try:
            state = _read_account_state(teacher_id)
        finally:
            with _lock:
                # A forgotten or superseded lookup must read again or use a newer cached answer.
                current = _pending_reads.get(teacher_id) is read
                if current:
                    del _pending_reads[teacher_id]
                    if state is not None:
                        if len(_cache) >= MAX_CACHED:
                            _cache.clear()
                        _cache[teacher_id] = (now + CACHE_SECONDS, state)
        if current:
            return state if state is not None else _UNKNOWN


def _read_account_state(teacher_id: str) -> AccountState | None:
    """An ordinary database outage leaves the state unknown and uncached."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            """WITH seen AS (
                   UPDATE teachers SET last_active_at = NOW()
                    WHERE teacher_id = %s::uuid AND account_status = 'active'
                      AND (last_active_at IS NULL OR last_active_at < NOW() - INTERVAL '10 minutes')
               )
               SELECT account_status, FLOOR(EXTRACT(EPOCH FROM sessions_valid_after))::bigint
                 FROM teachers WHERE teacher_id = %s::uuid""",
            (teacher_id, teacher_id),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
    except PoolExhausted:
        raise
    except Exception as exc:  # noqa: BLE001 - see the docstring
        log.warning("account_status_unavailable", extra={"error": type(exc).__name__})
        if conn is not None:
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        return None
    finally:
        if conn is not None:
            conn.close()

    return AccountState(row[0], int(row[1]) if row[1] is not None else None) if row else _UNKNOWN


def account_status(teacher_id: str, *, clock=time.monotonic) -> str | None:
    """'active', 'suspended', or None when the row is missing or the database cannot say."""
    try:
        return account_state(teacher_id, clock=clock).status
    except PoolExhausted:
        return None


def session_is_current(state: AccountState, issued_at) -> bool:
    """A token issued before the last password change or reset no longer counts."""
    if state.sessions_valid_after is None:
        return True
    try:
        return int(issued_at or 0) >= state.sessions_valid_after
    except (TypeError, ValueError):
        return False


def forget(teacher_id: str) -> None:
    """Drop the held answer, so a suspension or a password change takes effect at once
    on this server. Other servers catch up within CACHE_SECONDS."""
    teacher_id = str(teacher_id)
    with _lock:
        _cache.pop(teacher_id, None)
        _pending_reads.pop(teacher_id, None)


def clear() -> None:
    with _lock:
        _cache.clear()
        _pending_reads.clear()
