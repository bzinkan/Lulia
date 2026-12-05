"""Sheets Lulia makes from the list (Phase 57).

The teacher starts worksheets from the list. Previously prepared drafts can still be kept.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.lulia_watchers import touch, zone

CLAIM_MINUTES = 5


class DraftProblem(RuntimeError):
    """A sheet could not be started. The message is written for the teacher."""


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------
def take(cur, teacher_id: str, kind: str, period: date, cap: int) -> bool:
    """Take one from a per-teacher limit. One statement, so two requests cannot both get the last one."""
    if cap <= 0:
        return False
    cur.execute(
        """INSERT INTO lulia_usage (teacher_id, period, kind, used) VALUES (%s::uuid, %s, %s, 1)
           ON CONFLICT (teacher_id, period, kind) DO UPDATE SET used = lulia_usage.used + 1
           WHERE lulia_usage.used < %s
           RETURNING used""",
        (str(teacher_id), period, kind, cap),
    )
    return cur.fetchone() is not None


def give_back(cur, teacher_id: str, kind: str, period: date) -> None:
    cur.execute("UPDATE lulia_usage SET used = GREATEST(used - 1, 0) "
                "WHERE teacher_id = %s::uuid AND period = %s AND kind = %s", (str(teacher_id), period, kind))


def local_today(cur, teacher_id: str) -> date:
    cur.execute("SELECT timezone FROM teachers WHERE teacher_id = %s::uuid", (str(teacher_id),))
    row = cur.fetchone()
    name = (row["timezone"] if isinstance(row, dict) else row[0]) if row else None
    return datetime.now(timezone.utc).astimezone(zone(name)).date()


def _item(cur, teacher_id: str, item_id: str) -> dict:
    cur.execute(
        """SELECT i.*, a.status AS draft_status FROM lulia_items i
           LEFT JOIN assignments a ON a.assignment_id = i.draft_assignment_id
           WHERE i.item_id = %s::uuid AND i.teacher_id = %s::uuid""",
        (str(item_id), str(teacher_id)),
    )
    row = cur.fetchone()
    if not row:
        raise LookupError("That item is gone.")
    return dict(row)


def _claim(cur, item_id: str) -> bool:
    cur.execute(
        """UPDATE lulia_items SET draft_by = 'teacher', draft_claimed_at = NOW(), updated_at = NOW()
           WHERE item_id = %s::uuid AND draft_assignment_id IS NULL
             AND (draft_claimed_at IS NULL OR draft_claimed_at < NOW() - make_interval(mins => %s))
           RETURNING item_id""",
        (str(item_id), CLAIM_MINUTES),
    )
    return cur.fetchone() is not None


def _clear_draft(cur, item_id: str) -> None:
    cur.execute("UPDATE lulia_items SET draft_assignment_id = NULL, draft_thread_id = NULL, draft_by = NULL, "
                "draft_claimed_at = NULL, updated_at = NOW() WHERE item_id = %s::uuid", (str(item_id),))


async def _run_make(conn, teacher_id: str, class_id: str, topic: str) -> dict:
    from src.lms_agents.tools import create_orchestrator as orch

    thread = orch.new_thread(teacher_id, class_id)
    thread["title"] = orch._title_for(topic)
    thread["messages"] = [orch._message("lulia", f"A sheet for {topic}.")]
    thread["context"] = {"topic": topic, "template_id": "worksheet", "codes": []}
    orch.save_thread(conn, thread)
    out = await orch.run_turn(conn, teacher_id, thread_id=thread["thread_id"], class_id=class_id, action="make",
                              template_id="worksheet")
    new_id = (out.get("message") or {}).get("artifact_id")
    if not new_id:
        orch.delete_thread(conn, teacher_id, thread["thread_id"])
        raise DraftProblem((out.get("message") or {}).get("text") or "That sheet could not be started.")
    return {"assignment_id": str(new_id), "thread_id": thread["thread_id"]}


async def _start(conn, teacher_id: str, item: dict) -> dict:
    """Start the sheet this item asks for. A second tap finds the one already started."""
    item_id = str(item["item_id"])
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        if item.get("draft_assignment_id"):
            if item.get("draft_status") in ("generating", "complete", "prepared"):
                return {"assignment_id": str(item["draft_assignment_id"]), "started": False}
            _clear_draft(cur, item_id)
        if not _claim(cur, item_id):
            conn.commit()
            return {"assignment_id": None, "started": False}
        conn.commit()
        facts, class_id = item.get("facts") or {}, str(item["class_id"])
        topic, assigned = facts.get("lesson") or "this lesson", facts.get("date")
        conn.rollback()
        made = await _run_make(conn, teacher_id, class_id, topic)
        cur.execute("UPDATE lulia_items SET draft_assignment_id = %s::uuid, draft_thread_id = %s::uuid, updated_at = NOW() "
                    "WHERE item_id = %s::uuid", (made["assignment_id"], made["thread_id"], item_id))
        if assigned:
            cur.execute("UPDATE assignments SET assigned_date = %s WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid",
                        (assigned, made["assignment_id"], str(teacher_id)))
        touch(cur, teacher_id)
        conn.commit()
        return {**made, "started": True}
    except Exception:
        conn.rollback()
        _clear_draft(cur, item_id)
        conn.commit()
        raise
    finally:
        cur.close()


async def do_item(conn, teacher_id: str, item_id: str) -> dict:
    """Run the button on an item. Every path here starts from the teacher's tap."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        item = _item(cur, teacher_id, item_id)
        conn.rollback()
    finally:
        cur.close()
    action = item.get("action") or {}
    if item["status"] != "open":
        raise DraftProblem("That one is not on your list any more.")
    if action.get("type") == "make_sheet":
        return await _start(conn, str(teacher_id), item)
    if action.get("type") == "use_shelf":
        return await asyncio.to_thread(_use_shelf, conn, str(teacher_id), item)
    raise DraftProblem("There is nothing to run on this one.")


