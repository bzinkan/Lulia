"""The Review list as the queue a teacher walks (Phase 191).

Brian, 2026-12-09, with 30 papers of one sheet waiting: "if i have multiple assignments to review I need to be able
to hit review or a button that takes me to review work. Right now i have to click a student to begin a review".
The list now says what is left on each paper and orders a sheet's papers by class number, as the queue does, and
the last paper of a sheet leads to the next sheet of the class with papers waiting.

Run: docker compose exec api pytest tests/test_review_queue.py -v
"""
from __future__ import annotations

import httpx
import pytest

pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from tests.test_grade_review import _papers, _patch, _post, _review, answers  # noqa: E402,F401 (answers: a fixture)
from tests.test_print_for_class import _roster  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_class, _register  # noqa: E402


def _room(name):
    a = _register(name)
    class_id = _new_class(a)
    kids = _roster(a, class_id, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    other = _new_class(a)                                  # two classes, so nothing is filed by default
    return {"a": a, "class_id": class_id, "kids": kids, "other": other}


def _listed(t, **params):
    return httpx.get(f"{API}/api/v1/submissions", headers=_auth(t), params=params, timeout=15).json()["submissions"]


def _grade(t, sid, number):
    return next(g for g in _review(t, sid)["grades"] if g["question_number"] == number)


def test_each_row_says_what_is_left_and_carries_its_class_number(answers):
    room = _room("queuerows")
    a = room["a"]
    answers.extend([{"1": "7", "2": "11", "3": "12"},           # Ava: nothing to question
                    {"1": "seven-ish", "2": "11", "3": "12"},   # Ben: question 1 nothing could mark
                    {"1": "7", "2": "11", "3": ""}])            # Cy: question 3 blank, marked 0 and flagged
    aid, _, _ = _papers(room, [1, 2, 3])
    rows = {r["student_id"]: r for r in _listed(a, assignment_id=aid)}
    ava, ben, cy = (rows[room["kids"][n]] for n in (1, 2, 3))
    assert [r["class_number"] for r in (ava, ben, cy)] == [1, 2, 3]
    assert (ava["review_state"], ava["open_questions"], ava["check_questions"]) == ("ready", [], [])
    assert (ben["review_state"], ben["open_questions"], ben["check_questions"]) == ("needs_you", [1], [])
    assert (cy["review_state"], cy["open_questions"], cy["check_questions"]) == ("needs_you", [], [3])

    # A mark from the teacher settles a question, and the row stops naming it.
    assert _patch(a, _grade(a, ben["submission_id"], 1)["grade_id"], points_earned=1).status_code == 200
    assert _patch(a, _grade(a, cy["submission_id"], 3)["grade_id"], points_earned=0).status_code == 200
    rows = {r["student_id"]: r for r in _listed(a, assignment_id=aid)}
    assert rows[room["kids"][2]]["open_questions"] == [] and rows[room["kids"][3]]["check_questions"] == []
    assert {r["review_state"] for r in rows.values()} == {"ready", "needs_you"}       # waiting until approved


def test_the_last_paper_of_a_sheet_leads_to_the_next_sheet_waiting(answers):
    room = _room("queuesheets")
    a = room["a"]
    older, _, older_copies = _papers(room, [1])
    newer, _, newer_copies = _papers(room, [1, 2])
    # The other class's sheet is the newest of all, and is never offered here: a class is its own (decision 64).
    _roster(a, room["other"], [(1, "Dee")])
    elsewhere, _, _ = _papers({**room, "class_id": room["other"]}, [1])

    alone = older_copies[0]["submission_id"]
    by_kid = {c["student_id"]: c["submission_id"] for c in newer_copies}
    ava, ben = by_kid[room["kids"][1]], by_kid[room["kids"][2]]

    view = _review(a, alone)
    assert view["next_id"] is None                                      # the only paper of its sheet
    assert view["next_sheet"] == {"assignment_id": newer, "title": view["next_sheet"]["title"],
                                  "waiting": 2, "first_id": ava}
    assert _review(a, ava)["next_sheet"]["assignment_id"] == older

    # Finish the newer sheet: its last paper says it is done and leads to the older one.
    for sid in (ava, ben):
        assert _post(a, f"submissions/{sid}/approve").status_code == 200
    done = _review(a, ben)
    assert (done["review_state"], done["next_id"], done["waiting"]) == ("approved", None, 0)
    assert done["next_sheet"]["assignment_id"] == older and done["next_sheet"]["first_id"] == alone

    # Nothing left in the class: no next sheet, though the other class still has a paper waiting.
    assert _post(a, f"submissions/{alone}/approve").status_code == 200
    assert _review(a, alone)["next_sheet"] is None
    assert [r["review_state"] for r in _listed(a, assignment_id=elsewhere)] == ["ready"]
