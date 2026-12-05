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


@dataclass
class _PendingRead:
    readers: int = 0


_UNKNOWN = AccountState(None)
_cache: dict[str, tuple[float, AccountState]] = {}
_pending_reads: dict[str, _PendingRead] = {}
_lock = threading.Lock()


def _fresh_cached_state(teacher_id: str, now: float) -> AccountState | None:
    # Call under _lock so a concurrent invalidation cannot race this lookup.
    hit = _cache.get(teacher_id)
    return hit[1] if hit and hit[0] > now else None


def cached_account_state(teacher_id: str) -> AccountState | None:
    """Return a fresh cached state without taking a database connection."""
    with _lock:
        return _fresh_cached_state(teacher_id, time.monotonic())


def account_state(teacher_id: str, *, clock=time.monotonic) -> AccountState:
    """Read the account's status and session cutoff without caching a stale lookup."""
    while True:
        now = clock()
        with _lock:
            cached = _fresh_cached_state(teacher_id, now)
            if cached is not None:
                return cached
            read = _pending_reads.setdefault(teacher_id, _PendingRead())
            read.readers += 1

        try:
            state = _read_account_state(teacher_id)
            observed_at = clock()
            with _lock:
                # Only an explicit invalidation changes the marker for an active reader.
                if _pending_reads.get(teacher_id) is not read:
                    continue
                cached = _fresh_cached_state(teacher_id, observed_at)
                if cached is not None:
                    return cached
                if state is None:
                    return _UNKNOWN
                if len(_cache) >= MAX_CACHED:
                    _cache.clear()
                _cache[teacher_id] = (now + CACHE_SECONDS, state)
                return state
        finally:
            with _lock:
                read.readers -= 1
                if not read.readers and _pending_reads.get(teacher_id) is read:
                    del _pending_reads[teacher_id]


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
