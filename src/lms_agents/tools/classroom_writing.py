"""Feedback on student writing in Google Docs that a class did on Google Classroom.

An assignment that gives every student a copy of a Google Doc is on the same page as student slides and Forms
(``classroom_work``), and everything runs on the teacher's tap: they choose the copies in Google's chooser, say what to
look for, press Draft, read and change every comment, and press Send. ``writing_feedback`` drafts, ``doc_text`` reads
and ``doc_comments`` is the only way into a student's Doc. No score is made, so nothing here writes a paper or a grade.

What is kept: the comments, Google's ids of the ones sent (to take them back) and, for two weeks, the writing they are
about (``forget_writing``). A student's name, Google id and the Doc's title are never stored or logged.
"""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any, Optional

from psycopg2 import errors
from psycopg2.extras import Json

from src.lms_agents.tools import classroom_work as cw, doc_comments, doc_text, launch_limits, writing_feedback as wf
from src.lms_agents.tools.google_integration_sync import CLASSROOM, SyncError, _q, transaction

log = logging.getLogger(__name__)

DOC = "application/vnd.google-apps.document"
KIND = "doc"
LEASE_SECONDS = 180
MAX_ITEMS = 20                       # comments a teacher may have on one paper
OPEN = ("drafted", "read_yourself", "taken_back")
EDITABLE = ("drafted", "taken_back", "sent")
OFF = "Feedback on writing is not switched on for you yet."
NOT_A_DOC = "This Classroom assignment does not give each student a copy of a Google Doc."
CHOOSE_FIRST = "Choose what Lulia should look for first."
NOTICE_FIRST = "Read what Lulia sends to its AI provider first."
NO_DOC = "Lulia found no Google Doc in this student's work."
NEEDS_FILE = "Choose this student's Doc in Google Drive first."
TOO_LITTLE = "There is not enough writing here yet to give feedback on."
TOO_LONG = f"This is longer than Lulia reads at once ({wf.MAX_WORDS:,} words)."
BUSY = "This paper is being worked on in another window."
FORGOTTEN = "Lulia no longer has this writing. Draft feedback again to change or send comments."
REPLIED = "A student has replied to a comment. Taking the comments back removes the replies too."


# ---------------------------------------------------------------------------
# The assignment
# ---------------------------------------------------------------------------
async def _target(teacher_id: str, class_id: str, course_id: str, coursework_id: str, **needs) -> tuple:
    """(context, Classroom api, the assignment, the teacher's Doc)."""
    ctx, api, work = await cw._work_of(teacher_id, class_id, course_id, coursework_id,
                                       fields=cw.WORK_FIELDS + ",description", **needs)
    if not ctx["writing"]:
        raise SyncError("off", OFF, 404)
    doc = cw._writing_doc(ctx, course_id, work)
    if not doc:
        raise SyncError("not_ours", NOT_A_DOC, 409)
    return ctx, api, work, doc