def _use_shelf(conn, teacher_id: str, item: dict) -> dict:
    from src.lms_agents.tools import create_orchestrator as orch

    class_id, facts = str(item["class_id"]), item.get("facts") or {}
    try:
        copy = orch.use_shelf_sheet(conn, teacher_id, item["action"]["activity_id"], class_id)
    except orch.CreateError as exc:
        raise DraftProblem(str(exc)) from exc
    cur = conn.cursor()
    try:
        cur.execute("UPDATE assignments SET assigned_date = %s WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid",
                    (facts.get("date"), str(copy["assignment_id"]), teacher_id))
        touch(cur, teacher_id)
        conn.commit()
    finally:
        cur.close()
    return {"assignment_id": str(copy["assignment_id"]), "started": False, "filed": True}


# ---------------------------------------------------------------------------
# Existing prepared drafts
# ---------------------------------------------------------------------------
def keep_draft(conn, teacher_id: str, assignment_id: str) -> dict | None:
    """Keep a prepared draft and charge for it in one transaction. Returns what
    `record_kept_draft` needs, or None when there is no such prepared draft."""
    from src.lms_agents.tools.credit_manager import credits_enforced, debit_generated_material

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """UPDATE assignments SET status = 'complete', kept_at = NOW(), work_order = work_order - 'prepared'
               WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid AND status = 'prepared'
               RETURNING class_id::text AS class_id, work_order, standards_ids, output_template_id, content_json""",
            (str(assignment_id), str(teacher_id)),
        )
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return None
        if credits_enforced():
            with conn.cursor() as ledger:
                debit_generated_material(ledger, _kept_work_order(row, teacher_id), str(assignment_id))
        cur.execute(
            """UPDATE create_threads t SET context = t.context - 'prepared'
               FROM lulia_items i
               WHERE i.draft_assignment_id = %s::uuid AND i.teacher_id = %s::uuid AND t.thread_id = i.draft_thread_id""",
            (str(assignment_id), str(teacher_id)),
        )
        touch(cur, teacher_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return dict(row)


def _kept_work_order(row: dict, teacher_id: str) -> dict:
    work_order = {k: v for k, v in (row["work_order"] or {}).items() if k != "prepared"}
    work_order.update(teacher_id=str(teacher_id), class_id=row["class_id"],
                      output_template_id=row["output_template_id"])
    return work_order


def record_kept_draft(row: dict, teacher_id: str, assignment_id: str) -> None:
    """Add a kept draft to the no-repeat history, after its transaction is committed."""
    from src.lms_agents.crews.assignment_crew import record_made

    record_made(_kept_work_order(row, teacher_id), str(assignment_id),
                [str(c) for c in (row["standards_ids"] or []) if c], row["content_json"] or {})


def keep(conn, teacher_id: str, assignment_id: str) -> bool:
    """The teacher keeps a prepared draft. Only now does it count."""
    row = keep_draft(conn, teacher_id, assignment_id)
    if row is None:
        return False
    record_kept_draft(row, teacher_id, assignment_id)
    return True


def discard(conn, teacher_id: str, item_id: str) -> dict:
    """Throw a draft away. A sheet that was printed or has papers is only unhooked from the list."""
    from src.lms_agents.tools import create_orchestrator as orch

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        item = _item(cur, teacher_id, item_id)
        draft = item.get("draft_assignment_id")
        if not draft:
            return {"discarded": False}
        if item.get("draft_status") == "generating":
            raise DraftProblem("It is still being made. Try again in a minute.")
        cur.execute(
            """UPDATE assignments a SET status = 'discarded', stage = NULL
               WHERE a.assignment_id = %s::uuid AND a.teacher_id = %s::uuid
                 AND NOT EXISTS (SELECT 1 FROM submissions s WHERE s.assignment_id = a.assignment_id)
                 AND NOT EXISTS (SELECT 1 FROM sheet_codes c WHERE c.assignment_id = a.assignment_id)
               RETURNING a.assignment_id""",
            (str(draft), str(teacher_id)),
        )
        gone = cur.fetchone() is not None
        thread_id = item.get("draft_thread_id") if item.get("draft_status") == "prepared" and gone else None
        _clear_draft(cur, str(item["item_id"]))
        touch(cur, teacher_id)
        conn.commit()
    finally:
        cur.close()
    if thread_id:
        orch.delete_thread(conn, teacher_id, str(thread_id))
    return {"discarded": gone}
