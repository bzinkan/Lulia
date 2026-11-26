"""Teacher-directed browser work. Ask Lulia's lookup tools stay read-only."""
import asyncio
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg2.errors import LockNotAvailable
from psycopg2.extras import Json, RealDictCursor
from pydantic import Field, model_validator

from src.lms_agents.routers import assignments
from src.lms_agents.routers.browser_coaching import require_browser_assistant, require_fact_provider
from src.lms_agents.routers.create import get_db
from src.lms_agents.tools import browser_pilot, browser_task, create_orchestrator as create
from src.lms_agents.tools import launch_limits
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.lulia_drafts import local_today
from src.lms_agents.tools.practice_history import class_growth_context, planner_context, site_work_context
from src.lms_agents.tools.roster_privacy import TOKEN_RE, load_roster


router = APIRouter(prefix="/lulia/browser-tasks", tags=["Browser assistant"],
                   dependencies=[Depends(require_browser_assistant), Depends(browser_pilot.command_scope)])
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
        browser_pilot.planned(result.steps, result.reply_kind)
        result.reply = roster.restore(result.reply)
        return result
    except browser_task.PlanningUnavailable as exc:
        browser_pilot.finish("failed", before_call=exc.before_call)
        raise HTTPException(exc.status, str(exc)) from exc


class TaskOutcome(browser_task.StrictInput):
    outcome: Literal["completed", "stopped", "failed", "uncertain", "blocked"]


@router.post("/{class_id}/outcome")
def task_outcome(class_id: UUID, request: TaskOutcome, teacher_id: Teacher):
    if not browser_pilot.task_id():
        raise HTTPException(422, "A browser command is required.")
    browser_pilot.finish(request.outcome)
    return {"recorded": True}


class Material(browser_task.StrictInput):
    operation_id: UUID
    topic: str = Field(min_length=1, max_length=180)
    directions: str = Field(max_length=800)
    format: Literal["worksheet", "exit_ticket"]
    resource: browser_task.Resource | None = None
    minutes: int | None = Field(default=None, ge=1, le=180)
    youtube_video: bool = False
    video_review_token: str | None = Field(default=None, min_length=1, max_length=98000)
    excluded_video_ids: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def check_video_source(self):
        if self.youtube_video and (self.resource is not None or self.format != "worksheet"):
            raise ValueError("Choose a worksheet and let Lulia find its video.")
        if self.video_review_token and not self.youtube_video:
            raise ValueError("A video preview belongs to a video worksheet.")
        if self.excluded_video_ids and not self.youtube_video:
            raise ValueError("Skipped video choices belong to a video worksheet.")
        return self


