"""Grades into the school's own gradebook (Phase 101): the pasted list, the pairing, the column in the school's order,
the files, and who may use the routes.

Run: docker compose exec api pytest tests/test_school_gradebook.py -v
"""
from __future__ import annotations

import csv
import io

import httpx
import pytest

from src.lms_agents.tools import school_gradebook as sg

# Every name below is made up.
ROSTER = [
    {"student_id": "s1", "class_number": 1, "display_name": "Jordan Reed"},
    {"student_id": "s2", "class_number": 2, "display_name": "Maya Flint"},
    {"student_id": "s3", "class_number": 3, "display_name": "Avery S."},
    {"student_id": "s4", "class_number": 4, "display_name": "Hana Morita"},
    {"student_id": "s5", "class_number": 5, "display_name": "Emi Rose Dragond"},
    {"student_id": "s6", "class_number": 6, "display_name": None},
]


# ---------------------------------------------------------------------------
# 1. The pasted list
# ---------------------------------------------------------------------------
def test_a_copied_table_keeps_names_numbers_and_order():
    rows = sg.parse_school_list("Student\tStudent ID\tGrade\nReed, Jordan\t104233\t6\nFlint, Maya\t104240\t6\n\nClass Average\t87\n")
    assert rows == [{"position": 1, "name": "Reed, Jordan", "school_id": "104233"},
                    {"position": 2, "name": "Flint, Maya", "school_id": "104240"}]


def test_last_and_first_in_two_cells_and_numbers_beside_a_name():
    rows = sg.parse_school_list("Last Name\tFirst Name\tID\nReed\tJordan\t104233\nVale\tNoah\t104270\n")
    assert [(r["name"], r["school_id"]) for r in rows] == [("Reed, Jordan", "104233"), ("Vale, Noah", "104270")]
    rows = sg.parse_school_list("Jordan Reed (104233)\n104251 Avery Stone\nMaya Flint\n")
    assert [(r["name"], r["school_id"]) for r in rows] == [("Jordan Reed", "104233"), ("Avery Stone", "104251"), ("Maya Flint", None)]


def test_a_list_with_no_names_is_nothing():
    assert sg.parse_school_list("104233\n104240\n\n") == []
    assert sg.parse_school_list("Name\tScore\n") == []


# ---------------------------------------------------------------------------
# 2. Pairing, by code
# ---------------------------------------------------------------------------
def test_pairs_by_name_in_either_order_and_never_guesses():
    rows = sg.parse_school_list("Reed, Jordan\nFlint, Maya\nStone, Avery\nDragond, Émi Rose\nVale, Noah\n")
    paired = {r["name"]: (r["student_id"], r["how"]) for r in sg.pair(rows, ROSTER)}
    assert paired["Reed, Jordan"] == ("s1", "same")
    assert paired["Flint, Maya"] == ("s2", "same")
    assert paired["Stone, Avery"] == ("s3", "close")            # Lulia has "Avery S."
    assert paired["Dragond, Émi Rose"] == ("s5", "same")        # an accent does not stop a match
    assert paired["Vale, Noah"] == (None, None)                  # not on Lulia's list: left for the teacher


def test_two_possible_students_leave_the_row_for_the_teacher():
    roster = [{"student_id": "a", "display_name": "Maya F."}, {"student_id": "b", "display_name": "Maya Fields"}]
    paired = sg.pair(sg.parse_school_list("Flint, Maya\n"), roster)
    assert paired[0]["student_id"] is None


def test_what_the_teacher_saves_is_checked():
    rows = sg.clean_pairs([{"name": "Reed, Jordan", "school_id": "104233", "student_id": "s1"},
                           {"name": "Flint, Maya", "school_id": "x;drop", "student_id": "s1"},      # s1 twice
                           {"name": "  ", "student_id": "s2"},
                           {"name": "Vale, Noah", "student_id": "someone-else"}], {"s1", "s2"})
    assert rows == [{"position": 1, "name": "Reed, Jordan", "school_id": "104233", "student_id": "s1"},
                    {"position": 2, "name": "Flint, Maya", "school_id": None, "student_id": None},
                    {"position": 4, "name": "Vale, Noah", "school_id": None, "student_id": None}]


