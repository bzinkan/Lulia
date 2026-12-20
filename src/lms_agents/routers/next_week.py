"""Focused Next Week Pack API.

This is a launch-mode wrapper over the existing planner. It keeps the old plan
engine as the source of truth while giving the dashboard a product-specific
surface for "next week's ready-to-teach pack."
"""
import asyncio
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field, ValidationError, model_validator

from src.lms_agents.crews.planning_crew import (
    check_reader_lesson, count_plan_terminal, finalize_plan, refresh_assessment_status, run_planner,
)
from src.lms_agents.tools.assessment_plan import AssessmentPlanRequest
from src.lms_agents.tools.assessment_flow import validated_settings
from src.lms_agents.routers.plans import PlannedSourceActivity, start_plan_generation
from src.lms_agents.tools import humanities_sources
from src.lms_agents.tools.auth import assert_owner_or_403, require_teacher
from src.lms_agents.tools import (
    class_supports, lesson_standards, pack_changes, pacing_week, plan_ahead, practice_sites, sheet_counts, sheet_level, textbook_match,
    rectangle_plate, week_materials, week_recap, week_replace,
)
from src.lms_agents.tools.class_pacing import PacingProblem, load_pacing, pacing_standard_wordings
from src.lms_agents.tools.class_textbook import HMH_USES
from src.lms_agents.tools.content_quality_gate import current_quality, needs_rescore
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.feature_flags import is_feature_enabled
from src.lms_agents.tools.launch_limits import DailyCapReached
from src.lms_agents.tools.plan_reviser import (
    MAX_MESSAGE_CHARS, PlanProblem, revise_preview, set_day_standards, set_lesson_outline, set_question_counts, undo_preview,
)
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.package_request import PackageRequest, check_available
from src.lms_agents.tools import pack_figure_edits, week_diagrams
from src.lms_agents.tools.school_calendar import filter_school_days_for_planner
from src.lms_agents.tools.week_focus import MAX_NOTE_CHARS, FocusProblem, clean_note, focus_options, resolve_focus

router = APIRouter(prefix="/next-week", tags=["Next Week"])

DEFAULT_INCLUDE = ["worksheet", "quiz_test"]
DAY_IDS = list(pacing_week.WEEKDAYS)


class PacedDay(BaseModel):
    date: date
    lesson_id: UUID


class PacingSelection(BaseModel):
    revision: int = Field(ge=1)
    days: list[PacedDay] = Field(min_length=1, max_length=5)


class PracticeLine(BaseModel):
    """Practice the teacher assigns on one of their own sites (Phase 82)."""
    day: str = Field(min_length=3, max_length=10)
    site: str = Field(min_length=1, max_length=60)
    what: str = Field(min_length=1, max_length=practice_sites.MAX_WHAT * 2)
    ref: str | None = Field(default=None, max_length=80)


class PracticeSite(BaseModel):
    id: str | None = Field(default=None, max_length=60)
    name: str | None = Field(default=None, max_length=80)


Grouping = Literal["partner", "group", "stations"]
PrintLook = Literal["retro_earth", "illustrated", "workbook", "academic", "full_colour", "ink_saver"]   # sheet_looks.PRINT_LOOKS (Phase 86)


class QuestionCounts(BaseModel):
    warm_up: int | None = Field(default=None, ge=sheet_counts.BOUNDS["warm_up"][0], le=sheet_counts.BOUNDS["warm_up"][1])
    worksheet: int | None = Field(default=None, ge=sheet_counts.BOUNDS["worksheet"][0], le=sheet_counts.BOUNDS["worksheet"][1])
    exit_ticket: int | None = Field(default=None, ge=sheet_counts.BOUNDS["exit_ticket"][0], le=sheet_counts.BOUNDS["exit_ticket"][1])
    quiz_test: int | None = Field(default=None, ge=sheet_counts.BOUNDS["quiz_test"][0], le=sheet_counts.BOUNDS["quiz_test"][1])
    student_slides: int | None = Field(default=None, ge=sheet_counts.BOUNDS["student_slides"][0], le=sheet_counts.BOUNDS["student_slides"][1])
    challenge: int | None = Field(default=None, ge=sheet_counts.BOUNDS["challenge"][0], le=sheet_counts.BOUNDS["challenge"][1])
    fluency: int | None = Field(default=None, ge=sheet_counts.BOUNDS["fluency"][0], le=sheet_counts.BOUNDS["fluency"][1])


class ClassSettingsRequest(BaseModel):
    """How long the class is and how it may be grouped (Phase 84), kept on the class."""
    class_id: str
    period_length_minutes: int | None = Field(default=None, ge=20, le=180)
    grouping: list[Grouping] | None = Field(default=None, max_length=3)
    instructional_supports: list[class_supports.Support] | None = Field(default=None, max_length=4)
    answer_space: class_supports.AnswerSpace | None = None
    worksheet_print_size: class_supports.PrintSize | None = None
    worksheet_columns: class_supports.WorksheetColumns | None = None
    student_slide_intro: class_supports.SlideIntro | None = None
    student_slide_space: class_supports.SlideSpace | None = None
    print_look: PrintLook | None = None
    # Phase 108: which HMH pieces Lulia suggests; "lulia" is Lulia's own sheets in their place (Phase 127)
    hmh_use: Literal["print", "online", "both", "lulia"] | None = None
    question_counts: QuestionCounts | None = None                 # Phase 109: how many questions each sheet has
    materials: list[Literal["warm_up", "teacher_guide", "worksheet", "quiz_test", "student_slides"]] | None = Field(
        default=None, min_length=1, max_length=5)                  # Phase 117: what Next Week makes for this class
    level: Literal["easier", "on_grade", "challenge"] | None = None    # Phase 132: how hard this class's work is


class SlidesRequest(BaseModel):
    assignment_id: UUID


class PracticeUpdateRequest(BaseModel):
    practice: list[PracticeLine] = Field(default_factory=list, max_length=practice_sites.MAX_ENTRIES * 2)


class PracticeSitesRequest(BaseModel):
    sites: list[PracticeSite] = Field(default_factory=list, max_length=len(practice_sites.CATALOG) + practice_sites.MAX_OWN_SITES)


CollectionMaterial = Literal["slide_deck", "key_terms", "study_guide", "task_cards", "vocab_cards", "homework_packet"]
CoreMaterial = Literal["warm_up", "teacher_guide", "worksheet", "student_slides", "exit_ticket", "quiz_test"]


class LessonOutlineRequest(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    revision: int = Field(ge=0)
    objectives: list[str] = Field(min_length=1, max_length=2)
    terms: list[str] = Field(default_factory=list, max_length=6)
    evidence: str = Field(min_length=1, max_length=180)
    example: str = Field(default="", max_length=180)
    visual: str = Field(default="", max_length=180)
    fact: str = Field(default="", max_length=180)
    source: str = Field(default="", max_length=180)
    core: list[CoreMaterial] | None = Field(default=None, max_length=6)
    additions: list[CollectionMaterial] = Field(default_factory=list, max_length=6)


class NextWeekPreviewRequest(BaseModel):
    package_request: PackageRequest | None = None
    practice_preferences: class_supports.PracticePreferences | None = None
    collection_additions: list[CollectionMaterial] = Field(default_factory=list, max_length=6)
    assessment_plan: AssessmentPlanRequest | None = None
    humanities_selections: list[PlannedSourceActivity] = Field(default_factory=list, max_length=5)
    class_id: str
    week_start: str | None = None
    days: int = Field(5, ge=1, le=5)
    include: list[str] = Field(default_factory=lambda: list(DEFAULT_INCLUDE))
    content_source: str = "curriculum"
    custom_prompt: str | None = None
    standards_input: str | None = None
    period_length_minutes: int | None = None
    # What the week covers, chosen by the teacher. Sending any of these makes it a focused plan.
    unit_id: str | None = Field(default=None, max_length=200)
    standards: list[str] | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS * 2)
    pacing: PacingSelection | None = None
    practice: list[PracticeLine] = Field(default_factory=list, max_length=practice_sites.MAX_ENTRIES * 2)
    grouping: list[Grouping] = Field(default_factory=list, max_length=3)
    print_look: PrintLook | None = None
    replace_from: date | None = None      # starting a built week over: the first day to replace (Phase 111)
    expected_dates: list[date] | None = Field(default=None, min_length=1, max_length=5)


