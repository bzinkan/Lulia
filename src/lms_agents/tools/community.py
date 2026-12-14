"""One allowlisted student view for preview, adoption, and legacy-copy repair."""
from __future__ import annotations

from html import escape
import re

from src.lms_agents.tools import humanities_sources, private_files

PRIVATE_TEMPLATES = ("uploaded_resource", "teacher_guide", "own_sheet")
PRIVATE_REF = re.compile(
    r"(?:https?://|s3://|/api/v1/|lulia-(?:generated|uploads|scans)/|"
    r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b)", re.I
)


class NeedsReview(ValueError):
    """No verified student view exists. Leave the original work intact."""


def _text(value):
    if not isinstance(value, str):
        return ""
    if PRIVATE_REF.search(value):
        raise NeedsReview("The material contains an unverified link or identifier.")
    return value


def _question(q, index):
    if not isinstance(q, dict):
        raise NeedsReview("Unknown question format.")
    prompt = next((_text(q.get(k)) for k in ("question_text", "prompt", "text") if q.get(k)), "")
    if not prompt or any(q.get(k) for k in ("visual", "image", "table", "diagram", "picture_choices")):
        raise NeedsReview("The question needs a reviewed student version.")
    item = {"question_number": index, "question_text": prompt}
    for key in ("question_type", "type", "directions"):
        if _text(q.get(key)):
            item[key] = q[key]
    if isinstance(q.get("points"), (int, float)):
        item["points"] = q["points"]
    for k in ("choices", "options", "answer_choices"):
        if q.get(k):
            if not isinstance(q[k], list):
                raise NeedsReview("Unsupported choice format.")
            values = [_text(c.get("text") if isinstance(c, dict) else c) for c in q[k]]
            if not all(values):
                raise NeedsReview("Unsupported choice format.")
            item[k] = values
    return item


def student_material(row):
    """Rebuild from student text. Never copy stored HTML, notes, solutions, or object links."""
    order = row.get("work_order") or {}
    doc = row.get("content_json") or {}
    paths = row.get("file_paths") or {}
    if (not all(isinstance(value, dict) for value in (order, doc, paths))
            or row.get("output_template_id") in PRIVATE_TEMPLATES or order.get("source") == "teacher_file"
            or paths.get("original_file") or paths.get("own_sheet") or order.get("quarantined")
            or not humanities_sources.shareable_source_material(row)):
        raise NeedsReview("This material stays private.")
    title = _text(row.get("title")) or "Student worksheet"
    raw = doc.get("questions") or row.get("questions") or []
    if not isinstance(raw, list):
        raise NeedsReview("Unsupported activity.")
    questions = [_question(q, idx) for idx, q in enumerate(raw, 1)]
    content = {"title": title, "questions": questions}
    parts = [f"<h1>{escape(title)}</h1>"]
    for k in ("instructions", "directions"):
        if _text(doc.get(k)):
            content[k] = doc[k]
            parts.append(f"<p>{escape(doc[k])}</p>")
    if doc.get("sources"):
        # Reconstruct from the reviewed catalog. Never pass fields added by an author.
        bank = {s["id"]: s for entry in humanities_sources.catalog_sets() for s in entry["sources"]}
        content["sources"] = humanities_sources.read_sources({"sources": [bank[s["id"]] for s in doc["sources"]]})
        for source in content["sources"]:
            parts.extend([f"<h2>{escape(source['title'])}</h2>", f"<p>{escape(source['text'])}</p>",
                          f"<small>{escape(source['attribution'])}</small>"])
    elif doc.get("passage"):
        passage = doc["passage"]
        text = _text(passage.get("text") if isinstance(passage, dict) else passage)
        if not text:
            raise NeedsReview("The passage needs review.")
        content["passage"] = {"text": text}
        parts.append(f"<p>{escape(text)}</p>")
    if not questions and not content.get("sources") and not content.get("passage"):
        raise NeedsReview("No student questions or approved reading.")
    for q in questions:
        parts.append(f"<p>{q['question_number']}. {escape(q['question_text'])}</p>")
        for option in q.get("choices") or q.get("options") or q.get("answer_choices") or []:
            parts.append(f"<div>{escape(option)}</div>")
    html = '<main style="padding:2rem;font:16px/1.5 system-ui;white-space:pre-wrap">' + "".join(parts) + "</main>"
    return {"title": title, "questions": questions, "content_json": content,
            "work_order": {"community_student_copy": True},
            "file_paths": {"source": "community_student", "student_html": html}}


def publish(cur, assignment_id, safe):
    """Freeze a reviewed student edition. Local teacher edits require republication."""
    from psycopg2.extras import Json

    material = {k: v for k, v in safe["content_json"].items() if k != "title"}
    cur.execute("DELETE FROM community_worksheets WHERE assignment_id=%s", (str(assignment_id),))
    cur.execute("""
        INSERT INTO community_worksheets
            (assignment_id, title, grade_level, subject, standard_codes, material, use_count, shared_at)
        SELECT a.assignment_id, %s, c.grade_level, c.subject,
               ARRAY(SELECT DISTINCT s.code FROM jsonb_array_elements_text(
                         CASE WHEN jsonb_typeof(a.standards_ids)='array' THEN a.standards_ids ELSE '[]' END
                     ) AS candidate(value) JOIN standards s ON s.standard_id=
                     CASE WHEN value ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                          THEN value::uuid ELSE NULL END),
               %s, a.use_count, COALESCE(a.shared_at, now())
          FROM assignments a LEFT JOIN classes c ON a.class_id=c.class_id AND a.teacher_id=c.teacher_id
         WHERE a.assignment_id=%s AND a.visibility='public' AND a.status='complete'
    """, (safe["title"], Json(material), str(assignment_id)))
    if cur.rowcount != 1:
        raise NeedsReview("The assignment is no longer publishable.")


def read_published(cur, assignment_id):
    """Revalidate the student data and current catalog rights on each read."""
    cur.execute("SELECT title, material, edition FROM community_worksheets WHERE assignment_id=%s",
                (str(assignment_id),))
    row = cur.fetchone()
    if not row:
        raise NeedsReview("The assignment is unavailable.")
    return student_material({"title":row["title"], "content_json":row["material"]}), row["edition"]


def owner_upload(row, teacher_id):
    """Issue an owner-only read from the key, never a persisted preview or link."""
    paths = row.get("file_paths") or {}
    key = paths.get("original_file", "")
    if not key:
        return
    legacy = paths.get("verified_owner") == str(teacher_id) and re.fullmatch(r"uploads/[\da-f-]+\.[a-z0-9]+", key)
    own = re.fullmatch(fr"private/{re.escape(str(teacher_id))}/uploads/[\da-f-]+\.[a-z0-9]+", key)
    if str(row["teacher_id"]) != str(teacher_id) or not (own or legacy):
        raise NeedsReview("The upload is awaiting verification.")
    filename = paths.get("filename") or "document"
    pdf = key.endswith(".pdf")
    url = private_files.link("lulia-generated", key, download_name=None if pdf else filename)
    safe = escape(url, quote=True)
    html = (f'<iframe src="{safe}" style="width:100%;height:78vh;border:0"></iframe>' if pdf else
            f'<pre style="white-space:pre-wrap">{escape(paths.get("extracted_text", "")[:6000])}</pre>')
    row["file_paths"] = {"original_url": url, "filename": filename, "student_html": html}