# ---------------------------------------------------------------------------
# 3. A column in the school's order
# ---------------------------------------------------------------------------
DATA = {"students": [
    {"student_id": "s1", "cells": {"s:q": {"state": "approved", "earned": 9.0}}},
    {"student_id": "s2", "cells": {"s:q": {"state": "typed", "earned": 7.5}}},
    {"student_id": "s3", "cells": {"s:q": {"state": "draft", "earned": 6.0}}},
    {"student_id": "s4", "cells": {"s:q": {"state": "excused"}}},
    {"student_id": "s5", "cells": {"s:q": {"state": "missing", "auto": True}}},
]}
LINKS = [  # the school lists the class in its own order, with a student Lulia does not have
    {"position": 1, "name": "Flint, Maya", "school_id": "104240", "student_id": "s2"},
    {"position": 2, "name": "Morita, Hana", "school_id": "104262", "student_id": "s4"},
    {"position": 3, "name": "Reed, Jordan", "school_id": "104233", "student_id": "s1"},
    {"position": 4, "name": "Stone, Avery", "school_id": "104251", "student_id": "s3"},
    {"position": 5, "name": "Vale, Noah", "school_id": "104270", "student_id": None},
    {"position": 6, "name": "Dragond, Emi", "school_id": "104280", "student_id": "s5"},
]


def test_only_approved_and_typed_scores_go_and_every_blank_says_why():
    rows = sg.column_rows(DATA, "s:q", LINKS)
    assert [r["value"] for r in rows] == ["7.5", "", "9", "", "", ""]
    assert [r["note"] for r in rows] == ["", "Excused", "", "Waiting for your approval", "Not paired with a Lulia student",
                                         "No paper scanned"]
    # The copy keeps a line for every row of the school's list, so a paste stays level with it.
    assert sg.copy_text(rows) == "7.5\n\n9\n\n\n"


def test_lulias_own_list_stands_in_by_last_name():
    roster = [{"student_id": "a", "class_number": 1, "name": "Maya Flint"}, {"student_id": "b", "class_number": 2, "name": "Jordan Reed"},
              {"student_id": "c", "class_number": 3, "name": "Avery Stone"}, {"student_id": "d", "class_number": 4, "name": "Noah Vale"},
              {"student_id": "e", "class_number": 5, "name": "ava gray"}, {"student_id": "f", "class_number": 6, "name": "Ayden Gray"}]
    links = sg.lulia_links(roster)
    assert [l["name"] for l in links] == ["Maya Flint", "ava gray", "Ayden Gray", "Jordan Reed", "Avery Stone", "Noah Vale"]
    assert [l["position"] for l in links] == [1, 2, 3, 4, 5, 6] and all(l["school_id"] is None for l in links)


def test_what_changed_since_the_last_send():
    rows = sg.column_rows(DATA, "s:q", LINKS)
    assert sg.changed_since(rows, None) == []
    changed = sg.changed_since(rows, {"scores": {"s1": "9", "s2": "6"}})
    assert [r["student_id"] for r in changed] == ["s2"]


# ---------------------------------------------------------------------------
# 4. Files for gradebooks that import scores
# ---------------------------------------------------------------------------
def _read(body: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))


def test_each_import_gets_its_own_columns_and_only_rows_with_a_score_and_a_number():
    rows = sg.column_rows(DATA, "s:q", LINKS)
    column = {"title": "Ratios Quiz", "possible": 10}
    body, media, ext = sg.file_for("powerteacher_pro", column, rows)
    assert (media, ext) == ("text/csv", "csv") and body.startswith(b"\xef\xbb\xbf")        # CSV UTF-8, as PowerTeacher Pro asks
    assert _read(body) == [["Student Number", "Student Name", "Score"], ["104240", "Maya Flint", "7.5"], ["104233", "Jordan Reed", "9"]]
    body, _, _ = sg.file_for("eschoolplus", column, rows)
    assert b'"' not in body and _read(body) == [["Student ID", "Score"], ["104240", "7.5"], ["104233", "9"]]
    assert _read(sg.file_for("aeries", column, rows)[0])[0] == ["Stu Id", "# Correct"]
    assert _read(sg.file_for("skyward_sms", column, rows)[0]) == [["Last Name", "First Name", "ID", "Score"],
                                                                  ["Flint", "Maya", "104240", "7.5"], ["Reed", "Jordan", "104233", "9"]]
    assert sg.file_name("Ratios: Quiz 3/4", "csv") == "Ratios Quiz 3 4 scores.csv"
    # Every system has words for the teacher, and the ones with no import say so.
    for key, system in sg.SYSTEMS.items():
        assert system["tips"] and system["list_hint"], key
    assert all(sg.SYSTEMS[k]["file"] is None for k in ("infinite_campus", "facts", "gradelink", "optionc"))


