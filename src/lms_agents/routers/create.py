"""Create page routes (chat-first Phase 2): threads and turns.

POST /create/turns is the conversation. Each turn returns a reply whose parts
are things (standard codes, shelf cards, action buttons, an artifact) and the
thread's artifacts so the page can draw the pane. The logic lives in
tools/create_orchestrator.py; this file is auth, validation and HTTP shapes.

(No `from __future__ import annotations` here: FastAPI resolves the request
model from the live annotation, and a postponed one turns the body into a
query parameter.)
"""
import logging
from datetime import date, datetime
from typing import Annotated, List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.lms_agents.tools import create_orchestrator as orch, humanities_sources as humanities
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools import reader_sources
from src.lms_agents.tools.assessment_plan import AssessmentPlanRequest
from src.lms_agents.tools.student_support import StudentSupport
from src.lms_agents.tools.class_supports import PracticePreferences

log = logging.getLogger(__name__)
router = APIRouter(prefix="/create", tags=["Create"])


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


# The buttons the page can press. Mirrors the explicit actions create_orchestrator.run_turn accepts.
TURN_ACTIONS = ("make", "use_shelf", "refine", "save_class", "slides", "student_slides", "diagram_activity", "look", "from_standard",
                "from_lesson", "from_day", "from_catalog", "from_mistake")


