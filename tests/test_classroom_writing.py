"""Feedback on student writing in Google Docs, end to end on a stand-in Google and a stand-in model: who is listed, what
is drafted, what reaches a student's Doc, and what is taken off it again. Every student and piece here is made up."""
from __future__ import annotations

import asyncio
import json
import threading

import pytest

from src.lms_agents.tools import admin_auth, classroom_work as work, classroom_writing as writing, doc_comments, doc_text as dt
from src.lms_agents.tools import google_integration_sync as sync, writing_feedback as wf
from tests.test_classroom_work import BASE, _grade, _kid, _post_slides, _sql, room  # noqa: F401  (room is a fixture)
from tests.test_doc_text import Page, doc, stands_at
from tests.test_writing_feedback import OPINION, Model, answer

PROMPT = "Should every family have a dog? Write your opinion and give reasons."
AVA = ["Name: Ava Stone", PROMPT, "Dogs are the best pets because they are loyal and they love you. 🐶",
       "My dog Biscuit waits by the door when Ben Cole and me go to school.", "That is why every family needs a dog like mine."]
GOOD = answer((2, "they are loyal and they love you", "reasons", "What does your dog do that shows this?"),
              (3, "Biscuit waits by the door", "details", "How long does he wait? Tell the reader."))


class DocsGoogle:
    """One course with one assignment that gives each student a copy of a Doc, and the Docs themselves."""

    def __init__(self, students, *, title="Family dogs", template=(PROMPT,), extra=()):
        self.students, self.title, self.extra = students, title, list(extra)
        self.docs = {"template1": self._doc(template)}
        for s in students:
            if s.get("lines"):
                self.docs[s["file"]] = self._doc(s["lines"])
        self.open = {"template1"} | {s["file"] for s in students if s.get("open", True)}
        self.calls, self.fail, self.before_write = [], None, None
        self.max_bytes = self.check_current = None

    def _doc(self, lines):
        page = Page()
        for line in lines:
            page.line(line)
        return {"page": page, "revision": 1, "comments": [], "mime": writing.DOC}

    def retype(self, file_id, lines):
        fresh = self._doc(lines)
        self.docs[file_id].update(page=fresh["page"], revision=self.docs[file_id]["revision"] + 1)

    def on(self, file_id):
        """[(the words a comment stands on, what it says)] as a student sees them."""
        return [(c["words"], c["text"]) for c in self.docs[file_id]["comments"]]

    def coursework(self):
        return {"id": "work1", "title": self.title, "state": "PUBLISHED", "creationTime": "2026-12-01T10:00:00Z",
                "description": "Use your notes from Monday.", "alternateLink": "https://classroom.google.com/c/1/a/2",
                "materials": [{"driveFile": {"shareMode": "STUDENT_COPY", "driveFile": {
                    "id": "template1", "title": "Dogs", "alternateLink": "https://docs.google.com/document/d/template1/edit"}}}, *self.extra]}

    def submission(self, s):
        out = {"id": s["id"], "userId": s["user"], "state": s.get("state", "TURNED_IN")}
        if s.get("file"):
            kind = s.get("link", "document")
            out["assignmentSubmission"] = {"attachments": [{"driveFile": {
                "id": s["file"], "alternateLink": f"https://docs.google.com/{kind}/d/{s['file']}/edit"}}]}
        return out

    async def pages(self, url, key, params):
        if key == "courseWork":
            return [self.coursework()]
        if key == "students":
            return [{"userId": s["user"], "profile": {"name": {"fullName": s["name"]}}} for s in self.students]
        return [self.submission(s) for s in self.students]

    async def json(self, method, url, params=None, json=None):
        self.calls.append((method, url, params, json))
        if url.startswith(doc_comments.DOCS):
            return await self._docs(method, url.removeprefix(doc_comments.DOCS + "/"), params, json)
        if url.startswith(sync.DRIVE):
            file_id = url.rsplit("/", 1)[1]
            if file_id not in self.open:
                raise sync.SyncError("not_found", "This Google item is unavailable.", 404)
            d = self.docs[file_id]
            return {"id": file_id, "mimeType": d["mime"], "modifiedTime": f"t{d['revision']}"}
        if "studentSubmissions/" in url:
            return self.submission(next(s for s in self.students if s["id"] == url.rsplit("/", 1)[1]))
        return self.coursework()

    def _refuse(self, why):
        refused = sync._google_error(400)
        refused.detail = why
        raise refused

    async def _docs(self, method, rest, params, body):
        file_id, _, action = rest.partition(":")
        assert file_id in self.open, "a Doc the teacher did not choose was opened"
        d = self.docs[file_id]
        if method == "GET":
            assert "title" not in params["fields"].replace("tabProperties(tabId)", "")
            assert params["suggestionsViewMode"] == "SUGGESTIONS_INLINE"
            if "comments" in params["fields"]:
                assert params["commentsViewMode"] == "COMMENTS_VIEW_MODE_INCLUDED"
                return {"comments": [{"commentId": c["id"], "plainTextQuote": c["words"], "headPost": {"content": c["text"]},
                                      "replies": [{"content": r} for r in c.get("replies", [])]} for c in d["comments"]]}
            return doc(d["page"], revision=str(d["revision"]))
        assert action == "batchUpdate"
        if self.before_write:
            step, self.before_write = self.before_write, None
            step()
        if self.fail == "lost before":
            self.fail = None
            raise sync._google_error(503)
        if (want := (body.get("writeControl") or {}).get("requiredRevisionId")) and want != str(d["revision"]):
            self._refuse("The required revision ID does not match the latest revision.")
        made, left = [], list(d["comments"])
        for request in body["requests"]:
            [(kind, value)] = request.items()
            if kind == "insertComment":
                assert dt.units(value["content"]) <= 2048
                made.append({"id": f"g{file_id}{len(left) + len(made)}-{d['revision']}", "text": value["content"],
                             "words": stands_at(doc(d["page"]), value["range"])})
            elif value["commentId"] not in {c["id"] for c in left}:
                self._refuse("Comment not found.")
            else:
                left = [c for c in left if c["id"] != value["commentId"]]
        d["comments"] = [*left, *made]
        d["revision"] += 1
        if self.fail == "lost after":
            self.fail = None
            raise sync._google_error(503)
        return {"replies": [{"insertComment": {"commentThread": {"commentId": c["id"]}}} for c in made] or [{}],
                "commentUpdateState": "ALL_SAVED"}


