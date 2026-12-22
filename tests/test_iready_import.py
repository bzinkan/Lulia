"""i-Ready's report files, read the way they really are laid out (Phase 206).

The headings below are the ones i-Ready's exports use (Microsoft's Open Education Analytics publishes made-up files in
the same layouts, and Education Analytics and KIPP publish the column lists). The students are invented.

* The lesson file becomes a column a week (lessons passed against a goal) and one for each lesson the teacher assigned.
* "Lesson Grade" is the grade a lesson is at, never a score.
* A Diagnostic file is refused: scale scores and placements are levels, not grades. So are a percentile, a Lexile and
  a RIT score in any site's file.
* A file's headings can be sent to Lulia with no name and no score in them.
"""
from __future__ import annotations

import json

import httpx
import pytest

from src.lms_agents.tools import score_file as sf
from src.lms_agents.tools.school_gradebook import FileProblem
from tests.test_score_file import ROSTER, _base, _by_name, _csv, _headers

LESSON_HEADS = ("Last Name,First Name,Student ID,Student Grade,Academic Year,School,Subject,Domain,Lesson Grade,"
                "Lesson Level,Lesson ID,Lesson Name,Lesson Objective,Lesson Language,Completion Date,"
                "Total Time on Lesson (min),Score,Passed or Not Passed,Teacher-Assigned Lesson")


def _lesson(last, first, sid, lesson, day, score, passed, assigned="N", subject="Math", grade="5"):
    ident = "DI.MATH." + lesson.replace(" ", "")
    return (f"{last},{first},{sid},5,2026,Lake School,{subject},Number and Operations,{grade},Mid,{ident},{lesson},"
            f"Objective of {lesson},English,{day},14,{score},{'Passed' if passed else 'Not Passed'},{assigned}")


# Two weeks: Monday 12/07/2026 and Monday 12/14/2026. "Ratio Tables" is the lesson the teacher assigned.
LESSONS = _csv("\n".join([
    LESSON_HEADS,
    _lesson("Reed", "Jordan", "9001", "Add Decimals", "12/08/2026", 100, True, grade="K"),
    _lesson("Reed", "Jordan", "9001", "Multiply Decimals", "12/09/2026", 83, True, grade="4"),
    _lesson("Reed", "Jordan", "9001", "Divide Decimals", "12/10/2026", 50, False),
    _lesson("Reed", "Jordan", "9001", "Ratio Tables", "12/15/2026", 60, False, "Y"),
    _lesson("Reed", "Jordan", "9001", "Ratio Tables", "12/16/2026", 90, True, "Y"),
    _lesson("Flint", "Maya", "9002", "Add Decimals", "12/08/2026", 100, True, grade="K"),
    _lesson("Flint", "Maya", "9002", "Ratio Tables", "12/14/2026", 75, True, "Y"),
    _lesson("Flint", "Maya", "9002", "Unit Rates", "12/15/2026", 100, True, grade="6"),
    _lesson("Flint", "Maya", "9002", "Percent Problems", "12/16/2026", 100, True, grade="6"),
    _lesson("Stone", "Avery", "9003", "Divide Decimals", "12/09/2026", 40, False),
    _lesson("Stone", "Avery", "9003", "Ratio Tables", "12/18/2026", 100, True, "Y"),
    _lesson("Low", "Noah", "9004", "Place Value", "12/19/2026", 67, False, grade="3"),
]))


def _columns(reading: dict) -> dict:
    return {c["heading"]: c for c in reading["columns"]}


def _values(reading: dict, heading: str) -> dict:
    names = {p["key"]: p["name"] for p in reading["people"]}
    return {names[key]: raw for key, raw in _columns(reading)[heading]["values"].items()}