# The file Skyward SMS 2.0 makes with Create File for Score Entry, as a 2023 district guide shows it.
SKYWARD = ("Gradebook:,000620 / 03,Gradebook,73624,,,,\r\n,,,,,,,\r\nAssignment:,Ratios Quiz,Assignment,2633837,,,,\r\n"
           "Category:,MAJ,,,,,,\r\nDue Date:,11/20/2026,Max Points:,10,,,,\r\n"
           "Id,Student,,Points,Special Code,No Count(X),Missing(X),Comment\r\n"
           "104233,\"Reed, Jordan\",,,,,,\r\n104240,\"Flint, Maya\",,6,,,,\r\n104270,\"Vale, Noah\",,,,,,\r\n"
           "104251,\"Stone, Avery\",,,,,,\r\n")


def test_skywards_own_file_gets_its_points_filled_and_nothing_else_moves():
    rows = sg.column_rows(DATA, "s:q", LINKS)
    body, ext, report = sg.fill_file(SKYWARD.encode(), "score entry.csv", "Ratios Quiz", rows, ROSTER)
    table = _read(body)
    assert ext == "csv" and report["score_column"] == "Points"
    assert table[:6] == _read(SKYWARD.encode())[:6]                         # Skyward's own top rows, untouched
    assert [r[3] for r in table[6:]] == ["9", "7.5", "", ""]                 # Maya's 6 became 7.5; Avery waits for approval
    assert report["filled"] == 2 and report["unknown"] == ["Vale, Noah"] and report["no_score"] == 1


def test_a_file_matched_by_name_alone_takes_only_the_same_name():
    rows = sg.column_rows(DATA, "s:q", [dict(r, school_id=None) for r in LINKS])     # a list with no numbers
    text = "Student Name,Student Number,Ratios Quiz\r\nMaya Flint,555,\r\nJordan Reed,556,\r\nAvery Stone,557,\r\n"
    body, _, report = sg.fill_file(text.encode(), "template.csv", "Ratios Quiz", rows, ROSTER)
    assert report["score_column"] == "Ratios Quiz"
    assert [r[2] for r in _read(body)[1:]] == ["7.5", "9", ""]
    assert report["unknown"] == ["Avery Stone"]                              # Lulia has "Avery S.": not the same name


def test_a_spreadsheet_with_no_score_column_gets_one():
    from openpyxl import Workbook, load_workbook
    book = Workbook()
    sheet = book.active
    for line in (["Last Name", "First Name", "Student ID"], ["Reed", "Jordan", 104233], ["Flint", "Maya", 104240]):
        sheet.append(line)
    out = io.BytesIO()
    book.save(out)
    rows = sg.column_rows(DATA, "s:q", LINKS)
    body, ext, report = sg.fill_file(out.getvalue(), "roster.xlsx", "Ratios Quiz", rows, ROSTER)
    values = [list(r) for r in load_workbook(io.BytesIO(body)).active.iter_rows(values_only=True)]
    assert ext == "xlsx" and report["score_column"] == "Score (a new column)"
    assert values == [["Last Name", "First Name", "Student ID", "Score"], ["Reed", "Jordan", 104233, 9], ["Flint", "Maya", 104240, 7.5]]


def test_files_lulia_cannot_read_say_why():
    rows = sg.column_rows(DATA, "s:q", LINKS)
    for content, name in ((b"just some words\r\nno table here\r\n", "notes.csv"), (b"\xd0\xcf\x11\xe0", "old.xls")):
        with pytest.raises(sg.FileProblem):
            sg.fill_file(content, name, "Ratios Quiz", rows, ROSTER)


