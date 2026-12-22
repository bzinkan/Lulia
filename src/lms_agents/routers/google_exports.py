"""Save to Google Drive: a sheet as a Google Doc, a deck as Google Slides, a class's
gradebook or class list as a Google Sheet, a quiz as a Google Form, and a week of
Next Week as a Google Sheet or as its lesson plans in a Google Doc.

All of it needs only the Drive connection (``drive.file``). When Drive is not
connected the answer is 409 ``disconnected`` and the page asks Google for
permission right there, then comes back. When the server has Drive switched off
the answer is 404 ``disabled`` and the page shows no Google options at all.
"""
from __future__ import annotations

import asyncio
from contextlib import closing
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.routers.google_integration_sync import service_errors
from src.lms_agents.tools import google_connections as connections
from src.lms_agents.tools import google_exports as exports
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection

router = APIRouter(prefix="/google-exports", tags=["Google exports"])
READY = ("complete", "completed", "ready")


class ExportRequest(BaseModel):
    kind: Literal["doc", "slides", "sheet", "form", "student_slides"]
    assignment_id: UUID | None = None
    class_id: UUID | None = None
    plan_id: UUID | None = None     # a week of Next Week: "sheet" is the week, "doc" its lesson plans
    variant: Literal["student", "teacher"] = "student"
    sheet: Literal["gradebook", "class_list", "missing"] = "gradebook"
    term_id: str | None = Field(default=None, max_length=40)   # the missing-work list: the term the page shows
    again: bool = False


def _assignment(assignment_id: str, teacher_id: str) -> dict:
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT assignment_id::text, teacher_id::text, status, title, version, output_template_id, design_theme, "
            "content_json, work_order, answer_key, key_corrections, qa_report FROM assignments a "
            "WHERE assignment_id = %s::uuid AND a.teacher_id = %s::uuid AND (a.class_id IS NULL OR "
            "EXISTS (SELECT 1 FROM classes c WHERE c.class_id=a.class_id AND c.teacher_id=a.teacher_id))",
            (assignment_id, str(teacher_id)),
        )
        row = cur.fetchone()
    if not row or str(row["teacher_id"]) != str(teacher_id):
        raise HTTPException(404, detail={"code": "not_found", "message": "Material not found."})
    if (row.get("work_order") or {}).get("quarantined"):
        raise _unavailable("This copy is waiting for a privacy review.")
    if str(row.get("status") or "complete") not in READY:
        raise HTTPException(409, detail={"code": "not_ready", "message": "Wait until the material is ready."})
    from src.lms_agents.tools.trust import assessment_hold
    if reason := assessment_hold(row):
        raise _unavailable(reason)
    return dict(row)


def _unavailable(message: str) -> HTTPException:
    return HTTPException(409, detail={"code": "unavailable", "message": message})


def _student_slides_lock(key: str):
    # One transaction guards the cross-process upload and its receipt. Rendering
    # and cover preparation finish before claiming it.
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
            if not cur.fetchone()[0]:
                raise _unavailable("These student slides are being saved. Open the export again in a moment.")
    except BaseException:
        conn.close()
        raise
    return conn


async def _save_student_slides(teacher_id: str, aid: str, row: dict, deck: bool, *, again: bool) -> dict:
    """A sheet as student slides, saved to the teacher's Drive as Google Slides (Phase 85).
    Student slide variants are separate from the teacher presentation and its notes."""
    from src.lms_agents.tools.assignment_events import record as record_event
    from src.lms_agents.tools.student_slides import StudentSlidesUnavailable, drive_variant, student_slides_bytes
    if deck:
        raise _unavailable("Student slides are made from a sheet. Open the sheet these slides came from.")
    subject = await asyncio.to_thread(exports.drive_subject, teacher_id)
    if subject is None:
        await connections.get_access_token(teacher_id, "drive")
    variant = drive_variant(row)
    if not again:
        found = await asyncio.to_thread(exports.existing, teacher_id, "slides", subject=subject, assignment_id=aid,
                                        variant=variant, version=row.get("version"))
        if found:
            return {"kind": "slides", "url": found["url"], "existing": True}
    try:
        data = await asyncio.to_thread(student_slides_bytes, aid, row)
    except StudentSlidesUnavailable as exc:
        raise _unavailable(str(exc)) from None
    name = f"{row.get('title') or 'Lulia material'} - Student slides"
    lock_key = f"student-slides:{aid}:{row.get('version')}:{variant}"
    subject = await asyncio.to_thread(exports.drive_subject, teacher_id)
    drive_session = (await exports.api_for(teacher_id, "drive"), subject)
    conn = await exports.finish_receipt_call(_student_slides_lock, lock_key,
                                             release_on_cancel=lambda lease: lease.close())
    try:
        # Another request may have completed the upload while we rendered.
        if not again:
            found = await exports.finish_receipt_call(exports.existing, teacher_id, "slides", subject=subject,
                                                      assignment_id=aid, variant=variant, version=row.get("version"), conn=conn)
            if found:
                return {"kind": "slides", "url": found["url"], "existing": True}
        result = await exports.upload_office_file(teacher_id, "slides", name, data, assignment_id=aid, variant=variant,
                                                  version=row.get("version"), drive_session=drive_session, receipt_conn=conn)
    finally:
        await exports.finish_receipt_call(conn.close)
    await asyncio.to_thread(record_event, "drive_save", assignment_id=aid, teacher_id=teacher_id,
                            made="student_slides", variant="chromebook")
    result.pop("file_id", None)
    return {**result, "kind": "slides"}