# ---------------------------------------------------------------------------
# The lesson file
# ---------------------------------------------------------------------------
def test_an_iready_lesson_file_is_a_column_a_week_and_one_for_each_assigned_lesson():
    reading = sf.read_scores(LESSONS, "export (3).csv", ROSTER)          # known by its headings, not its name
    assert reading["layout"] == "iready" and reading["site"] == "i-Ready"
    assert [p["student_id"] for p in reading["people"]] == ["s1", "s2", "s3", "s4"]
    assert [c["heading"] for c in reading["columns"]] == [
        "Math lessons passed, week of 2026-12-14", "Math lessons passed, week of 2026-12-07", "Ratio Tables"]

    this = _columns(reading)["Math lessons passed, week of 2026-12-14"]
    assert this["title"] == "Math lessons passed, week of Dec 14" and this["date"] == "2026-12-18"
    assert (this["kind"], this["out_of"], this["sure"], this["cap"], this["worth"]) == ("number", 2.0, True, True, 10.0)
    # A lesson failed and then passed is one lesson passed; Noah finished one and passed none, which is a 0.
    assert _values(reading, this["heading"]) == {"Reed, Jordan": "1", "Flint, Maya": "3", "Stone, Avery": "1",
                                                 "Low, Noah": "0"}
    # Noah finished nothing the week before: nothing is said for him there (missing work is the teacher's to call).
    assert _values(reading, "Math lessons passed, week of 2026-12-07") == \
        {"Reed, Jordan": "2", "Flint, Maya": "1", "Stone, Avery": "0"}

    assigned = _columns(reading)["Ratio Tables"]
    assert assigned["part"] == "lesson" and assigned["out_of"] == 100.0 and assigned["default"] and not assigned.get("cap")
    assert _values(reading, "Ratio Tables") == {"Reed, Jordan": "90", "Flint, Maya": "75", "Stone, Avery": "100"}
    assert list(assigned["tries"].values()) == [2]                         # Jordan's best of two tries
    # The six lessons nobody assigned are each student's own path: counted in the weeks, never a column each.
    assert reading["iready"] == {"goal": 2, "weeks": 2, "lessons": 7, "listed": 1, "undated": 0, "subjects": ["Math"],
                                 "other_subjects": [], "class_subject": None}
    assert "_roles" not in reading


def test_passing_more_than_the_goal_is_full_marks_and_no_more():
    assert sf.points_for("3", 2, 10, cap=True) == 10                       # 3 lessons against a goal of 2
    assert sf.points_for("1", 2, 10, cap=True) == 5
    assert sf.points_for("0", 2, 10, cap=True) == 0
    assert sf.points_for("3", 2, 10) == 15                                 # any other column keeps extra credit
    assert sf.share("150%", None, cap=True) == 1.0
    assert sf.source_for("i-Ready", "Week", 2.0, sf.date(2026, 12, 18), cap=True)["cap"] is True
    assert "cap" not in sf.source_for("Quizlet", "Set 1", 100.0, sf.date(2026, 12, 18))


def test_a_lesson_assigned_to_a_few_students_starts_unticked():
    rows = [LESSON_HEADS]
    for n in range(1, 7):
        rows.append(_lesson(f"Kid{n}", "Sam", str(9100 + n), "Add Decimals", "12/08/2026", 100, True))
    rows.append(_lesson("Kid1", "Sam", "9101", "Small Group Lesson", "12/09/2026", 80, True, "Y"))
    rows.append(_lesson("Kid2", "Sam", "9102", "Small Group Lesson", "12/09/2026", 70, True, "Y"))
    reading = sf.read_scores(_csv("\n".join(rows)), "iready.csv", [])
    small = _columns(reading)["Small Group Lesson"]
    assert small["assigned"] == 2 and small["default"] is False            # 2 of 6: offered, ticked by the teacher


def test_another_subjects_lessons_start_unticked_in_a_class():
    rows = LESSONS.decode().split("\r\n") + [
        _lesson("Reed", "Jordan", "9001", "Main Idea", "12/15/2026", 100, True, subject="Reading")]
    both = _csv("\n".join(rows))
    math = sf.read_scores(both, "iready.csv", ROSTER, subject="Mathematics")
    ticked = {c["heading"]: c["default"] for c in math["columns"] if c["part"] == "week"}
    assert ticked == {"Math lessons passed, week of 2026-12-14": True, "Reading lessons passed, week of 2026-12-14": False,
                      "Math lessons passed, week of 2026-12-07": True}
    assert math["iready"]["other_subjects"] == ["Reading"] and math["iready"]["class_subject"] == "Mathematics"
    # A class that is neither (a homeroom, science) is offered both ticked: Lulia cannot tell which it wants.
    homeroom = sf.read_scores(both, "iready.csv", ROSTER, subject="General")
    assert all(c["default"] for c in homeroom["columns"] if c["part"] == "week")
    assert homeroom["iready"]["other_subjects"] == []


