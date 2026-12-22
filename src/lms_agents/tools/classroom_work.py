"""Student slides and Google Forms quizzes done on Google Classroom, graded as drafts (Phase 126).

Everything here runs on the teacher's tap. A Classroom assignment is one of ours when it
gives every student a copy of a Slides file Lulia made (``google_exports``), whether it
was sent from Lulia or posted by the teacher. Slides the teacher made are graded too, once
the teacher has set them up (``own_slides``): Lulia finds the boxes students type in and
drafts a key, and the teacher checks it (Phase 143). Its turned-in copies are read through the
Drive connection's ``drive.file`` permission, so Google lets Lulia open a copy only after
the teacher selects it in Google's own chooser. ``slide_answers`` reads the typed answers
with no model, the grader marks them, and every paper is a draft until it is approved
(decision 40). A copy is read and let go: neither the file nor a student's Google id is
kept. Scores go back only when the teacher sends them, as draft grades.

A Google Forms quiz is graded the same way. It is ours when it is a Form Lulia made
(``google_exports``), and the teacher's own is set up the way their slides are, from the Form's
own questions and key. There is no copy to open: every student's answers are in the Form's
responses, which ``form_answers`` reads and gives to the student whose name is on them. A response
whose student code cannot tell is shown to the teacher, who says whose it is.

An assignment that gives every student a copy of a Google Doc is writing: it is listed here and gets comments, not a
grade (``classroom_writing``).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from src.lms_agents.tools import google_integration_sync as sync
from src.lms_agents.tools import classroom_watch, form_answers, form_watch, own_slides, slide_answers, student_slides
from src.lms_agents.tools.google_exports import FORMS
from src.lms_agents.tools.google_integration_sync import CLASSROOM, DRIVE, SyncError, _q, api_for, transaction

log = logging.getLogger(__name__)

SLIDES = "application/vnd.google-apps.presentation"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
# How student slides are saved: "chromebook" from Save to Google Slides, "classroom" from a draft (a deck is neither).
VARIANTS = student_slides.DRIVE_VARIANTS
MAX_COPY_BYTES = 12_000_000            # Google exports 10 MB at most
MAX_LISTED = 40                        # assignments shown for a class, newest first
LEASE_SECONDS = 180
TURNED_IN = ("TURNED_IN", "RETURNED")
# Not turned in, but the student has a copy: opened and never turned in, or taken back. Students forget to press
# Turn in, so these copies are graded too (Brian, 2026-12-08). A student who never opened it (NEW) has no copy.
STARTED = ("CREATED", "RECLAIMED_BY_STUDENT")
# What classroom_papers keeps for a copy not turned in that had nothing typed in it: no paper, so the student stays
# not turned in (missing in the gradebook, Phase 159) rather than getting a 0, until the copy changes.
BLANK = "blank"

WORK_FIELDS = ("id,title,alternateLink,state,creationTime,scheduledTime,dueDate,maxPoints,associatedWithDeveloper,"
               "materials(driveFile(driveFile(id,title,alternateLink),shareMode),form(formUrl,responseUrl,title),"
               "link(url,title))")
SUBMISSION_FIELDS = ("id,userId,state,late,draftGrade,assignedGrade,"
                     "assignmentSubmission(attachments(driveFile(id,alternateLink)))")
NOT_SURE_WHO = "Lulia matched this student by first and last name, so check it is the right one."
KEPT_BOTH = "An earlier copy of this work was approved or corrected by hand, so both are kept."
NOT_SET_UP = "Set up grading for these slides first: let Lulia open them and check the key."
NO_BOXES = "Lulia found no empty boxes for students to type in on these slides."
NO_BOXES_CHANGED = ("Lulia found no empty boxes on these slides. They were changed after you assigned them, and Google "
                    "would not give Lulia the version your class got. Clear the answers typed into your slides, then "
                    "try again.")

# Google Forms quizzes.
FORM = form_answers.KIND
FORM_NOT_SET_UP = "Set up grading for this quiz first: let Lulia open the Form and check the key."
FORM_GONE = "Lulia cannot open this Form. Choose it again in Google Drive."
FIRST_NAME_ONLY = "Only a first name was typed on the Form, so check it is the right student."
SENT_AGAIN = "This student sent the Form {n} times. Lulia graded the newest."

_TEMPLATES: dict[tuple[str, str], tuple[float, list]] = {}
_TEMPLATE_SECONDS = 600


# ---------------------------------------------------------------------------
# What is ours to read
# ---------------------------------------------------------------------------
def _context(teacher_id: str, class_id: str) -> dict:
    """The class, its linked courses, and every student-slides file and Google Form Lulia made for the teacher."""
    from src.lms_agents.config.feature_flags import writing_feedback_enabled
    from src.lms_agents.tools.google_connections import provider_enabled

    if not provider_enabled("classroom") or not provider_enabled("drive"):
        raise SyncError("disabled", "Grading from Google Classroom is unavailable.", 404)
    with transaction() as cur:
        cur.execute("SELECT name, classroom_watch_enabled, forms_watch_enabled FROM classes "
                    "WHERE class_id=%s::uuid AND teacher_id=%s",
                    (class_id, teacher_id))
        cls = cur.fetchone()
        if not cls:
            raise SyncError("class_not_found", "Class not found.", 404)
        classroom, same_drive = sync._classroom_for_drafts(cur, teacher_id)
        cur.execute("""SELECT slides_consent_at FROM google_integration_connections
                       WHERE teacher_id=%s AND provider='drive' AND status='connected'""", (teacher_id,))
        consented = bool((cur.fetchone() or {}).get("slides_consent_at"))
        cur.execute(
            """SELECT external_id, name, class_id::text AS class_id FROM google_integration_sources
               WHERE teacher_id=%s AND provider='classroom' ORDER BY name""",
            (teacher_id,),
        )
        linked: dict[str, set] = {}
        courses: dict[str, str] = {}
        for row in cur.fetchall():
            linked.setdefault(row["external_id"], set()).add(row["class_id"])
            if row["class_id"] == class_id:
                courses[row["external_id"]] = row["name"]
        cur.execute(
            """SELECT x.google_file_id, x.variant, x.kind, x.responder_url, a.assignment_id::text AS assignment_id, a.title,
                      a.class_id::text AS class_id
                 FROM google_exports x
                 JOIN assignments a ON a.assignment_id = x.assignment_id AND a.teacher_id = x.teacher_id
                WHERE x.teacher_id=%s AND ((x.kind='slides' AND x.variant ~ %s) OR x.kind='form')
                  AND (x.version IS NULL OR a.version IS NULL OR x.version = a.version)""",
            (teacher_id, VARIANTS),
        )
        files: dict[str, dict] = {}
        forms: dict[str, dict] = {}             # a Form by each of its names (``form_answers.form_key``)
        unlinked: list[dict] = []               # ours, whose link for students Lulia never learned
        for row in map(dict, cur.fetchall()):
            if row["kind"] != FORM:
                files[row["google_file_id"]] = row
                continue
            forms[f"file:{row['google_file_id']}"] = row
            if link := form_answers.form_key(row["responder_url"]):
                forms[link] = row
            else:
                unlinked.append(row)
        # Slides and Forms the teacher made, set up for grading here (Phase 143).
        cur.execute(
            """SELECT content_json->'own_slides'->>'file_id' AS google_file_id, assignment_id::text AS assignment_id,
                      title, class_id::text AS class_id, content_json->'own_slides'->>'kind' AS kind,
                      content_json->'own_slides'->'keys' AS keys,
                      COALESCE((content_json->'own_slides'->>'checked')::boolean, false) AS checked
                 FROM assignments WHERE teacher_id=%s AND output_template_id=%s AND status=%s""",
            (teacher_id, own_slides.TEMPLATE, own_slides.STATUS),
        )
        for row in map(dict, cur.fetchall()):
            # Lulia's own file wins over a setup of it that was never finished: one was started while Lulia did
            # not know its newer student-slides names. A saved key is the teacher's, and may have graded copies.
            if row["kind"] == FORM:
                for key in {f"file:{row['google_file_id']}", *(row["keys"] or [])}:
                    if row["checked"] or key not in forms:
                        forms[key] = {**row, "own": True}
            elif row["google_file_id"] and (row["checked"] or row["google_file_id"] not in files):
                files[row["google_file_id"]] = {**dict(row), "variant": "own", "own": True}
        cur.execute("""SELECT r.assignment_id::text, r.class_id::text FROM assignment_reuses r
                       JOIN assignments a USING (assignment_id) WHERE a.teacher_id=%s""", (teacher_id,))
        reuses: dict[str, set] = {}
        for row in cur.fetchall():
            reuses.setdefault(row["assignment_id"], set()).add(row["class_id"])
        writing = writing_feedback_enabled(teacher_id, cur=cur)
    return {"class_name": cls["name"], "writing": writing, "watch_enabled": cls["classroom_watch_enabled"],
            "slides_consent_required": not (same_drive and consented),
            "forms_watch_enabled": cls["forms_watch_enabled"],
            "revision": classroom["revision"], "same_drive": same_drive,
            "courses": courses, "linked": linked, "files": files, "forms": forms, "unlinked": unlinked, "reuses": reuses}


def _shared_roster(ctx, sheet, course_id):
    """Reused work on a shared Google course must be matched to this Lulia class's roster."""
    linked = ctx["linked"].get(course_id, set())
    return len(linked) > 1 and bool(linked & ctx["reuses"].get(sheet["assignment_id"], set()))


def _ours(ctx: dict, class_id: str, course_id: str, work: dict) -> Optional[dict]:
    """The sheet behind a Classroom assignment, when its students were given a copy of our slides or a Form
    of ours, and it belongs in this class (a homeroom course can be linked to several)."""
    for material in work.get("materials") or []:
        drive = material.get("driveFile") or {}
        sheet = ctx["files"].get(str((drive.get("driveFile") or {}).get("id") or ""))
        if not sheet or drive.get("shareMode") != "STUDENT_COPY":
            form = form_answers.in_material(material)
            sheet = next((ctx["forms"][key] for key in form["keys"] if key in ctx["forms"]), None) if form else None
        if not sheet:
            continue
        uses = {sheet["class_id"]} | ctx["reuses"].get(sheet["assignment_id"], set())
        destinations = uses & ctx["linked"].get(course_id, set())
        if destinations and class_id not in destinations:
            continue
        return sheet
    return None


def _theirs(work: dict, link_has: str = "/presentation/") -> Optional[dict]:
    """The Slides file a teacher's own assignment gives every student a copy of: ``{id, title, url}``."""
    for material in work.get("materials") or []:
        drive = material.get("driveFile") or {}
        file = drive.get("driveFile") or {}
        link = str(file.get("alternateLink") or "")
        if drive.get("shareMode") == "STUDENT_COPY" and link_has in link \
                and re.fullmatch(r"[A-Za-z0-9_-]{5,256}", str(file.get("id") or "")):
            return {"id": str(file["id"]), "title": " ".join(str(file.get("title") or "").split())[:200] or None,
                    "url": link if link.startswith("https://docs.google.com/") else None}
    return None


