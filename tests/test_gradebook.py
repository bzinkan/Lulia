"""The gradebook (Phase 89): what each cell shows, what counts, and who may change it.

Run: docker compose exec api pytest tests/test_gradebook.py -v
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime

import httpx
import pytest

from src.lms_agents.tools import gradebook as gb
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register

BASE = f"{API}/api/v1/gradebook"


# ---------------------------------------------------------------------------
# 1. No database
# ---------------------------------------------------------------------------
SHEET = {"key": "s:a", "kind": "sheet", "assignment_id": "a", "category": "classwork", "possible": 10.0, "scanned": True}
QUIZ = {"key": "s:q", "kind": "sheet", "assignment_id": "q", "category": "quiz", "possible": 20.0, "scanned": True}
TICKET = {"key": "s:t", "kind": "sheet", "assignment_id": "t", "category": "exit_ticket", "possible": 4.0, "scanned": True}
ADDED = {"key": "c:x", "kind": "added", "column_id": "x", "category": "classwork", "possible": 100.0, "scanned": False}


def _approved(earned, possible, **extra):
    return {"state": "approved", "approved_at": datetime(2026, 11, 2), "earned": earned, "possible": possible, **extra}


def test_each_cell_says_what_is_known():
    assert gb.cell_for(SHEET, _approved(8, 10, submission_id="p"), None) == \
        {"state": "approved", "earned": 8.0, "possible": 10.0, "submission_id": "p"}
    assert gb.cell_for(SHEET, {"state": "ready", "earned": 6, "possible": 10}, None)["state"] == "ready"
    assert gb.cell_for(SHEET, _approved(8, 10), {"status": "excused"}) == {"state": "excused"}       # excused wins
    assert gb.cell_for(SHEET, None, None) == {"state": "missing", "auto": True}                         # the stack came back without it
    assert gb.cell_for({**SHEET, "scanned": False}, None, None) == {"state": "empty"}                   # printed, not scanned yet
    assert gb.cell_for(ADDED, None, None) == {"state": "empty"}
    assert gb.cell_for(ADDED, None, {"status": "score", "points": 90}) == {"state": "typed", "earned": 90.0, "possible": 100.0}
    assert gb.cell_for(ADDED, None, {"status": "missing"}) == {"state": "missing", "auto": False}


def test_a_typed_score_or_a_missing_mark_sets_aside_the_paper_that_was_in():
    """Phase 149: the teacher decides over a paper Lulia graded, until new work comes in."""
    column = {**SHEET, "possible": 18.0}
    paper = _approved(0, 18, submission_id="p", created_at=datetime(2026, 11, 20, 9), newest_at=datetime(2026, 11, 20, 9))
    after, before = datetime(2026, 11, 20, 10), datetime(2026, 11, 19)
    aside = {"submission_id": "p", "earned": 0.0, "possible": 18.0}
    assert gb.cell_for(column, paper, {"status": "missing", "updated_at": after}) == \
        {"state": "missing", "auto": False, "set_aside": aside}
    assert gb.cell_for(column, paper, {"status": "score", "points": 15, "updated_at": after}) == \
        {"state": "typed", "earned": 15.0, "possible": 18.0, "set_aside": aside}
    # A paper that came in after the mark is new work: it shows again.
    assert gb.cell_for(column, paper, {"status": "missing", "updated_at": before})["state"] == "approved"
    assert gb.cell_for(column, {**paper, "newest_at": datetime(2026, 11, 21)}, {"status": "score", "points": 15,
                                                                                "updated_at": after})["state"] == "approved"
    assert gb.cell_for(column, paper, {"status": "excused", "updated_at": before}) == {"state": "excused"}   # an excuse covers any
    typed = {"s:a": gb.cell_for(column, paper, {"status": "score", "points": 15, "updated_at": after})}
    assert gb.overall(typed, [column], gb.default_settings())[0] == round(15 / 18 * 100, 1)


def test_only_approved_and_typed_scores_count_and_exit_tickets_wait_to_be_asked():
    settings = gb.default_settings()
    cells = {"s:a": {"state": "approved", "earned": 8, "possible": 10}, "s:q": {"state": "ready", "earned": 2, "possible": 20},
             "s:t": {"state": "approved", "earned": 1, "possible": 4}, "c:x": {"state": "typed", "earned": 90, "possible": 100}}
    percent, by_cat = gb.overall(cells, [SHEET, QUIZ, TICKET, ADDED], settings)
    assert percent == round(98 / 110 * 100, 1) and "quiz" not in by_cat and "exit_ticket" not in by_cat
    percent, _ = gb.overall(cells, [SHEET, QUIZ, TICKET, ADDED], {**settings, "exit_tickets_count": True})
    assert percent == round(99 / 114 * 100, 1)
    # missing counts as zero only when the class says so
    missing = {"s:a": {"state": "missing"}, "c:x": {"state": "typed", "earned": 50, "possible": 100}}
    assert gb.overall(missing, [SHEET, ADDED], settings)[0] == 50.0
    assert gb.overall(missing, [SHEET, ADDED], {**settings, "missing_counts_zero": True})[0] == round(50 / 110 * 100, 1)
    assert gb.overall({}, [SHEET], settings) == (None, {})
    assert gb.overall(cells, [{**SHEET, "hidden": True}], settings) == (None, {})


def test_weights_average_the_categories_that_have_work():
    settings = {**gb.default_settings(), "weighted": True, "weights": {"test": 40, "quiz": 30, "classwork": 30}}
    cells = {"s:a": {"state": "approved", "earned": 10, "possible": 10}, "s:q": {"state": "approved", "earned": 10, "possible": 20}}
    percent, by_cat = gb.overall(cells, [SHEET, QUIZ], settings)
    assert by_cat == {"classwork": 100.0, "quiz": 50.0}
    assert percent == 75.0                                  # no test yet: quizzes and classwork share the weight
    assert gb.counts(TICKET, settings) is False and gb.counts({**TICKET}, {**settings, "weights": {"exit_ticket": 5}}) is True


def test_the_approved_paper_wins_over_a_newer_draft_and_columns_date_themselves():
    older = {"created_at": datetime(2026, 11, 1), "approved_at": datetime(2026, 11, 3), "submission_id": "old"}
    newer = {"created_at": datetime(2026, 11, 5), "approved_at": None, "submission_id": "new"}
    assert gb.choose_paper([newer, older])["submission_id"] == "old"
    assert gb.choose_paper([newer])["submission_id"] == "new" and gb.choose_paper([]) is None
    assert gb.column_date({"due_date": date(2026, 12, 1), "assigned_date": date(2026, 11, 1)}) == date(2026, 12, 1)
    assert gb.column_date({"first_print": datetime(2026, 11, 9, 8), "first_paper": datetime(2026, 11, 10)}) == date(2026, 11, 9)
    term = {"start_date": date(2026, 11, 9), "end_date": date(2027, 1, 23)}
    assert gb.in_term(date(2026, 11, 9), term) and not gb.in_term(date(2026, 11, 8), term) and gb.in_term(None, None)
    assert gb.category_for("quiz_test") == "quiz" and gb.category_for("worksheet") == "classwork"


def test_standards_get_a_level_and_the_class_its_weakest():
    roster = [{"student_id": "s1"}, {"student_id": "s2"}]
    grid = gb.standards_grid([{"student_id": "s1", "code": "6.RP.A.1", "total": 5, "correct": 5},
                              {"student_id": "s1", "code": "6.RP.A.3b", "total": 4, "correct": 1},
                              {"student_id": "s2", "code": "6.RP.A.3b", "total": 5, "correct": 3}], roster)
    assert grid["codes"] == ["6.RP.A.1", "6.RP.A.3b"]
    assert grid["cells"]["s1"]["6.RP.A.1"]["level"] == "got" and grid["cells"]["s1"]["6.RP.A.3b"]["level"] == "not"
    assert grid["cells"]["s2"]["6.RP.A.3b"]["level"] == "near" and grid["cells"]["s2"].get("6.RP.A.1") is None
    assert grid["weakest"] == {"code": "6.RP.A.3b", "percent": round(4 / 9 * 100, 1)}


def test_under_70_is_what_the_page_shows():
    roster = [{"student_id": "s1", "class_number": 1, "display_name": "Ava"}, {"student_id": "s2", "class_number": 2, "display_name": "Ben"}]
    column = {**SHEET, "possible": 1000.0}
    papers = {("a", "s1"): _approved(696, 1000), ("a", "s2"): _approved(694, 1000)}
    data = gb.build([column], roster, papers, {}, gb.default_settings())
    assert [s["overall"] for s in data["students"]] == [69.6, 69.4]
    assert data["summary"]["under"] == ["Ben"]                 # 69.6 shows as 70%, so it is not under 70


def test_the_download_carries_counted_scores_only():
    roster = [{"student_id": "s1", "class_number": 1, "display_name": "Ava"}]
    papers = {("a", "s1"): _approved(8, 10)}
    marks = {("c:x", "s1"): {"status": "score", "points": 90}}
    data = gb.build([{**SHEET, "title": "Ratios", "date": "2026-11-02"}, {**QUIZ, "title": "Quiz", "date": "2026-11-03"},
                     {**ADDED, "title": "IXL", "date": "2026-11-04"}],
                    roster, {**papers, ("q", "s1"): {"state": "ready", "earned": 5, "possible": 20}}, marks, gb.default_settings())
    roster_out, rows, overall = gb.export_rows(data)
    assert roster_out == roster and {r["title"] for r in rows} == {"Ratios", "IXL"}       # the draft quiz is not a grade yet
    assert overall == {"s1": round(98 / 110 * 100, 1)}
    from src.lms_agents.routers.class_folder import gradebook_csv
    lines = gradebook_csv(roster_out, rows, overall).lstrip("﻿").splitlines()
    assert lines[0] == 'Class number,Student,"Ratios (Nov 2, 10 pts)","IXL (Nov 4, 100 pts)",Total earned,Total possible,Percent'
    assert lines[1] == f"1,Ava,8,90,98,110,{overall['s1']:.1f}"


# ---------------------------------------------------------------------------
# 2. Through the API
# ---------------------------------------------------------------------------
def _paper(aid, class_id, student_id, marks, approved, status="graded"):
    sub = str(uuid.uuid4())
    _sql("""INSERT INTO submissions (submission_id, assignment_id, student_id, class_id, status, submission_method,
                                      approved_at, created_at)
            VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid, %s, 'scan_batch', %s, %s)""",
         sub, aid, student_id, class_id, status, datetime(2026, 11, 20) if approved else None, datetime(2026, 11, 19))
    for n, (earned, possible) in enumerate(marks, start=1):
        _sql("INSERT INTO grades (submission_id, question_number, points_earned, points_possible, decided_by) "
             "VALUES (%s::uuid, %s, %s, %s, 'rules')", sub, n, earned, possible)
    return sub


def _sheet(teacher_id, class_id, template, title, day):
    aid = _new_assignment(teacher_id, class_id, template=template)
    _sql("UPDATE assignments SET title = %s, assigned_date = %s WHERE assignment_id = %s::uuid", title, day, aid)
    return aid


@pytest.fixture(scope="module")
def book():
    a, b = _register("booka"), _register("bookb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    quiz = _sheet(a["teacher_id"], cid, "quiz_test", "Ratios Quiz", date(2026, 11, 18))
    sheet = _sheet(a["teacher_id"], cid, "worksheet", "Unit Rates", date(2026, 11, 17))
    ticket = _sheet(a["teacher_id"], cid, "exit_ticket", "Equivalent Ratios", date(2026, 11, 16))
    early = _sheet(a["teacher_id"], cid, "worksheet", "Ratio Language", date(2026, 9, 10))
    ava_quiz = _paper(quiz, cid, kids[1], [(5, 5), (3, 5)], approved=True)
    _paper(quiz, cid, kids[2], [(6, 10)], approved=False)                        # Ben: a draft
    for n, earned in ((1, 4), (2, 2), (3, 3)):
        _paper(sheet, cid, kids[n], [(earned, 4)], approved=True)
    _paper(ticket, cid, kids[1], [(1, 2)], approved=True)
    _paper(early, cid, kids[1], [(1, 1)], approved=True)
    _sql("INSERT INTO student_mastery (student_id, standard_id, total_questions, correct_questions, mastery_percentage, submission_id) "
         "VALUES (%s::uuid, '6.RP.A.3b', 4, 1, 25, %s::uuid)", kids[1], ava_quiz)
    return {"a": a, "b": b, "cid": cid, "kids": kids, "quiz": quiz, "sheet": sheet, "ticket": ticket, "early": early}


def _book(t, cid, **params):
    r = httpx.get(f"{BASE}/classes/{cid}", headers=_auth(t), params=params, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def _student(data, number):
    return next(s for s in data["students"] if s["class_number"] == number)


def test_the_grid_shows_drafts_missing_and_counts_only_approved_work(book):
    data = _book(book["a"], book["cid"], term_id="all")
    titles = [c["title"] for c in data["columns"]]
    assert titles == ["Ratios Quiz", "Unit Rates", "Equivalent Ratios", "Ratio Language"]      # newest first
    quiz, sheet = (f"s:{book[k]}" for k in ("quiz", "sheet"))
    ava, ben, cy = (_student(data, n) for n in (1, 2, 3))
    assert ava["cells"][quiz]["state"] == "approved" and ben["cells"][quiz]["state"] == "ready"
    assert cy["cells"][quiz] == {"state": "missing", "auto": True}
    assert ava["overall"] == round((8 + 4 + 1) / (10 + 4 + 1) * 100, 1)          # the exit ticket waits to be asked
    assert ben["overall"] == 50.0 and cy["overall"] == 75.0
    assert data["summary"]["missing"] >= 1 and "Cy" in data["summary"]["missing_students"]
    assert data["summary"]["waiting"]["ready"] == 1
    ticket = next(c for c in data["columns"] if c["title"] == "Equivalent Ratios")
    assert ticket["category"] == "exit_ticket" and ticket["counts"] is False
    assert data["standards"]["cells"][book["kids"][1]]["6.RP.A.3b"]["level"] == "not"


def test_a_typed_score_an_excuse_and_an_added_column(book):
    a, cid, kids = book["a"], book["cid"], book["kids"]
    quiz = f"s:{book['quiz']}"
    put = lambda body: httpx.put(f"{BASE}/classes/{cid}/marks", headers=_auth(a), json=body, timeout=15)  # noqa: E731
    assert put({"column": quiz, "student_id": kids[3], "status": "excused"}).status_code == 200
    r = httpx.post(f"{BASE}/classes/{cid}/columns", headers=_auth(a), timeout=15,
                   json={"title": "IXL 6.C.3", "category": "classwork", "points_possible": 100, "due_date": "2026-11-19"})
    added = r.json()["key"]
    assert put({"column": added, "student_id": kids[3], "status": "score", "points": 90}).status_code == 200
    assert put({"column": added, "student_id": kids[3], "status": "score", "points": 900}).status_code == 422
    data = _book(a, cid, term_id="all")
    cy = _student(data, 3)
    assert cy["cells"][quiz] == {"state": "excused"} and cy["cells"][added]["state"] == "typed"
    assert cy["overall"] == round((3 + 90) / (4 + 100) * 100, 1)
    assert data["columns"][0]["title"] == "IXL 6.C.3"
    rows = list(csv.reader(io.StringIO(httpx.get(f"{API}/api/v1/class-folders/{cid}/gradebook.csv", headers=_auth(a),
                                                 timeout=30).text.lstrip("﻿"))))
    column = next(i for i, h in enumerate(rows[0]) if h.startswith("IXL 6.C.3"))
    assert rows[3][1] == "Cy" and rows[3][column] == "90"
    assert put({"column": quiz, "student_id": kids[3], "status": "clear"}).status_code == 200
    assert _student(_book(a, cid, term_id="all"), 3)["cells"][quiz]["state"] == "missing"


def test_a_sheet_can_be_worth_different_points_in_each_class():
    teacher = _register("bookworth")
    cid, other_cid = _new_class(teacher), _new_class(teacher)
    kids = _roster(teacher, cid, [(1, "Ava"), (2, "Ben"), (3, "Cy"), (4, "Dee")])
    other_kids = _roster(teacher, other_cid, [(1, "Em")])
    sheet = _sheet(teacher["teacher_id"], cid, "worksheet", "Animal body systems", date(2026, 11, 20))
    paper = _paper(sheet, cid, kids[1], [(19.5, 37)], approved=True)
    _paper(sheet, cid, kids[2], [(37, 37)], approved=True)
    _paper(sheet, cid, kids[3], [(15, 37)], approved=False)
    _paper(sheet, other_cid, other_kids[1], [(37, 37)], approved=True)
    key = f"s:{sheet}"
    headers = _auth(teacher)

    r = httpx.patch(f"{BASE}/classes/{cid}/columns/{key}", headers=headers, json={"points_possible": 20}, timeout=15)
    assert r.status_code == 200, r.text
    data = _book(teacher, cid, term_id="all")
    assert data["columns"][0]["possible"] == 20
    assert data["columns"][0]["possible_override"] == 20
    assert _student(data, 1)["cells"][key] == {
        "state": "approved", "earned": pytest.approx(19.5 / 37 * 20), "possible": 20, "submission_id": paper,
    }
    assert _student(data, 1)["overall"] == 52.7
    assert _student(data, 2)["cells"][key]["earned"] == 20
    assert _student(data, 3)["cells"][key]["state"] == "ready"
    assert _student(data, 3)["overall"] is None
    assert _student(data, 4)["cells"][key] == {"state": "missing", "auto": True}

    _, exported, _ = gb.export_rows(data)
    assert [(row["earned"], row["possible"]) for row in exported] == [(pytest.approx(19.5 / 37 * 20), 20), (20, 20)]
    assert _student(_book(teacher, other_cid, term_id="all"), 1)["cells"][key]["possible"] == 37

    r = httpx.patch(f"{BASE}/classes/{cid}/columns/{key}", headers=headers, json={"points_possible": 0.1}, timeout=15)
    assert r.status_code == 200, r.text
    assert _student(_book(teacher, cid, term_id="all"), 1)["overall"] == 52.7

    r = httpx.patch(f"{BASE}/classes/{cid}/columns/{key}", headers=headers, json={"points_possible": None}, timeout=15)
    assert r.status_code == 200, r.text
    cell = _student(_book(teacher, cid, term_id="all"), 1)["cells"][key]
    assert (cell["earned"], cell["possible"]) == (19.5, 37)


def test_a_paper_can_be_marked_missing_or_given_another_score_and_counted_again():
    """Phase 149: a blank copy turned in is marked missing, a grade is typed over Lulia's, and either can be undone."""
    a = _register("bookaside")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava"), (2, "Ben")])
    sheet = _sheet(a["teacher_id"], cid, "worksheet", "Producers", date(2026, 11, 20))
    blank = _paper(sheet, cid, kids[1], [(0, 9), (0, 9)], approved=True)          # Ava turned in an empty copy
    draft = _paper(sheet, cid, kids[2], [(5, 8), (6, 8)], approved=False)         # an older copy with fewer points
    key = f"s:{sheet}"
    put = lambda body: httpx.put(f"{BASE}/classes/{cid}/marks", headers=_auth(a), json=body, timeout=15)  # noqa: E731
    review = lambda sid: httpx.get(f"{API}/api/v1/submissions/{sid}/review", headers=_auth(a), timeout=30).json()  # noqa: E731

    assert review(draft)["gradebook"] == {"class_id": cid, "column": key, "student_id": kids[2], "status": None,
                                          "points": None, "possible": 18}
    assert put({"column": key, "student_id": kids[1], "status": "missing"}).status_code == 200
    assert put({"column": key, "student_id": kids[2], "status": "score", "points": 15}).status_code == 200
    assert put({"column": key, "student_id": kids[2], "status": "score", "points": 40}).status_code == 422   # twice 18 is 36
    data = _book(a, cid, term_id="all")
    ava, ben = (_student(data, n) for n in (1, 2))
    assert ava["cells"][key] == {"state": "missing", "auto": False,
                                 "set_aside": {"submission_id": blank, "earned": 0.0, "possible": 18.0}}
    assert ava["missing"] == [key] and ava["overall"] is None                      # missing counts only when the class says
    assert ben["cells"][key]["state"] == "typed" and ben["cells"][key]["earned"] == 15
    assert ben["cells"][key]["set_aside"]["earned"] == 11 and ben["overall"] == round(15 / 18 * 100, 1)
    reviewed = review(draft)
    assert reviewed["gradebook"]["status"] == "score"
    assert (reviewed["gradebook"]["points"], reviewed["gradebook"]["possible"]) == (15, 18)
    assert (reviewed["earned"], reviewed["possible"]) == (11, 16)               # the paper's own marks are untouched
    assert review(blank)["gradebook"]["status"] == "missing"
    # The mark was made before the paper came in, as when the student turns in new work: the paper shows.
    _sql("""UPDATE gradebook_marks SET updated_at = '2026-11-18' WHERE student_id = %s::uuid""", kids[1])
    assert _student(_book(a, cid, term_id="all"), 1)["cells"][key]["state"] == "approved"
    assert review(blank)["gradebook"]["status"] is None
    # Clearing counts the paper again.
    assert put({"column": key, "student_id": kids[2], "status": "clear"}).status_code == 200
    assert _student(_book(a, cid, term_id="all"), 2)["cells"][key]["state"] in ("ready", "needs_you")


