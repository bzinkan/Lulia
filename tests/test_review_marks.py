"""Reviewing a stack: how far through it the teacher is, which questions are left, and a fixed key or a corrected
reading that marks itself (Phase 136).

Brian, reviewing his first real stack: he wanted "13 of 20 reviewed", the question numbers behind "1 answer still
needs your mark", and after fixing question 4's key, the papers marked again without his having to mark each one.

Run: docker compose exec api pytest tests/test_review_marks.py -v
"""
from __future__ import annotations

import pytest

pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from psycopg2.extras import RealDictCursor  # noqa: E402

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import grade_review  # noqa: E402
from src.lms_agents.tools.answer_rules import key_numbers, score_answer  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from tests.test_grade_review import _papers, _post, _review  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import _new_class, _register  # noqa: E402

BOOK = "Maya read 3/12 of a book Monday and 5/12 Tuesday. How much did she read in all?"


def _score(key, read, alternatives=()):
    return score_answer({"question_text": BOOK}, {"correct_answer": key, "acceptable_alternatives": list(alternatives)}, read)


# ---------------------------------------------------------------------------
# 1. A key that says a number and then words, or two numbers
# ---------------------------------------------------------------------------
def test_a_key_with_words_after_its_number_is_marked_by_rule():
    assert [str(n.value) for _, n in key_numbers("8/12 of the book")] == ["2/3"]
    assert [t for t, _ in key_numbers("8/12 or 2/3")] == ["8/12", "2/3"]
    assert [t for t, _ in key_numbers("8/12 = 2/3")] == ["8/12", "2/3"]
    assert key_numbers("x = 4")[0][1].value == 4
    assert key_numbers("3 groups of 4") == [] and key_numbers("Because the parts are the same size") == []
    right = _score("8/12 of the book", "8/12")
    assert (right["share"], right["decided_by"], right["needs_review"]) == (1.0, "rules", False)
    other_form = _score("8/12 of the book", "2/3")
    assert (other_form["share"], other_form["needs_review"]) == (1.0, True)          # the right value, another form
    assert _score("8/12 or 2/3", "2/3")["needs_review"] is False                    # the teacher accepted both
    assert _score("8/12 of the book", "3/12 + 5/12 = 8/12 = 2/3")["share"] == 1.0
    assert _score("8/12 of the book", "7/12")["share"] == 0.0