def _their_form(work: dict) -> Optional[dict]:
    """The Google Form an assignment holds: ``{keys, id, title, url}``. ``id`` is None when Classroom gives only the
    link students open, which does not say which file in Drive the Form is."""
    return next((form for material in work.get("materials") or [] if (form := form_answers.in_material(material))), None)


def _is_form(sheet: Optional[dict], work: dict) -> bool:
    """Whether what this assignment is graded from is a Form. Slides come first where an assignment has both."""
    return sheet.get("kind") == FORM if sheet else not _theirs(work) and bool(_their_form(work))


def _available_to_set_up(ctx, course_id, work):
    return (_theirs(work) or _their_form(work)) and not any(_ours(ctx, linked, course_id, work) for linked in ctx["linked"].get(course_id, ()))


def _writing_doc(ctx: dict, course_id: str, work: dict) -> Optional[dict]:
    """The Google Doc every student was given a copy of, for feedback on writing (``classroom_writing``), when the
    teacher has that and the assignment holds nothing Lulia grades."""
    if not ctx["writing"] or _theirs(work) or _their_form(work) \
            or any(_ours(ctx, linked, course_id, work) for linked in ctx["linked"].get(course_id, ())):
        return None
    return _theirs(work, "/document/")


def _setup_state(sheet: Optional[dict]) -> Optional[str]:
    """What grading this assignment waits for: "needed" (the teacher's slides, never set up),
    "key" (set up, key not checked yet) or None (ready)."""
    if sheet is None:
        return "needed"
    return "key" if sheet.get("own") and not sheet.get("checked") else None


def _classroom_url(value: Any, course_id: str) -> str:
    return value if isinstance(value, str) and value.startswith("https://classroom.google.com/") \
        else f"https://classroom.google.com/c/{_q(course_id)}"


def _due(work: dict) -> Optional[str]:
    day = sync._date(work.get("dueDate"))
    return day.isoformat() if day else None


async def _classroom(teacher_id: str, ctx: dict, **needs):
    api = await api_for(teacher_id, "classroom", expected_revision=ctx["revision"], **needs)
    api.check_current = lambda: asyncio.to_thread(sync._connection_is_current, teacher_id, "classroom", ctx["revision"])
    return api


async def _drive(teacher_id: str):
    api = await api_for(teacher_id, "drive")
    api.max_bytes = MAX_COPY_BYTES
    return api


async def _form(drive, form_id: str, fields: Optional[str] = None) -> Optional[dict]:
    """A Form's questions and key, or None when Google has not let Lulia open it."""
    try:
        return await drive.json("GET", f"{FORMS}/{_q(form_id)}", params={"fields": fields} if fields else {})
    except SyncError as exc:
        if exc.code in {"not_found", "permission"}:
            return None
        raise


async def _responses(drive, form_id: str, fields: Optional[str] = None) -> list[dict]:
    """Every response to a Form. Held for this request only."""
    params: dict = {"pageSize": 5000}
    if fields:
        params["fields"] = f"nextPageToken,responses({fields})"
    return await drive.pages(f"{FORMS}/{_q(form_id)}/responses", "responses", params)


async def _learn_links(teacher_id: str, ctx: dict, works: list[dict]) -> None:
    """A Form Lulia made before its pictures were in it was saved without its link for students. When an assignment
    holds a Form Lulia does not know, ask Google for those links, so Lulia's own quiz is not taken for the teacher's."""
    if not ctx["unlinked"] or not ctx["same_drive"]:
        return
    if not any(form and not any(key in ctx["forms"] for key in form["keys"]) for form in map(_their_form, works)):
        return
    sheets, ctx["unlinked"] = ctx["unlinked"][-20:], []
    drive = await _drive(teacher_id)
    found = await _each(sheets, lambda sheet: _form(drive, sheet["google_file_id"], "formId,responderUri"))
    for sheet, form in zip(sheets, found):
        for key in form_answers.keys_of(form or {}):
            ctx["forms"].setdefault(key, sheet)


async def _each(items: list, work, limit: int = 6) -> list:
    """``work(item)`` for every item, a few at a time, in order."""
    gate = asyncio.Semaphore(limit)

    async def one(item):
        async with gate:
            return await work(item)

    return list(await asyncio.gather(*(one(item) for item in items)))


async def list_work(teacher_id: str, class_id: str) -> dict:
    """The class's Classroom assignments that give each student a copy of Slides or hold a Google Form, newest
    first, with counts: the ones Lulia made, and the teacher's own (which wait for a setup until it is done)."""
    ctx = await asyncio.to_thread(_context, teacher_id, class_id)
    out = {"class_name": ctx["class_name"], "drive_ready": ctx["same_drive"], "linked": bool(ctx["courses"]),
           "slides_made": bool(ctx["files"] or ctx["forms"]), "work": [], "watch_enabled": ctx["watch_enabled"],
           "forms_watch_enabled": ctx["forms_watch_enabled"], "slides_watch_enabled": True,
           "slides_consent_required": ctx["slides_consent_required"], "writing": ctx["writing"]}
    if not ctx["courses"]:
        return out
    api = await _classroom(teacher_id, ctx)
    found: list[tuple[str, dict, Optional[dict]]] = []
    posted: list[tuple[str, dict]] = []
    for course_id in ctx["courses"]:
        rows = await api.pages(f"{CLASSROOM}/courses/{_q(course_id)}/courseWork", "courseWork", {
            "courseWorkStates": "PUBLISHED", "pageSize": 100, "orderBy": "updateTime desc",
            "fields": f"nextPageToken,courseWork({WORK_FIELDS})",
        })
        posted += [(course_id, row) for row in rows]
    await _learn_links(teacher_id, ctx, [row for _, row in posted])
    for course_id, row in posted:
        if sheet := _ours(ctx, class_id, course_id, row):
            found.append((course_id, row, sheet))
        elif _available_to_set_up(ctx, course_id, row) or _writing_doc(ctx, course_id, row):
            found.append((course_id, row, None))
    found.sort(key=lambda item: str(item[1].get("creationTime") or ""), reverse=True)
    found = found[:MAX_LISTED]

    rosters = {}
    # Resolve old gradebook rows on the teacher's page. The scheduled job never fetches names.
    missing = set() if ctx["slides_consent_required"] else await asyncio.to_thread(
        classroom_watch.missing_matches, teacher_id, class_id)
    roster_courses = {course for course, row, sheet in found if sheet and (
        _shared_roster(ctx, sheet, course) or (course, str(row["id"])) in missing)}
    if roster_courses:
        from src.lms_agents.tools.google_connections import GoogleConnectionError
        try:
            roster_api = await _classroom(teacher_id, ctx, require_roster=True)
        except GoogleConnectionError as exc:
            if exc.code != "roster_required":
                raise
        else:
            for course in roster_courses:
                people = await _people(roster_api, course)
                rosters[course] = await asyncio.to_thread(_match, teacher_id, class_id, people)

    async def states(item):
        course_id, row, _ = item
        # Preserve submission history while matching older and shared assignments.
        history = ",late,submissionHistory(stateHistory(state,stateTimestamp))" if (
            course_id in rosters) else ""
        return await api.pages(_submissions_url(course_id, str(row["id"])), "studentSubmissions", {
            "pageSize": 100, "fields": f"nextPageToken,studentSubmissions(id,userId,state{history})"})

    counted = await _each(found, states)
    graded = await asyncio.to_thread(_graded_counts, teacher_id, class_id)
    scoped = {}
    sent = await _responses_sent(teacher_id, ctx, [sheet for _, _, sheet in found])
    for (course_id, row, sheet), submissions in zip(found, counted):
        form = _is_form(sheet, row)
        doc = None if sheet else _writing_doc(ctx, course_id, row)
        done = graded.get((course_id, str(row["id"])), {})
        shared = bool(sheet and _shared_roster(ctx, sheet, course_id))
        roster = rosters.get(course_id)
        if shared:
            submissions = [s for s in submissions if str(s.get("userId")) in roster or
                           str(s.get("id")) in done.get("ids", [])] if roster is not None else None
        key = (course_id, str(row["id"]))
        if sheet and roster is not None and (shared or key in missing) and (not form or ctx["watch_enabled"]):
            scoped[key] = (sheet["assignment_id"], [
                {**s, "local_student": roster.get(str(s.get("userId")), {}).get("student_id")}
                for s in submissions], shared)
        out["work"].append({
            "course_id": course_id, "course": ctx["courses"][course_id], "coursework_id": str(row["id"]),
            "title": str(row.get("title") or (sheet or {}).get("title") or ("Google Forms quiz" if form else "Writing" if doc else "Student slides"))[:300],
            "url": _classroom_url(row.get("alternateLink"), course_id), "due": _due(row), "kind": FORM if form else "doc" if doc else "slides",
            # How many times the Form was sent, from every class it was given to; None when Lulia cannot open it yet.
            "responses": sent.get(sheet["google_file_id"]) if form and sheet else None,
            "assignment_id": (sheet or {}).get("assignment_id"), "own": sheet is None or bool(sheet.get("own")),
            "setup": None if doc else _setup_state(sheet), "total": len(submissions) if submissions is not None else None,
            # The file a setup opens first, so one chooser can hold the slides of several (Phase 146).
            "file_id": ((_their_form(row) if form else doc or _theirs(row)) or {}).get("id") if sheet is None else None,
            "turned_in": sum(s.get("state") in TURNED_IN for s in submissions) if submissions is not None else None,
            "started": None if submissions is None else 0 if form else sum(s.get("state") in STARTED for s in submissions),
            "graded": int(done.get("graded") or 0), "approved": int(done.get("approved") or 0),
        })
    watches = await asyncio.to_thread(classroom_watch.listed, teacher_id, class_id, scoped)
    for item in out["work"]:
        item["watch"] = watches.get((item["course_id"], item["coursework_id"]))
    return out


async def _responses_sent(teacher_id: str, ctx: dict, sheets: list) -> dict[str, Optional[int]]:
    """{a Form's id: how many responses it has} for the Forms among these sheets that Lulia may open."""
    ids = list(dict.fromkeys(sheet["google_file_id"] for sheet in sheets if sheet and sheet.get("kind") == FORM))
    if not ids or not ctx["same_drive"]:
        return {}
    drive = await _drive(teacher_id)

    async def count(form_id: str) -> Optional[int]:
        try:
            return len(await _responses(drive, form_id, "responseId"))
        except SyncError as exc:
            if exc.code in {"reconnect", "stale"}:
                raise
            return None                         # the list is still worth showing; opening the quiz says what is wrong

    return dict(zip(ids, await _each(ids, count)))


