"""The Content Library reads saved work from its existing owners."""
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg2.extras import RealDictCursor

from src.lms_agents.routers.class_folder import _class_or_404, get_db
from src.lms_agents.tools import library_previews, storage
from src.lms_agents.tools.assignment_reuse import PRINT_COPY_SQL
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.class_materials import kind_of, label_of
from src.lms_agents.tools.library_units import UnitIndex, class_units

router = APIRouter(prefix="/library/work", tags=["Content Library"])
log = logging.getLogger(__name__)


def _scope_available(cur, class_id, teacher_id):
    cur.execute("""SELECT c.course_id, c.archived_at FROM teachers t
                   LEFT JOIN classes c ON c.teacher_id = t.teacher_id AND c.class_id = %s::uuid
                   WHERE t.teacher_id = %s AND t.workspace_environment = 'high_school'""",
                (str(class_id) if class_id else None, teacher_id))
    studio = cur.fetchone()
    if studio is not None:
        if not class_id:
            return False
        if not studio["course_id"] or studio["archived_at"]:
            raise HTTPException(404, "Studio period not found.")
    if class_id:
        _class_or_404(cur, str(class_id), teacher_id)
    return True


@router.get("/previews")
def preview_work(response: Response, ids: list[UUID] = Query(min_length=1, max_length=library_previews.BATCH),
                 class_id: UUID | None = None, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Private, in-view samples only. A missing or out-of-scope assignment gives no identifying response."""
    response.headers["Cache-Control"] = "private, no-store"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not _scope_available(cur, class_id, teacher_id):
            return {"items": []}
        return {"items": library_previews.samples(cur, teacher_id, class_id, ids)}


@router.get("")
def list_work(class_id: UUID | None = None, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The active class's saved work, or the teacher's work with no class yet."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not _scope_available(cur, class_id, teacher_id):
            return {"items": []}
        folders = UnitIndex(class_units(cur, teacher_id, str(class_id)) if class_id else [])
        scope = {"teacher": teacher_id, "class": str(class_id) if class_id else None}
        cur.execute(
            """SELECT a.assignment_id AS id, a.title, a.status, a.created_at, a.version,
                      """ + PRINT_COPY_SQL + """ AS print_copy,
                      """ + library_previews.CANDIDATE + """ AS preview_candidate,
                      a.source_assignment_id, a.plan_id, a.assigned_date, a.standards_ids, a.work_order->>'topic' AS topic,
                      a.work_order#>>'{textbook_lesson,key}' AS book_key,
                      a.work_order#>>'{textbook_lesson,title}' AS book_title,
                      a.work_order#>>'{key_terms,name}' AS terms,
                      a.output_template_id AS template, a.work_order->>'delivery' AS delivery,
                      a.work_order->>'sheet_job' AS job, a.work_order ? 'class_game_id' AS game,
                      a.file_paths->>'activity_url' AS activity_url,
                      (EXISTS (SELECT 1 FROM submissions s WHERE s.assignment_id = a.assignment_id)
                       OR EXISTS (SELECT 1 FROM gradebook_columns g WHERE g.assignment_id = a.assignment_id)
                       OR EXISTS (SELECT 1 FROM grading_results g WHERE g.assignment_id = a.assignment_id)
                       OR (a.output_format = 'interactive' AND (
                           EXISTS (SELECT 1 FROM interactive_activities i JOIN interactive_submissions s USING (activity_id)
                                    WHERE i.assignment_id = a.assignment_id AND i.teacher_id = a.teacher_id)
                           OR EXISTS (SELECT 1 FROM interactive_activities i JOIN student_responses s USING (activity_id)
                                       WHERE i.assignment_id = a.assignment_id AND i.teacher_id = a.teacher_id)
                       ))) AS has_student_work
                 FROM assignments a
                WHERE a.teacher_id = %(teacher)s::uuid AND a.status IN ('complete', 'ready')
                  AND (a.class_id IS NOT DISTINCT FROM %(class)s::uuid OR EXISTS (
                      SELECT 1 FROM assignment_reuses r WHERE r.assignment_id = a.assignment_id
                        AND r.class_id = %(class)s::uuid) OR EXISTS (
                      SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id
                        AND sc.teacher_id = %(teacher)s::uuid AND sc.class_id = %(class)s::uuid))""",
            scope,
        )
        assignments = cur.fetchall()
        cur.execute(
            """SELECT plan_id AS id, COALESCE(NULLIF(plan_data->>'title', ''), 'Lesson plan') AS title,
                      plan_data#>>'{focus,unit_id}' AS focus_id, plan_data#>>'{focus,unit_name}' AS focus_name,
                      jsonb_path_query_array(plan_data, '$.daily_plans[*].pacing_lesson') AS lessons,
                      duration_type, status, week_start_date, created_at
                 FROM lesson_plans WHERE teacher_id = %(teacher)s::uuid AND status <> 'discarded'
                  AND class_id IS NOT DISTINCT FROM %(class)s::uuid""",
            scope,
        )
        plans = cur.fetchall()
        cur.execute(
            """SELECT game_id AS id, title, status, created_at AT TIME ZONE 'UTC' AS created_at,
                      source->'assignment_ids' AS sheets, source->>'assignment_id' AS assignment_id, source->>'topic' AS topic
                 FROM class_games WHERE teacher_id = %(teacher)s::uuid
                  AND class_id = %(class)s::uuid AND status IN ('ready', 'writing')""",
            scope,
        )
        games = cur.fetchall()
        filed = folders.file_work(assignments, plans, games) if folders.units else {}
        items = []
        for row in assignments:
            kind = kind_of(row["template"], row["delivery"], row["job"], row["game"])
            category = {"slides": "slides", "student_slides": "slides", "activity": "activities"}.get(kind, "print")
            label = label_of(kind, row["template"])
            if row["print_copy"]:
                label += " · " + row["print_copy"]
            items.append({
                "id": row["id"], "title": row["title"], "status": row["status"], "created_at": row["created_at"],
                "version": row["version"], "type": "assignment", "category": category,
                "label": label, "activity_url": row["activity_url"],
                "has_student_work": row["has_student_work"],
                "preview_candidate": bool(row["preview_candidate"] and not row["print_copy"] and not row["game"]),
            })
        items.extend({"id": row["id"], "title": row["title"], "status": row["status"], "created_at": row["created_at"],
                      "week_start_date": row["week_start_date"], "duration_type": row["duration_type"],
                      "type": "plan", "category": "plans",
                      "label": "Weekly plan" if row["duration_type"] == "week" else "Lesson plan"}
                     for row in plans)
        items.extend({"id": row["id"], "title": row["title"], "status": row["status"], "created_at": row["created_at"],
                      "type": "game", "category": "games", "label": "Class game"} for row in games)
    for item in items:
        item["unit_id"] = filed.get(item["id"])
    items.sort(key=lambda row: (str(row["created_at"] or ""), str(row["id"])), reverse=True)
    return {"items": items, "units": folders.units}


@router.delete("/plans/{plan_id}")
def delete_saved_plan(plan_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Remove the plan and its schedule while keeping the separate materials it made."""
    with conn.cursor() as cur:
        cur.execute("SELECT status, pdf_path FROM lesson_plans WHERE teacher_id = %s AND plan_id = %s FOR UPDATE",
                    (teacher_id, str(plan_id)))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Plan not found")
        if row[0] in ("approved", "generating"):
            raise HTTPException(status_code=409, detail="Wait for Lulia to finish making this plan.")
        cur.execute("UPDATE assignments SET plan_id = NULL WHERE plan_id = %s", (str(plan_id),))
        cur.execute("DELETE FROM lesson_plans WHERE plan_id = %s", (str(plan_id),))
    conn.commit()
    if row[1]:
        try:
            storage.delete("lulia-generated", f"private/{teacher_id}/plans/{plan_id}.pdf")
            storage.delete("lulia-generated", f"plans/{plan_id}.pdf")
        except Exception as exc:
            log.warning("[Library] PDF cleanup failed after deleting plan %s: %s", plan_id, exc)
    return {"deleted": True, "plan_id": str(plan_id)}