@pytest.fixture
def desk(room, monkeypatch):  # noqa: F811
    """A 5th grade class whose Doc assignment is ready to use, with the approved key pretended and a stand-in model."""
    monkeypatch.setenv("LULIA_WRITING_FEEDBACK", "public")
    monkeypatch.setenv("OPENAI_STUDENT_WORK_KEY", "approved")
    monkeypatch.setenv("OPENAI_STUDENT_WORK_ZDR", "true")
    _sql("UPDATE classes SET grade_level='5' WHERE class_id=%s", room["class_id"])
    model = Model(GOOD)
    monkeypatch.setattr(wf, "_ask", lambda system, content, **_: model.create(
        system=[{"text": system}], messages=[{"content": json.dumps(content, ensure_ascii=False)}]))
    room.update(model=model)

    def post(students, **kw):
        google = DocsGoogle(students, **kw)

        async def api_for(_teacher, provider, **options):
            return google
        monkeypatch.setattr(work, "api_for", api_for)
        room["google"] = google
        return google
    room["post"] = post
    return room


def ava(**kw):
    return _kid(1, "Ava Stone", lines=AVA, **kw)


def call(desk, method, path, **body):
    if method == "get":
        return desk["client"].get(f"{BASE}{path}", params={"class_id": desk["class_id"], **body})
    return getattr(desk["client"], method)(f"{BASE}{path}", json={"class_id": desk["class_id"], **body})


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def refused(response, code):
    assert response.status_code >= 400 and response.json()["detail"]["code"] == code, response.text
    return response.json()["detail"]["message"]


def where(desk):
    return f"/{desk['course']}/work1/writing"


def set_up(desk, **settings):
    return ok(call(desk, "put", where(desk), settings={**OPINION, **settings}, notice=True))


def drafted(desk, sub="sub1", **body):
    return ok(call(desk, "post", f"{where(desk)}/papers/{sub}/draft", **body))


def opened(desk, feedback_id):
    return ok(call(desk, "get", f"/writing/feedback/{feedback_id}"))


