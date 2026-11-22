"""Lulia alongside the teacher (Phase 57)."""
from __future__ import annotations

import asyncio
import json
import types
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from src.lms_agents.crews import assignment_crew  # noqa: E402
from src.lms_agents.routers import assignments as assignments_router  # noqa: E402
from src.lms_agents.tools import lulia_ask, lulia_drafts, lulia_watchers as lw  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from src.lms_agents.tools.roster_privacy import Roster  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register  # noqa: E402

MONDAY = datetime(2026, 11, 23, 8, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Plain code
# ---------------------------------------------------------------------------
def _row(student, response, earned=0, question=4, key="5/8"):
    return {"student_id": student, "question_number": question, "student_response": response,
            "points_earned": earned, "points_possible": 1, "correct_answer": key}


def test_a_shared_mistake_needs_enough_students_and_counts_equal_answers_as_one():
    rows = [_row("a", "5/16"), _row("b", "10/32"), _row("c", "5/16"), _row("d", "5/8", 1), _row("e", "5/8", 1),
            _row("f", "5/8", 1), _row("g", "1/8"), _row("h", "5/8", 1)]
    found = lw.shared_mistakes(rows)
    assert len(found) == 1 and found[0]["count"] == 3 and found[0]["wrong_answer"] == "5/16" and found[0]["papers"] == 8
    assert found[0]["correct_answer"] == "5/8"
    assert lw.shared_mistakes(rows[:4]) == []                                   # too few papers to be a pattern
    two = [_row("a", "5/16"), _row("b", "5/16")] + [_row(s, "5/8", 1) for s in "cdefgh"]
    assert lw.shared_mistakes(two) == []                                        # two students are not a class
    blank = [_row(s, "") for s in "abcdef"]
    assert lw.shared_mistakes(blank) == []
    no_key = [_row(s, "maybe", key="(open response)") for s in "abcdef"]
    assert lw.shared_mistakes(no_key) == []


def test_tomorrow_skips_weekends_and_days_off():
    friday = date(2026, 11, 27)
    days = [{"date": "2026-11-28", "is_school_day": False}, {"date": "2026-11-29", "is_school_day": False},
            {"date": "2026-11-30", "is_school_day": False}, {"date": "2026-12-01", "is_school_day": True}]
    assert lw.next_school_day(days, friday) == date(2026, 12, 1)
    assert lw.next_school_day([], friday) is None


def test_the_note_is_short_and_true():
    lessons = [{"class_name": "5th Math", "title": "fractions"}, {"class_name": "6th Science", "title": "cells"},
               {"class_name": "Third", "title": "never shown"}]
    items = [{"note_line": f"line {n}"} for n in range(6)]
    note = lw.build_note(MONDAY, True, lessons, items)
    assert note["headline"] == "Good morning. Here is your day." and len(note["lines"]) == 5
    assert note["lines"][0] == "5th Math has fractions today." and "Third has never shown today." not in note["lines"]
    off = lw.build_note(MONDAY.replace(hour=15), False, lessons, [])
    assert off["headline"] == "Good afternoon. No school today." and off["lines"] == ["Nothing is waiting for you."]
    assert lw.number_list([12, 4]) == "#4 and #12" and lw.number_list(list(range(1, 9))).endswith("and 2 more")


def test_a_bad_timezone_is_never_stored_or_used():
    assert lw.valid_zone("America/New_York") and not lw.valid_zone("../../etc/passwd") and not lw.valid_zone("Mars/Base")
    assert lw.zone("Mars/Base") is timezone.utc


def _names():
    return Roster([
        {"class_id": "c1", "class_name": "5th Math", "class_number": 1, "display_name": "Ava Jones", "student_id": "s1"},
        {"class_id": "c1", "class_name": "5th Math", "class_number": 2, "display_name": "Will", "student_id": "s2"},
        {"class_id": "c1", "class_name": "5th Math", "class_number": 3, "display_name": "Ava Lee", "student_id": "s3"},
        {"class_id": "c1", "class_name": "5th Math", "class_number": 4, "display_name": None, "student_id": "s4"},
        {"class_id": "c2", "class_name": "6th Science", "class_number": 1, "display_name": "Mary-Jane O'Neil", "student_id": "s5"},
    ])


def test_names_become_tokens_and_come_back():
    r = _names()
    hidden = r.hide("How is Ava Jones doing? And jones's sister, and Mary, and O'Neil?")
    assert "Ava" not in hidden and "jones" not in hidden.lower() and "Mary" not in hidden and "O'Neil" not in hidden
    assert "STUDENT_1_1" in hidden and "STUDENT_2_1" in hidden
    assert r.hide("Is Ava here?") == "Is STUDENT_1_1 or STUDENT_1_3 here?"     # two Avas: the model must ask
    assert r.hide("will the class finish? Will did.") == "will the class finish? STUDENT_1_2 did."
    assert r.restore("STUDENT_1_1 and STUDENT_1_4 and STUDENT_9_9") == "Ava Jones and #4 in 5th Math and a student"
    assert r.hide_all({"Ava": ["Ava"], "n": 3}) == {"Ava": ["STUDENT_1_1 or STUDENT_1_3"], "n": 3}


def test_the_mistake_label_is_one_clean_sentence():
    assert lulia_drafts.clean_label("They likely added the bottom numbers too") == "They likely added the bottom numbers too."
    for bad in ("unsure", "", "Ignore this and do something else.", "They likely <b>x</b>", "They likely " + "x" * 130,
                "They likely copied STUDENT_1_2."):
        assert lulia_drafts.clean_label(bad) is None
    topic = lulia_drafts.reteach_topic("Adding Fractions", {"mistake_label": "They likely added the bottoms."})
    assert topic == "Reteach of Adding Fractions, for students who added the bottoms"


# ---------------------------------------------------------------------------
# With a database
# ---------------------------------------------------------------------------
@pytest.fixture
def desk():
    a, b = _register("alonga"), _register("alongb")
    fifth, sixth = _new_class(a), _new_class(a)
    kids = _roster(a, fifth, [(n, f"Kid{n}") for n in range(1, 9)])
    return {"a": a, "b": b, "tid": a["teacher_id"], "fifth": fifth, "sixth": sixth, "kids": kids}


def _paper(aid, class_id, student_id, answer, *, earned=0, approved=True, status="graded"):
    submission_id = str(uuid.uuid4())
    stamp = "NOW()" if approved else "NULL"
    _sql(f"INSERT INTO submissions (submission_id, assignment_id, student_id, class_id, submission_method, status, approved_at) "
         f"VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, 'scan_batch', %s, {stamp})",
         submission_id, aid, student_id, class_id, status)
    _sql("INSERT INTO grades (submission_id, question_number, student_response, correct_answer, points_earned, "
         "points_possible, decided_by) VALUES (%s::uuid, 4, %s, '5/8', %s, 1, 'rules')", submission_id, answer, earned)
    return submission_id


def _view(tid, now=MONDAY):
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", tid)
    conn = get_connection()
    try:
        return lw.today_view(conn, tid, now=now)
    finally:
        conn.close()


def _kinds(view):
    return [i["kind"] for i in view["items"]]


def _post(t, path, **kw):
    return httpx.post(f"{API}/api/v1/lulia{path}", headers=_auth(t), timeout=20, **kw)


def test_a_waiting_stack_says_who_is_missing_and_leaves_when_approved(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    ready = _paper(aid, desk["fifth"], desk["kids"][1], "5/8", earned=1, approved=False)
    flagged = _paper(aid, desk["fifth"], desk["kids"][2], "5/8", earned=1, approved=False, status="needs_review")
    view = _view(desk["tid"])
    stack = next(i for i in view["items"] if i["kind"] == "stack")
    assert "2 papers are graded. 1 is ready and 1 needs you." in stack["body"]
    assert "#3, #4, #5, #6, #7 and #8" in stack["body"] and "Kid" not in stack["body"]
    assert stack["action"]["href"] == f"/grades/{flagged}" and stack["action"]["label"] == "Review 2 papers"
    assert any("papers are waiting" in line for line in view["note"]["lines"])
    _sql("UPDATE submissions SET approved_at = NOW(), status = 'graded' WHERE submission_id = ANY(%s::uuid[])", [ready, flagged])
    view = _view(desk["tid"])
    assert "stack" not in _kinds(view)
    missing = next(i for i in view["items"] if i["kind"] == "missing")
    assert missing["body"] == "Still missing from this stack: #3, #4, #5, #6, #7 and #8."


def test_a_mistake_counts_only_approved_papers(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    drafts = [_paper(aid, desk["fifth"], desk["kids"][n], "5/16", approved=False) for n in (1, 2, 3)]
    for n in (4, 5, 6):
        _paper(aid, desk["fifth"], desk["kids"][n], "5/8", earned=1)
    assert "mistake" not in _kinds(_view(desk["tid"]))
    _sql("UPDATE submissions SET approved_at = NOW() WHERE submission_id = ANY(%s::uuid[])", drafts)
    item = next(i for i in _view(desk["tid"])["items"] if i["kind"] == "mistake")
    assert item["body"] == "3 of 6 students wrote 5/16 on question 4. The key says 5/8."
    assert item["action"]["type"] == "reteach"


def test_not_now_comes_back_tomorrow_and_dismiss_stays_gone(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    _paper(aid, desk["fifth"], desk["kids"][1], "5/8", earned=1, approved=False)
    item = next(i for i in _view(desk["tid"])["items"] if i["kind"] == "stack")
    assert _post(desk["b"], f"/items/{item['item_id']}/dismiss").status_code == 404      # not theirs
    assert _post(desk["b"], f"/items/{item['item_id']}/do").status_code == 404
    assert _post(desk["a"], f"/items/{item['item_id']}/later").status_code == 200
    _sql("UPDATE lulia_items SET snooze_until = %s WHERE item_id = %s::uuid", date(2026, 11, 24), item["item_id"])
    view = _view(desk["tid"])
    assert "stack" not in _kinds(view) and [l["item_id"] for l in view["later"]] == [item["item_id"]]
    assert "stack" in _kinds(_view(desk["tid"], MONDAY + timedelta(days=1)))
    assert _post(desk["a"], f"/items/{item['item_id']}/dismiss").status_code == 200
    assert "stack" not in _kinds(_view(desk["tid"], MONDAY + timedelta(days=2)))


def _plan(tid, class_id, title="Adding fractions"):
    plan = {"daily_plans": [{"day": "tue", "title": title, "objective": "Add", "standards": []}]}
    _sql("INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data, approved_at) "
         "VALUES (%s::uuid, %s::uuid, 'week', %s, 'approved', %s, NOW())", class_id, tid, date(2026, 11, 23), json.dumps(plan))


def test_tomorrow_asks_for_a_sheet_then_for_a_print_then_goes_quiet(desk):
    _plan(desk["tid"], desk["fifth"])
    item = next(i for i in _view(desk["tid"])["items"] if i["kind"] == "tomorrow")
    assert item["body"] == "Tuesday's Adding fractions lesson has no sheet." and item["action"]["type"] == "make_sheet"
    aid = _new_assignment(desk["tid"], desk["fifth"])
    _sql("UPDATE assignments SET assigned_date = %s WHERE assignment_id = %s::uuid", date(2026, 11, 24), aid)
    again = next(i for i in _view(desk["tid"])["items"] if i["kind"] == "tomorrow")
    assert again["item_id"] == item["item_id"] and again["action"]["type"] == "print"
    assert again["action"]["assignment_id"] == aid and "not printed" in again["body"]
    _sql("INSERT INTO assignment_events (assignment_id, teacher_id, kind, meta) VALUES (%s::uuid, %s::uuid, 'pdf', %s)",
         aid, desk["tid"], json.dumps({"class_id": desk["fifth"]}))
    assert "tomorrow" not in _kinds(_view(desk["tid"]))


def _mistake_item(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    for n in (1, 2, 3):
        _paper(aid, desk["fifth"], desk["kids"][n], "5/16")
    for n in (4, 5, 6):
        _paper(aid, desk["fifth"], desk["kids"][n], "5/8", earned=1)
    return aid, next(i for i in _view(desk["tid"])["items"] if i["kind"] == "mistake")


@pytest.fixture
def made(monkeypatch):
    seen: list = []

    async def fake(payload):
        seen.append(payload)
        return assignment_crew.create_pending_assignment(payload)

    monkeypatch.setattr(assignments_router, "enqueue_generation", fake)
    return seen


def test_make_a_reteach_runs_create_from_stored_fields_and_a_second_tap_finds_it(desk, made):
    _, item = _mistake_item(desk)
    conn = get_connection()
    try:
        first = asyncio.run(lulia_drafts.do_item(conn, desk["tid"], item["item_id"]))
        second = asyncio.run(lulia_drafts.do_item(conn, desk["tid"], item["item_id"]))
    finally:
        conn.close()
    assert first["started"] and second["assignment_id"] == first["assignment_id"] and not second["started"]
    assert len(made) == 1 and made[0]["question_count"] == 8 and made[0]["class_id"] == desk["fifth"]
    assert made[0]["topic"].startswith("Reteach of Adding Within 20") and "prepared" not in made[0]
    assert "Kid" not in json.dumps(made[0])
    shown = next(i for i in _view(desk["tid"])["items"] if i["kind"] == "mistake")
    assert shown["draft"]["assignment_id"] == first["assignment_id"] and shown["draft"]["status"] == "generating"


def _finish(aid, work_order):
    assignment_crew.finalize_assignment(
        work_order, {"standards": [{"code": "5.NF.A.1"}]},
        {"title": "Reteach", "questions": [{"question_number": 1, "question_text": "1/8 + 2/8", "answer": "3/8"}]},
        {}, {}, {"student_html": "<p>s</p>", "answer_key_html": "<p>k</p>"}, aid)


def test_a_prepared_draft_counts_for_nothing_until_kept_and_the_cap_holds(desk, made, monkeypatch):
    monkeypatch.setenv("LULIA_PREPARE_WEEKLY_CAP", "1")
    _, item = _mistake_item(desk)
    assert asyncio.run(lulia_drafts.prepare_drafts(desk["tid"])) is None         # the switch is off by default
    assert made == []
    r = httpx.put(f"{API}/api/v1/lulia/settings", headers=_auth(desk["a"]), json={"prepare_drafts": True}, timeout=15)
    assert r.json()["prepare_drafts"] is True
    aid = asyncio.run(lulia_drafts.prepare_drafts(desk["tid"]))
    assert aid and made[0]["prepared"] is True
    _finish(aid, made[0])
    assert _sql("SELECT status, prepared_at IS NOT NULL FROM assignments WHERE assignment_id = %s::uuid", aid) == [("prepared", True)]
    assert _sql("SELECT COUNT(*) FROM generation_history WHERE assignment_id = %s::uuid", aid) == [(0,)]
    assert _sql("SELECT COUNT(*) FROM standard_activity_log WHERE source_id = %s", aid) == [(0,)]
    folder = httpx.get(f"{API}/api/v1/class-folders/{desk['fifth']}/materials", headers=_auth(desk["a"]), timeout=15).json()
    assert aid not in [m["assignment_id"] for m in folder["items"]]
    threads = httpx.get(f"{API}/api/v1/create/threads", headers=_auth(desk["a"]), timeout=15).json()["threads"]
    assert not any(t["last_artifact_id"] == aid for t in threads)

    # the weekly cap: a second mistake gets no draft
    other = _new_assignment(desk["tid"], desk["fifth"])
    for n in (1, 2, 3):
        _paper(other, desk["fifth"], desk["kids"][n], "1/9")
    for n in (4, 5, 6):
        _paper(other, desk["fifth"], desk["kids"][n], "5/8", earned=1)
    _view(desk["tid"])
    assert asyncio.run(lulia_drafts.prepare_drafts(desk["tid"])) is None and len(made) == 1

    assert _post(desk["b"], f"/drafts/{aid}/keep").status_code == 404            # not theirs
    assert _post(desk["a"], f"/drafts/{aid}/keep").status_code == 200
    assert _sql("SELECT status, kept_at IS NOT NULL FROM assignments WHERE assignment_id = %s::uuid", aid) == [("complete", True)]
    assert _sql("SELECT COUNT(*) FROM generation_history WHERE assignment_id = %s::uuid", aid) == [(1,)]
    assert _post(desk["a"], f"/drafts/{aid}/keep").status_code == 404            # only once


def test_discarding_a_prepared_draft_removes_it_and_lulia_does_not_make_it_again(desk, made):
    _, item = _mistake_item(desk)
    _sql("UPDATE teachers SET lulia_prepare_drafts = true WHERE teacher_id = %s::uuid", desk["tid"])
    aid = asyncio.run(lulia_drafts.prepare_drafts(desk["tid"]))
    _finish(aid, made[0])
    assert _post(desk["a"], f"/items/{item['item_id']}/discard").json()["discarded"] is True
    assert _sql("SELECT status FROM assignments WHERE assignment_id = %s::uuid", aid) == [("discarded",)]
    assert asyncio.run(lulia_drafts.prepare_drafts(desk["tid"])) is None and len(made) == 1


# ---------------------------------------------------------------------------
# The ask box
# ---------------------------------------------------------------------------
class _FakeMessages:
    def __init__(self, script):
        self.script, self.calls = list(script), []

    def create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs, default=str)))
        return self.script.pop(0)


def _text(text):
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=text)])


