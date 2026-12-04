"""The missing-work list (Phase 150): who is missing what, as Excel or a Google Sheet,
from the same cells as the gradebook's Missing card.

Run: docker compose exec api pytest tests/test_missing_work.py -v
"""
from __future__ import annotations

import io
from datetime import date

import httpx

from src.lms_agents.tools import gradebook as gb
from src.lms_agents.tools import office_sheets
from tests.test_gradebook import _paper, _sheet
from tests.test_office_exports import drive_on  # noqa: F401  (the fixture)
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

BASE = f"{API}/api/v1/gradebook"


# ---------------------------------------------------------------------------
# 1. No database
# ---------------------------------------------------------------------------
def _columns():
    return [
        {"key": "c:ixl", "kind": "added", "column_id": "ixl", "title": "IXL 5.C.3", "category": "classwork",
         "date": "2026-11-20", "possible": 100.0, "scanned": False},
        {"key": "s:quiz", "kind": "sheet", "assignment_id": "quiz", "title": "Fractions Quiz", "category": "quiz",
         "date": "2026-11-18", "possible": 10.0, "scanned": True},
        {"key": "s:cr", "kind": "sheet", "assignment_id": "cr", "title": "Morning work 11/17", "category": "classwork",
         "date": "2026-11-17", "possible": 8.0, "scanned": True, "classroom": True, "turned_in": {"s3": False}},
        {"key": "s:old", "kind": "sheet", "assignment_id": "old", "title": "Hidden sheet", "category": "classwork",
         "date": "2026-11-10", "possible": 4.0, "scanned": True, "hidden": True},
    ]


def _data():
    roster = [
        {"student_id": "s12", "class_number": 12, "display_name": "Zoe"},
        {"student_id": "s3", "class_number": 3, "display_name": "=HYPERLINK(\"x\")"},
        {"student_id": "s5", "class_number": 5, "display_name": "Eli"},
        {"student_id": "s9", "class_number": 9, "display_name": "Gone", "former": True},
    ]
    paper = {"state": "approved", "approved_at": date(2026, 11, 19), "earned": 9, "possible": 10}
    papers = {("quiz", "s12"): paper, ("cr", "s12"): {**paper, "possible": 8}, ("quiz", "s5"): paper,
              ("cr", "s5"): {**paper, "possible": 8}}
    marks = {("c:ixl", "s12"): {"status": "missing"}, ("s:quiz", "s3"): {"status": "excused"},
             ("c:ixl", "s5"): {"status": "score", "points": 80}}
    return gb.build(_columns(), roster, papers, marks, gb.default_settings())


def test_the_list_is_each_missing_piece_of_work_in_class_number_order():
    rows = gb.missing_rows(_data())
    assert [(r["class_number"], r["title"]) for r in rows] == [
        (3, "Morning work 11/17"),          # excused from the quiz, the hidden sheet left out, oldest first
        (12, "IXL 5.C.3"),
    ]
    assert rows[0]["why"] == "Not turned in on Classroom" and rows[0]["kind"] == "Classwork"
    assert rows[0]["date"] == date(2026, 11, 17)
    assert rows[1]["why"] == "Marked missing"
    # a student who has left is not chased, as the Missing card leaves them out
    assert all(r["name"] != "Gone" for r in rows)
    data = _data()
    assert len(rows) == data["summary"]["missing"]


def test_the_why_reads_as_the_cell_says():
    assert gb.missing_why({"state": "missing", "auto": True}, {"classroom": False}) == "Not in the scanned stack"
    assert gb.missing_why({"state": "missing", "auto": False, "set_aside": {"submission_id": "p"}}, {}) == \
        "Marked missing (the paper is set aside)"


def test_the_workbook_has_a_row_a_missing_piece_and_a_tab_by_student():
    from openpyxl import load_workbook
    rows = [
        {"student_id": "s3", "class_number": 3, "name": "=HYPERLINK(\"x\")", "title": "+Fractions", "date": date(2026, 11, 17),
         "kind": "Quiz", "why": "Marked missing"},
        {"student_id": "s3", "class_number": 3, "name": "=HYPERLINK(\"x\")", "title": "IXL 5.C.3", "date": None,
         "kind": "Classwork", "why": "Marked missing"},
        {"student_id": "s12", "class_number": None, "name": "Zoe", "title": "Unit Rates", "date": date(2026, 11, 18),
         "kind": "Classwork", "why": "Not in the scanned stack"},
    ]
    wb = load_workbook(io.BytesIO(office_sheets.missing_work_xlsx("5th Math", rows, "Q2")))
    assert wb.sheetnames == ["Missing work", "By student"]
    ws = wb["Missing work"]
    assert [c.value for c in ws[1]] == ["Class number", "Student", "Assignment", "Date", "Kind of work", "Why it shows missing"]
    assert ws["B2"].value == "=HYPERLINK(\"x\")" and ws["B2"].data_type == "s"       # a name never becomes a formula
    assert ws["C2"].value == "+Fractions" and ws["C2"].data_type == "s"
    assert ws["A2"].value == 3 and ws["D2"].value.date() == date(2026, 11, 17)        # a real date, so it sorts
    assert ws["D3"].value is None and ws["A4"].value is None
    by = wb["By student"]
    assert [[c.value for c in r] for r in by.iter_rows(min_row=2)] == [
        [3, "=HYPERLINK(\"x\")", 2, "+Fractions; IXL 5.C.3"], [None, "Zoe", 1, "Unit Rates"]]

    empty = load_workbook(io.BytesIO(office_sheets.missing_work_xlsx("5th Math", [], "Q2")))
    assert empty["Missing work"]["B2"].value == "Nobody is missing work in Q2."
    assert empty["By student"]["B2"].value == "Nobody is missing work in Q2."