def test_the_class_keeps_its_goal_and_points_from_its_last_iready_week():
    reading = sf.read_scores(LESSONS, "iready.csv", ROSTER)
    earlier = [{"key": "c:1", "site": "Quizlet", "cap": False, "out_of": 100.0, "points_possible": 50.0},
               {"key": "c:2", "site": "i-Ready", "cap": True, "out_of": 3.0, "points_possible": 20.0},
               {"key": "c:3", "site": "i-Ready", "cap": True, "out_of": 5.0, "points_possible": 5.0}]
    sf.keep_goal(reading, earlier)                                         # newest first: the 3, not the 5
    weeks = [c for c in reading["columns"] if c["part"] == "week"]
    assert reading["iready"]["goal"] == 3 and all((c["out_of"], c["worth"]) == (3.0, 20.0) for c in weeks)
    assert _columns(reading)["Ratio Tables"]["out_of"] == 100.0            # a lesson's score is still a percent
    untouched = sf.read_scores(LESSONS, "iready.csv", ROSTER)
    sf.keep_goal(untouched, earlier[:1])
    assert untouched["iready"]["goal"] == 2


# ---------------------------------------------------------------------------
# A lesson's grade is not a score
# ---------------------------------------------------------------------------
def test_a_lesson_grade_is_never_the_score():
    assert sf.profile("Lesson Grade", ["K", "1", "2", "3", "4", "5", "3", "4", "2", "1"]) is None
    assert sf.profile("Lesson Grade", ["3", "4", "5", "6", "3", "4"]) is None
    assert sf.profile("Grade", ["K", "1", "1", "2", "2", "2"]) is None     # K beside numbers is a grade level
    assert sf.profile("Lesson Level", ["1", "2", "3", "4"]) is None
    assert sf.profile("Grade", ["85", "70", "90", "100"])["out_of"] == 100  # a grade that is a score still is
    # A row a try from another site, with the lesson's grade standing before the score.
    file = _csv("""
Student,Lesson,Lesson Grade,Final Grade,Score
Jordan Reed,Area,6,88,90
Maya Flint,Area,5,70,75
Avery Stone,Area,4,65,60
Noah Low,Area,3,50,55
""")
    reading = sf.read_scores(file, "practice.csv", ROSTER)
    assert reading["layout"] == "long"
    assert [s["heading"] for s in reading["score_columns"]] == ["Final Grade", "Score"]
    assert reading["score_columns"][[s["index"] for s in reading["score_columns"]].index(reading["score_column"])][
        "heading"] == "Score"                                              # "Score" beats "Final Grade"
    assert _values(reading, "Area")["Jordan Reed"] == "90"


# ---------------------------------------------------------------------------
# Levels are not grades
# ---------------------------------------------------------------------------
DIAGNOSTIC = _csv("""
Last Name,First Name,Student ID,Student Grade,Academic Year,School,Start Date,Completion Date,Duration (min),Rush Flag,Overall Scale Score,Overall Placement,Overall Relative Placement,Percentile,Grouping,Quantile Measure,Quantile Range,Number and Operations Scale Score,Number and Operations Placement,Annual Typical Growth Measure,Annual Stretch Growth Measure,Mid On Grade Level Scale Score
Reed,Jordan,9001,5,2026,Lake School,8/20/2026,8/21/2026,48,,484,Grade 5,On Level,61,4,770Q,720Q-820Q,490,Grade 5,18,30,498
Flint,Maya,9002,5,2026,Lake School,8/20/2026,8/21/2026,52,,455,Grade 4,1 Grade Level Below,34,2,640Q,590Q-690Q,450,Grade 4,18,30,498
""")
DIAGNOSTIC_AND_INSTRUCTION = _csv("""
Last Name,First Name,Student ID,Student Grade,Subject,Annual Typical Growth Measure,Diagnostic: Overall Scale Score (Most Recent),Diagnostic: Overall Placement (Most Recent),Diagnostic: Percentile (Most Recent),Instruction: Overall Lessons Passed,Instruction: Overall Pass Rate (%)
Reed,Jordan,9001,5,Math,18,484,Grade 5,61,7,70
Flint,Maya,9002,5,Math,18,455,Grade 4,34,4,57
""")