def at(page, p, words):
    """The place of some words, as the page sends it when a teacher selects them."""
    text = next(row["text"] for row in page["passages"] if row["n"] == p)
    start = dt.units(text[:text.index(words)])
    return {"p": p, "at": [start, start + dt.units(words)]}


def ready(desk, *students):
    """Set up, drafted and opened: (the stand-in Google, the feedback as the page shows it)."""
    google = desk["post"](list(students) or [ava()])
    set_up(desk)
    return google, opened(desk, drafted(desk)["id"])


def send(desk, feedback_id):
    return call(desk, "post", f"/writing/feedback/{feedback_id}/send")


def papers(desk):
    return {p["id"]: p for p in ok(call(desk, "get", where(desk)))["papers"]}


# ---- What is listed ------------------------------------------------------------------------------------------------
def test_a_doc_assignment_is_listed_as_writing_and_never_offered_for_grading(desk):
    desk["post"]([ava(), _kid(2, "Ben Cole", lines=AVA, state="CREATED")])
    [item] = ok(call(desk, "get", ""))["work"]
    assert (item["kind"], item["setup"], item["file_id"], item["assignment_id"], item["watch"]) == ("doc", None, "template1", None, None)
    assert (item["turned_in"], item["started"], item["total"]) == (1, 1, 2)
    refused(desk["client"].get(f"{BASE}/{desk['course']}/work1", params={"class_id": desk["class_id"]}), "writing")
    refused(_grade(desk, "sub1"), "writing")
    refused(call(desk, "post", f"/{desk['course']}/work1/own"), "writing")
    assert _sql("SELECT count(*) FROM assignments WHERE class_id=%s", desk["class_id"])[0][0] == 0


def test_nothing_about_docs_shows_while_the_feature_is_off(desk, monkeypatch):
    desk["post"]([ava()])
    for mode in ("off", "pilot"):
        monkeypatch.setenv("LULIA_WRITING_FEEDBACK", mode)
        assert ok(call(desk, "get", ""))["work"] == []
        refused(call(desk, "get", where(desk)), "off")
        refused(desk["client"].get(f"{BASE}/{desk['course']}/work1", params={"class_id": desk["class_id"]}), "not_ours")
    # The Super Admin turns the pilot on for one teacher, on that teacher's page in the console.
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", "owner@example.test")
    admin = {"X-Admin-Token": admin_auth.create_admin_session("owner@example.test")}
    switch, me = "/api/v1/admin/features/writing_feedback", desk["teacher"]["teacher_id"]
    for on, shown in ((True, 1), (False, 0)):
        ok(desk["client"].post(f"{switch}/override", headers=admin, json={"teacher_id": me, "enabled": on}))
        assert {"teacher_id": me, "flag_key": "writing_feedback", "enabled": on} in ok(desk["client"].get(switch, headers=admin))["overrides"]
        assert len(ok(call(desk, "get", ""))["work"]) == shown
    logged = _sql("SELECT metadata FROM admin_audit_log WHERE action='feature_override' AND target_id=%s ORDER BY created_at", me)
    assert [row[0]["enabled"] for row in logged] == [True, False]


def test_slides_and_forms_are_what_they_were(desk):
    slides = {"driveFile": {"shareMode": "STUDENT_COPY", "driveFile": {
        "id": "slides1", "alternateLink": "https://docs.google.com/presentation/d/slides1/edit"}}}
    form = {"form": {"formUrl": "https://docs.google.com/forms/d/e/abc12345/viewform", "title": "Quiz"}}
    for extra, kind in ((slides, "slides"), (form, "form")):
        desk["post"]([ava()], extra=[extra])
        [item] = ok(call(desk, "get", ""))["work"]
        assert (item["kind"], item["setup"]) == (kind, "needed")
        refused(call(desk, "get", where(desk)), "not_ours")
    google = _post_slides(desk, [_kid(1, "Ava Stone", b"x")])
    [item] = ok(call(desk, "get", ""))["work"]
    assert item["kind"] == "slides" and item["assignment_id"] == google.assignment_id


