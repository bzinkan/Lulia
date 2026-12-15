"""Scores from any site's report file into the gradebook (Phase 139).

Made-up students and made-up report files shaped like the ones sites give teachers. The pure tests need nothing; the
API tests run against the stack:
docker compose exec api pytest tests/test_score_file.py -v
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime

import httpx
import pytest

from src.lms_agents.tools import score_file as sf
from src.lms_agents.tools.school_gradebook import FileProblem

ROSTER = [{"student_id": "s1", "class_number": 1, "display_name": "Jordan Reed"},
          {"student_id": "s2", "class_number": 2, "display_name": "Maya Flint"},
          {"student_id": "s3", "class_number": 3, "display_name": "Avery Stone"},
          {"student_id": "s4", "class_number": 4, "display_name": "Noah Low"}]


def _csv(text: str) -> bytes:
    return text.strip().replace("\n", "\r\n").encode("utf-8")


def _xlsx(sheets: dict, percent_cols=()) -> bytes:
    from openpyxl import Workbook
    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
        for col in percent_cols:
            for cell in sheet[col][1:]:
                cell.number_format = "0%"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _by_name(reading: dict) -> dict:
    return {p["name"]: p for p in reading["people"]}


# ---------------------------------------------------------------------------
# A score, written any of the usual ways
# ---------------------------------------------------------------------------
def test_percents_fractions_and_points_are_all_scores():
    assert sf.share("85%", None) == 0.85
    assert sf.share("8/10", None) == 0.8
    assert sf.share("8 / 10", 100) == 0.8                 # a fraction says what it is out of itself
    assert sf.share("8 out of 10", None) == 0.8
    assert sf.share("17", 20) == 0.85
    assert sf.share("17 pts", 20) == 0.85
    assert sf.share("0.85", 1) == 0.85
    assert sf.share("17", None) is None                   # plain points need what they are out of
    for words in ("", "Not started", "-", "N/A", "B+", "12:30", "0/0"):
        assert sf.share(words, 100) is None


def test_points_are_the_share_of_what_the_column_is_worth_to_a_tenth():
    assert sf.points_for("85%", None, 10) == 8.5
    assert sf.points_for("72.5%", None, 10) == 7.3        # 7.25 rounds up, the way a teacher rounds
    assert sf.points_for("17", 20, 20) == 17
    assert sf.points_for("9/10", None, 100) == 90
    assert sf.points_for("110%", None, 10) == 11          # extra credit is kept
    assert sf.points_for("Absent", 100, 10) is None


def test_what_a_column_is_out_of():
    assert sf.profile("Score (out of 20)", ["17", "12", "20"])["out_of"] == 20
    assert sf.profile("Quiz /25", ["17", "12"])["out_of"] == 25
    assert sf.profile("Percent correct", ["85", "70"])["out_of"] == 100
    assert sf.profile("Accuracy", ["85", "70"])["out_of"] == 100
    accuracy = sf.profile("Accuracy", ["0.85", "0.7"])
    assert accuracy["out_of"] == 1 and accuracy["sure"]                    # a share, not 0.85 out of 100
    share = sf.profile("Result", ["0.85", "0.7", "1"])
    assert share["out_of"] == 1 and share["sure"]
    plain = sf.profile("Points", ["7", "8", "10"])
    assert plain["out_of"] == 100 and not plain["sure"]   # the teacher is asked
    assert sf.profile("Lesson 3 of 5", ["80", "90"])["out_of"] == 100 and not sf.profile("Lesson 3 of 5", ["80"])["sure"]


def test_columns_that_are_never_scores():
    assert sf.profile("Student ID", ["204511", "204512", "204513"]) is None
    assert sf.profile("Grade", ["5", "5", "5"]) is None                    # the grade level
    assert sf.profile("Time spent (min)", ["12", "30"]) is None
    assert sf.profile("Date completed", ["11/28/2026", "11/29/2026"]) is None
    assert sf.profile("Teacher", ["Ms. Lane", "Ms. Lane"]) is None
    assert sf.profile("Comments", ["Good work", "Try again", "5"]) is None  # mostly words
    assert sf.profile("Grade", ["85%", "70%"])["out_of"] == 100            # a grade that is a score


# ---------------------------------------------------------------------------
# Reading whole files
# ---------------------------------------------------------------------------
def test_a_google_form_quiz_reads_its_score_and_skips_who_and_when():
    file = _csv("""