def _graded_counts(teacher_id: str, class_id: str) -> dict:
    with transaction() as cur:
        cur.execute(
            """SELECT p.course_id, p.coursework_id, COUNT(*) AS graded, ARRAY_AGG(p.google_submission_id) AS ids,
                      COUNT(*) FILTER (WHERE s.approved_at IS NOT NULL) AS approved
                 FROM classroom_papers p JOIN submissions s ON s.submission_id = p.submission_id
                WHERE p.teacher_id=%s AND p.class_id=%s GROUP BY p.course_id, p.coursework_id""",
            (teacher_id, class_id),
        )
        return {(row["course_id"], row["coursework_id"]): dict(row) for row in cur.fetchall()}


# ---------------------------------------------------------------------------
# One assignment
# ---------------------------------------------------------------------------
def _submissions_url(course_id: str, coursework_id: str) -> str:
    return f"{CLASSROOM}/courses/{_q(course_id)}/courseWork/{_q(coursework_id)}/studentSubmissions"


def _submission_fields(ctx):
    return SUBMISSION_FIELDS + ",submissionHistory(stateHistory(state,stateTimestamp))"


async def _work_of(teacher_id: str, class_id: str, course_id: str, coursework_id: str, *, fields: str = WORK_FIELDS,
                   **needs) -> tuple:
    """(context, Classroom api, the assignment) of a course linked to the class."""
    ctx = await asyncio.to_thread(_context, teacher_id, class_id)
    if course_id not in ctx["courses"]:
        raise SyncError("unlinked_course", "Link this Classroom course to the class first.", 409)
    if not ctx["same_drive"]:
        raise SyncError("drive_required", "Connect Google Drive with the same Google account first.", 409)
    api = await _classroom(teacher_id, ctx, **needs)
    work = await api.json("GET", f"{CLASSROOM}/courses/{_q(course_id)}/courseWork/{_q(coursework_id)}",
                          params={"fields": fields})
    await _learn_links(teacher_id, ctx, [work])
    return ctx, api, work


async def _target(teacher_id: str, class_id: str, course_id: str, coursework_id: str, *, setup: bool = False,
                  **needs) -> tuple:
    """(context, Classroom api, the assignment, our sheet), or why it cannot be graded. With ``setup``
    the teacher's own slides are let through before they are set up, and the sheet may be None."""
    ctx, api, work = await _work_of(teacher_id, class_id, course_id, coursework_id, **needs)
    sheet = _ours(ctx, class_id, course_id, work)
    if not sheet and _writing_doc(ctx, course_id, work):
        raise SyncError("writing", "This assignment is writing in a Google Doc. It gets feedback, not a grade.", 409)
    if not sheet and not _available_to_set_up(ctx, course_id, work):
        raise SyncError("not_ours", "This Classroom assignment has no student slides or Google Form Lulia can grade "
                                    "for this class.", 409)
    if not setup and _setup_state(sheet):
        raise SyncError("setup_needed", FORM_NOT_SET_UP if _is_form(sheet, work) else NOT_SET_UP, 409)
    return ctx, api, work, sheet


async def _people(api, course_id: str) -> dict[str, str]:
    """{Google's id: full name} for the course. Held for this request only."""
    rows = await api.pages(f"{CLASSROOM}/courses/{_q(course_id)}/students", "students", {
        "pageSize": 100, "fields": "nextPageToken,students(userId,profile(name(fullName)))"})
    out = {}
    for row in rows:
        name = " ".join(str(((row.get("profile") or {}).get("name") or {}).get("fullName") or "").split())
        if row.get("userId"):
            out[str(row["userId"])] = name[:120]
    return out


def person_key(teacher_id: str, user_id: str) -> str:
    return hashlib.sha256(f"{teacher_id}:{user_id}".encode()).hexdigest()[:40]


def _match(teacher_id: str, class_id: str, people: dict[str, str]) -> dict[str, dict]:
    """{Google's id: {student_id, label, name, how}} for the class list. A name is never guessed: the
    same words in any order are the same student, and a student the teacher picked is remembered."""
    from src.lms_agents.tools.school_gradebook import pair
    from src.lms_agents.tools.sheet_codes import student_label

    with transaction() as cur:
        cur.execute("SELECT student_id::text AS student_id, class_number, display_name FROM students "
                    "WHERE class_id=%s::uuid AND active", (class_id,))
        roster = [dict(row) for row in cur.fetchall()]
        cur.execute(
            """SELECT DISTINCT ON (p.person_key) p.person_key, s.student_id::text AS student_id
                 FROM classroom_papers p JOIN submissions s ON s.submission_id = p.submission_id
                WHERE p.teacher_id=%s AND p.class_id=%s::uuid AND s.student_id IS NOT NULL
                ORDER BY p.person_key, p.graded_at DESC NULLS LAST""",
            (teacher_id, class_id),
        )
        remembered = {row["person_key"]: row["student_id"] for row in cur.fetchall()}
    by_id = {row["student_id"]: row for row in roster}
    out: dict[str, dict] = {}
    for user_id in people:
        student = by_id.get(remembered.get(person_key(teacher_id, user_id)) or "")
        if student:
            out[user_id] = {"student_id": student["student_id"], "label": student_label(student), "how": "same",
                            "name": student["display_name"]}
    taken = {found["student_id"] for found in out.values()}
    rest = [{"name": name, "user_id": user_id} for user_id, name in people.items() if user_id not in out and name]
    for row in pair(rest, [student for student in roster if student["student_id"] not in taken]):
        if row["student_id"]:
            out[row["user_id"]] = {"student_id": row["student_id"], "label": student_label(by_id[row["student_id"]]),
                                   "how": row["how"], "name": by_id[row["student_id"]]["display_name"]}
    return out


def _copies(submission: dict, link_has: str = "/presentation/") -> list[dict]:
    """The Drive files a student turned in that can be the slides: the Slides files, else every file."""
    files = []
    for attachment in (submission.get("assignmentSubmission") or {}).get("attachments") or []:
        drive = attachment.get("driveFile") or {}
        if re.fullmatch(r"[A-Za-z0-9_-]{5,256}", str(drive.get("id") or "")):
            link = str(drive.get("alternateLink") or "")
            files.append({"id": str(drive["id"]), "url": link if link.startswith("https://") and ".google.com/" in link else None,
                          "slides": link_has in link})
    return [f for f in files if f["slides"]] or files


async def _open_file(drive, file_id: str) -> Optional[dict]:
    """The file's kind and when it changed, or None when Google has not let Lulia open it."""
    try:
        found = await drive.json("GET", f"{DRIVE}/files/{_q(file_id)}",
                                 params={"fields": "id,mimeType,modifiedTime,trashed", "supportsAllDrives": "true"})
    except SyncError as exc:
        if exc.code in {"not_found", "permission"}:
            return None
        raise
    return None if found.get("trashed") else found


async def opened_files(teacher_id: str, file_ids: list[str]) -> dict:
    """Which of these files Google already lets Lulia open (Phase 147). Google's chooser lists only the files Lulia
    cannot open yet, so the page asks for the rest and skips the chooser when there is none. The answer comes from the
    teacher's own Drive connection, which sees only files the teacher chose or Lulia made."""
    ids = list(dict.fromkeys(file_ids))
    drive = await _drive(teacher_id)
    found = await _each(ids, lambda file_id: _open_file(drive, file_id))
    return {"opened": [file_id for file_id, file in zip(ids, found) if file]}


