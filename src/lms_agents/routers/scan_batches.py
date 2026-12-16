"""Lulia Scan stage 1 routes: class list, coded PDFs, scan batches, scan devices.

A teacher (JWT) can do everything here for their own classes and sheets. A paired
scan device sends ``X-Lulia-Device: <token>`` instead and can only create a
batch, add files to its own batches, complete them and read their status; it is
never a teacher session (``require_teacher`` does not accept its token).
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import secrets
from contextlib import closing
from typing import Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import (class_list, grade_review, lulia_watchers, name_reader, plain_pages, scan_check,
                                 scan_ingest, sheet_codes, stack_blank, storage)
from src.lms_agents.tools.auth import _bearer, assert_owner_or_403, require_teacher
from src.lms_agents.tools import private_files
from src.lms_agents.tools.db import get_connection as _pool_get_connection

log = logging.getLogger(__name__)
router = APIRouter(prefix="", tags=["Lulia Scan"])

MAX_FILE_BYTES = 80 * 1024 * 1024
MAX_FILES = 200
UPLOAD_URL_SECONDS = 900
PAIRING_MINUTES = 15
STALE_MINUTES = 15                     # no sign of work for this long: the job stopped (a restart)
CHECK_STALE_MINUTES = 4                # the same for a check, which only reads codes


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Who is calling
# ---------------------------------------------------------------------------
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def scan_actor(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    x_lulia_device: Optional[str] = Header(None),
    conn=Depends(get_db),
) -> dict:
    """``{"teacher_id", "device_id"}``: a paired device by its token, else a teacher."""
    if x_lulia_device:
        from src.lms_agents.tools.db import set_device_context, set_teacher_context
        set_device_context(_hash(x_lulia_device.strip()))
        cur = conn.cursor()
        cur.execute(
            "UPDATE scan_devices SET last_seen_at = NOW() WHERE token_hash = %s AND NOT revoked "
            "RETURNING device_id::text, teacher_id::text",
            (_hash(x_lulia_device.strip()),),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        if not row:
            raise HTTPException(status_code=401, detail="Unknown or revoked device")
        set_teacher_context(row[1])
        # Device grants are valid only while the paired teacher is active.
        with conn.cursor() as status:
            status.execute("SELECT 1 FROM teachers WHERE teacher_id=%s AND account_status='active'",
                           (row[1],))
            if not status.fetchone():
                raise HTTPException(status_code=401, detail="Unknown or revoked device")
        return {"teacher_id": row[1], "device_id": row[0]}
    return {"teacher_id": await require_teacher(request, creds), "device_id": None}


def _assert_class_owner(conn, class_id: str, teacher_id: str, *, lock: bool = False) -> None:
    query = "SELECT teacher_id FROM classes WHERE class_id = %s::uuid"
    if lock:
        query += " FOR NO KEY UPDATE"
    with conn.cursor() as cur:
        cur.execute(query, (str(class_id),))
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Class not found")
    assert_owner_or_403(teacher_id, row[0])


def _assert_assignment_owner(conn, assignment_id: str, teacher_id: str) -> None:
    cur = conn.cursor()
    cur.execute("SELECT teacher_id FROM assignments WHERE assignment_id = %s::uuid", (str(assignment_id),))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    assert_owner_or_403(teacher_id, row[0])


def _batch_for(conn, batch_id: str, actor: dict) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "UPDATE scan_batches SET status = 'failed', completed_at = NOW(), summary = summary || %s "
        "WHERE batch_id = %s::uuid AND status = 'processing' "
        f"AND COALESCE(heartbeat_at, created_at) < NOW() - INTERVAL '{STALE_MINUTES} minutes'",
        (Json({"error": "Reading this stack stopped partway. Try it again."}), str(batch_id)),
    )
    cur.execute(
        "UPDATE scan_batches SET status = 'open', checked = %s WHERE batch_id = %s::uuid AND status = 'checking' "
        f"AND COALESCE(heartbeat_at, created_at) < NOW() - INTERVAL '{CHECK_STALE_MINUTES} minutes'",
        (Json({"error": "Looking at these files stopped partway. Try it again."}), str(batch_id)),
    )
    conn.commit()
    cur.execute(
        "SELECT batch_id::text, teacher_id::text, class_id::text, assignment_id::text, device_id::text, "
        "source, status, summary, checked, sides, plain, COALESCE(no_codes, false) AS no_codes, created_at, "
        "completed_at FROM scan_batches WHERE batch_id = %s::uuid",
        (str(batch_id),),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Batch not found")
    assert_owner_or_403(actor["teacher_id"], row["teacher_id"])
    if actor["device_id"] and row["device_id"] != actor["device_id"]:
        raise HTTPException(status_code=403, detail="You do not have access to this resource")
    return dict(row)


# ---------------------------------------------------------------------------
# Class list
# ---------------------------------------------------------------------------
class StudentIn(BaseModel):
    class_number: int = Field(ge=0, le=99)
    display_name: Optional[str] = Field(None, max_length=80)
    student_id: Optional[UUID] = None       # the student this row is: their number may change, their record never
    new_student: bool = False               # this number now belongs to a different child


class RosterIn(BaseModel):
    students: list[StudentIn] = Field(max_length=99)
    keeps_ids: bool = False                 # every student kept carries their id; a row without one is new here


@router.get("/classes/{class_id}/students")
async def list_students(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    _assert_class_owner(conn, str(class_id), teacher_id)
    return {"class_id": str(class_id), "students": sheet_codes.roster(conn, str(class_id))}


@router.put("/classes/{class_id}/students")
def save_students(class_id: UUID, body: RosterIn, teacher_id: str = Depends(require_teacher),
                  conn=Depends(get_db)):
    """Save the whole class list (``tools/class_list.py``). A student keeps their record, and so their scan codes,
    papers and marks, whatever number they are given; a student left off is retired, not deleted. Without
    ``keeps_ids`` a number keeps its student when only the name changes, and ``new_student`` gives the number to a
    different child. A name is optional: a class can run on numbers alone."""
    _assert_class_owner(conn, str(class_id), teacher_id)
    rows = [s.model_dump(mode="json") for s in body.students]
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        class_list.save(cur, str(class_id), rows, keeps_ids=body.keeps_ids)
        conn.commit()
    except class_list.ClassListError as exc:
        conn.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        cur.close()
    lulia_watchers.touch_quietly(conn, teacher_id)   # a list is in: Lulia's list looks again at once
    return {"class_id": str(class_id), "students": sheet_codes.roster(conn, str(class_id))}


# ---------------------------------------------------------------------------
# Coded PDFs
# ---------------------------------------------------------------------------
@router.get("/assignments/{assignment_id}/coded-pdf", dependencies=[Depends(private_files.file_session)])
async def coded_pdf(
    assignment_id: UUID,
    class_id: Optional[UUID] = None,
    kind: Optional[Literal["class_set", "master"]] = None,
    duplex: bool = False,
    spares: int = Query(0, ge=0, le=20),
    download: bool = False,
    teacher_id: str = Depends(require_teacher),
):
    """The student copy with scan codes. Without ``class_id``: one master to
    photocopy (students fill in their class number). With it: a personal copy
    for every student on that class list, then ``spares`` extra copies with the
    bubbles, for a student who lost theirs; or, with ``kind=master``, one master
    whose code carries the class. Owner only."""
    try:
        row = await asyncio.to_thread(_print_source, str(assignment_id), teacher_id, str(class_id) if class_id else None)
    except HTTPException as exc:
        if exc.status_code == 404 and exc.detail == "Assignment not found":
            return JSONResponse({"error": exc.detail}, status_code=404)
        raise
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable
    name = None
    if download:
        safe = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "assignment").strip()[:80]
        name = f"{safe} - {'Class set' if class_id and kind != 'master' else 'Master'} with scan codes.pdf"
    try:
        info = await asyncio.to_thread(
            sheet_codes.ensure_coded_pdf, str(assignment_id), row, teacher_id=str(teacher_id),
            class_id=str(class_id) if class_id else None, kind=kind, duplex=duplex,
            spares=spares if class_id and kind != "master" else 0, download_name=name,
        )
    except (PdfUnavailable, sheet_codes.CodesUnavailable) as exc:
        return JSONResponse({"error": str(exc), "status": row.get("status")}, status_code=409)
    except Exception as exc:  # noqa: BLE001 - surface render/storage failures as 502
        log.error(f"[scan] coded PDF failed for {assignment_id}: {exc}")
        return JSONResponse({"error": f"PDF render failed: {exc}"}, status_code=502)
    return {"assignment_id": str(assignment_id), "variant": info["variant"], "version": info["version"],
            "pdf_url": info["url"], "cached": info["cached"], "copies": info["copies"], "spares": info["spares"],
            "storage_key": info["key"]}


# ---------------------------------------------------------------------------
# Print for a class: every print names its class, and the code carries it
# ---------------------------------------------------------------------------
class PrintIn(BaseModel):
    class_id: UUID
    kind: Literal["class_set", "master", "students"] = "class_set"
    student_ids: list[UUID] = Field(default_factory=list, max_length=99)   # "students": only these copies (Phase 151)
    duplex: bool = False
    spares: int = Field(0, ge=0, le=20)
    student_count: Optional[int] = Field(None, ge=1, le=99)     # a class with no list yet: number them 1..N
    download: bool = False


def _sheet_for_print(conn, assignment_id: str, teacher_id: str) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        # work_order, design_theme and key_corrections: a page drawn again prints in its own look (Phase 183)
        "SELECT teacher_id, class_id::text AS class_id, status, title, version, file_paths, output_template_id, "
        "questions, answer_key, content_json, work_order, design_theme, key_corrections, qa_report "
        "FROM assignments WHERE assignment_id = %s::uuid",
        (assignment_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


def _print_source(assignment_id: str, teacher_id: str, class_id: str | None = None) -> dict:
    """Copy the authorized print source out of the pool."""
    with closing(_pool_get_connection()) as conn:
        row = _sheet_for_print(conn, assignment_id, teacher_id)
        if class_id:
            _assert_class_owner(conn, class_id, teacher_id)
    from src.lms_agents.tools.trust import assessment_hold
    if reason := assessment_hold(row):
        raise HTTPException(409, reason)
    if row.get("output_template_id") == "own_sheet":
        from src.lms_agents.tools.own_sheets import ensure_looked, own_meta, prepare_look

        if prepared := prepare_look(own_meta(row)):
            with closing(_pool_get_connection()) as conn:
                ensure_looked(conn, assignment_id, prepared=prepared)
                row = _sheet_for_print(conn, assignment_id, teacher_id)
    return row


@router.get("/assignments/{assignment_id}/print-options")
def print_options(assignment_id: UUID, teacher_id: str = Depends(require_teacher)):
    """What the Print dialog needs to know before it asks anything."""
    row = _print_source(str(assignment_id), teacher_id)
    reason = sheet_codes.print_block(row)
    return {"assignment_id": str(assignment_id), "title": row.get("title"), "class_id": row.get("class_id"),
            "can_code": reason is None, "reason": reason,
            # A teacher's own sheet never prints without codes, so the dialog sends them to finish it.
            "finish_first": reason is not None and row.get("output_template_id") == "own_sheet"}


def _plain_copy(row: dict, assignment_id: str, name: Optional[str]) -> Optional[str]:
    """The student page with no code, for a sheet that cannot carry one."""
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, ensure_pdf
    try:
        return ensure_pdf(assignment_id, row, "student", download_name=name)["url"]
    except PdfUnavailable:
        paths = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
        return paths.get("pdf_url")


def _prepare_class_print(aid: str, class_id: str, teacher_id: str, body: PrintIn) -> tuple:
    row = _print_source(aid, teacher_id, class_id)
    if row.get("status") == "prepared":     # printing a draft Lulia prepared is keeping it
        from src.lms_agents.tools.lulia_drafts import keep_draft, record_kept_draft
        with closing(_pool_get_connection()) as conn:
            kept = keep_draft(conn, teacher_id, aid)
        if kept:
            record_kept_draft(kept, teacher_id, aid)
        row["status"] = "complete"

    with closing(_pool_get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        if body.student_count:
            _assert_class_owner(conn, class_id, teacher_id, lock=True)
            if not sheet_codes.roster(conn, class_id):
                for number in range(1, body.student_count + 1):
                    cur.execute(
                        "INSERT INTO students (class_id, class_number, active) VALUES (%s::uuid, %s, true) "
                        "ON CONFLICT (class_id, class_number) DO UPDATE SET active = true",
                        (class_id, number),
                    )
            conn.commit()
        reason = sheet_codes.print_block(row)
        if reason and row.get("output_template_id") == "own_sheet":     # a teacher's own sheet prints only with codes
            raise HTTPException(status_code=409, detail=reason)
        if reason is None and body.kind == "class_set" and not sheet_codes.roster(conn, class_id):
            raise HTTPException(status_code=409, detail="This class has no students yet. Say how many, or print one master.")
        chosen = list(dict.fromkeys(str(s) for s in body.student_ids))
        if body.kind == "students":
            listed = {s["student_id"] for s in sheet_codes.roster(conn, class_id)}
            if not chosen:
                raise HTTPException(status_code=422, detail="Choose the students to print for.")
            if any(s not in listed for s in chosen):
                raise HTTPException(status_code=422, detail="Choose students from this class's list.")
        cur.execute("UPDATE assignments SET class_id = %s::uuid WHERE assignment_id = %s::uuid AND class_id IS NULL",
                    (class_id, aid))
        filed = cur.rowcount > 0
        cur.execute("SELECT name FROM classes WHERE class_id = %s::uuid", (class_id,))
        class_name = (cur.fetchone() or {}).get("name")
        conn.commit()
    return row, reason, chosen, filed, class_name


def _record_class_print(aid: str, class_id: str, teacher_id: str, body: PrintIn, coded: bool, cached) -> None:
    from src.lms_agents.tools.assignment_events import record as record_event

    try:
        with closing(_pool_get_connection()) as conn:
            record_event("pdf", assignment_id=aid, teacher_id=teacher_id, conn=conn, variant="student",
                         download=bool(body.download), cached=cached, coded=coded,
                         print_kind=body.kind if coded else "plain", class_id=class_id)
            lulia_watchers.touch_quietly(conn, teacher_id)
    except Exception as exc:  # Monitoring cannot undo a completed print.
        log.warning("[scan] print receipt metrics unavailable for %s: %s", aid, exc)


@router.post("/assignments/{assignment_id}/print", dependencies=[Depends(private_files.file_session)])
async def print_for_class(assignment_id: UUID, body: PrintIn, teacher_id: str = Depends(require_teacher)):
    """Print a sheet for one class. The code on the page carries that class, so the
    stack files itself when it is scanned. An unfiled sheet is filed in the class. A
    sheet that cannot carry a code prints plain, and the answer says why."""
    aid, class_id = str(assignment_id), str(body.class_id)
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable

    row, reason, chosen, filed, class_name = await asyncio.to_thread(_prepare_class_print, aid, class_id, teacher_id, body)
    safe = re.sub(r"[^A-Za-z0-9 _.-]+", " ", row.get("title") or "assignment").strip()[:80]
    info: dict = {}
    if reason is None:
        label = {"class_set": "Class set", "students": "Chosen students"}.get(body.kind, "Master")
        try:
            info = await asyncio.to_thread(
                sheet_codes.ensure_coded_pdf, aid, row, teacher_id=str(teacher_id), class_id=class_id,
                kind=body.kind, duplex=body.duplex, spares=body.spares if body.kind == "class_set" else 0,
                download_name=f"{safe} - {label}.pdf" if body.download else None,
                student_ids=chosen if body.kind == "students" else None,
            )
        except sheet_codes.CodesUnavailable as exc:
            reason = str(exc)
        except PdfUnavailable as exc:
            return JSONResponse({"error": str(exc), "status": row.get("status")}, status_code=409)
        except Exception as exc:  # noqa: BLE001 - surface render/storage failures as 502
            log.error(f"[scan] print failed for {aid}: {exc}")
            return JSONResponse({"error": f"PDF render failed: {exc}"}, status_code=502)
    if reason is not None:
        url = await asyncio.to_thread(_plain_copy, row, aid, f"{safe} - Student.pdf" if body.download else None)
        if not url:
            return JSONResponse({"error": "This sheet has no printable copy yet."}, status_code=409)
        info = {"url": url, "copies": 1, "spares": 0, "cached": None}
    await asyncio.to_thread(_record_class_print, aid, class_id, teacher_id, body, reason is None, info.get("cached"))
    return {"assignment_id": aid, "class_id": class_id, "class_name": class_name, "coded": reason is None,
            "reason": reason, "kind": body.kind if reason is None else "plain", "filed": filed,
            "copies": info.get("copies"), "spares": info.get("spares", 0), "pdf_url": info["url"]}


# ---------------------------------------------------------------------------
# Batches
# ---------------------------------------------------------------------------
class BatchIn(BaseModel):
    class_id: Optional[UUID] = None
    assignment_id: Optional[UUID] = None
    no_codes: Optional[bool] = None          # the teacher says these are not Lulia sheets: no search for damaged codes


@router.post("/scan-batches")
async def create_batch(body: BatchIn, actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    """Open a batch. Neither id is needed: the codes say what each sheet and class
    is. A class here is only for old master copies that have no class on them."""
    if body.class_id:
        _assert_class_owner(conn, str(body.class_id), actor["teacher_id"])
    if body.assignment_id:
        _assert_assignment_owner(conn, str(body.assignment_id), actor["teacher_id"])
    batch_id = str(uuid4())
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scan_batches (batch_id, teacher_id, class_id, assignment_id, device_id, source, no_codes) "
        "VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, %s::uuid, %s, %s)",
        (batch_id, actor["teacher_id"], str(body.class_id) if body.class_id else None,
         str(body.assignment_id) if body.assignment_id else None, actor["device_id"],
         "device" if actor["device_id"] else "upload", True if body.no_codes else None),
    )
    conn.commit()
    cur.close()
    return {"batch_id": batch_id, "status": "open", "no_codes": bool(body.no_codes)}


COLLECTING = ("open", "checking")       # files may still be added


def _next_seq(cur, batch_id: str) -> int:
    """The next file's place in the stack. A file taken out leaves its number unused."""
    cur.execute("SELECT COUNT(*), COALESCE(MAX(seq), -1) + 1 FROM scan_files WHERE batch_id = %s::uuid", (batch_id,))
    count, seq = cur.fetchone()
    if count >= MAX_FILES:
        raise HTTPException(status_code=409, detail="This batch is full. Start another one.")
    return seq