def _saved(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict:
    """The class's grade, this assignment's setup, the class's last choices, and whether the teacher read the notice."""
    with transaction() as cur:
        cur.execute("SELECT grade_level FROM classes WHERE class_id=%s::uuid AND teacher_id=%s", (class_id, teacher_id))
        grade = (cur.fetchone() or {}).get("grade_level")
        cur.execute("""SELECT setup_id::text, coursework_id, course_id, settings, given FROM writing_setups
                        WHERE teacher_id=%s AND class_id=%s::uuid
                        ORDER BY (course_id=%s AND coursework_id=%s) DESC, updated_at DESC LIMIT 1""",
                    (teacher_id, class_id, course_id, coursework_id))
        row = dict(cur.fetchone() or {})
        cur.execute("SELECT 1 FROM writing_setups WHERE teacher_id=%s AND notice_at IS NOT NULL LIMIT 1", (teacher_id,))
        noticed = cur.fetchone() is not None
    mine = bool(row) and (row["course_id"], row["coursework_id"]) == (course_id, coursework_id)
    settings = None
    try:                                               # the class's grade may have changed since
        settings = wf.clean_settings(row["settings"], grade) if row else None
    except ValueError:
        pass
    return {"grade": grade, "setup_id": row["setup_id"] if mine and settings else None, "settings": settings,
            "given": row["given"] if mine else [], "noticed": noticed}


def _latest(setup_id: Optional[str]) -> dict[str, dict]:
    """{Classroom's submission id: its newest feedback}."""
    if not setup_id:
        return {}
    with transaction() as cur:
        cur.execute("""SELECT DISTINCT ON (google_submission_id) *, feedback_id::text AS feedback_id,
                              student_id::text AS student_id, (busy_until > now()) AS busy
                         FROM writing_feedback WHERE setup_id=%s::uuid AND state <> 'replaced'
                        ORDER BY google_submission_id, created_at DESC""", (setup_id,))
        return {row["google_submission_id"]: dict(row) for row in cur.fetchall()}


def _brief(row: dict) -> dict:
    """What the list of students shows of a piece of feedback: no words of it."""
    items = row["comments"]
    state = row["state"]
    if state in ("drafting", "sending") and not row.get("busy"):
        state = "stopped" if state == "drafting" else "unsure"
    return {"id": row["feedback_id"], "state": state, "band": row["band"], "opened": row["opened_at"] is not None,
            "comments": sum(1 for i in items if not i.get("note")), "sent": sum(1 for i in items if i.get("sent_id")),
            "waiting": sum(1 for i in items if _going(i)), "forgotten": row["forgotten_at"] is not None,
            # What the teacher has to settle first: no place in the writing, or a place that changed since.
            "unplaced": sum(1 for i in items if _going(i) and (i.get("why") or not (i.get("note") or i.get("quote")))),
            "sent_at": row["sent_at"].isoformat() if row["sent_at"] else None}


def _going(item: dict) -> bool:
    """Whether Send would put it on the Doc."""
    return not item.get("sent_id") and item.get("on", True)


def _docs(submission: dict) -> list[dict]:
    return [f for f in cw._copies(submission, "/document/") if "/document/" in (f["url"] or "")]


def _in_class(ctx: dict, course_id: str, submissions: list[dict], matched: dict, latest: dict) -> list[dict]:
    """In a course several classes share, only this class's students."""
    if len(ctx["linked"].get(course_id, ())) < 2:
        return submissions
    return [s for s in submissions if str(s.get("userId")) in matched or str(s.get("id")) in latest]


async def detail(teacher_id: str, class_id: str, course_id: str, coursework_id: str) -> dict:
    """The assignment, what to look for, and each student's Doc and feedback."""
    ctx, api, work, doc = await _target(teacher_id, class_id, course_id, coursework_id, require_roster=True)
    people, submissions, saved = await asyncio.gather(
        cw._people(api, course_id),
        api.pages(cw._submissions_url(course_id, coursework_id), "studentSubmissions", {
            "pageSize": 100, "fields": f"nextPageToken,studentSubmissions({cw.SUBMISSION_FIELDS})"}),
        asyncio.to_thread(_saved, teacher_id, class_id, course_id, coursework_id))
    matched, latest = await asyncio.gather(asyncio.to_thread(cw._match, teacher_id, class_id, people),
                                           asyncio.to_thread(_latest, saved["setup_id"]))
    drive = await cw._drive(teacher_id)

    async def row(submission: dict) -> dict:
        user_id, state = str(submission.get("userId") or ""), submission.get("state")
        feedback = latest.get(str(submission["id"]))
        docs = _docs(submission)
        out = {"id": str(submission["id"]), "name": people.get(user_id) or "A student no longer in the course",
               "matched": user_id in matched, "turned_in": state in cw.TURNED_IN, "returned": state == "RETURNED",
               "late": bool(submission.get("late")), "url": docs[0]["url"] if docs else None, "file_ids": [],
               "feedback": _brief(feedback) if feedback else None, "changed": False}
        if state not in cw.TURNED_IN + cw.STARTED:
            return {**out, "status": "not_started"}
        if not docs:
            return {**out, "status": "no_doc" if out["turned_in"] else "not_started"}
        opened = await asyncio.gather(*(cw._open_file(drive, d["id"]) for d in docs))
        if not any(opened):
            return {**out, "status": "needs_file", "file_ids": [d["id"] for d in docs]}
        if feedback:
            now = next((f.get("modifiedTime") for d, f in zip(docs, opened) if f and d["id"] == feedback["file_id"]), None)
            out["changed"] = bool(now and feedback["file_modified"] and now != feedback["file_modified"])
        return {**out, "status": "ready"}

    shown = _in_class(ctx, course_id, [s for s in submissions if s.get("id")], matched, latest)
    rows, template = await asyncio.gather(cw._each(shown, row), cw._open_file(drive, doc["id"]))
    rows.sort(key=lambda r: r["name"].casefold())
    band = wf.band_of(saved["grade"])
    return {
        "course_id": course_id, "course": ctx["courses"][course_id], "coursework_id": coursework_id, "kind": KIND,
        "class_name": ctx["class_name"], "title": _title(work), "url": cw._classroom_url(work.get("alternateLink"), course_id),
        "due": cw._due(work), "doc": {**doc, "opened": bool(template)}, "waiting": wf.why_not(saved["grade"]),
        "band": band.key if band else None, "options": wf.options(saved["grade"]), "settings": saved["settings"],
        "ready": bool(saved["setup_id"]), "noticed": saved["noticed"], "papers": rows, "elsewhere": len(submissions) - len(rows),
        "bands": [{"id": b.key, "label": b.label} for b in wf.BANDS.values()],
    }


def _title(work: dict) -> str:
    return " ".join(str(work.get("title") or "Writing").split())[:300]


async def save_setup(teacher_id: str, class_id: str, course_id: str, coursework_id: str, settings: dict, notice: bool) -> dict:
    """Keep what to look for, and read the Doc the class was given so its words are never taken for a student's."""
    _, _, _, doc = await _target(teacher_id, class_id, course_id, coursework_id)
    saved = await asyncio.to_thread(_saved, teacher_id, class_id, course_id, coursework_id)
    try:
        chosen = wf.clean_settings(settings, saved["grade"])
    except ValueError as exc:
        raise SyncError("choose", str(exc), 422) from None
    drive = await cw._drive(teacher_id)
    found = await cw._open_file(drive, doc["id"])
    if not found or found.get("mimeType") != DOC:
        raise SyncError("needs_file", "Choose the Doc you gave the class in Google Drive first.", 409)
    lines, _ = await doc_comments.read(drive, doc["id"])

    def store():
        with transaction() as cur:
            cur.execute("""INSERT INTO writing_setups (teacher_id,class_id,course_id,coursework_id,settings,given,notice_at)
                           VALUES (%s,%s::uuid,%s,%s,%s,%s,CASE WHEN %s THEN now() END)
                           ON CONFLICT (teacher_id,class_id,course_id,coursework_id) DO UPDATE SET settings=excluded.settings,
                               given=excluded.given, notice_at=coalesce(writing_setups.notice_at,excluded.notice_at), updated_at=now()""",
                        (teacher_id, class_id, course_id, coursework_id, Json(chosen), Json([p.text for p in lines]), notice))
    await asyncio.to_thread(store)
    return {"settings": chosen, "ready": True, "noticed": saved["noticed"] or notice}


# ---------------------------------------------------------------------------
# Drafting one paper
# ---------------------------------------------------------------------------
def _start(teacher_id: str, class_id: str, setup_id: str, submission_id: str, student_id: Optional[str], file: dict, band: str) -> str:
    """This paper's new row, held while it is drafted, so two windows cannot draft it twice."""
    cap = launch_limits.writing_cap()
    try:
        with transaction() as cur:
            cur.execute("DELETE FROM writing_feedback WHERE setup_id=%s::uuid AND google_submission_id=%s AND state='drafting' "
                        "AND busy_until < now()", (setup_id, submission_id))
            cur.execute("SELECT 1 FROM writing_feedback WHERE setup_id=%s::uuid AND google_submission_id=%s AND state='sending'",
                        (setup_id, submission_id))
            if cur.fetchone():
                raise SyncError("unsure", "Finish sending this paper's comments first.", 409)
            cur.execute("SELECT count(*) AS used FROM writing_feedback WHERE teacher_id=%s AND created_at >= date_trunc('day', now())",
                        (teacher_id,))
            if cap and cur.fetchone()["used"] >= cap:
                raise SyncError("daily_limit", f"Lulia has read {cap} papers for you today, which is the daily limit. "
                                               "It starts again at midnight.", 429)
            cur.execute("""INSERT INTO writing_feedback (teacher_id,class_id,setup_id,google_submission_id,student_id,file_id,
                                                         file_modified,band,busy_until)
                           VALUES (%s,%s::uuid,%s::uuid,%s,%s::uuid,%s,%s,%s,now()+make_interval(secs => %s)) RETURNING feedback_id::text""",
                        (teacher_id, class_id, setup_id, submission_id, student_id, file["id"], file["modified"], band, LEASE_SECONDS))
            return cur.fetchone()["feedback_id"]
    except errors.UniqueViolation:
        raise SyncError("busy", BUSY, 409) from None


def _finish(feedback_id: str, setup_id: str, submission_id: str, state: str, comments: list[dict], passages: list[dict]) -> bool:
    """The draft in place of an earlier one that was not sent. False when this row was let go meanwhile, or the
    earlier one is being sent."""
    try:
        with transaction() as cur:
            cur.execute("SELECT 1 FROM writing_feedback WHERE feedback_id=%s::uuid AND state='drafting' FOR UPDATE", (feedback_id,))
            if not cur.fetchone():
                return False
            cur.execute("""UPDATE writing_feedback SET state='replaced', comments='[]', passages='[]', forgotten_at=now()
                            WHERE setup_id=%s::uuid AND google_submission_id=%s AND state = ANY(%s)""",
                        (setup_id, submission_id, list(OPEN)))
            cur.execute("""UPDATE writing_feedback SET state=%s, comments=%s, passages=%s, drafted_count=%s, drafted_at=now(),
                                  busy_until=NULL WHERE feedback_id=%s::uuid""",
                        (state, Json(comments), Json(passages), len(comments), feedback_id))
            return True
    except errors.UniqueViolation:
        return False


def _drop(feedback_id: str) -> None:
    with transaction() as cur:
        cur.execute("DELETE FROM writing_feedback WHERE feedback_id=%s::uuid AND state='drafting'", (feedback_id,))


def _class_names(teacher_id: str) -> list[str]:
    """Every student this teacher has, past ones too: an old name must stay hidden."""
    with transaction() as cur:
        cur.execute("SELECT s.display_name FROM students s JOIN classes c ON c.class_id=s.class_id WHERE c.teacher_id=%s::uuid", (teacher_id,))
        return [row["display_name"] for row in cur.fetchall() if row["display_name"]]


def _items(draft: wf.Draft, band: wf.Band) -> list[dict]:
    items = [{"id": "note", "note": True, "text": draft.note, "drafted": draft.note, "on": band.posts_note}] if draft.note else []
    return items + [{"id": f"c{i}", **comment, "drafted": comment["text"]} for i, comment in enumerate(draft.comments, start=1)]


async def _writing(drive, docs: list[dict], given: list[str]) -> tuple[dict, list[doc_text.Paragraph]]:
    """The student's Doc and what is in it. With several, the one with the most of the student's own words."""
    opened = [(d, f) for d, f in zip(docs, await asyncio.gather(*(cw._open_file(drive, d["id"]) for d in docs)))
              if f and f.get("mimeType") == DOC]
    if not opened:
        raise SyncError("needs_file", NEEDS_FILE, 409)
    best = None
    for doc, found in opened:
        lines, _ = await doc_comments.read(drive, doc["id"])
        lines = doc_text.mark_given(lines, given)
        size = doc_text.student_words(lines)
        if best is None or size > best[0]:
            best = (size, {"id": doc["id"], "modified": str(found.get("modifiedTime") or "")}, lines)
    return best[1], best[2]


async def draft(teacher_id: str, class_id: str, course_id: str, coursework_id: str, submission_id: str, band: Optional[str] = None) -> dict:
    """Read one student's Doc and draft feedback for the teacher. Nothing is sent to the student."""
    saved = await asyncio.to_thread(_saved, teacher_id, class_id, course_id, coursework_id)
    if why := wf.why_not(saved["grade"]):
        raise SyncError("waiting", why, 409)
    if not saved["setup_id"]:
        raise SyncError("choose", CHOOSE_FIRST, 409)
    if not saved["noticed"]:
        raise SyncError("notice", NOTICE_FIRST, 409)
    read_as = wf.BANDS.get(band or "") or wf.band_of(saved["grade"])
    ctx, api, work, _ = await _target(teacher_id, class_id, course_id, coursework_id, require_roster=True)
    submission, people = await asyncio.gather(
        api.json("GET", f"{cw._submissions_url(course_id, coursework_id)}/{_q(submission_id)}", params={"fields": cw.SUBMISSION_FIELDS}),
        cw._people(api, course_id))
    matched = await asyncio.to_thread(cw._match, teacher_id, class_id, people)
    match = matched.get(str(submission.get("userId") or ""))
    if not match and len(ctx["linked"].get(course_id, ())) > 1:
        raise SyncError("not_in_class", "Lulia did not find this student on this class's list.", 409)
    docs = _docs(submission)
    if not docs:
        raise SyncError("no_doc", NO_DOC, 409)
    file, lines = await _writing(await cw._drive(teacher_id), docs, saved["given"])
    size = doc_text.student_words(lines)
    if size < read_as.min_words:
        raise SyncError("too_little", TOO_LITTLE, 409)
    if size > wf.MAX_WORDS:
        raise SyncError("too_long", TOO_LONG, 409)
    names = [*people.values(), *await asyncio.to_thread(_class_names, teacher_id)]
    feedback_id = await asyncio.to_thread(_start, teacher_id, class_id, saved["setup_id"], submission_id,
                                          (match or {}).get("student_id"), file, read_as.key)
    told = "\n".join([str(work.get("description") or ""), *saved["given"]]).strip()
    try:
        made = await asyncio.to_thread(wf.draft, lines, saved["settings"], grade=saved["grade"], band=read_as, title=_title(work),
                                       told=told, names=names, teacher_id=teacher_id)
    except BaseException as exc:
        await asyncio.shield(asyncio.to_thread(_drop, feedback_id))
        if isinstance(exc, wf.NotReady):
            raise SyncError("waiting", str(exc), 409) from None
        if not isinstance(exc, Exception):
            raise
        log.warning("[classroom_writing] a draft failed: %s", type(exc).__name__)
        raise SyncError("draft_failed", str(exc) if isinstance(exc, wf.CannotDraft) else wf.OFF_NOW, 502) from None
    # Writing the teacher must read themself is not kept here at all: they open the Doc.
    kept = [] if made.read_yourself else [{"n": p.n, "text": p.text, "given": p.given} for p in lines]
    stored = await asyncio.to_thread(_finish, feedback_id, saved["setup_id"], submission_id,
                                     "read_yourself" if made.read_yourself else "drafted", _items(made, read_as), kept)
    if not stored:
        await asyncio.to_thread(_drop, feedback_id)
        raise SyncError("busy", BUSY, 409)
    return _brief(await asyncio.to_thread(_row, teacher_id, class_id, feedback_id))


# ---------------------------------------------------------------------------
# The teacher reads and changes it
# ---------------------------------------------------------------------------
def _row(teacher_id: str, class_id: str, feedback_id: str, cur=None, lock: bool = False) -> dict:
    if cur is None:
        with transaction() as own:
            return _row(teacher_id, class_id, feedback_id, own, lock)
    cur.execute("""SELECT f.*, f.feedback_id::text AS feedback_id, f.setup_id::text AS setup_id, (f.busy_until > now()) AS busy,
                          s.settings, s.given FROM writing_feedback f JOIN writing_setups s USING (setup_id)
                    WHERE f.feedback_id=%s::uuid AND f.teacher_id=%s AND f.class_id=%s::uuid AND f.state <> 'replaced'"""
                + (" FOR UPDATE OF f" if lock else ""), (feedback_id, teacher_id, class_id))
    row = cur.fetchone()
    if not row:
        raise SyncError("not_found", "This feedback was replaced by a newer draft.", 404)
    return dict(row)


def _view(row: dict) -> dict:
    band = wf.BANDS[row["band"]]
    shown = ("id", "note", "text", "p", "quote", "about", "why", "on")
    return {**_brief(row), "band_label": band.label, "says_note": not band.posts_note,
            "labels": wf.look_labels(row["settings"], band, band.high),
            "url": f"https://docs.google.com/document/d/{row['file_id']}/edit", "passages": row["passages"],
            "items": [{**{key: item[key] for key in shown if key in item}, "at": _at(row["passages"], item),
                       "sent": bool(item.get("sent_id")), "yours": item["text"] != item.get("drafted")} for item in row["comments"]]}


def view(teacher_id: str, class_id: str, feedback_id: str) -> dict:
    """The writing and the comments. Opening it is what lets Send take it: nobody sends what they have not seen."""
    with transaction() as cur:
        row = _row(teacher_id, class_id, feedback_id, cur, lock=True)
        if row["opened_at"] is None and row["state"] in EDITABLE:
            cur.execute("UPDATE writing_feedback SET opened_at=now() WHERE feedback_id=%s::uuid RETURNING opened_at", (feedback_id,))
            row["opened_at"] = cur.fetchone()["opened_at"]
    return _view(row)


def _at(passages: list[dict], item: dict) -> Optional[list[int]]:
    """Where a comment stands in its line, counted as a browser counts."""
    text = next((p["text"] for p in passages if p["n"] == item.get("p")), None)
    spans = doc_text.find(text, item.get("quote") or "") if text else []
    k = int(item.get("k") or 0)
    return [doc_text.units(text[:end]) for end in spans[k]] if k < len(spans) else None


def _stood(passages: list[dict], item: dict) -> dict:
    """The place a teacher chose, checked against the writing: ``p`` the line, ``at`` where in it."""
    line = next((p for p in passages if p["n"] == item.get("p")), None)
    if not item.get("at"):
        return {"p": None, "quote": "", "near": None, "k": 0}
    paragraph = doc_text.Paragraph(line["text"], tuple((i, i + 1) for i in range(len(line["text"]))), n=line["n"]) if line else None
    span = doc_text.chosen(paragraph, *item["at"]) if paragraph else None
    if not span:
        raise SyncError("no_place", "Select some words in the writing for this comment.", 422)
    return doc_text.anchor(paragraph, *span)


def _merged(row: dict, sent_in: list[dict]) -> list[dict]:
    """The comments as the teacher left them. One already on the Doc stays as it is: it is taken back, not edited."""
    before = {item["id"]: item for item in row["comments"]}
    if len(sent_in) > MAX_ITEMS:
        raise SyncError("too_many", f"A paper can have up to {MAX_ITEMS} comments.", 422)
    out: dict[str, dict] = {}
    for given in sent_in:
        old = before.get(given.get("id") or "")
        text = re.sub(r"[ \t]+", " ", re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", given.get("text") or "")).strip()
        if old and old.get("sent_id"):
            out[old["id"]] = old
            continue
        if not text:
            continue
        if len(text) > wf.MAX_COMMENT or doc_text.units(text) > doc_comments.MAX_UNITS:
            raise SyncError("too_long", f"A comment can be up to {wf.MAX_COMMENT:,} characters.", 422)
        # A new comment keeps the id the page gave it, so saving twice adds it once.
        key = given["id"] if old or re.fullmatch(r"t[0-9a-z]{8}", given.get("id") or "") else f"t{uuid.uuid4().hex[:8]}"
        item = {"id": key, "text": text, "drafted": (old or {}).get("drafted"), "about": (old or {}).get("about", "")}
        if (old or {}).get("note") or (given.get("note") and not any(i.get("note") for i in [*before.values(), *out.values()])):
            item.update(id="note", note=True, on=bool(given.get("on", True)))
        else:
            item.update(_stood(row["passages"], given))
            if old and old.get("why") and (item["p"], item["quote"], item["k"]) == (old.get("p"), old.get("quote"), old.get("k")):
                item["why"] = old["why"]
        out[item["id"]] = item
    for old in before.values():                        # a sent comment left out of the request is still on the Doc
        if old.get("sent_id"):
            out.setdefault(old["id"], old)
    return sorted(out.values(), key=lambda i: not i.get("note"))


def save(teacher_id: str, class_id: str, feedback_id: str, items: list[dict]) -> dict:
    with transaction() as cur:
        row = _row(teacher_id, class_id, feedback_id, cur, lock=True)
        if row["busy"] or row["state"] not in EDITABLE:
            raise SyncError("busy", BUSY, 409)
        if row["forgotten_at"]:
            raise SyncError("forgotten", FORGOTTEN, 409)
        row["comments"] = _merged(row, items)
        cur.execute("UPDATE writing_feedback SET comments=%s WHERE feedback_id=%s::uuid", (Json(row["comments"]), feedback_id))
    return _view(row)


# ---------------------------------------------------------------------------
# Sending it, and taking it back
# ---------------------------------------------------------------------------
def _hold(teacher_id: str, class_id: str, feedback_id: str, allowed: tuple[str, ...]) -> dict:
    """The row held for one trip to Google. ``row["state"]`` is what it was before."""
    try:
        with transaction() as cur:
            row = _row(teacher_id, class_id, feedback_id, cur, lock=True)
            if row["busy"] or row["state"] not in allowed:
                raise SyncError("busy", BUSY, 409)
            if row["opened_at"] is None:
                raise SyncError("not_read", "Open this paper and read the comments first.", 409)
            cur.execute("UPDATE writing_feedback SET state='sending', busy_until=now()+make_interval(secs => %s) "
                        "WHERE feedback_id=%s::uuid", (LEASE_SECONDS, feedback_id))
    except errors.UniqueViolation:                     # a newer draft of this paper is open
        raise SyncError("busy", BUSY, 409) from None
    return row


def _let_go(row: dict, state: str, *, items: Optional[list[dict]] = None, modified: Optional[str] = None, sent: bool = False) -> None:
    row.update(state=state, busy=False, comments=items if items is not None else row["comments"])
    with transaction() as cur:
        cur.execute("""UPDATE writing_feedback SET state=%s, busy_until=NULL, comments=%s, file_modified=coalesce(%s,file_modified),
                              sent_at=CASE WHEN %s THEN now() ELSE sent_at END WHERE feedback_id=%s::uuid RETURNING sent_at""",
                    (state, Json(row["comments"]), modified, sent, row["feedback_id"]))
        row["sent_at"] = cur.fetchone()["sent_at"]


def _settled(row: dict) -> str:
    """The state to go back to when a trip to Google did nothing."""
    if row["state"] != "sending":
        return row["state"]
    return "sent" if any(i.get("sent_id") for i in row["comments"]) else "drafted"


async def _modified(drive, file_id: str) -> Optional[str]:
    """When Google says the Doc changed, so Lulia's own comments are not taken for the student's next draft."""
    try:
        return str(((await cw._open_file(drive, file_id)) or {}).get("modifiedTime") or "") or None
    except SyncError:
        return None


async def _trip(row: dict, work) -> Any:
    """``work()`` on a held row. A plain refusal puts the row back as it was. When the answer never came it stays
    "sending": the next try looks at what is on the Doc first, so nothing is posted twice."""
    try:
        return await work()
    except SyncError as exc:
        state = "sending" if exc.code == "google_unavailable" else _settled(row)
        await asyncio.to_thread(_let_go, row, state)
        if exc.code == "google_unavailable":
            raise SyncError("unsure", "Google did not answer. Press Send again: Lulia checks what is on the Doc first.", 502) from None
        raise


async def send(teacher_id: str, class_id: str, feedback_id: str) -> dict:
    """Put the comments the teacher has read on the student's Doc."""
    drive = await cw._drive(teacher_id)
    row = await asyncio.to_thread(_hold, teacher_id, class_id, feedback_id, (*EDITABLE, "sending"))
    items, unsure = row["comments"], row["state"] == "sending"
    going = [{"id": i["id"], "text": i["text"], "note": bool(i.get("note")), "place": i if i.get("quote") else None}
             for i in items if _going(i)]

    async def work() -> dict:
        if row["forgotten_at"]:
            raise SyncError("forgotten", FORGOTTEN, 409)
        if not going:
            raise SyncError("nothing", "There is no comment to send.", 409)
        known: dict[str, str] = {}
        if unsure:
            mine = {i["sent_id"] for i in items if i.get("sent_id")}
            known = doc_comments.posted([t for t in await doc_comments.comments(drive, row["file_id"]) if t["id"] not in mine], going)
        rest = [g for g in going if g["id"] not in known]
        done = await doc_comments.post(drive, row["file_id"], rest, row["given"]) if rest else {"ids": {}, "left": {}}
        return {"ids": {**known, **done["ids"]}, "left": done["left"]}

    done = await _trip(row, work)
    after = []
    for item in items:
        item = {key: value for key, value in item.items() if key != "why"}
        if item["id"] in done["ids"]:
            item["sent_id"] = done["ids"][item["id"]]
        elif item["id"] in done["left"]:
            item["why"] = done["left"][item["id"]]
        after.append(item)
    state = _settled(row) if not done["ids"] else "sent"
    modified = await _modified(drive, row["file_id"]) if done["ids"] else None
    await asyncio.to_thread(_let_go, row, state, items=after, modified=modified, sent=bool(done["ids"]))
    if done["ids"]:
        await asyncio.to_thread(_count, teacher_id, row, after, set(done["ids"]))
    return {**_view(row), "sent_now": len(done["ids"]), "left_now": len(done["left"])}


def _count(teacher_id: str, row: dict, items: list[dict], ids: set[str]) -> None:
    """How much of a draft teachers keep: numbers only, never the words."""
    from src.lms_agents.tools import assignment_events

    now = [i for i in items if i["id"] in ids]
    kept = [i for i in items if i.get("drafted")]
    assignment_events.record("writing_feedback", teacher_id=teacher_id, band=row["band"], drafted=row["drafted_count"],
                             as_drafted=sum(i["text"] == i.get("drafted") for i in now),
                             changed=sum(bool(i.get("drafted")) and i["text"] != i["drafted"] for i in now),
                             added=sum(not i.get("drafted") for i in now), removed=max(0, row["drafted_count"] - len(kept)))


async def take_back(teacher_id: str, class_id: str, feedback_id: str, confirm: bool = False) -> dict:
    """Take the comments Lulia sent off the Doc. Only ids Lulia kept: never the teacher's or the student's own."""
    drive = await cw._drive(teacher_id)
    row = await asyncio.to_thread(_hold, teacher_id, class_id, feedback_id, ("sent",))
    ids = [i["sent_id"] for i in row["comments"] if i.get("sent_id")]

    async def work() -> None:
        if not confirm and any(t["replies"] for t in await doc_comments.comments(drive, row["file_id"]) if t["id"] in ids):
            raise SyncError("replied", REPLIED, 409)
        await doc_comments.remove(drive, row["file_id"], ids)

    try:
        await work()
    except SyncError:                                  # what is gone already counts as taken back, so trying again is safe
        await asyncio.to_thread(_let_go, row, "sent")
        raise
    items = [{key: value for key, value in i.items() if key != "sent_id"} for i in row["comments"]]
    await asyncio.to_thread(_let_go, row, "taken_back", items=items, modified=await _modified(drive, row["file_id"]))
    return _view(row)


def forget_writing() -> int:
    """Nightly, for every teacher: empty the writing kept for two weeks. Needs the maintenance context."""
    from src.lms_agents.tools.db import bind_writing_cleanup

    with transaction() as cur:
        bind_writing_cleanup(cur)
        cur.execute("SELECT security.forget_student_writing() AS emptied")
        return cur.fetchone()["emptied"]
