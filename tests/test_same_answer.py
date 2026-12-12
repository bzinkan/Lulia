"""Teacher-directed group marks through the normal grading API."""
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx

from src.lms_agents.tools import slide_answers
from tests.test_grade_review import _mastery, _patch, _post, _review
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register


def _draft(assignment, cls, student, answer, *, method="scan_batch", confidence=0.99, work=None, notes=None):
    responses = {"3": answer}
    if work is not None:
        responses["work"] = {"3": work}
    if notes:
        responses["notes"] = {"3": notes}
    sid, gid = str(uuid4()), str(uuid4())
    _sql(
        """INSERT INTO submissions (submission_id, assignment_id, class_id, student_id, submission_method,
                                    ocr_responses, status, flagged_questions)
           VALUES (%s, %s, %s, %s, %s, %s, 'needs_review', '[3]')""",
        sid, assignment, cls, student, method, json.dumps(responses),
    )
    _sql(
        """INSERT INTO grades (grade_id, submission_id, question_number, student_response, correct_answer,
                              points_earned, points_possible, ai_points, decided_by, needs_review, read_confidence,
                              reason, feedback)
           VALUES (%s, %s, 3, %s, '12', 1, 2, 1, 'rules', true, %s, 'Check this answer.', 'Check this answer.')""",
        gid, sid, answer, confidence,
    )
    return sid, gid


def _view(t, assignment, cls):
    response = httpx.get(f"{API}/api/v1/review-questions/{assignment}", headers=_auth(t),
                         params={"class_id": cls}, timeout=15)
    response.raise_for_status()
    return response.json()


def _mark(t, gid, preview, *, points=2, mode="group", spread_id=None):
    return _post(t, f"grades/{gid}/same", json={"mode": mode, "points": points, "preview": preview,
                                               "spread_id": spread_id or str(uuid4())})


def _undo(t, spread):
    return _post(t, f"grade-spreads/{spread}/undo")


def _setup(suffix, names):
    teacher = _register(suffix)
    cls = _new_class(teacher)
    kids = _roster(teacher, cls, list(enumerate(names, start=1)))
    assignment = _new_assignment(teacher["teacher_id"], cls)
    return teacher, cls, kids, assignment


def test_reuse_a_paper_mark_keeps_the_anchor_and_later_teacher_marks():
    t, cls, kids, assignment = _setup("spreadpaper", ["Ava", "Ben", "Cy", "Dee", "El", "Flo"])
    other = _new_class(t)
    outsider = _register("spreadoutsider")
    a, ga = _draft(assignment, cls, kids[1], "Twelve cats")
    b, gb = _draft(assignment, None, kids[2], "twelve   cats")
    c, gc = _draft(assignment, cls, kids[3], "Twelve cats")
    _sql(
        """INSERT INTO grades (submission_id, question_number, points_earned, points_possible,
                              decided_by, teacher_override, needs_review)
           VALUES (%s, 1, 1, 1, 'rules', true, true)""",
        c,
    )
    d, gd = _draft(assignment, cls, kids[4], "Twelve cats")
    e, _ = _draft(assignment, cls, kids[5], "Twelve cats", confidence=0.5)
    f, _ = _draft(assignment, cls, kids[6], "Twelve cats")
    outside, _ = _draft(assignment, other, None, "Twelve cats")

    assert _post(t, f"submissions/{f}/approve").status_code == 200
    assert _patch(t, gd, points_earned=0).status_code == 200
    assert _patch(t, ga, points_earned=2).status_code == 200
    draft = _review(t, a)
    assert draft["review_state"] == "needs_you"
    same = draft["grades"][0]["same"]
    assert {p["submission_id"] for p in same["papers"]} == {b, c}
    assert same["kept_yours"] == same["unsure"] == 1
    assert _mark(outsider, ga, same["preview"], mode="paper").status_code == 404

    # A write that leaves the visible mark identical still invalidates the preview.
    _sql("UPDATE grades SET points_earned = points_earned WHERE grade_id = %s", gb)
    assert _mark(t, ga, same["preview"], mode="paper").status_code == 409
    same = _review(t, a)["grades"][0]["same"]
    spread_id = str(uuid4())
    result = _mark(t, ga, same["preview"], mode="paper", spread_id=spread_id)
    assert result.status_code == 200, result.text
    assert (result.json()["changed"], result.json()["ready_now"]) == (2, 1)
    assert _review(t, c)["review_state"] == "needs_you"
    assert _mark(t, ga, same["preview"], mode="paper", spread_id=spread_id).json() == result.json()
    assert _undo(outsider, spread_id).status_code == 404
    assert _mastery(b) == _mastery(c) == []
    assert _review(t, b)["grades"][0]["ai_points"] == 1
    assert _review(t, d)["grades"][0]["points_earned"] == 0
    assert _review(t, e)["grades"][0]["points_earned"] == 1
    assert _review(t, f)["grades"][0]["points_earned"] == 1
    assert _review(t, outside)["grades"][0]["points_earned"] == 1

    assert _patch(t, gc, points_earned=2).status_code == 200
    assert _undo(t, spread_id).json() == {"restored": 1, "skipped": 1}
    assert _undo(t, spread_id).json() == {"restored": 1, "skipped": 1}
    assert _review(t, b)["review_state"] == "needs_you"
    assert _review(t, b)["grades"][0]["reason"] == "Check this answer."
    assert next(g for g in _review(t, c)["grades"] if g["question_number"] == 3)["points_earned"] == 2
    assert _review(t, a)["grades"][0]["points_earned"] == 2