@router.post("/scan-batches/{batch_id}/files")
async def add_file(batch_id: UUID, file: UploadFile = File(...), actor: dict = Depends(scan_actor),
                   conn=Depends(get_db)):
    """Add one scanned PDF or page image. Order of upload is the order of the stack."""
    batch = _batch_for(conn, str(batch_id), actor)
    if batch["status"] not in COLLECTING:
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 80 MB.")
    cur = conn.cursor()
    seq = _next_seq(cur, str(batch_id))
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", file.filename or "scan")[-80:]
    key = f"scan-batches/{batch_id}/in/{seq:04d}_{safe}"
    await asyncio.to_thread(storage.put_bytes, scan_ingest.scans_bucket(), key, data, file.content_type)
    cur.execute(
        "INSERT INTO scan_files (batch_id, seq, storage_key, filename, content_type) VALUES (%s::uuid, %s, %s, %s, %s) "
        "RETURNING file_id::text",
        (str(batch_id), seq, key, file.filename, file.content_type),
    )
    file_id = cur.fetchone()[0]
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM scan_files WHERE batch_id = %s::uuid", (str(batch_id),))
    count = cur.fetchone()[0]
    cur.close()
    return {"batch_id": str(batch_id), "file_id": file_id, "files": count}


@router.delete("/scan-batches/{batch_id}/files/{file_id}")
async def remove_file(batch_id: UUID, file_id: UUID, actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    """Take a file out of a stack that has not been graded. Check the batch again afterwards."""
    batch = _batch_for(conn, str(batch_id), actor)
    if batch["status"] == "checking":
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    if batch["status"] != "open":
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    cur = conn.cursor()
    cur.execute("DELETE FROM scan_files WHERE file_id = %s::uuid AND batch_id = %s::uuid RETURNING storage_key",
                (str(file_id), str(batch_id)))
    row = cur.fetchone()
    cur.execute("UPDATE scan_batches SET checked = NULL WHERE batch_id = %s::uuid", (str(batch_id),))
    conn.commit()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="File not found")
    await asyncio.to_thread(storage.delete, scan_ingest.scans_bucket(), row[0])
    return {"batch_id": str(batch_id), "removed": str(file_id)}