# ---- What to look for ----------------------------------------------------------------------------------------------
def test_the_page_says_what_can_be_looked_for_and_who_is_ready(desk):
    desk["post"]([ava(), _kid(2, "Ben Cole", lines=AVA, open=False), _kid(3, "Cy Reed", lines=AVA, state="NEW", file=None),
                  _kid(4, "Dee Lane", link="file"), _kid(5, "Eli Park", lines=AVA, state="CREATED")])
    page = ok(call(desk, "get", where(desk)))
    assert (page["band"], page["ready"], page["noticed"], page["waiting"], page["settings"]) == ("35", False, False, None, None)
    assert [o["id"] for o in page["options"]] == ["opinion", "information", "story", "science"] and page["doc"]["opened"]
    assert [(p["name"], p["status"], p["matched"]) for p in page["papers"]] == [
        ("Ava Stone", "ready", True), ("Ben Cole", "needs_file", True), ("Cy Reed", "not_started", True),
        ("Dee Lane", "no_doc", False), ("Eli Park", "ready", False)]
    assert page["papers"][1]["file_ids"] == ["copy2xx"]
    set_up(desk)
    page = ok(call(desk, "get", where(desk)))
    assert page["ready"] and page["noticed"] and page["settings"]["looks"] == OPINION["looks"]


def test_the_choices_are_offered_again_on_the_next_assignment(desk):
    google = desk["post"]([ava()])
    set_up(desk, own="uses a fact")
    google.coursework = lambda: {**DocsGoogle.coursework(google), "id": "work2"}
    page = ok(call(desk, "get", f"/{desk['course']}/work2/writing"))
    assert page["settings"]["own"] == "uses a fact" and page["ready"] is False and page["noticed"] is True


def test_drafting_waits_for_the_choices_the_notice_and_the_doc(desk):
    google = desk["post"]([ava()])
    path = f"{where(desk)}/papers/sub1/draft"
    refused(call(desk, "post", path), "choose")
    ok(call(desk, "put", where(desk), settings=OPINION))
    refused(call(desk, "post", path), "notice")
    set_up(desk)
    google.open.discard("copy1xx")
    refused(call(desk, "post", path), "needs_file")
    google.open.discard("template1")
    refused(call(desk, "put", where(desk), settings=OPINION, notice=True), "needs_file")
    refused(call(desk, "put", where(desk), settings={"kind": "literary"}, notice=True), "choose")
    assert desk["model"].asked == [] and _sql("SELECT count(*) FROM writing_feedback WHERE class_id=%s", desk["class_id"])[0][0] == 0


def test_a_class_that_waits_sends_nothing(desk, monkeypatch):
    desk["post"]([ava()])
    set_up(desk)
    monkeypatch.delenv("OPENAI_STUDENT_WORK_ZDR")
    assert ok(call(desk, "get", where(desk)))["waiting"] == wf.WAITING
    refused(call(desk, "post", f"{where(desk)}/papers/sub1/draft", band="912"), "waiting")
    assert desk["model"].asked == []


# ---- Drafting ------------------------------------------------------------------------------------------------------
def test_a_draft_is_the_teachers_to_read_and_the_doc_is_untouched(desk):
    google, page = ready(desk)
    sent = desk["model"].asked[0]["messages"][0]["content"]
    assert "Ava" not in sent and "Ben" not in sent and "Use your notes from Monday." in sent
    assert [(p["n"], p["given"]) for p in page["passages"]] == [(1, True), (2, False), (3, False), (4, False)]
    assert "Ben Cole" in page["passages"][2]["text"]                 # the teacher reads it as the student wrote it
    assert [(i.get("note", False), i.get("p"), i.get("quote")) for i in page["items"]] == [
        (True, None, None), (False, 2, "they are loyal and they love you"), (False, 3, "Biscuit waits by the door")]
    assert all(method == "GET" for method, *_ in google.calls) and google.on("copy1xx") == []
    assert papers(desk)["sub1"]["feedback"]["state"] == "drafted"


def test_too_little_or_too_much_is_said_and_costs_nothing(desk):
    desk["post"]([_kid(1, "Ava Stone", lines=["Name: Ava Stone", PROMPT, "Dogs are good."]),
                  _kid(2, "Ben Cole", lines=["word " * (wf.MAX_WORDS + 1)])])
    set_up(desk)
    assert refused(call(desk, "post", f"{where(desk)}/papers/sub1/draft"), "too_little") == writing.TOO_LITTLE
    assert refused(call(desk, "post", f"{where(desk)}/papers/sub2/draft"), "too_long") == writing.TOO_LONG
    assert desk["model"].asked == []