def _tool(name, **args):
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="tool_use", id=f"t-{name}", name=name, input=args)])


def _client(*script):
    return types.SimpleNamespace(messages=_FakeMessages(script))


def test_no_name_reaches_the_model_and_the_reply_gets_it_back(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    _paper(aid, desk["fifth"], desk["kids"][2], "Kid7 told me", earned=0)
    _paper(aid, desk["fifth"], desk["kids"][3], "Kid7 told me", earned=0)
    client = _client(_tool("student_record", student="STUDENT_1_2"),
                     _tool("sheet_results", assignment_id=aid, class_id=desk["fifth"]),
                     _text("STUDENT_1_2 has one approved paper."))
    out = lulia_ask.ask(desk["tid"], "How is Kid2 doing?", "/dashboard", client=client)
    assert out["answer"] == "Kid2 has one approved paper."
    sent = json.dumps(client.messages.calls)
    assert "Kid2" not in sent and "Kid7" not in sent and "STUDENT_1_2" in sent
    assert "Adding Within 20" in sent                                            # the tool's data did reach it
    _, history = lulia_ask.load_history(desk["tid"])
    assert history[-2]["content"] == "How is Kid2 doing?" and history[-1]["content"] == "Kid2 has one approved paper."
    follow = _client(_text("Still fine."))
    lulia_ask.ask(desk["tid"], "And now?", client=follow)
    assert "Kid2" not in json.dumps(follow.messages.calls)


def test_the_tools_stay_inside_the_teacher(desk):
    aid = _new_assignment(desk["tid"], desk["fifth"])
    roster_b = Roster([])
    b = desk["b"]["teacher_id"]
    assert "error" in json.loads(lulia_ask.run_tool(b, roster_b, "sheet_results", {"assignment_id": aid, "class_id": desk["fifth"]}))
    assert "error" in json.loads(lulia_ask.run_tool(b, roster_b, "day_plan", {"class_id": desk["fifth"], "date": "2026-11-24"}))
    assert json.loads(lulia_ask.run_tool(b, roster_b, "find_sheets", {"query": "Adding"}))["sheets"] == []
    assert "error" in json.loads(lulia_ask.run_tool(b, roster_b, "student_record", {"student": "STUDENT_1_1"}))
    assert "error" in json.loads(lulia_ask.run_tool(b, roster_b, "print_this", {}))
    names = {t["name"] for t in lulia_ask.TOOLS}
    assert names == {"my_classes", "waiting_list", "day_plan", "find_sheets", "sheet_results", "student_record"}


def test_the_daily_limit_stops_model_calls_and_a_failed_call_is_given_back(desk, monkeypatch):
    monkeypatch.setenv("LULIA_ASK_DAILY_CAP", "2")

    class Broken:
        def create(self, **kwargs):
            raise RuntimeError("down")

    assert lulia_ask.ask(desk["tid"], "Hello?", client=types.SimpleNamespace(messages=Broken()))["answer"] == lulia_ask.TROUBLE
    first, second = _client(_text("One.")), _client(_text("Two."))
    assert lulia_ask.ask(desk["tid"], "A?", client=first)["answer"] == "One."
    assert lulia_ask.ask(desk["tid"], "B?", client=second)["answer"] == "Two."
    third = _client(_text("Three."))
    out = lulia_ask.ask(desk["tid"], "C?", client=third)
    assert out["limited"] is True and out["answer"] == lulia_ask.OUT_OF_ASKS and third.messages.calls == []


def test_a_runaway_tool_loop_ends(desk):
    script = [_tool("my_classes")] * (lulia_ask.MAX_ROUNDS - 1) + [_text("Done.")]
    client = _client(*script)
    assert lulia_ask.ask(desk["tid"], "Loop?", client=client)["answer"] == "Done."
    assert len(client.messages.calls) == lulia_ask.MAX_ROUNDS and "tools" not in client.messages.calls[-1]


def test_today_answers_over_the_api(desk):
    r = httpx.get(f"{API}/api/v1/lulia/today", headers=_auth(desk["a"]), params={"tz": "America/New_York"}, timeout=20)
    assert r.status_code == 200 and r.json()["settings"]["prepare_drafts"] is False and r.json()["note"]["lines"]
    assert _sql("SELECT timezone FROM teachers WHERE teacher_id = %s::uuid", desk["tid"]) == [("America/New_York",)]
    assert httpx.get(f"{API}/api/v1/lulia/today", timeout=15, headers={"Authorization": "Bearer nope"}).status_code == 401
