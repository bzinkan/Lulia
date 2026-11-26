"""Teacher-directed browser work. Ask Lulia's lookup tools stay read-only."""
import asyncio
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg2.errors import LockNotAvailable
from psycopg2.extras import Json, RealDictCursor
from pydantic import Field, model_validator

from src.lms_agents.routers import assignments
from src.lms_agents.routers.browser_coaching import require_browser_assistant, require_fact_provider
from src.lms_agents.routers.create import get_db
from src.lms_agents.tools import browser_pilot, browser_site_runs, browser_task, create_orchestrator as create
from src.lms_agents.tools import launch_limits
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.lulia_drafts import local_today
from src.lms_agents.tools.rate_limit import limiter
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


@router.post("/{class_id}/plan", response_model=browser_task.BrowserPlan)
def plan_task(class_id: UUID, request: browser_task.BrowserRequest, teacher_id: Teacher, conn=Depends(get_db)):
    roster, today, practice = classroom_context(conn, teacher_id, class_id, message=request.message,
                                               growth_report_id=request.growth_report_id,
                                               site_work_run_id=request.site_work_run_id)
    if request.fact:
        require_fact_provider(request.fact.source)
    initial_site_task = browser_pilot.task_id() if request.site_armed and not request.reviewed_for_request else None
    if initial_site_task:
        previous = browser_site_runs.first_plan(initial_site_task,request)
        if previous:
            result = browser_task.BrowserPlan.model_validate_json(previous)
            result.reply = roster.restore(result.reply)
            return result
    try:
        result = browser_task.plan(str(teacher_id), request, roster, today, practice_context=practice)
        browser_pilot.planned(result.steps, result.reply_kind)
        if initial_site_task:
            browser_site_runs.remember_plan(initial_site_task,result)
        result.reply = roster.restore(result.reply)
        return result
    except browser_task.PlanningUnavailable as exc:
        if initial_site_task and exc.before_call:
            browser_site_runs.discard_unspent_plan(initial_site_task)
        browser_pilot.finish("failed", before_call=exc.before_call)
        raise HTTPException(exc.status, str(exc)) from exc


class TaskOutcome(browser_task.StrictInput):
    outcome: Literal["completed", "stopped", "failed", "uncertain", "blocked"]


class TaskTiming(browser_task.StrictInput):
    phase: Literal["working", "waiting", "finished"]
    sequence: int = Field(strict=True,ge=0,le=2**53-1)


@router.post("/{class_id}/timing")
def time_task(class_id: UUID, request: TaskTiming, teacher_id: Teacher):
    task = browser_pilot.task_id()
    if not task:
        raise HTTPException(422, "A browser command is required.")
    with transaction() as cur:
        cur.execute("""WITH observed AS (
            SELECT task_id,started_at,
                CASE WHEN outcome IN ('stopped','blocked','failed','uncertain') THEN 'finished' ELSE %s END AS phase,
                CASE WHEN outcome IN ('stopped','blocked','failed','uncertain') THEN updated_at
                     ELSE statement_timestamp() END AS event_at FROM browser_pilot_tasks
                WHERE task_id=%s AND class_id=%s AND teacher_id=%s FOR SHARE)
            INSERT INTO browser_task_timing(task_id,phase,sequence,changed_at,active_ms,waiting_ms)
            SELECT task_id,phase,%s,event_at,GREATEST(0,extract(epoch FROM event_at-started_at)*1000)::bigint,0 FROM observed
            ON CONFLICT (task_id) DO UPDATE SET phase=EXCLUDED.phase,sequence=EXCLUDED.sequence,
                active_ms=browser_task_timing.active_ms+CASE WHEN browser_task_timing.phase='working'
                  THEN GREATEST(0,extract(epoch FROM EXCLUDED.changed_at-browser_task_timing.changed_at)*1000)::bigint ELSE 0 END,
                waiting_ms=browser_task_timing.waiting_ms+CASE WHEN browser_task_timing.phase='waiting'
                  THEN GREATEST(0,extract(epoch FROM EXCLUDED.changed_at-browser_task_timing.changed_at)*1000)::bigint ELSE 0 END,
                changed_at=EXCLUDED.changed_at WHERE browser_task_timing.sequence<EXCLUDED.sequence""",
            (request.phase, task, str(class_id), teacher_id, request.sequence))
        cur.execute("SELECT phase,sequence FROM browser_task_timing WHERE task_id=%s",(task,))
        return cur.fetchone()


@router.post("/{class_id}/outcome")
def task_outcome(class_id: UUID, request: TaskOutcome, teacher_id: Teacher):
    if not browser_pilot.task_id():
        raise HTTPException(422, "A browser command is required.")
    browser_pilot.finish(request.outcome)
    return {"recorded": True}


