"""Assignment routes — generate and retrieve."""
import asyncio
import logging
import os
import re
from contextlib import closing
from datetime import date
from typing import Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.student_support import StudentSupport
from psycopg2.extras import RealDictCursor, Json
from pydantic import BaseModel, Field

from src.lms_agents.crews.assignment_crew import (
    run_assignment_crew,
    create_pending_assignment,
    mark_assignment_failed,
)
from src.lms_agents.config.feature_flags import full_product_enabled
from src.lms_agents.tools import community, sheet_level
from src.lms_agents.tools import assessment_flow
from src.lms_agents.tools.assessment_plan import AssessmentPlanRequest
from src.lms_agents.tools.trust import assessment_hold
from src.lms_agents.tools import private_files
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403

log = logging.getLogger(__name__)
router = APIRouter(prefix="/assignments", tags=["Assignments"])


@router.get("/files/{token}")
def read_private_file(request: Request, token: str, teacher_id: str = Depends(require_teacher)):
    return private_files.download(request, token, teacher_id)


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _assert_class_owner(class_id: Optional[str], teacher_id: str) -> None:
    """A sheet can only be filed under the caller's own class."""
    if not class_id:
        return
    try:
        UUID(str(class_id))
    except ValueError:
        raise HTTPException(status_code=422, detail="That is not a class.")
    conn = _pool_get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s::uuid", (str(class_id),))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row[0])


class WorkOrder(BaseModel):
    work_order_id: str = "WO-001"
    class_id: Optional[str] = None
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    output_template_id: str = "worksheet"
    output_format: str = "html"
    design_theme: str = "modern_clean"
    standards_ids: list[str] = []
    subject: str = "Mathematics"
    grade_level: str = "4"
    student_support: Optional[StudentSupport] = None
    question_count: int = 10
    assessment_plan: AssessmentPlanRequest | None = None
    difficulty_distribution: dict = {"easy": 3, "medium": 4, "hard": 3}
    has_kb_coverage: bool = False
    accommodation_versions: list[str] = []
    # The teacher's own words. The crew generates about THIS and matches
    # standards to it when none are selected. Print & Go used to send
    # `topic_hint`, which Pydantic silently dropped (chat-first Phase 0 fix).
    topic: Optional[str] = None
    original_prompt: Optional[str] = None
    topic_hint: Optional[str] = None


def normalize_topic(payload: dict) -> dict:
    """Fold the legacy `topic_hint` into `topic` / `original_prompt` in place."""
    topic = (payload.get("topic") or payload.get("topic_hint") or "").strip() or None
    payload["topic"] = topic
    payload["original_prompt"] = (payload.get("original_prompt") or "").strip() or topic
    payload.pop("topic_hint", None)
    return payload


REVISION_ACTIONS = {
    "regenerate": "Create a fresh version for the same standards and topic. Do not reuse the same question wording or examples.",
    "make_easier": "Make the artifact easier while preserving the same standards. Use simpler language, more scaffolding, easier numbers or examples, and more worked support.",
    "make_shorter": "Make the artifact shorter while preserving the key standard coverage. Keep only the highest-value questions and keep the answer key complete.",
    "add_visuals": "Add structured visual objects where they help students reason. Prefer diagrams, fraction bars, number lines, arrays, tables, or labeled diagrams as appropriate.",
    "add_word_bank": "Add a clear student-facing word bank or vocabulary support. Use the provided terms in the questions where helpful.",
    "add_ell_support": "Add ELL beginner support: simpler directions, vocabulary glossary, sentence frames, visual support, and fewer idioms.",
}


def build_revision_work_order(source: dict, action: str, notes: str | None = None) -> dict:
    """Build a replacement work order from an existing assignment row."""
    if action not in REVISION_ACTIONS:
        raise ValueError("Invalid revision action")

    if source.get("output_template_id") == "quiz_test":
        from src.lms_agents.tools.quiz_key import corrected_copy
        source = corrected_copy(source)
    questions = source.get("questions") or []
    question_count = len(questions) if isinstance(questions, list) and questions else 10
    if action == "make_shorter":
        question_count = max(3, round(question_count * 0.6))

    level = sheet_level.clean(source["work_order"].get("level")) if isinstance(source.get("work_order"), dict) else None
    difficulty = sheet_level.split(level, 10)
    if action in {"make_easier", "add_ell_support"}:
        difficulty = {"easy": 6, "medium": 3, "hard": 1}

    order = source.get("work_order") or {}
    reader = order.get("reader_source") if isinstance(order, dict) else None
    material = order.get("browser_material") if isinstance(order, dict) else None
    video = (material or {}).get("video") or {}
    if video.get("create_video"):
        from src.lms_agents.tools.browser_video import class_grade, VideoGradeUnavailable
        try:
            same_grade = class_grade(source.get("class_grade")) == video.get("grade_level")
        except VideoGradeUnavailable:
            same_grade = False
        if (not same_grade or source.get("output_template_id") not in ("worksheet", "quiz_test")
                or not (material.get("reference") or {}).get("sources")):
            raise ValueError("Please reopen the video in Reader to check it for this class.")
    revised = {
        "work_order_id": f"REV-{str(source['assignment_id'])[:8]}-{action}-{str(uuid4())[:8]}",
        "class_id": str(source["class_id"]) if source.get("class_id") else None,
        "teacher_id": str(source["teacher_id"]),
        "plan_id": str(source["plan_id"]) if source.get("plan_id") else None,
        "source_assignment_id": str(source["assignment_id"]),
        "output_template_id": source.get("output_template_id") or "worksheet",
        "output_format": source.get("output_format") or "html",
        "design_theme": source.get("design_theme") or "retro_earth",
        "standards_ids": source.get("standards_ids") or [],
        "subject": source.get("class_subject") or source.get("subject") or order.get("subject") or "Mathematics",
        "grade_level": source.get("class_grade") or source.get("grade_level") or order.get("grade_level") or "4",
        "question_count": question_count,
        "difficulty_distribution": difficulty,
        "has_kb_coverage": not (reader or video.get("create_video")),
        "topic": (
            (source.get("work_order") or {}).get("topic")
            if isinstance(source.get("work_order"), dict) else None
        ) or source.get("title") or "",
        **({"delivery": source["work_order"]["delivery"]}
           if isinstance(source.get("work_order"), dict) and source["work_order"].get("delivery") else {}),
        # A sheet made again keeps its job, and stays Lulia's own (Phase 127); slides from a topic stay slides (Phase 130).
        # The class's level and the textbook lesson it is for stay too (Phase 132).
        **{key: source["work_order"][key] for key in ("sheet_job", "own_of_textbook", "deck_from", "slide_count", "count_asked", "student_support",
                                                      "no_standards", "art_subject", "slide_image_style", "google_quiz", "level", "textbook_lesson",
                                                      "catalog_standards", "standards_origin", "course_name", "class_name", "period",
                                                      "lesson_collection", "collection_item", "package_mode", "unit_sequence",
                                                      "instructional_supports", "figures",
                                                      "day_story", "illustrate_worksheet", "picture_notes",
                                                      "humanities_activity", "humanities_sources", "source_set_id", "humanities_map_id")
           if isinstance(source.get("work_order"), dict) and source["work_order"].get(key)},
        **({"subject": "General", "standards_origin": "matched"}
           if isinstance(source.get("work_order"), dict) and source["work_order"].get("no_standards") else {}),
        **({"reader_source": reader, "subject": order.get("subject") or "General"} if reader else {}),
        **({"browser_material": material, "subject": order.get("subject") or "General",
            "grade_level": video["grade_level"]} if video.get("create_video") else {}),
        "revision_action": action,
        "revision_notes": notes or "",
        "revision_instructions": REVISION_ACTIONS[action],
        "source_assignment_content": {
            "title": source.get("title"),
            "questions": questions[:20] if isinstance(questions, list) else [],
            "answer_key": source.get("answer_key") or {},
        },
    }

    if source.get("plan_id") and order.get("week_versions") and order.get("accommodation_versions"):
        revised.update(week_versions=True, accommodation_versions=list(order["accommodation_versions"]))
    if assessment_flow.ordinary(revised) and order.get("assessment_plan"):
        assessment_flow.revision(revised, order["assessment_plan"], action)
        if action == "regenerate":
            # The new form needs the old prompts for exclusion, never the old answers as a starting key.
            revised["source_assignment_content"] = {"questions": [
                {k: q[k] for k in ("question_number", "question_text", "question_type", "skill", "reasoning", "points")
                 if k in q} for q in questions[:50] if isinstance(q, dict)]}
    return revised


@router.post("/generate")
# Each full generate call fans out 5 agent turns across Claude/Gemini/Bedrock,
# so a single abusive client could rack up serious LLM cost. Cap per-IP. A
# real teacher hitting 30/min is already implausible; this is an anti-abuse
# gate, not a product constraint.
@limiter.limit("30/minute")
async def generate_assignment(
    request: Request,
    work_order: WorkOrder,
    sync: bool = False,
    teacher_id: str = Depends(require_teacher),
):
    """
    Generate an assignment via the 6-agent crew (Curriculum → Pedagogy → Content
    → Rubric → QA → Format).

    ASYNC by default: the crew can take 2–5 min (and with Gemini rendering can
    exceed the platform's ~240s request timeout), so we create a 'generating'
    row, run the crew on a background thread, and return ``{assignment_id,
    status:'generating'}`` immediately. The client polls ``GET /assignments/{id}``
    until ``status`` is 'complete' (or 'failed').

    Pass ``?sync=true`` to block and return the full result inline — used by
    scripts and internal callers that consume the result directly.
    """
    payload = work_order.model_dump()
    payload["teacher_id"] = teacher_id
    _assert_class_owner(payload.get("class_id"), teacher_id)
    normalize_topic(payload)
    payload.pop("assessment_plan", None)
    if work_order.assessment_plan and not assessment_flow.ordinary(payload):
        raise HTTPException(422, "Choose Quiz or Test to use these assessment settings.")
    if assessment_flow.ordinary(payload):
        try:
            if work_order.assessment_plan:
                payload["assessment_plan"] = assessment_flow.validated_settings(
                    teacher_id, payload.get("class_id"), work_order.assessment_plan)
            payload["assessment_count_explicit"] = "question_count" in work_order.model_fields_set
            assessment_flow.settle(payload)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    from src.lms_agents.tools.credit_manager import InsufficientCredits
    from src.lms_agents.tools.launch_limits import DailyCapReached
    try:
        if sync:
            return run_assignment_crew(payload)
        assignment_id = await enqueue_generation(payload)
    except InsufficientCredits as exc:
        return JSONResponse({"error": str(exc), "cost": exc.cost, "balance": exc.balance, "needed": exc.cost}, status_code=402)
    except DailyCapReached as exc:
        return JSONResponse({"error": str(exc), "cap": exc.cap, "used": exc.used}, status_code=429)
    return {"assignment_id": assignment_id, "status": "generating"}