class TurnRequest(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def validate_intervention(cls, data):
        # Only the identifiers from a reviewed choice. Never accept prompt text,
        # evidence, or an existing conversation to change through this shortcut.
        if isinstance(data, dict) and data.get("intervention_question") is not None:
            fields = {"action", "class_id", "summary_id", "intervention_question", "template_id"}
            if (set(data) != fields or data["action"] != "from_mistake" or not data["summary_id"]
                    or data["template_id"] not in orch.INTERVENTION_TEMPLATES):
                raise HTTPException(422, "Choose a material from the class results again.")
            try:
                UUID(str(data["class_id"]))
            except ValueError:
                raise HTTPException(422, "Choose a class first.") from None
        return data

    @model_validator(mode="wrap")
    @classmethod
    def validate_reader(cls, data, handler):
        # FastAPI normally echoes the offending input in a 422. Never echo a private reading.
        if not isinstance(data, dict) or ("reader_source" not in data and data.get("action") != "from_reader"):
            return handler(data)
        if set(data) - {"action", "reader_source", "class_id", "question_count"}:
            raise HTTPException(422, "Open a fresh Reader review with one source.")
        try:
            return handler(data)
        except ValidationError:
            raise HTTPException(422, "Review your source, selected text and action, then try again.") from None

    reader_source: Optional[reader_sources.ReaderSource] = None
    video_id: Optional[str] = Field(default=None, pattern=r"^(?:[A-Za-z0-9_-]{11}|nasa:[1-9][0-9]{3,5})$")
    video_choice: Optional[Literal["worksheet", "slide_deck", "quiz_test", "approve", "partial", "retry", "cancel"]] = None
    video_request_id: Optional[UUID] = None
    video_question_type: Optional[Literal["multiple_choice", "short_answer", "true_false"]] = None
    thread_id: Optional[str] = None
    message: str = ""
    class_id: Optional[str] = None
    action: Optional[str] = None            # one of TURN_ACTIONS (buttons); None = read the message
    activity_id: Optional[str] = None       # for use_shelf
    template_id: Optional[str] = None       # for make / refine; slide_deck or student_slides for slides (Phase 130)
    question_count: Optional[int] = None
    assessment_plan: AssessmentPlanRequest | None = None
    student_support: Optional[StudentSupport] = None
    practice_preferences: PracticePreferences | None = None
    illustrate_worksheet: bool = False
    slide_image_style: Optional[Literal["standard", "photorealistic"]] = None
    artifact_id: Optional[str] = None       # the sheet on screen; an edit applies to it (default: the thread's latest)
    shaped_like: Optional[str] = None       # make: a sheet whose structure the fresh one should match (shelf copy without source)
    diagram_id: Optional[str] = None        # diagram_activity: the library drawing to label online
    parts: Optional[List[str]] = None       # diagram_activity: which of its parts (default: all)
    look: Optional[str] = None              # look: one of sheet_looks.TEACHER_LOOKS ("retro_earth" = colour, "ink_saver")
    standard_code: Optional[str] = Field(default=None, max_length=120)  # from_standard: a standard in the class's curriculum
    catalog_standard_id: Optional[UUID] = None
    catalog_grade: Optional[Literal["K", "1", "2", "3", "4", "5", "6", "7", "8"]] = None
    no_standards: Optional[bool] = None     # make it without standards, subject or lesson plans (Phase 130); None keeps the thread's choice
    lesson_key: Optional[str] = Field(default=None, max_length=200)     # from_lesson: an HMH lesson of the class (Phase 132)
    day: Optional[date] = None              # from_day: the day whose lesson it is for (Phase 140)
    plan_id: Optional[UUID] = None          # from_day: the week open on Next Week, a preview included (Phase 160)
    summary_id: Optional[UUID] = None       # from_mistake: the sheet reviewed in this class
    intervention_question: Optional[int] = Field(default=None, strict=True, gt=0, le=2147483647)
    question_numbers: Optional[List[Annotated[int, Field(gt=0)]]] = None
    pattern_id: Optional[str] = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    file: Optional[Literal["pdf", "docx", "pptx"]] = None               # the file the teacher wants once it is ready
    google: Optional[Literal["form", "slides", "doc"]] = None  # the material is for Google (Phase 90): a Form quiz, Slides or a Doc
    humanities_activity: Optional[Literal["close_reading", "paired_texts", "historical_corroboration",
                                          "classroom_dbq", "essay_planner", "ap_us_history_dbq"]] = None
    source_ids: Optional[List[Annotated[str, Field(min_length=1, max_length=100)]]] = Field(default=None, max_length=7)
    source_set_id: Optional[str] = Field(default=None, max_length=100)
    humanities_map_id: Optional[str] = Field(default=None, max_length=100)
    pictures: Optional[List[UUID]] = Field(default=None, max_length=4)  # pictures pasted with the message (Phase 144)


class VideoMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    class_id: UUID
    title: str = Field(min_length=1, max_length=180)
    publisher: str = Field(min_length=1, max_length=80)


@router.post("/video-matches")
@limiter.limit("60/minute")
def video_matches(request: Request, req: VideoMatchRequest, teacher_id: str = Depends(require_teacher)):
    """FastAPI runs this synchronous search off the event loop. Release the connection before searching."""
    from src.lms_agents.config.feature_flags import create_video_enabled
    from src.lms_agents.tools import browser_video, reader_video_lookup
    from src.lms_agents.tools.create_video import VideoProblem
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster

    with transaction() as cur:
        if not create_video_enabled(teacher_id, cur=cur):
            return JSONResponse({"error": "Video creation is unavailable."}, status_code=403)
        classroom = orch.load_class(cur, teacher_id, str(req.class_id))
        if not classroom:
            return JSONResponse({"error": "Open an active class before searching."}, status_code=404)
        try:
            browser_video.class_grade(classroom["grade_level"])
        except browser_video.VideoGradeUnavailable:
            return JSONResponse({"error": "Set a grade for this class before searching."}, status_code=422)
        roster = load_roster(cur, teacher_id)
    try:
        return reader_video_lookup.find(teacher_id, roster, req.title, req.publisher)
    except reader_video_lookup.LookupProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except VideoProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)
    except Exception as exc:
        log.warning("Reader video search failed (%s)", type(exc).__name__)
        return JSONResponse({"error": "I couldn’t check YouTube just now. Try again or describe the topic in your own words."},
                            status_code=503)