class VideoLookup(browser_task.StrictInput):
    operation_id: UUID
    topic: str = Field(min_length=1, max_length=180)
    video_id: browser_task.VideoId | None = None
    video_language: browser_task.VideoLanguage | None = None
    excluded_video_ids: list[browser_task.VideoId] = Field(default_factory=list, max_length=100)
    video_review_token: str | None = Field(default=None, min_length=1, max_length=98000)
    video_source_token: str | None = Field(default=None, min_length=1, max_length=98000)


async def _checked_video(conn, class_id, teacher_id, roster, request, fingerprint):
    """Return the public source or review prompt, and the checked lesson for a worksheet writer."""
    from src.lms_agents.tools import video_review
    from src.lms_agents.tools.browser_video import MAX_SECONDS, VideoClassUnavailable, VideoGradeUnavailable, class_grade
    from src.lms_agents.tools.youtube_worksheet import VideoLessonUnavailable, VideoReviewNeeded, resolve_youtube_lesson

    if request.video_source_token and (not request.video_id or request.video_review_token
                                       or request.video_id in request.excluded_video_ids):
        raise HTTPException(422, "A saved video needs its exact watch link.")
    warning = None
    scope = [str(teacher_id), str(class_id)]
    language = roster.hide(request.video_language) if request.video_language else None
    try:
        if not (request.video_review_token or request.video_source_token):
            options = {}
            if request.excluded_video_ids:
                options["excluded_ids"] = tuple(request.excluded_video_ids)
            if request.video_id:
                options["video_id"] = request.video_id
            if language:
                options["language"] = language
            try:
                with usage_context(agent="browser_video_review", teacher_id=str(teacher_id)):
                    assessed_grade, lesson = await asyncio.to_thread(resolve_youtube_lesson, *scope,
                                                                     roster.hide(request.topic), **options)
            except VideoReviewNeeded as exc:
                assessed_grade, lesson, warning = exc.grade, exc.lesson, str(exc)
        # The teacher can switch grades or archive a class while a provider is working.
        with conn.cursor() as cur:
            cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s "
                        "AND archived_at IS NULL FOR SHARE", tuple(scope))
            row = cur.fetchone()
            if not row:
                raise VideoClassUnavailable()
            grade = class_grade(row[0])
        def source_scope(video_id):
            # An explicitly selected source can move from a lookup to slides or a sheet.
            # Keep this capability separate from approval of a particular proposed search.
            return ["checked-video", str(teacher_id), str(class_id), grade, video_id, (language or "English").casefold()]

        scope += [grade, str(request.operation_id), fingerprint]
        if request.video_source_token:
            try:
                lesson = video_review.redeem(request.video_source_token, source_scope(request.video_id))
            except ValueError as exc:
                raise HTTPException(409, "This saved video has expired or its class or language changed. Find the video again.") from exc
        elif request.video_review_token:
            try:
                lesson = video_review.redeem(request.video_review_token, scope)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        elif grade != assessed_grade:
            raise HTTPException(409, "This class's grade changed. Start a new video search.")
    except VideoClassUnavailable as exc:
        raise HTTPException(404, "Class unavailable.") from exc
    except VideoGradeUnavailable as exc:
        raise HTTPException(422, "Set the grade level for the selected Lulia class before finding a video.") from exc
    except VideoLessonUnavailable as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    if not lesson or not lesson.evidence.strip():
        raise HTTPException(422, "No video with teaching evidence was available for this topic and class.")
    if lesson.youtube_id in request.excluded_video_ids:
        raise HTTPException(422, "I couldn't verify a different video for this class. "
                                 "Try refining the topic or share another watch link.")
    if request.video_id and lesson.youtube_id != request.video_id:
        raise HTTPException(422, "Lulia could not verify the exact selected video for this class.")
    video = {"title": roster.hide(lesson.title), "url": lesson.url, "grade_level": grade}
    if lesson.creator:
        video["creator"] = roster.hide(lesson.creator)
    if warning:
        return {"video_review": {**video, "reason": warning, "token": video_review.issue(scope, lesson)}}, None
    if language:
        video["language"] = language
    if lesson.evidence_kind == "video_observations":
        video["coverage"] = f"First {MAX_SECONDS // 60} minutes, or the full video if shorter"
    elif lesson.evidence_kind == "transcript_excerpts":
        video["coverage"] = "Selected transcript passages"
    return {"video": video, "video_source_token": request.video_source_token or video_review.issue(source_scope(lesson.youtube_id), lesson)}, lesson