async def _save_week(teacher_id: str, plan_id: str, kind: str, *, again: bool) -> dict:
    """A week of Next Week as a Google Sheet (the week, each lesson's steps, the standards) or
    a Google Doc (the lesson plans), from the same files the downloads give (Phase 90)."""
    from src.lms_agents.tools import week_exports
    from src.lms_agents.tools.assignment_events import record as record_event
    if kind not in ("sheet", "doc"):
        raise _unavailable("A week saves to Google Sheets or Google Docs.")
    try:
        view = await asyncio.to_thread(week_exports.load_week, plan_id, teacher_id)
    except week_exports.WeekNotFound:
        raise HTTPException(404, detail={"code": "not_found", "message": "That week was not found."}) from None
    if not view["days"]:
        raise _unavailable("This week has no lessons yet. Make a preview first.")
    subject = await asyncio.to_thread(exports.drive_subject, teacher_id)
    if subject is None:
        await connections.get_access_token(teacher_id, "drive")
    if kind == "sheet":
        # The spreadsheet contains the same steps and standards after a drawing style change.
        view.pop("shared_diagrams", None)
    mark = week_exports.fingerprint(view)
    if not again:
        found = await asyncio.to_thread(exports.existing, teacher_id, kind, subject=subject, class_id=view["class_id"],
                                        variant="week", plan_id=plan_id, fingerprint=mark)
        if found:
            return {"kind": kind, "url": found["url"], "existing": True}
    if kind == "sheet":
        data = await asyncio.to_thread(week_exports.week_xlsx, view)
        name = week_exports.file_name(view, "week")
    else:
        try:
            data = await asyncio.to_thread(week_exports.week_docx, view)
        except week_exports.DiagramUnavailable as exc:
            raise _unavailable(str(exc)) from None
        name = week_exports.file_name(view, "lesson plans")
    result = await exports.upload_office_file(teacher_id, kind, name, data, class_id=view["class_id"], variant="week",
                                              plan_id=plan_id, fingerprint=mark)
    await asyncio.to_thread(record_event, "drive_save", teacher_id=teacher_id, made=kind, week=True)
    return {**result, "kind": kind}


def _class_sheet(req: ExportRequest, teacher_id: str) -> tuple[bytes, str]:
    from src.lms_agents.routers.class_folder import _gradebook_data, gradebook_table
    from src.lms_agents.tools import sheet_codes
    from src.lms_agents.tools.office_sheets import class_list_xlsx, gradebook_xlsx
    class_id = str(req.class_id)
    if req.sheet == "missing":
        from src.lms_agents.routers.gradebook import missing_work_snapshot, render_missing_workbook

        with closing(get_connection()) as conn:
            snapshot = missing_work_snapshot(conn, teacher_id, class_id, req.term_id)
        return render_missing_workbook(*snapshot)
    with closing(get_connection()) as conn:
        cls, roster, papers, overall = _gradebook_data(conn, class_id, teacher_id)
        students = sheet_codes.roster(conn, class_id) if req.sheet == "class_list" else None

    name = cls.get("name") or "Class"
    if students is not None:
        return class_list_xlsx(name, students), f"{name} class list"
    head, rows = gradebook_table(roster, papers, overall)
    return gradebook_xlsx(name, head, rows), f"{name} gradebook"


