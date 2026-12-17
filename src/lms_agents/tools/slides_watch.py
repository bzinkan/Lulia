"""Direct checks of the authorized copies of one graded Classroom Slides assignment."""
from __future__ import annotations

import asyncio
import hashlib

from psycopg2.extras import Json

from src.lms_agents.tools import classroom_work as work, slides_check
from src.lms_agents.tools.google_integration_sync import SyncError, transaction


def restore_link(cur, teacher, class_id, course):
    """Unlinking cascades to watches. Restore graded assignments when the link comes back."""
    cur.execute("""
        INSERT INTO classroom_watches
            (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,slides_auto)
        SELECT DISTINCT ON (p.coursework_id) p.teacher_id,p.class_id,p.course_id,p.coursework_id,
               p.assignment_id,coalesce(a.title,'Classroom assignment'),min(p.graded_at),true
          FROM classroom_papers p JOIN assignments a USING (teacher_id,assignment_id)
         WHERE p.teacher_id=%s AND p.class_id=%s AND p.course_id=%s
           AND p.graded_at IS NOT NULL AND p.submission_id IS NOT NULL
           AND (p.file_url LIKE 'https://docs.google.com/presentation/%%'
                OR (p.file_url IS NULL AND ((a.output_template_id='own_slides'
                    AND coalesce(a.content_json->'own_slides'->>'kind','slides')<>'form')
                    OR EXISTS (SELECT 1 FROM google_exports x WHERE x.teacher_id=p.teacher_id
                        AND x.assignment_id=p.assignment_id AND x.kind='slides'))))
         GROUP BY p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,a.title
         ORDER BY p.coursework_id,max(p.graded_at) DESC ON CONFLICT DO NOTHING""",
                (teacher, class_id, course))


def _previous(teacher, watch):
    with transaction() as cur:
        cur.execute("""SELECT snapshot FROM classroom_watches
                       WHERE teacher_id=%s AND watch_id=%s AND version=%s AND slides_auto""",
                    (teacher, watch["watch_id"], watch["version"]))
        row = cur.fetchone()
        if not row:
            raise SyncError("stale", "The submission check changed.")
        cur.execute("""SELECT google_submission_id FROM classroom_papers
                       WHERE teacher_id=%s AND class_id=%s AND assignment_id=%s AND course_id=%s
                         AND coursework_id=%s AND submission_id IS NOT NULL""",
                    (teacher, watch["class_id"], watch["assignment_id"], watch["course_id"], watch["coursework_id"]))
        return row["snapshot"], {r["google_submission_id"] for r in cur.fetchall()}


async def inspect_copies(teacher, watch, classroom, drive, submissions):
    """Verify the current template and class before accessing any Drive attachment.

    Shared courses need a prior match on the teacher's page. Each batch is bounded,
    with a continuation on the next scheduler tick for large classes or slow exports.
    """
    course = watch["course_id"]
    ctx = await asyncio.to_thread(work._context, teacher, watch["class_id"])
    if course not in ctx["courses"] or not ctx["same_drive"] or ctx["slides_consent_required"]:
        raise SyncError("stale", "The Google connection changed.")
    url = work._submissions_url(course, watch["coursework_id"]).rsplit("/", 1)[0]
    posted = await classroom.json("GET", url, params={
        "fields": "id,state,materials(driveFile(driveFile(id),shareMode))"})
    sheet = work._ours(ctx, watch["class_id"], course, posted)
    if (not sheet or posted.get("state") != "PUBLISHED" or str(posted.get("id")) != watch["coursework_id"]
            or sheet["assignment_id"] != watch["assignment_id"] or sheet.get("kind") == work.FORM):
        raise SyncError("not_ours", "The Classroom assignment changed.")
    previous, graded = await asyncio.to_thread(_previous, teacher, watch)
    shared = work._shared_roster(ctx, sheet, course)
    eligible = []
    for sub in submissions:
        if shared and sub["id"] not in graded and not previous.get(sub["id"], {}).get("matched"):
            continue
        if sub["state"] in work.STARTED + work.TURNED_IN:
            if work._copies(sub):
                eligible.append(sub)
            else:
                sub["no_attachment"] = True
    eligible.sort(key=lambda s: s["id"])
    if not eligible:
        return 0, False
    row = await asyncio.to_thread(work._sheet_row, watch["assignment_id"])
    template_lock = asyncio.Lock()
    failed = False

    async def inspect(sub):
        nonlocal failed
        try:
            async with asyncio.timeout(12):
                sub["slide_check"] = await slides_check.check_copy(
                    drive, sub, sheet, row, posted, ctx["files"], previous.get(sub["id"]), template_lock=template_lock)
        except (TimeoutError, SyncError) as exc:
            if getattr(exc, "code", None) == "stale":
                raise
            failed = True  # Keep the last successful observation for this copy.

    start = watch["slides_cursor"] if watch["slides_cursor"] < len(eligible) else 0
    deadline = asyncio.get_running_loop().time() + 12
    for index in range(start, len(eligible), 4):
        if index > start and (index - start >= 32 or asyncio.get_running_loop().time() >= deadline):
            return index, failed
        await asyncio.gather(*(inspect(s) for s in eligible[index:index + 4]))
    return 0, failed