@router.post("/{class_id}/video")
@limiter.limit("30/minute")
async def find_video(class_id: UUID, data: VideoLookup, request: Request, response: Response,
                     teacher_id: Teacher, conn=Depends(get_db)):
    roster, _, _ = classroom_context(conn, teacher_id, class_id)
    # A video-only approval cannot be replayed for a different operation or a material.
    fingerprint = "find_video:" + sha256(data.model_dump_json(exclude={"video_review_token", "video_source_token"}).encode()).hexdigest()
    result, _ = await _checked_video(conn, class_id, teacher_id, roster, data, fingerprint)
    conn.rollback()
    response.headers["Cache-Control"] = "private, no-store"
    if "video" in result:
        # The ledger checks the final step of the original plan. A lookup for a worksheet
        # or teaching deck must leave the task open while its material is being created.
        browser_pilot.finish("completed", last_step="find_video")
    return result


class VideoSlides(VideoLookup):
    directions: str = Field(default="", max_length=800)


@router.post("/{class_id}/video-slides")
@limiter.limit("30/minute")
async def make_video_slides(class_id: UUID, data: VideoSlides, request: Request, response: Response,
                            teacher_id: Teacher, conn=Depends(get_db)):
    from src.lms_agents.tools import browser_video_slides
    from src.lms_agents.tools.browser_video import worksheet_sources

    roster, _, _ = classroom_context(conn, teacher_id, class_id)
    fingerprint = "video_slides:" + sha256(data.model_dump_json(
        exclude={"video_source_token", "video_review_token"}).encode()).hexdigest()
    aid = str(data.operation_id)
    response.headers["Cache-Control"] = "private, no-store"
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # One requested deck has one saved id. A lost reply can be replayed
        # without paying for another provider call or duplicating the class item.
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired", (aid,))
        if not cur.fetchone()["acquired"]:
            raise HTTPException(409, "Lulia is preparing this presentation. Retry to see the saved result.")
        cur.execute("""SELECT assignment_id::text, title, work_order, content_json->'deck'->>'slide_count' AS n
                       FROM assignments WHERE assignment_id=%s AND teacher_id=%s AND class_id=%s""",
                    (aid, teacher_id, str(class_id)))
        existing = cur.fetchone()
        if existing:
            previous = (existing["work_order"] or {}).get("browser_material") or {}
            if previous.get("request") != fingerprint:
                raise HTTPException(409, "This operation belongs to a different presentation. Start a new one.")
            return {"assignment_id":aid, "title":existing["title"], "slide_count":int(existing["n"]),
                    "video":previous["video"]}

    selected_at = browser_pilot.select_video_material("make_video_slides", data.operation_id) if data.video_id else None
    checked, lesson = await _checked_video(conn, class_id, teacher_id, roster, data, fingerprint)
    if "video_review" in checked:
        conn.rollback()
        return checked
    video = checked["video"]
    sources = worksheet_sources(roster.hide(lesson.evidence), lesson.evidence_kind)
    if not sources:
        raise HTTPException(422, "There is not enough evidence in this video to make a presentation.")
    if selected_at:
        browser_pilot.confirm_video_material("make_video_slides", data.operation_id)
    with conn.cursor() as cur:
        cur.execute("SELECT subject FROM classes WHERE class_id=%s AND teacher_id=%s", (str(class_id), teacher_id))
        subject = roster.hide(cur.fetchone()[0] or "")
    try:
        with usage_context(teacher_id=str(teacher_id)):
            content, rubric, files = await asyncio.to_thread(browser_video_slides.make_video_slides, video, sources,
                                                              roster.hide(data.directions), subject)
    except browser_video_slides.InvalidSlideEvidence as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        raise HTTPException(503, "Lulia could not prepare the presentation. Try again.") from None

    material = {"request":fingerprint, "video":video, "reference":{"evidence_kind":lesson.evidence_kind,"sources":sources}}
    if selected_at:
        material["selected_at"] = selected_at
    if browser_pilot.task_id():
        material["pilot_task_id"] = browser_pilot.task_id()
    work_order = {"teacher_id":str(teacher_id), "class_id":str(class_id), "grade_level":video["grade_level"],
                  "subject":subject, "topic":roster.hide(data.topic), "output_template_id":"slide_deck",
                  "browser_material":material}
    # Decks use the existing native slide policy: no worksheet reserve or fresh-draft charge.
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO assignments
                       (assignment_id,teacher_id,class_id,work_order_id,title,output_template_id,output_format,
                        design_theme,standards_ids,status,questions,answer_key,file_paths,content_json,work_order,renderer)
                       VALUES (%s,%s,%s,%s,%s,'slide_deck','html','retro_earth','[]','complete',%s,%s,%s,%s,%s,'python')
                       ON CONFLICT (assignment_id) DO NOTHING RETURNING assignment_id""",
                    (aid, teacher_id, str(class_id), "VIDEO-SLIDES-"+aid, content["title"], Json(content["questions"]),
                     Json(rubric), Json(files), Json(content), Json(work_order)))
        if not cur.fetchone():
            raise HTTPException(409, "Start a new presentation to continue.")
    conn.commit()
    browser_pilot.finish("completed", last_step="make_video_slides")
    return {"assignment_id":aid, "title":content["title"], "slide_count":content["deck"]["slide_count"], "video":video}


class Material(browser_task.StrictInput):
    operation_id: UUID
    topic: str = Field(min_length=1, max_length=180)
    directions: str = Field(max_length=800)
    format: Literal["worksheet", "exit_ticket"]
    resource: browser_task.Resource | None = None
    minutes: int | None = Field(default=None, ge=1, le=180)
    youtube_video: bool = False
    video_review_token: str | None = Field(default=None, min_length=1, max_length=98000)
    video_source_token: str | None = Field(default=None, min_length=1, max_length=98000)
    video_id: browser_task.VideoId | None = None
    video_language: browser_task.VideoLanguage | None = None
    excluded_video_ids: list[browser_task.VideoId] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def check_video_source(self):
        if self.youtube_video and (self.resource is not None or self.format != "worksheet"):
            raise ValueError("Choose a worksheet and let Lulia find its video.")
        if (self.video_review_token or self.video_source_token) and not self.youtube_video:
            raise ValueError("A video preview belongs to a video worksheet.")
        if (self.video_id or self.video_language or self.excluded_video_ids) and not self.youtube_video:
            raise ValueError("Video choices belong to a video worksheet.")
        return self


@router.post("/{class_id}/material")
async def make_material(class_id: UUID, request: Material, response: Response, teacher_id: Teacher, conn=Depends(get_db)):
    """Reserve the Create thread before generation, including when a response is lost."""
    roster, _, _ = classroom_context(conn, teacher_id, class_id)
    # Keep the fingerprints of regular materials created by earlier pilot versions.
    excluded = {"video_review_token"} if request.youtube_video else {"youtube_video", "video_review_token"}
    excluded.add("video_source_token")
    for field in ("video_id", "video_language", "excluded_video_ids"):
        if not getattr(request, field):
            excluded.add(field)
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
            if task := browser_pilot.task_id():
                # Reject a missing source before reserving the operation ID. The teacher can
                # review a passage and retry this same material without creating a duplicate.
                cur.execute("""SELECT r.host,r.state,r.reason FROM browser_site_plans p
                             JOIN browser_pilot_tasks t USING(task_id) LEFT JOIN browser_site_runs r USING(task_id)
                             WHERE t.task_id=%s AND t.teacher_id=%s AND t.class_id=%s AND t.site_planned""",
                            (task, teacher_id, str(class_id)))
                source_run = cur.fetchone()
                if source_run and (not request.resource or request.resource.host != source_run["host"] or
                                   source_run["state"] != "complete" or source_run["reason"] not in ("complete","verified")):
                    raise HTTPException(409, "Review a teaching passage from the attached site before creating its worksheet.")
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
    source_token = None
    directions = roster.hide(request.directions)
    brief = {"directions": directions}
    if browser_pilot.task_id():
        brief["pilot_task_id"] = browser_pilot.task_id()
    if request.minutes is not None:
        brief["minutes"] = request.minutes
    if request.resource:
        brief["reference"] = {"title": roster.hide(request.resource.title), "excerpt": roster.hide(request.resource.excerpt)}
    if request.youtube_video:
        from src.lms_agents.tools.browser_video import worksheet_sources
        if request.video_id:
            brief["selected_at"] = browser_pilot.select_video_material("make_video_worksheet", request.operation_id)
        try:
            launch_limits.check_fresh_cap(str(teacher_id), conn)
        except launch_limits.DailyCapReached as exc:
            raise HTTPException(429, str(exc)) from exc
        result, lesson = await _checked_video(conn, class_id, teacher_id, roster, request, fingerprint)
        if "video_review" in result:
            conn.rollback()
            response.headers["Cache-Control"] = "private, no-store"
            return result
        if request.video_id:
            browser_pilot.confirm_video_material("make_video_worksheet", request.operation_id)
        video = result["video"]
        source_token = result["video_source_token"]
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
            **({"video": video} if video else {}), **({"video_source_token": source_token} if source_token else {})}