# ---------------------------------------------------------------------------
# 5. Through the API
# ---------------------------------------------------------------------------
from datetime import date  # noqa: E402

from tests.test_gradebook import _paper, _sheet  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_class, _register  # noqa: E402

BASE = f"{API}/api/v1/gradebook"


@pytest.fixture(scope="module")
def school_book():
    a, b = _register("schoola"), _register("schoolb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Jordan Reed"), (2, "Maya Flint"), (3, "Avery Stone")])
    quiz = _sheet(a["teacher_id"], cid, "quiz_test", "Ratios Quiz", date(2026, 11, 18))
    _paper(quiz, cid, kids[1], [(5, 5), (4, 5)], approved=True)          # Jordan: 9
    _paper(quiz, cid, kids[2], [(3, 5), (4, 5)], approved=True)          # Maya: 7
    _paper(quiz, cid, kids[3], [(5, 5), (5, 5)], approved=False)         # Avery: a draft, never sent
    return {"a": a, "b": b, "cid": cid, "kids": kids, "key": f"s:{quiz}"}


def _url(cid, tail=""):
    return f"{BASE}/classes/{cid}/school{tail}"


def test_without_a_school_list_lulias_own_list_is_used(school_book):
    t, cid, key = school_book["a"], school_book["cid"], school_book["key"]
    httpx.put(_url(cid), headers=_auth(t), json={"system": "optionc"}, timeout=30).raise_for_status()
    r = httpx.get(_url(cid, f"/columns/{key}"), headers=_auth(t), timeout=30)
    assert r.status_code == 200, r.text
    p = r.json()
    # Last-name order: Flint, Reed, Stone. Avery's paper is a draft, so it goes out empty.
    assert p["list"] == "lulia" and [x["name"] for x in p["rows"]] == ["Maya Flint", "Jordan Reed", "Avery Stone"]
    assert [x["value"] for x in p["rows"]] == ["7", "9", ""] and p["bookmark"] is True and p["numbers"] is False
    # A gradebook that only imports a file Lulia makes asks for IDs; one with its own file to fill does not.
    httpx.put(_url(cid), headers=_auth(t), json={"system": "aeries"}, timeout=30).raise_for_status()
    p = httpx.get(_url(cid, f"/columns/{key}"), headers=_auth(t), timeout=30).json()
    assert p["needs_numbers"] is True and p["numbers"] is False
    r = httpx.get(_url(cid, f"/columns/{key}/file"), headers=_auth(t), timeout=30)
    assert r.status_code == 409 and "student number" in r.json()["detail"]
    httpx.put(_url(cid), headers=_auth(t), json={"system": "powerteacher_pro"}, timeout=30).raise_for_status()
    p = httpx.get(_url(cid, f"/columns/{key}"), headers=_auth(t), timeout=30).json()
    assert p["needs_numbers"] is False and p["own_file"]


def test_the_school_list_is_read_paired_and_kept(school_book):
    t, cid = school_book["a"], school_book["cid"]
    r = httpx.get(_url(cid), headers=_auth(t), timeout=30)
    assert r.status_code == 200 and r.json()["rows"] == [] and {s["id"] for s in r.json()["systems"]} >= {"powerteacher_pro", "optionc"}
    text = "Student\tStudent Number\nFlint, Maya\t104240\nReed, Jordan\t104233\nVale, Noah\t104270\nStone, Avery\t104251\n"
    r = httpx.post(_url(cid, "/read"), headers=_auth(t), json={"text": text}, timeout=30)
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert [(x["name"], x["how"]) for x in rows] == [("Flint, Maya", "same"), ("Reed, Jordan", "same"), ("Vale, Noah", None),
                                                     ("Stone, Avery", "same")]
    r = httpx.put(_url(cid), headers=_auth(t), timeout=30, json={"system": "powerteacher_pro", "rows": [
        {"name": x["name"], "school_id": x["school_id"], "student_id": x["student_id"]} for x in rows]})
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["system"] == "powerteacher_pro" and [x["position"] for x in saved["rows"]] == [1, 2, 3, 4]
    assert saved["unpaired"] == []
    r = httpx.put(_url(cid), headers=_auth(t), json={"system": "not-a-gradebook"}, timeout=30)
    assert r.status_code == 422