def _stored(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict[str, dict]:
    with transaction() as cur:
        cur.execute(
            """SELECT p.google_submission_id, p.file_modified, p.file_url, p.note, p.sent_grade,
                      p.submission_id::text AS submission_id,
                      to_char(p.graded_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') AS graded_at,
                      s.status, s.approved_at, s.student_id::text AS student_id, s.student_name,
                      SUM(g.points_earned) AS earned, SUM(g.points_possible) AS possible
                 FROM classroom_papers p
                 JOIN submissions s ON s.submission_id = p.submission_id
                 LEFT JOIN grades g ON g.submission_id = s.submission_id
                WHERE p.teacher_id=%s AND p.class_id=%s AND p.course_id=%s AND p.coursework_id=%s
                GROUP BY p.paper_id, s.submission_id""",
            (teacher_id, class_id, course_id, coursework_id),
        )
        return {row["google_submission_id"]: dict(row) for row in cur.fetchall()}


def _blank_reads(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict[str, str]:
    """Copies not turned in that Lulia read with nothing typed: {Classroom's submission id: the file's time then}."""
    with transaction() as cur:
        cur.execute(
            """SELECT google_submission_id, file_modified FROM classroom_papers
                WHERE teacher_id=%s AND class_id=%s AND course_id=%s AND coursework_id=%s
                  AND submission_id IS NULL AND content_hash=%s""",
            (teacher_id, class_id, course_id, coursework_id, BLANK),
        )
        return {row["google_submission_id"]: row["file_modified"] for row in cur.fetchall()}


def _paper_view(row: dict) -> dict:
    from src.lms_agents.tools.grade_review import review_state

    earned, possible = float(row["earned"] or 0), float(row["possible"] or 0)
    return {"submission_id": row["submission_id"], "review_state": review_state(row["status"], row["approved_at"]),
            "earned": round(earned, 2), "possible": round(possible, 2),
            "percentage": round(earned / possible * 100, 1) if possible else None,
            "sent": float(row["sent_grade"]) if row["sent_grade"] is not None else None, "note": row["note"]}


def _record_turn_ins(class_id: str, assignment_id: str, seen: dict[str, Optional[bool]], *,
                     whole: bool, slides_ready=False) -> None:
    """Who turned the assignment in on Classroom, as Lulia just saw it, for the gradebook (Phase 159): a student
    who turned it in but whose copy is not graded yet is not missing there. ``whole``: ``seen`` is everyone Classroom
    listed, so anyone else is forgotten. Only a student of this class is kept, by Lulia's own id. None: Lulia cannot
    tell, so nothing is kept and the gradebook says nothing of them."""
    unsure = [student_id for student_id, turned_in in seen.items() if turned_in is None]
    seen = {student_id: turned_in for student_id, turned_in in seen.items() if turned_in is not None}
    with transaction() as cur:
        if whole:
            cur.execute("DELETE FROM classroom_turn_ins WHERE assignment_id=%s::uuid AND class_id=%s::uuid "
                        "AND NOT (student_id::text = ANY(%s))", (assignment_id, class_id, list(seen)))
        elif unsure:
            cur.execute("DELETE FROM classroom_turn_ins WHERE assignment_id=%s::uuid AND class_id=%s::uuid "
                        "AND student_id::text = ANY(%s)", (assignment_id, class_id, unsure))
        for student_id, turned_in in seen.items():
            cur.execute(
                """INSERT INTO classroom_turn_ins (assignment_id, class_id, student_id, turned_in, slides_ready, seen_at)
                   SELECT %s::uuid, %s::uuid, s.student_id, %s, %s, NOW() FROM students s
                   WHERE s.student_id = %s::uuid AND s.class_id = %s::uuid
                   ON CONFLICT (assignment_id, class_id, student_id)
                   DO UPDATE SET turned_in=excluded.turned_in, slides_ready=excluded.slides_ready, seen_at=now()""",
                (assignment_id, class_id, bool(turned_in), slides_ready, student_id, class_id),
            )


async def work_detail(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict:
    """Who turned the assignment in, whose copy Lulia may open, and what is graded. A copy that was not turned in
    is graded like one that was (``turned_in`` says which), unless it had nothing typed in it (``blank``). For a
    Google Form, whose response is in, and which responses the teacher has to place (``form``)."""
    ctx, api, work, sheet = await _target(teacher_id, class_id, course_id, coursework_id, require_roster=True)
    form = sheet.get("kind") == FORM
    people = await _people(api, course_id)
    submissions = await api.pages(_submissions_url(course_id, coursework_id), "studentSubmissions", {
        "pageSize": 100, "fields": f"nextPageToken,studentSubmissions({_submission_fields(ctx)})"})
    matched, stored, blank = await asyncio.gather(
        asyncio.to_thread(_match, teacher_id, class_id, people),
        asyncio.to_thread(_stored, teacher_id, class_id, course_id, coursework_id),
        asyncio.to_thread(_blank_reads, teacher_id, class_id, course_id, coursework_id),
    )
    drive = await _drive(teacher_id)
    room = None
    if form:
        owners = {str(s.get("id")): str(s.get("userId") or "") for s in submissions}
        room = await _form_room(drive, teacher_id, class_id, sheet, people, matched, stored, owners)
    key_saved = ""
    if sheet.get("own"):
        key_saved = str(own_slides.own_meta(await asyncio.to_thread(_sheet_row, sheet["assignment_id"])).get("key_saved")
                        or "")

    async def row(submission: dict) -> dict:
        user_id = str(submission.get("userId") or "")
        paper = stored.get(str(submission["id"]))
        match = matched.get(user_id)
        copies = _copies(submission)
        out = {"id": str(submission["id"]), "name": people.get(user_id) or "A student no longer in the course",
               "student_id": (paper or {}).get("student_id") or (match or {}).get("student_id"),
               "matched": bool(match), "late": bool(submission.get("late")),
               "returned": submission.get("state") == "RETURNED", "file_ids": [],
               "url": copies[0]["url"] if copies else None, "paper": _paper_view(paper) if paper else None,
               "turned_in": submission.get("state") in TURNED_IN}
        if room:
            return _form_row(out, room, user_id, paper, key_saved)
        if submission.get("state") not in TURNED_IN + STARTED or (not copies and not out["turned_in"]):
            return {**out, "status": "graded" if paper else "not_turned_in"}
        if not copies:
            return {**out, "status": "graded" if paper else "no_slides"}
        opened = [await _open_file(drive, copy["id"]) for copy in copies]
        if not any(opened):
            return {**out, "status": "needs_file", "file_ids": [copy["id"] for copy in copies]}
        newest = max(str(found.get("modifiedTime") or "") for found in opened if found)
        if paper and key_saved and str(paper.get("graded_at") or "") < key_saved:
            return {**out, "status": "key_changed"}
        if paper:
            return {**out, "status": "graded" if paper["file_modified"] == newest else "changed"}
        if not out["turned_in"] and blank.get(out["id"]) == newest:
            return {**out, "status": "blank"}
        return {**out, "status": "ready"}

    if _shared_roster(ctx, sheet, course_id):
        submissions = [s for s in submissions if str(s.get("userId")) in matched or str(s.get("id")) in stored]
    rows = await _each([s for s in submissions if s.get("id")], row)
    rows.sort(key=lambda r: r["name"].casefold())
    view, other = await asyncio.to_thread(_form_view, teacher_id, class_id, room) if room else (None, {})
    seen: dict[str, Optional[bool]] = {}
    for item in rows:
        if item["student_id"]:
            seen[item["student_id"]] = seen.get(item["student_id"], False) or item["turned_in"]
    if view and _unplaced(view):
        seen = {student_id: turned_in or None for student_id, turned_in in seen.items()}
    await asyncio.to_thread(_record_turn_ins, class_id, sheet["assignment_id"], seen, whole=True)
    title = str(work.get("title") or sheet["title"] or ("Google Forms quiz" if form else "Student slides"))[:300]
    watch, pending = None, {}
    if not form or ctx["watch_enabled"]:
        direct = room and ctx["forms_watch_enabled"]
        responses = form_watch.on_page(room, submissions, other) if direct and view["opened"] else None
        local = {r["id"]: r for r in rows}
        statuses = [{**s, "local_student": local[str(s["id"])]["student_id"],
                     "no_attachment": not form and not _copies(s),
                     "needs_access": local[str(s["id"])]["status"] == "needs_file"}
                    for s in submissions if s.get("id")]
        watch, pending = await asyncio.to_thread(
            classroom_watch.detail, teacher_id, class_id, course_id, coursework_id, sheet["assignment_id"], title,
            statuses, shared=_shared_roster(ctx, sheet, course_id), slides=not form,
            form_id=room["form_id"] if direct else None, responses=responses,
        )
    for item in rows:
        item["new_submission"] = pending.get(item["id"], {}).get("pending")
        item["direct_submission"] = bool(pending.get(item["id"], {}).get("direct"))
    points = work.get("maxPoints")
    return {
        "course_id": course_id, "course": ctx["courses"][course_id], "coursework_id": coursework_id,
        "title": title, "watch_enabled": ctx["watch_enabled"], "watch": watch,
        "forms_watch_enabled": ctx["forms_watch_enabled"],
        "slides_watch_enabled": True, "slides_consent_required": ctx["slides_consent_required"],
        "url": _classroom_url(work.get("alternateLink"), course_id), "due": _due(work), "kind": FORM if form else "slides",
        "form": view,
        "assignment_id": sheet["assignment_id"], "class_name": ctx["class_name"], "papers": rows,
        "max_points": points if type(points) in (int, float) and points > 0 else None,
        "from_lulia": work.get("associatedWithDeveloper") is True, "own": bool(sheet.get("own")),
    }


# ---------------------------------------------------------------------------
# A Google Forms quiz: whose response is whose
# ---------------------------------------------------------------------------
def _known_whos(teacher_id: str, class_id: str) -> dict[str, str]:
    """{a mark of a name or an email given on a Form: Lulia's student}, from papers the teacher approved. A mark two
    students have had says nothing."""
    with transaction() as cur:
        cur.execute(
            """SELECT w.mark, MIN(s.student_id::text) AS student_id
                 FROM classroom_papers p JOIN submissions s ON s.submission_id = p.submission_id
                CROSS JOIN LATERAL jsonb_array_elements_text(
                      CASE WHEN jsonb_typeof(s.ocr_responses->'who') = 'array' THEN s.ocr_responses->'who'
                           ELSE '[]'::jsonb END) AS w(mark)
                WHERE p.teacher_id=%s AND p.class_id=%s::uuid AND s.student_id IS NOT NULL AND s.approved_at IS NOT NULL
                GROUP BY w.mark HAVING COUNT(DISTINCT s.student_id) = 1""",
            (teacher_id, class_id),
        )
        return {row["mark"]: row["student_id"] for row in cur.fetchall()}


def _users_of(teacher_id: str, course_id: str, coursework_id: str, people: dict[str, str]) -> dict[str, str]:
    """{Classroom's submission id: Google's id for its student} for the papers graded so far. Lulia keeps only a
    one-way mark of Google's id, so it is found by marking everyone in the course."""
    with transaction() as cur:
        cur.execute("SELECT google_submission_id, person_key FROM classroom_papers WHERE teacher_id=%s AND course_id=%s "
                    "AND coursework_id=%s", (teacher_id, course_id, coursework_id))
        rows = cur.fetchall()
    marks = {person_key(teacher_id, user): user for user in people}
    return {row["google_submission_id"]: marks[row["person_key"]] for row in rows if row["person_key"] in marks}


async def _form_room(drive, teacher_id: str, class_id: str, sheet: dict, people: dict[str, str], matched: dict[str, dict],
                     stored: dict[str, dict], owners: dict[str, str]) -> dict:
    """The Form, its responses, and who each is from: ``{form_id, form, questions, by_user, loose, count}``. ``by_user``
    holds each Classroom student's responses, newest first; ``loose`` the ones code cannot place. ``owners`` says
    whose each Classroom submission is. ``form`` is None when Google will not let Lulia open it."""
    form_id = sheet["google_file_id"]
    form = await _form(drive, form_id)
    room = {"form_id": form_id, "form": form, "questions": [], "by_user": {}, "loose": [], "count": 0}
    if form is None:
        return room
    questions, _ = form_answers.read_form(form)
    responses = form_answers.read_responses(await _responses(drive, form_id), questions)
    groups = form_answers.grouped(responses, teacher_id, class_id)
    # A response a paper was graded from is that student's, whoever matched it: code, or the teacher.
    held = {form_answers.response_in(paper.get("file_url")): owners.get(key) for key, paper in stored.items()}
    for group in groups:
        owner = next((held[r.id] for r in group["responses"] if held.get(r.id) in people), None)
        if owner:
            group.update(person=owner, how="same")
    known = await asyncio.to_thread(_known_whos, teacher_id, class_id)
    user_of = {match["student_id"]: user for user, match in matched.items()}
    names = {user: [name, (matched.get(user) or {}).get("name") or ""] for user, name in people.items()}
    form_answers.match_people(groups, names, {mark: user_of[s] for mark, s in known.items() if s in user_of})
    for group in groups:
        if not group["person"]:
            room["loose"].append(group)
            continue
        mine = room["by_user"].setdefault(group["person"], {"responses": [], "how": group["how"]})
        mine["responses"] = sorted([*mine["responses"], *group["responses"]],
                                   key=lambda r: form_answers.response_time(r.sent), reverse=True)
    return {**room, "questions": questions, "count": len(responses)}


def _form_row(out: dict, room: dict, user_id: str, paper: Optional[dict], key_saved: str) -> dict:
    """One student's line for a Form. A student whose response is in has turned it in, whatever Classroom says:
    pressing Mark as done there is a second step many never take."""
    mine = room["by_user"].get(user_id)
    out = {**out, "url": (paper or {}).get("file_url"), "typed": None, "sent_times": len(mine["responses"]) if mine else 0}
    if room["form"] is None:
        return {**out, "status": "graded"} if paper else {**out, "status": "needs_file", "file_ids": [room["form_id"]]}
    if mine is None:
        return {**out, "status": "graded" if paper else "no_response" if out["turned_in"] else "not_turned_in"}
    newest = mine["responses"][0]
    out.update(turned_in=True, url=form_answers.response_url(room["form_id"], newest.id),
               typed=(newest.name or None) if mine["how"] != "same" else None)
    if paper and key_saved and str(paper.get("graded_at") or "") < key_saved:
        return {**out, "status": "key_changed"}
    if paper:
        same = (form_answers.response_time(paper["file_modified"]) == form_answers.response_time(newest.sent)
                and form_answers.response_in(paper.get("file_url")) == newest.id)
        return {**out, "status": "graded" if same else "changed"}
    return {**out, "status": "ready"}


def _elsewhere(teacher_id: str, class_id: str, loose: list[dict]) -> dict[int, str]:
    """{which loose response: the teacher's other class whose list has that very name}. One Form is often given to
    two classes, and the other class's responses are not a puzzle for this one."""
    from src.lms_agents.tools.school_gradebook import name_words

    with transaction() as cur:
        cur.execute(
            """SELECT s.display_name, c.name FROM students s JOIN classes c ON c.class_id = s.class_id
                WHERE c.teacher_id=%s AND c.class_id <> %s::uuid AND s.active AND c.archived_at IS NULL""",
            (teacher_id, class_id),
        )
        classes: dict[str, set] = {}
        for row in cur.fetchall():
            key = " ".join(sorted(name_words(row["display_name"] or "")))
            if " " in key:
                classes.setdefault(key, set()).add(row["name"])
    return {i: sorted(classes[group["key"]])[0] for i, group in enumerate(loose) if group["key"] in classes}


def _form_view(teacher_id: str, class_id: str, room: dict) -> tuple[dict, dict[int, str]]:
    """The teacher's view and which loose groups it has set aside for other classes."""
    other = _elsewhere(teacher_id, class_id, room["loose"]) if room["loose"] else {}
    counts: dict[str, int] = {}
    for name in other.values():
        counts[name] = counts.get(name, 0) + 1
    newest = [group["responses"][0] for i, group in enumerate(room["loose"]) if i not in other][:200]
    return {
        "opened": room["form"] is not None, "file_id": room["form_id"], "responses": room["count"],
        "url": f"https://docs.google.com/forms/d/{room['form_id']}/edit",
        "loose": [{"response_id": r.id, "name": r.name or None, "email": r.email or None, "sent": r.sent,
                   "url": form_answers.response_url(room["form_id"], r.id)} for r in newest],
        "elsewhere": [{"class_name": name, "count": count} for name, count in sorted(counts.items())],
    }, other


def _unplaced(view: dict) -> bool:
    """Whether a student with no response may still have sent one: the Form is closed to Lulia, or a response waits
    for the teacher to say whose it is. Nobody is missing the quiz until then, as nobody in a scanned stack is
    while a paper has no name."""
    return not view["opened"] or bool(view["loose"])


# ---------------------------------------------------------------------------
# Grading one paper
# ---------------------------------------------------------------------------
def _claim(teacher_id: str, class_id: str, course_id: str, coursework_id: str, google_submission_id: str,
           sheet: dict, user_id: str) -> dict:
    """This copy's row, held while it is graded, so two windows cannot grade it twice."""
    with transaction() as cur:
        cur.execute(
            """INSERT INTO classroom_papers (teacher_id, class_id, assignment_id, course_id, coursework_id,
                                             google_submission_id, person_key)
               VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s)
               ON CONFLICT (teacher_id, course_id, coursework_id, google_submission_id) DO NOTHING""",
            (teacher_id, class_id, sheet["assignment_id"], course_id, coursework_id, google_submission_id,
             person_key(teacher_id, user_id)),
        )
        cur.execute(
            """UPDATE classroom_papers SET grading_until = NOW() + make_interval(secs => %s),
                      assignment_id = %s::uuid
                WHERE teacher_id=%s AND class_id=%s::uuid AND course_id=%s AND coursework_id=%s AND google_submission_id=%s
                  AND (grading_until IS NULL OR grading_until < NOW())
            RETURNING paper_id::text AS paper_id, submission_id::text AS submission_id, content_hash""",
            (LEASE_SECONDS, sheet["assignment_id"], teacher_id, class_id, course_id, coursework_id, google_submission_id),
        )
        row = cur.fetchone()
    if not row:
        raise SyncError("already_grading", "This work is being graded in another window.", 409)
    return dict(row)


def _release(paper_id: str) -> None:
    with transaction() as cur:
        cur.execute("UPDATE classroom_papers SET grading_until = NULL WHERE paper_id=%s::uuid", (paper_id,))


def _sheet_row(assignment_id: str) -> dict:
    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s::uuid", (assignment_id,))
        row = cur.fetchone()
    if not row:
        raise SyncError("assignment_not_found", "The sheet behind this work is no longer in Lulia.", 404)
    return dict(row)


async def _file_bytes(drive, found: dict) -> Optional[bytes]:
    """A Slides file (or a PowerPoint a student uploaded instead) as PowerPoint bytes; None for any other kind."""
    url = f"{DRIVE}/files/{_q(found['id'])}"
    try:
        if found.get("mimeType") == SLIDES:
            response = await drive.request("GET", f"{url}/export", params={"mimeType": PPTX}, timeout=60)
        elif found.get("mimeType") == PPTX:
            response = await drive.request("GET", url, params={"alt": "media", "supportsAllDrives": "true"}, timeout=60)
        else:
            return None
    except SyncError as exc:
        if exc.code in {"permission", "too_large"}:
            raise SyncError("file_too_large", "Google would not hand over this copy. It may be larger than 10 MB.", 422) from None
        raise
    return response.content


def _moment(value: Any) -> Optional[datetime]:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else None


def _assigned_at(work: dict) -> Optional[datetime]:
    """When the class got its copies: when the assignment was posted, or the time it was scheduled for."""
    moments = [m for m in (_moment(work.get("creationTime")), _moment(work.get("scheduledTime"))) if m]
    return max(moments) if moments else None


EARLIER_TRIES = 4          # earlier versions of the slides Lulia downloads at most, on one tap


def _when(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _revision_file(drive, url: str, revision_id: str) -> Optional[bytes]:
    """One earlier version of a Slides file as PowerPoint, through its export link; None when Google will
    not hand it over. Every way it can fail is logged, with no file contents (Phase 158)."""
    try:
        revision = await drive.json("GET", f"{url}/{_q(revision_id)}", params={"fields": "exportLinks"})
        links = revision.get("exportLinks") or {}
        link = links.get(PPTX)
        if not link:
            log.info(f"[classroom_work] version {revision_id}: no PowerPoint export link ({len(links)} links)")
            return None
        data = await drive.google_file(str(link), timeout=60)
    except SyncError as exc:
        log.info(f"[classroom_work] version {revision_id}: not downloaded ({exc.code})")
        return None
    if not data.startswith(b"PK"):
        log.info(f"[classroom_work] version {revision_id}: the download is not a PowerPoint file ({len(data)} bytes)")
        return None
    return data


async def _earlier_layout(drive, found: dict, work: dict, boxes_now: int) -> tuple[Optional[dict], bool]:
    """(the boxes of an earlier version with more of them than the file has now, whether Lulia could read no
    earlier version at all), when the file changed after the class got it (Phases 155 and 158). A teacher may
    type the answers into their own file in class, so its boxes are full by the time Lulia reads it, while
    Drive still keeps the blank version. The version saved last before the assignment was posted comes first;
    older ones and ones saved after it (an assignment drafted before the slides were finished) are tried when it
    has no more boxes than the file now."""
    assigned, changed = _assigned_at(work), _moment(found.get("modifiedTime"))
    if assigned is None or changed is None or changed <= assigned:
        log.info(f"[classroom_work] slides unchanged since assigned: assigned {assigned and _when(assigned)}, "
                 f"changed {changed and _when(changed)}")
        return None, False
    url = f"{DRIVE}/files/{_q(found['id'])}/revisions"
    try:
        revisions = await drive.pages(url, "revisions", {"fields": "nextPageToken,revisions(id,modifiedTime)",
                                                         "pageSize": 1000})
    except SyncError as exc:
        log.info(f"[classroom_work] no list of earlier versions ({exc.code})")
        return None, True
    dated = sorted(((m, str(r["id"])) for r in revisions if r.get("id") and (m := _moment(r.get("modifiedTime")))),
                   reverse=True)
    earlier = [entry for entry in dated if entry[0] < changed - timedelta(seconds=2)]   # not the file as it is now
    given = [entry for entry in earlier if entry[0] <= assigned]
    after = [entry for entry in earlier if entry[0] > assigned]
    tries = (given[:2] + after[-1:] + given[2:])[:EARLIER_TRIES]       # after[-1]: the first saved after
    log.info(f"[classroom_work] {len(dated)} versions, {len(given)} from before {_when(assigned)}; "
             f"trying {[revision_id for _, revision_id in tries]}")
    best, read = None, False
    for saved, revision_id in tries:
        data = await _revision_file(drive, url, revision_id)
        if data is None:
            continue
        try:
            layout = own_slides.find_boxes(await asyncio.to_thread(slide_answers.read_deck, data))
        except slide_answers.UnreadableSlides:
            log.info(f"[classroom_work] version {revision_id}: not readable as slides")
            continue
        read = True
        log.info(f"[classroom_work] version {revision_id} of {_when(saved)}: {len(layout['boxes'])} boxes, "
                 f"{boxes_now} now")
        if len(layout["boxes"]) > (len(best[1]["boxes"]) if best else boxes_now):
            best = (saved, layout)
            if saved <= assigned:
                break                                      # the version the class got, with its boxes
    if best is None:
        return None, not read
    return {**best[1], "as_assigned": _when(best[0])}, False


async def _questions(drive, sheet: dict, row: dict, work: dict, files: dict) -> list:
    """What to look for, from the file the class was given. Kept a few minutes: it holds no student's work."""
    given_id = next((str(d["driveFile"]["id"]) for m in work.get("materials") or []
                     if (d := m.get("driveFile") or {}) and str((d.get("driveFile") or {}).get("id") or "") in files), "")
    key = (sheet["assignment_id"], given_id)
    kept = _TEMPLATES.get(key)
    if kept and kept[0] > time.monotonic():
        return kept[1]
    given = None
    if given_id:
        try:
            found = await _open_file(drive, given_id)
            given = await _file_bytes(drive, found) if found else None
        except SyncError as exc:
            log.info(f"[classroom_work] the class's own slides were not readable: {exc.code}")
    variant = str(files.get(given_id, {}).get("variant") or "")
    legacy_math = None
    if re.fullmatch(r"(?:chromebook|classroom)-s[34](?:-a)?", variant):
        legacy_math = "steps"
    elif re.fullmatch(r"(?:chromebook|classroom)(?:-s[12])?(?:-a)?", variant):
        legacy_math = "single"
    questions = await asyncio.to_thread(slide_answers.questions_for, row, given, legacy_math=legacy_math)
    if not questions:
        raise SyncError("no_questions", "Lulia could not find the questions on these slides.", 422)
    if len(_TEMPLATES) > 50:
        _TEMPLATES.clear()
    _TEMPLATES[key] = (time.monotonic() + _TEMPLATE_SECONDS, questions)
    return questions


def _form_asks(sheet: dict, row: dict, questions: list) -> list:
    """What to read for each question of the key, from the Form as it stands. SYNC: run it on a thread. A question the
    teacher took out of the Form was never asked, so it is left out of the paper, not marked wrong."""
    if sheet.get("own"):
        asks, gone = form_answers.own_asks(own_slides.own_meta(row), row, questions)
    else:
        from src.lms_agents.tools.google_exports import form_plan
        asks, gone = form_answers.lulia_asks(form_plan(row), questions)
    if gone:
        log.info(f"[classroom_work] {len(gone)} questions of {sheet['assignment_id']} are not in its Form")
    if not asks:
        raise SyncError("no_questions", "Lulia could not find this quiz's questions in the Form.", 422)
    return asks


def _fingerprint(read: slide_answers.Answers, key: Any = None) -> str:
    """What was read, and for the teacher's own slides the key it was marked against, so a copy is
    graded again when either changes."""
    parts = [sorted(read.answers.items()), sorted(read.work.items()), sorted(read.notes.items())]
    if key is None:          # unchanged for Lulia's slides, so their stored copies are not graded again
        value = json.dumps(parts, ensure_ascii=False)
    else:
        value = json.dumps([*parts, key], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(value.encode()).hexdigest()[:40]


def _grade_and_store(teacher_id: str, class_id: str, sheet: dict, claim: dict, read: slide_answers.Answers, *,
                     match: Optional[dict], name: str, file: dict, modified: str, key: Any = None,
                     watch_submission: Optional[dict] = None, form: Optional[dict] = None) -> dict:
    """Grade one copy and put it in the place of the student's earlier draft of it. SYNC: run it on a thread.
    ``form`` is what only a Form's response has: ``{marks, only, who, notes}`` (``_read_response``)."""
    from src.lms_agents.crews.grading_crew import delete_submission, grade_typed_copy
    from src.lms_agents.tools import lulia_watchers
    from src.lms_agents.tools.roster_privacy import load_roster

    student_id = (match or {}).get("student_id")
    print_hash = _fingerprint(read, key)
    earlier = None
    if claim["submission_id"]:
        with transaction() as cur:
            cur.execute(
                """SELECT s.student_id::text AS student_id,
                          (s.approved_at IS NOT NULL OR EXISTS (SELECT 1 FROM grades g
                              WHERE g.submission_id = s.submission_id AND g.teacher_override)) AS corrected
                     FROM submissions s WHERE s.submission_id=%s::uuid""",
                (claim["submission_id"],),
            )
            earlier = cur.fetchone()
            if earlier and claim["content_hash"] == print_hash:
                # Nothing the student typed has changed: the marks, and any the teacher set, stay as they are.
                if student_id and not earlier["student_id"]:
                    cur.execute("UPDATE submissions SET student_id=%s::uuid, student_name=%s WHERE submission_id=%s::uuid",
                                (student_id, match["label"], claim["submission_id"]))
                cur.execute("UPDATE classroom_papers SET file_modified=%s, file_url=%s, grading_until=NULL, graded_at=NOW() "
                            "WHERE paper_id=%s::uuid", (modified, file["url"], claim["paper_id"]))
                if watch_submission:
                    classroom_watch.graded(cur, teacher_id, class_id, claim["paper_id"], watch_submission, sheet["title"])
                return {"status": "unchanged", "submission_id": claim["submission_id"]}
    # A student the teacher already named keeps that name.
    if earlier and earlier["student_id"]:
        student_id = earlier["student_id"]
    notes = list((form or {}).get("notes") or [])
    if student_id and (match or {}).get("how") == "close" and not (earlier and earlier["student_id"]) \
            and NOT_SURE_WHO not in notes:
        notes.append(NOT_SURE_WHO)
    if earlier and earlier["corrected"]:
        notes.append(KEPT_BOTH)
    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
        label = name or None
        if student_id:
            cur.execute("SELECT class_number, display_name FROM students WHERE student_id=%s::uuid", (student_id,))
            if student := cur.fetchone():
                from src.lms_agents.tools.sheet_codes import student_label
                label = student_label(dict(student))
    result = grade_typed_copy(
        sheet["assignment_id"], read.answers, notes=read.notes, work=read.work, student_id=student_id,
        student_name=label, class_id=class_id, roster=roster, force_review=bool(notes) or not student_id,
        **({"marks": form["marks"], "only": form["only"], "who": form["who"]} if form else {}),
    )
    if result.get("error"):
        raise SyncError("assignment_not_found", "The sheet behind this work is no longer in Lulia.", 404)
    with transaction() as cur:
        if earlier and not earlier["corrected"]:
            cur.execute("UPDATE classroom_papers SET submission_id=NULL WHERE paper_id=%s::uuid", (claim["paper_id"],))
            delete_submission(cur, claim["submission_id"])
        cur.execute(
            """UPDATE classroom_papers SET submission_id=%s::uuid, content_hash=%s, file_modified=%s, file_url=%s,
                      note=%s, graded_at=NOW(), grading_until=NULL WHERE paper_id=%s::uuid""",
            (result["submission_id"], print_hash, modified, file["url"], " ".join(notes) or None, claim["paper_id"]),
        )
        if watch_submission:
            classroom_watch.graded(cur, teacher_id, class_id, claim["paper_id"], watch_submission, sheet["title"])
        lulia_watchers.touch(cur, teacher_id)
    return {"status": "graded", "submission_id": result["submission_id"], "flagged": len(result["flagged_questions"])}


def _is_blank(read: slide_answers.Answers) -> bool:
    """Nothing typed anywhere Lulia reads: no answer and no working."""
    return not any(str(text or "").strip() for text in read.answers.values()) and \
        not any(str(line or "").strip() for lines in read.work.values() for line in lines)


def _record_blank(paper_id: str, modified: str, url: Optional[str]) -> None:
    with transaction() as cur:
        cur.execute("UPDATE classroom_papers SET content_hash=%s, file_modified=%s, file_url=%s, grading_until=NULL "
                    "WHERE paper_id=%s::uuid AND submission_id IS NULL", (BLANK, modified, url, paper_id))


async def _read_response(drive, teacher_id: str, class_id: str, sheet: dict, people: dict[str, str], matched: dict[str, dict],
                         stored: dict[str, dict], owners: dict[str, str], user_id: str, response_id: Optional[str]) -> dict:
    """The response to grade for one student, read: ``{read, file, modified, key, form}``. ``response_id`` is one the
    teacher said is this student's; it must be one nobody else has."""
    room = await _form_room(drive, teacher_id, class_id, sheet, people, matched, stored, owners)
    if room["form"] is None:
        raise SyncError("needs_file", FORM_GONE, 409)
    mine = room["by_user"].get(user_id)
    if response_id and not any(r.id == response_id for r in (mine or {}).get("responses") or []):
        chosen = next((g for g in room["loose"] if any(r.id == response_id for r in g["responses"])), None)
        if chosen is None:
            raise SyncError("response_taken", "That response is already another student's. Refresh the page.", 409)
        mine = {"responses": chosen["responses"], "how": "same"}
    if not mine:
        raise SyncError("no_response", "Lulia found no response with this student's name on it.", 409)
    notes = []
    if mine["how"] != "same" and not response_id:
        notes.append(FIRST_NAME_ONLY if mine["how"] == "first" else NOT_SURE_WHO)
    if len(mine["responses"]) > 1:
        notes.append(SENT_AGAIN.format(n=len(mine["responses"])))
    newest = mine["responses"][0]
    row = await asyncio.to_thread(_sheet_row, sheet["assignment_id"])
    asks = await asyncio.to_thread(_form_asks, sheet, row, room["questions"])
    read, marks = form_answers.read_answers(newest.raw, asks)
    return {"read": read, "file": {"url": form_answers.response_url(room["form_id"], newest.id)}, "modified": newest.sent,
            "attempts": [(r.id, r.sent) for r in mine["responses"]],
            "key": row.get("answer_key") if sheet.get("own") else None,
            "form": {"marks": marks, "only": {ask.number for ask in asks}, "notes": notes,
                     "who": list(form_answers.who_keys(teacher_id, class_id, newest).values())}}


async def _grade_response(ctx: dict, api, teacher_id: str, class_id: str, course_id: str, coursework_id: str,
                          submission: dict, sheet: dict, key: str, response_id: Optional[str], *, only_new=False) -> dict:
    """Grade one student's response to a Form, as a draft."""
    people = await _people(api, course_id)
    user_id = str(submission.get("userId") or "")
    matched = await asyncio.to_thread(_match, teacher_id, class_id, people)
    if _shared_roster(ctx, sheet, course_id) and user_id not in matched:
        raise SyncError("student_not_in_class", "This Classroom submission is outside this class roster.", 409)
    claim = await asyncio.to_thread(_claim, teacher_id, class_id, course_id, coursework_id, key, sheet, user_id)
    try:
        stored = await asyncio.to_thread(_stored, teacher_id, class_id, course_id, coursework_id)
        owners = await asyncio.to_thread(_users_of, teacher_id, course_id, coursework_id, people)
        got = await _read_response(await _drive(teacher_id), teacher_id, class_id, sheet, people, matched, stored, owners,
                                   user_id, response_id)
        if only_new:
            await asyncio.to_thread(classroom_watch.require_pending, teacher_id, class_id, course_id,
                                    coursework_id, sheet["assignment_id"], submission, sheet["google_file_id"],
                                    got["attempts"][0])
        done = await asyncio.to_thread(
            _grade_and_store, teacher_id, class_id, sheet, claim, got["read"], match=matched.get(user_id),
            name=people.get(user_id, ""), file=got["file"], modified=got["modified"], key=got["key"], form=got["form"],
            watch_submission={**submission, "form_id": sheet["google_file_id"],
                              "attempts": got["attempts"]} if ctx["watch_enabled"] else None,
        )
    except BaseException:
        await asyncio.shield(asyncio.to_thread(_release, claim["paper_id"]))
        raise
    return await _graded(done, teacher_id, class_id, course_id, coursework_id, key)


async def _graded(done: dict, teacher_id: str, class_id: str, course_id: str, coursework_id: str, key: str) -> dict:
    paper = (await asyncio.to_thread(_stored, teacher_id, class_id, course_id, coursework_id)).get(key)
    return {**done, "id": key, "paper": _paper_view(paper) if paper else None, "student_id": (paper or {}).get("student_id")}


async def grade_paper(teacher_id: str, class_id: str, course_id: str, coursework_id: str, google_submission_id: str,
                      response_id: Optional[str] = None, *, only_new: bool = False) -> dict:
    """Read and grade one student's copy, turned in or not. Nothing counts until the teacher approves it. A copy
    that was not turned in and has nothing typed in it is not graded (``status`` "blank"): the student stays
    not turned in. A Form's response is graded the same way; ``response_id`` is one the teacher said is this
    student's."""
    ctx, api, work, sheet = await _target(teacher_id, class_id, course_id, coursework_id, require_roster=True)
    submission = await api.json("GET", f"{_submissions_url(course_id, coursework_id)}/{_q(google_submission_id)}",
                                params={"fields": _submission_fields(ctx)})
    sheet = {**sheet, "title": str(work.get("title") or sheet.get("title") or "Classroom assignment")[:300]}
    if sheet.get("kind") == FORM:
        return await _grade_response(ctx, api, teacher_id, class_id, course_id, coursework_id, submission, sheet,
                                     google_submission_id, response_id, only_new=only_new)
    turned_in = submission.get("state") in TURNED_IN
    copies = _copies(submission)
    if not turned_in and (submission.get("state") not in STARTED or not copies):
        raise SyncError("not_turned_in", "This student has not opened their copy yet.", 409)
    if not copies:
        raise SyncError("no_slides", "This student turned in nothing Lulia can read.", 409)
    people = await _people(api, course_id)
    user_id = str(submission.get("userId") or "")
    match = (await asyncio.to_thread(_match, teacher_id, class_id, people)).get(user_id)
    if _shared_roster(ctx, sheet, course_id) and not match:
        raise SyncError("student_not_in_class", "This Classroom submission is outside this class roster.", 409)
    drive = await _drive(teacher_id)
    opened = [(copy, found) for copy in copies if (found := await _open_file(drive, copy["id"]))]
    if not opened:
        raise SyncError("needs_file", "Choose this student's copy in Google Drive so Lulia can open it.", 409)
    modified = max(str(found.get("modifiedTime") or "") for _, found in opened)
    claim = await asyncio.to_thread(_claim, teacher_id, class_id, course_id, coursework_id, google_submission_id, sheet, user_id)
    try:
        row = await asyncio.to_thread(_sheet_row, sheet["assignment_id"])
        from src.lms_agents.tools import slides_check

        key = row.get("answer_key") if sheet.get("own") else None
        read, file = await slides_check.read_copy(drive, sheet, row, work, ctx["files"], opened)
        check = {"metadata": slides_check.metadata(opened, row),
                 "answers": slides_check.fingerprint(read, google_submission_id)}
        if only_new:
            await asyncio.to_thread(classroom_watch.require_pending, teacher_id, class_id, course_id,
                                    coursework_id, sheet["assignment_id"], submission, answers=check["answers"])
        if not turned_in and not claim["submission_id"] and _is_blank(read):
            await asyncio.to_thread(_record_blank, claim["paper_id"], modified, file["url"])
            return {"status": "blank", "id": google_submission_id, "paper": None, "student_id": None}
        done = await asyncio.to_thread(
            _grade_and_store, teacher_id, class_id, sheet, claim, read, match=match, name=people.get(user_id, ""),
            file=file, modified=modified, key=key,
            watch_submission={**submission, "slide_check": check},
        )
    except BaseException:
        await asyncio.shield(asyncio.to_thread(_release, claim["paper_id"]))
        raise
    return await _graded(done, teacher_id, class_id, course_id, coursework_id, google_submission_id)


# ---------------------------------------------------------------------------
# Sending approved scores back
# ---------------------------------------------------------------------------
def _approved(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> list[dict]:
    return [{**row, "google_submission_id": key} for key, row in _stored(teacher_id, class_id, course_id, coursework_id).items()
            if row["approved_at"] and float(row["possible"] or 0) > 0]


def _book_marks(submission_ids: list[str]) -> dict[str, dict]:
    """The gradebook's word on these papers: a typed score, a missing mark or an excuse (Phase 149)."""
    from src.lms_agents.tools.gradebook import marks_on_papers

    with transaction() as cur:
        return marks_on_papers(cur, submission_ids)


def _record_sent(teacher_id: str, course_id: str, coursework_id: str, google_submission_id: str, score: float) -> None:
    with transaction() as cur:
        cur.execute(
            """UPDATE classroom_papers SET sent_grade=%s, sent_at=NOW()
                WHERE teacher_id=%s AND course_id=%s AND coursework_id=%s AND google_submission_id=%s""",
            (score, teacher_id, course_id, coursework_id, google_submission_id),
        )


def _same(left: Any, right: Any) -> bool:
    try:
        return abs(float(left) - float(right)) < 0.005
    except (TypeError, ValueError):
        return False


async def send_scores(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict:
    """Approved scores, as Classroom draft grades. Students see nothing until the teacher returns
    the work there, and a grade the teacher typed in Classroom is never changed. What the gradebook
    shows is what goes: a score typed there instead of the paper's, and nothing for an excused or
    missing paper (Phase 149)."""
    _, api, work, _ = await _target(teacher_id, class_id, course_id, coursework_id, require_write=True, require_roster=True)
    if work.get("associatedWithDeveloper") is not True:
        raise SyncError("not_from_lulia", "Google lets Lulia send scores only to an assignment that was sent from Lulia. "
                        "Type these in Classroom.", 409)
    points = work.get("maxPoints")
    if type(points) not in (int, float) or points <= 0:
        raise SyncError("no_points", "This assignment is ungraded in Classroom. Give it points there, then send the scores.", 409)
    papers = await asyncio.to_thread(_approved, teacher_id, class_id, course_id, coursework_id)
    if not papers:
        raise SyncError("nothing_approved", "Approve the papers first. Only approved scores are sent.", 409)
    submissions = {str(s.get("id")): s for s in await api.pages(
        _submissions_url(course_id, coursework_id), "studentSubmissions",
        {"pageSize": 100, "fields": f"nextPageToken,studentSubmissions({SUBMISSION_FIELDS})"})}
    book = await asyncio.to_thread(_book_marks, [p["submission_id"] for p in papers])
    sent, same, kept = [], [], []
    for paper in papers:
        key, name = paper["google_submission_id"], paper["student_name"] or "A student"
        now = submissions.get(key)
        if now is None:
            kept.append({"name": name, "why": "This student's work is no longer in Classroom."})
            continue
        mark = book.get(paper["submission_id"]) or {}
        if mark.get("status") in ("excused", "missing"):
            said = "excused it" if mark["status"] == "excused" else "marked it missing"
            kept.append({"name": name, "why": f"You {said} in Lulia's gradebook, so Lulia sent nothing."})
            continue
        earned, out_of = paper["earned"], paper["possible"]
        if mark.get("status") == "score":
            earned, out_of = mark["points"], mark["possible"] or paper["possible"]
        score = round(float(earned or 0) / float(out_of) * float(points), 2)
        there = now.get("draftGrade", now.get("assignedGrade"))
        if there is not None and _same(there, score):
            same.append(name)
            if not _same(paper["sent_grade"], score):
                await asyncio.to_thread(_record_sent, teacher_id, course_id, coursework_id, key, score)
            continue
        if there is not None and not _same(there, paper["sent_grade"]):
            kept.append({"name": name, "why": f"Classroom already has {float(there):g}, so Lulia left it."})
            continue
        try:
            await api.json("PATCH", f"{_submissions_url(course_id, coursework_id)}/{_q(key)}",
                           params={"updateMask": "draftGrade"}, json={"draftGrade": score})
        except SyncError as exc:
            if exc.code in {"reconnect", "stale", "google_unavailable"}:
                raise
            kept.append({"name": name, "why": "Google did not take this score."})
            continue
        await asyncio.to_thread(_record_sent, teacher_id, course_id, coursework_id, key, score)
        sent.append(name)
    return {"sent": len(sent), "same": len(same), "kept": kept, "points": points,
            "url": _classroom_url(work.get("alternateLink"), course_id)}


# ---------------------------------------------------------------------------
# Setting up a teacher's own slides (Phase 143), or their own Google Form
# ---------------------------------------------------------------------------
def _own_row(teacher_id: str, assignment_id: str) -> dict:
    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s::uuid AND teacher_id=%s AND output_template_id=%s",
                    (assignment_id, teacher_id, own_slides.TEMPLATE))
        row = cur.fetchone()
    if not row:
        raise SyncError("not_set_up", "This is not set up yet.", 404)
    return dict(row)


def _not_own(form: bool) -> SyncError:
    return SyncError("not_own", "Lulia made this quiz, so it needs no setup." if form
                     else "Lulia made these slides, so they need no setup.", 409)


async def own_setup(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict:
    """Where the setup of a teacher's own slides or Form stands: whether Lulia may open the file, and the key."""
    _, _, work, sheet = await _target(teacher_id, class_id, course_id, coursework_id, setup=True)
    form = _is_form(sheet, work)
    if sheet is not None and not sheet.get("own"):
        raise _not_own(form)
    if form:
        theirs = _their_form(work) or {}
        file = {"id": sheet["google_file_id"] if sheet else theirs.get("id"), "title": theirs.get("title"),
                "url": theirs.get("url")}
        opened = bool(file["id"]) and await _form(await _drive(teacher_id), file["id"], "formId") is not None
    else:
        file = _theirs(work) or {"id": sheet["google_file_id"], "title": None, "url": None}
        opened = await _open_file(await _drive(teacher_id), file["id"]) is not None
    out = {"title": str(work.get("title") or file.get("title") or ("My quiz" if form else "My slides"))[:300], "file": file,
           "kind": FORM if form else "slides", "opened": opened,
           "url": _classroom_url(work.get("alternateLink"), course_id), "setup": None}
    if sheet is not None:
        out["setup"] = own_slides.view(await asyncio.to_thread(_own_row, teacher_id, sheet["assignment_id"]))
    return out


def _store_setup(teacher_id: str, class_id: str, course_id: str, coursework_id: str, title: str, file_id: str,
                 layout: dict, drafted: dict) -> str:
    from src.lms_agents.tools import lulia_watchers

    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"own_slides:{teacher_id}:{file_id}",))
        cur.execute("SELECT assignment_id::text AS assignment_id, content_json->'own_slides'->'keys' AS keys FROM assignments "
                    "WHERE teacher_id=%s AND output_template_id=%s AND content_json->'own_slides'->>'file_id'=%s",
                    (teacher_id, own_slides.TEMPLATE, file_id))
        if row := cur.fetchone():
            if layout.get("keys"):          # the same Form, given in another assignment under another of its links
                keys = list(dict.fromkeys([*(row["keys"] or []), *layout["keys"]]))
                cur.execute("UPDATE assignments SET content_json = jsonb_set(content_json, '{own_slides,keys}', %s::jsonb) "
                            "WHERE assignment_id=%s::uuid", (json.dumps(keys), row["assignment_id"]))
            return row["assignment_id"]
        aid = own_slides.create(cur, teacher_id=teacher_id, class_id=class_id, title=title, file_id=file_id,
                                course_id=course_id, coursework_id=coursework_id, layout=layout, drafted=drafted)
        lulia_watchers.touch(cur, teacher_id)
        return aid


def _draft(teacher_id: str, layout: dict) -> dict:
    from src.lms_agents.tools.roster_privacy import load_roster

    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
    drafter = form_answers if layout.get("kind") == FORM else own_slides
    return drafter.draft_key(layout, roster=roster, teacher_id=teacher_id)


def _redo_setup(teacher_id: str, assignment_id: str, layout: dict, drafted: dict) -> None:
    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s::uuid AND teacher_id=%s AND output_template_id=%s "
                    "FOR UPDATE", (assignment_id, teacher_id, own_slides.TEMPLATE))
        row = cur.fetchone()
        if not row:
            raise SyncError("not_set_up", "This is not set up yet.", 404)
        try:
            own_slides.redo(cur, dict(row), layout, drafted)
        except own_slides.OwnSlidesError as exc:
            raise SyncError("key_saved", str(exc), 409) from None


async def _form_layout(drive, work: dict, sheet: Optional[dict], chosen: list[str]) -> tuple[dict, dict]:
    """(the Form the assignment gives, what grading keeps of it). ``chosen`` are the Forms the teacher picked in
    Google's chooser: Classroom may give only the link students open, so the right one is found by that link."""
    theirs = _their_form(work) or {"keys": [], "id": None, "title": None}
    ids = [i for i in dict.fromkeys([sheet["google_file_id"] if sheet else None, theirs["id"], *chosen]) if i]
    opened = [form for form in await _each(ids, lambda form_id: _form(drive, form_id)) if form]
    if not opened:
        raise SyncError("needs_file", "Choose your Form in Google Drive so Lulia can open it.", 409)
    form = next((f for f in opened if (sheet and f.get("formId") == sheet["google_file_id"])
                 or form_answers.is_the_one(f, theirs["keys"])), None)
    if form is None:
        named = f' Choose "{theirs["title"]}".' if theirs["title"] else ""
        raise SyncError("different_form", f"That is not the Form this assignment gives your class.{named}", 409)
    layout = form_answers.find_questions(form)
    if not layout["boxes"]:
        raise SyncError("no_boxes", "Lulia found no questions to grade in this Form.", 422)
    return form, {**layout, "keys": sorted(form_answers.keys_of(form) | set(theirs["keys"]))}


async def own_start(teacher_id: str, class_id: str, course_id: str, coursework_id: str, *, again: bool = False,
                    file_ids: Optional[list[str]] = None) -> dict:
    """Read the teacher's slides or Form once: find the boxes or questions and draft a key, for the teacher to check.
    ``again`` reads them once more into a setup whose key is not saved yet, for slides changed since (Phase 148).
    ``file_ids`` are the Forms the teacher just chose, when Classroom did not say which file the Form is."""
    _, _, work, sheet = await _target(teacher_id, class_id, course_id, coursework_id, setup=True)
    if sheet is not None and not again:
        return await own_setup(teacher_id, class_id, course_id, coursework_id)
    form = _is_form(sheet, work)
    if sheet is not None:
        if not sheet.get("own"):
            raise _not_own(form)
        if sheet.get("checked"):
            raise SyncError("key_saved", own_slides.KEY_KEPT[form], 409)
    if form:
        found, layout = await _form_layout(await _drive(teacher_id), work, sheet, file_ids or [])
        drafted = await asyncio.to_thread(_draft, teacher_id, layout)
        if sheet is not None:
            await asyncio.to_thread(_redo_setup, teacher_id, sheet["assignment_id"], layout, drafted)
        else:
            title = str(work.get("title") or (found.get("info") or {}).get("title") or "My quiz")
            await asyncio.to_thread(_store_setup, teacher_id, class_id, course_id, coursework_id, title, found["formId"],
                                    layout, drafted)
        return await own_setup(teacher_id, class_id, course_id, coursework_id)
    file = _theirs(work) or {"id": sheet["google_file_id"], "title": None, "url": None}
    drive = await _drive(teacher_id)
    found = await _open_file(drive, file["id"])
    if not found:
        raise SyncError("needs_file", "Choose your slides in Google Drive so Lulia can open them.", 409)
    data = await _file_bytes(drive, found)
    if data is None:
        raise SyncError("not_slides", "This file is not Google Slides.", 422)
    try:
        layout = own_slides.find_boxes(await asyncio.to_thread(slide_answers.read_deck, data))
    except slide_answers.UnreadableSlides:
        raise SyncError("not_slides", "Lulia could not open these slides.", 422) from None
    # Typing added to the file after the class got it fills its boxes, so an earlier version with more boxes,
    # the one the class got when Drive still has it, is the one to learn (Phases 155 and 158). When Google gives
    # no earlier version, the teacher is told, so a key of a few left-over boxes is not a mystery.
    earlier, missed = await _earlier_layout(drive, found, work, len(layout["boxes"]))
    if earlier is not None:
        layout = earlier
    elif missed:
        layout = {**layout, "changed_after": True}
    if not layout["boxes"]:
        raise SyncError("no_boxes", NO_BOXES_CHANGED if missed else NO_BOXES, 422)
    drafted = await asyncio.to_thread(_draft, teacher_id, layout)
    if sheet is not None:
        await asyncio.to_thread(_redo_setup, teacher_id, sheet["assignment_id"], layout, drafted)
        return await own_setup(teacher_id, class_id, course_id, coursework_id)
    title = str(work.get("title") or file.get("title") or "My slides")
    await asyncio.to_thread(_store_setup, teacher_id, class_id, course_id, coursework_id, title, file["id"], layout, drafted)
    return await own_setup(teacher_id, class_id, course_id, coursework_id)


def _save(teacher_id: str, assignment_id: str, edits: list[dict]) -> dict:
    from datetime import datetime, timezone
    from psycopg2.extras import Json

    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s::uuid AND teacher_id=%s AND output_template_id=%s "
                    "FOR UPDATE", (assignment_id, teacher_id, own_slides.TEMPLATE))
        row = cur.fetchone()
        if not row:
            raise SyncError("not_set_up", "This is not set up yet.", 404)
        try:
            saved = own_slides.save_key(cur, dict(row), edits)
        except own_slides.OwnSlidesError as exc:
            raise SyncError("key_problem", str(exc), 422) from None
        content = saved["content_json"]
        content["own_slides"]["key_saved"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")
        cur.execute("UPDATE assignments SET content_json=%s WHERE assignment_id=%s::uuid", (Json(content), assignment_id))
        return own_slides.view({**saved, "content_json": content})


async def own_save(teacher_id: str, class_id: str, course_id: str, coursework_id: str, edits: list[dict]) -> dict:
    """The teacher's key, saved. Grading opens; papers graded before are marked again when graded next."""
    _, _, _, sheet = await _target(teacher_id, class_id, course_id, coursework_id, setup=True)
    if sheet is None or not sheet.get("own"):
        raise SyncError("not_set_up", "This is not set up yet.", 404)
    return await asyncio.to_thread(_save, teacher_id, sheet["assignment_id"], edits)


def _coursework_of(teacher_id: str, class_id: str, assignment_id: str) -> Optional[tuple[str, str]]:
    """The Classroom assignment a sheet's copies were graded from in this class, if any were."""
    with transaction() as cur:
        cur.execute(
            """SELECT course_id, coursework_id FROM classroom_papers
                WHERE teacher_id=%s AND class_id=%s::uuid AND assignment_id=%s::uuid
                ORDER BY graded_at DESC NULLS LAST LIMIT 1""",
            (teacher_id, class_id, assignment_id),
        )
        row = cur.fetchone()
    return (row["course_id"], row["coursework_id"]) if row else None


async def student_copy(teacher_id: str, class_id: str, assignment_id: str, student_id: str) -> dict:
    """Where one student's own copy of a Classroom assignment is, for the gradebook (Phase 149): the link Classroom
    gives it, found by the student's name in the course as grading finds it. Nothing is read from the copy."""
    where = await asyncio.to_thread(_coursework_of, teacher_id, class_id, assignment_id)
    if not where:
        raise SyncError("not_classroom", "This sheet was not graded from Google Classroom.", 404)
    course_id, coursework_id = where
    _, api, work, sheet = await _target(teacher_id, class_id, course_id, coursework_id, require_roster=True)
    people = await _people(api, course_id)
    matched = await asyncio.to_thread(_match, teacher_id, class_id, people)
    users = [user for user, match in matched.items() if (match or {}).get("student_id") == student_id]
    out = {"url": None, "turned_in": False, "kind": FORM if sheet.get("kind") == FORM else "slides",
           "classroom_url": _classroom_url(work.get("alternateLink"), course_id)}
    if not users:
        return {**out, "status": "not_in_course"}
    rows = await api.pages(_submissions_url(course_id, coursework_id), "studentSubmissions", {
        "pageSize": 10, "userId": users[0], "fields": f"nextPageToken,studentSubmissions({SUBMISSION_FIELDS})"})
    submission = next((s for s in rows if str(s.get("userId") or "") == users[0]), None)
    copies = _copies(submission or {})
    turned_in = bool(submission) and submission.get("state") in TURNED_IN
    unsure = False
    if out["kind"] == FORM:
        stored = await asyncio.to_thread(_stored, teacher_id, class_id, course_id, coursework_id)
        owners = await asyncio.to_thread(_users_of, teacher_id, course_id, coursework_id, people)
        room = await _form_room(await _drive(teacher_id), teacher_id, class_id, sheet, people, matched, stored, owners)
        mine = room["by_user"].get(users[0])
        copies = [{"url": form_answers.response_url(room["form_id"], mine["responses"][0].id)}] if mine else []
        turned_in = turned_in or bool(mine)
        if not turned_in:
            view, _ = await asyncio.to_thread(_form_view, teacher_id, class_id, room)
            unsure = _unplaced(view)
    ready = False
    if out["kind"] != FORM and submission and submission.get("state") in STARTED and copies:
        from src.lms_agents.tools import slides_watch
        ready = await asyncio.to_thread(slides_watch.completed, teacher_id, class_id, course_id, coursework_id, submission)
    await asyncio.to_thread(_record_turn_ins, class_id, assignment_id, {student_id: None if unsure else turned_in},
                            whole=False, slides_ready=ready)
    return {**out, "status": "unplaced" if unsure else "found" if copies else "no_copy",
            "returned": bool(submission and submission.get("state") == "RETURNED"), "slides_complete": ready,
            "url": copies[0]["url"] if copies else None, "turned_in": turned_in}


def paper_of(cur, submission_id: str) -> Optional[dict]:
    """For Review: where a typed paper came from, and what to know about it."""
    cur.execute("SELECT file_url, note FROM classroom_papers WHERE submission_id=%s::uuid", (submission_id,))
    row = cur.fetchone()
    return {"url": row["file_url"], "note": row["note"],
            "kind": FORM if form_answers.response_in(row["file_url"]) else "slides"} if row else None