Timestamp,Email Address,Score,Name,What is 3/4 of 12?
11/28/2026 9:01:00,jr@school.example,8 / 10,Jordan Reed,9
11/28/2026 9:03:00,mf@school.example,10 / 10,Maya Flint,9
11/28/2026 9:04:00,as@school.example,6 / 10,Avery Stone,8
""")
    reading = sf.read_scores(file, "Fractions quiz (Responses) - Form Responses 1.csv", ROSTER)
    assert reading["layout"] == "wide" and reading["site"] == "Google Forms"
    score = next(c for c in reading["columns"] if c["heading"] == "Score")
    assert score["kind"] == "fraction" and score["out_of"] == 10 and score["default"]
    assert score["title"] == "Fractions quiz (Responses) Form Responses 1"
    people = _by_name(reading)
    assert people["Maya Flint"]["student_id"] == "s2" and people["Maya Flint"]["how"] == "same"
    assert score["values"][people["Avery Stone"]["key"]] == "6 / 10"
    assert all(c["heading"] not in ("Timestamp", "Email Address") for c in reading["columns"])


def test_one_row_a_try_becomes_one_column_a_lesson_with_the_best_try():
    file = _csv("""
Student Name,Student ID,Student Grade,Lesson,Score,Completion Date
"Reed, Jordan",1001,5,Lesson 4 Quiz: Fractions,60%,11/20/2026
"Reed, Jordan",1001,5,Lesson 4 Quiz: Fractions,90%,11/21/2026
"Flint, Maya",1002,5,Lesson 4 Quiz: Fractions,75%,11/20/2026
"Reed, Jordan",1001,5,Lesson 5 Quiz: Decimals,Not started,
"Flint, Maya",1002,5,Lesson 5 Quiz: Decimals,100%,11/24/2026
""")
    reading = sf.read_scores(file, "iReady_lesson_quizzes.csv", ROSTER)
    assert reading["layout"] == "long" and reading["site"] == "i-Ready"
    assert [c["heading"] for c in reading["columns"]] == ["Lesson 4 Quiz: Fractions", "Lesson 5 Quiz: Decimals"]
    assert [s["heading"] for s in reading["score_columns"]] == ["Score"]           # the grade level is not a score
    people = _by_name(reading)
    jordan, maya = people["Reed, Jordan"], people["Flint, Maya"]
    assert jordan["student_id"] == "s1" and maya["student_id"] == "s2"
    four, five = reading["columns"]
    assert four["values"][jordan["key"]] == "90%" and four["tries"] == {jordan["key"]: 2}
    assert four["date"] == "2026-11-21" and five["date"] == "2026-11-24"
    assert five["values"][jordan["key"]] == "Not started"   # shown to the teacher; it earns nothing


def test_a_quiz_game_workbook_is_read_from_the_sheet_with_the_scores():
    file = _xlsx({
        "Overview": [["Kahoot! summary"], ["Played on", "Nov 28, 2026"], ["Players", 3]],
        "Final Scores": [["Rank", "Player", "Total Score (points)", "Correct Answers", "Incorrect Answers"],
                         [1, "Maya Flint", 9200, 9, 1], [2, "Jordan Reed", 8100, 8, 2], [3, "Avery", 4000, 4, 6]],
    })
    reading = sf.read_scores(file, "Fractions kahoot results.xlsx", ROSTER)
    assert reading["sheet"] == "Final Scores" and reading["site"] == "Kahoot!"
    headings = [c["heading"] for c in reading["columns"]]
    assert "Rank" not in headings and "Correct Answers" in headings
    people = _by_name(reading)
    assert people["Avery"]["student_id"] is None                           # a first name alone is never guessed


def test_an_excel_percent_cell_reads_as_a_percent():
    file = _xlsx({"Scores": [["Student", "Unit test"], ["Jordan Reed", 0.85], ["Maya Flint", 0.9]]}, percent_cols=("B",))
    reading = sf.read_scores(file, "unit test.xlsx", ROSTER)
    column = reading["columns"][0]
    assert column["kind"] == "percent" and column["values"] == {"p1": "85%", "p2": "90%"}


def test_titles_above_the_table_totals_under_it_and_last_first_names():
    file = _csv("""