async def enqueue_generation(payload: dict) -> str:
    """Create the 'generating' row and hand it to the DURABLE Inngest function
    (assignment/generation.requested). It runs each phase as its own step
    (<240s) and resumes across restarts, so a deploy/crash mid-generation no
    longer loses the work. If the event can't be enqueued, the row is failed
    now so the client's poll terminates cleanly. Shared by POST /generate and
    the Create page's "make" turn. Raises launch_limits.DailyCapReached when
    the free-launch cap on fresh drafts is used up (chat-first plan, decision 4)."""
    from src.lms_agents.tools.credit_manager import check_generation_funds
    from src.lms_agents.tools.humanities_sources import preflight, SourceError
    if errors := preflight(payload):
        raise SourceError(" ".join(errors))
    check_generation_funds(payload)
    # A draft Lulia prepares has its own weekly cap and never uses up the teacher's day.
    if payload.get("teacher_id") and not payload.get("prepared"):
        from src.lms_agents.tools.launch_limits import check_fresh_cap
        check_fresh_cap(str(payload["teacher_id"]))
    # A sheet made for a day's lesson (Create's Today card, Phase 140) is on that day from the start.
    assignment_id = create_pending_assignment(payload, assigned_date=payload.get("_assigned_date"))
    try:
        await dispatch_generation(assignment_id, payload)
    except Exception as e:
        if payload.get("browser_material") is not None and not (
                payload["browser_material"].get("video") or {}).get("create_video"):
            # Its authenticated executor can resend the same event for this existing row.
            raise
        if (payload.get("browser_material") or {}).get("video"):
            kind = "quiz" if payload.get("output_template_id") == "quiz_test" else "worksheet"
            mark_assignment_failed(assignment_id, f"I couldn’t start this video {kind}, so please try again.")
            raise
        log.error(f"[Assignments] Failed to enqueue generation for {assignment_id}: {e}")
        mark_assignment_failed(assignment_id, f"could not enqueue generation: {e}")
    return assignment_id


async def dispatch_generation(assignment_id: str, payload: dict):
    import inngest
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.tools.teacher_guide import event_name
    prefix = "browser-material" if "browser_material" in payload else "material"
    await inngest_client.send(inngest.Event(
        name=event_name(payload),
        data={"assignment_id": assignment_id, "work_order": payload, "skip_format": False},
        id=f"{prefix}-{assignment_id}",
    ))


def _google_export_url(url: str) -> Optional[str]:
    """Best-effort PDF-export URL for a Google Docs/Slides/Sheets link. Works when
    the doc is link-viewable/published; otherwise the teacher exports to PDF and
    uploads the file directly."""
    if not url:
        return None
    m = re.search(r"/document/d/([\w-]+)", url)
    if m:
        return f"https://docs.google.com/document/d/{m.group(1)}/export?format=pdf"
    m = re.search(r"/presentation/d/([\w-]+)", url)
    if m:
        return f"https://docs.google.com/presentation/d/{m.group(1)}/export/pdf"
    m = re.search(r"/spreadsheets/d/([\w-]+)", url)
    if m:
        return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=pdf"
    return None


