"""Publish a particular teacher-reviewed Classroom draft, with a durable receipt."""
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from src.lms_agents.tools import google_integration_sync as sync


def student_question_text(row):
    """A text-only student activity for a class without Drive. Never flatten a picture question."""
    from src.lms_agents.tools.assignment_docx import DocxUnavailable, template_of
    from src.lms_agents.tools.google_exports import form_plan

    if template_of(row) not in {"worksheet", "exit_ticket"}:
        return None
    try:
        plan = form_plan(row)
    except DocxUnavailable:
        return None
    if plan["pictures"]:
        return None
    paragraphs = [plan["description"]]
    for item in plan["items"][1:]:  # Classroom already knows the student.
        parts = [item["title"]]
        if item.get("description"):         # a reading, the word bank, or the later lines of a question
            parts.append(item["description"])
        if "questionItem" in item:
            choices = item["questionItem"]["question"].get("choiceQuestion", {}).get("options", [])
            parts.extend(choice["value"] for choice in choices)
        paragraphs.append("\n".join(parts))
    text = "\n\n".join(part for part in paragraphs if part)
    if not text or len(text) > 30000 or "(The rest is on the printed sheet.)" in text:
        return None
    return text


def text_receipt(description):
    return {"student_text_sha256": hashlib.sha256(description.encode()).hexdigest()}


def set_due_time(payload, due_at):
    if due_at is not None:
        due = due_at.astimezone(timezone.utc)
        payload["dueDate"] = {"year": due.year, "month": due.month, "day": due.day}
        payload["dueTime"] = {"hours": due.hour, "minutes": due.minute}


def _material(item):
    if link := item.get("link"):
        url = link.get("url")
        title = link.get("title") or url
    elif form := item.get("form"):
        url = form.get("formUrl")
        title = form.get("title") or "Google Form"
    elif drive := item.get("driveFile"):
        file = drive.get("driveFile") or {}
        if not file.get("id") or drive.get("shareMode", "VIEW") != "VIEW":
            raise sync.SyncError("unsupported_material", "Review the sharing mode of this attachment in Classroom.", 409)
        url = f"https://drive.google.com/open?id={sync._q(file['id'])}"
        title = file.get("title") or "Student PDF"
    else:
        raise sync.SyncError("unsupported_material", "Review this attachment in Classroom.", 409)
    if not isinstance(url, str) or not url.startswith("https://"):
        raise sync.SyncError("unsupported_material", "Review the student material link in Classroom.", 409)
    return {"title": title, "url": url}


def reviewed_work(work, course_id, google_id, course_name, receipt_material=None):
    if (str(work.get("courseId")) != course_id or str(work.get("id")) != google_id
            or work.get("associatedWithDeveloper") is not True or work.get("workType") != "ASSIGNMENT"
            or work.get("state") not in {"DRAFT", "PUBLISHED"} or work.get("scheduledTime")):
        raise sync.SyncError("draft_mismatch", "Review the original Lulia assignment in Classroom.", 409)
    if work.get("assigneeMode") != "ALL_STUDENTS" or work.get("individualStudentsOptions", {}).get("studentIds"):
        raise sync.SyncError("recipient_change", "Review individual recipients directly in Classroom.", 409)
    materials = [_material(item) for item in work.get("materials", [])]
    if not materials and (not work.get("description") or not (receipt_material or {}).get("student_text_sha256")):
        raise sync.SyncError("missing_material", "This Classroom assignment needs a student attachment.", 409)
    due_at = None
    if due := work.get("dueDate"):
        clock = work.get("dueTime") or {}
        try:
            due_at = datetime(due["year"], due["month"], due["day"], clock.get("hours", 0),
                              clock.get("minutes", 0), clock.get("seconds", 0), tzinfo=timezone.utc).isoformat()
        except (KeyError, ValueError, TypeError):
            raise sync.SyncError("invalid_due_time", "Check the due date in Classroom.", 409) from None
    url = work.get("alternateLink")
    if not isinstance(url, str) or not url.startswith("https://classroom.google.com/"):
        raise sync.SyncError("missing_link", "Google did not return a verified link to this assignment.", 502)
    return {"id": google_id, "course_id": course_id, "course_name": course_name, "title": work.get("title", ""),
            "description": work.get("description", ""), "recipients": f"All students in {course_name}",
            "materials": materials, "due_at": due_at, "max_points": work.get("maxPoints"),
            "status": work["state"].lower(), "url": url}