@router.post("")
async def save(req: ExportRequest, teacher_id: str = Depends(require_teacher)):
    from src.lms_agents.tools.assignment_events import record as record_event

    with service_errors():
        connections.require_provider("drive")
        if req.plan_id:
            return await _save_week(teacher_id, str(req.plan_id), req.kind, again=req.again)
        if req.kind == "sheet":
            if not req.class_id:
                raise HTTPException(422, detail={"code": "class_required", "message": "Choose a class first."})
            data, title = await asyncio.to_thread(_class_sheet, req, teacher_id)
            result = await exports.upload_office_file(teacher_id, "sheet", title, data, class_id=str(req.class_id),
                                                      variant=req.sheet)
            await asyncio.to_thread(record_event, "drive_save", teacher_id=teacher_id, made="sheet", sheet=req.sheet)
            return {**result, "kind": "sheet"}

        if not req.assignment_id:
            raise HTTPException(422, detail={"code": "material_required", "message": "Choose a material first."})
        aid = str(req.assignment_id)
        row = await asyncio.to_thread(_assignment, aid, teacher_id)
        deck = row.get("output_template_id") == "slide_deck"
        guide = row.get("output_template_id") == "teacher_guide"
        if guide and req.kind != "slides":
            raise _unavailable("A teacher guide saves its board pictures to Google Slides.")
        if row.get("output_template_id") == "key_terms" and req.kind != "doc":
            raise _unavailable("Key terms go to Google as a Doc.")
        if req.kind == "student_slides":
            return await _save_student_slides(teacher_id, aid, row, deck, again=req.again)
        variant = "student" if req.kind == "form" else req.variant
        if req.kind == "slides":
            from src.lms_agents.tools.assignment_pptx import slides_export_variant
            if not deck and not guide:
                raise _unavailable("Only a slide deck becomes Google Slides. Make slides from this sheet first.")
            variant = "board" if guide else slides_export_variant(row, req.variant)
            if len(variant) > 16:  # google_exports.variant is varchar(16)
                import hashlib
                variant = req.variant + "-" + hashlib.sha256(variant.encode()).hexdigest()[:8]
        if req.kind in ("doc", "form") and deck:
            raise _unavailable("A slide deck goes to Google Slides." if req.kind == "doc"
                               else "Make the Form from the sheet the slides came from.")
        subject = await asyncio.to_thread(exports.drive_subject, teacher_id)
        if subject is None:
            # Not connected (or needs reconnecting): let the token call say which.
            await connections.get_access_token(teacher_id, "drive")
        fingerprint = exports.source_export_fingerprint(row) if req.kind in ("doc", "form") else None
        if not req.again:
            found = await asyncio.to_thread(exports.existing, teacher_id, req.kind, subject=subject, assignment_id=aid,
                                            variant=variant, version=row.get("version"), fingerprint=fingerprint)
            if found:
                return {"kind": req.kind, "url": found["url"], "responder_url": found.get("responder_url"),
                        "existing": True}

        title = str(row.get("title") or "Lulia material")
        if req.kind == "form":
            from src.lms_agents.tools.assignment_docx import DocxUnavailable
            try:
                result = await exports.make_form(teacher_id, aid, row)
            except DocxUnavailable as exc:
                raise _unavailable(str(exc)) from None
            await asyncio.to_thread(record_event, "google_form", assignment_id=aid, teacher_id=teacher_id,
                                    graded=result["graded"], manual=result["manual"], pictures_missing=result["pictures_missing"])
            return {**result, "kind": "form"}
        if req.kind == "doc":
            from src.lms_agents.tools.assignment_docx import DocxUnavailable, docx_bytes_cached
            try:
                data = await asyncio.to_thread(docx_bytes_cached, aid, row, variant)
            except DocxUnavailable as exc:
                raise _unavailable(str(exc)) from None
            name = title + (" - Answer Key" if variant == "teacher" else "")
        else:
            from src.lms_agents.tools.assignment_pptx import PptxUnavailable, pptx_bytes
            try:
                data = await asyncio.to_thread(pptx_bytes, aid, row, req.variant, "editable")
            except PptxUnavailable as exc:
                raise _unavailable(str(exc)) from None
            name = (title.replace("Teacher guide", "Board pictures", 1) if guide
                    else title + (" - Teacher" if req.variant == "teacher" else ""))
        result = await exports.upload_office_file(teacher_id, req.kind, name, data, assignment_id=aid, variant=variant,
                                                  version=row.get("version"), fingerprint=fingerprint)
        await asyncio.to_thread(record_event, "drive_save", assignment_id=aid, teacher_id=teacher_id, made=req.kind, variant=variant)
        return {**result, "kind": req.kind}