class ReaderPlan(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    class_id: UUID
    title: str = Field(min_length=1, max_length=180)
    objective: str = Field(min_length=1, max_length=400)
    day: date
    minutes: int = Field(ge=10, le=180)

    @model_validator(mode="wrap")
    @classmethod
    def validate_reader(cls, data, handler):
        # A normal validation error echoes the rejected material to the browser.
        try:
            return handler(data)
        except ValidationError:
            raise HTTPException(422, "Check your lesson details, teaching day and period length.") from None


@router.post("/reader/preview")
def preview_reader_lesson(req: ReaderPlan, teacher_id: str = Depends(require_teacher)):
    """One reviewed lesson in the active Week Plan UI. Approval stays a separate teacher action."""
    from src.lms_agents.tools import reader_sources

    if req.day.weekday() > 4:
        raise HTTPException(422, "Choose a teaching day from Monday to Friday.")
    class_id = str(req.class_id)
    source = reader_sources.ReaderSource(kind="lesson", action="worksheet",
                                         title=req.title, focus=req.objective)
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cls = check_reader_lesson(cur, teacher_id, class_id, req.day)
            roster = reader_sources.check_source(cur, teacher_id, source)
    finally:
        conn.close()

    # Week Plan reopens a stored week by ID. Supply a single weekday directly, without a restart request.
    subject = cls.get("course_subject") or cls.get("subject") or "General"
    if humanities_sources.has_personal_details(roster, subject):
        subject = "General"
    result = run_planner(
        class_id=class_id, teacher_id=teacher_id, duration_type="week",
        week_start_date=req.day - timedelta(days=req.day.weekday()),
        selected_days=[DAY_IDS[req.day.weekday()]], expected_dates=[req.day],
        reader_class={"grade_level": cls["grade_level"], "subject": subject},
        period_length_minutes=req.minutes, content_source="custom",
        custom_prompt=f"Lesson topic: {req.title}\nTeaching objective: {req.objective}",
        design_theme="retro_earth", material_types=["worksheet"], materials_by_lesson=True,
        print_look=cls.get("print_look"), question_counts=cls.get("question_counts"), level=cls.get("level"),
    )
    if result.get("error"):
        return JSONResponse(result, status_code=409 if result.get("schedule_conflict") else 400)
    return result


class KeepBuiltRequest(BaseModel):
    class_id: UUID
    week_start: date


class RecapAnswer(BaseModel):
    lesson_id: str = Field(min_length=1, max_length=80)
    outcome: Literal["done", "more", "not_taught", "drop"]
    days: int = Field(default=1, ge=1, le=week_recap.MAX_MORE_DAYS)


class RecapRequest(BaseModel):
    """How a week went, a lesson at a time (Phase 131)."""
    class_id: UUID
    week_start: date
    lessons: list[RecapAnswer] = Field(default_factory=list, max_length=20)
    move_later: bool = True
    dry_run: bool = False         # show what would move and keep nothing


class PlanAheadRequest(BaseModel):
    """How far ahead a class plans (Phase 145), and whether each week's sheets are made after the check-in before it."""
    class_id: UUID
    week_start: date
    weeks: int = Field(ge=1, le=plan_ahead.MAX_WEEKS)
    auto: bool = False


class LessonDaysRequest(BaseModel):
    class_id: UUID
    lesson_id: str = Field(min_length=1, max_length=80)
    step: Literal[-1, 1]
    week_start: date
    weeks: int = Field(1, ge=1, le=plan_ahead.MAX_WEEKS)


class BuildWeekRequest(BaseModel):
    class_id: UUID
    week_start: date


class SuggestLessonsRequest(BaseModel):
    class_id: UUID
    unit_id: str | None = Field(default=None, max_length=200)
    standards: list[str] | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS * 2)
    week_start: date
    weeks: int = Field(1, ge=1, le=plan_ahead.MAX_WEEKS)


class SuggestedLesson(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    objective: str = Field(default="", max_length=600)
    days: int = Field(ge=1, le=10)
    standards: list[str] = Field(default_factory=list, max_length=20)
    kind: Literal["lesson", "assessment"] = "lesson"


class SaveLessonsRequest(BaseModel):
    class_id: UUID
    unit: str = Field(default="", max_length=160)
    lessons: list[SuggestedLesson] = Field(min_length=1, max_length=40)
    week_start: date
    weeks: int = Field(1, ge=1, le=plan_ahead.MAX_WEEKS)


class MatchStandardsRequest(BaseModel):
    class_id: UUID
    lesson_ids: list[UUID] = Field(min_length=1, max_length=20)


class LessonStandardsRequest(BaseModel):
    class_id: UUID
    lesson_id: UUID
    codes: list[str] | None = Field(default=None, max_length=40)    # None goes back to what Lulia found


class DayStandardsRequest(BaseModel):
    codes: list[str] = Field(max_length=40)


class WeekVersionRequest(BaseModel):
    model_config = {"extra": "forbid"}
    day: Literal["mon", "tue", "wed", "thu", "fri"]
    template: Literal["worksheet", "warm_up", "student_slides", "exit_ticket", "quiz_test",
                      "study_guide", "task_cards", "homework_packet"]
    profiles: list[Literal["iep_reading_reduced", "504_extended_time", "ell_beginner",
                           "ell_intermediate", "gifted_enriched"]] = Field(min_length=1, max_length=5)


class NextWeekApproveRequest(BaseModel):
    shared_diagrams: week_diagrams.SharedDiagrams | None = None
    print_look: PrintLook | None = None
    revision: int | None = Field(default=None, ge=0)
    collection_versions: list[WeekVersionRequest] | None = Field(default=None, max_length=40)
    sync_to_classroom: bool = False
    illustrated_worksheet_days: list[Literal["mon", "tue", "wed", "thu", "fri"]] | None = Field(default=None, max_length=5)
    replace_built: bool = False           # the teacher was told this takes the place of a week already built (Phase 111)


    @model_validator(mode="after")
    def requires_preview(self):
        if self.shared_diagrams is not None and (self.revision is None or self.sync_to_classroom):
            raise ValueError("Review the current preview and its diagrams before building. Share after review.")
        if (self.collection_versions is not None or self.print_look is not None) and self.revision is None:
            raise ValueError("Review the current preview before choosing support copies.")
        return self


class NextWeekReviseRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS * 2)
    pictures: list[UUID] | None = Field(default=None, max_length=4)     # pictures pasted with the message (Phase 144)