# ---------------------------------------------------------------------------
# 2. The page says which questions and how far through the stack
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def room():
    a = _register("marks")
    class_id = _new_class(a)
    kids = _roster(a, class_id, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    _new_class(a)
    return {"a": a, "b": _register("marksb"), "class_id": class_id, "kids": kids}


@pytest.fixture
def answers(monkeypatch):
    script: list[dict] = []

    def fake(pages, questions):
        read = script.pop(0) if script else {"1": "7", "2": "11", "3": "12"}
        return {"responses": read, "confidence": {k: 0.95 for k in read}, "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    monkeypatch.setattr(grading_crew, "judge_class", lambda items, **kw: {})       # no judge: what is left stays open
    return script


def test_the_banner_names_the_questions_and_the_page_counts_the_stack(room, answers):
    a = room["a"]
    answers += [{"1": "7", "2": "about eleven I think", "3": "twelve-ish"}, {"1": "7", "2": "11", "3": "12"}]
    _, _, copies = _papers(room, [1, 2])
    ava = next(c for c in copies if c["student_id"] == room["kids"][1])
    ben = next(c for c in copies if c["student_id"] == room["kids"][2])
    paper = _review(a, ava["submission_id"])
    assert paper["open_questions"] == [2, 3]
    assert "Questions 2 and 3 still need your mark." in paper["blockers"]
    assert paper["progress"] == {"reviewed": 0, "papers": 2}
    assert _post(a, f"submissions/{ben['submission_id']}/approve").status_code == 200
    assert _review(a, ava["submission_id"])["progress"] == {"reviewed": 1, "papers": 2}
    assert grade_review.numbers_words([4]) == "Question 4"
    assert grade_review.numbers_words([2, 4, 7]) == "Questions 2, 4 and 7"


# ---------------------------------------------------------------------------
# 3. A fixed key and a corrected reading mark themselves
# ---------------------------------------------------------------------------
def _cursor():
    conn = get_connection()
    return conn, conn.cursor(cursor_factory=RealDictCursor)


def test_a_fixed_key_marks_the_waiting_papers_with_the_judge(room, answers, monkeypatch):
    answers += [{"1": "7", "2": "nine and two make eleven", "3": "12"}, {"1": "7", "2": "11", "3": "12"},
                {"1": "7", "2": "9 + 2 = 10", "3": "12"}]
    aid, _, copies = _papers(room, [1, 2, 3])
    by_kid = {c["student_id"]: c["submission_id"] for c in copies}
    ava, ben, cy = (by_kid[room["kids"][n]] for n in (1, 2, 3))
    _sql("UPDATE grades SET points_earned = 1, teacher_override = true, decided_by = 'teacher' "
         "WHERE submission_id = %s::uuid AND question_number = 2 RETURNING 1", cy)      # Cy's mark is the teacher's
    conn, cur = _cursor()
    try:
        out = grade_review.fix_key(cur, aid, 2, "11 in all")
        conn.commit()
    finally:
        cur.close()
        conn.close()
    assert (out["rescored"], out["kept_your_marks"]) == (2, 1)
    assert [p["submission_id"] for p in out["pending"]] == [ava]        # only what the rules could not settle
    assert out["pending"][0]["key"] == "11 in all" and out["pending"][0]["student_answer"] == "nine and two make eleven"
    seen = []

    def fake_judge(items, **kw):
        seen.append(items)
        return {i["key"]: {"share": 1.0, "reason": "Says 11, as the key does.", "sure": True} for i in items}

    monkeypatch.setattr(grading_crew, "judge_class", fake_judge)
    assert grading_crew.judge_stack(out["pending"]) == 1
    row = _sql("SELECT decided_by, points_earned, needs_review FROM grades WHERE submission_id = %s::uuid "
               "AND question_number = 2", ava)[0]
    assert (row[0], float(row[1]), row[2]) == ("model", 1.0, False)
    paper = _review(room["a"], ava)
    assert paper["blockers"] == [] and paper["review_state"] == "ready" and paper["open_questions"] == []
    assert _sql("SELECT decided_by FROM grades WHERE submission_id = %s::uuid AND question_number = 2", cy)[0][0] == "teacher"
    assert _review(room["a"], ben)["review_state"] == "ready"


def test_a_paper_with_a_missing_page_still_goes_to_the_teacher_after_the_judge(room, answers, monkeypatch):
    answers += [{"1": "7", "2": "nine and two", "3": "12"}]
    aid, _, (copy,) = _papers(room, [1])
    _sql("UPDATE scan_pages SET note = 'Missing page 2.' WHERE submission_id = %s::uuid RETURNING 1", copy["submission_id"])
    conn, cur = _cursor()
    try:
        out = grade_review.fix_key(cur, aid, 2, "11 in all")
        conn.commit()
    finally:
        cur.close()
        conn.close()
    assert out["pending"][0]["forced"] is True
    monkeypatch.setattr(grading_crew, "judge_class",
                        lambda items, **kw: {i["key"]: {"share": 1.0, "reason": "", "sure": True} for i in items})
    grading_crew.judge_stack(out["pending"])
    assert _review(room["a"], copy["submission_id"])["review_state"] == "needs_you"


def test_a_corrected_reading_the_rules_cannot_mark_goes_to_the_judge(room, answers, monkeypatch):
    answers += [{"1": "7", "2": "1l", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    grade_id = _sql("SELECT grade_id::text FROM grades WHERE submission_id = %s::uuid AND question_number = 2",
                    copy["submission_id"])[0][0]
    conn, cur = _cursor()
    try:
        plain = grade_review.change_grade(cur, grade_id, read="11")             # a number: the rules settle it
        assert (plain["decided_by"], plain["pending"]) == ("teacher", [])
        out = grade_review.change_grade(cur, grade_id, read="eleven altogether")
        conn.commit()
    finally:
        cur.close()
        conn.close()
    assert out["decided_by"] == "none" and len(out["pending"]) == 1
    monkeypatch.setattr(grading_crew, "judge_class",
                        lambda items, **kw: {i["key"]: {"share": 1.0, "reason": "Eleven, as the key says.", "sure": True}
                                             for i in items})
    grading_crew.judge_stack(out["pending"])
    row = _sql("SELECT decided_by, points_earned, student_response FROM grades WHERE grade_id = %s::uuid", grade_id)[0]
    assert (row[0], float(row[1]), row[2]) == ("model", 1.0, "eleven altogether")


def test_marking_a_waiting_question_with_the_number_already_shown_counts(room, answers):
    """Brian pressed None on a question waiting at 0, and the paper still could not be approved."""
    answers += [{"1": "7", "2": "about eleven I think", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    grade_id = _sql("SELECT grade_id::text FROM grades WHERE submission_id = %s::uuid AND question_number = 2",
                    copy["submission_id"])[0][0]
    import httpx
    from tests.test_scan_batches import API, _auth
    r = httpx.patch(f"{API}/api/v1/grades/{grade_id}", headers=_auth(room["a"]), json={"points_earned": 0}, timeout=15)
    assert r.status_code == 200 and r.json()["decided_by"] == "teacher" and r.json()["reason"] == "You marked this."
    paper = _review(room["a"], copy["submission_id"])
    assert paper["blockers"] == [] and paper["open_questions"] == []
    assert _post(room["a"], f"submissions/{copy['submission_id']}/approve").status_code == 200
