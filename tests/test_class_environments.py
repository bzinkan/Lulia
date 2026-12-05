"""Each class is its own environment (Phase 129): what one class shows never counts, lists or reads another's."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import httpx
import pytest

pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from src.lms_agents.tools import lulia_watchers as lw  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from tests.test_lulia_alongside import _paper  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register  # noqa: E402

MONDAY = datetime(2026, 11, 23, 8, 0, tzinfo=timezone.utc)


@pytest.fixture
def two():
    """One teacher, two classes, a stack waiting in the first."""
    t, other = _register("enva"), _register("envb")
    math, science = _new_class(t), _new_class(t)
    _sql("UPDATE classes SET name = 'Five Math' WHERE class_id = %s::uuid", math)
    _sql("UPDATE classes SET name = 'Five Science', subject = 'Science' WHERE class_id = %s::uuid", science)
    return {"t": t, "other": other, "tid": t["teacher_id"], "math": math, "science": science,
            "math_kids": _roster(t, math, [(n, f"M{n}") for n in range(1, 4)]),
            "science_kids": _roster(t, science, [(n, f"S{n}") for n in range(1, 4)])}


def _home(two, class_id=None):
    r = httpx.get(f"{API}/api/v1/dashboard/home", headers=_auth(two["t"]), timeout=20,
                  params={"class_id": class_id} if class_id else {})
    r.raise_for_status()
    return r.json()


def _marks(tid, class_id):
    """What the menu marks for the open class (Phase 167), read the way the page reads it."""
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", tid)
    conn = get_connection()
    try:
        return lw.today_view(conn, tid, now=MONDAY, class_id=class_id)["waiting"]
    finally:
        conn.close()


def _plan(two, class_id, status, week, minutes_ago=0):
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, status, plan_data, week_start_date, created_at) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'week', %s, '{}', %s, NOW() - make_interval(mins => %s))",
         str(uuid.uuid4()), class_id, two["tid"], status, week, minutes_ago)


def _master(sid, percent):
    _sql("INSERT INTO student_mastery (student_id, standard_id, mastery_percentage) VALUES (%s::uuid, '5.NF.A.1', %s)", sid, percent)


# ---------------------------------------------------------------------------
# The Dashboard
# ---------------------------------------------------------------------------
def test_a_class_dashboard_counts_only_that_class(two):
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["math"], two["math_kids"][1], "5/8", approved=False)
    math, science = _home(two, two["math"]), _home(two, two["science"])
    assert math["stats"]["assignments_week"] == 1 and science["stats"]["assignments_week"] == 0
    assert math["today"]["pending_grading_count"] == 1 and science["today"]["pending_grading_count"] == 0
    assert sum(d["value"] for d in math["weekly_activity"]) == 1 and sum(d["value"] for d in science["weekly_activity"]) == 0
    assert [a["ref_id"] for a in math["recent_activity"]] == [aid] and science["recent_activity"] == []
    assert _home(two)["stats"]["assignments_week"] == 1                  # no class open: the whole account, as before


def test_an_approved_week_shows_on_its_own_class(two):
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, status, plan_data, approved_at) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'week', 'approved', '{}', NOW())", str(uuid.uuid4()), two["math"], two["tid"])
    assert [a["kind"] for a in _home(two, two["math"])["recent_activity"]] == ["plan_approved"]
    assert _home(two, two["science"])["recent_activity"] == []


def test_mastery_follows_the_paper_when_one_sheet_is_used_in_two_classes(two):
    aid = _new_assignment(two["tid"], two["math"])                       # filed in math, used in science as well
    _paper(aid, two["math"], two["math_kids"][1], "5/8", earned=1)
    _paper(aid, two["science"], two["science_kids"][1], "5/8", earned=0)
    _master(two["math_kids"][1], 90)
    _master(two["science_kids"][1], 10)
    assert [(s["name"], s["pct"]) for s in _home(two, two["math"])["mastery"]["subjects"]] == [("Math", 90.0)]
    assert [(s["name"], s["pct"]) for s in _home(two, two["science"])["mastery"]["subjects"]] == [("Science", 10.0)]


# ---------------------------------------------------------------------------
# Lulia's note and list
# ---------------------------------------------------------------------------
def _today(two, class_id=None):
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", two["tid"])
    r = httpx.get(f"{API}/api/v1/lulia/today", headers=_auth(two["t"]), timeout=20,
                  params={"tz": "America/New_York", **({"class_id": class_id} if class_id else {})})
    r.raise_for_status()
    return r.json()


def test_lulias_list_is_the_open_class_and_the_others_are_only_a_count(two):
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["math"], two["math_kids"][1], "5/8", approved=False)
    math, science = _today(two, two["math"]), _today(two, two["science"])
    assert "stack" in [i["kind"] for i in math["items"]]
    assert {i["class_id"] for i in math["items"]} == {two["math"]}
    assert {i["class_id"] for i in science["items"]} <= {two["science"]}
    assert "stack" not in [i["kind"] for i in science["items"]]
    said = " ".join([*science["note"]["lines"], *[i["title"] + i["body"] for i in science["items"]]])
    assert "Adding Within 20" not in said and "Five Math" not in said
    waiting = {e["class_id"]: e["count"] for e in science["elsewhere"]}
    assert waiting == {two["math"]: len(math["items"])}
    assert two["science"] not in waiting and all(set(e) == {"class_id", "count"} for e in science["elsewhere"])
    assert "mistakes" not in math                                        # for the drafts, never sent


def test_with_no_class_open_the_list_is_the_whole_account(two):
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["math"], two["math_kids"][1], "5/8", approved=False)
    view = _today(two)
    assert "stack" in [i["kind"] for i in view["items"]] and view["elsewhere"] == []


def test_a_class_that_is_not_the_teachers_shows_nothing_of_theirs(two):
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["math"], two["math_kids"][1], "5/8", approved=False)
    view = _today(two, _new_class(two["other"]))
    assert view["items"] == [] and "Adding Within 20" not in str(view)


def test_the_note_names_the_class_when_nothing_waits_there():
    assert lw.build_note(MONDAY, True, [], [], "Five Science")["lines"] == ["Nothing is waiting in Five Science."]
    assert lw.build_note(MONDAY, True, [], [])["lines"] == ["Nothing is waiting for you."]


# ---------------------------------------------------------------------------
# Sheets to print
# ---------------------------------------------------------------------------
def _mine(two, class_id):
    r = httpx.get(f"{API}/api/v1/assignments/mine", headers=_auth(two["t"]), timeout=20,
                  params={"limit": 200, "class_id": class_id})
    r.raise_for_status()
    return {a["assignment_id"] for a in r.json()["items"]}


def test_the_scan_page_lists_the_sheets_of_the_open_class(two):
    in_math, in_science = _new_assignment(two["tid"], two["math"]), _new_assignment(two["tid"], two["science"])
    unfiled = _new_assignment(two["tid"], None)
    gone = _new_assignment(two["tid"], two["math"])
    _sql("UPDATE assignments SET status = 'discarded' WHERE assignment_id = %s::uuid", gone)
    assert _mine(two, two["math"]) == {in_math, unfiled} and _mine(two, two["science"]) == {in_science, unfiled}
    # A sheet printed for a second class is that class's as well.
    r = httpx.post(f"{API}/api/v1/assignments/{in_math}/print", headers=_auth(two["t"]), timeout=120,
                   json={"class_id": two["science"], "kind": "class_set"})
    assert r.status_code == 200, r.text
    assert _mine(two, two["science"]) == {in_math, in_science, unfiled}
    assert _mine(two, _new_class(two["other"])) == {unfiled}             # never another teacher's, and none of a class not theirs


def test_retired_evidence_loop_routes_are_unavailable(two):
    aid = _new_assignment(two["tid"], two["math"])
    headers = _auth(two["t"])
    response = httpx.post(f"{API}/api/v1/evidence-loop/assignments/{aid}/analyze", headers=headers, timeout=20)
    assert response.status_code == 404
    response = httpx.get(f"{API}/api/v1/evidence-loop/classes/{two['math']}/recommendations", headers=headers, timeout=20)
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# The menu's marks (Phase 167)
# ---------------------------------------------------------------------------
def test_the_menu_counts_the_papers_to_review_in_the_open_class_only(two):
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["math"], two["math_kids"][1], "5/8", approved=False)
    _paper(aid, two["math"], two["math_kids"][2], "3/8", approved=False, status="needs_review")
    _paper(aid, two["math"], two["math_kids"][3], "5/8", approved=True)
    assert _marks(two["tid"], two["math"]) == {"papers": 2, "draft_week": False}
    assert _marks(two["tid"], two["science"]) == {"papers": 0, "draft_week": False}


def test_a_paper_counts_in_the_class_it_was_printed_for(two):
    """One sheet printed for two classes (decision 39): the paper's own class decides, not the sheet's."""
    aid = _new_assignment(two["tid"], two["math"])
    _paper(aid, two["science"], two["science_kids"][1], "5/8", approved=False)
    assert _marks(two["tid"], two["math"])["papers"] == 0
    assert _marks(two["tid"], two["science"])["papers"] == 1


def test_a_week_still_in_preview_marks_next_week_until_it_is_approved(two):
    _plan(two, two["science"], "suggested", "2026-11-23", minutes_ago=10)          # MONDAY's own week
    assert _marks(two["tid"], two["science"])["draft_week"] is True
    assert _marks(two["tid"], two["math"])["draft_week"] is False
    _plan(two, two["science"], "approved", "2026-11-23")                           # the newer plan for that week
    assert _marks(two["tid"], two["science"])["draft_week"] is False


def test_an_old_or_turned_down_preview_never_marks_next_week(two):
    _plan(two, two["math"], "suggested", "2026-11-16")       # last week's, never approved
    _plan(two, two["math"], "discarded", "2026-11-30")       # next week's, turned down
    assert _marks(two["tid"], two["math"])["draft_week"] is False
    _plan(two, two["math"], "suggested", "2026-11-30")       # a preview of next week
    assert _marks(two["tid"], two["math"])["draft_week"] is True


def test_with_no_class_open_the_menu_has_no_marks(two):
    _sql("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", two["tid"])
    conn = get_connection()
    try:
        assert lw.today_view(conn, two["tid"], now=MONDAY)["waiting"] is None
    finally:
        conn.close()