@router.post("/upload", dependencies=[Depends(private_files.file_session)])
async def upload_resource(
    file: Optional[UploadFile] = File(None),
    google_url: Optional[str] = Form(None),
    title: Optional[str] = Form(None),
    grade_level: Optional[str] = Form(None),
    subject: Optional[str] = Form(None),
    class_id: Optional[str] = Form(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Keep the original private. An uploaded file is not a verified student copy."""
    from src.lms_agents.routers.upload import _extract_text_from_file
    from src.lms_agents.tools import storage

    _assert_class_owner(class_id, teacher_id)
    filename = None
    content = None
    ctype = "application/octet-stream"
    if file is not None:
        filename = file.filename or "upload"
        content = await file.read(25 * 1024 * 1024 + 1)
        ctype = file.content_type or ctype
    elif google_url:
        export = _google_export_url(google_url)
        if not export:
            return JSONResponse(
                {"error": "That doesn't look like a Google Docs/Slides/Sheets link. "
                          "Paste a Google link, or export to PDF and upload the file."},
                status_code=400,
            )
        try:
            import requests
            r = requests.get(export, timeout=30)
            r.raise_for_status()
            content = r.content
            ctype = "application/pdf"
            filename = ((title or "google-file").strip() or "google-file") + ".pdf"
        except Exception as e:
            log.warning(f"[Upload] Google export fetch failed: {e}")
            return JSONResponse(
                {"error": "Couldn't fetch that Google file. Make sure it's viewable by "
                          "'anyone with the link', or export to PDF and upload it."},
                status_code=400,
            )
    else:
        return JSONResponse({"error": "Attach a file or paste a Google Docs/Slides link."}, status_code=400)

    if not content:
        return JSONResponse({"error": "The file was empty."}, status_code=400)
    if len(content) > 25 * 1024 * 1024:
        return JSONResponse({"error": "File too large (max 25 MB)."}, status_code=400)

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    if not re.fullmatch("[a-z0-9]{1,12}", ext):
        ext = "bin"
    if ext == "pdf" and not content.startswith(b"%PDF-"):
        return JSONResponse({"error": "This file is not a PDF."}, status_code=400)
    key = f"private/{teacher_id}/uploads/{uuid4()}.{ext}"
    try:
        storage.put_bytes("lulia-generated", key, content, ctype)
        file_url = private_files.link("lulia-generated", key, download_name=None if ext == "pdf" else filename)
    except Exception as e:
        log.error(f"[Upload] storage failed: {e}")
        return JSONResponse({"error": "Could not store the file. Try again."}, status_code=500)

    extracted = ""
    try:
        extracted = _extract_text_from_file(content, filename) or ""
    except Exception as e:
        log.warning(f"[Upload] text extraction failed: {e}")

    disp_title = (title or filename.rsplit(".", 1)[0]).strip() or "Uploaded resource"

    aid = str(uuid4())
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO assignments
               (assignment_id, class_id, teacher_id, title, output_template_id,
                output_format, standards_ids, questions, status, file_paths,
                visibility, created_at)
           VALUES (%s, %s::uuid, %s::uuid, %s, 'uploaded_resource', 'file',
                   %s, %s, 'complete', %s, 'private', NOW())""",
        (
            aid,
            class_id if class_id else None,
            teacher_id,
            disp_title,
            Json([]),
            Json([]),
            Json({
                "original_file": key,
                "filename": filename,
                "content_type": ctype,
                "extracted_text": extracted[:15000],
            }),
        ),
    )
    conn.commit()
    cur.close()
    return {
        "assignment_id": aid,
        "status": "complete",
        "title": disp_title,
        "extracted_chars": len(extracted),
        "preview_url": file_url,
        "is_upload": True,
    }


@router.get("/community")
async def community_library(
    grade_level: Optional[str] = None,
    subject: Optional[str] = None,
    standard_code: Optional[str] = None,
    output_template_id: Optional[str] = None,
    limit: int = 48,
    offset: int = 0,
    _teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Browse the COMMUNITY library — AI-generated assignments other teachers
    shared public (visibility='public', status complete). Grade/subject come from
    the originating class. Another teacher can preview only the student view."""
    if not full_product_enabled():
        raise HTTPException(404, "Community is unavailable.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    wheres = ["true"]
    params: list = []
    if grade_level:
        wheres.append("grade_level = %s")
        params.append(grade_level)
    if subject:
        wheres.append("LOWER(subject) = LOWER(%s)")
        params.append(subject)
    if output_template_id:
        wheres.append("'worksheet' = %s")
        params.append(output_template_id)
    if standard_code:
        wheres.append("%s = ANY(standard_codes)")
        params.append(standard_code)
    where_sql = " AND ".join(wheres)
    cur.execute(
        f"""SELECT assignment_id, title, 'worksheet' AS output_template_id,
                   use_count, shared_at, grade_level, subject
            FROM community_worksheets
            WHERE {where_sql}
            ORDER BY use_count DESC, shared_at DESC
            LIMIT %s OFFSET %s""",
        [*params, limit, offset],
    )
    items = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"items": items, "count": len(items)}


@router.get("/mine")
async def my_assignments(
    output_template_id: Optional[str] = None,
    status: Optional[str] = None,
    class_id: Optional[UUID] = None,
    limit: int = 100,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List the caller's OWN assignments (powers a 'My Library / My Uploads' view).
    Filter by output_template_id (e.g. 'uploaded_resource') or status. With class_id:
    the finished sheets filed in that class or printed for it, and those in no class
    yet (Phase 129). Declared before /{assignment_id} so the literal 'mine' path wins
    over the UUID route."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    wheres = ["teacher_id = %s::uuid"]
    params: list = [teacher_id]
    if output_template_id:
        wheres.append("output_template_id = %s"); params.append(output_template_id)
    if status:
        wheres.append("status = %s"); params.append(status)
    if class_id:
        coded = "SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = assignments.assignment_id AND sc.class_id"
        wheres.append("status IN ('complete', 'ready')")
        wheres.append(f"(class_id = %s::uuid OR EXISTS ({coded} = %s::uuid) "
                      "OR EXISTS (SELECT 1 FROM assignment_reuses r WHERE r.assignment_id = assignments.assignment_id "
                      "AND r.class_id = %s::uuid) "
                      f"OR (class_id IS NULL AND NOT EXISTS ({coded} IS NOT NULL)))")
        params.extend([str(class_id)] * 3)
    cur.execute(
        f"""SELECT assignment_id, title, output_template_id, status, visibility,
                   class_id, created_at, use_count
            FROM assignments
            WHERE {' AND '.join(wheres)}
            ORDER BY created_at DESC
            LIMIT %s""",
        [*params, min(limit, 500)],
    )
    items = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"items": items, "count": len(items)}


@router.get("/{assignment_id}/generation-status")
def assignment_generation_status(
    assignment_id: UUID,
    class_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Small, owner-scoped progress response for a class worksheet."""
    from src.lms_agents.tools.create_orchestrator import STAGE_LABELS

    with conn.cursor() as cur:
        cur.execute(
            """SELECT status, stage, created_at AT TIME ZONE 'UTC',
                      work_order->'browser_material'->>'selected_at' FROM assignments
               WHERE assignment_id = %s AND teacher_id = %s AND class_id = %s""",
            (str(assignment_id), str(teacher_id), str(class_id)),
        )
        row = cur.fetchone()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    return {"status": row[0], "stage_label": STAGE_LABELS.get(row[1]), "created_at": row[2].isoformat() if row[2] else None,
            **({"generation_started_at": row[3]} if row[3] else {})}


class UseInClassRequest(BaseModel):
    class_id: UUID
    assigned_date: Optional[date] = None


@router.post("/{assignment_id}/use-in-class")
def use_assignment_in_class(assignment_id: UUID, req: UseInClassRequest,
                            teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools.assignment_reuse import use_in_class
    return use_in_class(conn, teacher_id, assignment_id, req.class_id, req.assigned_date)


def _public_edition(conn, assignment_id):
    """Never SELECT another author's assignment when resolving a community item."""
    if full_product_enabled():
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            try:
                return community.read_published(cur, assignment_id)
            except community.NeedsReview:
                pass
    if os.getenv("DB_TENANT_POLICIES") == "1":
        raise HTTPException(404, "Assignment not found")
    raise HTTPException(403, "No shared student copy is available.")


@router.get("/{assignment_id}", dependencies=[Depends(private_files.file_session)])
async def get_assignment(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Only the owner can read private assignment fields and original files."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT assignment_id, class_id, teacher_id, work_order_id, title,
                  output_template_id, output_format, design_theme,
                  standards_ids, questions, answer_key, qa_report,
                  status, file_paths, visibility, use_count, approval_status,
                  approved_at, created_at, plan_id, source_assignment_id,
                  content_json, work_order, pack_id, renderer, version, stage, key_corrections
           FROM assignments
           WHERE assignment_id = %s AND teacher_id = %s""",
        (str(assignment_id), teacher_id),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        safe, _ = _public_edition(conn, assignment_id)
        return {"assignment_id": str(assignment_id), "title": safe["title"],
                "student_html": safe["file_paths"]["student_html"]}
    assert_owner_or_403(teacher_id, row["teacher_id"])
    if (row["work_order"] or {}).get("quarantined"):
        raise HTTPException(409, "This copy is waiting for a privacy review.")
    d = dict(row)
    try:
        community.owner_upload(d, teacher_id)
    except community.NeedsReview:
        raise HTTPException(409, "The original file is awaiting verification.")
    from src.lms_agents.tools.fraction_worksheet import can_refresh
    from src.lms_agents.tools.compact_homework import eligible as compact_eligible
    d["can_compact_homework"] = compact_eligible(d)
    d["can_refresh_fraction_layout"] = can_refresh(d)
    with conn.cursor() as uses:
        uses.execute("SELECT u.class_id::text FROM assignment_class_uses u "
                     "JOIN classes c ON c.class_id = u.class_id "
                     "WHERE u.assignment_id = %s AND c.teacher_id = %s", (str(assignment_id), teacher_id))
        d["used_class_ids"] = [r[0] for r in uses.fetchall()]
    from src.lms_agents.tools.sheet_editor import editor_view
    d["editor"] = editor_view(d)
    if (d["editor"].get("can_edit") and d.get("output_template_id") == "worksheet"
            and not (d.get("file_paths") or {}).get("original_file")):
        from src.lms_agents.tools import worksheet_visuals
        try:
            support = []
            if d.get("plan_id"):
                from src.lms_agents.tools import worksheet_visual_pack
                _, support = await asyncio.to_thread(worksheet_visual_pack.check, conn, d, listing=True)
            options = await asyncio.to_thread(worksheet_visuals.items, d, approved_pack=bool(d.get("plan_id")),
                                              support=support)
            if options and d.get("plan_id"):
                d["editor"]["visual_scope"] = "pack"
                d["editor"]["visual_support_count"] = len(support)
            d["editor"]["visual_items"] = options
        except worksheet_visuals.LayoutError:
            pass  # A fixed worksheet can still be read.
    if ((d.get("work_order") or {}).get("browser_material") or {}).get("video"):
        from src.lms_agents.tools.browser_video import video_answer_sources
        d["video_answer_sources"] = video_answer_sources(d)
        d["generation_started_at"] = d["work_order"]["browser_material"].get("selected_at")
    # Surface the fields the (polling) client expects at the top level, mirroring
    # the old synchronous response shape: rendered HTML lives in file_paths, and
    # qa_score/qa_approved/question_count are derived from the stored columns.
    fp = d.get("file_paths") or {}
    if isinstance(fp, dict):
        from src.lms_agents.tools.assignment_pdf import html_for
        from src.lms_agents.tools.sheet_codes import redraws_grids
        redraw = redraws_grids(conn, str(assignment_id), dict(row))     # the page it prints (Phase 183)
        d["student_html"] = await asyncio.to_thread(html_for, d, "student", redraw_grids=redraw)
        d["answer_key_html"] = await asyncio.to_thread(html_for, d, "teacher", redraw_grids=redraw)
        if fp.get("error"):
            d["error"] = fp["error"]
    from src.lms_agents.tools.quiz_key import corrected_copy
    from src.lms_agents.tools.trust import saved_key_issues, trust_summary
    d = corrected_copy(d)
    if d.get("output_template_id") == "quiz_test":
        from src.lms_agents.tools import moodle_xml, qti, schoology, teams_quiz
        d["qti_pilot"] = qti.enabled(teacher_id)
        d["moodle_pilot"] = moodle_xml.enabled(teacher_id)
        d["schoology_pilot"] = schoology.enabled(teacher_id)
        d["teams_pilot"] = teams_quiz.enabled(teacher_id)
    if (d.get("status") in ("complete", "completed", "ready")
            and d.get("output_template_id") not in {"slide_deck", "teacher_guide", "key_terms", "label_diagram"}
            and isinstance(d.get("content_json"), dict) and d["content_json"].get("questions")):
        from src.lms_agents.tools.google_exports import destination_review
        d["export_review"] = await asyncio.to_thread(
            destination_review, dict(row), qti_pilot=d.get("qti_pilot", False), moodle_pilot=d.get("moodle_pilot", False),
            schoology_pilot=d.get("schoology_pilot", False), teams_pilot=d.get("teams_pilot", False),
        )
    d.pop("key_corrections", None)
    qr = d.get("qa_report") or {}
    if problems := saved_key_issues(d):
        checks = {**(qr.get("checks") or {}), "assessment_key": {"pass": False, "notes": problems[0]}}
        d["qa_report"] = qr = {**qr, "approved": False, "checks": checks}
    d["trust"] = trust_summary(qr, template_id=d.get("output_template_id"), has_content=bool(d.get("content_json")),
                               source=fp.get("source") if isinstance(fp, dict) else None)
    if isinstance(qr, dict):
        d["qa_score"] = qr.get("score", 0)
        d["qa_approved"] = qr.get("approved", False)
    qs = d.get("questions") or []
    d["question_count"] = len(qs) if isinstance(qs, list) else 0
    # Phase 49: a sheet whose diagram is a library drawing can also be labelled
    # online (the Create pane offers "Label it online"); an activity's row
    # carries its page's address in file_paths.activity_url.
    d["label_online"] = False
    cj = d.get("content_json")
    if d.get("output_template_id") != "label_diagram" and isinstance(cj, dict):
        try:
            from src.lms_agents.tools.diagram_activity import sheet_has_drawing
            d["label_online"] = sheet_has_drawing(cj.get("questions"))
        except Exception as exc:  # noqa: BLE001 - an offer, never a failure
            log.warning(f"[Assignments] label_online check failed for {assignment_id}: {exc}")
    return d


@router.get("/{assignment_id}/qti")
def download_qti(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools import qti

    if not qti.enabled(teacher_id):
        raise HTTPException(404, "Export unavailable.")
    return _instructor_download(assignment_id, teacher_id, conn, qti.package, "application/zip", "Lulia-quiz-instructor.zip")


@router.get("/{assignment_id}/moodle")
def download_moodle(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools import moodle_xml

    if not moodle_xml.enabled(teacher_id):
        raise HTTPException(404, "Export unavailable.")
    return _instructor_download(assignment_id, teacher_id, conn, moodle_xml.package, "application/xml",
                                "Lulia-moodle-instructor.xml")


@router.get("/{assignment_id}/schoology")
def download_schoology(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools import schoology

    if not schoology.enabled(teacher_id):
        raise HTTPException(404, "Export unavailable.")
    return _instructor_download(assignment_id, teacher_id, conn, schoology.package, "application/zip",
                                "Lulia-schoology-instructor.imscc")


@router.get("/{assignment_id}/teams")
def download_teams_quiz(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    from src.lms_agents.tools import teams_quiz

    if not teams_quiz.enabled(teacher_id):
        raise HTTPException(404, "Export unavailable.")
    return _instructor_download(assignment_id, teacher_id, conn, teams_quiz.package, "application/zip",
                                "Lulia-teams-instructor.zip")


def _instructor_download(assignment_id, teacher_id, conn, package, mime, filename):
    """Instructor packages contain correct answers. Never use a public or student-facing file URL."""
    from fastapi.responses import Response
    from src.lms_agents.tools.quiz_transfer import QuizUnavailable, release_issue

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """SELECT a.assignment_id, a.version, a.title, a.status, a.output_template_id,
                      a.content_json, a.answer_key, a.work_order, a.qa_report, a.key_corrections
                 FROM assignments a
                WHERE a.assignment_id = %s::uuid AND a.teacher_id = %s::uuid
                  AND (a.class_id IS NULL OR EXISTS (SELECT 1 FROM classes c
                        WHERE c.class_id = a.class_id AND c.teacher_id = a.teacher_id))""",
            (str(assignment_id), str(teacher_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Material not found.")
    try:
        if reason := release_issue(row, assessment_hold):
            raise HTTPException(409, reason)
        data = package(row)
    except QuizUnavailable as exc:
        raise HTTPException(422, str(exc)) from None
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise HTTPException(422, "Check the quiz and key before exporting.") from None
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })


class RevisionRequest(BaseModel):
    action: str
    notes: Optional[str] = None
    replace_in_plan: bool = True


@router.post("/{assignment_id}/revise")
async def revise_assignment(
    assignment_id: UUID,
    req: RevisionRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create a revised replacement artifact using the durable generation flow."""
    action = req.action.strip().lower()
    if action not in REVISION_ACTIONS:
        return JSONResponse({"error": "Invalid revision action"}, status_code=400)

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT a.assignment_id, a.class_id, a.teacher_id, a.plan_id,
                  a.work_order_id, a.title, a.output_template_id, a.output_format,
                  a.design_theme, a.standards_ids, a.questions, a.answer_key,
                  a.status, a.file_paths, a.source_assignment_id, a.work_order, a.content_json, a.key_corrections,
                  c.subject AS class_subject, c.grade_level AS class_grade
           FROM assignments a
           LEFT JOIN classes c ON c.class_id = a.class_id
           WHERE a.assignment_id = %s::uuid""",
        (str(assignment_id),),
    )
    source = cur.fetchone()
    cur.close()
    if not source:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, source["teacher_id"])
    if source["status"] != "complete":
        return JSONResponse({"error": "Only completed assignments can be revised."}, status_code=400)

    from src.lms_agents.tools import key_terms, teacher_guide
    if teacher_guide.is_guide(source):
        notes = (req.notes or "").strip()[:600]
        change = notes or ("" if action == "regenerate" else REVISION_ACTIONS[action])
        try:
            work_order = teacher_guide.again(_sheet_source(conn, assignment_id) or {}, change=change)
        except teacher_guide.GuideProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
    elif key_terms.is_key_terms(source):
        # Key terms (Phase 184): a change writes only what it names; "regenerate" writes the list again for the same plan.
        notes = (req.notes or "").strip()[:600]
        change = notes or ("" if action == "regenerate" else REVISION_ACTIONS[action])
        try:
            work_order = key_terms.again(_sheet_source(conn, assignment_id) or {}, change=change)
        except key_terms.KeyTermsProblem as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
    else:
        try:
            work_order = build_revision_work_order(dict(source), action, req.notes)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
    if ((work_order.get("browser_material") or {}).get("video") or {}).get("create_video"):
        from src.lms_agents.config.feature_flags import create_video_enabled
        from src.lms_agents.tools import create_orchestrator, browser_video
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cls = create_orchestrator.load_class(cur, teacher_id, work_order["class_id"])
            if not cls or not create_video_enabled(teacher_id, cur=cur):
                raise HTTPException(403, "Open an active class with access to video creation.")
            try:
                grade = browser_video.class_grade(cls["grade_level"])
            except browser_video.VideoGradeUnavailable:
                grade = None
            if grade != work_order["grade_level"]:
                raise HTTPException(409, "Review the video for this class grade before continuing.")
    if (work_order.get("assessment_plan") or work_order.get("reader_source") or work_order.get("lesson_collection")
            or work_order.get("collection_item") or (work_order.get("browser_material") or {}).get("video")):
        from src.lms_agents.tools.roster_privacy import load_roster
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            roster = load_roster(cur, teacher_id)
            for name in ("revision_notes", "class_name", "subject", "source_assignment_content"):
                if name in work_order:
                    work_order[name] = roster.hide_all(work_order[name])
    from src.lms_agents.tools.credit_manager import check_generation_funds
    work_order.pop("prepared", None)
    if work_order.get("reader_source"):
        from src.lms_agents.tools import reader_sources
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            reader_sources.check_access(cur, teacher_id, work_order.get("class_id"), str(work_order["grade_level"]))
            reader_sources.check_source(cur, teacher_id, reader_sources.ReaderSource.model_validate(work_order["reader_source"]))
    check_generation_funds(work_order)
    new_assignment_id = create_pending_assignment(work_order)
    plan_replaced = False

    if req.replace_in_plan and source.get("plan_id"):
        from src.lms_agents.crews.planning_crew import replace_plan_progress_assignment
        plan_replaced = replace_plan_progress_assignment(
            str(source["plan_id"]),
            str(source["assignment_id"]),
            new_assignment_id,
            action,
        )

    try:
        import inngest
        from src.lms_agents.inngest.client import inngest_client
        await inngest_client.send(
            inngest.Event(
                name=teacher_guide.event_name(work_order),
                data={"assignment_id": new_assignment_id, "work_order": work_order, "skip_format": False},
                id=f"revision-{assignment_id}-{action}-{new_assignment_id}",
            )
        )
    except Exception as e:
        mark_assignment_failed(new_assignment_id, f"could not enqueue revision: {e}")
        log.error(f"[Assignments] Failed to enqueue revision for {new_assignment_id}: {e}")
        return JSONResponse({"error": "Could not enqueue revision"}, status_code=500)

    return {
        "assignment_id": new_assignment_id,
        "source_assignment_id": str(assignment_id),
        "plan_id": str(source["plan_id"]) if source.get("plan_id") else None,
        "status": "generating",
        "action": action,
        "plan_replaced": plan_replaced,
    }


def _sheet_source(conn, assignment_id) -> dict | None:
    """The row a refine or an edit starts from."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT a.assignment_id, a.class_id, a.teacher_id, a.plan_id, a.work_order_id,
                  a.title, a.output_template_id, a.output_format, a.design_theme,
                  a.standards_ids, a.answer_key, a.qa_report, a.status,
                  a.content_json, a.work_order, a.pack_id, a.version, a.file_paths, a.key_corrections, a.assigned_date,
                  c.subject AS class_subject, c.grade_level AS class_grade
           FROM assignments a
           LEFT JOIN classes c ON c.class_id = a.class_id
           WHERE a.assignment_id = %s::uuid""",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    return dict(row) if row else None


def _take_place_in_plan(source: dict, result: dict, action: str) -> bool:
    """The new version stands where the old one stood in its week's pack."""
    if not (result.get("applied") and source.get("plan_id")):
        return False
    try:
        from src.lms_agents.crews.planning_crew import replace_plan_progress_assignment
        return bool(replace_plan_progress_assignment(
            str(source["plan_id"]), str(source["assignment_id"]), result["assignment_id"], action,
        ))
    except Exception as exc:  # noqa: BLE001 - the new version itself was stored
        log.warning(f"[Assignments] plan replacement after {action} failed: {exc}")
        return False


class EditedEvidenceRef(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    start: int = Field(ge=1, strict=True)
    end: Optional[int] = Field(default=None, ge=1, strict=True)
    quote: Optional[str] = Field(default=None, max_length=4000)


class EditedQuizCriterion(BaseModel):
    criterion: str = Field(min_length=1, max_length=1000)
    points: int = Field(strict=True, ge=1, le=500)


class EditedQuestion(BaseModel):
    from_number: Optional[int] = Field(default=None, alias="from")     # its number on the sheet; None for a new one
    question_text: str = Field(default="", max_length=8000)
    answer: str = Field(default="", max_length=4000)
    choices: Optional[list[str]] = Field(default=None, max_length=40)
    drop_drawing: bool = False
    evidence_refs: Optional[list[EditedEvidenceRef]] = Field(default=None, max_length=30)
    criteria: Optional[list[EditedQuizCriterion]] = Field(default=None, min_length=1, max_length=500)
    criteria_confirmed: bool = False
    skill: Optional[str] = Field(default=None, max_length=180)
    question_type: Optional[str] = Field(default=None, max_length=30)


class EditedCriterion(BaseModel):
    id: str = Field(min_length=1, max_length=50)
    label: str = Field(min_length=1, max_length=120)
    levels: list[str] = Field(min_length=2, max_length=5)


class VisualChange(BaseModel):
    """A server-offered action on one question. Never accept HTML, an asset key, a prompt or drawing data."""
    model_config = {"extra": "forbid"}
    class_id: UUID | None
    thread_id: UUID | None = None
    plan_id: UUID | None = None
    number: int = Field(strict=True, ge=1)
    action: str = Field(pattern=r"^[a-z_]+$", max_length=40)
    confirm_ai: bool = Field(default=False, strict=True)
    review: str | None = Field(default=None, min_length=1, max_length=2048)
    reviewed_profiles: list[str] = Field(default_factory=list, max_length=5)


def _visual_source(conn, teacher_id, assignment_id, req):
    from src.lms_agents.tools import create_orchestrator as orch
    from src.lms_agents.routers.create import _layout_source
    missing = HTTPException(404, "Open this worksheet in its original class.")
    if req.thread_id:
        thread, row = _layout_source(conn, teacher_id, req.thread_id, assignment_id, saving=req.review is not None)
    else:
        thread = None
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if req.review is not None and not req.plan_id:
                cur.execute("SELECT assignment_id FROM assignments WHERE assignment_id=%s AND teacher_id=%s FOR UPDATE",
                            (str(assignment_id), str(teacher_id)))
                if not cur.fetchone():
                    raise missing
            try:
                row = orch._load_assignment_row(cur, str(teacher_id), str(assignment_id))
            except orch.CreateError:
                raise missing from None
            if row.get("class_id") and not orch.load_class(cur, str(teacher_id), str(row["class_id"])):
                raise missing
    if (str(row.get("class_id")) != str(req.class_id) or (row.get("file_paths") or {}).get("original_file")
            or str(row.get("plan_id")) != str(req.plan_id) or (req.plan_id and req.thread_id)):
        raise missing
    return thread, row


@router.post("/{assignment_id}/visuals")
@limiter.limit("20/minute")
def change_visual(request: Request, assignment_id: UUID, req: VisualChange,
                  teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Show only the proposed student page. A save must match its short-lived signed review."""
    from src.lms_agents.tools import worksheet_layout, worksheet_visuals, worksheet_visual_pack
    thread, row = _visual_source(conn, teacher_id, assignment_id, req)
    try:
        revision, support = (worksheet_visual_pack.check(conn, row, saving=req.review is not None)
                             if req.plan_id else (None, []))
        expected = [copy["work_order"]["week_version_profile"] for copy in support] if req.review else []
        if sorted(req.reviewed_profiles) != sorted(expected):
            raise worksheet_layout.LayoutError("Review the class page and every linked support copy before saving.")
        if req.review is None:
            if not req.confirm_ai and worksheet_visuals.uses_ai(row, req.number, req.action):
                raise HTTPException(409, "Confirm the AI image preview in the visual editor first.")
            # No open read transaction during an optional image check.
            conn.rollback()
        editions, token = worksheet_visuals.proposed(row, thread, req.number, req.action, req.review,
                                                     package_revision=revision, support=support)
        main, linked = editions[0], editions[1:]
        if req.review is None:
            return {**main.student_pages(req.action), "review": token,
                    "support_previews": [worksheet_visual_pack.preview(e, req.number, req.action) for e in linked]}
        if req.plan_id:
            return worksheet_visual_pack.save(conn, row, req.number, main.content, main.views, token, linked)
        if not thread:
            with conn.cursor() as cur:
                cur.execute("""SELECT 1 FROM assignments WHERE source_assignment_id=%s AND teacher_id=%s
                               AND work_order->>'visual_review'=%s LIMIT 1""", (str(assignment_id), teacher_id, token))
                if cur.fetchone():
                    raise HTTPException(409, "You already saved this preview. Open the new version.")
        return worksheet_layout.save(conn, thread, row, req.number, main.content, main.views, visual_review=token)
    except worksheet_layout.LayoutError as exc:
        conn.rollback()
        raise HTTPException(409, str(exc)) from None


class EditRequest(BaseModel):
    """The whole sheet as the teacher left it, in order; a question left out is removed."""
    title: Optional[str] = Field(default=None, max_length=1000)
    instructions: Optional[str] = Field(default=None, max_length=4000)
    questions: list[EditedQuestion] = Field(max_length=100)
    rubric_criteria: Optional[list[EditedCriterion]] = Field(default=None, max_length=10)
    lulia_adds: int = Field(default=0, ge=0, le=50)
    # Typed on the student slides preview (Phase 186): words of the slides' own lesson and the word bank, by the
    # preview's keys; ``on_slides`` keeps the lesson and its pictures as they are.
    slide_text: Optional[dict[str, str]] = Field(default=None, max_length=200)
    on_slides: bool = False


@router.post("/{assignment_id}/edit")
@limiter.limit("30/minute")
def edit_assignment_endpoint(
    request: Request,
    assignment_id: UUID,
    req: EditRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Save a teacher's own edit of a sheet as a new version (Phase 112). No model call unless
    they ask Lulia to write more questions. The sheet they had is kept."""
    from src.lms_agents.tools.assignment_refiner import RefineFailed, RefineUnavailable
    from src.lms_agents.tools.sheet_editor import EditProblem, edit_sheet

    source = _sheet_source(conn, assignment_id)
    if not source:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, source["teacher_id"])
    edit = {"title": req.title, "instructions": req.instructions, "lulia_adds": req.lulia_adds,
            "questions": [{**q.model_dump(exclude_none=True), "from": q.from_number} for q in req.questions]}
    if req.rubric_criteria is not None:
        edit["rubric_criteria"] = [row.model_dump() for row in req.rubric_criteria]
    if req.slide_text:
        if any(len(key) > 80 or len(value) > 4000 for key, value in req.slide_text.items()):
            return JSONResponse({"error": "That is too much to type on one slide."}, status_code=400)
        edit["slide_text"] = req.slide_text
    edit["on_slides"] = req.on_slides
    try:
        result = edit_sheet(source, str(teacher_id), edit)
    except RefineUnavailable as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except EditProblem as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except RefineFailed as exc:
        log.error(f"[Assignments] edit failed for {assignment_id}: {exc}")
        return JSONResponse({"error": "Lulia couldn't write the new questions just now. Nothing was saved."}, status_code=502)
    result["plan_replaced"] = _take_place_in_plan(source, result, "edit")
    return result


class RefineRequest(BaseModel):
    message: str = ""
    class_id: Optional[str] = None            # accepted for parity with the chat orchestrator; unused today
    target_template: Optional[str] = None     # worksheet | exit_ticket | quiz_test | task_cards | homework_packet | study_guide
    accommodation_profile: Optional[str] = None  # ell_beginner | iep_reading_reduced | 504_extended_time | gifted_enriched
    question_count: Optional[int] = None
    replace_in_plan: bool = True
    refresh_fraction_layout: bool = False


@router.post("/{assignment_id}/refine")
@limiter.limit("20/minute")
async def refine_assignment_endpoint(
    request: Request,
    assignment_id: UUID,
    req: RefineRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Chat-first Phase 1: patch the stored content JSON per the teacher's message
    and re-render it as a NEW assignment row (same work order, ``version`` + 1,
    ``source_assignment_id`` = this one). Never regenerates. Synchronous: a
    Haiku edit plus the key check takes seconds, a Sonnet escalation under a
    minute. Returns ``applied: false`` with a ``note`` when the deterministic
    checks or the answer-key check could not be satisfied (nothing is stored).
    """
    from src.lms_agents.tools.assignment_refiner import (
        RefineFailed, RefineUnavailable, SWITCHABLE_TEMPLATES, change_look, refine_assignment,
    )
    if req.target_template and req.target_template not in SWITCHABLE_TEMPLATES:
        return JSONResponse(
            {"error": f"target_template must be one of {sorted(SWITCHABLE_TEMPLATES)}"}, status_code=400,
        )
    if not any(((req.message or "").strip(), req.target_template, req.accommodation_profile,
                req.question_count, req.refresh_fraction_layout)):
        return JSONResponse({"error": "Say what to change."}, status_code=400)

    source = _sheet_source(conn, assignment_id)
    if not source:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, source["teacher_id"])

    try:
        if req.refresh_fraction_layout:
            from src.lms_agents.tools.fraction_worksheet import REFRESH_LOOK
            result = await asyncio.to_thread(change_look, dict(source), str(teacher_id), REFRESH_LOOK)
        elif source.get("output_template_id") == "key_terms":       # words, not questions (Phase 184)
            return await _refine_key_terms(dict(source), str(teacher_id), req.message)
        elif source.get("output_template_id") == "slide_deck":      # slides change by message too (Phase 130)
            from src.lms_agents.tools.deck_generator import DeckFailed, DeckUnavailable, change_deck
            try:
                result = await asyncio.to_thread(change_deck, dict(source), str(teacher_id), req.message)
            except DeckUnavailable as exc:
                return JSONResponse({"error": str(exc), "status": source.get("status")}, status_code=409)
            except DeckFailed as exc:
                log.error(f"[Assignments] slides could not be changed for {assignment_id}: {exc}")
                return JSONResponse({"error": "Lulia couldn't make that change just now. Try again."}, status_code=502)
        else:
            result = await asyncio.to_thread(
                refine_assignment, dict(source), str(teacher_id), req.message,
                target_template=req.target_template, profile_id=req.accommodation_profile,
                question_count=req.question_count,
            )
    except RefineUnavailable as exc:
        return JSONResponse({"error": str(exc), "status": source.get("status")}, status_code=409)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except RefineFailed as exc:
        log.error(f"[Assignments] refine failed for {assignment_id}: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=502)

    result["plan_replaced"] = req.replace_in_plan and _take_place_in_plan(source, result, "refine")
    return result


async def _refine_key_terms(source: dict, teacher_id: str, message: str):
    """Key terms changed on their own page (Phase 184): lines in place of the definitions, or the definitions back, are
    a new version at once; anything else is their job, which writes only what the message names."""
    from src.lms_agents.tools import key_terms
    from src.lms_agents.tools.credit_manager import InsufficientCredits, check_generation_funds

    message = (message or "").strip()
    if not message:
        return JSONResponse({"error": "Say what to change on the key terms."}, status_code=400)
    if source.get("status") != "complete":
        return JSONResponse({"error": "Wait until these key terms are finished.", "status": source.get("status")}, status_code=409)
    try:
        if wanted := key_terms.layout_from_text(message):
            result = await asyncio.to_thread(key_terms.change_layout, source, teacher_id, wanted)
            if result.get("applied"):
                result.update(version=int(source.get("version") or 1) + 1, summary=result["note"],
                              source_assignment_id=str(source["assignment_id"]))
            return result
        work_order = key_terms.again(source, change=message[:600])
    except key_terms.KeyTermsProblem as exc:
        return JSONResponse({"error": str(exc), "status": source.get("status")}, status_code=409)
    work_order.pop("prepared", None)
    try:
        check_generation_funds(work_order)
    except InsufficientCredits as exc:
        return JSONResponse({"error": str(exc), "cost": exc.cost, "balance": exc.balance, "needed": exc.cost}, status_code=402)
    new_id = create_pending_assignment(work_order)
    try:
        await dispatch_generation(new_id, work_order)
    except Exception as exc:  # noqa: BLE001
        mark_assignment_failed(new_id, f"could not enqueue key terms change: {exc}")
        log.error(f"[Assignments] key terms change could not start for {source['assignment_id']}: {exc}")
        return JSONResponse({"error": "Lulia couldn't start that change. Try again."}, status_code=502)
    return {"applied": True, "assignment_id": new_id, "source_assignment_id": str(source["assignment_id"]),
            "version": work_order["source_version"], "status": "generating",
            "summary": "Changing the key terms. Every word you did not name stays as it is."}


@router.get("/{assignment_id}/preview", dependencies=[Depends(private_files.file_session)])
async def preview_assignment(
    assignment_id: UUID,
    version: str = "student",
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """The stored HTML of an assignment as a page: `version=student` (owner or
    public) or `version=teacher` / `answer_key` (owner only)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT teacher_id, visibility, status, title, questions, file_paths, output_template_id, design_theme, content_json, work_order,
                  answer_key, key_corrections, version
           FROM assignments WHERE assignment_id = %s AND teacher_id = %s""",
        (str(assignment_id), teacher_id),
    )
    row = cur.fetchone()
    cur.close()
    from src.lms_agents.tools.assignment_pdf import html_for, normalize_variant
    from src.lms_agents.tools.sheet_codes import redraws_grids
    variant = normalize_variant(version)
    if not row:
        safe, _ = _public_edition(conn, assignment_id)
        if variant == "teacher":
            raise HTTPException(403, "You do not have access to this resource.")
        return HTMLResponse(safe["file_paths"]["student_html"])
    try:
        community.owner_upload(row, teacher_id)
    except community.NeedsReview:
        raise HTTPException(403, "No verified copy is available.")
    redraw = redraws_grids(conn, str(assignment_id), dict(row))
    html = await asyncio.to_thread(html_for, dict(row), variant, redraw_grids=redraw)
    if not html.strip():
        return JSONResponse(
            {"error": "This assignment has no rendered copy yet", "status": row.get("status")},
            status_code=404,
        )
    return HTMLResponse(html)


class ReportRequest(BaseModel):
    category: Optional[Literal["source_reference", "export_omission", "key_correction", "layout_correction"]] = None
    message: str
    question_number: Optional[int] = None


@router.post("/{assignment_id}/report")
async def report_problem(
    assignment_id: UUID,
    req: ReportRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Report a problem with a sheet (chat-first Phase 4): files a support ticket
    (category `content`) carrying the sheet's identifiers and records an event.
    Owner only."""
    from uuid import uuid4
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, title, output_template_id, version FROM assignments WHERE assignment_id = %s",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    if str(row["teacher_id"]) != str(teacher_id):
        cur.close()
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    text = (req.message or "").strip()
    if not text:
        cur.close()
        return JSONResponse({"error": "Say what is wrong with the sheet."}, status_code=400)
    ticket_id = str(uuid4())
    where = f" (question {req.question_number})" if req.question_number else ""
    subject = f"Problem with \"{(row.get('title') or 'a sheet')[:80]}\"{where}"
    body = (
        f"{text}\n\n-- assignment {assignment_id} · {row.get('output_template_id')} v{row.get('version') or 1}"
        + (f" · question {req.question_number}" if req.question_number else "")
    )
    cur.execute(
        "INSERT INTO support_tickets (ticket_id, teacher_id, subject, message, category, priority) "
        "VALUES (%s, %s::uuid, %s, %s, 'content', 'medium')",
        (ticket_id, str(teacher_id), subject, body),
    )
    conn.commit()
    cur.close()
    from src.lms_agents.tools.assignment_events import record as record_event
    record_event("report", assignment_id=str(assignment_id), teacher_id=str(teacher_id), conn=conn,
                 ticket_id=ticket_id, question_number=req.question_number, category=req.category)
    return {"ticket_id": ticket_id, "status": "open",
            "message": "Thanks. We will look at it and fix the sheet, or the pattern behind it."}


@router.post("/{assignment_id}/check-key")
async def check_key(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Haiku checks every answer of the stored content (chat-first Phase 4: the
    check before a print) and the verdict is kept in qa_report.key_check.
    Owner only; 409 when the sheet has no stored questions."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT a.assignment_id, a.teacher_id, a.content_json, a.work_order, a.qa_report, a.status, a.output_template_id,
                  a.file_paths, a.answer_key, a.key_corrections, c.grade_level AS class_grade, c.subject AS class_subject
           FROM assignments a LEFT JOIN classes c ON c.class_id = a.class_id
           WHERE a.assignment_id = %s""",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    if str(row["teacher_id"]) != str(teacher_id):
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    from src.lms_agents.tools.trust import check_assignment_key, trust_summary
    try:
        checked = dict(row)
        verdict = await asyncio.to_thread(check_assignment_key, checked)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:  # noqa: BLE001
        log.error(f"[Assignments] key check failed for {assignment_id}: {exc}")
        return JSONResponse({"error": f"Key check failed: {exc}"}, status_code=502)
    from src.lms_agents.tools.assignment_events import record as record_event
    record_event("key_check", assignment_id=str(assignment_id), teacher_id=str(teacher_id), conn=conn,
                 checked=verdict.get("checked"), problems=len(verdict.get("problems") or []))
    qa = dict(checked.get("qa_report") or {}) if isinstance(checked.get("qa_report"), dict) else {}
    qa["key_check"] = verdict
    fp = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
    return {
        "assignment_id": str(assignment_id),
        "key_check": verdict,
        "trust": trust_summary(qa, template_id=row.get("output_template_id"), has_content=True, source=fp.get("source")),
        "qa_report": qa,
    }


@router.get("/{assignment_id}/student-slides", dependencies=[Depends(private_files.file_session)])
async def assignment_student_slides(
    assignment_id: UUID,
    download: bool = False,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """An illustrated student deck with editable answer boxes. Owner only; cached per version."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, status, title, version, output_template_id, design_theme, content_json, work_order, "
        "answer_key, key_corrections, qa_report FROM assignments WHERE assignment_id = %s",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    if str(teacher_id) != str(row["teacher_id"]):
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    if row["status"] not in {"complete", "completed", "ready"}:
        return JSONResponse({"error": "Wait until the worksheet is ready."}, status_code=409)
    if reason := assessment_hold(row):
        return JSONResponse({"error": reason}, status_code=409)
    from src.lms_agents.tools.student_slides import StudentSlidesUnavailable, ensure_student_slides
    download_name = None
    if download:
        safe_title = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "slides").strip()[:80]
        download_name = f"{safe_title} - Student slides.pptx"
    try:
        material = {**dict(row), "assignment_id": str(assignment_id)}
        info = await asyncio.to_thread(ensure_student_slides, str(assignment_id), material, download_name=download_name)
    except StudentSlidesUnavailable as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - surface build/storage failures as 502
        log.error(f"[Assignments] student slides failed for {assignment_id}: {exc}")
        return JSONResponse({"error": "The student slides could not be made. Try again."}, status_code=502)
    from src.lms_agents.tools.assignment_events import record as record_event
    record_event("student_slides", assignment_id=str(assignment_id), teacher_id=str(teacher_id), conn=conn,
                 download=bool(download), cached=info.get("cached"))
    return {"assignment_id": str(assignment_id), "version": info["version"], "pptx_url": info["url"],
            "cached": info["cached"]}


@router.get("/{assignment_id}/student-slides/preview")
@router.post("/{assignment_id}/student-slides/preview")
@limiter.limit("6/minute", methods=["POST"])
async def assignment_student_slides_preview(
    request: Request,
    assignment_id: UUID,
    editable: bool = False,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """The student slides as a web page, slide by slide, for the material's page (Phase 105):
    the same slides the PowerPoint holds, with no answers and no model call. Owner only. With ``editable``, the
    words the teacher may type over are marked and ``texts`` gives each one's stored words (Phase 186)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT assignment_id, teacher_id, status, title, version, output_template_id, design_theme, content_json, work_order, "
        "answer_key, key_corrections FROM assignments WHERE assignment_id = %s",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    if str(teacher_id) != str(row["teacher_id"]):
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    if row["status"] not in {"complete", "completed", "ready"}:
        return JSONResponse({"error": "Wait until the slides are ready."}, status_code=409)
    from src.lms_agents.tools import slide_artwork
    from src.lms_agents.tools.student_slides import StudentSlidesUnavailable, student_slides_html
    if request.method == "POST" and (row.get("work_order") or {}).get("delivery") != "student_slides":
        return JSONResponse({"error": "Open a Student slides activity to preview it."}, status_code=409)
    texts: dict | None = {} if editable else None
    try:
        html, count = await asyncio.to_thread(lambda: student_slides_html(dict(row), texts=texts))
    except StudentSlidesUnavailable as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - a preview that cannot be drawn says so
        log.error(f"[Assignments] student slides preview failed for {assignment_id}: {exc}")
        return JSONResponse({"error": "The slides could not be shown. Try again."}, status_code=502)
    cover, _ = slide_artwork.cover_for(row.get("content_json"), row.get("work_order"), row.get("title"))
    return {"assignment_id": str(assignment_id), "html": html, "slide_count": count,
            "illustrated": bool(cover),
            **({"texts": texts} if texts is not None else {})}


@router.get("/{assignment_id}/board")
def assignment_board(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """A teacher guide's board pictures (Phase 119) as one page, one picture above another, for the page to step
    through. Owner only. No model call."""
    from src.lms_agents.tools import subject_themes
    from src.lms_agents.tools.sheet_looks import theme_of_row
    from src.lms_agents.tools.teacher_guide import is_guide
    from src.lms_agents.tools.teacher_guide_pages import H, W, board_document, board_slides, measured_guide

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT teacher_id, title, status, output_template_id, content_json, work_order, design_theme "
                "FROM assignments WHERE assignment_id = %s", (str(assignment_id),))
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    if not is_guide(row) or not content.get("guide"):
        return JSONResponse({"error": "This material has no board pictures.", "status": row.get("status")}, status_code=409)
    content = measured_guide(content, row.get("work_order"))
    slides = board_slides(content)
    with subject_themes.wearing(theme_of_row(row)):        # the guide's subject theme (Phase 178)
        page = board_document(content)
    return {"assignment_id": str(assignment_id), "title": row["title"], "width": W, "height": H, "count": len(slides),
            "notes": [s["notes"] for s in slides], "html": page}


@router.get("/{assignment_id}/pptx", dependencies=[Depends(private_files.file_session)])
async def assignment_pptx(
    assignment_id: UUID,
    variant: str = "student",
    download: bool = False,
    style: str = "editable",
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """PowerPoint of a stored slide deck (chat-first Phase 3b). ``style=editable``
    (the default) has text boxes a teacher can change; ``style=pictures`` is one
    picture per slide, rasterized with Playwright, with the exact look. Cached per
    (assignment, version, variant, style) in the generated bucket and served through
    a short-lived URL. The teacher variant carries the answers and speaker notes
    and is owner-only. A community reader must first adopt the student copy."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, visibility, status, title, version, output_template_id, design_theme, "
        "content_json, work_order, qa_report FROM assignments WHERE assignment_id = %s",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    is_owner = str(teacher_id) == str(row["teacher_id"])
    if not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    from src.lms_agents.tools.assignment_pdf import normalize_variant
    from src.lms_agents.tools.assignment_pptx import PptxUnavailable, ensure_pptx
    variant = normalize_variant(variant)
    if variant == "student" and (reason := assessment_hold(row)):
        return JSONResponse({"error": reason}, status_code=409)
    if variant == "teacher" and not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    download_name = None
    if download:
        safe_title = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "slides").strip()[:80]
        download_name = f"{safe_title} - {'Teacher' if variant == 'teacher' else 'Student'}.pptx"
        if row["output_template_id"] == "teacher_guide":
            download_name = f"{safe_title.replace('Teacher guide', 'Board pictures', 1)}.pptx"
    style = style if style in ("editable", "pictures") else "editable"
    try:
        info = await asyncio.to_thread(
            ensure_pptx, str(assignment_id), dict(row), variant, download_name=download_name, style=style
        )
    except PptxUnavailable as exc:
        return JSONResponse({"error": str(exc), "status": row.get("status")}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - surface render/storage failures as 502
        log.error(f"[Assignments] PPTX build failed for {assignment_id}: {exc}")
        return JSONResponse({"error": f"PowerPoint export failed: {exc}"}, status_code=502)
    from src.lms_agents.tools.assignment_events import record as record_event
    record_event("pptx", assignment_id=str(assignment_id), teacher_id=str(teacher_id), conn=conn,
                 variant=variant, download=bool(download), cached=info.get("cached"), style=style)
    return {
        "assignment_id": str(assignment_id),
        "variant": info["variant"],
        "version": info["version"],
        "pptx_url": info["url"],
        "cached": info["cached"],
        "slide_count": info.get("slide_count"),
    }


@router.get("/{assignment_id}/docx", dependencies=[Depends(private_files.file_session)])
async def assignment_docx(
    assignment_id: UUID,
    variant: str = "student",
    download: bool = False,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """A Word copy of a stored sheet, built from its content and key with no model
    and cached per version like the PDF. The answer-key variant is owner-only."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, visibility, status, title, version, output_template_id, design_theme, "
        "content_json, work_order, qa_report, answer_key, key_corrections FROM assignments WHERE assignment_id = %s",
        (str(assignment_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    is_owner = str(teacher_id) == str(row["teacher_id"])
    if not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    from src.lms_agents.tools.assignment_docx import DocxUnavailable, ensure_docx
    from src.lms_agents.tools.assignment_pdf import normalize_variant
    variant = normalize_variant(variant)
    if variant == "student" and (reason := assessment_hold(row)):
        return JSONResponse({"error": reason}, status_code=409)
    if variant == "teacher" and not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    if str(row.get("status") or "complete") not in ("complete", "completed", "ready"):
        return JSONResponse({"error": "Wait until the sheet is ready.", "status": row.get("status")}, status_code=409)
    download_name = None
    if download:
        safe_title = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "sheet").strip()[:80]
        download_name = f"{safe_title} - {'Answer Key' if variant == 'teacher' else 'Student'}.docx"
    try:
        info = await asyncio.to_thread(ensure_docx, str(assignment_id), dict(row), variant, download_name=download_name)
    except DocxUnavailable as exc:
        return JSONResponse({"error": str(exc), "status": row.get("status")}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - surface build/storage failures as 502
        log.error(f"[Assignments] Word export failed for {assignment_id}: {exc}")
        return JSONResponse({"error": "The Word file could not be made. Try again."}, status_code=502)
    from src.lms_agents.tools.assignment_events import record as record_event
    record_event("docx", assignment_id=str(assignment_id), teacher_id=str(teacher_id), conn=conn,
                 variant=variant, download=bool(download), cached=info.get("cached"))
    return {"assignment_id": str(assignment_id), "variant": info["variant"], "version": info["version"],
            "docx_url": info["url"], "cached": info["cached"]}


def _pdf_source(assignment_id: str) -> tuple[dict | None, bool]:
    """The row a PDF is drawn from, and whether its grids are drawn again (Phase 183), read on a
    connection of its own that is returned before the PDF is drawn."""
    from src.lms_agents.tools.sheet_codes import redraws_grids

    with closing(_pool_get_connection()) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                # The content of a sheet the PDF may be drawn again from: a deck, a reading sheet, and a sheet with a
                # coordinate grid whose stored page printed it small (Phase 183, `assignment_pdf.grids_redrawn`).
                "SELECT teacher_id, visibility, qa_report, status, title, version, file_paths, output_template_id, design_theme, "
                "CASE WHEN output_template_id IN ('slide_deck', 'quiz_test') OR content_json ? 'passage' OR redrawn THEN content_json END AS content_json, "
                "CASE WHEN output_template_id IN ('slide_deck', 'quiz_test') OR content_json ? 'passage' OR redrawn THEN work_order END AS work_order, "
                "CASE WHEN output_template_id='quiz_test' OR content_json ? 'passage' OR redrawn THEN answer_key END AS answer_key, key_corrections "
                "FROM assignments, LATERAL (SELECT output_template_id IN ('warm_up', 'exit_ticket', 'worksheet') "
                "AND content_json::text LIKE '%%coordinate_%%' AS redrawn) AS r "
                "WHERE assignment_id = %s",
                (assignment_id,),
            )
            row = cur.fetchone()
        if not row:
            return None, False
        row = dict(row)
        return row, redraws_grids(conn, assignment_id, row)     # the page its coded copies print (Phase 183)


@router.get("/{assignment_id}/pdf", dependencies=[Depends(private_files.file_session)])
async def assignment_pdf(
    assignment_id: UUID,
    variant: str = "student",
    download: bool = False,
    teacher_id: str = Depends(require_teacher),
):
    """A real PDF of the stored copy (chat-first Phase 0). Rendered server-side
    with Playwright on first request, cached per (assignment, version, variant)
    in the generated bucket and served through a short-lived URL. The teacher
    variant and the original student export are owner-only. A community reader
    may print their own student copy after adoption."""
    row, redraw = await asyncio.to_thread(_pdf_source, str(assignment_id))
    if not row:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    is_owner = str(teacher_id) == str(row["teacher_id"])
    if not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, ensure_pdf, normalize_variant
    variant = normalize_variant(variant)
    if variant == "student" and (reason := assessment_hold(row)):
        return JSONResponse({"error": reason}, status_code=409)
    if variant == "teacher" and not is_owner:
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    download_name = None
    if download:
        safe_title = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "assignment").strip()[:80]
        download_name = f"{safe_title} - {'Answer Key' if variant == 'teacher' else 'Student'}.pdf"
        if row["output_template_id"] == "teacher_guide":
            download_name = f"{safe_title}.pdf"
    try:
        info = await asyncio.to_thread(
            ensure_pdf, str(assignment_id), row, variant, download_name=download_name, redraw_grids=redraw
        )
    except PdfUnavailable as exc:
        return JSONResponse({"error": str(exc), "status": row.get("status")}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - surface render/storage failures as 502
        log.error(f"[Assignments] PDF render failed for {assignment_id}: {exc}")
        return JSONResponse({"error": f"PDF render failed: {exc}"}, status_code=502)
    from src.lms_agents.tools.assignment_events import record as record_event
    await asyncio.to_thread(record_event, "pdf", assignment_id=str(assignment_id), teacher_id=str(teacher_id),
                            variant=variant, download=bool(download), cached=info.get("cached"))
    return {
        "assignment_id": str(assignment_id),
        "variant": info["variant"],
        "version": info["version"],
        "pdf_url": info["url"],
        "cached": info["cached"],
    }


class CompactHomeworkRequest(BaseModel):
    model_config = {"extra": "forbid"}
    review: Optional[str] = None


@router.post("/{assignment_id}/compact-homework")
def compact_homework(assignment_id: UUID, request: CompactHomeworkRequest, teacher_id: str = Depends(require_teacher)):
    """Preview first. Save a new private print version only for that exact preview."""
    from src.lms_agents.tools.compact_homework import MissingPacket, NotCompact, review_packet

    try:
        return review_packet(str(assignment_id), teacher_id, request.review)
    except MissingPacket:
        raise HTTPException(404, "Assignment not found.") from None
    except NotCompact as exc:
        raise HTTPException(409, str(exc)) from None


class ShareRequest(BaseModel):
    make_public: bool = True
    owns_rights: bool = False


@router.post("/{assignment_id}/share")
async def share_assignment(
    assignment_id: UUID,
    req: ShareRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Share an AI-generated assignment to the community (or unshare). Owner-only.
    Going public requires the rights affirmation and a completed assignment.
    Unsharing flips it back to private (copies others already made are unaffected)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, status, title, questions, file_paths, output_template_id, work_order, content_json, "
        "source_assignment_id, key_corrections, qa_report, answer_key FROM assignments "
        "WHERE assignment_id = %s AND teacher_id = %s FOR UPDATE",
        (str(assignment_id), teacher_id),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])
    from src.lms_agents.tools import humanities_sources as humanities
    if req.make_public:

        if reason := assessment_hold(row):
            cur.close()
            return JSONResponse({"error": reason}, status_code=409)
        blocked = not humanities.shareable_source_material(row)
        if not blocked and row.get("source_assignment_id"):
            # An export or conversion can change its schema. Keep the parent source policy
            # even when only printable output remains on the child row.
            cur.execute("""WITH RECURSIVE parent_ids(id) AS (
                             SELECT %s::uuid UNION SELECT a.source_assignment_id FROM assignments a
                             JOIN parent_ids p ON p.id=a.assignment_id WHERE a.source_assignment_id IS NOT NULL
                           ) SELECT a.work_order, a.content_json FROM assignments a JOIN parent_ids p ON p.id=a.assignment_id
                           WHERE a.work_order ? 'humanities_sources' OR a.content_json ? 'sources'
                              OR a.work_order ? 'reader_source'""",
                        (str(row["source_assignment_id"]),))
            blocked = any(not humanities.shareable_source_material(parent) for parent in cur.fetchall())
        if blocked:
            cur.close()
            return JSONResponse({"error": "This material includes a private reading and stays in your library."},
                                status_code=409)
    if req.make_public and row.get("output_template_id") == "own_sheet":   # a teacher's own sheet may be bought: it stays theirs
        cur.close()
        return JSONResponse({"error": "Your own worksheets stay private to you."}, status_code=409)
    if req.make_public and isinstance(row.get("work_order"), dict) and row["work_order"].get("source") == "teacher_file":
        cur.close()                                 # read from a file the teacher uploaded: it may be a publisher's
        return JSONResponse({"error": "A quiz read from your own file stays private to you."}, status_code=409)
    if req.make_public:
        try:
            safe = community.student_material(row)
        except community.NeedsReview:
            cur.close()
            return JSONResponse({"error": "A verified student copy is required for sharing."}, status_code=409)
        if not full_product_enabled():
            cur.close()
            raise HTTPException(404, "Community is unavailable.")
        if not req.owns_rights:
            cur.close()
            return JSONResponse(
                {"error": "You must affirm you created this or have the right to share it."},
                status_code=400,
            )
        if row["status"] != "complete":
            cur.close()
            return JSONResponse({"error": "Only completed assignments can be shared."}, status_code=400)
        # Safety gate — nothing reaches the community without passing it.
        # Covers both AI-generated worksheets (questions) and teacher-uploaded
        # files (worksheets / Google Slides-or-Docs → extracted_text).
        from src.lms_agents.tools.content_moderation import moderate_content, flag_for_review
        qs = row.get("questions") or []
        qtext = "\n".join(
            (q.get("question_text") or q.get("prompt") or q.get("text") or "")
            for q in qs if isinstance(q, dict)
        )
        fp = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
        extracted = (fp or {}).get("extracted_text", "") or ""
        is_upload = bool((fp or {}).get("original_file"))
        readings = "\n".join("\n".join((s["title"], s["attribution"], s["text"]))
                             for s in humanities.read_sources(row.get("content_json") or {}))
        fixes = row.get("key_corrections") or {}
        corrected_key = "\n".join(str(value) for value in fixes.values()) if isinstance(fixes, dict) else ""
        gate_text = "\n".join(t for t in (row.get("title", ""), qtext, extracted, readings, corrected_key) if t).strip()
        if is_upload and not extracted.strip():
            # An upload we couldn't read any text from can't be auto-cleared — hold it.
            flag_for_review(conn, "assignment", str(assignment_id), teacher_id,
                            "Uploaded file produced no extractable text for safety review.")
            conn.commit()
            cur.close()
            return JSONResponse(
                {"status": "pending_review",
                 "message": "Submitted for review — it appears in the community once approved.",
                 "moderation": {"action": "review", "reason": "no extractable text"}},
                status_code=202,
            )
        verdict = moderate_content(
            row.get("title", ""), gate_text,
            content_type="uploaded_resource" if is_upload else "worksheet",
        )
        if (readings or corrected_key) and len(gate_text) > 6000 and verdict["action"] == "approve":
            for offset in range(6000, len(gate_text), 5800):
                verdict = moderate_content(row.get("title", ""), gate_text[offset-200:offset+5800], content_type="worksheet")
                if verdict["action"] != "approve":
                    break
        if verdict["action"] == "block":
            cur.close()
            return JSONResponse(
                {"error": f"This can't be shared to the community: {verdict['reason']}", "moderation": verdict},
                status_code=400,
            )
        if verdict["action"] == "review":
            flag_for_review(conn, "assignment", str(assignment_id), teacher_id, verdict["reason"])
            conn.commit()
            cur.close()
            return JSONResponse(
                {"status": "pending_review",
                 "message": "Submitted for review — it appears in the community once approved.",
                 "moderation": verdict},
                status_code=202,
            )
        cur.execute(
            "UPDATE assignments SET visibility='public', shared_at=NOW() WHERE assignment_id=%s",
            (str(assignment_id),),
        )
        community.publish(cur, assignment_id, safe)
        new_vis = "public"
    else:
        cur.execute(
            "UPDATE assignments SET visibility='private', shared_at=NULL WHERE assignment_id=%s",
            (str(assignment_id),),
        )
        new_vis = "private"
    conn.commit()
    cur.close()
    return {"assignment_id": str(assignment_id), "visibility": new_vis}


class UseRequest(BaseModel):
    class_id: Optional[str] = None


@router.post("/{assignment_id}/use")
async def use_community_assignment(
    assignment_id: UUID,
    req: UseRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Copy a community (public) assignment into the caller's own library so they
    can assign/print/customize it. Increments the source's use_count (popularity +
    the future credit-reward signal)."""
    _assert_class_owner(req.class_id, teacher_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT teacher_id, visibility, status, title, output_template_id, output_format,
                  design_theme, standards_ids, standards_tier, questions, answer_key,
                  rubric, qa_report, file_paths, content_json, work_order, key_corrections
           FROM assignments WHERE assignment_id = %s AND teacher_id = %s""",
        (str(assignment_id), teacher_id),
    )
    src = cur.fetchone()
    new_id = str(uuid4())
    cross_teacher = src is None
    if cross_teacher:
        safe, edition = _public_edition(conn, assignment_id)
        src = {**safe, "output_template_id": "worksheet", "output_format": "pdf",
               "design_theme": "retro_earth", "standards_ids": [], "standards_tier": None,
               "answer_key": [], "rubric": {}, "qa_report": {}}
    cur.execute(
        """INSERT INTO assignments
           (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
            design_theme, standards_ids, standards_tier, questions, answer_key, rubric,
            qa_report, status, file_paths, visibility, source_assignment_id, content_json, work_order, key_corrections)
           VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'complete', %s, 'private', %s::uuid, %s, %s, %s)""",
        (new_id, req.class_id, teacher_id, src["title"], src["output_template_id"],
         src["output_format"], src["design_theme"], Json(src["standards_ids"]), src["standards_tier"],
         Json(src["questions"]), Json(src["answer_key"]), Json(src["rubric"]),
         Json(src["qa_report"]), Json(src["file_paths"]), None if cross_teacher else str(assignment_id),
         Json(src["content_json"]) if src.get("content_json") is not None else None, Json(src["work_order"]),
         Json(src.get("key_corrections") or {})),
    )
    # Recheck visibility in the same transaction as the insert. A concurrent
    # withdrawal must prevent both the adoption and the share reward.
    if cross_teacher:
        if os.getenv("DB_TENANT_POLICIES") != "1":
            # The development DB user does not bind principals automatically.
            from src.lms_agents.tools.db import bind_teacher
            bind_teacher(cur, teacher_id)
        cur.execute("SELECT security.adopt_worksheet(%s, %s) AS author", (str(assignment_id), edition))
        original_teacher = cur.fetchone()["author"]
    else:
        cur.execute("""UPDATE assignments SET use_count=use_count+1
                       WHERE assignment_id=%s AND teacher_id=%s""", (str(assignment_id), teacher_id))
        original_teacher = teacher_id if cur.rowcount == 1 else None
    if not original_teacher:
        conn.rollback()
        cur.close()
        raise HTTPException(403, "No shared student copy is available.")
    conn.commit()
    cur.close()

    # Reward the original creator with a credit when ANOTHER teacher adopts their
    # shared content. Best-effort + idempotent + no self-reward (handled inside).
    reward = None
    try:
        from src.lms_agents.tools.credit_manager import reward_share_use
        reward = reward_share_use(
            creator_id=str(original_teacher),
            source_assignment_id=str(assignment_id),
            using_teacher_id=str(teacher_id),
            amount=1,
        )
    except Exception:
        log.warning("Share reward unavailable after assignment adoption")

    return {
        "assignment_id": new_id,
        **({} if cross_teacher else {"source_assignment_id": str(assignment_id)}),
        "status": "complete",
        "creator_rewarded": bool(reward and reward.get("rewarded")),
    }


@router.delete("/{assignment_id}")
async def delete_assignment(
    assignment_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Delete the caller's saved assignment and the Lulia records attached to it."""
    from src.lms_agents.tools import saved_work, storage

    aid = str(assignment_id)
    uploads = []
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT teacher_id FROM assignments WHERE assignment_id = %s", (aid,))
        owner = cur.fetchone()
        if not owner:
            return JSONResponse({"error": "Assignment not found"}, status_code=404)
        assert_owner_or_403(teacher_id, owner["teacher_id"])
        # Pack edits lock the plan before its sheets. Use that order here too.
        if not saved_work.remove_from_plans(cur, teacher_id, aid):
            return JSONResponse({"error": "Wait for Lulia to finish making this week's materials."}, status_code=409)
        cur.execute(
            "SELECT file_paths, output_format FROM assignments WHERE assignment_id = %s AND teacher_id = %s FOR UPDATE",
            (aid, teacher_id),
        )
        row = cur.fetchone()
        if not row:
            return JSONResponse({"error": "Assignment not found"}, status_code=404)
        activity_ids = saved_work.delete_assignment_links(cur, teacher_id, aid, row["output_format"] == "interactive")
        uploads.extend((os.environ.get("S3_BUCKET_ACTIVITIES", "lulia-activities"), f"activities/{item}/index.html")
                       for item in activity_ids)
        cur.execute("DELETE FROM content_flags WHERE content_type = 'assignment' AND content_id = %s", (aid,))
        cur.execute("DELETE FROM assignments WHERE assignment_id = %s", (aid,))
        paths = row["file_paths"] if isinstance(row["file_paths"], dict) else {}
        if key := paths.get("original_file"):
            cur.execute("SELECT 1 FROM assignments WHERE file_paths->>'original_file' = %s LIMIT 1", (key,))
            if not cur.fetchone():
                uploads.append(("lulia-generated", key))
        if own := paths.get("own_sheet"):
            key = own.get("pdf_key") if isinstance(own, dict) else None
            if key:
                cur.execute("SELECT 1 FROM assignments WHERE file_paths #>> '{own_sheet,pdf_key}' = %s LIMIT 1", (key,))
                if not cur.fetchone():
                    uploads.append((os.environ.get("S3_BUCKET_UPLOADS", "lulia-uploads"), key))
    conn.commit()
    for bucket, key in uploads:
        try:
            storage.delete(bucket, key)
        except Exception as exc:
            log.warning("[Assignments] File cleanup failed after deleting %s: %s", aid, exc)
    return {"deleted": True, "assignment_id": aid}