# ---------------------------------------------------------------------------
# 2. Through the API
# ---------------------------------------------------------------------------
def _class_with_missing_work(prefix):
    a = _register(prefix)
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    quiz = _sheet(a["teacher_id"], cid, "quiz_test", "Ratios Quiz", date(2026, 11, 18))
    early = _sheet(a["teacher_id"], cid, "worksheet", "Ratio Language", date(2026, 9, 10))
    _paper(quiz, cid, kids[1], [(5, 5)], approved=True)
    _paper(quiz, cid, kids[2], [(3, 5)], approved=True)                         # Cy has no paper: missing
    _paper(early, cid, kids[1], [(1, 1)], approved=True)                         # Ben and Cy have none: missing
    r = httpx.put(f"{BASE}/classes/{cid}/marks", headers=_auth(a), timeout=15,
                  json={"column": f"s:{early}", "student_id": kids[3], "status": "excused"})
    assert r.status_code == 200, r.text
    return a, cid, kids


def _sheet_rows(content):
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(content))["Missing work"]
    return [(r[1].value, r[2].value, r[5].value) for r in ws.iter_rows(min_row=2)]


def test_the_list_downloads_for_its_owner_for_the_term_on_screen():
    a, cid, _ = _class_with_missing_work("missinga")
    b = _register("missingb")
    r = httpx.get(f"{BASE}/classes/{cid}/missing.xlsx", headers=_auth(a), params={"term_id": "all"}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "missing work" in r.headers["content-disposition"]
    assert _sheet_rows(r.content) == [("Ben", "Ratio Language", "Not in the scanned stack"),
                                      ("Cy", "Ratios Quiz", "Not in the scanned stack")]
    # The same as the card says.
    book = httpx.get(f"{BASE}/classes/{cid}", headers=_auth(a), params={"term_id": "all"}, timeout=30).json()
    assert book["summary"]["missing"] == 2

    terms = httpx.put(f"{BASE}/terms", headers=_auth(a), timeout=15, json={"terms": [
        {"name": "Q1", "start_date": "2026-08-20", "end_date": "2026-11-08"},
        {"name": "Q2", "start_date": "2026-11-09", "end_date": "2027-01-23"}]}).json()["terms"]
    q2 = next(t for t in terms if t["name"] == "Q2")
    r = httpx.get(f"{BASE}/classes/{cid}/missing.xlsx", headers=_auth(a), params={"term_id": q2["term_id"]}, timeout=30)
    assert r.status_code == 200 and "Q2" in r.headers["content-disposition"]
    assert _sheet_rows(r.content) == [("Cy", "Ratios Quiz", "Not in the scanned stack")]

    assert httpx.get(f"{BASE}/classes/{cid}/missing.xlsx", headers=_auth(b), timeout=30).status_code == 403
    assert httpx.get(f"{BASE}/classes/{cid}/missing.xlsx", headers=_auth(a), params={"term_id": "nope"},
                     timeout=30).status_code == 404


def test_the_list_saves_to_google_sheets(drive_on, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_exports
    monkeypatch.setattr(google_exports, "drive_subject", lambda _teacher: "subject-1")
    a, cid, _ = _class_with_missing_work("missingg")
    client = TestClient(app)
    saved = client.post("/api/v1/google-exports", headers=_auth(a),
                        json={"kind": "sheet", "class_id": cid, "sheet": "missing", "term_id": "all"})
    assert saved.status_code == 200, saved.text
    content = drive_on.calls[-1][2]["content"]
    assert b"application/vnd.google-apps.spreadsheet" in content and b"missing work" in content
    rows = _sql("SELECT kind, variant FROM google_exports WHERE teacher_id = %s::uuid", a["teacher_id"])
    assert [tuple(r) for r in rows] == [("sheet", "missing")]
    stranger = _register("missingh")
    r = client.post("/api/v1/google-exports", headers=_auth(stranger),
                    json={"kind": "sheet", "class_id": cid, "sheet": "missing"})
    assert r.status_code == 403