class SourcePaste(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=humanities.MAX_SOURCE_CHARS)
    attribution: str = Field(default="", max_length=500)
    unit: Literal["line", "paragraph"] = "paragraph"


@router.get("/sources/catalog")
def source_catalog(teacher_id: str = Depends(require_teacher)):
    from src.lms_agents.tools.humanities_maps import available_maps
    enabled = humanities.pilot_enabled(teacher_id)
    return {"enabled": enabled, "sets": humanities.catalog_sets() if enabled else [], "maps": available_maps() if enabled else []}


@router.post("/sources", status_code=201)
@limiter.limit("60/minute")
def paste_source(request: Request, req: SourcePaste, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools.roster_privacy import load_roster

    if not req.title.strip() or not req.text.strip():
        raise HTTPException(422, "Enter a title and a reading.")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not humanities.pilot_enabled(teacher_id, cur=cur):
            raise HTTPException(403, humanities.PILOT_MESSAGE)
        roster = load_roster(cur, str(teacher_id))
        # Preserve quotations exactly. Ask for a redacted copy if a roster name or an email is present
        # rather than silently changing an attributed source or sending student identifiers to a writer.
        if humanities.has_personal_details(roster, req.title, req.attribution, req.text):
            raise HTTPException(422, "A student name or email appeared in this reading or its description. Remove it and paste again.")
        attribution = req.attribution.strip() or "Teacher-supplied excerpt (attribution unavailable)"
        cur.execute("""INSERT INTO humanities_private_sources (teacher_id, title, attribution, text, unit)
                       VALUES (%s::uuid,%s,%s,%s,%s) RETURNING source_id::text AS id, title, attribution, unit""",
                    (teacher_id, req.title.strip(), attribution, req.text, req.unit))
        saved = dict(cur.fetchone())
    conn.commit()
    return {"source": {**saved, "origin": "teacher", "reuse": "private"}}


class SendRequest(BaseModel):
    assignment_id: UUID
    class_id: Optional[UUID] = None
    assigned_date: Optional[date] = None


@router.get("/threads")
async def list_threads(teacher_id: str = Depends(require_teacher), conn=Depends(get_db), *,
                       limit: Annotated[int, Query(ge=1, le=100)] = orch.THREAD_LIMIT,
                       class_id: Optional[str] = None, q: Annotated[str, Query(max_length=300)] = "",
                       cursor: Annotated[Optional[str], Query(max_length=120)] = None):
    """Search this teacher's history, newest first. Use class_id=none for unfiled threads."""
    if class_id is not None and class_id != "none":
        try:
            class_id = str(UUID(class_id))
        except ValueError:
            raise HTTPException(422, "Invalid class filter")
    before = None
    if cursor is not None:
        try:
            timestamp, thread_id = cursor.split("~")
            before = (datetime.fromisoformat(timestamp), str(UUID(thread_id)))
        except ValueError:
            raise HTTPException(422, "Invalid thread cursor")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        rows = orch.list_threads(cur, teacher_id, limit + 1, class_id=class_id, title_query=q, before=before)
        page = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            last = page[-1]
            next_cursor = f"{last['updated_at']}~{last['thread_id']}"
        return {"threads": page, "next_cursor": next_cursor}
    finally:
        cur.close()


@router.get("/threads/{thread_id}")
async def get_thread(thread_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    try:
        return orch.thread_detail(conn, teacher_id, str(thread_id))
    except orch.CreateError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)


class PrintSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    size: Optional[Literal["normal", "large", "full"]] = None
    labels: Optional[bool] = None
    space: Optional[Literal["normal", "lines", "box"]] = None
    art: Optional[Literal["normal", "larger", "compact"]] = None


class LayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    class_id: Optional[UUID]
    number: int = Field(strict=True, ge=1)
    settings: PrintSettings
    review: Optional[str] = Field(default=None, pattern="^[a-f0-9]{64}$")


def _layout_source(conn, teacher_id, thread_id, assignment_id, *, saving=False):
    """An artifact must belong to this teacher, this workspace, this class and this thread."""
    missing = HTTPException(404, "Open this worksheet in its original class and Create conversation.")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if saving:
            # Serialize double-clicks and recheck corrections before saving a reviewed copy.
            cur.execute("SELECT thread_id FROM create_threads WHERE thread_id=%s AND teacher_id=%s FOR UPDATE",
                        (str(thread_id), str(teacher_id)))
            if not cur.fetchone():
                raise missing
        try:
            thread = orch.load_thread(cur, str(teacher_id), str(thread_id))
            if str(assignment_id) not in thread["artifact_ids"]:
                raise missing
            if saving:
                cur.execute("SELECT assignment_id FROM assignments WHERE assignment_id=%s AND teacher_id=%s FOR SHARE",
                            (str(assignment_id), str(teacher_id)))
            row = orch._load_assignment_row(cur, str(teacher_id), str(assignment_id))
            if (row.get("file_paths") or {}).get("original_file"):
                raise missing
        except orch.CreateError:
            raise missing from None
        room = str(row["class_id"]) if row.get("class_id") else None
        if room != thread.get("class_id") or (room and not orch.load_class(cur, str(teacher_id), room)):
            raise missing
        return thread, row


@router.get("/threads/{thread_id}/worksheet-layout/{assignment_id}")
@limiter.limit("60/minute")
def worksheet_layout_settings(request: Request, thread_id: UUID, assignment_id: UUID,
                              teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools import worksheet_layout
    _, source = _layout_source(conn, teacher_id, thread_id, assignment_id)
    try:
        return {"items": worksheet_layout.items(source)}
    except worksheet_layout.LayoutError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/threads/{thread_id}/worksheet-layout/{assignment_id}")
@limiter.limit("30/minute")
def worksheet_layout_review(request: Request, thread_id: UUID, assignment_id: UUID, req: LayoutRequest,
                            teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Preview a student page. Saving requires the exact settings and the returned review digest."""
    from src.lms_agents.tools import worksheet_layout
    thread, source = _layout_source(conn, teacher_id, thread_id, assignment_id, saving=bool(req.review))
    if (str(req.class_id) if req.class_id else None) != thread.get("class_id"):
        raise HTTPException(404, "Open the original class to adjust this worksheet.")
    try:
        content, views = worksheet_layout.prepare(source, req.number, req.settings.model_dump(exclude_none=True))
        review = worksheet_layout.review_id(thread, source, content, views)
        if req.review is None:
            return {"student_html": views["student_html"], "review": review}
        if req.review != review:
            raise HTTPException(409, "The worksheet or conversation changed. Preview your changes again.")
        return worksheet_layout.save(conn, thread, source, req.number, content, views)
    except worksheet_layout.LayoutError as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError:
        conn.rollback()
        raise HTTPException(409, "This worksheet needs review. Your original is unchanged.") from None


@router.delete("/threads/{thread_id}")
async def remove_thread(thread_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    deleted = orch.delete_thread(conn, teacher_id, str(thread_id))
    if not deleted:
        return JSONResponse({"error": "Thread not found"}, status_code=404)
    return {"deleted": True, "thread_id": str(thread_id)}


@router.post("/turns")
@limiter.limit("60/minute")
async def post_turn(
    request: Request,
    req: TurnRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """One turn of the Create conversation. Omit thread_id to start a thread."""
    if req.action == "from_reader" or req.reader_source is not None:
        try:
            return await reader_sources.turn(conn, teacher_id, req)
        except HTTPException as exc:
            return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
        except Exception as exc:
            log.warning("Reader generation failed (%s)", type(exc).__name__)
            return JSONResponse({"error": "I couldn’t create that material. Review the source and try again."},
                                status_code=502)
    if req.action == "from_video":
        from src.lms_agents.config.feature_flags import create_video_enabled
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if not create_video_enabled(teacher_id, cur=cur):
                return JSONResponse({"error": "Video creation is unavailable."}, status_code=403)
        if not all((req.thread_id, req.video_id, req.video_choice, req.video_request_id)):
            return JSONResponse({"error": "Paste the video link again."}, status_code=400)
    elif req.action and req.action not in TURN_ACTIONS:
        return JSONResponse({"error": f"action must be one of {', '.join(TURN_ACTIONS)}"}, status_code=400)
    try:
        if req.action == "from_mistake":
            # Both shortcuts start fresh. Named patterns still make a warm-up.
            return await orch.run_turn(conn, teacher_id, class_id=req.class_id, action=req.action,
                                       summary_id=str(req.summary_id) if req.summary_id else None,
                                       intervention_question=req.intervention_question,
                                       template_id=req.template_id if req.intervention_question else None,
                                       question_numbers=req.question_numbers, pattern_id=req.pattern_id)
        return await orch.run_turn(
            conn, teacher_id,
            **({"assessment_plan": req.assessment_plan.model_dump(exclude_none=True, exclude_unset=True)} if req.assessment_plan else {}),
            thread_id=req.thread_id, message=req.message, class_id=req.class_id, action=req.action,
            **({"video_question_type": req.video_question_type} if req.video_question_type else {}),
            **({"video_id": req.video_id, "video_choice": req.video_choice,
                "video_request_id": str(req.video_request_id)} if req.action == "from_video" else {}),
            activity_id=req.activity_id, template_id=req.template_id, question_count=req.question_count,
            artifact_id=req.artifact_id, shaped_like=req.shaped_like,
            diagram_id=req.diagram_id, parts=req.parts, look=req.look, standard_code=req.standard_code,
            catalog_standard_id=str(req.catalog_standard_id) if req.catalog_standard_id else None,
            catalog_grade=req.catalog_grade, lesson_key=req.lesson_key, day=req.day.isoformat() if req.day else None,
            plan_id=str(req.plan_id) if req.plan_id else None, file=req.file,
            google=req.google, illustrate_worksheet=req.illustrate_worksheet, no_standards=req.no_standards,
            slide_image_style=req.slide_image_style, student_support=req.student_support,
            **({"practice_preferences": req.practice_preferences} if req.practice_preferences else {}),
            pictures=[str(p) for p in req.pictures or []],
            humanities_map_id=req.humanities_map_id, humanities_activity=req.humanities_activity, source_ids=req.source_ids, source_set_id=req.source_set_id,
        )
    except orch.CreateError as exc:
        status = 404 if "not found" in str(exc).lower() else 400
        return JSONResponse({"error": str(exc)}, status_code=status)
    except Exception as exc:  # noqa: BLE001 - never leave the page without a reply
        log.exception(f"[Create] turn failed for teacher {teacher_id}: {exc}")
        return JSONResponse({"error": f"That turn failed: {exc}"}, status_code=502)


FILE_TURN_FILES = 12            # the pages of one quiz, as photos; a PDF or a Word file is one


async def _uploaded(uploads: List[UploadFile], limit: int) -> list:
    """The uploaded files as (name, bytes), each read no further than Lulia will take."""
    from src.lms_agents.tools.file_quiz import MAX_BYTES
    out = []
    for upload in (uploads or [])[:limit]:
        if upload is None or not upload.filename:
            continue
        out.append((upload.filename, await upload.read(MAX_BYTES + 1)))
    return out


@router.post("/reader/pdf")
@limiter.limit("12/minute")
async def preview_reader_pdf(
    request: Request,
    file: UploadFile = File(...),
    class_id: UUID = Form(...),
    pages: str = Form(""),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Private preview only. Reviewed pages enter Create separately through /turns."""
    import asyncio
    from src.lms_agents.tools import reader_pdf
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cls = reader_sources.check_access(cur, teacher_id, str(class_id))
        conn.rollback()
        if not (file.filename or "").lower().endswith(".pdf"):
            raise reader_pdf.PdfProblem("Choose a PDF file.")
        data = await file.read(reader_pdf.MAX_BYTES + 1)
        result = await asyncio.to_thread(reader_pdf.preview, data, pages)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            reader_sources.check_access(cur, teacher_id, str(class_id), str(cls["grade_level"]))
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except HTTPException as exc:
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
    except reader_pdf.PdfProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    finally:
        await file.close()


@router.post("/turns/file")
@limiter.limit("12/minute")
async def post_file_turn(
    request: Request,
    files: List[UploadFile] = File(...),
    key_files: List[UploadFile] = File(default=[]),
    thread_id: Optional[str] = Form(None),
    class_id: Optional[str] = Form(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """A quiz the teacher already has (a PDF, a Word file, photos of its pages), read into a quiz of the
    thread so it can be a Google Form (Phase 162). Answers like any turn; a file Lulia cannot read is a
    reply in the thread, never an error page."""
    for value in (thread_id, class_id):
        if value:
            try:
                UUID(value)
            except ValueError:
                return JSONResponse({"error": "Thread or class not found"}, status_code=404)
    try:
        upload = {"files": await _uploaded(files, FILE_TURN_FILES), "key_files": await _uploaded(key_files, FILE_TURN_FILES)}
        return await orch.run_turn(conn, teacher_id, thread_id=thread_id or None, class_id=class_id or None,
                                   action="from_file", upload=upload)
    except orch.CreateError as exc:
        status = 404 if "not found" in str(exc).lower() else 400
        return JSONResponse({"error": str(exc)}, status_code=status)
    except Exception as exc:  # noqa: BLE001 - never leave the page without a reply
        log.exception(f"[Create] file turn failed for teacher {teacher_id}: {exc}")
        return JSONResponse({"error": "Lulia could not read that file. Try again."}, status_code=502)


@router.post("/threads/{thread_id}/send")
async def send_to_class(
    thread_id: UUID,
    req: SendRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Put one of the thread's artifacts on a class (and a day)."""
    try:
        thread = orch.thread_detail(conn, teacher_id, str(thread_id))
        return orch.send_artifact(conn, teacher_id, thread, str(req.assignment_id),
                                  str(req.class_id) if req.class_id else None, req.assigned_date)
    except orch.CreateError as exc:
        status = 404 if "not found" in str(exc).lower() else 400
        return JSONResponse({"error": str(exc)}, status_code=status)


@router.get("/assessment-skills")
def assessment_skills(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Suggest lesson goals without treating a scheduled lesson as completed."""
    from src.lms_agents.tools.assessment_flow import completed_skills
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not orch.load_class(cur, teacher_id, str(class_id)):
            raise HTTPException(404, "Class not found")
        return {"skills": completed_skills(cur, teacher_id, str(class_id))[:20]}


@router.get("/today")
def today(class_id: UUID, start: Optional[date] = None, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The class's lesson for the Today card (Phase 140): on ``start``, the teacher's first day still to plan, else the
    next school day that has one. ``lesson`` is null when the class has no plan or calendar for those days. No model
    call. Plain ``def``: it reads the pacing map, which takes a moment (decision 47)."""
    from src.lms_agents.tools import today_lesson
    first = today_lesson.first_day(start, date.today())
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        if not orch.load_class(cur, teacher_id, str(class_id)):
            return JSONResponse({"error": "Class not found"}, status_code=404)
        return {"lesson": today_lesson.next_lesson(cur, teacher_id, str(class_id), first), "start": first.isoformat()}
    finally:
        cur.close()


@router.get("/stages")
async def stages(_: str = Depends(require_teacher)):
    """The generation stages in order with their labels (for the progress strip)."""
    return {"stages": [{"id": s, "label": orch.STAGE_LABELS[s]} for s in orch.STAGES]}