def review_digest(snapshot, revision):
    # Google's state changes when this very operation succeeds. Its assignment link
    # can change at publication too; identity comes from course ID and coursework ID.
    fields = {key: value for key, value in snapshot.items() if key not in {"status", "url"}}
    text = json.dumps([str(revision), fields], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


_KEY = "teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s AND version=%s"


def _context(teacher, assignment, course, class_id, version):
    with sync.transaction() as cur:
        classroom = sync.connection_state(cur, teacher, "classroom")
        cur.execute(
            """SELECT r.google_draft_id,r.preview_id::text,r.preview_digest,r.material
               FROM google_classroom_draft_receipts r JOIN assignments a USING (assignment_id,teacher_id,version)
               JOIN assignment_class_uses u ON u.assignment_id=a.assignment_id
               JOIN classes c ON c.class_id=u.class_id AND c.teacher_id=a.teacher_id AND c.archived_at IS NULL
               JOIN google_integration_sources s ON s.teacher_id=r.teacher_id AND s.provider='classroom'
                 AND s.external_id=r.course_id AND s.class_id=c.class_id
               WHERE r.teacher_id=%s AND r.google_subject=%s AND r.course_id=%s AND r.assignment_id=%s
                 AND r.version=%s AND c.class_id=%s AND r.status='created' AND r.google_draft_id IS NOT NULL""",
            (teacher, classroom["google_subject"], course, assignment, version, class_id),
        )
        row = cur.fetchone()
        if not row:
            raise sync.SyncError("draft_not_found", "Prepare the current version of the material in its linked course first.", 404)
        return dict(row, revision=classroom["revision"], google_subject=classroom["google_subject"])


def _valid_context(teacher, assignment, course, class_id, version, ctx):
    try:
        fresh = _context(teacher, assignment, course, class_id, version)
    except sync.SyncError:
        return False
    return fresh["revision"] == ctx["revision"] and fresh["google_draft_id"] == ctx["google_draft_id"]


def _preview_id(key, digest):
    with sync.transaction() as cur:
        cur.execute("UPDATE google_classroom_draft_receipts SET "
                    "preview_id=CASE WHEN preview_digest=%s THEN preview_id ELSE %s END, preview_digest=%s "
                    "WHERE " + _KEY + " AND (publishing_at IS NULL OR publishing_at < NOW()-INTERVAL '2 minutes' "
                    "OR preview_digest=%s) RETURNING preview_id::text",
                    (digest, str(uuid4()), digest, *key, digest))
        row = cur.fetchone()
        if not row:
            raise sync.SyncError("publish_pending", "A publication is being checked. Refresh the preview shortly.", 409)
        return row["preview_id"]


def _claim(key, token, digest):
    with sync.transaction() as cur:
        cur.execute("UPDATE google_classroom_draft_receipts SET publishing_at=NOW() WHERE " + _KEY +
                    " AND preview_id=%s AND preview_digest=%s AND (publishing_at IS NULL OR "
                    "publishing_at < NOW()-INTERVAL '2 minutes')", (*key, token, digest))
        return cur.rowcount == 1


def _finish(key, token):
    with sync.transaction() as cur:
        cur.execute("UPDATE google_classroom_draft_receipts SET published_at=COALESCE(published_at,NOW()), "
                    "publishing_at=NULL WHERE " + _KEY + " AND preview_id=%s", (*key, token))


async def _current(teacher, assignment, course, class_id, version):
    context_args = (teacher, assignment, course, class_id, version)
    ctx = await asyncio.to_thread(_context, *context_args)
    api = await sync.api_for(teacher, "classroom", expected_revision=ctx["revision"], require_write=True)
    api.check_current = lambda: asyncio.to_thread(_valid_context, *context_args, ctx)
    path = f"{sync.CLASSROOM}/courses/{sync._q(course)}/courseWork/{sync._q(ctx['google_draft_id'])}"
    key = (teacher, ctx["google_subject"], course, assignment, version)
    async def fetch():
        destination = await api.json("GET", f"{sync.CLASSROOM}/courses/{sync._q(course)}",
                                     params={"fields": "id,name,section,courseState"})
        if str(destination.get("id")) != course or destination.get("courseState") != "ACTIVE":
            raise sync.SyncError("unavailable_course", "The linked Classroom course is no longer active.", 409)
        fields = ("id,courseId,title,description,state,workType,associatedWithDeveloper,scheduledTime,"
                  "assigneeMode,materials,dueDate,dueTime,maxPoints,alternateLink")
        work = await api.json("GET", path, params={"fields": fields})
        return reviewed_work(work, course, ctx["google_draft_id"], sync.course_label(destination), ctx.get("material"))
    return ctx, key, api, path, fetch


async def preview(teacher, assignment, course, class_id, version):
    ctx, key, _, _, fetch = await _current(teacher, assignment, course, class_id, version)
    item = await fetch()
    token = await asyncio.to_thread(_preview_id, key, review_digest(item, ctx["revision"]))
    return dict(item, preview_id=token, version=version)


async def publish(teacher, assignment, course, class_id, version, token):
    ctx, key, api, path, fetch = await _current(teacher, assignment, course, class_id, version)
    item = await fetch()
    digest = review_digest(item, ctx["revision"])
    if ctx["preview_id"] != token or ctx["preview_digest"] != digest:
        raise sync.SyncError("preview_changed", "The assignment changed. Review its current preview before publishing.", 409)
    if item["status"] != "published":
        if not await asyncio.to_thread(_claim, key, token, digest):
            raise sync.SyncError("publish_pending", "The preview changed or publication is underway. Check the preview again.", 409)
        try:
            await api.json("PATCH", path, params={"updateMask": "state"}, json={"state": "PUBLISHED"})
        except sync.SyncError as exc:
            if exc.status < 500:
                raise
            # The response can be lost after Google has committed the change.
        item = await fetch()
        if item["status"] != "published":
            raise sync.SyncError("publish_unconfirmed", "Google has not confirmed publication. Check again before retrying.", 409)
        if review_digest(item, ctx["revision"]) != digest:
            raise sync.SyncError("published_changed", "The published item changed during publication. Check it in Classroom.", 409)
    await asyncio.to_thread(_finish, key, token)
    return {"id": item["id"], "url": item["url"], "status": "published"}
