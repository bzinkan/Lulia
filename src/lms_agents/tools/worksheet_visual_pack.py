"""A reviewed visual version in an unused, complete Week Plan package.

Use the pack's standard writer and undo snapshots. The source worksheet, selected
support versions, common figures, daily orders and all sibling materials stay intact.
"""
from __future__ import annotations

from uuid import uuid4

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import lesson_downloads, worksheet_layout as layout
from src.lms_agents.tools.worksheet_layout import LayoutError


_BLOCKED = "Open the current worksheet in a completed, approved pack."
_USED = "This pack has already been used or shared. Its saved materials are unchanged."
_LINKED = "This worksheet has a linked copy. Keep the versions together or make a separate worksheet."


def _unused(cur, plan_id, teacher, room, assignment_id, *, lock):
    from src.lms_agents.tools import week_replace

    # Follow the same lock order as pack edits and Undo. Grade, print and sharing records
    # must be checked AFTER locking, even if a page was left open during the preview.
    if lock:
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS locked", (f"pack:{plan_id}",))
        if not cur.fetchone()["locked"]:
            raise LayoutError("Another pack change is in progress. Try again when it finishes.")
    cur.execute("""SELECT p.plan_id FROM lesson_plans p JOIN classes c
                     ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id AND c.archived_at IS NULL
                   WHERE p.plan_id=%s AND p.class_id=%s AND p.teacher_id=%s
                     AND p.status='complete' AND p.approved_at IS NOT NULL""" +
                (" FOR NO KEY UPDATE OF p" if lock else ""), (plan_id, room, teacher))
    if not cur.fetchone():
        raise LayoutError(_BLOCKED)
    if lock:
        cur.execute("""SELECT assignment_id FROM assignments
                       WHERE plan_id=%s AND class_id=%s AND teacher_id=%s ORDER BY assignment_id FOR UPDATE""",
                    (plan_id, room, teacher))
        cur.fetchall()
    cur.execute("""SELECT 1 FROM assignments a
                   WHERE a.source_assignment_id=%s AND a.teacher_id=%s AND a.status<>%s LIMIT 1""",
                (assignment_id, teacher, week_replace.RETIRED))
    if cur.fetchone():
        raise LayoutError(_LINKED)
    cur.execute("""SELECT 1 FROM assignments a
                   WHERE a.plan_id=%s AND a.teacher_id=%s AND a.status<>%s AND
                     (a.class_id IS DISTINCT FROM %s OR COALESCE(a.visibility, 'private') <> 'private'
                      OR a.approval_status <> 'unreviewed' OR a.approved_at IS NOT NULL OR a.use_count > 0
                      OR EXISTS (SELECT 1 FROM assignment_reuses r WHERE r.assignment_id=a.assignment_id))
                   LIMIT 1""", (plan_id, teacher, week_replace.RETIRED, room))
    if cur.fetchone():
        raise LayoutError(_USED)
    sheets = week_replace._sheets(cur, teacher, room, [plan_id])
    if any(s["busy"] or week_replace.why_kept(s) for s in sheets):
        raise LayoutError(_USED)


def _checked_kit(cur, plan_id, teacher, room):
    try:
        return lesson_downloads._load(cur, plan_id, teacher, room)
    except (lesson_downloads.NotFound, ValueError, TypeError, KeyError, AttributeError, IndexError):
        raise LayoutError("The pack is not ready for download. Review its materials before changing this visual.") from None


def check(conn, row, *, saving=False, listing=False):
    """Require current membership in BOTH progress lists, not merely a plan_id on an old row."""
    order = row.get("work_order") or {}
    if (not row.get("plan_id") or not row.get("class_id") or order.get("week_versions")
            or order.get("accommodation_versions") or "week_version_profile" in order
            or order.get("compact_review") or order.get("delivery") == "student_slides"
            or str(row.get("work_order_id") or "").startswith("ACCOM-")):
        raise LayoutError(_LINKED)
    plan_id, teacher, room, aid = (str(row[field]) for field in ("plan_id", "teacher_id", "class_id", "assignment_id"))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        _unused(cur, plan_id, teacher, room, aid, lock=saving)
        if listing:
            # Keep assignment reads light. Only a preview/save loads the complete download kit.
            cur.execute("""SELECT plan_data->'generation_progress' AS progress FROM lesson_plans
                           WHERE plan_id=%s AND teacher_id=%s AND class_id=%s""", (plan_id, teacher, room))
            plan = cur.fetchone()
            progress = plan["progress"] if plan and isinstance(plan.get("progress"), dict) else {}
            for name in ("materials", "assignments"):
                if not any(isinstance(m, dict) and m.get("assignment_id") == aid and m.get("template") == "worksheet"
                           for m in progress.get(name) or []):
                    raise LayoutError(_BLOCKED)
            return
        kit = _checked_kit(cur, plan_id, teacher, room)
        if not any(m.row["id"] == aid and m.template == "worksheet" and not m.profile for m in kit.materials):
            raise LayoutError(_BLOCKED)
        if saving:
            # The owner-scoped source was read before taking the pack lock. Do not use it if it changed.
            from src.lms_agents.tools.create_orchestrator import _load_assignment_row
            if row != _load_assignment_row(cur, teacher, aid):
                raise LayoutError("The source changed during review. Open the current worksheet.")
        return kit.revision


def save(conn, row, number, content, views, token):
    """On an already locked pack, atomically swap exactly one ID and verify the resulting archive input."""
    from src.lms_agents.tools import pack_changes

    plan_id, teacher, room, aid = (str(row[field]) for field in ("plan_id", "teacher_id", "class_id", "assignment_id"))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        plan = pack_changes._plan(cur, plan_id, teacher, lock=True)
        data = plan["plan_data"]
        before = pack_changes._snapshot(data)
        new_id, version = layout.store_copy(conn, None, row, content, views, visual_review=token)
        pack_changes._swap(data, aid, new_id, content.get("title") or row["title"], "complete")
        record = {"id": uuid4().hex, "before": before, "after": pack_changes._ids(data),
                  "created": [new_id], "retired": {}}
        data["pack_changes"] = [*(data.get("pack_changes") or []), record][-pack_changes.MAX_UNDO:]
        summary = f"Updated the visual in question {number} of {content.get('title') or 'the worksheet'}."
        data["pack_chat"] = [*(data.get("pack_chat") or []),
                             {"role": "lulia", "text": summary}][-pack_changes.MAX_CHAT:]
        pack_changes._save(cur, plan, data)
        revised = _checked_kit(cur, plan_id, teacher, room)
        ids = {m.row["id"] for m in revised.materials}
        if new_id not in ids or aid in ids:
            raise LayoutError(_BLOCKED)
    conn.commit()
    return {"applied": True, "assignment_id": new_id, "version": version,
            "summary": "Updated the pack worksheet. Download the new student PDF here or refresh the pack files."}