@pytest.mark.parametrize("file", [DIAGNOSTIC, DIAGNOSTIC_AND_INSTRUCTION])
def test_an_iready_diagnostic_file_is_refused_as_grades(file):
    assert sf.iready_kind([sf.fold(h) for h in file.decode().split("\r\n")[0].split(",")]) == "diagnostic"
    with pytest.raises(FileProblem) as refused:
        sf.read_scores(file, "class export.csv", ROSTER)
    assert str(refused.value) == sf.IREADY_DIAGNOSTIC
    assert "Personalized Instruction by Lesson" in sf.IREADY_DIAGNOSTIC


def test_a_tests_levels_are_left_out_of_any_sites_file():
    for head in ("Percentile", "National Percentile Rank", "Lexile", "Quantile Measure", "RIT Score", "TestRITScore",
                 "Scaled Score", "Overall Scale Score", "Grade Equivalent", "GE", "Stanine", "NCE",
                 "Annual Typical Growth Measure", "TestStandardError", "Grouping"):
        assert sf.is_level_head(sf.fold(head)), head
        assert sf.profile(head, ["210", "198", "224"]) is None, head
    for head in ("Percent", "Percent Correct", "Merit Score", "Score", "Spirit points", "Accuracy"):
        assert not sf.is_level_head(sf.fold(head)), head

    mixed = _csv("""
Student,Unit Test %,Percentile,RIT Score,Lexile,Notes
Jordan Reed,85%,61,214,820L,
Maya Flint,70%,34,201,700L,
""")
    reading = sf.read_scores(mixed, "winter.csv", ROSTER)
    assert [c["heading"] for c in reading["columns"]] == ["Unit Test %"]
    assert reading["left_out"] == ["Percentile", "RIT Score", "Lexile"]    # said to the teacher, never offered

    levels = _csv("""
Student,Lexile
Jordan Reed,820L
Maya Flint,700L
""")
    with pytest.raises(FileProblem) as refused:
        sf.read_scores(levels, "map.csv", ROSTER)
    assert str(refused.value) == sf.LEVELS_ONLY


# ---------------------------------------------------------------------------
# A file's headings, sent with no name and no score
# ---------------------------------------------------------------------------
def test_a_files_headings_leave_without_a_name_or_a_score():
    report = sf.heading_report(LESSONS, "Mrs Park period 3 - Jordan.csv", ROSTER)
    table, = report["tables"]
    assert [h["text"] for h in table["headings"]] == LESSON_HEADS.split(",")
    roles = {h["text"]: h["role"] for h in table["headings"] if h["role"]}
    assert roles == {"Last Name": "last name", "First Name": "first name", "Student ID": "id", "Lesson Name": "activity",
                     "Completion Date": "date", "Score": "scores"}
    assert table["sure"] and table["layout"] == "iready" and table["rows_under"] == 12
    assert report["read"] == {"layout": "iready", "site": "i-Ready", "students": 4, "paired": 4, "columns": 3,
                              "more_columns": 0}
    sent = json.dumps(report) + "\n".join(sf.heading_ticket(report, "column", "i-Ready"))
    for kept_out in ("Reed", "Jordan", "Maya", "9001", "Ratio Tables", "Lake School", "12/08/2026", "Park", "period 3"):
        assert kept_out not in sent, kept_out                              # nothing under the heading row, nor the file's name


