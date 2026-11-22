"""The free-launch cap on fresh drafts (chat-first plan, decision 4).

While billing is off (``LULIA_BILLING_ENABLED`` unset or 0) a teacher can make
``CREATE_DAILY_FRESH_CAP`` fresh sheets a day (default 10). Shelf copies, edits
(refines, packets, study guides) and slide decks are unlimited: they cost cents
or nothing. A fresh draft is an ``assignments`` row created today by the
generation crew: no ``source_assignment_id``, not a shelf copy, not a deck,
``generating`` or ``complete`` (a failed draft is not charged). The count resets
at the server's midnight. Once billing is on this module stands aside; the
tiers decide.
"""
from __future__ import annotations

import os

DEFAULT_CAP = 10

FRESH_DRAFTS_TODAY_SQL = (
    "SELECT COUNT(*) FROM assignments "
    "WHERE teacher_id = %s::uuid AND created_at >= date_trunc('day', NOW()) "
    "AND source_assignment_id IS NULL AND status IN ('generating', 'complete') AND prepared_at IS NULL "
    "AND COALESCE(output_template_id, '') <> 'slide_deck' "
    "AND COALESCE(file_paths->>'source', '') <> 'worksheet_library'"
)


class DailyCapReached(RuntimeError):
    """The teacher has made today's share of fresh drafts."""

    def __init__(self, cap: int, used: int):
        self.cap = cap
        self.used = used
        super().__init__(friendly_message(cap))


def billing_enabled() -> bool:
    return (os.environ.get("LULIA_BILLING_ENABLED") or "0").strip().lower() in ("1", "true", "yes", "on")


def fresh_cap() -> int:
    """0 disables the cap."""
    raw = (os.environ.get("CREATE_DAILY_FRESH_CAP") or "").strip()
    try:
        return int(raw) if raw else DEFAULT_CAP
    except ValueError:
        return DEFAULT_CAP


def friendly_message(cap: int) -> str:
    return (
        f"You have made {cap} fresh sheets today, which is the free-launch limit. Shelf sheets, edits, "
        "packets, study guides and slides are unlimited, and the count resets at midnight."
    )


def fresh_drafts_today(teacher_id: str, conn=None) -> int:
    from src.lms_agents.tools.db import get_connection

    own = conn is None
    if own:
        conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(FRESH_DRAFTS_TODAY_SQL, (str(teacher_id),))
        row = cur.fetchone()
        return int((row[0] if not isinstance(row, dict) else row["count"]) or 0)
    finally:
        cur.close()
        if own:
            conn.close()


def check_fresh_cap(teacher_id: str, conn=None) -> int:
    """How many fresh drafts the teacher may still make today (-1 = unlimited).
    Raises DailyCapReached when the cap is used up."""
    if billing_enabled():
        return -1
    cap = fresh_cap()
    if cap <= 0:
        return -1
    used = fresh_drafts_today(teacher_id, conn)
    if used >= cap:
        raise DailyCapReached(cap, used)
    return cap - used