def test_weights_terms_and_hiding(book):
    a, cid = book["a"], book["cid"]
    r = httpx.put(f"{BASE}/classes/{cid}/settings", headers=_auth(a), timeout=15,
                  json={"weighted": True, "weights": {"quiz": 50, "classwork": 50}})
    assert r.status_code == 200 and r.json()["weights"]["test"] == 0
    ava = _student(_book(a, cid, term_id="all"), 1)
    assert ava["by_category"]["quiz"] == 80.0 and ava["overall"] == round((80 + ava["by_category"]["classwork"]) / 2, 1)
    assert httpx.put(f"{BASE}/classes/{cid}/settings", headers=_auth(a), timeout=15,
                     json={"weighted": True, "weights": {"quiz": 0, "classwork": 0}}).status_code == 422
    httpx.put(f"{BASE}/classes/{cid}/settings", headers=_auth(a), timeout=15, json={"weighted": False}).raise_for_status()

    bad = {"terms": [{"name": "Q1", "start_date": "2026-08-20", "end_date": "2026-11-10"},
                     {"name": "Q2", "start_date": "2026-11-05", "end_date": "2027-01-23"}]}
    assert httpx.put(f"{BASE}/terms", headers=_auth(a), json=bad, timeout=15).status_code == 422
    good = {"terms": [{"name": "Q1", "start_date": "2026-08-20", "end_date": "2026-11-08"},
                      {"name": "Q2", "start_date": "2026-11-09", "end_date": "2027-01-23"}]}
    terms = httpx.put(f"{BASE}/terms", headers=_auth(a), json=good, timeout=15).json()["terms"]
    q1 = next(t for t in terms if t["name"] == "Q1")
    assert [c["title"] for c in _book(a, cid, term_id=q1["term_id"])["columns"]] == ["Ratio Language"]
    assert "Ratio Language" not in [c["title"] for c in _book(a, cid, term_id=terms[1]["term_id"])["columns"]]

    sheet = f"s:{book['sheet']}"
    assert httpx.patch(f"{BASE}/classes/{cid}/columns/{sheet}", headers=_auth(a), timeout=15,
                       json={"hidden": True, "category": "test"}).status_code == 200
    column = next(c for c in _book(a, cid, term_id="all")["columns"] if c["key"] == sheet)
    assert column["hidden"] is True and column["counts"] is False and column["category"] == "test"
    assert httpx.delete(f"{BASE}/classes/{cid}/columns/{sheet}", headers=_auth(a), timeout=15).status_code == 409
    httpx.patch(f"{BASE}/classes/{cid}/columns/{sheet}", headers=_auth(a), timeout=15, json={"hidden": False}).raise_for_status()