def test_question_groups_compare_work_blanks_and_literal_notation():
    names = ["Ava", "Ben", "Cy", "Dee", "El", "Flo", "Gia", "Hal", "Ivy", "Jay", "Kai", "Lou"]
    t, cls, kids, assignment = _setup("spreadgroups", names)
    answers = [
        ("14/24", ["3/4 - 1/6"], []), ("14 / 24", ["3/4-1/6"], []),
        ("14/24", ["18/24 - 4/24"], []), ("7/12", ["3/4 - 1/6"], []),
        ("", [], []), (" ", [], []), ("", [], [slide_answers.PICTURE_ONLY]),
        ("5!", [], []), ("5", [], []), ("", [], []), ("14/24", ["3/4 - 1/6"], [slide_answers.OUTSIDE]),
    ]
    drafts = [
        _draft(assignment, cls, kids[i], answer, method="scan_batch" if i == 10 else "classroom_slides",
               confidence=None, work=work, notes=notes)
        for i, (answer, work, notes) in enumerate(answers, start=1)
    ]
    data = _view(t, assignment, cls)
    question = data["questions"][0]
    assert data["waiting"] == 11 and data["marks_left"] == 6 and data["answers"] == 8
    assert len(question["on_paper"]) == 3
    assert sorted(len(group["papers"]) for group in question["groups"]) == [1, 1, 1, 1, 2, 2]
    group = next(g for g in question["groups"] if g["anchor"] == drafts[0][1])
    result = _mark(t, group["anchor"], group["preview"])
    assert result.status_code == 200, result.text
    spread_id = result.json()["spread_id"]
    view = _view(t, assignment, cls)
    assert view["marks_given"] == 1 and view["marks_left"] == 5
    assert set(view["ready"]) == {drafts[0][0], drafts[1][0]}

    # A corrected reading can still be flagged even though it carries a teacher override.
    # The paper was ready in the browser, then flagged before the teacher approved.
    _sql("UPDATE grades SET needs_review = true WHERE grade_id = %s", drafts[1][1])
    bulk = _post(t, "submissions/approve", json={"submission_ids": view["ready"]})
    assert bulk.json()["approved"] == [drafts[0][0]]
    assert bulk.json()["skipped"][0]["submission_id"] == drafts[1][0]
    assert _undo(t, spread_id).json() == {"restored": 0, "skipped": 2}


def test_approval_and_same_answer_apply_serialize():
    t, cls, kids, assignment = _setup("spreadrace", ["Ava", "Ben"])
    a, ga = _draft(assignment, cls, kids[1], "12")
    b, _ = _draft(assignment, cls, kids[2], "12")
    group = _view(t, assignment, cls)["questions"][0]["groups"][0]
    assert group["anchor"] == ga
    with ThreadPoolExecutor(max_workers=2) as executor:
        approval = executor.submit(_post, t, f"submissions/{b}/approve")
        spread = executor.submit(_mark, t, ga, group["preview"])
    assert approval.result().status_code == 200
    assert spread.result().status_code in (200, 409)
    if spread.result().status_code == 200:
        assert _undo(t, spread.result().json()["spread_id"]).json() == {"restored": 1, "skipped": 1}
    assert _review(t, b)["review_state"] == "approved"
    assert _review(t, a)["review_state"] == "needs_you"
