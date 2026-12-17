"""Submission metadata for Classroom-linked quizzes. Only the teacher's page matches students.

One snapshot entry per opaque response key. Editing an existing response advances its time.
Another attempt can have a new key entirely. Until the teacher opens the quiz we can then
report a response, but cannot know which student (or which section of a shared quiz) sent it.
"""
from __future__ import annotations

import hashlib

from src.lms_agents.tools.form_answers import form_key, response_in, response_time


def _key(teacher_id, form_id, response_id):
    return hashlib.sha256(f"{teacher_id}:{form_id}:{response_id}".encode()).hexdigest()


def use_graded_forms(cur, teacher_id, class_id):
    """Only the editor link saved from an actual grade identifies the exact Drive file.
    An assignment can have multiple exports and Classroom may only know its public link.
    """
    cur.execute("""
        SELECT DISTINCT ON (w.watch_id) w.watch_id, p.file_url
          FROM classroom_watches w JOIN classroom_papers p
            USING (teacher_id,class_id,course_id,coursework_id,assignment_id)
         WHERE w.teacher_id=%s AND w.class_id=%s AND w.form_id IS NULL
           AND p.submission_id IS NOT NULL AND p.graded_at IS NOT NULL
         ORDER BY w.watch_id,p.graded_at DESC""", (teacher_id, class_id))
    for paper in cur.fetchall():
        key = form_key(paper["file_url"])
        if key and key.startswith("file:") and response_in(paper["file_url"]):
            cur.execute("""UPDATE classroom_watches SET form_id=%s,snapshot='{}',failed=false,
                           attempted_at=NULL,last_checked=NULL,version=gen_random_uuid()
                           WHERE watch_id=%s""", (key[5:], paper["watch_id"]))


def on_page(room, submissions, elsewhere):
    """Attach only the scoped Classroom submission id, never a name, email or Google user id."""
    owners = {str(s["userId"]): str(s["id"]) for s in submissions if s.get("userId") and s.get("id")}
    result = []

    def add(group, **placement):
        for index, response in enumerate(group["responses"]):
            result.append({"responseId": response.id, "lastSubmittedTime": response.sent,
                           "createTime": response.raw.get("createTime"), "older": index > 0,
                           "multiple": len(group["responses"]) > 1, **placement})

    for user_id, group in room["by_user"].items():
        add(group, submission=owners.get(user_id), outside=user_id not in owners)
    for index, group in enumerate(room["loose"]):
        # Mirror the teacher's "other classes" list without copying names or assigning a student.
        add(group, submission=None, outside=index in elsewhere)
    return result


def observe(cur, row, responses):
    """Reconcile a complete metadata listing with earlier checks and the exact versions graded.
    An unchanged timestamp stays quiet after dismissal. No Classroom turn-in is required.
    """
    teacher, form = row["teacher_id"], row["form_id"]
    since = response_time(row["since_at"].isoformat()) if row["since_at"] else None
    cur.execute("""SELECT google_submission_id,file_url,file_modified FROM classroom_papers
                   WHERE teacher_id=%s AND class_id=%s AND course_id=%s AND coursework_id=%s
                     AND assignment_id=%s AND submission_id IS NOT NULL""",
                (teacher, row["class_id"], row["course_id"], row["coursework_id"], row["assignment_id"]))
    owners, graded = {}, {}
    for paper in cur.fetchall():
        rid = response_in(paper["file_url"])
        if rid and form_key(paper["file_url"]) == f"file:{form}":
            owner = paper["google_submission_id"]
            owners[_key(teacher, form, rid)] = owner
            graded[owner] = response_time(paper["file_modified"])
    new = {}
    for response in responses:
        key = _key(teacher, form, response["responseId"])
        before = row["snapshot"].get(key, {})
        at = response_time(response.get("lastSubmittedTime") or response.get("createTime"))
        if before.get("at", "") > at:
            new[key] = before
            continue
        item = new[key] = {"at": at}
        if response.get("outside", before.get("outside")):
            item["outside"] = True
            continue
        owner = response.get("submission", owners.get(key) or before.get("submission"))
        if owner:
            item["submission"] = owner
        if not since or at <= since or response.get("older") or at < graded.get(owner, ""):
            continue
        if key in owners and at == graded.get(owner):
            continue
        if at == before.get("at") and not before.get("pending"):
            continue
        created = response_time(response.get("createTime"))
        again = (owner in graded or response.get("multiple") or (created and created < at)
                 or (before and before.get("at") != at) or before.get("pending") == "resubmitted")
        item["pending"] = "resubmitted" if again else "new"
    return new


def reviewed(teacher_id, row, submission):
    """Clear only the attempts included in this student's read, preserving a newer edit in flight."""
    snapshot = row["snapshot"]
    for response_id, sent in submission["attempts"]:
        key = _key(teacher_id, row["form_id"], response_id)
        at = response_time(sent)
        if snapshot.get(key, {}).get("at", "") <= at:
            snapshot[key] = {"at": at, "submission": str(submission["id"])}
    return snapshot


def pending_attempt(teacher_id, row, submission_id, attempt):
    response_id, sent = attempt
    key = _key(teacher_id, row["form_id"], response_id)
    item = row["snapshot"].get(key) or {}
    return item.get("pending") and item.get("submission") == submission_id and item.get("at") == response_time(sent)