def test_another_teacher_cannot_read_or_change_the_gradebook(book):
    a, b, cid, kids = book["a"], book["b"], book["cid"], book["kids"]
    h = _auth(b)
    assert httpx.get(f"{BASE}/classes/{cid}", headers=h, timeout=15).status_code == 403
    assert httpx.put(f"{BASE}/classes/{cid}/settings", headers=h, json={}, timeout=15).status_code == 403
    assert httpx.post(f"{BASE}/classes/{cid}/columns", headers=h, timeout=15,
                      json={"title": "x", "points_possible": 5}).status_code == 403
    assert httpx.put(f"{BASE}/classes/{cid}/marks", headers=h, timeout=15,
                     json={"column": f"s:{book['quiz']}", "student_id": kids[1], "status": "excused"}).status_code == 403
    own = _new_class(b)
    r = httpx.put(f"{BASE}/classes/{own}/marks", headers=h, timeout=15,
                  json={"column": f"s:{book['quiz']}", "student_id": kids[1], "status": "excused"})
    assert r.status_code == 404                                                   # not a student of B's class
    _roster(b, own, [(1, "Zed")])
    zed = _sql("SELECT student_id::text FROM students WHERE class_id = %s::uuid", own)[0][0]
    r = httpx.put(f"{BASE}/classes/{own}/marks", headers=h, timeout=15,
                  json={"column": f"s:{book['quiz']}", "student_id": zed, "status": "excused"})
    assert r.status_code == 403                                                   # A's sheet
    assert httpx.get(f"{BASE}/terms", headers=h, timeout=15).json()["terms"] == []


