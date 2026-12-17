"""Application checks after the Inngest SDK authenticates a callback.

Inngest can resume a function in a fresh request for every step. Re-read the
owner when entering the function instead of caching authorization as a step.
"""
from __future__ import annotations

import asyncio
from contextlib import closing
from functools import wraps
from uuid import UUID

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.db import bind_teacher, get_connection, teacher_scope


def _uuid(value):
    return str(UUID(str(value))) if value else None


def _eligible(cur, kind, data, teacher):
    """Validate the stored parent, including its current class and account."""
    if kind == "week":
        cur.execute("SELECT 1 FROM classes WHERE class_id=%s AND teacher_id=%s",
                    (_uuid(data["class_id"]), teacher))
        return bool(cur.fetchone())
    if kind == "google":
        cur.execute("""SELECT 1 FROM google_integration_connections
                       WHERE teacher_id=%s AND provider=%s AND daily_enabled AND status='connected'""",
                    (teacher, data["provider"]))
        return bool(cur.fetchone())
    if kind == "classroom_watch":
        # Slides are automatic, independent of quiz alerts and the daily Google summary.
        cur.execute("""SELECT 1 FROM google_integration_connections g
                       JOIN classes c ON c.teacher_id=g.teacher_id
                       WHERE g.teacher_id=%s AND g.provider='classroom' AND g.status='connected'
                         AND c.archived_at IS NULL AND (c.classroom_watch_enabled OR EXISTS (
                           SELECT 1 FROM classroom_watches w WHERE w.teacher_id=g.teacher_id
                             AND w.class_id=c.class_id AND w.slides_auto AND w.since_at IS NOT NULL))
                       LIMIT 1""", (teacher,))
        return bool(cur.fetchone())

    work = data["work_order"] if kind == "material" else data
    if kind in ("material", "video"):
        cur.execute("""SELECT class_id, status, work_order_id, plan_id, source_assignment_id,
                              output_template_id, prepared_at FROM assignments
                       WHERE assignment_id=%s AND teacher_id=%s""", (_uuid(data["assignment_id"]), teacher))
    elif kind == "plan":
        cur.execute("""SELECT class_id, status FROM lesson_plans
                       WHERE plan_id=%s AND teacher_id=%s""", (_uuid(data["plan_id"]), teacher))
    elif kind == "upload":
        cur.execute("""SELECT class_id, status, file_url FROM videos WHERE video_id=%s
                       AND teacher_id=%s AND hosting_type='self_hosted'""", (_uuid(data["video_id"]), teacher))
    elif kind == "clip":
        cur.execute("""SELECT class_id, status, prompt, duration_sec, aspect_ratio FROM short_clips
                       WHERE clip_id=%s AND teacher_id=%s""", (_uuid(data["clip_id"]), teacher))
    else:
        raise ValueError("Unrecognized job type")

    row = cur.fetchone()
    if not row:
        return False
    class_id = _uuid(row["class_id"])
    if "class_id" in data and _uuid(data["class_id"]) != class_id:
        return False
    if ("class_id" in work or kind == "material") and _uuid(work.get("class_id")) != class_id:
        return False
    if class_id:
        cur.execute("SELECT 1 FROM classes WHERE class_id=%s AND teacher_id=%s", (class_id, teacher))
        if not cur.fetchone():
            return False
    if kind == "video":
        return row["status"] in {"complete", "completed", "ready"}
    if kind == "upload":
        expected = f"private/{teacher}/videos/{_uuid(data['video_id'])}.mp4"
        return row["status"] == "processing" and row["file_url"] == data["s3_key"] == expected
    if row["status"] != "generating":
        return False
    if kind == "clip":
        return (data["prompt"] == row["prompt"] and data["duration_sec"] == row["duration_sec"]
                and data.get("aspect_ratio", "16:9") == row["aspect_ratio"])
    if kind == "material":
        if (row["work_order_id"] != work.get("work_order_id")
                or row["output_template_id"] != work.get("output_template_id", "worksheet")
                or bool(row["prepared_at"]) != bool(work.get("prepared"))
                or _uuid(row["source_assignment_id"]) != _uuid(work.get("source_assignment_id"))
                or _uuid(row["plan_id"]) != _uuid(work.get("plan_id"))):
            return False
        if row["plan_id"]:
            cur.execute("""SELECT 1 FROM lesson_plans WHERE plan_id=%s AND teacher_id=%s
                           AND class_id IS NOT DISTINCT FROM %s::uuid AND status <> 'discarded'""",
                        (row["plan_id"], teacher, class_id))
            if not cur.fetchone():
                return False
        if row["source_assignment_id"]:
            cur.execute("""SELECT 1 FROM assignments WHERE assignment_id=%s AND teacher_id=%s""",
                        (row["source_assignment_id"], teacher))
            if not cur.fetchone():
                return False
    return True


def verified_owner(kind, data):
    """Missing legacy identity is never recovered from a resource ID alone."""
    try:
        work = data["work_order"] if kind == "material" else data
        teacher = _uuid(work["teacher_id"])
        if not teacher or _uuid(data.get("teacher_id", teacher)) != teacher:
            return None
        with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            bind_teacher(cur, teacher)
            cur.execute("SELECT 1 FROM teachers WHERE teacher_id=%s AND account_status='active'", (teacher,))
            if cur.fetchone() and _eligible(cur, kind, data, teacher):
                return teacher
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    return None


def owned_job(kind):
    """Constrain every downstream database lease, including asyncio.to_thread."""
    def decorate(handler):
        @wraps(handler)
        async def checked(ctx):
            owner = await asyncio.to_thread(verified_owner, kind, ctx.event.data)
            if not owner:
                return {"status": "skipped"}
            with teacher_scope(owner):
                return await handler(ctx)
        return checked
    return decorate
