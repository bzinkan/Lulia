"""Comments for the student on a marked paper (Phase 137).

Brian asked for a comment under each wrong or part-credit answer, written for a child at that grade, with the teacher
free to make one or not: a class switch, a box the teacher writes in or clears, and Lulia's drafts only when the
teacher presses Draft comments. A comment is written for one mark; when the mark changes, Lulia's draft goes and the
teacher's own is flagged.

Run: docker compose exec api pytest tests/test_paper_comments.py -v
"""
from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from src.lms_agents.tools import paper_comments as pc

# ---------------------------------------------------------------------------
# 1. What is shown, and what may be drafted (no database)
# ---------------------------------------------------------------------------
WRONG = {"points_earned": Decimal("0.00"), "points_possible": Decimal("1"), "student_response": "5/16",
         "correct_answer": "5/8", "decided_by": "rules", "question_number": 1, "student_name": "Ava Ruiz",
         "reason": "5/16 is not 5/8."}


def _with(comment, by, row=WRONG, **changes):
    row = {**row, **changes}
    return {**row, "comment": comment, "comment_by": by,
            "comment_basis": pc.basis(WRONG["points_earned"], WRONG["student_response"], WRONG["correct_answer"])}


def test_a_comment_belongs_to_the_mark_it_was_written_for():
    assert pc.basis(Decimal("1.00"), "5/16 ", "5/8") == pc.basis(1.0, "5/16", "5/8")
    assert pc.basis(0, "5/16", "5/8") != pc.basis(1, "5/16", "5/8")
    assert pc.basis(0, "5/16", "5/8") != pc.basis(0, "5/15", "5/8")
    assert pc.basis(0, "5/16", "5/8") != pc.basis(0, "5/16", "10/16")          # a fixed key

    assert pc.view(_with("Add only the tops.", "lulia")) == {
        "comment": "Add only the tops.", "comment_by": "lulia", "comment_stale": False}
    # The teacher gave full marks after all: Lulia's draft no longer fits and is not shown.
    assert pc.view(_with("Add only the tops.", "lulia", points_earned=1))["comment"] is None
    # The teacher's own comment stays, flagged for a look.
    mine = pc.view(_with("See me about this one.", "teacher", points_earned=1))
    assert (mine["comment"], mine["comment_by"], mine["comment_stale"]) == ("See me about this one.", "teacher", True)
    assert pc.view({**WRONG, "comment": "   "})["comment"] is None


def test_only_settled_answers_that_lost_points_and_have_no_comment_are_drafted():
    assert pc.wants_draft(WRONG)
    assert not pc.wants_draft({**WRONG, "points_earned": 1})                       # right
    assert not pc.wants_draft({**WRONG, "student_response": "  "})                 # blank
    assert not pc.wants_draft({**WRONG, "decided_by": "none"})                     # still waits for the teacher
    assert not pc.wants_draft(_with("Add only the tops.", "lulia"))                # has one
    assert pc.wants_draft(_with("Add only the tops.", "lulia", student_response="5/12"))      # Lulia's, gone stale
    assert not pc.wants_draft(_with("Mine.", "teacher", student_response="5/12"))  # the teacher's is never written over
    assert pc.wants_draft({**WRONG, "points_earned": Decimal("1"), "points_possible": Decimal("2")})   # part credit


def test_the_same_answer_with_the_same_mark_gets_one_comment_and_no_name():
    rows = [
        {**WRONG, "grade_id": "g1", "student_response": "5/16", "student_name": "Ava Ruiz"},
        {**WRONG, "grade_id": "g2", "student_response": "5/16.", "student_name": "Ben Ode"},
        {**WRONG, "grade_id": "g3", "student_response": "Ava says 5/16", "student_name": "Ava Ruiz"},
        {**WRONG, "grade_id": "g4", "student_response": "5/16", "points_earned": Decimal("0.5"), "student_name": "Cy"},
        {**WRONG, "grade_id": "g5", "question_number": 2, "student_response": "5/16", "student_name": "Cy"},
    ]
    groups = pc.group_answers(rows)
    assert [(g["n"], g["answer"], sorted(r["grade_id"] for r in g["rows"])) for g in groups] == [
        (1, "5/16", ["g1", "g2"]), (1, "[name] says 5/16", ["g3"]), (1, "5/16", ["g4"]), (2, "5/16", ["g5"])]


def test_a_draft_that_names_someone_or_talks_about_marking_is_not_used():
    assert pc.clean_comment('"When the bottoms match, add only the tops."') == "When the bottoms match, add only the tops."
    assert pc.clean_comment("Comment: Line up the tens.") == "Line up the tens."
    for bad in ("Ask STUDENT_1_4 how they did it.", "Good try, [name].", "The answer key says 5/8.",
                "The AI could not tell.", "Your handwriting was hard to read.", "", "word " * 31):
        assert pc.clean_comment(bad) is None, bad
    assert pc._reply_comments('Sure! {"comments": [{"id": "1", "comment": "Add the tops."}, {"id": 2}]}') == {
        "1": "Add the tops.", "2": ""}
    assert pc._reply_comments("no json") == {} and pc._reply_comments('{"comments": "x"}') == {}
    assert pc._reader("5") == "a grade 5 child" and pc._reader("K") == "a kindergarten child" and pc._reader(None) == "a child"