def test_writing_the_teacher_must_read_is_not_kept(desk):
    desk["post"]([_kid(1, "Ava Stone", lines=[*AVA, "sometimes i want to die"])])
    set_up(desk)
    made = drafted(desk)
    assert made["state"] == "read_yourself" and desk["model"].asked == []
    assert _sql("SELECT comments,passages FROM writing_feedback WHERE feedback_id=%s", made["id"])[0] == ([], [])
    opened(desk, made["id"])
    refused(send(desk, made["id"]), "busy")


def test_a_failed_draft_leaves_nothing_and_can_be_tried_again(desk):
    desk["post"]([ava()])
    set_up(desk)
    desk["model"].reply = "Sorry"
    refused(call(desk, "post", f"{where(desk)}/papers/sub1/draft"), "draft_failed")
    assert papers(desk)["sub1"]["feedback"] is None
    desk["model"].reply = GOOD
    assert drafted(desk)["state"] == "drafted"


def test_two_windows_draft_a_paper_once_and_the_day_has_a_limit(desk, monkeypatch):
    desk["post"]([ava(), _kid(2, "Ben Cole", lines=AVA)])
    set_up(desk)
    drafted(desk)
    _sql("UPDATE writing_feedback SET state='drafting', busy_until=now()+interval '1 minute' WHERE class_id=%s", desk["class_id"])
    refused(call(desk, "post", f"{where(desk)}/papers/sub1/draft"), "busy")
    _sql("UPDATE writing_feedback SET busy_until=now()-interval '1 minute' WHERE class_id=%s", desk["class_id"])
    drafted(desk)
    monkeypatch.setenv("WRITING_FEEDBACK_DAILY", "1")
    refused(call(desk, "post", f"{where(desk)}/papers/sub2/draft"), "daily_limit")


def test_a_new_draft_takes_the_place_of_one_not_sent(desk):
    _, first = ready(desk)
    second = drafted(desk)
    refused(call(desk, "get", f"/writing/feedback/{first['id']}"), "not_found")
    assert papers(desk)["sub1"]["feedback"]["id"] == second["id"] and second["opened"] is False
    assert _sql("SELECT comments,passages FROM writing_feedback WHERE feedback_id=%s", first["id"])[0] == ([], [])


# ---- The teacher's changes -----------------------------------------------------------------------------------------
def test_the_teacher_edits_removes_and_adds(desk):
    google, page = ready(desk)
    note, first, _ = page["items"]
    kept = ok(call(desk, "put", f"/writing/feedback/{page['id']}", items=[
        {**note, "text": "Your reasons fit together.\nAdd one more fact."},
        {**first, "text": "What does Biscuit do?", **at(page, 2, "they love you")},
        {"id": "tabcd1234", "text": "Say this first!", **at(page, 4, "very family needs a do")}]))       # a slip of the mouse
    assert kept["items"][2]["id"] == "tabcd1234" and kept["items"][2]["quote"] == "every family needs a dog"
    assert [(i["text"], i["yours"]) for i in kept["items"]] == [
        ("Your reasons fit together.\nAdd one more fact.", True), ("What does Biscuit do?", True), ("Say this first!", True)]
    done = ok(send(desk, page["id"]))
    assert (done["sent_now"], done["state"]) == (3, "sent")
    assert google.on("copy1xx") == [
        ("Dogs are the best pets because they are loyal and they love you.", "Your reasons fit together.\nAdd one more fact."),
        ("they love you", "What does Biscuit do?"), ("every family needs a dog", "Say this first!")]
    counted = _sql("SELECT meta FROM assignment_events WHERE teacher_id=%s AND kind='writing_feedback'", desk["teacher"]["teacher_id"])
    assert [row[0] for row in counted] == [{"band": "35", "drafted": 3, "as_drafted": 0, "changed": 2, "added": 1, "removed": 1}]