Class Progress Report
Teacher,Ms. Lane
Report name,Week of Nov 24

Last Name,First Name,Mastery %,Questions answered
Low,Noah,80,40
Stone,Avery,95,61
Class Average,,87.5,50.5
Generated by Example Practice
""")
    reading = sf.read_scores(file, "progress.csv", ROSTER)
    assert reading["header_row"] == 5
    names = [p["name"] for p in reading["people"]]
    assert names == ["Low, Noah", "Stone, Avery"]                          # "Low" is a student, not a summary
    assert [p["student_id"] for p in reading["people"]] == ["s4", "s3"]
    mastery = next(c for c in reading["columns"] if c["heading"] == "Mastery %")
    assert mastery["out_of"] == 100 and mastery["default"]
    questions = next(c for c in reading["columns"] if c["heading"] == "Questions answered")
    assert not questions["default"]                                       # a count is offered, not ticked


def test_names_are_paired_only_where_code_can_tell():
    roster = ROSTER + [{"student_id": "s5", "class_number": 5, "display_name": "Maya Fields"}]
    file = _csv("""
Name,Score
Jordan A. Reed,90%
Maya F.,80%
Noah Low,70%
Someone Else,60%
""")
    people = _by_name(sf.read_scores(file, "x.csv", roster))
    assert (people["Jordan A. Reed"]["student_id"], people["Jordan A. Reed"]["how"]) == ("s1", "close")
    assert people["Maya F."]["student_id"] is None                         # Maya Flint or Maya Fields: the teacher says
    assert people["Someone Else"]["student_id"] is None


def test_files_lulia_cannot_read_say_why():
    grid = _csv("""