# ---------------------------------------------------------------------------
# 2. A stack, end to end (database, a stand-in for the model)
# ---------------------------------------------------------------------------
pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from psycopg2.extras import RealDictCursor  # noqa: E402

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import grade_review  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from tests.test_grade_review import _papers, _review  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_class, _register  # noqa: E402


class FakeModel:
    """Answers every item with a comment built from its id; remembers what it was sent."""

    def __init__(self, reply=None):
        self.sent: list[dict] = []
        self.reply = reply
        self.messages = self

    def create(self, **kw):
        self.sent.append(kw)
        items = json.loads(kw["messages"][0]["content"])["items"]
        comments = self.reply(items) if self.reply else [
            {"id": i["id"], "comment": f"Look at question again: you wrote {i['child_wrote']}."} for i in items]
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"comments": comments}))])


@pytest.fixture(scope="module")
def room():
    a = _register("comments")
    class_id = _new_class(a)
    kids = _roster(a, class_id, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    _new_class(a)
    return {"a": a, "b": _register("commentsb"), "class_id": class_id, "kids": kids}


@pytest.fixture
def answers(monkeypatch):
    script: list[dict] = []

    def fake(pages, questions):
        read = script.pop(0) if script else {"1": "7", "2": "11", "3": "12"}
        return {"responses": read, "confidence": {k: 0.95 for k in read}, "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    monkeypatch.setattr(grading_crew, "judge_class", lambda items, **kw: {})
    return script


def _grade_id(submission_id, n):
    return _sql("SELECT grade_id::text FROM grades WHERE submission_id = %s::uuid AND question_number = %s",
                submission_id, n)[0][0]


def _draft(submission_id, teacher_id, model):
    conn = get_connection()
    try:
        return pc.draft_for_stack(conn, submission_id, teacher_id, client=model)
    finally:
        conn.close()


def _put(t, path, **body):
    return httpx.put(f"{API}/api/v1/{path}", headers=_auth(t), json=body, timeout=15)


def _by_question(paper):
    return {g["question_number"]: g for g in paper["grades"]}


def test_draft_comments_fills_empty_boxes_once_for_the_same_mistake(room, answers):
    a = room["a"]
    # Ava and Ben both wrote 8 for 3 + 4; Ben wrote Ava's name into question 2; Cy got all of it right.
    answers += [{"1": "8", "2": "11", "3": "12"}, {"1": "8", "2": "Ava said 10", "3": "12"}, {"1": "7", "2": "11", "3": "12"}]
    _, _, copies = _papers(room, [1, 2, 3])
    by_kid = {c["student_id"]: c["submission_id"] for c in copies}
    ava, ben, cy = (by_kid[room["kids"][n]] for n in (1, 2, 3))
    _sql("UPDATE grades SET decided_by = 'rules', points_earned = 0, needs_review = false "
         "WHERE submission_id = %s::uuid AND question_number = 2 RETURNING 1", ben)     # a settled wrong mark

    paper = _review(a, ava)
    assert paper["comments"] == {"on": True, "class_id": room["class_id"]}
    assert all(g["comment"] is None for g in paper["grades"])        # nothing is drafted until the teacher asks

    # The teacher writes their own on Ben's question 1 first; a draft never replaces it.
    r = _put(a, f"grades/{_grade_id(ben, 1)}/comment", comment="  Count on from 3:  4, 5, 6, 7. ")
    assert r.status_code == 200 and r.json()["comment"] == "Count on from 3: 4, 5, 6, 7." and r.json()["comment_by"] == "teacher"

    model = FakeModel()
    out = _draft(ava, a["teacher_id"], model)
    assert len(model.sent) == 1
    sent = model.sent[0]["messages"][0]["content"]
    assert "Ava" not in sent and "Ben" not in sent and "STUDENT_" in sent      # the name in an answer left as a token
    assert "a grade" in model.sent[0]["system"] or "a child" in model.sent[0]["system"]
    items = json.loads(sent)["items"]
    assert len(items) == 2 and "8" in [i["child_wrote"] for i in items]
    assert any(i["child_wrote"].startswith("STUDENT_") and i["child_wrote"].endswith(" said 10") for i in items)
    # Ava's 8 drafted; Ben's 8 kept the teacher's; Ben's question 2 came back with a token, so it is left for the teacher.
    assert (out["groups"], out["drafted"], out["papers"]) == (2, 1, 1)
    assert out["left"] == 1

    ava_q = _by_question(_review(a, ava))
    assert ava_q[1]["comment"] == "Look at question again: you wrote 8." and ava_q[1]["comment_by"] == "lulia"
    assert ava_q[2]["comment"] is None and ava_q[3]["comment"] is None              # right answers get none
    ben_q = _by_question(_review(a, ben))
    assert ben_q[1]["comment"] == "Count on from 3: 4, 5, 6, 7." and ben_q[1]["comment_by"] == "teacher"
    assert ben_q[2]["comment"] is None
    assert all(g["comment"] is None for g in _review(a, cy)["grades"])

    # Pressing it again changes nothing that has a comment.
    again = FakeModel()
    assert _draft(ava, a["teacher_id"], again)["drafted"] == 0
    assert all("you wrote 8" not in json.dumps(kw) for kw in again.sent)


def test_a_changed_mark_takes_lulias_draft_away_and_flags_the_teachers(room, answers):
    a = room["a"]
    answers += [{"1": "8", "2": "10", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    sid = copy["submission_id"]
    _draft(sid, a["teacher_id"], FakeModel())
    assert _by_question(_review(a, sid))[1]["comment_by"] == "lulia"
    _put(a, f"grades/{_grade_id(sid, 2)}/comment", comment="Count on from 9.")

    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        grade_review.change_grade(cur, _grade_id(sid, 1), points=1)        # the teacher gives question 1 full marks
        grade_review.change_grade(cur, _grade_id(sid, 2), read="11")       # and corrects what Lulia read on 2
        conn.commit()
    finally:
        cur.close()
        conn.close()
    q = _by_question(_review(a, sid))
    assert q[1]["comment"] is None                                          # Lulia's draft no longer fits
    assert q[2]["comment"] == "Count on from 9." and q[2]["comment_stale"] is True
    r = _put(a, f"grades/{_grade_id(sid, 2)}/comment", comment="Count on from 9.")      # "It still fits"
    assert r.json()["comment_stale"] is False
    assert _put(a, f"grades/{_grade_id(sid, 2)}/comment", comment="").json()["comment"] is None
    assert _sql("SELECT comment, comment_by FROM grades WHERE grade_id = %s::uuid", _grade_id(sid, 2))[0] == (None, None)


def test_part_credit_is_drafted_and_the_model_may_leave_one_empty(room, answers):
    a = room["a"]
    answers += [{"1": "6", "2": "10", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    sid = copy["submission_id"]
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        grade_review.change_grade(cur, _grade_id(sid, 3), points=1)        # question 3 is worth 2: half marks
        conn.commit()
    finally:
        cur.close()
        conn.close()

    def reply(items):
        return [{"id": i["id"], "comment": "" if i["child_wrote"] == "6" else f"Got {i['got']} of {i['points']}."}
                for i in items]

    out = _draft(sid, a["teacher_id"], FakeModel(reply))
    assert (out["drafted"], out["left"]) == (2, 1)
    q = _by_question(_review(a, sid))
    assert q[1]["comment"] is None and q[2]["comment"] == "Got 0 of 1." and q[3]["comment"] == "Got 1 of 2."


def test_comments_can_be_turned_off_for_a_class(room, answers):
    a, b = room["a"], room["b"]
    answers += [{"1": "8", "2": "11", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    sid = copy["submission_id"]
    assert _put(b, f"gradebook/classes/{room['class_id']}/paper-comments", on=False).status_code in (403, 404)
    assert _put(b, f"grades/{_grade_id(sid, 1)}/comment", comment="Hi").status_code in (403, 404)
    assert httpx.post(f"{API}/api/v1/submissions/{sid}/comments/draft", headers=_auth(b), timeout=15).status_code in (403, 404)

    r = _put(a, f"gradebook/classes/{room['class_id']}/paper-comments", on=False)
    assert r.status_code == 200 and r.json()["on"] is False
    try:
        assert _review(a, sid)["comments"]["on"] is False
        assert _put(a, f"grades/{_grade_id(sid, 1)}/comment", comment="Hi").status_code == 409
        assert httpx.post(f"{API}/api/v1/submissions/{sid}/comments/draft", headers=_auth(a), timeout=15).status_code == 409
        with pytest.raises(PermissionError):
            _draft(sid, a["teacher_id"], FakeModel())
        # The gradebook's settings window carries the same switch.
        r = _put(a, f"gradebook/classes/{room['class_id']}/settings", paper_comments=True, suggest_comments=True)
        assert r.status_code == 200 and r.json()["paper_comments"] is True
        assert _review(a, sid)["comments"]["on"] is True
        assert _put(a, f"gradebook/classes/{room['class_id']}/settings", paper_comments=False).json()["paper_comments"] is False
    finally:
        assert _put(a, f"gradebook/classes/{room['class_id']}/paper-comments", on=True).json()["on"] is True
    assert _review(a, sid)["comments"]["on"] is True


def test_a_comment_has_a_limit_and_the_reason_stays_the_teachers(room, answers):
    a = room["a"]
    answers += [{"1": "8", "2": "11", "3": "12"}]
    _, _, (copy,) = _papers(room, [1])
    sid = copy["submission_id"]
    assert _put(a, f"grades/{_grade_id(sid, 1)}/comment", comment="x" * 401).status_code == 422
    model = FakeModel()
    _draft(sid, a["teacher_id"], model)
    reason, comment = _sql("SELECT reason, comment FROM grades WHERE grade_id = %s::uuid", _grade_id(sid, 1))[0]
    assert comment and comment != reason                                 # the reason stays the teacher's