def test_a_column_goes_out_in_the_schools_order_as_a_file_and_a_copy(school_book):
    t, cid, key = school_book["a"], school_book["cid"], school_book["key"]
    r = httpx.get(_url(cid, f"/columns/{key}"), headers=_auth(t), timeout=30)
    assert r.status_code == 200, r.text
    p = r.json()
    assert [x["value"] for x in p["rows"]] == ["7", "9", "", ""] and p["copy"] == "7\n9\n\n"
    assert [x["note"] for x in p["rows"]][2:] == ["Not paired with a Lulia student", "Waiting for your approval"]
    assert p["sending"] == 2 and p["file"] is True and p["last_sent"] is None
    r = httpx.get(_url(cid, f"/columns/{key}/file"), headers=_auth(t), timeout=30)
    assert r.status_code == 200, r.text
    assert "Ratios Quiz scores.csv" in r.headers["content-disposition"]
    assert list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")))) == [
        ["Student Number", "Student Name", "Score"], ["104240", "Maya Flint", "7"], ["104233", "Jordan Reed", "9"]]
    p = httpx.get(_url(cid, f"/columns/{key}"), headers=_auth(t), timeout=30).json()
    assert p["last_sent"]["route"] == "file" and p["last_sent"]["changed"] == 0
    # A gradebook with no import is typed from the list; the copy is still recorded.
    httpx.put(_url(cid), headers=_auth(t), json={"system": "optionc"}, timeout=30).raise_for_status()
    assert httpx.get(_url(cid, f"/columns/{key}/file"), headers=_auth(t), timeout=30).status_code == 409
    r = httpx.post(_url(cid, f"/columns/{key}/sent"), headers=_auth(t), json={"route": "copy"}, timeout=30)
    assert r.status_code == 200 and r.json()["sending"] == 2


def test_the_gradebooks_own_file_is_filled(school_book):
    t, cid, key = school_book["a"], school_book["cid"], school_book["key"]
    exported = "Student Number,Student Name,Ratios Quiz\r\n104233,Jordan Reed,\r\n104240,Maya Flint,\r\n104251,Avery Stone,\r\n"
    files = {"file": ("template.csv", exported.encode(), "text/csv")}
    r = httpx.post(_url(cid, f"/columns/{key}/fill"), headers=_auth(t), files=files, data={"mode": "preview"}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["filled"] == 2 and r.json()["no_score"] == 1 and r.json()["score_column"] == "Ratios Quiz"
    r = httpx.post(_url(cid, f"/columns/{key}/fill"), headers=_auth(t), files=files, data={"mode": "file"}, timeout=30)
    assert r.status_code == 200, r.text
    assert [row[2] for row in csv.reader(io.StringIO(r.content.decode("utf-8")))][1:] == ["9", "7", ""]
    r = httpx.post(_url(cid, f"/columns/{key}/fill"), headers=_auth(t), data={"mode": "preview"},
                   files={"file": ("notes.csv", b"nothing to see\r\n", "text/csv")}, timeout=30)
    assert r.status_code == 422


def test_another_teacher_cannot_see_or_send_this_class(school_book):
    b, cid, key = school_book["b"], school_book["cid"], school_book["key"]
    for method, tail, body in (("GET", "", None), ("POST", "/read", {"text": "Reed, Jordan"}),
                               ("PUT", "", {"system": "aeries"}), ("GET", f"/columns/{key}", None),
                               ("GET", f"/columns/{key}/file", None), ("POST", f"/columns/{key}/sent", {"route": "copy"})):
        r = httpx.request(method, _url(cid, tail), headers=_auth(b), json=body, timeout=30)
        assert r.status_code in (403, 404), (method, tail, r.status_code)
    assert _sql("SELECT COUNT(*) FROM school_gradebook_rows WHERE class_id = %s::uuid", cid)[0][0] == 4


def test_reader_cannot_copy_from_archived_class():
    from fastapi import HTTPException
    from src.lms_agents.routers import school_gradebook as api

    class Cursor:
        def execute(self, query, params):
            assert "archived_at IS NULL" in query

        def fetchone(self):
            return None

    with pytest.raises(HTTPException) as error:
        api._class(Cursor(), "archived", "teacher")
    assert error.value.status_code == 404