def test_a_place_that_is_not_in_the_writing_is_refused(desk):
    _, page = ready(desk)
    path = f"/writing/feedback/{page['id']}"
    refused(call(desk, "put", path, items=[{"text": "Hello", "p": 2, "at": [900, 950]}]), "no_place")
    refused(call(desk, "put", path, items=[{"text": "Hello", "p": 99, "at": [0, 4]}]), "no_place")
    refused(call(desk, "put", path, items=[{"text": "Hello", "p": 2, "at": [66, 70]}]), "no_place")            # only the picture of a dog
    refused(call(desk, "put", path, items=[{"text": "x" * 1001, **at(page, 2, "they love you")}]), "too_long")
    refused(call(desk, "put", path, items=[{"text": "Hi", **at(page, 2, "Dogs")}] * 21), "too_many")
    assert page["items"][1]["at"] == at(page, 2, "they are loyal and they love you")["at"]


# ---- Sending -------------------------------------------------------------------------------------------------------
def test_nothing_is_sent_that_the_teacher_has_not_opened(desk):
    google = desk["post"]([ava()])
    set_up(desk)
    refused(send(desk, drafted(desk)["id"]), "not_read")
    assert google.on("copy1xx") == []


def placed(desk, page):
    """The two drafted comments put on their sentences, as the teacher would."""
    note, first, second = page["items"]
    return ok(call(desk, "put", f"/writing/feedback/{page['id']}", items=[
        note, {**first, **at(page, 2, "they are loyal")}, {**second, **at(page, 3, "waits by the door")}]))


def test_sending_puts_each_comment_on_its_words_and_changes_no_word(desk):
    google, page = ready(desk)
    before = [p.text for p in dt.read(doc(google.docs["copy1xx"]["page"]))]
    placed(desk, page)
    ok(send(desk, page["id"]))
    assert [words for words, _ in google.on("copy1xx")][1:] == ["they are loyal", "waits by the door"]
    assert [p.text for p in dt.read(doc(google.docs["copy1xx"]["page"]))] == before
    paper = papers(desk)["sub1"]
    assert (paper["feedback"]["state"], paper["feedback"]["sent"], paper["changed"]) == ("sent", 3, False)
    refused(send(desk, page["id"]), "nothing")
    assert len(google.on("copy1xx")) == 3


def test_a_student_typing_meanwhile_still_gets_them_on_the_right_words(desk):
    google, page = ready(desk)
    placed(desk, page)
    google.before_write = lambda: google.retype("copy1xx", ["A new first line I just added.", *AVA])
    ok(send(desk, page["id"]))
    assert [words for words, _ in google.on("copy1xx")][1:] == ["they are loyal", "waits by the door"]


def test_a_sentence_the_student_rewrote_is_not_guessed_at(desk):
    google, page = ready(desk)
    placed(desk, page)
    google.retype("copy1xx", [*AVA[:3], "My dog Biscuit sits at the window all day.", AVA[4]])
    assert papers(desk)["sub1"]["changed"] is True
    done = ok(send(desk, page["id"]))
    assert (done["sent_now"], done["left_now"], done["waiting"]) == (2, 1, 1)
    assert done["unplaced"] == 1                                               # so "Send the N I have read" leaves it alone
    assert done["items"][2]["why"] == doc_comments.CHANGED and not done["items"][2]["sent"]
    # The teacher finds it a new place and sends only that one.
    ok(call(desk, "put", f"/writing/feedback/{page['id']}", items=[*done["items"][:2], {**done["items"][2], **at(page, 2, "loyal")}]))
    assert ok(send(desk, page["id"]))["sent_now"] == 1 and len(google.on("copy1xx")) == 3


def test_a_student_who_never_stops_typing_is_said(desk, monkeypatch):
    google, page = ready(desk)

    def again():
        google.docs["copy1xx"]["revision"] += 1
        google.before_write = again
    google.before_write = again
    assert refused(send(desk, page["id"]), "typing") == doc_comments.TYPING
    google.before_write = None
    assert google.on("copy1xx") == [] and papers(desk)["sub1"]["feedback"]["state"] == "drafted"


@pytest.mark.parametrize("lost", ["lost before", "lost after"])
def test_an_answer_that_never_came_does_not_send_twice(desk, lost):
    google, page = ready(desk)
    placed(desk, page)
    google.fail = lost
    refused(send(desk, page["id"]), "unsure")
    assert papers(desk)["sub1"]["feedback"]["state"] == "unsure"
    refused(call(desk, "post", f"{where(desk)}/papers/sub1/draft"), "unsure")
    ok(send(desk, page["id"]))
    assert len(google.on("copy1xx")) == 3
    ok(call(desk, "post", f"/writing/feedback/{page['id']}/take-back"))
    assert google.on("copy1xx") == []