def test_headings_that_may_be_names_are_hidden():
    # A file turned on its side: the students are the headings.
    sideways = _csv("""
Name,Jordan Reed,Flint Maya,Zed Quill,old@school.org,Quiz 2 Score
Quiz 1,85,90,70,60,50
Quiz 2,75,80,60,55,45
""")
    table, = sf.heading_report(sideways, "x.csv", ROSTER)["tables"]
    assert [h["text"] for h in table["headings"]] == ["Name", "(name)", "(name)", "(words)", "(email)", "Quiz 2 Score"]
    # A student who left the class is still a name.
    left = [{"student_id": "s9", "display_name": "Zed Quill", "active": False}]
    table, = sf.heading_report(sideways, "x.csv", ROSTER + left)["tables"]
    assert table["headings"][3]["text"] == "(name)"

    # No heading row Lulia can find (a column for each student): only words Lulia already knows are shown.
    grid = _csv("""
Skill,Zed Quill,Mark Lane,SmartScore
Add fractions,85,90,100
Subtract fractions,75,80,90
""")
    report = sf.heading_report(grid, "IXL Score Grid.csv", ROSTER)
    table, = report["tables"]
    assert not table["sure"] and "problem" in report["read"]
    assert [h["text"] for h in table["headings"]] == ["Skill", "(words)", "(words)", "SmartScore"]

    assert sf._safe_heading("2026-12-08", [], False) == "(date)" and sf._safe_heading("204511", [], False) == "(number)"
    assert sf._safe_heading("Mark", [], False) == "(words)"                # a score word that is also a name
    names = [frozenset({"jordan", "reed"})]
    assert sf._safe_heading("Jordan Reed's score", names, False) == "(name)"
    assert sf.safe_site("i-Ready", ROSTER) == "i-Ready" and sf.safe_site("Jordan Reed's site", ROSTER) is None
    with pytest.raises(FileProblem):
        sf.heading_report(_csv("only one cell"), "x.csv", ROSTER)


def test_the_note_says_what_lulia_made_of_the_file():
    subject, message = sf.heading_ticket(sf.heading_report(DIAGNOSTIC, "x.csv", ROSTER), "refused", None)
    assert subject == "File layout: a report file (CSV, 22 headings)"
    assert "What the teacher said: It would not read the file" in message
    assert "Lulia refused it: This is an i-Ready Diagnostic file." in message
    assert "11. Overall Scale Score" in message and "484" not in message and "Reed" not in message
    subject, message = sf.heading_ticket(sf.heading_report(LESSONS, "x.csv", ROSTER), None, "i-Ready")
    assert subject == "File layout: i-Ready (CSV, 19 headings)" and "17. Score   <- scores" in message
    assert "Lulia read it as: iready layout, 4 students (4 paired), 3 columns offered" in message


# ---------------------------------------------------------------------------
# The routes, on the stack
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def book():
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class, _register
    try:
        a, b = _register("readya"), _register("readyb")
    except httpx.HTTPError:
        pytest.skip("the API is not running")
    cid = _new_class(a)
    ids = _roster(a, cid, [(1, "Jordan Reed"), (2, "Maya Flint"), (3, "Avery Stone"), (4, "Noah Low"), (5, "Ella Park")])
    return a, b, cid, ids


def _read(t, cid, content=LESSONS, name="lessons.csv"):
    return httpx.post(f"{_base()}/classes/{cid}/score-file/read", headers=_headers(t), timeout=20,
                      files={"file": (name, content)})


def _body(reading, goal=None, **extra):
    paired = {p["key"]: p["student_id"] for p in reading["people"] if p["student_id"]}
    columns = []
    for c in reading["columns"]:
        week = c["part"] == "week"
        columns.append({"heading": c["heading"], "title": f"i-Ready {c['title']}", "category": "classwork",
                        "points_possible": c["worth"] if week else 100, "out_of": (goal or c["out_of"]) if week else 100,
                        "cap": bool(c.get("cap")), "due_date": c["date"], "column_key": c.get("match"),
                        "cells": [{"student_id": paired[k], "raw": v} for k, v in c["values"].items() if k in paired]})
    return {"site": reading["site"], "mark_missing": False, "columns": columns, **extra}


