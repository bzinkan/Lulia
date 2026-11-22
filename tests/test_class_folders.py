"""A folder for each class (Phase 56)."""
from __future__ import annotations

import csv
import io
from datetime import datetime

import httpx
import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.routers.class_folder import gradebook_csv, keep_current, safe_cell  # noqa: E402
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
# No database
# ---------------------------------------------------------------------------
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