def test_google_docs_not_switched_on_is_said_plainly(desk, monkeypatch):
    google, page = ready(desk)

    async def off(*_, **__):
        refused_ = sync._google_error(403)
        refused_.detail = "PERMISSION_DENIED Google Docs API has not been used in project 1 before or it is disabled."
        raise refused_
    monkeypatch.setattr(google, "_docs", off)
    assert "not switched on" in refused(send(desk, page["id"]), "docs_off")
    assert papers(desk)["sub1"]["feedback"]["state"] == "drafted"


def test_a_young_childs_note_is_said_unless_the_teacher_posts_it(desk):
    _sql("UPDATE classes SET grade_level='K' WHERE class_id=%s", desk["class_id"])
    google = desk["post"]([_kid(1, "Ava Stone", lines=["i luv mi dog he is big"])])
    desk["model"].reply = answer(works="You told me about your dog.", next="What does he like?")
    set_up(desk, kind="story", looks=["idea"])
    page = opened(desk, drafted(desk)["id"])
    assert page["says_note"] and [i["on"] for i in page["items"]] == [False]
    refused(send(desk, page["id"]), "nothing")
    ok(call(desk, "put", f"/writing/feedback/{page['id']}", items=[{**page["items"][0], "on": True}]))
    ok(send(desk, page["id"]))
    assert google.on("copy1xx") == [("i luv mi dog he is big", "You told me about your dog. What does he like?")]


# ---- Taking it back ------------------------------------------------------------------------------------------------
def test_only_lulias_own_comments_are_taken_back(desk):
    google, page = ready(desk)
    placed(desk, page)
    google.docs["copy1xx"]["comments"].append({"id": "teachers", "text": "See me", "words": "Dogs"})
    ok(send(desk, page["id"]))
    google.docs["copy1xx"]["comments"] = [c for c in google.docs["copy1xx"]["comments"] if c["words"] != "they are loyal"]   # deleted by hand
    google.docs["copy1xx"]["comments"][-1]["replies"] = ["ok!"]
    path = f"/writing/feedback/{page['id']}/take-back"
    assert refused(call(desk, "post", path), "replied") == writing.REPLIED
    back = ok(call(desk, "post", path, confirm=True))
    assert back["state"] == "taken_back" and google.on("copy1xx") == [("Dogs", "See me")]
    assert ok(send(desk, page["id"]))["sent_now"] == 3                # and it can be sent again


# ---- Keeping and forgetting ----------------------------------------------------------------------------------------
def test_old_writing_is_emptied_and_the_comments_stay(desk):
    from src.lms_agents.tools.db import _principal, set_maintenance_context
    google, page = ready(desk, ava(), _kid(2, "Ben Cole", lines=AVA))
    ok(send(desk, page["id"]))
    recent = drafted(desk, "sub2")["id"]

    def night():
        token = _principal.set(("", ""))
        try:
            set_maintenance_context("writing_cleanup")
            return writing.forget_writing()
        finally:
            _principal.reset(token)
    night()
    assert _sql("SELECT jsonb_array_length(passages) FROM writing_feedback WHERE feedback_id=%s", page["id"])[0][0] == 4
    _sql("UPDATE writing_feedback SET sent_at=now()-interval '15 days' WHERE feedback_id=%s", page["id"])
    assert night() >= 1
    comments, passages = _sql("SELECT comments,passages FROM writing_feedback WHERE feedback_id=%s", page["id"])[0]
    assert passages == [] and not any("quote" in c or "near" in c for c in comments) and all(c["text"] for c in comments)
    assert _sql("SELECT jsonb_array_length(passages) FROM writing_feedback WHERE feedback_id=%s", recent)[0][0] == 4
    refused(call(desk, "put", f"/writing/feedback/{page['id']}", items=[]), "forgotten")
    ok(call(desk, "post", f"/writing/feedback/{page['id']}/take-back"))
    assert google.on("copy1xx") == []
    with pytest.raises(RuntimeError):
        writing.forget_writing()                                       # no one else may call it


def test_the_nightly_job_is_registered():
    from src.lms_agents.inngest.functions import all_functions, writing_cleanup
    assert writing_cleanup in all_functions