def test_an_iready_file_is_imported_by_the_week_and_the_class_keeps_its_goal(book):
    a, _, cid, ids = book
    r = _read(a, cid)
    assert r.status_code == 200, r.text
    reading = r.json()
    assert reading["layout"] == "iready" and reading["site"] == "i-Ready" and reading["iready"]["goal"] == 2

    r = httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=_body(reading, goal=3), timeout=20)
    assert r.status_code == 200, r.text
    made = {c["title"]: c for c in r.json()["columns"]}
    week = made["i-Ready Math lessons passed, week of Dec 14"]
    grid = httpx.get(f"{_base()}/classes/{cid}?term_id=all", headers=_headers(a), timeout=20).json()
    col = next(c for c in grid["columns"] if c["key"] == week["key"])
    assert col["possible"] == 10 and col["source"]["cap"] is True and col["source"]["out_of"] == 3.0
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert cells[ids[2]]["earned"] == 10                                   # 3 passed against a goal of 3
    assert cells[ids[1]]["earned"] == 3.3 and cells[ids[1]]["file"]["cap"] is True      # 1 of 3
    assert cells[ids[4]]["earned"] == 0                                    # finished one, passed none
    assert cells[ids[5]]["state"] == "empty"                               # not in the file at all
    lesson = next(c for c in grid["columns"] if c["key"] == made["i-Ready Ratio Tables"]["key"])
    assert "cap" not in lesson["source"]
    assert {s["student_id"]: s["cells"][lesson["key"]].get("earned") for s in grid["students"]}[ids[1]] == 90

    # The same file read again finds its columns and starts from the goal the class used.
    again = _read(a, cid).json()
    assert again["iready"]["goal"] == 3
    assert all(c["match"] and (c["out_of"] == 3.0 if c["part"] == "week" else True) for c in again["columns"])


def test_a_diagnostic_file_is_refused_on_the_route(book):
    a, _, cid, _ = book
    r = _read(a, cid, DIAGNOSTIC, "iready_diagnostic_results.csv")
    assert r.status_code == 422 and r.json()["detail"] == sf.IREADY_DIAGNOSTIC


def test_headings_are_shown_first_and_filed_only_when_sent(book):
    a, b, cid, _ = book
    url = f"{_base()}/classes/{cid}/score-file/headings"
    shown = httpx.post(url, headers=_headers(a), timeout=20, files={"file": ("d.csv", DIAGNOSTIC)})
    assert shown.status_code == 200, shown.text
    body = shown.json()
    assert body["sent"] is False and body["read"] == {"problem": sf.IREADY_DIAGNOSTIC}
    assert body["tables"][0]["headings"][10] == {"text": "Overall Scale Score", "role": None}
    assert "Reed" not in shown.text and "484" not in shown.text

    mine = lambda: [t for t in httpx.get(f"{_base().replace('/gradebook', '')}/support/tickets/mine",          # noqa: E731
                                         headers=_headers(a), timeout=20).json().get("tickets", [])
                    if t.get("category") == "file_layout"]
    assert mine() == []                                                    # looking stored nothing
    sent = httpx.post(url, headers=_headers(a), timeout=20, files={"file": ("d.csv", DIAGNOSTIC)},
                      data={"send": "true", "wrong": "refused", "site": "i-Ready"})
    assert sent.status_code == 200 and sent.json()["sent"] is True
    filed, = mine()
    assert filed["subject"] == "File layout: i-Ready (CSV, 22 headings)" and filed["priority"] == "low"
    assert "11. Overall Scale Score" in filed["message"] and "Reed" not in filed["message"]

    # Another teacher cannot use this class, and a file with nothing in it sends nothing.
    assert httpx.post(url, headers=_headers(b), timeout=20, files={"file": ("d.csv", DIAGNOSTIC)}).status_code == 403
    assert httpx.post(url, headers=_headers(a), timeout=20, files={"file": ("e.csv", b"x")},
                      data={"send": "true"}).status_code == 422
    assert len(mine()) == 1