def test_a_whole_column_is_saved_at_once_with_the_same_rules():
    a, b = _register("classmarks"), _register("classmarksb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    sheet = _sheet(a["teacher_id"], cid, "worksheet", "Unit Rates", date(2026, 11, 17))
    _paper(sheet, cid, kids[1], [(3, 4)], approved=True)                          # Ava's paper is scanned
    added = httpx.post(f"{BASE}/classes/{cid}/columns", headers=_auth(a), timeout=15,
                       json={"title": "Lab", "category": "classwork", "points_possible": 10}).json()["key"]
    put = lambda t, body: httpx.put(f"{BASE}/classes/{cid}/marks/class", headers=_auth(t), json=body, timeout=15)  # noqa: E731
    r = put(a, {"column": added, "marks": [{"student_id": kids[1], "status": "score", "points": 9},
                                           {"student_id": kids[2], "status": "score", "points": 7.5},
                                           {"student_id": kids[3], "status": "excused"}]})
    assert r.status_code == 200 and r.json()["saved"] == 3, r.text
    cells = {s["class_number"]: s["cells"][added] for s in _book(a, cid, term_id="all")["students"]}
    assert cells[1]["earned"] == 9 and cells[2]["earned"] == 7.5 and cells[3] == {"state": "excused"}
    # Emptying a box clears it; a missing mark is kept.
    assert put(a, {"column": added, "marks": [{"student_id": kids[1], "status": "clear"},
                                              {"student_id": kids[2], "status": "missing"}]}).status_code == 200
    cells = {s["class_number"]: s["cells"][added] for s in _book(a, cid, term_id="all")["students"]}
    assert cells[1]["state"] == "empty" and cells[2]["state"] == "missing"
    # A typed score sets a scanned paper aside here too (Phase 149).
    sheet_key = f"s:{sheet}"
    r = put(a, {"column": sheet_key, "marks": [{"student_id": kids[2], "status": "score", "points": 4},
                                               {"student_id": kids[1], "status": "score", "points": 3.5}]})
    assert r.status_code == 200, r.text
    cells = {s["class_number"]: s["cells"][sheet_key] for s in _book(a, cid, term_id="all")["students"]}
    assert cells[1]["state"] == "typed" and cells[1]["earned"] == 3.5 and cells[1]["set_aside"]["earned"] == 3
    assert cells[2] == {"state": "typed", "earned": 4.0, "possible": 4.0}
    # Nothing is saved when one row breaks a rule: too many points, a student from elsewhere.
    r = put(a, {"column": sheet_key, "marks": [{"student_id": kids[2], "status": "score", "points": 2},
                                               {"student_id": kids[1], "status": "score", "points": 9}]})
    assert r.status_code == 422                                                    # the sheet is out of 4
    assert _student(_book(a, cid, term_id="all"), 2)["cells"][sheet_key]["earned"] == 4
    assert put(a, {"column": added, "marks": [{"student_id": kids[3], "status": "score", "points": 25}]}).status_code == 422
    other = _roster(b, _new_class(b), [(1, "Dee")])[1]
    assert put(a, {"column": added, "marks": [{"student_id": other, "status": "score", "points": 5}]}).status_code == 404
    assert put(b, {"column": added, "marks": [{"student_id": kids[3], "status": "score", "points": 5}]}).status_code in (403, 404)
