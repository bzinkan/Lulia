"""The free-launch limits on fresh sheets (chat-first plan, decision 4; raised in Phase 111).

While billing is off (``LULIA_BILLING_ENABLED`` unset or 0) a teacher can make
``CREATE_DAILY_FRESH_CAP`` fresh sheets a day on Create (default 30) and build
``NEXT_WEEK_DAILY_PACK_CAP`` Next Week packs a day (default 10). A sheet is one
sheet however many students it is printed for. Shelf copies, edits (refines,
packets, study guides) and slides made from a sheet are unlimited: they cost cents or
nothing. Slides made straight from a topic (Phase 130) cost what a sheet does and count.
A fresh draft is an ``assignments`` row created today by a job: no
``source_assignment_id``, not part of a week's pack, not a shelf copy, not a deck of a sheet,
``generating`` or ``complete`` (a failed draft is not charged). A pack counts as
one pack, never against Create. Both counts reset at the server's midnight. Once
billing is on this module stands aside; the tiers decide.
"""
from __future__ import annotations

import os

DEFAULT_CAP = 30
DEFAULT_PACK_CAP = 10
DEFAULT_WRITING_CAP = 200         # pieces of student writing a day: a high school teacher's five or six classes

FRESH_DRAFTS_TODAY_SQL = (
    "SELECT COUNT(*) FROM assignments "
    "WHERE teacher_id = %s::uuid AND created_at >= date_trunc('day', NOW()) "
    "AND source_assignment_id IS NULL AND plan_id IS NULL "
    "AND status IN ('generating', 'complete') AND prepared_at IS NULL "
    "AND (COALESCE(output_template_id, '') <> 'slide_deck' OR work_order->>'deck_from' = 'topic') "
    "AND COALESCE(file_paths->>'source', '') <> 'worksheet_library'"
)
# A week that was started over still counts: its sheets were made. Building the same plan
# again after a failure is the same pack.
PACKS_TODAY_SQL = (
    "SELECT COUNT(*) FROM lesson_plans "
    "WHERE teacher_id = %s::uuid AND approved_at >= date_trunc('day', NOW()) AND plan_id <> %s::uuid"
)


class DailyCapReached(RuntimeError):
    """The teacher has made today's share of fresh drafts or packs."""

    def __init__(self, cap: int, used: int, message: str | None = None):
        self.cap = cap
        self.used = used
        super().__init__(message or friendly_message(cap))


def billing_enabled() -> bool:
    return (os.environ.get("LULIA_BILLING_ENABLED") or "0").strip().lower() in ("1", "true", "yes", "on")


def _cap_from(name: str, default: int) -> int:
    """0 disables the cap."""
    raw = (os.environ.get(name) or "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def fresh_cap() -> int:
    return _cap_from("CREATE_DAILY_FRESH_CAP", DEFAULT_CAP)


def pack_cap() -> int:
    return _cap_from("NEXT_WEEK_DAILY_PACK_CAP", DEFAULT_PACK_CAP)


def writing_cap() -> int:
    """It holds with billing on too: it guards against a runaway page, not the free launch."""
    return _cap_from("WRITING_FEEDBACK_DAILY", DEFAULT_WRITING_CAP)


def friendly_message(cap: int) -> str:
    return (
        f"You have made {cap} fresh sheets today, which is the free-launch limit. Week Plan packs, shelf sheets, "
        "edits, packets, study guides and slides made from a sheet don't count, and the count resets at midnight."
    )


def pack_message(cap: int) -> str:
    return (
        f"You have built {cap} weeks today, which is the free-launch limit. "
        "Your previews are kept, and the count resets at midnight."
    )


def _count(sql: str, params: tuple, conn=None) -> int:
    from src.lms_agents.tools.db import get_connection

    own = conn is None
    if own:
        conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        row = cur.fetchone()
        return int((row[0] if not isinstance(row, dict) else row["count"]) or 0)
    finally:
        cur.close()
        if own:
            conn.close()


def fresh_drafts_today(teacher_id: str, conn=None) -> int:
    return _count(FRESH_DRAFTS_TODAY_SQL, (str(teacher_id),), conn)


def packs_today(teacher_id: str, plan_id: str, conn=None) -> int:
    """Weeks the teacher has built today, ``plan_id`` not counted."""
    return _count(PACKS_TODAY_SQL, (str(teacher_id), str(plan_id)), conn)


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


def check_pack_cap(teacher_id: str, plan_id: str, conn=None) -> int:
    """How many weeks the teacher may still build today, this one included (-1 = unlimited).
    Raises DailyCapReached when the cap is used up."""
    if billing_enabled():
        return -1
    cap = pack_cap()
    if cap <= 0:
        return -1
    used = packs_today(teacher_id, plan_id, conn)
    if used >= cap:
        raise DailyCapReached(cap, used, pack_message(cap))
    return cap - used
