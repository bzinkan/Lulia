"""A folder for each class (Phase 56)."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime

import httpx
import pytest
from psycopg2.extras import Json

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.routers.class_folder import (  # noqa: E402
    gradebook_csv, keep_current, lesson_now, safe_cell, school_week, sheet_result,
)
from tests.test_gradebook import _book, _paper  # noqa: E402
from tests.test_print_for_class import _master, _print, _roster, _sql, _stack, _view  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register, _scan  # noqa: E402


@pytest.fixture(scope="module")
def school():
    a, b = _register("foldera"), _register("folderb")
    fifth, sixth = _new_class(a), _new_class(a)
    return {"a": a, "b": b, "fifth": fifth, "sixth": sixth,
            "fifth_kids": _roster(a, fifth, [(1, "Ava"), (2, "Ben")]), "sixth_kids": _roster(a, sixth, [(1, "Dee")])}


@pytest.fixture
def reader(monkeypatch):
    def fake(pages, questions):
        read = {"1": "7", "2": "11", "3": "12"}
        return {"responses": read, "confidence": {k: 0.9 for k in read}, "flagged": [], "student_name": None}
    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)


def _get(t, path, **params):
    return httpx.get(f"{API}/api/v1/class-folders{path}", headers=_auth(t), params=params, timeout=20)


def _ids(items):
    return {i["assignment_id"] for i in items}


def test_a_sheet_printed_for_two_classes_is_in_both_folders(school):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])          # status 'ready' counts as finished too
    assert aid not in _ids(_get(a, f"/{school['sixth']}/materials").json()["items"])
    _print(a, aid, school["sixth"], kind="master")
    sixth = {i["assignment_id"]: i for i in _get(a, f"/{school['sixth']}/materials").json()["items"]}
    fifth = {i["assignment_id"]: i for i in _get(a, f"/{school['fifth']}/materials").json()["items"]}
    assert sixth[aid]["printed"] is True and fifth[aid]["printed"] is False and sixth[aid]["kind"] == "sheet"


def test_the_tray_files_a_sheet_in_one_tap(school):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], None)
    _sql("UPDATE assignments SET status = 'complete' WHERE assignment_id = %s::uuid", aid)
    assert aid in _ids(_get(a, "").json()["unfiled"])
    r = httpx.post(f"{API}/api/v1/class-folders/{school['fifth']}/file", headers=_auth(a), timeout=15, json={"assignment_id": aid})
    assert r.json()["class_id"] == school["fifth"]
    listing = _get(a, "").json()
    assert aid not in _ids(listing["unfiled"])
    assert aid in _ids(_get(a, f"/{school['fifth']}/materials").json()["items"])
    assert httpx.post(f"{API}/api/v1/class-folders/{school['sixth']}/file", headers=_auth(a), timeout=15,
                      json={"assignment_id": aid}).status_code == 409


def test_scans_and_grades_land_in_the_right_folder_and_only_approved_marks_export(school, reader):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    doc = _master(a, aid, school["fifth"])
    batch, _ = _stack(a, [_scan(doc[0], number=1), _scan(doc[1]), _scan(doc[0], number=2), _scan(doc[1])])
    copies = _view(a, batch)["copies"]

    scans = _get(a, f"/{school['fifth']}/scans").json()["items"]
    mine = next(s for s in scans if s["batch_id"] == batch)
    assert (mine["papers"], mine["waiting"]) == (2, 2) and "Adding Within 20" in mine["titles"]
    assert batch not in [s["batch_id"] for s in _get(a, f"/{school['sixth']}/scans").json()["items"]]

    line = next(g for g in _get(a, f"/{school['fifth']}/grades").json()["items"] if g["assignment_id"] == aid)
    assert (line["papers"], line["waiting"], line["approved"], line["average"]) == (2, 2, 0, None)

    file = _get(a, f"/{school['fifth']}/gradebook.csv")
    assert file.headers["content-type"].startswith("text/csv") and "gradebook.csv" in file.headers["content-disposition"]
    assert "Adding Within 20" not in file.text                  # a draft is not a grade yet

    first = next(c for c in copies if c["student_id"] == school["fifth_kids"][1])
    httpx.post(f"{API}/api/v1/submissions/{first['submission_id']}/approve", headers=_auth(a), timeout=15).raise_for_status()
    rows = list(csv.reader(io.StringIO(_get(a, f"/{school['fifth']}/gradebook.csv").text.lstrip("﻿"))))
    head, ava, ben = rows[0], rows[1], rows[2]
    column = next(i for i, h in enumerate(head) if "Adding Within 20" in h and "4 pts" in h)
    assert (ava[0], ava[1], ava[column]) == ("1", "Ava", "4") and ben[1] == "Ben" and ben[column] == ""
    assert ava[-1] == "100.0"
    line = next(g for g in _get(a, f"/{school['fifth']}/grades").json()["items"] if g["assignment_id"] == aid)
    assert (line["waiting"], line["approved"], float(line["average"])) == (1, 1, 100.0)
    head = _get(a, f"/{school['fifth']}").json()
    assert head["students"] == 2 and head["approved"] >= 1


def test_another_teacher_cannot_open_a_folder(school):
    b, fifth = school["b"], school["fifth"]
    for path in ("", "/materials", "/scans", "/grades", "/gradebook.csv"):
        assert _get(b, f"/{fifth}{path}").status_code == 403, path
    assert fifth not in [c["class_id"] for c in _get(b, "").json()["classes"]]
    theirs = _new_assignment(b["teacher_id"], None)
    assert httpx.post(f"{API}/api/v1/class-folders/{fifth}/file", headers=_auth(b), timeout=15,
                      json={"assignment_id": theirs}).status_code == 403
    aid = _new_assignment(school["a"]["teacher_id"], None)
    own = _new_class(b)
    assert httpx.post(f"{API}/api/v1/class-folders/{own}/file", headers=_auth(b), timeout=15,
                      json={"assignment_id": aid}).status_code == 403


# ---------------------------------------------------------------------------
# What a class card says (Phase 156)
# ---------------------------------------------------------------------------
def _card(t, class_id, **params):
    return next(c for c in _get(t, "", **params).json()["classes"] if c["class_id"] == class_id)


def test_a_class_card_names_the_lesson_the_class_is_on(school):
    a, fifth = school["a"], school["fifth"]
    assert _card(a, fifth, today="2027-03-10")["lesson"] is None
    week = [{"day": day, "title": title} for day, title in (("mon", "Count on"), ("wed", "Make ten"), ("fri", "Doubles"))]
    plan = "INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data) " \
           "VALUES (%s::uuid, %s::uuid, 'week', %s, %s, %s)"
    _sql(plan, fifth, a["teacher_id"], "2027-03-08", "complete", Json({"daily_plans": week}))
    _sql(plan, fifth, a["teacher_id"], "2027-03-15", "suggested", Json({"daily_plans": [{"day": "mon", "title": "A preview"}]}))

    assert _card(a, fifth, today="2027-03-10")["lesson"] == {"when": "today", "date": "2027-03-10", "title": "Make ten"}
    assert _card(a, fifth, today="2027-03-11")["lesson"] == {"when": "next", "date": "2027-03-12", "title": "Doubles"}
    _sql("INSERT INTO school_calendar (teacher_id, school_year, date, day_type, label) "
         "VALUES (%s::uuid, '2026-2027', '2027-03-12', 'holiday', 'No school')", a["teacher_id"])
    assert _card(a, fifth, today="2027-03-11")["lesson"] == {"when": "last", "date": "2027-03-10", "title": "Make ten"}
    assert _card(a, fifth, today="2027-03-13")["lesson"] is None      # a Saturday looks at the coming week; a preview is not a plan
    assert _card(a, school["sixth"], today="2027-03-10")["lesson"] is None
    assert _get(a, "", today="March 10").status_code == 422


def test_a_class_card_says_how_the_last_graded_sheet_went(school):
    a = school["a"]
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    card = _card(a, cid)
    assert (card["students"], card["waiting"], card["last_graded"]) == (3, 0, None) and "approved" not in card

    old, new = _new_assignment(a["teacher_id"], cid), _new_assignment(a["teacher_id"], cid)
    _sql("UPDATE assignments SET title = 'Doubles' WHERE assignment_id = %s::uuid", new)
    _paper(old, cid, kids[1], [(1, 4)], approved=True)
    _sql("UPDATE submissions SET approved_at = '2026-11-10' WHERE assignment_id = %s::uuid", old)
    _paper(new, cid, kids[1], [(4, 4)], approved=True)
    _paper(new, cid, kids[2], [(2, 4)], approved=True)
    _paper(new, cid, kids[3], [(0, 4)], approved=False)               # a draft is not a grade yet
    card = _card(a, cid)
    last = card["last_graded"]
    assert (last["assignment_id"], last["title"], card["waiting"]) == (new, "Doubles", 1)
    assert (last["average"], last["papers"], last["under"]) == (75.0, 2, 1)
    assert last["approved_at"] == "2026-11-20T00:00:00+00:00"

    # The gradebook's own rules: a score the teacher types over a paper counts instead, and an excuse counts nothing.
    put = lambda body: httpx.put(f"{API}/api/v1/gradebook/classes/{cid}/marks", headers=_auth(a), json=body, timeout=15)  # noqa: E731
    assert put({"column": f"s:{new}", "student_id": kids[2], "status": "score", "points": 3}).status_code == 200
    last = _card(a, cid)["last_graded"]
    assert (last["average"], last["papers"], last["under"]) == (87.5, 2, 0)
    column = next(c for c in _book(a, cid, term_id="all")["columns"] if c["key"] == f"s:{new}")
    assert column["average"] == last["average"]
    assert put({"column": f"s:{new}", "student_id": kids[1], "status": "excused"}).status_code == 200
    last = _card(a, cid)["last_graded"]
    assert (last["average"], last["papers"]) == (75.0, 1)
    assert cid not in [c["class_id"] for c in _get(school["b"], "").json()["classes"]]      # another teacher sees none of it


# ---------------------------------------------------------------------------
# No database
# ---------------------------------------------------------------------------
def test_the_card_looks_at_this_week_or_the_coming_one_at_the_weekend():
    assert school_week(date(2026, 12, 2)) == date(2026, 11, 30)       # a Wednesday
    assert school_week(date(2026, 11, 30)) == date(2026, 11, 30)
    assert school_week(date(2026, 12, 5)) == school_week(date(2026, 12, 6)) == date(2026, 12, 7)


def test_the_card_names_todays_lesson_else_the_next_else_the_last():
    monday = date(2026, 11, 30)
    lessons = {"2026-11-30": {"title": "Count on"}, "2026-12-02": {"title": "Make ten"}, "2026-12-04": {"title": ""}}
    assert lesson_now(lessons, set(), date(2026, 12, 2), monday) == {"when": "today", "date": "2026-12-02", "title": "Make ten"}
    assert lesson_now(lessons, set(), date(2026, 12, 1), monday)["title"] == "Make ten"
    assert lesson_now(lessons, set(), date(2026, 12, 3), monday) == {"when": "next", "date": "2026-12-04", "title": "Lesson"}
    assert lesson_now(lessons, {"2026-12-04"}, date(2026, 12, 3), monday) == {"when": "last", "date": "2026-12-02", "title": "Make ten"}
    assert lesson_now(lessons, {"2026-12-02"}, date(2026, 12, 2), monday)["when"] == "next"      # no lesson on a day off
    assert lesson_now({}, set(), date(2026, 12, 2), monday) is None
    assert lesson_now({"2026-12-09": {"title": "Next week"}}, set(), date(2026, 12, 2), monday) is None


def _scan_paper(student, earned, possible=10, approved=True, day=1):
    return {"student_id": student, "status": "graded", "approved_at": datetime(2026, 11, 20) if approved else None,
            "created_at": datetime(2026, 11, day), "earned": earned, "possible": possible}


def test_a_sheets_result_counts_what_the_gradebook_counts():
    papers = [_scan_paper("a", 10), _scan_paper("b", 7), _scan_paper("c", 6.96), _scan_paper("d", 2, approved=False)]
    assert sheet_result(papers, {}, 10.0) == {"average": 79.9, "papers": 3, "under": 0}           # 69.6 shows as 70
    assert sheet_result(papers[3:], {}, 10.0) is None                                              # drafts only
    typed = {"status": "score", "points": 5, "updated_at": datetime(2026, 11, 21)}
    assert sheet_result(papers, {"a": typed}, 10.0) == {"average": 63.2, "papers": 3, "under": 1}
    assert sheet_result(papers, {"a": {"status": "excused"}, "e": {**typed, "points": 9}}, 10.0)["papers"] == 3
    stale = {**typed, "updated_at": datetime(2026, 10, 1)}                                         # typed before the paper came in
    assert sheet_result(papers[:1], {"a": stale}, 10.0) == {"average": 100.0, "papers": 1, "under": 0}


def _row(aid, source=None, version=1, template="worksheet", day=1, **extra):
    return {"assignment_id": aid, "source_id": source, "version": version, "output_template_id": template,
            "created_at": datetime(2026, 11, day), **extra}


def test_only_the_newest_version_shows_unless_an_older_one_was_really_used():
    rows = [_row("v1"), _row("v2", "v1", 2, day=2), _row("v3", "v2", 3, day=3),
            _row("deck", "v2", 3, template="slide_deck", day=4)]
    assert {r["assignment_id"] for r in keep_current(rows)} == {"v3", "deck"}
    rows[0]["printed"] = True
    assert {r["assignment_id"] for r in keep_current(rows)} == {"v1", "v3", "deck"}
    rows[0]["printed"], rows[1]["papers"] = False, 3
    assert {r["assignment_id"] for r in keep_current(rows)} == {"v2", "v3", "deck"}


def test_a_name_cannot_run_as_a_spreadsheet_formula():
    for bad in ("=HYPERLINK(1)", "+1", "-1", "@x"):
        assert safe_cell(bad).startswith("'")
    assert safe_cell("Ava") == "Ava"
    text = gradebook_csv([{"student_id": "s", "class_number": 1, "display_name": "=cmd()"}], [])
    assert "'=cmd()" in text


def test_the_gradebook_shows_the_newest_approved_paper():
    day1, day2 = datetime(2026, 11, 1), datetime(2026, 11, 2)
    papers = [{"student_id": "s", "assignment_id": "a", "title": "Fractions", "created_at": day2, "earned": 8, "possible": 10},
              {"student_id": "s", "assignment_id": "a", "title": "Fractions", "created_at": day1, "earned": 2, "possible": 10}]
    rows = list(csv.reader(io.StringIO(gradebook_csv([{"student_id": "s", "class_number": 3, "display_name": None}], papers).lstrip("﻿"))))
    assert rows[0][2] == "Fractions (Nov 1, 10 pts)" and rows[1][:3] == ["3", "Student 3", "8"] and rows[1][-1] == "80.0"