def _access(sub, item):
    """Keep the picker available and scope a muted reminder to the same attachments."""
    if sub.get("no_attachment") or item["state"] == "NEW":
        for field in ("metadata", "answers", "needs_access", "access_files", "access_dismissed_at"):
            item.pop(field, None)
        return
    if item.get("pending"):
        # A fresh turn-in can need the same file grant as a dismissed reminder.
        item.pop("access_dismissed_at", None)
    if "needs_access" in sub:
        if sub["needs_access"]:
            item["needs_access"] = True
        else:
            item.pop("needs_access", None)
    if "slide_check" in sub and sub["slide_check"] is None:
        item["needs_access"] = True
    if item.get("needs_access") or item.get("access_dismissed_at"):
        # A metadata-only listing omits attachments. It cannot prove a file changed.
        files = sorted(copy["id"] for copy in work._copies(sub))
        if files:
            key = hashlib.sha256(",".join(files).encode()).hexdigest()
            if item.get("access_files", key) != key:
                for field in ("access_dismissed_at", "metadata", "answers"):
                    item.pop(field, None)
            item["access_files"] = key


def observe(sub, item, before, paper):
    """Combine a turn-in and an answer change into one reviewable item per student."""
    for field in ("student", "metadata", "answers", "reviewed", "needs_access",
                  "access_files", "access_dismissed_at"):
        if field in before:
            item[field] = before[field]
    if "local_student" in sub:
        item["student"] = sub["local_student"]
    _access(sub, item)
    check = sub.get("slide_check")
    if check:
        dismissed = item.pop("access_dismissed_at", None)
        item.pop("needs_access", None)
        item.pop("access_files", None)
        item.update(metadata=check["metadata"], answers=check["answers"])
        if ((check.get("content_hash") and check["content_hash"] == paper.get("content_hash"))
                or (dismissed and check.get("predates_dismissal"))):
            item["reviewed"] = check["answers"]

    answers = item.get("answers")
    if item["state"] == "TURNED_IN":
        # A later click on Turn in must not re-announce identical work already
        # reviewed directly. An actual resubmission still follows Classroom history.
        if answers and answers == item.get("reviewed") and before.get("state") in work.STARTED:
            item.pop("pending", None)
            item.pop("late", None)
        elif answers and answers != before.get("answers") and answers != item.get("reviewed"):
            item.setdefault("pending", "resubmitted" if paper else "new")
            item["late"] = bool(sub.get("late"))
    elif (item["state"] in work.STARTED or (item["state"] == "RETURNED" and paper)) and answers:
        if answers != item.get("reviewed"):
            item["pending"] = "resubmitted" if paper else "new"
            item["direct"] = True


def sync_gradebook(cur, watch, snapshot):
    """Reconcile only previously matched, active local students. Teacher marks live separately."""
    seen = [{"student": item["student"], "turned": item["state"] in work.TURNED_IN,
             "ready": bool(item.get("answers") and item["state"] in work.STARTED)}
            for item in snapshot.values() if item.get("student")]
    if not seen:
        return
    # One write per assignment, including when a teacher opens the list after upgrading.
    cur.execute("""INSERT INTO classroom_turn_ins AS t
                       (assignment_id,class_id,student_id,turned_in,slides_ready,seen_at)
                   SELECT %s,s.class_id,s.student_id,bool_or(i.turned),bool_or(i.ready) AND NOT bool_or(i.turned),now()
                   FROM students s JOIN jsonb_to_recordset(%s::jsonb) AS i(student uuid,turned boolean,ready boolean)
                     ON i.student=s.student_id
                   WHERE s.class_id=%s AND s.active GROUP BY s.class_id,s.student_id
                   ON CONFLICT (assignment_id,class_id,student_id) DO UPDATE SET
                     turned_in=excluded.turned_in,slides_ready=excluded.slides_ready,seen_at=now()
                   WHERE (t.turned_in,t.slides_ready) IS DISTINCT FROM (excluded.turned_in,excluded.slides_ready)""",
                (watch["assignment_id"], Json(seen), watch["class_id"]))


def completed(teacher, class_id, course, coursework, submission):
    with transaction() as cur:
        cur.execute("""SELECT snapshot -> %s AS item FROM classroom_watches
                       WHERE teacher_id=%s AND class_id=%s AND course_id=%s AND coursework_id=%s AND slides_auto""",
                    (str(submission["id"]), teacher, class_id, course, coursework))
        return bool(((cur.fetchone() or {}).get("item") or {}).get("answers"))