class UploadIn(BaseModel):
    filename: Optional[str] = Field(None, max_length=200)
    content_type: Optional[str] = Field(None, max_length=100)


@router.post("/scan-batches/{batch_id}/uploads")
async def start_upload(batch_id: UUID, body: UploadIn, actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    """A place to PUT one scanned PDF or page image straight into storage, so a
    large scan never passes through the API. Send ``upload_headers`` exactly as
    given. Order of asking is the order of the stack. A file that never arrives,
    or is empty or over the size limit, is left out when the batch is completed."""
    batch = _batch_for(conn, str(batch_id), actor)
    if batch["status"] not in COLLECTING:
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    cur = conn.cursor()
    seq = _next_seq(cur, str(batch_id))
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", body.filename or "scan")[-80:]
    key = f"scan-batches/{batch_id}/in/{seq:04d}_{safe}"
    content_type = (body.content_type or "application/octet-stream").strip()
    try:
        signed = await asyncio.to_thread(storage.presigned_put, scan_ingest.scans_bucket(), key, content_type,
                                         UPLOAD_URL_SECONDS)
    except Exception as exc:  # noqa: BLE001
        cur.close()
        log.error(f"[scan] could not sign an upload for batch {batch_id}: {exc}")
        raise HTTPException(status_code=502, detail="Could not prepare the upload.")
    cur.execute(
        "INSERT INTO scan_files (batch_id, seq, storage_key, filename, content_type) VALUES (%s::uuid, %s, %s, %s, %s) "
        "RETURNING file_id::text",
        (str(batch_id), seq, key, body.filename, content_type),
    )
    file_id = cur.fetchone()[0]
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM scan_files WHERE batch_id = %s::uuid", (str(batch_id),))
    count = cur.fetchone()[0]
    cur.close()
    return {"batch_id": str(batch_id), "file_id": file_id, "files": count, "upload_url": signed["url"],
            "upload_headers": signed["headers"], "expires_in": UPLOAD_URL_SECONDS,
            "max_bytes": MAX_FILE_BYTES}


def _drop_unusable_files(conn, batch_id: str) -> tuple[int, list[dict]]:
    """Check every file of a batch against storage (SYNC). A direct upload is not
    seen by the API, so a file that never arrived, is empty or is over the limit
    is dropped here. Returns ``(files kept, [{"filename", "reason"}])``."""
    bucket = scan_ingest.scans_bucket()
    cur = conn.cursor()
    cur.execute("SELECT file_id::text, storage_key, filename FROM scan_files WHERE batch_id = %s::uuid ORDER BY seq",
                (batch_id,))
    kept, skipped = 0, []
    for file_id, key, filename in cur.fetchall():
        size = storage.size(bucket, key)
        if size and size <= MAX_FILE_BYTES:
            kept += 1
            continue
        reason = "too_large" if size else "not_received"
        if size:
            try:
                storage.delete(bucket, key)
            except Exception:  # noqa: BLE001 - the row goes either way
                pass
        cur.execute("DELETE FROM scan_files WHERE file_id = %s::uuid", (file_id,))
        skipped.append({"filename": filename, "reason": reason})
    conn.commit()
    cur.close()
    return kept, skipped


class CheckIn(BaseModel):
    sides: Optional[Literal["reverse", "same"]] = None     # how a one-sided scanner's second pass came out


@router.post("/scan-batches/{batch_id}/check")
async def check_batch(batch_id: UUID, background: BackgroundTasks, body: Optional[CheckIn] = None,
                      actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    """Read the codes of the files that are in, and report whose papers are here and what is missing. No model is
    called and nothing is graded; more files may be added. Poll the batch until it is ``open`` again."""
    batch = _batch_for(conn, str(batch_id), actor)
    if batch["status"] not in COLLECTING:
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    cur = conn.cursor()
    if body and body.sides:
        cur.execute("UPDATE scan_batches SET sides = %s WHERE batch_id = %s::uuid", (body.sides, str(batch_id)))
    cur.execute("UPDATE scan_batches SET status = 'checking', heartbeat_at = NOW() "
                "WHERE batch_id = %s::uuid AND status = 'open' RETURNING batch_id", (str(batch_id),))
    won = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if won:                                  # one already running takes in what was added since it began
        background.add_task(scan_check.check_batch, str(batch_id))
    return {"batch_id": str(batch_id), "status": "checking"}


class NoCodesIn(BaseModel):
    no_codes: bool


@router.put("/scan-batches/{batch_id}/no-codes")
def set_no_codes(batch_id: UUID, body: NoCodesIn, background: BackgroundTasks,
                 teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher says this stack is not Lulia sheets (a publisher's, or a worksheet of their own), or takes it
    back. While it is said, a page is given the quick look only: a whole Lulia code is still read, but a page
    without one is not searched for a damaged code or for Lulia's corner marks, which is nearly all of the wait
    on such a stack. It may be said while the stack is being read, and the pages still to come get the quick
    look. Taken back, a file that got only the quick look is read again in full. SYNC."""
    batch = _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    if batch["status"] not in COLLECTING:
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    cur = conn.cursor()
    cur.execute("UPDATE scan_batches SET no_codes = %s WHERE batch_id = %s::uuid", (True if body.no_codes else None, str(batch_id)))
    again = False
    if not body.no_codes:
        cur.execute("SELECT 1 FROM scan_files WHERE batch_id = %s::uuid AND reading->>'quick' = 'true' LIMIT 1", (str(batch_id),))
        if cur.fetchone():                   # a check already running reads them again itself (scan_check.check_batch)
            cur.execute("UPDATE scan_batches SET status = 'checking', heartbeat_at = NOW() "
                        "WHERE batch_id = %s::uuid AND status = 'open' RETURNING batch_id", (str(batch_id),))
            again = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if again:
        background.add_task(scan_check.check_batch, str(batch_id))
    return {"batch_id": str(batch_id), "no_codes": body.no_codes,
            "status": "checking" if again else batch["status"]}


@router.get("/scan-batches/{batch_id}/plain-sheets")
def plain_sheets(batch_id: UUID, class_id: Optional[UUID] = None, teacher_id: str = Depends(require_teacher),
                 conn=Depends(get_db)):
    """The sheets a stack's copies printed without codes can be graded as, the class's own first, each with
    ``ready`` and why not; and the teacher's classes to choose from."""
    batch = _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    choice = plain_pages.chosen(batch) or {}
    if class_id:
        _assert_class_owner(conn, str(class_id), teacher_id)
    near = str(class_id) if class_id else choice.get("class_id") or batch.get("class_id")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT class_id::text, name FROM classes WHERE teacher_id = %s::uuid AND archived_at IS NULL "
                "ORDER BY name", (teacher_id,))
    classes = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"sheets": plain_pages.sheet_choices(conn, teacher_id, near), "classes": classes, "chosen": choice or None}


class PlainIn(BaseModel):
    assignment_id: Optional[UUID] = None     # None: the pages with no code are not graded
    class_id: Optional[UUID] = None


@router.put("/scan-batches/{batch_id}/plain")
def choose_plain(batch_id: UUID, body: PlainIn, background: BackgroundTasks, teacher_id: str = Depends(require_teacher),
                 conn=Depends(get_db)):
    """Say which sheet a stack's pages with no code are, and for which class, then look at the stack again. Lulia
    lines each page up with the sheet's own pages and grades only what lines up exactly; whose paper each is stays
    the teacher's to say. SYNC: a sheet that cannot be graded this way is refused with why."""
    batch = _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    if batch["status"] == "checking":
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    if batch["status"] != "open":
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    plain = None
    if body.assignment_id:
        aid = str(body.assignment_id)
        _assert_assignment_owner(conn, aid, teacher_id)
        if batch.get("assignment_id") and batch["assignment_id"] != aid:
            raise HTTPException(status_code=409, detail="This stack is for another sheet. Start a new stack for these copies.")
        row = plain_pages.sheet_row(conn, aid)
        reason = plain_pages.why_not(row) if row else "That sheet is not in Lulia any more."
        if reason:
            raise HTTPException(status_code=422, detail=reason)
        class_id = str(body.class_id) if body.class_id else (row.get("class_id") or scan_ingest._only_class(conn, teacher_id))
        if not class_id:
            raise HTTPException(status_code=422, detail="Say which class these copies are from.")
        _assert_class_owner(conn, class_id, teacher_id)
        plain = {"assignment_id": aid, "class_id": class_id}
    cur = conn.cursor()
    cur.execute("UPDATE scan_batches SET plain = %s, status = 'checking', heartbeat_at = NOW() "
                "WHERE batch_id = %s::uuid AND status = 'open' RETURNING batch_id",
                (Json(plain) if plain else None, str(batch_id)))
    won = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if not won:
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    background.add_task(scan_check.check_batch, str(batch_id))
    return {"batch_id": str(batch_id), "status": "checking", "plain": plain}


class MakeSheetIn(BaseModel):
    class_id: Optional[UUID] = None


@router.post("/scan-batches/{batch_id}/plain/make-sheet")
def make_plain_sheet(batch_id: UUID, body: MakeSheetIn, background: BackgroundTasks,
                     teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A worksheet Lulia did not make, with no blank copy to upload: make it from the stack's own pages (Phase
    189). Every copy has the same print and different writing, so what most copies share is the blank sheet
    (``stack_blank``, no model). It is then read like any uploaded worksheet and chosen for these pages; the
    teacher still checks its key and shows where names are written before anything is graded. Poll the batch."""
    batch = _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    if batch["status"] == "checking":
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    if batch["status"] != "open":
        raise HTTPException(status_code=409, detail="This batch is already being read.")
    if batch.get("assignment_id"):
        raise HTTPException(status_code=409, detail="This stack is for another sheet. Start a new stack for these copies.")
    uncoded = (batch.get("checked") or {}).get("uncoded") or {}
    if not uncoded.get("pages"):
        raise HTTPException(status_code=409, detail="Every page of this stack has a Lulia code already.")
    class_id = str(body.class_id) if body.class_id else scan_ingest._only_class(conn, teacher_id)
    if not class_id:
        raise HTTPException(status_code=422, detail="Say which class these copies are from.")
    _assert_class_owner(conn, class_id, teacher_id)
    cur = conn.cursor()
    cur.execute("UPDATE scan_batches SET plain = %s, status = 'checking', heartbeat_at = NOW() "
                "WHERE batch_id = %s::uuid AND status = 'open' RETURNING batch_id",
                (Json({"making": True, "class_id": class_id}), str(batch_id)))
    won = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if not won:
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    background.add_task(stack_blank.make_for_batch, str(batch_id))
    return {"batch_id": str(batch_id), "status": "checking", "plain": {"making": True, "class_id": class_id}}


class CompleteIn(BaseModel):
    assignment_id: Optional[UUID] = None     # grade this sheet only; a page of any other is held
    sides: Optional[Literal["reverse", "same"]] = None


@router.post("/scan-batches/{batch_id}/complete")
async def complete_batch(batch_id: UUID, background: BackgroundTasks, body: Optional[CompleteIn] = None,
                         actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    """The stack is in: read it and grade it in the background. Poll the batch."""
    batch = _batch_for(conn, str(batch_id), actor)
    if body and body.assignment_id:
        _assert_assignment_owner(conn, str(body.assignment_id), actor["teacher_id"])
    if batch["status"] == "processing":
        return {"batch_id": str(batch_id), "status": "processing"}
    if batch["status"] == "checking":
        raise HTTPException(status_code=409, detail="Lulia is still reading these files. Try again in a moment.")
    if batch["status"] == "done":
        raise HTTPException(status_code=409, detail="This batch has already been graded.")
    count, skipped = await asyncio.to_thread(_drop_unusable_files, conn, str(batch_id))
    if not count:
        detail = "Add at least one scan first."
        if any(s["reason"] == "too_large" for s in skipped):
            detail = "Every file was larger than 80 MB. Scan the stack in smaller parts."
        raise HTTPException(status_code=409, detail=detail)
    cur = conn.cursor()
    # One caller wins: a second click cannot start the same stack twice.
    cur.execute("UPDATE scan_batches SET status = 'processing', heartbeat_at = NOW(), checked = NULL, "
                "assignment_id = COALESCE(%s::uuid, assignment_id), sides = COALESCE(%s, sides) "
                "WHERE batch_id = %s::uuid AND status IN ('open', 'failed') RETURNING batch_id",
                (str(body.assignment_id) if body and body.assignment_id else None, body.sides if body else None,
                 str(batch_id)))
    won = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if not won:
        return {"batch_id": str(batch_id), "status": "processing"}
    background.add_task(scan_ingest.process_batch, str(batch_id))
    return {"batch_id": str(batch_id), "status": "processing", "files": count, "skipped": skipped}


class ResolveClassIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)
    class_id: UUID


@router.post("/scan-batches/{batch_id}/resolve-class")
async def resolve_class(batch_id: UUID, body: ResolveClassIn, background: BackgroundTasks,
                        teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """An old master stack has no class on it: the teacher says which, and it is graded."""
    _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    _assert_class_owner(conn, str(body.class_id), teacher_id)
    cur = conn.cursor()
    cur.execute(
        "UPDATE scan_batches SET status = 'processing', heartbeat_at = NOW() "
        "WHERE batch_id = %s::uuid AND status = 'done' AND EXISTS (SELECT 1 FROM scan_pages p "
        "WHERE p.batch_id = %s::uuid AND p.code = %s AND p.status = 'needs_class') RETURNING batch_id",
        (str(batch_id), str(batch_id), body.code),
    )
    won = cur.fetchone() is not None
    conn.commit()
    cur.close()
    if not won:
        raise HTTPException(status_code=409, detail="Nothing in this stack is waiting for that class.")
    background.add_task(scan_ingest.resolve_class, str(batch_id), body.code, str(body.class_id))
    return {"batch_id": str(batch_id), "status": "processing"}


def _batch_view(conn, batch: dict, *, for_device: bool) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    out = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in batch.items()
           if k not in ("teacher_id",)}
    cur.execute("SELECT file_id::text, filename, reading IS NOT NULL AS read FROM scan_files WHERE batch_id = %s::uuid "
                "ORDER BY seq, created_at", (batch["batch_id"],))
    listed = [dict(r) for r in cur.fetchall()]
    out["files"] = len(listed)
    if for_device:          # a device learns counts, never names or scores
        out.pop("checked", None)
        cur.close()
        return out
    out["file_list"] = listed
    cur.execute(
        """SELECT s.submission_id::text, s.assignment_id::text, s.student_id::text, s.student_name, s.status,
                  s.approved_at, s.class_id::text AS class_id, cl.name AS class_name, a.title AS assignment_title,
                  COALESCE(SUM(g.points_earned), 0) AS earned, COALESCE(SUM(g.points_possible), 0) AS possible,
                  (SELECT MIN(p.note) FROM scan_pages p WHERE p.submission_id = s.submission_id) AS note,
                  (SELECT MIN(p.seq) FROM scan_pages p WHERE p.submission_id = s.submission_id) AS first_seq,
                  (SELECT MIN(p.name_key) FROM scan_pages p WHERE p.submission_id = s.submission_id) AS name_key,
                  EXISTS (SELECT 1 FROM scan_pages p WHERE p.submission_id = s.submission_id
                          AND p.code = %s) AS plain
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           LEFT JOIN classes cl ON cl.class_id = s.class_id
           LEFT JOIN grades g ON g.submission_id = s.submission_id
           WHERE s.submission_id IN (SELECT submission_id FROM scan_pages WHERE batch_id = %s::uuid
                                     AND submission_id IS NOT NULL)
           GROUP BY s.submission_id, a.title, cl.name ORDER BY first_seq""",
        (plain_pages.PLAIN, batch["batch_id"]),
    )
    copies = []
    for r in cur.fetchall():
        earned, possible = float(r["earned"]), float(r["possible"])
        name_picture = None
        if r["name_key"]:                    # the teacher's alone, to say whose a copy printed without codes is
            try:
                name_picture = storage.presigned_get(scan_ingest.scans_bucket(), r["name_key"], expires=900)
            except Exception:  # noqa: BLE001 - the paper is still shown without it
                name_picture = None
        copies.append({"submission_id": r["submission_id"], "assignment_id": r["assignment_id"],
                       "assignment_title": r["assignment_title"], "student_id": r["student_id"],
                       "student_name": r["student_name"], "status": r["status"], "note": r["note"],
                       "class_id": r["class_id"], "class_name": r["class_name"],
                       "review_state": grade_review.review_state(r["status"], r["approved_at"]),
                       "earned": round(earned, 1), "possible": round(possible, 1),
                       "percentage": round(earned / possible * 100, 1) if possible else None,
                       "plain": bool(r["plain"]), "name_picture": name_picture,
                       # its student is the name Lulia read on it (Phase 189): shown beside the picture, to check
                       "read_name": bool(r["plain"] and r["student_id"] and name_reader.READ in (r["note"] or ""))})
    out["copies"] = copies
    cur.execute(
        "SELECT p.seq, p.status, p.note, p.code, p.page_number, p.file_page, f.filename FROM scan_pages p "
        "LEFT JOIN scan_files f ON f.file_id = p.file_id WHERE p.batch_id = %s::uuid "
        "AND p.status NOT IN ('matched', 'blank', 'replaced', 'needs_class', 'left_out') ORDER BY p.seq",
        (batch["batch_id"],),
    )
    out["problems"] = [dict(r) for r in cur.fetchall()]
    out["problem_groups"] = scan_check.group_problems(out["problems"])
    # Old master copies with no class on them, waiting for the teacher to say which.
    cur.execute(
        """SELECT p.code, a.title, a.class_id::text AS suggested_class_id,
                  COUNT(*) FILTER (WHERE p.page_number = 1) AS copies
           FROM scan_pages p LEFT JOIN assignments a ON a.assignment_id = p.assignment_id
           WHERE p.batch_id = %s::uuid AND p.status = 'needs_class'
           GROUP BY p.code, a.title, a.class_id ORDER BY a.title""",
        (batch["batch_id"],),
    )
    out["held"] = [dict(r) for r in cur.fetchall()]
    # Papers printed without codes the teacher said are none of their students' (Phase 188).
    cur.execute("SELECT COUNT(*) FILTER (WHERE page_number = 1) AS papers FROM scan_pages "
                "WHERE batch_id = %s::uuid AND status = 'left_out'", (batch["batch_id"],))
    out["left_out"] = int((cur.fetchone() or {}).get("papers") or 0)
    # Copies of this stack that a later scan took the place of: not graded here any more, and not missing.
    cur.execute("SELECT DISTINCT student_id::text AS student_id FROM scan_pages WHERE batch_id = %s::uuid "
                "AND status = 'replaced'", (batch["batch_id"],))
    rescanned = {r["student_id"] for r in cur.fetchall()}
    out["rescanned_later"] = len(rescanned)
    # A stack can hold several classes. Each is reported with who is missing from it.
    cur.execute(
        """SELECT DISTINCT class_id FROM (
               SELECT s.class_id::text AS class_id FROM submissions s
               WHERE s.submission_id IN (SELECT submission_id FROM scan_pages WHERE batch_id = %s::uuid
                                         AND submission_id IS NOT NULL)
               UNION ALL
               SELECT COALESCE(c.class_id::text, %s) FROM scan_pages p JOIN sheet_codes c ON c.code = p.code
               WHERE p.batch_id = %s::uuid AND p.status IN ('matched', 'replaced', 'failed', 'duplicate', 'orphan')
           ) x WHERE class_id IS NOT NULL""",
        (batch["batch_id"], batch.get("class_id"), batch["batch_id"]),
    )
    class_ids = sorted(r["class_id"] for r in cur.fetchall())
    names: dict[str, str] = {}
    if class_ids:
        cur.execute("SELECT class_id::text, name FROM classes WHERE class_id = ANY(%s::uuid[])", (class_ids,))
        names = {r["class_id"]: r["name"] for r in cur.fetchall()}
    out["classes"], out["missing"] = [], []
    if batch["status"] == "done":
        seen = {c["student_id"] for c in copies if c["student_id"]} | {s for s in rescanned if s}
        size = 0
        # Copies printed without codes are nobody's until the teacher says, and may be any of their classes'
        # (Phase 188): until every one is named, nobody in the stack is missing.
        any_unnamed = any(c["plain"] and not c["student_id"] for c in copies)
        for class_id in class_ids:
            students = sheet_codes.roster(conn, class_id)
            unnamed = sum(1 for c in copies if c["class_id"] == class_id and c["plain"] and not c["student_id"])
            missing = [] if any_unnamed else [
                {"student_id": s["student_id"], "label": sheet_codes.student_label(s), "class_id": class_id}
                for s in students if s["student_id"] not in seen]
            size += len(students)
            out["missing"] += missing
            out["classes"].append({"class_id": class_id, "name": names.get(class_id), "roster_size": len(students),
                                   "copies": sum(1 for c in copies if c["class_id"] == class_id), "missing": missing,
                                   "unnamed": unnamed})
        if class_ids:
            out["roster_size"] = size
    cur.close()
    return out


@router.get("/scan-batches/{batch_id}")
async def get_batch(batch_id: UUID, request: Request, actor: dict = Depends(scan_actor), conn=Depends(get_db)):
    batch = _batch_for(conn, str(batch_id), actor)
    if actor["device_id"]:
        return _batch_view(conn, batch, for_device=True)
    with private_files.on_behalf_of(request, actor["teacher_id"]):
        return _batch_view(conn, batch, for_device=False)


@router.get("/scan-batches")
async def list_batches(limit: int = 20, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT batch_id::text, class_id::text, source, status, summary, created_at FROM scan_batches "
        "WHERE teacher_id = %s::uuid ORDER BY created_at DESC LIMIT %s",
        (teacher_id, max(1, min(limit, 100))),
    )
    items = [{**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in cur.fetchall()]
    cur.close()
    return {"items": items}


@router.post("/scan-batches/{batch_id}/approve-clean")
async def approve_clean(batch_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Approve the papers of this stack that have nothing flagged. The teacher asked
    for this by name; anything that needs them stays where it is."""
    _batch_for(conn, str(batch_id), {"teacher_id": teacher_id, "device_id": None})
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT DISTINCT s.submission_id::text AS submission_id FROM submissions s
           JOIN scan_pages p ON p.submission_id = s.submission_id
           WHERE p.batch_id = %s::uuid AND s.status = 'graded' AND s.approved_at IS NULL""",
        (str(batch_id),),
    )
    ids = [r["submission_id"] for r in cur.fetchall()]
    approved, skipped = 0, 0
    for submission_id in ids:
        try:
            grade_review.approve(cur, submission_id, teacher_id)
            conn.commit()
            approved += 1
        except grade_review.NotReady:
            conn.rollback()
            skipped += 1
    cur.close()
    lulia_watchers.touch_quietly(conn, teacher_id)
    return {"batch_id": str(batch_id), "approved": approved, "skipped": skipped}


class AssignStudentIn(BaseModel):
    student_id: UUID


def _paper_for(cur, submission_id: str, teacher_id: str) -> dict:
    """A paper of this teacher's, with whether it was printed without codes."""
    cur.execute(
        """SELECT s.submission_id::text, s.student_id::text, s.class_id::text, s.approved_at, a.teacher_id::text,
                  s.student_name, s.submission_method,
                  EXISTS (SELECT 1 FROM scan_pages p WHERE p.submission_id = s.submission_id AND p.code = %s) AS plain
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE s.submission_id = %s::uuid""",
        (plain_pages.PLAIN, submission_id),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(status_code=404, detail="Submission not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])
    return dict(row)


@router.put("/submissions/{submission_id}/student")
async def assign_student(submission_id: UUID, body: AssignStudentIn, teacher_id: str = Depends(require_teacher),
                         conn=Depends(get_db)):
    """Say whose paper a scanned copy is, when its class number could not be read or it has no code. The paper goes
    to its student's class: a copy printed without codes may be any of the teacher's students, because one stack can
    hold two classes (Phase 188), while the page offers a coded copy only its code's class (decision 39)."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    paper = _paper_for(cur, str(submission_id), teacher_id)
    if paper["approved_at"]:
        cur.close()
        raise HTTPException(status_code=409, detail="This paper is approved. Reopen it to say whose it is.")
    cur.execute(
        "SELECT st.student_id::text, st.class_id::text, st.class_number, st.display_name, c.teacher_id FROM students st "
        "JOIN classes c ON c.class_id = st.class_id WHERE st.student_id = %s::uuid",
        (str(body.student_id),),
    )
    student = cur.fetchone()
    if not student:
        cur.close()
        raise HTTPException(status_code=404, detail="Student not found")
    assert_owner_or_403(teacher_id, student["teacher_id"])
    out = _give_paper(cur, str(submission_id), paper, dict(student))
    conn.commit()
    cur.close()
    lulia_watchers.touch_quietly(conn, teacher_id)
    return out


def _give_paper(cur, submission_id: str, paper: dict, student: dict) -> dict:
    """The paper is this student's, in their class. The caller commits."""
    label = sheet_codes.student_label(student)
    cur.execute("UPDATE submissions SET student_id = %s::uuid, student_name = %s, class_id = %s::uuid "
                "WHERE submission_id = %s::uuid",
                (student["student_id"], label, student["class_id"], submission_id))
    cur.execute("UPDATE scan_pages SET student_id = %s::uuid WHERE submission_id = %s::uuid",
                (student["student_id"], submission_id))
    grade_review.named(cur, submission_id)
    cur.execute("SELECT s.status, s.approved_at, s.class_id::text, c.name AS class_name FROM submissions s "
                "LEFT JOIN classes c ON c.class_id = s.class_id WHERE s.submission_id = %s::uuid", (submission_id,))
    after = cur.fetchone()
    return {"submission_id": submission_id, "student_id": student["student_id"], "student_name": label,
            "class_id": after["class_id"], "class_name": after["class_name"],
            "moved": bool(paper["class_id"] and after["class_id"] != paper["class_id"]),
            "status": after["status"], "review_state": grade_review.review_state(after["status"], after["approved_at"])}


CLASSROOM_ONLY = "Only a paper from Google Classroom comes with its student's name. Choose whose paper it is."


@router.post("/submissions/{submission_id}/add-student")
async def add_paper_student(submission_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A paper graded from Google Classroom whose student is not on the class list yet (2026-12-09): Classroom gave
    the name, so on the teacher's press it goes on the paper's class list the way Update from Google Classroom puts a
    name there (``class_list.add_name``), and the paper is theirs. Nothing else on the list moves (decision 79), and
    a name already on it is that student."""
    from src.lms_agents.crews.grading_crew import TYPED_METHOD

    cur = conn.cursor(cursor_factory=RealDictCursor)
    paper = _paper_for(cur, str(submission_id), teacher_id)
    refusal = None
    if paper["approved_at"]:
        refusal = "This paper is approved. Reopen it to say whose it is."
    elif paper["student_id"]:
        refusal = "This paper already has a student."
    elif paper["submission_method"] != TYPED_METHOD or not paper["class_id"] or not (paper["student_name"] or "").strip():
        refusal = CLASSROOM_ONLY
    if refusal:
        cur.close()
        raise HTTPException(status_code=409, detail=refusal)
    _assert_class_owner(conn, paper["class_id"], teacher_id)
    try:
        student = class_list.add_name(cur, paper["class_id"], paper["student_name"])
        out = _give_paper(cur, str(submission_id), paper, student)
        conn.commit()
    except class_list.ClassListError as exc:
        conn.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    lulia_watchers.touch_quietly(conn, teacher_id)
    return {**out, "added": student["added"]}


LEFT_OUT_NOTE = "You left this paper out: it is not one of your students'."


@router.post("/submissions/{submission_id}/leave-out")
async def leave_out(submission_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A paper printed without codes that is none of the teacher's students' (a stack can hold another class's
    papers): its marks go, and its pages stay in their stack, unread, with why (Phase 188). Only a paper with no
    code, no name and no approval; anything else is the teacher's to review."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    paper = _paper_for(cur, str(submission_id), teacher_id)
    if not paper["plain"] or paper["student_id"] or paper["approved_at"]:
        cur.close()
        raise HTTPException(status_code=409, detail="Only a paper with no code and no name can be left out.")
    from src.lms_agents.crews.grading_crew import delete_submission
    cur.execute("UPDATE scan_pages SET submission_id = NULL, status = 'left_out', note = %s "
                "WHERE submission_id = %s::uuid", (LEFT_OUT_NOTE, str(submission_id)))
    delete_submission(cur, str(submission_id))
    conn.commit()
    cur.close()
    lulia_watchers.touch_quietly(conn, teacher_id)
    return {"submission_id": str(submission_id), "left_out": True}


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------
class DeviceIn(BaseModel):
    name: Optional[str] = Field(None, max_length=60)


class PairIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)


@router.post("/scan-devices")
async def add_device(body: DeviceIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Start pairing a scanner: returns a six-digit code good for 15 minutes."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    device_id = str(uuid4())
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scan_devices (device_id, teacher_id, name, pairing_code, pairing_expires) "
        f"VALUES (%s::uuid, %s::uuid, %s, %s, NOW() + INTERVAL '{PAIRING_MINUTES} minutes')",
        (device_id, teacher_id, (body.name or "Lulia Scan").strip(), code),
    )
    conn.commit()
    cur.close()
    return {"device_id": device_id, "pairing_code": code, "expires_in_minutes": PAIRING_MINUTES}


@router.post("/scan-devices/pair")
async def pair_device(body: PairIn, conn=Depends(get_db)):
    """The scanner trades the code for its token. The code works once; the token
    is shown once and only its hash is kept."""
    cur = conn.cursor()
    token = secrets.token_urlsafe(32)
    cur.execute("SELECT security.pair_device(%s,%s)::text", (body.code.strip(), _hash(token)))
    row = cur.fetchone()
    conn.commit()
    cur.close()
    if not row or not row[0]:
        raise HTTPException(status_code=404, detail="That pairing code is wrong or has run out.")
    return {"device_id": row[0], "token": token}


@router.get("/scan-devices")
async def list_devices(teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT device_id::text, name, (token_hash IS NOT NULL) AS paired, revoked, paired_at, last_seen_at "
        "FROM scan_devices WHERE teacher_id = %s::uuid ORDER BY created_at DESC",
        (teacher_id,),
    )
    items = [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(r).items()} for r in cur.fetchall()]
    cur.close()
    return {"items": items}


@router.delete("/scan-devices/{device_id}")
async def revoke_device(device_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT teacher_id FROM scan_devices WHERE device_id = %s::uuid", (str(device_id),))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(status_code=404, detail="Device not found")
    assert_owner_or_403(teacher_id, row[0])
    cur.execute("UPDATE scan_devices SET revoked = true, pairing_code = NULL WHERE device_id = %s::uuid",
                (str(device_id),))
    conn.commit()
    cur.close()
    return {"device_id": str(device_id), "revoked": True}
