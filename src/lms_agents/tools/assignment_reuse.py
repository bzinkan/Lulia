"""File a finished assignment in an owned class, preserving its content and other uses."""
from fastapi import HTTPException
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.assignment_events import record


# A support or print-only copy shares its source's template, but is not a revision
# of what the whole class should receive. These are fixed query fragments for the
# main row (a) and for children in the calendar's and reminders' version chains.
PRINT_COPY_SQL = """CASE
    WHEN a.work_order->>'week_version_profile' IS NOT NULL THEN 'Support copy'
    WHEN a.output_template_id = 'homework_packet'
         AND (a.renderer = 'compact' OR a.work_order->>'compact_review' IS NOT NULL)
    THEN 'One-page copy' END"""
PRINT_CHILD_SQL = PRINT_COPY_SQL.replace("a.", "c.")


def material_rows(cur, teacher_id, class_id):
    """Whole-class versions plus the exact material explicitly reused in this class."""
    cur.execute(f"""
        SELECT a.assignment_id::text, a.source_assignment_id::text, a.title, a.output_template_id, a.status,
               a.class_id::text, a.assigned_date, a.version, a.created_at, a.work_order->>'delivery' AS delivery,
               a.work_order->>'sheet_job' AS job, (a.work_order ? 'class_game_id') AS game,
               LEFT(a.work_order->>'topic', 400) AS topic,
               r.class_id IS NOT NULL AS reused_here, r.assigned_date AS reuse_date
        FROM assignments a
        LEFT JOIN assignment_reuses r ON r.assignment_id = a.assignment_id AND r.class_id = %s::uuid
        WHERE a.teacher_id = %s::uuid
          AND (r.class_id IS NOT NULL OR ({PRINT_COPY_SQL}) IS NULL)""", (class_id, teacher_id))
    return [dict(r) for r in cur.fetchall()]


def use_in_class(conn, teacher_id, assignment_id, class_id, assigned_date=None):
    from src.lms_agents.tools.create_orchestrator import load_class

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        target = load_class(cur, teacher_id, str(class_id))
        if not target:
            raise HTTPException(404, "Class not found.")
        cur.execute("""SELECT a.class_id, a.status, a.assigned_date FROM assignments a
                       WHERE a.assignment_id = %s AND a.teacher_id = %s FOR UPDATE""",
                    (str(assignment_id), str(teacher_id)))
        sheet = cur.fetchone()
        if not sheet:
            raise HTTPException(404, "Material not found.")
        if sheet["status"] not in ("complete", "ready"):
            raise HTTPException(409, "Finish generating the material before using it in a class.")
        if target["workspace_environment"] == "high_school" and not load_class(cur, teacher_id, sheet["class_id"]):
            raise HTTPException(404, "Studio material not found.")
        source = sheet["class_id"]
        new_date = assigned_date
        changed = False
        if not source or str(source) == str(class_id):
            new_date = assigned_date if assigned_date is not None else sheet["assigned_date"]
            cur.execute("""UPDATE assignments SET class_id = %s, assigned_date = %s
                           WHERE assignment_id = %s AND (class_id IS DISTINCT FROM %s::uuid
                             OR assigned_date IS DISTINCT FROM %s::date)""",
                        (str(class_id), new_date, str(assignment_id), str(class_id), new_date))
            changed = bool(cur.rowcount)
        else:
            cur.execute("""INSERT INTO assignment_reuses (assignment_id, class_id, assigned_date)
                           VALUES (%s, %s, %s) ON CONFLICT (assignment_id, class_id) DO NOTHING""",
                        (str(assignment_id), str(class_id), assigned_date))
            changed = bool(cur.rowcount)
            if not changed:
                cur.execute("SELECT assigned_date FROM assignment_reuses WHERE assignment_id = %s AND class_id = %s",
                            (str(assignment_id), str(class_id)))
                new_date = cur.fetchone()["assigned_date"]
        conn.commit()
    if changed:
        record("send", assignment_id=assignment_id, teacher_id=teacher_id, conn=conn,
               class_id=str(class_id), assigned_date=str(new_date) if new_date else None)
    return {"assignment_id": str(assignment_id), "class_id": str(class_id), "class_name": target["name"],
            "assigned_date": str(new_date) if new_date else None}
