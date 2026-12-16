"""Access to the prebuilt worksheet library bucket (s3://lulia-worksheets).

The library bucket is private and lives in Lulia's AWS account; it is NOT the
app's MinIO/S3 object store (tools/storage.py). Teachers never get a public
URL into it: previews and downloads use short-lived presigned GETs, and "Use"
copies the student-safe objects into the app's own generated bucket through
tools/storage.py, exactly like generated assignments.

Config (see .env.example):
    WORKSHEET_LIBRARY_BUCKET        default lulia-worksheets; empty string disables the feature
    WORKSHEET_LIBRARY_PRESIGN_TTL   seconds, default 900
    AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_REGION   the lulia-dev IAM user
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
import re
from datetime import date
from functools import lru_cache
from typing import Any, Optional
from uuid import uuid4

log = logging.getLogger(__name__)

DEFAULT_BUCKET = "lulia-worksheets"
SOURCE = "lulia_worksheet_library"          # prebuilt_activities.source for library rows
ASSIGNMENT_SOURCE = "worksheet_library"     # assignments.file_paths.source for teacher copies
WORKSHEET_TYPES = ("worksheet_lesson", "worksheet_review", "worksheet_quiz", "unit_test")

# Standard codes arrive in several spellings: the catalog stores the short form
# teachers use ("3.NF.A.2", "RL.3.1", "3-ESS3-1") while the standards table and
# the planner's LLM output often carry the Common Core prefix
# ("CCSS.Math.Content.3.NF.A.2") or a sub-standard ("3.NF.A.2a", "3.NF.A.2.a").
_CODE_PREFIXES = ("CCSS.Math.Content.", "CCSS.ELA-Literacy.", "CCSS.Math.", "CCSS.ELA.", "CCSS.")
_SUB_STANDARD_RE = re.compile(r"^(.*\d)\.?([a-z])$")
# NGSS performance expectations: the catalog spells them 3-ESS3-1 / MS-LS1-4 / K-PS2-1,
# some state frameworks use dots (3.ESS3.1). Both spellings should find the same sheet.
_NGSS_RE = re.compile(r"^(K|\d{1,2}|MS|HS|\d-\d)[.-]([A-Z]{2,4}\d)[.-](\d+)$", re.IGNORECASE)

# Class subjects as teachers type them -> the four shelf names in the catalog.
SUBJECT_ALIASES = {
    "math": "Math", "mathematics": "Math",
    "ela": "ELA", "english": "ELA", "english language arts": "ELA", "reading": "ELA", "writing": "ELA",
    "language arts": "ELA", "literacy": "ELA",
    "science": "Science",
    "social studies": "Social Studies", "history": "Social Studies", "social science": "Social Studies",
}


def normalize_standard_code(code: str) -> str:
    """Short form of a standard code: prefix stripped, whitespace trimmed."""
    c = (code or "").strip()
    for prefix in _CODE_PREFIXES:
        if c.lower().startswith(prefix.lower()):
            c = c[len(prefix):]
            break
    return c


def candidate_codes(codes) -> list[str]:
    """Every spelling worth matching against ``prebuilt_activities.standards``:
    the code as given, its short form, and the parent of a sub-standard
    (``3.NF.A.2a`` also tries ``3.NF.A.2``). Order preserved, duplicates removed."""
    out: list[str] = []
    for raw in codes or []:
        if not raw:
            continue
        for variant in (str(raw).strip(), normalize_standard_code(str(raw))):
            if variant and variant not in out:
                out.append(variant)
            m = _SUB_STANDARD_RE.match(variant)
            if m and m.group(1) not in out:
                out.append(m.group(1))
            ngss = _NGSS_RE.match(variant)
            if ngss:
                dashed = f"{ngss.group(1).upper()}-{ngss.group(2).upper()}-{ngss.group(3)}"
                if dashed not in out:
                    out.append(dashed)
    return out


def library_subjects(subject: Optional[str]) -> list[str]:
    """Catalog subject names that count as a match for a class subject."""
    if not subject:
        return []
    canon = SUBJECT_ALIASES.get(subject.strip().lower())
    return [subject] if canon is None or canon == subject else [subject, canon]


def bucket_name() -> str:
    return os.environ.get("WORKSHEET_LIBRARY_BUCKET", DEFAULT_BUCKET).strip()


def presign_ttl() -> int:
    try:
        return max(60, int(os.environ.get("WORKSHEET_LIBRARY_PRESIGN_TTL", "900")))
    except ValueError:
        return 900


def is_configured() -> bool:
    """True when a bucket and the Lulia AWS keys are present."""
    return bool(bucket_name() and os.environ.get("AWS_ACCESS_KEY_ID") and os.environ.get("AWS_SECRET_ACCESS_KEY"))


@lru_cache(maxsize=1)
def _client():
    import boto3  # lazy: the host may not have it, the api container does
    from botocore.config import Config

    # SigV4 is mandatory for buckets created after 2020; without this botocore
    # falls back to SigV2-style presigned URLs in us-east-1, which the bucket rejects.
    return boto3.client(
        "s3",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


def reset_client() -> None:
    """Drop the cached client (tests swap credentials / stub boto3)."""
    _client.cache_clear()


def guess_content_type(key: str) -> str:
    ctype, _ = mimetypes.guess_type(key)
    if key.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return ctype or "application/octet-stream"


def presign_get(key: str, ttl: Optional[int] = None, *, download_name: Optional[str] = None) -> str:
    """Short-lived GET URL for one library object. ``download_name`` forces a
    Content-Disposition attachment so browsers save instead of render."""
    params = {"Bucket": bucket_name(), "Key": key, "ResponseContentType": guess_content_type(key)}
    if download_name:
        safe = download_name.replace('"', "")
        params["ResponseContentDisposition"] = f'attachment; filename="{safe}"'
    return _client().generate_presigned_url("get_object", Params=params, ExpiresIn=ttl or presign_ttl())


def head(key: str) -> Optional[dict]:
    """Object metadata, or None when it does not exist."""
    try:
        meta = _client().head_object(Bucket=bucket_name(), Key=key)
    except Exception as exc:  # botocore ClientError 404 or network
        log.info("worksheet_library.head miss %s: %s", key, exc)
        return None
    return {"size": meta.get("ContentLength"), "content_type": meta.get("ContentType"), "etag": meta.get("ETag")}


def get_bytes(key: str) -> bytes:
    obj = _client().get_object(Bucket=bucket_name(), Key=key)
    return obj["Body"].read()


def copy_to_generated(key: str, dest_key: str, *, content_type: Optional[str] = None) -> str:
    """Copy one library object into the app's generated bucket and return its
    public URL (the same place generated assignment files live)."""
    from src.lms_agents.tools import storage

    data = get_bytes(key)
    bucket = os.environ.get("S3_BUCKET_GENERATED", "lulia-generated")
    storage.put_bytes(bucket, dest_key, data, content_type or guess_content_type(key))
    return storage.public_url(bucket, dest_key)


# ---------------------------------------------------------------------------
# Use: copy the student-safe files and create the teacher's own assignment
# ---------------------------------------------------------------------------

class LibraryCopyError(RuntimeError):
    """The library bucket could not be read or the generated bucket written."""


def safe_filename(title: str, suffix: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", title or "").strip("_") or "worksheet"
    return f"{base[:80]}{suffix}"


def source_items(row: dict[str, Any]) -> Optional[list[dict[str, Any]]]:
    """Items from the worksheet's structured source JSON (``n, q, type, opts, ans,
    pts``), or None when the sheet has no source file (older ELA/Math batches)."""
    key = ((row.get("content") or {}).get("s3") or {}).get("source_json")
    if not key:
        return None
    try:
        data = json.loads(get_bytes(key).decode("utf-8"))
    except Exception as exc:
        log.warning("source json unavailable for %s: %s", key, exc)
        return None
    return [item for item in (data.get("items") or []) if isinstance(item, dict)]


def source_document(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    """The whole structured source JSON of a sheet (code, title, intro, items),
    or None when the batch has no source file."""
    key = ((row.get("content") or {}).get("s3") or {}).get("source_json")
    if not key:
        return None
    try:
        data = json.loads(get_bytes(key).decode("utf-8"))
    except Exception as exc:
        log.warning("source json unavailable for %s: %s", key, exc)
        return None
    return data if isinstance(data, dict) else None


_TAG_RE = re.compile(r"<[^>]+>")


def _plain(text) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", str(text or ""))).strip()


def _label_of(opt) -> str:
    # picture / matching options are [svg, label] pairs; text options are strings
    if isinstance(opt, (list, tuple)) and len(opt) == 2:
        return _plain(opt[1])
    return _plain(opt)


def content_json_from_source(row: dict[str, Any], data: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
    """The sheet's source JSON in the Content Agent's shape (chat-first Phase 4),
    so a shelf copy can be refined like a generated sheet: title, instructions,
    questions [{question_number, question_text, answer, difficulty, standard_code,
    question_type, options?}]. Drawn art and photos do not convert (the refined
    copy re-renders through the Lulia templates without them); items with no
    question text (pure art) are skipped. None when the batch has no source."""
    data = data if data is not None else source_document(row)
    if not data:
        return None
    code = data.get("code") or ((data.get("codes") or [None])[0]) or ((row.get("standards") or [None])[0])
    questions = []
    for item in data.get("items") or []:
        if not isinstance(item, dict) or not _plain(item.get("q")):
            continue
        q: dict[str, Any] = {
            "question_number": len(questions) + 1,
            "question_text": _plain(item.get("q")),
            "answer": _plain(item.get("ans")) if item.get("ans") not in (None, "", []) else "(open response)",
            "difficulty": "medium",
            "standard_code": code,
            "question_type": item.get("type") or "short_answer",
        }
        if item.get("opts"):
            q["options"] = [_label_of(o) for o in item["opts"]]
        if item.get("left") and item.get("right"):
            q["options"] = [_label_of(o) for o in item["left"]]
            q["match_to"] = [_label_of(o) for o in item["right"]]
        if item.get("hint"):
            q["explanation"] = _plain(item["hint"])
        questions.append(q)
    if not questions:
        return None
    content = (row.get("content") or {})
    return {
        "title": _plain(data.get("title") or content.get("title") or row.get("lesson_title") or "Worksheet"),
        "instructions": _plain(data.get("intro")) or "Show your thinking.",
        "questions": questions,
        "scaffolds": {},
        "source": ASSIGNMENT_SOURCE,
    }


def answer_key_from_source(row: dict[str, Any]) -> Optional[list[dict[str, Any]]]:
    """Answer key shaped for ``assignments.answer_key`` (None when no source JSON)."""
    items = source_items(row)
    if items is None:
        return None
    return [
        {"n": item.get("n"), "question": item.get("q"), "answer": item.get("ans"), "points": item.get("pts", 1)}
        for item in items
    ]


def questions_from_items(items: Optional[list[dict[str, Any]]]) -> Optional[list[dict[str, Any]]]:
    """Student-facing items shaped like generated ``assignments.questions`` (no art,
    no answers) so the quality gate and assignment pages can read them."""
    if items is None:
        return None
    out = []
    for i, item in enumerate(items, start=1):
        q = {"question_number": item.get("n") or i, "question_text": item.get("q") or "",
             "question_type": item.get("type") or "short_answer", "points": item.get("pts", 1)}
        if item.get("opts"):
            q["options"] = item.get("opts")
        out.append(q)
    return out


def attach_worksheet_as_assignment(
    conn,
    row: dict[str, Any],
    teacher_id: str,
    class_id: Optional[str],
    *,
    plan_id: Optional[str] = None,
    work_order_id: Optional[str] = None,
    day: Optional[str] = None,
    assigned_date: Optional[date] = None,
    title: Optional[str] = None,
) -> dict[str, Any]:
    """Turn one library row into a complete assignment owned by ``teacher_id``.

    Copies the student HTML (and PDF when present) into
    ``lulia-generated/worksheets/{assignment_id}/`` and inserts the ``assignments``
    row (``output_template_id='worksheet'``, ``status='complete'``, the sheet's
    standards, the answer key from the source JSON, ``file_paths`` pointing at the
    teacher's copy with ``source='worksheet_library'``). Used by
    ``POST /prebuilt-worksheets/{id}/use`` and by the Planner's library-first path,
    so both create identical rows. No credits are charged. The canonical library
    row and objects are never touched (architecture decision 25).

    ``conn`` is a psycopg2 connection; the insert is committed here. Raises
    ``LibraryCopyError`` when the files cannot be copied, ``ValueError`` when the
    row has no student copy; database errors are rolled back and re-raised.
    """
    from psycopg2.extras import Json

    content = row.get("content") or {}
    s3 = content.get("s3") or {}
    if "student_html" not in s3:
        raise ValueError("This worksheet has no student copy yet")

    activity_id = row["activity_id"]
    assignment_id = str(uuid4())
    base_title = (content.get("title") or row.get("lesson_title") or "Worksheet").strip()
    suffix = {"worksheet_review": " — Review", "worksheet_quiz": " — Quiz"}.get(row.get("activity_type"), "")
    final_title = (title or f"{base_title}{suffix}").strip()[:200]
    base_name = safe_filename(final_title, "")
    try:
        asset_url = copy_to_generated(
            s3["student_html"], f"worksheets/{assignment_id}/{base_name}.html", content_type="text/html"
        )
        pdf_url = None
        if "student_pdf" in s3:
            pdf_url = copy_to_generated(
                s3["student_pdf"], f"worksheets/{assignment_id}/{base_name}.pdf", content_type="application/pdf"
            )
    except Exception as exc:
        log.exception("copy_to_generated failed for %s", activity_id)
        raise LibraryCopyError(f"Could not copy the worksheet files: {exc}") from exc

    document = source_document(row)
    items = [it for it in (document.get("items") or []) if isinstance(it, dict)] if document else source_items(row)
    content_json = content_json_from_source(row, document) if document else None
    grade_level = str(row.get("grade_level") or (document or {}).get("grade") or "")
    answer_key = None if items is None else [
        {"n": it.get("n"), "question": it.get("q"), "answer": it.get("ans"), "points": it.get("pts", 1)} for it in items
    ]
    questions = questions_from_items(items)
    standards = row.get("standards") or []
    file_paths = {
        "asset_url": asset_url,
        "pdf_url": pdf_url,
        "teacher_pdf_key": s3.get("teacher_pdf"),
        "teacher_html_key": s3.get("teacher_html"),
        "docx_key": s3.get("docx"),
        "source": ASSIGNMENT_SOURCE,
        "prebuilt_activity_id": activity_id,
    }
    if plan_id:
        file_paths["plan_id"] = plan_id

    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO assignments
               (assignment_id, class_id, teacher_id, plan_id, work_order_id, title,
                output_template_id, output_format, design_theme, standards_ids, questions, answer_key,
                status, file_paths, day_of_week, assigned_date,
                content_json, work_order, renderer, version)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, %s, %s,
                       'worksheet', 'html', 'retro_earth', %s, %s, %s,
                       'complete', %s, %s, COALESCE(%s, CURRENT_DATE),
                       %s, %s, 'shelf', 1)""",
            (
                assignment_id,
                class_id,
                teacher_id,
                plan_id,
                work_order_id,
                final_title,
                Json(standards),
                Json(questions) if questions is not None else None,
                Json(answer_key) if answer_key is not None else None,
                Json(file_paths),
                day,
                assigned_date,
                Json(content_json) if content_json is not None else None,
                Json({
                    "work_order_id": work_order_id or f"SHELF-{activity_id}",
                    **({"assessment_plan": {"purpose": "unit_test" if row["activity_type"] == "unit_test" else "quiz"}}
                       if row.get("activity_type") in ("unit_test", "worksheet_quiz") else {}),
                    "output_template_id": "worksheet",
                    "output_format": "html",
                    "design_theme": "retro_earth",
                    "standards_ids": standards,
                    "subject": row.get("subject") or (document or {}).get("subject") or "",
                    "grade_level": grade_level,
                    "topic": final_title,
                    "source": ASSIGNMENT_SOURCE,
                    "prebuilt_activity_id": activity_id,
                }),
            ),
        )
        # Phase 0+1 gap fix: count uses so the library can show popularity; the seed
        # upsert never touches use_count, so counts survive re-seeds.
        cur.execute(
            "UPDATE prebuilt_activities SET use_count = COALESCE(use_count, 0) + 1 WHERE activity_id = %s",
            (activity_id,),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        log.exception("assignment insert failed for library worksheet %s", activity_id)
        raise
    finally:
        cur.close()

    log.info("worksheet_library.attach %s -> assignment %s (plan=%s)", activity_id, assignment_id, plan_id)
    return {
        "assignment_id": assignment_id,
        "title": final_title,
        "class_id": class_id,
        "asset_url": asset_url,
        "pdf_url": pdf_url,
        "answer_key_items": len(answer_key or []),
        "teacher_pdf_available": "teacher_pdf" in s3,
        "source_prebuilt_activity_id": activity_id,
        "credits_charged": 0,
    }
