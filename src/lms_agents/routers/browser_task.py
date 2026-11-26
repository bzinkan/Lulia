"""Teacher-directed browser work. Ask Lulia's lookup tools stay read-only."""
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.errors import LockNotAvailable
from psycopg2.extras import Json, RealDictCursor
from pydantic import Field

from src.lms_agents.routers import assignments
from src.lms_agents.routers.browser_coaching import require_browser_assistant, require_fact_provider
from src.lms_agents.routers.create import get_db
from src.lms_agents.tools import browser_task, create_orchestrator as create
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.lulia_drafts import local_today
from src.lms_agents.tools.practice_history import class_growth_context, planner_context, site_work_context
from src.lms_agents.tools.roster_privacy import TOKEN_RE, load_roster


router = APIRouter(prefix="/lulia/browser-tasks", tags=["Browser assistant"], dependencies=[Depends(require_browser_assistant)])
Teacher = Annotated[str, Depends(require_teacher)]


def classroom_context(conn, teacher_id, class_id, *, message=None, growth_report_id=None, site_work_run_id=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL",
                    (teacher_id, str(class_id)))
        if not cur.fetchone():
            raise HTTPException(404, "Class unavailable.")
        roster, today = load_roster(cur, str(teacher_id)), local_today(cur, str(teacher_id))
        practice = None
        if message is not None:
            mentioned = {m.group() for m in TOKEN_RE.finditer(roster.hide(message))}
            students = [entry["student_id"] for token, entry in roster.students.items()
                        if token in mentioned and entry["class_id"] == str(class_id) and entry["student_id"]]
            practice = planner_context(cur, teacher_id, class_id, roster, students[:3])
            if growth_report_id:
                report = class_growth_context(cur, teacher_id, class_id, growth_report_id)
                if report is None:
                    raise HTTPException(404, "This growth report is unavailable in the selected class.")
                practice["reviewed_class_growth"] = report
            if site_work_run_id:
                results = site_work_context(cur, (str(teacher_id), str(class_id)), site_work_run_id)
                if not results:
                    raise HTTPException(404, "This teaching-site result is unavailable in the selected class.")
                practice["selected_site_work"] = results[0]
    conn.rollback()
    return roster, today, practice


@router.post("/{class_id}/plan", response_model=browser_task.Proposal)
def plan_task(class_id: UUID, request: browser_task.BrowserRequest, teacher_id: Teacher, conn=Depends(get_db)):
    roster, today, practice = classroom_context(conn, teacher_id, class_id, message=request.message,
                                               growth_report_id=request.growth_report_id,
                                               site_work_run_id=request.site_work_run_id)
    if request.fact:
        require_fact_provider(request.fact.source)
    try:
        result = browser_task.plan(str(teacher_id), request, roster, today, practice_context=practice)
        result.reply = roster.restore(result.reply)
        return result
    except browser_task.PlanningUnavailable as exc:
        raise HTTPException(exc.status, str(exc)) from exc


class Material(browser_task.StrictInput):
    operation_id: UUID
    topic: str = Field(min_length=1, max_length=180)
    directions: str = Field(max_length=800)
    format: Literal["worksheet", "exit_ticket"]
    resource: browser_task.Resource | None = None
    minutes: int | None = Field(default=None, ge=1, le=180)


@router.post("/{class_id}/material")
async def make_material(class_id: UUID, request: Material, teacher_id: Teacher, conn=Depends(get_db)):
    """Reserve the Create thread before generation, including when a response is lost."""
    roster, _, _ = classroom_context(conn, teacher_id, class_id)
    fingerprint = sha256(request.model_dump_json().encode()).hexdigest()
    thread_id = str(request.operation_id)
    topic = roster.hide(request.topic)
    ctx = {"topic": topic, "browser_request": fingerprint, "template_id": request.format}
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""INSERT INTO create_threads (thread_id,teacher_id,class_id,title,messages,context,artifact_ids)
                       VALUES (%s,%s,%s,%s,'[]',%s,'{}') ON CONFLICT (thread_id) DO NOTHING""",
                    (thread_id, teacher_id, str(class_id), topic, Json(ctx)))
        conn.commit()
        try:
            cur.execute("""SELECT context FROM create_threads WHERE thread_id=%s AND teacher_id=%s
                           AND class_id=%s FOR UPDATE NOWAIT""", (thread_id, teacher_id, str(class_id)))
        except LockNotAvailable:
            conn.rollback()
            raise HTTPException(409, "This material is already being created. Retry to check it.") from None
        row = cur.fetchone()
        if not row or row["context"].get("browser_request") != fingerprint:
            raise HTTPException(409, "This task changed. Start a new material.")
        assignment_id = row["context"].get("browser_assignment_id")
        if not assignment_id:
            # The assignment may have committed in enqueue_generation before Create saved its reply.
            cur.execute("""SELECT assignment_id::text,work_order,status,stage,
                                  created_at > now() - interval '23 hours 59 minutes' AS can_resend
                           FROM assignments WHERE teacher_id=%s AND class_id=%s
                           AND work_order->>'create_thread_id'=%s AND work_order ? 'browser_material'
                           ORDER BY created_at LIMIT 1""", (teacher_id, str(class_id), thread_id))
            existing = cur.fetchone()
            if existing:
                assignment_id = existing["assignment_id"]
                if existing["status"] == "generating" and not existing["stage"]:
                    # No acknowledgement survived. Inngest deduplicates our event id for 24 hours.
                    if not existing["can_resend"]:
                        raise HTTPException(409, "Queue delivery is unconfirmed. Check this material in Create.")
                    try:
                        await assignments.dispatch_generation(assignment_id, existing["work_order"])
                    except Exception:
                        raise HTTPException(503, "Queue delivery is unconfirmed. Retry to check this material.") from None
                cur.execute("""UPDATE create_threads SET context=context || %s,
                               artifact_ids=CASE WHEN %s::uuid=ANY(artifact_ids) THEN artifact_ids
                                   ELSE array_append(artifact_ids,%s::uuid) END WHERE thread_id=%s""",
                            (Json({"browser_assignment_id": assignment_id}), assignment_id, assignment_id, thread_id))
        if assignment_id:
            conn.commit()
            return {"thread_id": thread_id, "assignment_id": assignment_id, "message": "Open the existing material in Create."}
    directions = roster.hide(request.directions)
    brief = {"directions": directions}
    if request.minutes is not None:
        brief["minutes"] = request.minutes
    if request.resource:
        brief["reference"] = {"title": roster.hide(request.resource.title), "excerpt": roster.hide(request.resource.excerpt)}
    result = await create.run_turn(conn, str(teacher_id), class_id=str(class_id), thread_id=thread_id,
                                   message=f"{topic}. {directions}", template_id=request.format, action="make",
                                   browser_material=brief)
    msg = result["message"]
    if not msg.get("artifact_id"):
        if msg.get("cap") is not None:
            raise HTTPException(429, msg["text"])
        raise HTTPException(503, "Lulia could not start this material. Retry to continue the same task.")
    return {"thread_id": thread_id, "assignment_id": msg.get("artifact_id"), "message": msg["text"]}