@router.post("/{class_id}/material")
async def make_material(class_id: UUID, request: Material, response: Response, teacher_id: Teacher, conn=Depends(get_db)):
    """Reserve the Create thread before generation, including when a response is lost."""
    roster, _, _ = classroom_context(conn, teacher_id, class_id)
    # Keep the fingerprints of regular materials created by earlier pilot versions.
    excluded = {"video_review_token"} if request.youtube_video else {"youtube_video", "video_review_token"}
    if not request.excluded_video_ids:
        excluded.add("excluded_video_ids")
    fingerprint = sha256(request.model_dump_json(exclude=excluded).encode()).hexdigest()
    thread_id = str(request.operation_id)
    topic = roster.hide(request.topic)
    ctx = {"topic": topic, "browser_request": fingerprint, "template_id": request.format}
    reserve_sql = """INSERT INTO create_threads (thread_id,teacher_id,class_id,title,messages,context,artifact_ids)
                     VALUES (%s,%s,%s,%s,'[]',%s,'{}') ON CONFLICT (thread_id) DO NOTHING"""
    reserve_values = (thread_id, teacher_id, str(class_id), topic, Json(ctx))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if request.youtube_video:
            # Serialize duplicate submissions without leaving a durable draft for a declined resource.
            cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired", (thread_id,))
            if not cur.fetchone()["acquired"]:
                raise HTTPException(409, "This material is being checked. Retry to continue the same task.")
        else:
            cur.execute(reserve_sql, reserve_values)
            conn.commit()
        try:
            cur.execute("""SELECT context FROM create_threads WHERE thread_id=%s AND teacher_id=%s
                           AND class_id=%s FOR UPDATE NOWAIT""", (thread_id, teacher_id, str(class_id)))
        except LockNotAvailable:
            conn.rollback()
            raise HTTPException(409, "This material is already being created. Retry to check it.") from None
        row = cur.fetchone()
        fresh_video = request.youtube_video and row is None
        if fresh_video:
            cur.execute("SELECT 1 FROM create_threads WHERE thread_id=%s", (thread_id,))
            if cur.fetchone():
                raise HTTPException(409, "This task changed. Start a new material.")
        elif not row or row["context"].get("browser_request") != fingerprint:
            raise HTTPException(409, "This task changed. Start a new material.")
        context = row["context"] if row else {}
        assignment_id = context.get("browser_assignment_id")
        video = context.get("browser_video")
        if not fresh_video and not assignment_id:
            # The assignment may have committed in enqueue_generation before Create saved its reply.
            cur.execute("""SELECT assignment_id::text,work_order,status,stage,
                                  created_at > now() - interval '23 hours 59 minutes' AS can_resend
                           FROM assignments WHERE teacher_id=%s AND class_id=%s
                           AND work_order->>'create_thread_id'=%s AND work_order ? 'browser_material'
                           ORDER BY created_at LIMIT 1""", (teacher_id, str(class_id), thread_id))
            existing = cur.fetchone()
            if existing:
                assignment_id = existing["assignment_id"]
                video = existing["work_order"]["browser_material"].get("video")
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
                            (Json({"browser_assignment_id": assignment_id, **({"browser_video": video} if video else {})}),
                             assignment_id, assignment_id, thread_id))
        if assignment_id:
            conn.commit()
            return {"thread_id": thread_id, "assignment_id": assignment_id, "message": "Open the existing material in Create.",
                    **({"video": video} if video else {})}
    directions = roster.hide(request.directions)
    brief = {"directions": directions}
    if browser_pilot.task_id():
        brief["pilot_task_id"] = browser_pilot.task_id()
    if request.minutes is not None:
        brief["minutes"] = request.minutes
    if request.resource:
        brief["reference"] = {"title": roster.hide(request.resource.title), "excerpt": roster.hide(request.resource.excerpt)}
    if request.youtube_video:
        from src.lms_agents.tools import video_review
        from src.lms_agents.tools.browser_video import VideoClassUnavailable, VideoGradeUnavailable, class_grade, worksheet_sources
        from src.lms_agents.tools.youtube_worksheet import MAX_SECONDS, VideoLessonUnavailable, VideoReviewNeeded, resolve_youtube_lesson
        try:
            launch_limits.check_fresh_cap(str(teacher_id), conn)
            if not request.video_review_token:
                try:
                    search_options = {"excluded_ids": tuple(request.excluded_video_ids)} if request.excluded_video_ids else {}
                    assessed_grade, lesson = await asyncio.to_thread(resolve_youtube_lesson, str(teacher_id), str(class_id),
                                                                     topic, **search_options)
                except VideoReviewNeeded as warning:
                    conn.rollback()
                    response.headers["Cache-Control"] = "private, no-store"
                    scope = [str(teacher_id), str(class_id), warning.grade, thread_id, fingerprint]
                    return {"video_review": {"title": roster.hide(warning.lesson.title), "url": warning.lesson.url,
                            "grade_level": warning.grade, "reason": str(warning), "token": video_review.issue(scope, warning.lesson)}}
            with conn.cursor() as current_class:
                current_class.execute("SELECT grade_level FROM classes WHERE class_id=%s AND teacher_id=%s "
                                      "AND archived_at IS NULL FOR SHARE", (str(class_id), str(teacher_id)))
                row = current_class.fetchone()
                if not row:
                    raise VideoClassUnavailable()
                grade = class_grade(row[0])
            if request.video_review_token:
                scope = [str(teacher_id), str(class_id), grade, thread_id, fingerprint]
                try:
                    lesson = video_review.redeem(request.video_review_token, scope)
                except ValueError as exc:
                    raise HTTPException(409, str(exc)) from exc
            elif grade != assessed_grade:
                raise HTTPException(409, "This class's grade changed. Start a new video search.")
        except launch_limits.DailyCapReached as exc:
            raise HTTPException(429, str(exc)) from exc
        except VideoClassUnavailable as exc:
            raise HTTPException(404, "Class unavailable.") from exc
        except VideoGradeUnavailable as exc:
            raise HTTPException(422, "Set the grade level for the selected Lulia class before finding a video.") from exc
        except VideoLessonUnavailable as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        if not lesson or not lesson.evidence.strip():
            raise HTTPException(422, "No video with teaching evidence was available for this topic and class.")
        video = {"title": roster.hide(lesson.title), "url": lesson.url, "grade_level": grade}
        if lesson.evidence_kind == "video_observations":
            video["coverage"] = f"First {MAX_SECONDS // 60} minutes, or the full video if shorter"
        elif lesson.evidence_kind == "transcript_excerpts":
            video["coverage"] = "Selected transcript passages"
        brief["video"] = video
        brief["reference"] = {
            "title": video["title"], "evidence_kind": lesson.evidence_kind,
            "sources": worksheet_sources(roster.hide(lesson.evidence), lesson.evidence_kind),
        }
        if fresh_video:
            # Assignment creation commits on a separate connection. Make its recovery
            # key durable first, while this request still holds the operation lock.
            with transaction() as reserve:
                reserve.execute(reserve_sql + " RETURNING thread_id", reserve_values)
                if not reserve.fetchone():
                    raise HTTPException(409, "This task changed. Start a new material.")
        with conn.cursor() as cur:
            cur.execute("UPDATE create_threads SET context=context || %s WHERE thread_id=%s",
                        (Json({"browser_video": video}), thread_id))
    result = await create.run_turn(conn, str(teacher_id), class_id=str(class_id), thread_id=thread_id,
                                   message=f"{topic}. {directions}", template_id=request.format, action="make",
                                   browser_material=brief)
    msg = result["message"]
    if not msg.get("artifact_id"):
        if msg.get("cap") is not None:
            raise HTTPException(429, msg["text"])
        raise HTTPException(503, "Lulia could not start this material. Retry to continue the same task.")
    return {"thread_id": thread_id, "assignment_id": msg.get("artifact_id"), "message": msg["text"],
            **({"video": video} if video else {})}