def _class_for_teacher(class_id: str, teacher_id: str) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM classes WHERE class_id = %s::uuid", (class_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _plan_for_teacher(plan_id: str, teacher_id: str) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM lesson_plans WHERE plan_id = %s::uuid", (plan_id,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Plan not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _safe_include(include: list[str]) -> list[str]:
    # The week's builder makes sheets and checks; slides are made from a finished sheet
    # after approval (Phase 84), and interactive or forms here only ever made a worksheet.
    allowed = {"warm_up", "teacher_guide", "worksheet", "quiz_test", "exit_ticket", "student_slides"}
    mapped = []
    for item in include:
        if item == "video":
            continue
        if item == "exit_ticket":
            mapped.append("quiz_test")
        elif item in allowed:
            mapped.append(item)
    return list(dict.fromkeys(mapped)) or list(DEFAULT_INCLUDE)


def _merge_progress_metadata(plan_data: dict) -> list[dict]:
    """Return UI assignment progress with stable metadata from material rows."""
    progress = plan_data.get("generation_progress") or {}
    materials = progress.get("materials") or []
    assignments = progress.get("assignments") or []
    material_by_assignment = {
        str(item.get("assignment_id")): item
        for item in materials
        if item.get("assignment_id")
    }
    merged = []
    for item in assignments:
        entry = dict(item)
        material = material_by_assignment.get(str(entry.get("assignment_id"))) or {}
        for key in ("source_assignment_id", "revision_action", "source"):
            if entry.get(key) is None and material.get(key) is not None:
                entry[key] = material[key]
        merged.append(entry)
    progress["assignments"] = merged
    plan_data["generation_progress"] = progress
    return merged


def _attach_versions(items, plan, teacher_id):
    """Resolve only children of current pack sheets. Replaced sheets keep their old copies."""
    from contextlib import closing
    from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES

    chosen = (plan.get("plan_data") or {}).get("collection_versions") or {}
    if not chosen:
        return
    parents = {}
    for item in items:
        profiles = (chosen.get(str(item.get("day") or "")[:3].lower()) or {}).get(item.get("template"))
        if profiles and item.get("assignment_id") and item.get("status") == "complete":
            item["support_copies"] = [{"profile": p} for p in profiles if p in DEFAULT_PROFILES]
            parents[str(item["assignment_id"])] = item
    if not parents:
        return
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""SELECT assignment_id::text AS id, source_assignment_id::text AS parent,
                              work_order->>'week_version_profile' AS profile
                         FROM assignments
                        WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND plan_id = %s::uuid
                          AND source_assignment_id = ANY(%s::uuid[]) AND status = 'complete'
                          AND work_order->>'week_version_profile' IS NOT NULL""",
                    (teacher_id, plan["class_id"], plan["plan_id"], list(parents)))
        for row in cur.fetchall():
            for copy in parents[row["parent"]]["support_copies"]:
                if copy["profile"] == row["profile"]:
                    copy["assignment_id"] = row["id"]


def _school_dates(teacher_id: str, week_start: date, class_id: str | None = None) -> list[date]:
    # The class's own days are not its teaching days (Phase 169).
    eligible, _ = filter_school_days_for_planner(teacher_id, week_start, DAY_IDS, class_id=class_id)
    return [week_start + timedelta(days=DAY_IDS.index(day)) for day in eligible]


def _pacing_options(
    class_id: str, teacher_id: str, week_start: date | None, school_dates: list[date] | None = None,
) -> dict | None:
    if week_start is None or week_start.weekday() != 0:
        return None
    pacing_map = load_pacing(class_id)
    if not pacing_map or not pacing_map["revision"]:
        return None
    # A map the teacher made from their own Drive pacing sheet (Phase 74) or HMH lessons (Phase 124) is always used;
    # other maps stay behind the class_pacing switch.
    if not (pacing_map.get("drive_source") or pacing_map.get("textbook_source") or pacing_map.get("lulia_source")) \
            and not is_feature_enabled(teacher_id, "class_pacing"):
        return None
    if school_dates is None:
        school_dates = _school_dates(teacher_id, week_start, class_id)
    # The dates as the weeks before went, not only as the calendar has them (Phase 131).
    pacing_map = week_recap.with_answers(pacing_map, teacher_id, class_id, week_start)
    result = pacing_week.pacing_options(pacing_map, school_dates)
    for lesson in result["lessons"]:
        lesson["needs_standards"] = lesson_standards.needs_match(lesson)
    return result if result["lessons"] else None


def _pacing_result(operation, *args):
    try:
        return operation(*args)
    except PacingProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def _recap_result(operation, *args, **kwargs):
    try:
        return _pacing_result(lambda: operation(*args, **kwargs))
    except week_recap.RecapProblem as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/recap")
def get_recap(class_id: UUID, week_start: date, today: date | None = None, teacher_id: str = Depends(require_teacher)):
    """The week before ``week_start`` for the teacher to look back on (Phase 131). ``recap`` is null when there is
    nothing to ask. No model call."""
    _class_for_teacher(str(class_id), teacher_id)
    if week_start.weekday() != 0:
        raise HTTPException(status_code=400, detail="Choose the Monday of the week you want to plan.")
    server = date.today()
    # The teacher's own date, within a day of the server's: their Friday evening is the server's Saturday.
    now = today if today and abs((today - server).days) <= 1 else server
    return {"recap": _recap_result(week_recap.get, str(class_id), teacher_id, week_start, now)}


@router.put("/recap")
def put_recap(req: RecapRequest, teacher_id: str = Depends(require_teacher)):
    """Keep how a week went, or show what that would move (``dry_run``). No model call."""
    _class_for_teacher(str(req.class_id), teacher_id)
    if req.week_start.weekday() != 0:
        raise HTTPException(status_code=400, detail="Choose the Monday of the week you are looking back on.")
    recap = _recap_result(
        week_recap.save, str(req.class_id), teacher_id, req.week_start,
        [item.model_dump() for item in req.lessons], req.move_later, dry_run=req.dry_run)
    making = None
    if not req.dry_run:
        # A class planning ahead has the next week's sheets made now, from the plan as this answer leaves it (Phase 145).
        nxt = plan_ahead.after_check_in(str(req.class_id), teacher_id, req.week_start, date.today())
        if nxt is not None and _send_build(str(req.class_id), teacher_id, nxt, "check-in"):
            making = nxt.isoformat()
    return {"recap": recap, "making": making}


def _send_build(class_id: str, teacher_id: str, monday: date, reason: str) -> bool:
    """Start making a week's preview and pack on the job runner. Never raises: a week not started says so on the page."""
    import inngest
    from src.lms_agents.inngest.client import inngest_client
    event = plan_ahead.event_for(class_id, teacher_id, monday, reason)
    try:
        inngest_client.send_sync(inngest.Event(name=event["name"], id=event["id"], data=event["data"]))
    except Exception as exc:  # noqa: BLE001
        plan_ahead.record(class_id, teacher_id, monday, "failed", "Lulia couldn't start making that week. Try again.")
        return False
    plan_ahead.record(class_id, teacher_id, monday, "started")
    return True


def _ahead_result(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except plan_ahead.PlanAheadProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except PacingProblem as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/ahead")
def get_ahead(class_id: UUID, week_start: date, weeks: int | None = Query(None, ge=1, le=plan_ahead.MAX_WEEKS),
              today: date | None = None, teacher_id: str = Depends(require_teacher)):
    """The weeks ahead of a class, lesson by lesson and day by day (Phase 145). No model call."""
    return _ahead_result(plan_ahead.board, str(class_id), teacher_id, week_start, weeks, today or date.today())


@router.put("/plan-ahead")
def put_plan_ahead(req: PlanAheadRequest, teacher_id: str = Depends(require_teacher)):
    """How far ahead the class plans, kept on the class; with ``auto``, each week's sheets are made after its check-in."""
    _class_for_teacher(str(req.class_id), teacher_id)
    _ahead_result(plan_ahead.save_settings, str(req.class_id), teacher_id, req.weeks, req.auto, req.week_start)
    return _ahead_result(plan_ahead.board, str(req.class_id), teacher_id, req.week_start, req.weeks, date.today())


@router.put("/lesson-days")
def put_lesson_days(req: LessonDaysRequest, teacher_id: str = Depends(require_teacher)):
    """One more or one fewer day for a lesson; the lessons after it move. No model call."""
    _class_for_teacher(str(req.class_id), teacher_id)
    return _ahead_result(plan_ahead.set_length, str(req.class_id), teacher_id, req.lesson_id, req.step, req.week_start,
                         req.weeks, date.today())


@router.post("/plan-ahead/build")
def build_ahead_week(req: BuildWeekRequest, teacher_id: str = Depends(require_teacher)):
    """Make a week of the plan now: its preview and its pack, on the job runner."""
    _class_for_teacher(str(req.class_id), teacher_id)
    monday = req.week_start - timedelta(days=req.week_start.weekday())
    from src.lms_agents.tools.class_pacing import _cursor
    with _cursor() as cur:
        free = plan_ahead.week_free(cur, teacher_id, str(req.class_id), monday)
    if not free:
        return JSONResponse({"error": "That week is already planned. Open it to see it."}, status_code=409)
    if not _send_build(str(req.class_id), teacher_id, monday, "asked"):
        return JSONResponse({"error": "Lulia couldn't start making that week. Try again."}, status_code=503)
    return {"making": monday.isoformat()}


@router.post("/lessons/suggest")
@limiter.limit("10/minute")
def suggest_ahead_lessons(request: Request, req: SuggestLessonsRequest, teacher_id: str = Depends(require_teacher)):
    """Lulia's lessons and their days for a class with no calendar (Phase 145). Nothing is kept until the teacher saves."""
    _class_for_teacher(str(req.class_id), teacher_id)
    from src.lms_agents.tools.class_pacing import _cursor
    from src.lms_agents.tools.week_recap import school_day_check
    with _cursor() as cur:
        school_day = school_day_check(cur, teacher_id, str(req.class_id))
    mondays, _ = plan_ahead.span(req.week_start - timedelta(days=req.week_start.weekday()), req.weeks, school_day)
    days = sum(1 for m in mondays for i in range(5) if school_day(m + timedelta(days=i)))
    return _ahead_result(plan_ahead.suggest_lessons, str(req.class_id), teacher_id, req.unit_id, req.standards,
                         req.note or "", days)


@router.put("/lessons")
def save_ahead_lessons(req: SaveLessonsRequest, teacher_id: str = Depends(require_teacher)):
    """The lessons as the teacher left them become the class's plan."""
    _class_for_teacher(str(req.class_id), teacher_id)
    _ahead_result(plan_ahead.save_lessons, str(req.class_id), teacher_id, req.unit, [l.model_dump() for l in req.lessons])
    return _ahead_result(plan_ahead.board, str(req.class_id), teacher_id, req.week_start, req.weeks, date.today())


@router.post("/lesson-standards/match")
@limiter.limit("20/minute")
def match_lesson_standards(request: Request, req: MatchStandardsRequest, teacher_id: str = Depends(require_teacher)):
    """Find standards for calendar lessons that have none (Phase 109): one call for their units, then kept."""
    _class_for_teacher(str(req.class_id), teacher_id)
    return _pacing_result(lesson_standards.match_lessons, str(req.class_id), teacher_id, [str(v) for v in req.lesson_ids])


@router.put("/lesson-standards")
def put_lesson_standards(req: LessonStandardsRequest, teacher_id: str = Depends(require_teacher)):
    """The teacher's own standards for a lesson. No model call, and nothing replaces them."""
    _class_for_teacher(str(req.class_id), teacher_id)
    return _pacing_result(lesson_standards.save_choice, str(req.class_id), teacher_id, str(req.lesson_id), req.codes)


@router.get("/focus")
def next_week_focus(
    class_id: UUID = Query(...), week_start: date | None = Query(None),
    teacher_id: str = Depends(require_teacher),
):
    """The units and standards this class can cover next week. No model call."""
    cls = _class_for_teacher(str(class_id), teacher_id)
    options = focus_options(str(class_id))
    options["class_settings"] = _class_settings(cls)
    school_dates = _school_dates(teacher_id, week_start, str(class_id)) if week_start and week_start.weekday() == 0 else None
    if school_dates is not None:
        options["school_dates"] = [day.isoformat() for day in school_dates]
    pacing = _pacing_options(str(class_id), teacher_id, week_start, school_dates)
    if pacing is not None:
        matches = textbook_match.listing(str(class_id), teacher_id)
        waiting = {item["lesson_id"] for item in matches["lessons"]
                   if item["source"] is None or (item["source"] == "suggested" and item["keys"])} if matches["hmh"] else set()
        options["pacing"] = {**pacing, "standards": lesson_standards.public(str(class_id), teacher_id)["standards"],
                             "hmh_open": len(waiting & {day["lesson_id"] for day in pacing["days"]})}
    # A week that reaches past the lessons written so far names the year's next unit, whose lessons come first.
    from src.lms_agents.tools import year_plan
    if school_dates and (due := year_plan.due(str(class_id), teacher_id, pacing["days"] if pacing else None)):
        options["year_due"] = due
    from src.lms_agents.tools.google_integration_sync import drive_pacing_offer
    if offer := drive_pacing_offer(teacher_id, str(class_id), week_start):
        options["drive_pacing"] = offer
    return options


def _class_settings(cls: dict) -> dict:
    prefs = cls.get("template_prefs") if isinstance(cls.get("template_prefs"), dict) else {}
    return {
        "period_length_minutes": int(cls.get("period_length_minutes") or 50),
        "grouping": [g for g in prefs.get("week_grouping") or [] if g in ("partner", "group", "stations")],
        "print_look": prefs.get("print_look") if prefs.get("print_look") in _print_looks() else "retro_earth",
        "hmh_use": prefs.get("hmh_use") if prefs.get("hmh_use") in HMH_USES else "print",
        "question_counts": sheet_counts.clean_counts(prefs.get("question_counts"), cls.get("grade_level"), cls.get("subject")),
        "question_choices": sheet_counts.choices(cls.get("grade_level"), cls.get("subject")),
        "level": sheet_level.of_prefs(prefs),
        "level_choices": sheet_level.choices(),
        "instructional_supports": class_supports.selected(prefs),
        "answer_space": class_supports.answer_space(prefs),
        "worksheet_print_size": class_supports.worksheet_print_size(prefs),
        "worksheet_columns": class_supports.worksheet_columns(prefs),
        "student_slide_intro": class_supports.student_slide_intro(prefs),
        "student_slide_space": class_supports.student_slide_space(prefs),
        "support_choices": class_supports.choices(),
        "materials": [m for m in prefs.get("week_materials") or [] if m in ("warm_up", "teacher_guide", "worksheet", "quiz_test", "student_slides")],
    }


def _print_looks() -> tuple:
    from src.lms_agents.tools.sheet_looks import PRINT_LOOKS
    return PRINT_LOOKS


@router.put("/class-settings")
def put_class_settings(req: ClassSettingsRequest, teacher_id: str = Depends(require_teacher)):
    """Save how long a class is and how Next Week may group it (Phase 84). No model call."""
    _class_for_teacher(req.class_id, teacher_id)
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        if req.period_length_minutes is not None:
            cur.execute("UPDATE classes SET period_length_minutes = %s, updated_at = NOW() WHERE class_id = %s::uuid "
                        "AND teacher_id = %s::uuid", (req.period_length_minutes, req.class_id, teacher_id))
        if req.print_look is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb)
                          || jsonb_build_object('print_look', %s::text), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (req.print_look, req.class_id, teacher_id),
            )
        for key in class_supports.LAYOUT_FIELDS:
            value = getattr(req, key)
            if value is None:
                continue
            patch = {} if value == "normal" else {key: value}
            cur.execute(
                """UPDATE classes SET template_prefs = (COALESCE(template_prefs, '{}'::jsonb)
                          - %s::text) || %s::jsonb, updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (key, Json(patch), req.class_id, teacher_id),
            )
        if req.instructional_supports is not None:
            values = class_supports.selected({"instructional_supports": req.instructional_supports})
            cur.execute(
                """UPDATE classes SET template_prefs = (COALESCE(template_prefs, '{}'::jsonb)
                          - 'instructional_supports') || %s::jsonb, updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (Json({"instructional_supports": values} if values else {}), req.class_id, teacher_id),
            )
        if req.level is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb)
                          || jsonb_build_object('level', %s::text), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (req.level, req.class_id, teacher_id),
            )
        if req.grouping is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb)
                          || jsonb_build_object('week_grouping', %s::jsonb), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (Json(list(dict.fromkeys(req.grouping))), req.class_id, teacher_id),
            )
        if req.hmh_use is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb)
                          || jsonb_build_object('hmh_use', %s::text), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (req.hmh_use, req.class_id, teacher_id),
            )
        if req.question_counts is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb) || jsonb_build_object(
                          'question_counts', COALESCE(template_prefs->'question_counts', '{}'::jsonb) || %s::jsonb), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (Json(req.question_counts.model_dump(exclude_none=True)), req.class_id, teacher_id),
            )
        if req.materials is not None:
            cur.execute(
                """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb)
                          || jsonb_build_object('week_materials', %s::jsonb), updated_at = NOW()
                    WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
                (Json(list(dict.fromkeys(req.materials))), req.class_id, teacher_id),
            )
        cur.execute("SELECT * FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid",
                    (req.class_id, teacher_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Class not found")
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return _class_settings(row)


@router.post("/{plan_id}/slides")
def make_slides(plan_id: UUID, req: SlidesRequest, teacher_id: str = Depends(require_teacher)):
    """Slides for one finished sheet of an approved week (Phase 84), made the way Create
    makes them: a deck stored as the sheet's next version, the sheet kept. One model call."""
    from src.lms_agents.tools.create_orchestrator import CreateError, _load_assignment_row
    from src.lms_agents.tools.deck_generator import DeckFailed, DeckUnavailable, make_deck
    _plan_for_teacher(str(plan_id), teacher_id)
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            source = _load_assignment_row(cur, teacher_id, str(req.assignment_id))
        except CreateError:
            source = None
        cur.close()
    finally:
        conn.close()
    if not source or str(source.get("plan_id") or "") != str(plan_id):
        return JSONResponse({"error": "That sheet is not in this week."}, status_code=404)
    try:
        result = make_deck(source, teacher_id)
    except (DeckUnavailable, DeckFailed, ValueError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    if not result.get("applied"):
        return JSONResponse({"error": result.get("note") or "Lulia could not make slides for that sheet."}, status_code=409)
    return {"deck_id": result["assignment_id"], "source_id": str(req.assignment_id),
            "summary": result.get("summary"), "slide_count": result.get("slide_count")}


def _week_file(plan_id: str, teacher_id: str, what: str) -> Response:
    """The week as an Excel or Word file (Phase 90): the same files Save to Google converts."""
    from urllib.parse import quote

    from src.lms_agents.tools import week_exports
    try:
        view = week_exports.load_week(plan_id, teacher_id)
    except week_exports.WeekNotFound:
        raise HTTPException(status_code=404, detail="Plan not found") from None
    if what == "xlsx":
        data, mime, name = week_exports.week_xlsx(view), week_exports.XLSX_MIME, week_exports.file_name(view, "week")
    else:
        try:
            data = week_exports.week_docx(view)
        except week_exports.DiagramUnavailable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        mime, name = week_exports.DOCX_MIME, week_exports.file_name(view, "lesson plans")
    name = f"{name}.{what}"
    plain = name.encode("ascii", "ignore").decode() or f"week.{what}"
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"})


@router.get("/{plan_id}/week.xlsx")
def week_excel(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """One row a day, then each lesson's steps and the standards the week covers."""
    return _week_file(str(plan_id), teacher_id, "xlsx")


@router.get("/{plan_id}/week.docx")
def week_word(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The week's lesson plans, one day after another."""
    return _week_file(str(plan_id), teacher_id, "docx")


@router.get("/practice-sites")
def get_practice_sites(class_id: UUID | None = Query(None), teacher_id: str = Depends(require_teacher)):
    """The practice sites the teacher added, the sites they can add, and, for a class,
    the skills they saved from their own IXL or Quill exports (Phase 82). No model call."""
    if class_id:
        _class_for_teacher(str(class_id), teacher_id)
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        sites = practice_sites.load_sites(cur, teacher_id)
        try:
            saved = practice_sites.saved_targets(cur, teacher_id, str(class_id)) if class_id else []
        except Exception:   # saved targets are a convenience; their absence never blocks planning
            conn.rollback()
            saved = []
        cur.close()
    finally:
        conn.close()
    return {"sites": sites, "catalog": list(practice_sites.CATALOG), "saved": saved}


@router.put("/practice-sites")
def put_practice_sites(req: PracticeSitesRequest, teacher_id: str = Depends(require_teacher)):
    """Replace the teacher's list of practice sites."""
    from src.lms_agents.tools.roster_privacy import load_roster
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            sites = practice_sites.clean_sites([site.model_dump() for site in req.sites], load_roster(cur, teacher_id))
        except practice_sites.PracticeProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        practice_sites.save_sites(cur, teacher_id, sites)
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return {"sites": sites}


def _clean_practice(teacher_id: str, lines: list[PracticeLine], days: list[str]) -> list[dict]:
    from src.lms_agents.tools.roster_privacy import load_roster
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        sites, roster = practice_sites.load_sites(cur, teacher_id), load_roster(cur, teacher_id)
        cur.close()
    finally:
        conn.close()
    return practice_sites.clean_lines([line.model_dump() for line in lines], sites, days, roster)


# Plain `def` on the routes that call a model: FastAPI runs them on a worker thread. A preview
# takes over a minute, and on the event loop it stopped the server answering health checks.
@router.post("/preview")
def preview_next_week(
    req: NextWeekPreviewRequest,
    teacher_id: str = Depends(require_teacher),
):
    cls = _class_for_teacher(req.class_id, teacher_id)
    week_start = None
    if req.week_start:
        try:
            week_start = date.fromisoformat(req.week_start)
        except ValueError:
            return JSONResponse({"error": "Invalid week_start date"}, status_code=400)

    if req.expected_dates is not None and (week_start is None or week_start.weekday() != 0):
        return JSONResponse({"error": "Choose the week containing the confirmed teaching days."}, status_code=400)
    starts = None
    if req.replace_from is not None:
        if week_start is None or not 0 <= (req.replace_from - week_start).days <= 4:
            return JSONResponse({"error": "Choose a day of the week you want to start over."}, status_code=400)
        starts = req.replace_from
    nothing_left = JSONResponse({"error": "Nothing is planned from that day on. Choose an earlier day, "
                                          "or add a lesson to one of the days left."}, status_code=400)

    focus = None
    selected_days = DAY_IDS[: req.days]
    if req.package_request:
        try:
            selected_days = req.package_request.schedule(req, week_start)
            conn = get_connection()
            try:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    check_available(cur, teacher_id, req.class_id, req.expected_dates[0])
            finally:
                conn.close()
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
    if starts:
        selected_days = [day for index, day in enumerate(selected_days) if week_start + timedelta(days=index) >= starts]
        if not selected_days and req.pacing is None:
            return nothing_left
    if req.pacing is not None:
        if week_start is None or week_start.weekday() != 0:
            return JSONResponse({"error": "Choose the Monday of the week you want to plan."}, status_code=400)
        options = _pacing_options(req.class_id, teacher_id, week_start)
        if options is None:
            return JSONResponse({"error": "This class's pacing map is unavailable. Refresh your choices."}, status_code=409)
        # The days before the first day are sent only to count a lesson's days (Phase 138): their standards are not needed.
        picked = {str(day.lesson_id) for day in req.pacing.days if starts is None or day.date >= starts}
        if any(lesson["id"] in picked and lesson_standards.needs_match(lesson) for lesson in options["lessons"]):
            # The page asks when it opens; this catches a week built before that answer came back.
            lesson_standards.match_lessons(req.class_id, teacher_id, sorted(picked))
            options = _pacing_options(req.class_id, teacher_id, week_start) or options
        try:
            refs = pacing_week.resolve_pacing(options, req.pacing.revision, [
                {"date": day.date.isoformat(), "lesson_id": str(day.lesson_id)} for day in req.pacing.days
            ])
        except pacing_week.PacingConflict as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if starts:
            # Every chosen day is resolved first, so a lesson's "Day 2 of 2" stays day 2 when day 1 is kept.
            refs = {day: ref for day, ref in refs.items() if date.fromisoformat(ref["date"]) >= starts}
            if not refs:
                return nothing_left
        if going_on := [ref["lesson_id"] for ref in refs.values() if int(ref.get("period_number") or 1) > 1]:
            # A lesson that began in a week already built keeps that week's worksheet (Phase 145).
            from src.lms_agents.tools.class_pacing import _cursor
            with _cursor() as cur:
                had = plan_ahead.sheets_made_before(cur, teacher_id, req.class_id, week_start, going_on)
            for ref in refs.values():
                if ref["lesson_id"] in had:
                    ref["sheet_made"] = True
        codes = list(dict.fromkeys(code for ref in refs.values() for code in ref.get("target_standards") or []))
        descriptions = pacing_standard_wordings(req.class_id, teacher_id, codes, any_grade=True) if codes else {}
        for ref in refs.values():
            if ref.get("standards_from") in ("lulia", "unit"):      # a match whose standard is gone never stops the week
                ref["target_standards"] = [code for code in ref["target_standards"] if code in descriptions]
        codes = list(dict.fromkeys(code for ref in refs.values() for code in ref.get("target_standards") or []))
        if set(codes) - descriptions.keys():
            return JSONResponse({"error": "A lesson's standards changed. Check the class pacing map."}, status_code=409)
        own_grade = set(pacing_standard_wordings(req.class_id, teacher_id, codes)) if codes else set()
        for ref in refs.values():
            if borrowed := [code for code in ref.get("target_standards") or [] if code not in own_grade]:
                ref["borrowed_standards"] = borrowed
        focus = {
            "note": clean_note(req.note),
            "standards": [{"code": code, "description": descriptions[code]} for code in codes],
            "pacing_revision": options["revision"],
            "pacing_days": refs,
            "lesson_before": pacing_week.lesson_before(options, refs),
            "last_week": week_recap.for_planner(req.class_id, teacher_id, week_start),
        }
        selected_days = list(refs)
    elif req.unit_id or req.standards or (req.note or "").strip():
        try:
            focus = resolve_focus(req.class_id, req.unit_id, req.standards, req.note)
        except FocusProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    practice = []
    if req.practice:
        try:
            practice = _clean_practice(teacher_id, req.practice, list(selected_days))
        except practice_sites.PracticeProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    try:
        settings = validated_settings(teacher_id, req.class_id, req.assessment_plan) if req.assessment_plan else None
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    if req.collection_additions and req.humanities_selections:
        return JSONResponse({"error": "Choose additional formats on individual days without a source activity."}, status_code=422)
    effective = _class_settings(cls)
    # Create omits grouping when it delegates to the class. An explicit empty
    # list disables grouping for this preview without changing the saved class.
    grouping = req.grouping
    if req.package_request and "grouping" not in req.model_fields_set:
        grouping = effective["grouping"]
    once = {}
    if req.practice_preferences is not None and not req.humanities_selections:
        effective = req.practice_preferences.applied(effective, cls.get("grade_level"), cls.get("subject"))
        once = req.practice_preferences.model_dump(exclude_none=True)
    result = run_planner(
        class_id=req.class_id,
        **({"practice_preferences": once} if once else {}),
        **({"package_request": req.package_request} if req.package_request else {}),
        **({"collection_additions": req.collection_additions} if req.collection_additions else {}),
        **({"assessment_plan": settings} if settings else {}),
        teacher_id=teacher_id,
        duration_type="week",
        selected_days=selected_days,
        week_start_date=week_start,
        design_theme="retro_earth",
        material_types=_safe_include(req.include),
        humanities_selections=[item.model_dump() for item in req.humanities_selections],
        content_source=req.content_source,
        custom_prompt=req.custom_prompt,
        standards_input=req.standards_input,
        period_length_minutes=req.period_length_minutes or cls.get("period_length_minutes"),
        focus=focus,
        practice=practice,
        grouping=list(dict.fromkeys(grouping)),
        materials_by_lesson=True,
        print_look=req.print_look or _class_settings(cls)["print_look"],
        question_counts=effective["question_counts"],
        level=effective["level"],
        expected_dates=req.expected_dates,
    )
    if result.get("error"):
        conflict = result.get("pacing_conflict") or result.get("schedule_conflict")
        return JSONResponse(result, status_code=409 if conflict else 400)
    result = dict(result)
    if isinstance(result.get("daily_plans"), list):
        result["daily_plans"] = rectangle_plate.preview_days(
            result["daily_plans"], result.get("subject") or cls.get("subject"))
    if starts and result.get("plan_id") and req.expected_dates is None:
        _mark_replace_from(str(result["plan_id"]), teacher_id, starts)
        result["replace_from"] = starts.isoformat()
    result["product_flow"] = "next_week_pack"
    result["launch_defaults"] = {
        "video_excluded": True,
        "material_strategy": "fresh" if req.pacing is not None else "hybrid_library_first",
    }
    return result


def _mark_replace_from(plan_id: str, teacher_id: str, starts: date) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE lesson_plans SET plan_data = plan_data || %s WHERE plan_id = %s::uuid AND teacher_id = %s::uuid",
                    (Json({"replace_from": starts.isoformat()}), plan_id, teacher_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()


@router.get("/built-week")
def get_built_week(class_id: UUID, week_start: date, teacher_id: str = Depends(require_teacher)):
    """What is already built for a class's week, day by day: the sheets that starting over would
    remove and the ones it would keep because the teacher used them (Phase 111)."""
    _class_for_teacher(str(class_id), teacher_id)
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        week = week_replace.built_week(cur, teacher_id, str(class_id), week_start)
        cur.close()
    finally:
        conn.close()
    return week_replace.shown(week)


@router.post("/keep-built")
def keep_built_week(req: KeepBuiltRequest, teacher_id: str = Depends(require_teacher)):
    """Go back to the week already built: drop the previews nobody approved."""
    _class_for_teacher(str(req.class_id), teacher_id)
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        dropped = week_replace.drop_previews(cur, teacher_id, str(req.class_id), req.week_start)
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return {"dropped": dropped}


def reopened_preview(row: dict) -> dict:
    """A stored week shaped as the preview the page showed when it was built (Phase 105), with
    its conversation and whether a change can be undone; the stored undo copy stays on the server."""
    data = dict(row.get("plan_data") or {})
    if row["status"] == "suggested":
        data = week_materials.preview_without_retired_orders(data)
    undo = data.pop("undo", None)
    data.pop("pack_changes", None)
    if isinstance(data.get("daily_plans"), list):
        data["daily_plans"] = rectangle_plate.preview_days(data["daily_plans"], data.get("subject"))
    week = row.get("week_start_date")
    return {
        **data,
        "plan_id": str(row["plan_id"]),
        "status": row["status"],
        "duration_type": row.get("duration_type"),
        "week_start_date": week.isoformat() if hasattr(week, "isoformat") else week,
        "class_id": str(row["class_id"]),
        "chat": data.get("chat") or [],
        "can_undo": bool(undo),
        **({"before_recap": True} if row.get("before_recap") else {}),      # the lessons moved after this was built
    }


@router.get("/latest")
async def latest_next_week(
    class_id: UUID,
    week_start: date | None = None,
    from_week: date | None = None,
    teacher_id: str = Depends(require_teacher),
    plan_id: UUID | None = None,
):
    """The teacher's newest week for a class, so leaving Next Week and coming back shows it
    again (Phase 105): ``week_start`` for one week, else the newest from ``from_week`` on.
    A suggested week comes back as its preview; an approved one with its pack. A week that was
    started over, or a preview the teacher turned down, is gone (Phase 111)."""
    if week_start is None and from_week is None and plan_id is None:
        raise HTTPException(status_code=400, detail="Say which week.")
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT plan_id, class_id, status, duration_type, week_start_date, plan_data,
                      status = 'suggested' AND EXISTS (
                          SELECT 1 FROM class_week_recaps r WHERE r.class_id = lesson_plans.class_id
                             AND r.week_start < lesson_plans.week_start_date
                             AND r.moved_at::timestamp > lesson_plans.created_at) AS before_recap
                 FROM lesson_plans
                WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND duration_type = 'week'
                  AND week_start_date IS NOT NULL AND status <> 'discarded'
                  AND (%s::date IS NULL OR week_start_date = %s::date)
                  AND (%s::date IS NULL OR week_start_date >= %s::date)
                  AND (%s::uuid IS NULL OR plan_id = %s::uuid)
                ORDER BY created_at DESC
                LIMIT 1""",
            (teacher_id, str(class_id), week_start, week_start, from_week, from_week,
             str(plan_id) if plan_id else None, str(plan_id) if plan_id else None),
        )
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        return {"plan": None, "pack": None}
    pack = None
    if row["status"] != "suggested":
        pack = await get_next_week(UUID(str(row["plan_id"])), teacher_id=teacher_id)
    return {"plan": reopened_preview(dict(row)), "pack": pack}


@router.get("/{plan_id}")
async def get_next_week(
    plan_id: UUID,
    teacher_id: str = Depends(require_teacher),
):
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    if plan.get("status") == "generating":
        try:
            progress = count_plan_terminal(str(plan_id))
            if progress.get("total", 0) and progress.get("done", 0) >= progress.get("total", 0):
                finalize_plan(str(plan_id))
            plan = _plan_for_teacher(str(plan_id), teacher_id)
        except Exception:
            # Polling should stay read-only from the user's point of view even if
            # a background refresh misses; Inngest will retry the same refresh.
            pass
    pdata = plan.get("plan_data") or {}
    if plan["status"] == "suggested":
        pdata = week_materials.preview_without_retired_orders(pdata)
    changes = pack_changes.shown(pdata)
    pdata.pop("pack_changes", None)         # the copies Undo goes back to stay on the server
    assignments = _merge_progress_metadata(pdata)
    _attach_versions(assignments, plan, teacher_id)
    refresh_assessment_status(assignments, teacher_id, plan["class_id"])
    pack_changes.refresh_package_review(assignments, plan, teacher_id)
    for item in assignments:
        aid = item.get("assignment_id")
        # count_plan_terminal already writes the quality summary into progress;
        # only hit content_quality_scores for entries that don't carry one yet,
        # or carry a repeat found before a sheet's own versions were left out.
        if (aid and (not item.get("quality") or needs_rescore(item["quality"]))
                and item.get("template") not in ("teacher_guide", "slide_deck", "key_terms")):
            item["quality"] = current_quality(str(aid), teacher_id)
    return {
        "plan_id": str(plan["plan_id"]),
        "status": plan["status"],
        "duration_type": plan["duration_type"],
        "week_start_date": plan["week_start_date"],
        "plan_data": pdata,
        "assignments": assignments,
        "pack_chat": changes["chat"],
        "can_undo_pack": changes["can_undo"],
    }


@router.post("/{plan_id}/pack/change")
@limiter.limit("20/minute")
async def change_built_pack(
    request: Request,
    plan_id: UUID,
    req: NextWeekReviseRequest,
    teacher_id: str = Depends(require_teacher),
):
    """The teacher says what to change in a pack that is already built (Phase 118): edit, add, take out or make a
    sheet again, or change the lesson of a day they name (Phase 197; ``changed_days``), whose sheets are then made
    again where the new lesson needs it. The changes run on a worker thread; new sheets are sent to the job runner
    from here."""
    import inngest
    from src.lms_agents.crews.assignment_crew import mark_assignment_failed
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.tools.teacher_guide import event_name
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        result = await asyncio.to_thread(pack_changes.change_pack, str(plan_id), teacher_id, req.message,
                                         pictures=[str(p) for p in req.pictures or []])
    except pack_changes.PackProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    reply = result["reply"]
    for event in result["events"]:
        try:
            await inngest_client.send(inngest.Event(
                name=event_name(event["work_order"]), id=event["id"],
                data={"assignment_id": event["assignment_id"], "work_order": event["work_order"]},
            ))
        except Exception as exc:  # noqa: BLE001 - the rest of the change stands
            mark_assignment_failed(event["assignment_id"], f"could not enqueue: {exc}")
            reply = "Lulia changed the pack but could not start a new sheet. Try that part again."
    return {"reply": reply, "changed": result["changed"], "applied": result["applied"],
            "changed_days": result.get("changed_days") or [],
            "pack": await get_next_week(plan_id, teacher_id=teacher_id)}


@router.post("/{plan_id}/pack/retry/{assignment_id}")
@limiter.limit("10/minute")
async def retry_package_material(request: Request, plan_id: UUID, assignment_id: UUID, class_id: UUID,
                                 teacher_id: str = Depends(require_teacher)):
    """Retry one failed or quality-blocked package material with the approved work order."""
    import inngest
    from src.lms_agents.crews.assignment_crew import mark_assignment_failed
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.tools.teacher_guide import event_name

    try:
        result = await asyncio.to_thread(pack_changes.retry_failed_material, str(plan_id), str(teacher_id),
                                         str(class_id), str(assignment_id))
    except LookupError:
        return JSONResponse({"error": "Plan not found."}, status_code=404)
    except pack_changes.PackProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except DailyCapReached as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)
    event = result.pop("event")
    try:
        await inngest_client.send(inngest.Event(
            name=event_name(event["work_order"]), id=event["id"],
            data={"assignment_id": event["assignment_id"], "work_order": event["work_order"]},
        ))
    except Exception:
        # This ID is already selected. Finalize it as failed so the teacher can retry it again.
        await asyncio.to_thread(mark_assignment_failed, event["assignment_id"], "Could not start this material.")
        result["reply"] = "This material could not start. Try it again. The rest of your pack is unchanged."
        result["applied"] = False
    return {**result, "pack": await get_next_week(plan_id, teacher_id=teacher_id)}


async def _review_pack_diagram(operation, plan_id, teacher_id, arg):
    from src.lms_agents.tools.worksheet_layout import LayoutError
    from src.lms_agents.tools.lesson_downloads import NotFound

    try:
        return await asyncio.to_thread(operation, str(plan_id), teacher_id, arg)
    except NotFound:
        raise HTTPException(status_code=404, detail="Pack not found.") from None
    except LayoutError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError):
        raise HTTPException(status_code=409, detail="Review the current pack and its drawings before editing.") from None


@router.get("/{plan_id}/pack/diagrams")
@limiter.limit("30/minute")
async def built_pack_diagrams(request: Request, plan_id: UUID, class_id: UUID,
                              teacher_id: str = Depends(require_teacher)):
    """Show only the two verified treatments of each eligible, existing drawing."""
    choices = await _review_pack_diagram(pack_figure_edits.choices, plan_id, teacher_id, str(class_id))
    return JSONResponse(choices, headers={"Cache-Control": "private, no-store"})


@router.post("/{plan_id}/pack/diagrams")
@limiter.limit("15/minute")
async def change_pack_diagram(request: Request, response: Response, plan_id: UUID, req: pack_figure_edits.Change,
                              teacher_id: str = Depends(require_teacher)):
    """Reissue the linked materials together, without generating content or publishing."""
    result = await _review_pack_diagram(pack_figure_edits.change, plan_id, teacher_id, req)
    response.headers["Cache-Control"] = "private, no-store"
    return {**result, "pack": await get_next_week(plan_id, teacher_id=teacher_id)}


@router.post("/{plan_id}/pack/undo")
async def undo_built_pack(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """The pack as it was before its last change by message."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        reply = await asyncio.to_thread(pack_changes.undo_pack, str(plan_id), teacher_id)
    except pack_changes.PackProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return {"reply": reply, "pack": await get_next_week(plan_id, teacher_id=teacher_id)}


@router.put("/{plan_id}/days/{day}/outline")
@limiter.limit("30/minute")
def edit_lesson_outline(
    request: Request, plan_id: UUID, day: Literal["mon", "tue", "wed", "thu", "fri"],
    req: LessonOutlineRequest, teacher_id: str = Depends(require_teacher),
):
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    if plan.get("class_id"):
        _class_for_teacher(str(plan["class_id"]), teacher_id)
    try:
        return set_lesson_outline(str(plan_id), teacher_id, day, req)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/{plan_id}/revise")
@limiter.limit("20/minute")
def revise_next_week(
    request: Request,
    plan_id: UUID,
    req: NextWeekReviseRequest,
    teacher_id: str = Depends(require_teacher),
):
    """The teacher says what to change in the preview. Nothing is built until they approve."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        return revise_preview(str(plan_id), teacher_id, req.message, pictures=[str(p) for p in req.pictures or []])
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.put("/{plan_id}/practice")
def update_practice(plan_id: UUID, req: PracticeUpdateRequest, teacher_id: str = Depends(require_teacher)):
    """Replace a week's practice lines without building the preview again (Phase 82).
    No model call: the lines are kept beside the days, which stay as they are."""
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    days = [str(day.get("day") or "").strip().lower()[:3]
            for day in (plan.get("plan_data") or {}).get("daily_plans") or [] if isinstance(day, dict)]
    try:
        practice = _clean_practice(teacher_id, req.practice, [day for day in days if day in practice_sites.WEEKDAYS])
    except practice_sites.PracticeProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """UPDATE lesson_plans SET plan_data = plan_data || jsonb_build_object('practice', %s::jsonb)
                WHERE plan_id = %s::uuid AND teacher_id = %s::uuid""",
            (Json(practice), str(plan_id), teacher_id),
        )
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return {"plan_id": str(plan_id), "practice": practice}


@router.put("/{plan_id}/days/{day}/standards")
def put_day_standards(plan_id: UUID, day: Literal["mon", "tue", "wed", "thu", "fri"], req: DayStandardsRequest,
                      teacher_id: str = Depends(require_teacher)):
    """Change the standards of a day in the preview (Phase 109). No model call: the day's lesson, its materials and the
    class's other weeks take the teacher's choice."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        return _pacing_result(set_day_standards, str(plan_id), teacher_id, day, req.codes)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.put("/{plan_id}/question-counts")
def put_question_counts(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """Put the class's question counts on a preview already built (Phase 109). No model call."""
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    counts = _class_settings(_class_for_teacher(str(plan["class_id"]), teacher_id))["question_counts"]
    try:
        return set_question_counts(str(plan_id), teacher_id, counts)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/{plan_id}/undo")
def undo_next_week(plan_id: UUID, teacher_id: str = Depends(require_teacher)):
    """Puts the preview back as it was before the last change."""
    _plan_for_teacher(str(plan_id), teacher_id)
    try:
        return undo_preview(str(plan_id), teacher_id)
    except PlanProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.get("/{plan_id}/shared-diagrams")
def preview_shared_diagrams(plan_id: UUID, class_id: UUID, revision: int = Query(ge=0),
                            teacher_id: str = Depends(require_teacher)):
    """Read the exact preview under review. The selection is saved only by approval."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT p.status, p.approved_at, p.plan_data, c.subject, c.grade_level,
                                  EXISTS(SELECT 1 FROM assignments a WHERE a.plan_id=p.plan_id)
                           FROM lesson_plans p JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                           WHERE p.plan_id=%s AND p.teacher_id=%s AND p.class_id=%s AND c.archived_at IS NULL""",
                        (str(plan_id), teacher_id, str(class_id)))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Preview not found.")
    data = row[2] or {}
    if (row[0] != "suggested" or row[1] or row[5] or data.get("figures")
            or int(data.get("revision") or 0) != revision or data.get("subject") != row[3]
            or str(data.get("grade_level")) != str(row[4])):
        raise HTTPException(status_code=409, detail="Reload the current class preview to choose diagrams.")
    try:
        return JSONResponse(week_diagrams.options(data), headers={"Cache-Control": "private, no-store"})
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/{plan_id}/approve")
async def approve_next_week(
    plan_id: UUID,
    req: NextWeekApproveRequest = NextWeekApproveRequest(),
    teacher_id: str = Depends(require_teacher),
):
    plan = _plan_for_teacher(str(plan_id), teacher_id)
    if plan.get("status") == "discarded":
        return JSONResponse({"error": "This week was replaced. Reload the page to see the new one."}, status_code=409)
    week_start, class_id = plan.get("week_start_date"), plan.get("class_id")
    replaced = None
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # A preview made before the teacher kept some of its days for their own plans (Phase 169) is built again first.
        from src.lms_agents.tools import own_days
        if week_start and class_id and (mine := own_days.planned_on(cur, str(class_id), week_start,
                                                                    plan.get("plan_data") or {})):
            them = "it" if len(mine) == 1 else "them"
            return JSONResponse({"error": f"{own_days.names(mine)} {'is' if len(mine) == 1 else 'are'} yours now. "
                                          f"Build the preview again so Lulia plans round {them}."}, status_code=409)
        # A Reader preview can never authorize a week replacement, even from an old tab.
        if (week_start and class_id and plan.get("duration_type") == "week"
                and not (plan.get("plan_data") or {}).get("reader_lesson_date")
                and not ((plan.get("plan_data") or {}).get("day_shape") or {}).get("package_request")):
            starts = week_replace.first_day(plan.get("plan_data") or {}, week_start)
            week = week_replace.built_week(cur, teacher_id, str(class_id), week_start, str(plan_id))
            if week_replace.replaces(week, starts):
                if not req.replace_built:
                    return JSONResponse({"error": "You already built this week. Reload the page, then start the week "
                                                  "over to replace it."}, status_code=409)
                replaced = week_replace.replace_week(cur, teacher_id, str(class_id), week_start, starts, str(plan_id))
        # Same state change + enqueue as PUT /plans/{id}/approve, one implementation. The old week
        # leaves only once the new one is on its way: an error here puts it back untouched.
        options = ({"illustrated_worksheet_days": list(dict.fromkeys(req.illustrated_worksheet_days))}
                   if req.illustrated_worksheet_days is not None else {})
        if req.revision is not None:
            options["expected_revision"] = req.revision
        if req.collection_versions is not None:
            options["collection_versions"] = [r.model_dump() for r in req.collection_versions]
        if req.shared_diagrams is not None:
            options["shared_diagrams"] = req.shared_diagrams
        if req.print_look is not None:
            options["print_look"] = req.print_look
        await start_plan_generation(str(plan_id), req.sync_to_classroom, teacher_id=teacher_id, **options)
        conn.commit()
    except humanities_sources.SourceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except HTTPException:
        raise
    except week_replace.WeekBusy as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except DailyCapReached as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not enqueue generation: {e}")
    finally:
        conn.rollback()
        conn.close()

    return {"plan_id": str(plan_id), "status": "generating", **({"replaced": replaced} if replaced else {})}