# ---- Whose it is ---------------------------------------------------------------------------------------------------
def test_another_teacher_and_another_class_find_nothing(desk):
    from fastapi.testclient import TestClient
    from tests.test_scan_batches import _auth, _new_class, _register
    _, page = ready(desk)
    other = _register("writing-other")
    stranger = TestClient(desk["app"], headers=_auth(other))
    theirs = _new_class(other)
    for class_id in (theirs, desk["class_id"]):
        for method, path, extra in (("get", "", {}), ("put", "", {"items": []}), ("post", "/send", {}), ("post", "/take-back", {})):
            url = f"{BASE}/writing/feedback/{page['id']}{path}"
            r = stranger.get(url, params={"class_id": class_id}) if method == "get" else getattr(stranger, method)(url, json={"class_id": class_id, **extra})
            assert r.status_code in (404, 409), (r.status_code, r.text)
            assert "dog" not in r.text.lower()
    mine_too = _new_class(desk["teacher"])
    r = desk["client"].get(f"{BASE}/writing/feedback/{page['id']}", params={"class_id": mine_too})
    assert r.status_code == 404


def test_a_course_two_classes_share_shows_each_its_own_students(desk):
    from tests.test_scan_batches import _new_class
    second = _new_class(desk["teacher"])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'5th Science','https://classroom.google.com/c/1')""",
         desk["teacher"]["teacher_id"], second, desk["course"])
    desk["post"]([ava(), _kid(9, "Zed Moss", lines=AVA)])
    set_up(desk)
    page = ok(call(desk, "get", where(desk)))
    assert [p["name"] for p in page["papers"]] == ["Ava Stone"] and page["elsewhere"] == 1
    refused(call(desk, "post", f"{where(desk)}/papers/sub9/draft"), "not_in_class")


def test_the_database_keeps_each_teachers_writing_apart(desk, monkeypatch):
    """The restricted role the live API runs as, with the real policies."""
    from contextlib import closing
    from psycopg2.pool import ThreadedConnectionPool
    from src.lms_agents.tools import db
    from tests.test_scan_batches import _register
    _, page = ready(desk)
    other = _register("writing-rls")
    monkeypatch.setenv("DB_TENANT_POLICIES", "1")
    params = db._db_kwargs()
    params["options"] += " -c role=lulia_runtime"
    pool = ThreadedConnectionPool(1, 2, **params)
    token = db._principal.set(("", ""))
    try:
        monkeypatch.setattr(db, "_pool", pool)
        for teacher, seen in ((desk["teacher"]["teacher_id"], 1), (other["teacher_id"], 0)):
            db._principal.set(("teacher", str(teacher)))
            with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM writing_feedback WHERE feedback_id=%s", (page["id"],))
                assert cur.fetchone()[0] == seen
                cur.execute("SELECT security.forget_student_writing()")
                assert cur.fetchone()[0] == 0
        db.set_maintenance_context("writing_cleanup")
        writing.forget_writing()
        with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM writing_feedback")
            assert cur.fetchone()[0] == 0                              # the job empties writing it cannot read
    finally:
        db._principal.reset(token)
        pool.closeall()


# ---- The one way into a student's Doc ------------------------------------------------------------------------------
def test_only_a_comment_can_ever_be_written_to_a_doc():
    google = DocsGoogle([ava()])
    for request in ({"insertText": {"text": "x"}}, {"deleteContentRange": {}}, {"replaceAllText": {}},
                    {"insertComment": {}, "insertText": {}}, {"updateTextStyle": {}}, {}):
        with pytest.raises(ValueError):
            asyncio.run(doc_comments._write(google, "copy1xx", [request]))
    assert google.calls == []


def test_only_one_module_talks_to_google_docs():
    from pathlib import Path
    root = Path(work.__file__).resolve().parents[1]
    talk = [p.name for p in root.rglob("*.py") if "docs.googleapis.com" in p.read_text(encoding="utf-8")]
    assert talk == ["doc_comments.py"]


def test_drafting_runs_off_the_event_loop(desk, monkeypatch):
    seen = []
    real = wf.draft
    monkeypatch.setattr(wf, "draft", lambda *a, **k: (seen.append(threading.current_thread() is threading.main_thread()), real(*a, **k))[1])
    desk["post"]([ava()])
    set_up(desk)
    drafted(desk)
    assert seen == [False]