Skill,Jordan Reed,Maya Flint
5-A.1 Place value,85,100
5-A.2 Expanded form,60,92
""")
    with pytest.raises(FileProblem, match="Add from IXL"):
        sf.read_scores(grid, "IXL Score Grid.csv", ROSTER)
    with pytest.raises(FileProblem, match="names"):
        sf.read_scores(_csv("Score,Date\n85,11/28/2026"), "x.csv", ROSTER)
    with pytest.raises(FileProblem, match="no column of scores"):
        sf.read_scores(_csv("Name,Comment\nJordan Reed,Great\nMaya Flint,Good"), "x.csv", ROSTER)
    with pytest.raises(FileProblem, match="PDF"):
        sf.read_scores(b"%PDF-1.7 ...", "report.pdf", ROSTER)
    with pytest.raises(FileProblem, match="empty"):
        sf.read_scores(b"", "x.csv", ROSTER)
    with pytest.raises(FileProblem, match=".xls"):
        sf.read_scores(b"\xd0\xcf\x11\xe0old", "scores.xls", ROSTER)


def _optionc_export_rows():
    return [
        ["Gradebook"], [datetime(2026, 12, 15)], [], ["Math"], [], ["All Assignments"],
        [None, "C*", "Exit ticket", "Practice", "Exit ticket", "Unscored"],
        ["Included in C *?", None, "Yes", "Yes", "Yes", "Yes"],
        ["Category:", None, "Classwork", "Homework", "Classwork", "Classwork"],
        ["Due Date:", None, datetime(2026, 12, 9), datetime(2026, 12, 8), datetime(2026, 12, 7), datetime(2026, 12, 6)],
        ["Total Points:", None, 5, 10, 17, 10],
        ["Average:", None, 2.5, 8.25, 14, None],
        ["Reed, Jordan", "81.25 [C]", "5 100.00%", "7 70.00%", "14 82.35%", "X"],
        ["Flint, Maya", "0.00 [F]", "0 0.00%", "E", "H", None],
        ["Stone, Avery", None, "M", "C", "I", "X"],
        ["Low, Noah A.", "95.00 [A]", None, "9.5  95.00%", "X", None],
    ]


def test_optionc_excel_export_reads_the_assignment_grid_without_a_student_heading():
    file = _xlsx({"Gradebook": _optionc_export_rows()})
    report = sf.read_scores(file, "Gradebook (1).xlsx", ROSTER)
    assert report["site"] == "OptionC" and report["optionc_export"]
    assert report["sheet"] == "Gradebook" and report["header_row"] == 7
    assert [(p["name"], p["student_id"]) for p in report["people"]] == [
        ("Reed, Jordan", "s1"), ("Flint, Maya", "s2"), ("Stone, Avery", "s3"), ("Low, Noah A.", None),
    ]
    assert [(c["title"], c["date"], c["worth"], c["out_of"]) for c in report["columns"]] == [
        ("Exit ticket", "2026-12-09", 5, 5), ("Practice", "2026-12-08", 10, 10), ("Exit ticket", "2026-12-07", 17, 17),
    ]
    assert all(c["default"] and c["sure"] and c["heading"] == f"[{c['date']}] {c['title']}" for c in report["columns"])
    assert [c["category"] for c in report["columns"]] == ["classwork", "homework", "classwork"]
    assert [c["values"] for c in report["columns"]] == [
        {"p1": "5", "p2": "0"}, {"p1": "7", "p4": "9.5"}, {"p1": "14"},
    ]


def test_optionc_export_also_reads_csv_with_text_dates():
    rows = _optionc_export_rows()
    rows[9][2:] = [day.strftime("%m/%d/%Y") for day in rows[9][2:]]
    file = io.StringIO()
    csv.writer(file).writerows(rows)
    report = sf.read_scores(file.getvalue().encode(), "scores.csv", ROSTER)
    assert report["site"] == "OptionC" and report["columns"][0]["date"] == "2026-12-09"
    assert report["columns"][0]["values"] == {"p1": "5", "p2": "0"}


@pytest.mark.parametrize(("row", "col", "value"), [
    (13, 0, "Jordan Reed"),             # duplicate student, reversed order
    (9, 4, datetime(2026, 12, 9)),     # same assignment title and date
    (10, 2, 0),                        # unusable total points
    (12, 3, "7 80.00%"),               # points disagree with the percentage
])
def test_optionc_export_rejects_ambiguous_or_inconsistent_data(row, col, value):
    rows = _optionc_export_rows()
    rows[row][col] = value
    with pytest.raises(FileProblem, match="OptionC"):
        sf.read_scores(_xlsx({"Gradebook": rows}), "Gradebook.xlsx", ROSTER)


def test_gradebook_filename_alone_does_not_trigger_optionc_import():
    file = _xlsx({"Scores": [["Student", "Quiz"], ["Jordan Reed", "8/10"]]})
    report = sf.read_scores(file, "Gradebook (1).xlsx", ROSTER)
    assert report["site"] is None and not report.get("optionc_export")
    assert report["columns"][0]["values"] == {"p1": "8/10"}


def test_optionc_bookmark_uses_assignment_dates_and_points():
    data = io.StringIO()
    csv.writer(data).writerows([
        ["Student Name", json.dumps(["Test Date", 20, "2026-11-13", "test"]),
         json.dumps(["Decimals (out of 10) [2026-11-13]", None, None])],
        ["Rivera Mia", "75%", "0.5"],
        ["Chen Sam", "14", "1"],
    ])
    report = sf.read_scores(data.getvalue().encode(), "OptionC bookmark grades.csv", [])
    assert report["site"] == "OptionC"
    test, decimals = report["columns"]
    assert (test["title"], test["date"], test["worth"], test["out_of"]) == ("Test Date", "2026-11-13", 20, 20)
    assert test["category"] == "test"
    assert decimals["title"] == "Decimals (out of 10) [2026-11-13]"
    assert decimals["date"] is None and decimals["out_of"] is None and not decimals["sure"]
    assert decimals["values"] == {"p1": "0.5", "p2": "1"}
    assert all(column["default"] for column in report["columns"])
    earlier = [{"key": "c:decimals", "site": "OptionC", "heading": decimals["heading"]},
               {"key": "c:test", "site": "OptionC", "heading": "[2026-11-13] Test Date"}]
    assert sf.matches(earlier, report["site"], report["columns"], optionc_bookmark=True) == {test["id"]: "c:test"}


def test_optionc_close_names_and_unknown_percent_weight_need_review():
    data = io.StringIO()
    csv.writer(data).writerows([
        ["Student Name", json.dumps(["Fractions", None, None])],
        ["Mia A Rivera", "75%"], ["Chen, Sam", "90%"],
    ])
    roster = [{"student_id": "s1", "display_name": "Mia B Rivera"}, {"student_id": "s2", "display_name": "Sam Chen"}]
    report = sf.read_scores(data.getvalue().encode(), sf.OPTIONC_BOOKMARK, roster)
    assert [(p["student_id"], p["how"]) for p in report["people"]] == [(None, None), ("s2", "same")]
    column = report["columns"][0]
    assert column["out_of"] == 100 and column["worth"] is None


def test_the_site_is_known_from_the_file_name():
    assert sf.site_from("iReady_Lesson_Quiz.csv") == "i-Ready"
    assert sf.site_from("quizlet-export.xlsx") == "Quizlet"
    assert sf.site_from("Khan Academy assignments.csv") == "Khan Academy"
    assert sf.site_from("Form Responses 1.csv") == "Google Forms"
    assert sf.site_from("scores.csv") is None


def test_a_heading_like_score_takes_the_file_name():
    assert sf.title_for("Lesson 4 Quiz", "x.csv") == "Lesson 4 Quiz"
    assert sf.title_for("Score", "Unit_3_test_export_2026-11-28.csv") == "Unit 3 test"
    assert sf.title_for("Score", "") == "Score"


def test_an_earlier_import_of_the_same_heading_from_the_same_site_is_filled_again():
    earlier = [{"key": "c:1", "heading": "Lesson 4 Quiz", "site": "i-Ready"},
               {"key": "c:2", "heading": "Lesson 4 Quiz", "site": "Zearn"}]
    columns = [{"id": "a1", "heading": "Lesson 4  quiz"}, {"id": "a2", "heading": "Lesson 5 Quiz"}]
    assert sf.matches(earlier, "i-Ready", columns) == {"a1": "c:1"}


# ---------------------------------------------------------------------------
# The routes, on the stack
# ---------------------------------------------------------------------------
API_FILE = _csv("""
Student Name,Lesson,Score
Jordan Reed,Lesson 4 Quiz,60%
Jordan Reed,Lesson 4 Quiz,90%
Maya Flint,Lesson 4 Quiz,75%
Avery Stone,Lesson 4 Quiz,Not started
Noah Vale,Lesson 5 Quiz,100%
Avery Stone,Lesson 5 Quiz,40%
""")


@pytest.fixture(scope="module")
def book():
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class, _register
    try:
        a, b = _register("filea"), _register("fileb")
    except httpx.HTTPError:
        pytest.skip("the API is not running")
    cid = _new_class(a)
    ids = _roster(a, cid, [(1, "Jordan Reed"), (2, "Maya Flint"), (3, "Avery Stone"), (4, "Noah Vale"), (5, "Ella Park")])
    return a, b, cid, ids


def _base():
    from tests.test_scan_batches import API
    return f"{API}/api/v1/gradebook"


def _headers(t):
    from tests.test_scan_batches import _auth
    return _auth(t)


def _read(t, cid, content=API_FILE, name="iready.csv"):
    return httpx.post(f"{_base()}/classes/{cid}/score-file/read", headers=_headers(t), timeout=20,
                      files={"file": (name, content)})


def _import_body(reading, **extra):
    paired = {p["key"]: p["student_id"] for p in reading["people"] if p["student_id"]}
    columns = []
    for c in reading["columns"]:
        columns.append({"heading": c["heading"], "title": f"i-Ready {c['title']}", "category": "quiz",
                        "points_possible": 10, "out_of": c["out_of"], "column_key": c.get("match"),
                        "cells": [{"student_id": paired[k], "raw": v} for k, v in c["values"].items() if k in paired]})
    return {"site": reading["site"], "mark_missing": False, "columns": columns, **extra}


def test_a_file_is_read_then_imported_and_a_typed_score_stays(book):
    a, _, cid, ids = book
    r = _read(a, cid)
    assert r.status_code == 200, r.text
    reading = r.json()
    assert reading["layout"] == "long" and reading["site"] == "i-Ready"
    assert {p["name"]: p["student_id"] for p in reading["people"]} == \
        {"Jordan Reed": ids[1], "Maya Flint": ids[2], "Avery Stone": ids[3], "Noah Vale": ids[4]}
    assert all(c["match"] is None for c in reading["columns"])
    assert {s["name"] for s in reading["roster"]} >= {"Ella Park"}

    r = httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=_import_body(reading), timeout=20)
    assert r.status_code == 200, r.text
    made = {c["title"]: c for c in r.json()["columns"]}
    four, five = made["i-Ready Lesson 4 Quiz"], made["i-Ready Lesson 5 Quiz"]
    assert four["new"] and (four["filled"], four["missing"], four["not_scores"]) == (2, 0, 1)
    assert (five["filled"], five["missing"]) == (2, 0)

    grid = httpx.get(f"{_base()}/classes/{cid}?term_id=all", headers=_headers(a), timeout=20).json()
    col = next(c for c in grid["columns"] if c["key"] == four["key"])
    assert col["possible"] == 10 and col["category"] == "quiz"
    assert col["source"] == {"provider": "file", "site": "i-Ready", "heading": "Lesson 4 Quiz", "out_of": 100.0,
                             "read": col["source"]["read"]}
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert cells[ids[1]]["earned"] == 9 and cells[ids[1]]["file"]["raw"] == "90%"   # the best of two tries
    assert cells[ids[2]]["earned"] == 7.5
    assert cells[ids[3]]["state"] == "empty"                               # "Not started": nothing said
    assert cells[ids[5]]["state"] == "empty"

    # The teacher types over one cell; the same file read again fills the same columns and leaves theirs alone.
    typed = httpx.put(f"{_base()}/classes/{cid}/marks", headers=_headers(a), timeout=15,
                      json={"column": four["key"], "student_id": ids[2], "status": "score", "points": 10})
    assert typed.status_code == 200
    again = _read(a, cid).json()
    assert {c["heading"]: c["match"] for c in again["columns"]} == \
        {"Lesson 4 Quiz": four["key"], "Lesson 5 Quiz": five["key"]}
    body = _import_body(again, mark_missing=True)
    r = httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=body, timeout=20)
    assert r.status_code == 200, r.text
    redo = {c["key"]: c for c in r.json()["columns"]}
    assert not redo[four["key"]]["new"] and redo[four["key"]]["kept"] == 1
    assert redo[four["key"]]["missing"] == 3                               # Avery, Noah and Ella have no score in it
    grid = httpx.get(f"{_base()}/classes/{cid}?term_id=all", headers=_headers(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"][four["key"]] for s in grid["students"]}
    assert cells[ids[2]]["earned"] == 10 and "file" not in cells[ids[2]]
    assert cells[ids[3]]["state"] == "missing" and cells[ids[3]]["file"]["raw"] == "Not started"
    assert len([c for c in grid["columns"] if (c.get("source") or {}).get("provider") == "file"]) == 2


def test_an_import_can_fill_a_column_the_teacher_added(book):
    a, _, cid, ids = book
    added = httpx.post(f"{_base()}/classes/{cid}/columns", headers=_headers(a), timeout=15,
                       json={"title": "Lab: density", "category": "classwork", "points_possible": 20})
    key = added.json()["key"]
    file = _csv("Name,Lab score (out of 25)\nJordan Reed,20\nMaya Flint,25")
    reading = _read(a, cid, file, "lab.csv").json()
    assert any(f["key"] == key and not f["imported"] for f in reading["fillable"])
    column = reading["columns"][0]
    assert column["out_of"] == 25 and column["sure"]
    body = _import_body(reading)
    body["columns"][0]["column_key"] = key
    body["columns"][0]["points_possible"] = 20
    r = httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=body, timeout=20)
    assert r.status_code == 200, r.text
    grid = httpx.get(f"{_base()}/classes/{cid}?term_id=all", headers=_headers(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"][key] for s in grid["students"]}
    assert cells[ids[1]]["earned"] == 16 and cells[ids[2]]["earned"] == 20


def test_optionc_upload_previews_existing_destinations_for_the_class_teacher(book):
    a, b, cid, ids = book
    file = _xlsx({"Gradebook": _optionc_export_rows()})
    assert _read(b, cid, file, "Gradebook (1).xlsx").status_code == 403
    added = httpx.post(f"{_base()}/classes/{cid}/columns", headers=_headers(a), timeout=15,
                       json={"title": "Practice", "category": "homework", "points_possible": 10})
    assert added.status_code == 200, added.text
    result = _read(a, cid, file, "Gradebook (1).xlsx")
    assert result.status_code == 200, result.text
    preview = result.json()
    assert preview["site"] == "OptionC" and preview["people"][0]["student_id"] == ids[1]
    assert all(c["match"] is None for c in preview["columns"])
    choice = next(c for c in preview["fillable"] if c["key"] == added.json()["key"])
    assert choice["marks"] == {} and choice["review_token"]

    body = _import_body(preview)
    for incoming, column in zip(body["columns"], preview["columns"], strict=True):
        incoming.update(title=column["title"], points_possible=column["worth"],
                        due_date=column["date"], category=column["category"])
    url = f"{_base()}/classes/{cid}"
    result = httpx.put(url + "/score-file", headers=_headers(a), json=body, timeout=20)
    assert result.status_code == 200, result.text
    keys = [column["key"] for column in result.json()["columns"]]
    grid = httpx.get(url + "?term_id=all", headers=_headers(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"] for s in grid["students"]}
    assert [cells[ids[1]][key]["earned"] for key in keys] == [5, 7, 14]
    assert cells[ids[2]][keys[0]]["earned"] == 0
    assert all(cells[ids[2]][key]["state"] == "empty" for key in keys[1:])
    assert all(cells[ids[3]][key]["state"] == "empty" for key in keys)
    again = _read(a, cid, file, "Gradebook.xlsx").json()
    assert [column["match"] for column in again["columns"]] == keys


def test_reader_review_and_save_keep_existing_marks_and_do_not_mark_missing(book):
    a, b, cid, ids = book
    scores = _csv("Student Name,Score\nJordan Reed,0/10\nMaya Flint,9/10\nAvery Stone,Excused\nNoah Vale,")
    url = f"{_base()}/classes/{cid}"
    report = {"file": ("Score table.csv", scores, "text/csv")}
    metadata = {"source": "reader-table", "assignment_title": "Fractions check"}
    args = {"files": report, "data": metadata, "timeout": 20}
    assert httpx.post(url + "/score-file/read", headers=_headers(b), **args).status_code == 403
    added = httpx.post(url + "/columns", headers=_headers(a), timeout=15,
                       json={"title": "Fractions check", "category": "quiz", "points_possible": 10})
    assert added.status_code == 200, added.text
    key = added.json()["key"]
    typed = httpx.put(url + "/marks", headers=_headers(a), timeout=15,
                      json={"column": key, "student_id": ids[2], "status": "score", "points": 7})
    assert typed.status_code == 200
    result = httpx.post(url + "/score-file/read", headers=_headers(a), **args)
    assert result.status_code == 200, result.text
    reading = result.json()
    assert reading["reader_table"] and reading["columns"][0]["match"] is None
    grid = httpx.get(url + "?term_id=all", headers=_headers(a), timeout=20).json()
    assert all(student["cells"][key]["state"] == "empty" for student in grid["students"] if student["student_id"] != ids[2])
    body = _import_body(reading, source="reader-table", mark_missing=True)
    body["columns"][0]["column_key"] = key
    body["columns"][0]["review_token"] = next(c["review_token"] for c in reading["fillable"] if c["key"] == key)
    saved = httpx.put(url + "/score-file", headers=_headers(a), json=body, timeout=20)
    assert saved.status_code == 200, saved.text
    summary = saved.json()["columns"][0]
    assert not summary["new"] and (summary["filled"], summary["missing"], summary["kept"]) == (1, 0, 1)
    grid = httpx.get(url + "?term_id=all", headers=_headers(a), timeout=20).json()
    cells = {student["student_id"]: student["cells"][key] for student in grid["students"]}
    assert cells[ids[1]]["earned"] == 0 and cells[ids[2]]["earned"] == 7
    assert cells[ids[3]]["state"] == cells[ids[4]]["state"] == "empty"
    again = httpx.post(url + "/score-file/read", headers=_headers(a), **args).json()
    assert again["columns"][0]["match"] is None
    assert any(column["key"] == key and column.get("due_date") for column in again["fillable"])

    from uuid import uuid4
    new_id = str(uuid4())
    body["columns"][0]["column_key"] = None
    body["reader_import_id"] = new_id
    first = httpx.put(url + "/score-file", headers=_headers(a), json=body, timeout=20)
    retry = httpx.put(url + "/score-file", headers=_headers(a), json=body, timeout=20)
    assert first.status_code == retry.status_code == 200
    assert first.json()["columns"][0]["key"] == retry.json()["columns"][0]["key"] == f"c:{new_id}"
    grid = httpx.get(url + "?term_id=all", headers=_headers(a), timeout=20).json()
    reader_columns = [column for column in grid["columns"] if (column.get("source") or {}).get("site") == sf.READER_TABLE_SITE]
    assert {column["key"] for column in reader_columns} == {key, f"c:{new_id}"}


def test_only_the_teacher_their_students_and_their_own_columns(book):
    a, b, cid, ids = book
    assert _read(b, cid).status_code == 403
    reading = _read(a, cid).json()
    assert httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(b), json=_import_body(reading),
                     timeout=15).status_code == 403
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class
    other = _new_class(b)
    stranger = _roster(b, other, [(1, "Ava Moss")])[1]
    body = _import_body(reading)
    body["columns"][0]["cells"][0]["student_id"] = stranger
    r = httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=body, timeout=15)
    assert r.status_code == 404 and "not in this class" in r.text
    body = _import_body(reading)
    body["columns"][0]["column_key"] = "s:" + "0" * 8 + "-0000-0000-0000-" + "0" * 12
    assert httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=body, timeout=15).status_code == 404
    body = _import_body(reading)
    body["columns"][0]["cells"].append(dict(body["columns"][0]["cells"][0]))
    assert httpx.put(f"{_base()}/classes/{cid}/score-file", headers=_headers(a), json=body, timeout=15).status_code == 422
    r = _read(a, cid, b"%PDF-1.7", "report.pdf")
    assert r.status_code == 422 and "PDF" in r.text

def test_reader_snapshot_rejects_change_after_preview(book):
    from src.lms_agents.routers import score_files as api
    from src.lms_agents.tools.db import get_connection
    from fastapi import HTTPException
    from fastapi import UploadFile
    import asyncio
    from uuid import UUID

    a, _, cid, ids = book
    url = f"{_base()}/classes/{cid}"
    key = httpx.post(url + "/columns", headers=_headers(a), timeout=15,
                     json={"title": "Readiness", "category": "quiz", "points_possible": 10}).json()["key"]
    conn = get_connection()
    try:
        f = UploadFile(io.BytesIO(b"Student Name,Score\nJordan Reed,2/10"), filename="score.csv")
        read = asyncio.run(api.read_score_file(UUID(cid), f, None, a["teacher_id"], conn,
                                               "reader-table", "Readiness", support_review=False))
        choice = next(c for c in read["fillable"] if c["key"] == key)
        assert choice["marks"] == {}
        conn.rollback()
        httpx.put(url + "/marks", headers=_headers(a), timeout=15,
                  json={"column": key, "student_id": ids[1], "status": "score", "points": 7}).raise_for_status()
        body = _import_body(read, source="reader-table")
        target = body["columns"][0]
        target["column_key"] = key
        with pytest.raises(HTTPException) as missing:
            api.import_scores(UUID(cid), api.ImportIn(**body), a["teacher_id"], conn)
        assert missing.value.status_code == 409
        target.update(column_key="c:bad-id", review_token=choice["review_token"])
        with pytest.raises(HTTPException) as bad_key:
            api.import_scores(UUID(cid), api.ImportIn(**body), a["teacher_id"], conn)
        assert bad_key.value.status_code == 404
        target.update(column_key=key, review_token=choice["review_token"])
        with pytest.raises(HTTPException) as changed:
            api.import_scores(UUID(cid), api.ImportIn(**body), a["teacher_id"], conn)
        assert changed.value.status_code == 409
    finally:
        conn.close()
