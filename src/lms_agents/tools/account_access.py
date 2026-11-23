"""Is this account allowed in right now?

A session token lasts a week, so a suspension has to be checked on the request, not at
sign-in. The answer is held for a few seconds per teacher, which keeps this to about one
small query per active teacher every half minute. The same query records when the teacher
was last here, at most once every ten minutes, so "active" can mean real use.
"""
from __future__ import annotations

import logging
import threading
import time

from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)

CACHE_SECONDS = 30
MAX_CACHED = 5000

_cache: dict[str, tuple[float, str | None]] = {}
_lock = threading.Lock()


def account_status(teacher_id: str, *, clock=time.monotonic) -> str | None:
    """'active', 'suspended', or None when the row is missing or the database cannot say.

    A database failure is not treated as a suspension: every route behind this check
    needs the same database and will report the outage itself.
    """
    now = clock()
    with _lock:
        hit = _cache.get(teacher_id)
        if hit and hit[0] > now:
            return hit[1]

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
               SELECT account_status FROM teachers WHERE teacher_id = %s::uuid""",
            (teacher_id, teacher_id),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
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

    status = row[0] if row else None
    with _lock:
        if len(_cache) >= MAX_CACHED:
            _cache.clear()
        _cache[teacher_id] = (now + CACHE_SECONDS, status)
    return status


def forget(teacher_id: str) -> None:
    """Drop the held answer, so a suspension takes effect at once on this server."""
    with _lock:
        _cache.pop(str(teacher_id), None)


def clear() -> None:
    with _lock:
        _cache.clear()
