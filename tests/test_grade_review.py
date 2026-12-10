"""A grade is a draft until the teacher approves it (Phase 55)."""
from __future__ import annotations

import httpx
import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import grade_review  # noqa: E402
from tests.test_print_for_class import _master, _roster, _sql, _stack, _view  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register, _scan  # noqa: E402


@pytest.fixture(scope="module")
def room():
    a, b = _register("reviewa"), _register("reviewb")
    class_id = _new_class(a)
    kids = _roster(a, class_id, [(1, "Ava"), (2, "Ben"), (3, "Cy")])
    _new_class(a)                                       # two classes, so nothing is filed by default
    return {"a": a, "b": b, "class_id": class_id, "kids": kids}


@pytest.fixture
def answers(monkeypatch):
    """What the reader "sees" on each copy, in stack order."""
    script: list[dict] = []

    def fake(pages, questions):
        read = script.pop(0) if script else {"1": "7", "2": "11", "3": "12"}
        return {"responses": read, "confidence": {k: 0.9 for k in read}, "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    monkeypatch.setattr(grading_crew, "judge_answers", lambda *a, **k: {})
    return script


def _papers(room, numbers):
    a = room["a"]
    aid = _new_assignment(a["teacher_id"], room["class_id"])
    doc = _master(a, aid, room["class_id"])
    stack = []
    for number in numbers:
        stack += [_scan(doc[0], number=number), _scan(doc[1])]
    batch, _ = _stack(a, stack)
    return aid, batch, _view(a, batch)["copies"]


def _review(t, sid):
    return httpx.get(f"{API}/api/v1/submissions/{sid}/review", headers=_auth(t), timeout=15).json()


def _post(t, path, **kw):
    return httpx.post(f"{API}/api/v1/{path}", headers=_auth(t), timeout=15, **kw)


def _patch(t, grade_id, **body):
    return httpx.patch(f"{API}/api/v1/grades/{grade_id}", headers=_auth(t), json=body, timeout=15)


def _mastery(sid):
    return _sql("SELECT correct_questions, total_questions FROM student_mastery WHERE submission_id = %s::uuid", sid)


def test_nothing_counts_until_the_teacher_approves(room, answers):
    a = room["a"]
    _, _, copies = _papers(room, [1])
    sid = copies[0]["submission_id"]
    assert copies[0]["review_state"] == "ready" and _mastery(sid) == []
    assert _post(a, f"submissions/{sid}/approve").json()["review_state"] == "approved"
    assert _mastery(sid) == [(3, 3)]
    assert _post(a, f"submissions/{sid}/approve").json()["already"] is True and _mastery(sid) == [(3, 3)]
    assert _post(a, f"submissions/{sid}/reopen").json()["review_state"] == "ready"
    assert _mastery(sid) == []


def test_the_review_shows_the_pages_the_reading_the_key_and_the_reason(room, answers):
    a = room["a"]
    answers.append({"1": "7", "2": "9", "3": ""})
    _, _, copies = _papers(room, [2])
    view = _review(a, copies[0]["submission_id"])
    assert view["review_state"] == "needs_you" and len(view["pages"]) == 2 and view["student_name"].startswith("Ben")
    by_n = {g["question_number"]: g for g in view["grades"]}
    assert by_n[2]["student_response"] == "9" and by_n[2]["correct_answer"] == "11" and "key is 11" in by_n[2]["reason"]
    assert by_n[3]["needs_review"] and "no answer" in by_n[3]["reason"] and by_n[1]["question_text"] == "3 + 4"
    assert view["earned"] == 1 and view["possible"] == 4 and view["waiting"] >= 1


def test_a_changed_mark_stays_in_range_keeps_the_first_score_and_moves_mastery(room, answers):
    a = room["a"]
    answers.append({"1": "7", "2": "9", "3": "12"})
    _, _, copies = _papers(room, [3])
    sid = copies[0]["submission_id"]
    q2 = next(g for g in _review(a, sid)["grades"] if g["question_number"] == 2)
    assert _patch(a, q2["grade_id"], points_earned=2).status_code == 422
    assert _patch(a, q2["grade_id"], points_earned=-1).status_code == 422
    assert _post(a, f"submissions/{sid}/approve").status_code == 200
    assert _mastery(sid) == [(2, 3)]
    assert _patch(a, q2["grade_id"], points_earned=1).json()["decided_by"] == "teacher"
    assert _mastery(sid) == [(3, 3)]                    # an approved paper's mastery follows the change
    after = next(g for g in _review(a, sid)["grades"] if g["question_number"] == 2)
    assert float(after["ai_points"]) == 0 and float(after["points_earned"]) == 1 and after["teacher_override"]


def test_correcting_what_lulia_read_marks_it_again(room, answers):
    a = room["a"]
    answers.append({"1": "1", "2": "11", "3": "12"})
    _, _, copies = _papers(room, [1])
    q1 = next(g for g in _review(a, copies[0]["submission_id"])["grades"] if g["question_number"] == 1)
    fixed = _patch(a, q1["grade_id"], student_response="7").json()
    assert fixed["points_earned"] == 1 and fixed["student_response"] == "7" and "corrected" in fixed["reason"]


def test_an_answer_nothing_could_mark_blocks_approval_until_the_teacher_marks_it(room, answers):
    a = room["a"]
    answers.append({"1": "seven-ish", "2": "11", "3": "12"})
    _, _, copies = _papers(room, [2])
    sid = copies[0]["submission_id"]
    view = _review(a, sid)
    assert any("need" in b for b in view["blockers"])
    refused = _post(a, f"submissions/{sid}/approve")
    assert refused.status_code == 409 and refused.json()["blockers"] and _mastery(sid) == []
    q1 = next(g for g in view["grades"] if g["question_number"] == 1)
    assert _patch(a, q1["grade_id"], points_earned=1).status_code == 200
    assert _post(a, f"submissions/{sid}/approve").status_code == 200


def test_a_paper_with_no_student_cannot_be_approved(room, answers):
    a = room["a"]
    aid = _new_assignment(a["teacher_id"], room["class_id"])
    doc = _master(a, aid, room["class_id"])
    batch, _ = _stack(a, [_scan(doc[0]), _scan(doc[1])])                # no bubbles filled in
    sid = _view(a, batch)["copies"][0]["submission_id"]
    refused = _post(a, f"submissions/{sid}/approve")
    assert refused.status_code == 409 and "whose paper" in refused.json()["error"]


def test_approve_the_clean_ones_leaves_what_needs_the_teacher(room, answers):
    a = room["a"]
    answers.extend([{"1": "7", "2": "11", "3": "12"}, {"1": "7", "2": "11", "3": ""}])
    aid, batch, copies = _papers(room, [1, 2])
    assert {c["review_state"] for c in copies} == {"ready", "needs_you"}
    done = _post(a, f"scan-batches/{batch}/approve-clean").json()
    assert (done["approved"], done["skipped"]) == (1, 0)
    states = {c["student_id"]: c["review_state"] for c in _view(a, batch)["copies"]}
    assert states[room["kids"][1]] == "approved" and states[room["kids"][2]] == "needs_you"
    listed = httpx.get(f"{API}/api/v1/submissions", headers=_auth(a), timeout=15,
                       params={"assignment_id": aid, "status": "needs_you"}).json()["submissions"]
    assert [s["student_id"] for s in listed] == [room["kids"][2]]
    assert httpx.get(f"{API}/api/v1/submissions/needs-review", headers=_auth(a), timeout=15).status_code == 200


def test_an_approved_paper_names_the_next_one_waiting(room, answers):
    """A plain Approve leaves the teacher on the paper, so its page must still lead on (Brian, 2026-12-08)."""
    a = room["a"]
    answers.extend([{"1": "7", "2": "11", "3": "12"}, {"1": "7", "2": "11", "3": "12"}, {"1": "7", "2": "11", "3": ""}])
    _, _, copies = _papers(room, [1, 2, 3])
    by_kid = {c["student_id"]: c["submission_id"] for c in copies}
    ava, ben, cy = (by_kid[room["kids"][n]] for n in (1, 2, 3))
    assert _post(a, f"submissions/{ava}/approve").status_code == 200
    view = _review(a, ava)
    assert view["review_state"] == "approved"
    assert (view["next_id"], view["waiting"]) == (cy, 2)            # the paper that needs the teacher comes first
    blank = next(g for g in _review(a, cy)["grades"] if g["question_number"] == 3)
    assert _patch(a, blank["grade_id"], points_earned=0).status_code == 200
    assert _post(a, f"submissions/{cy}/approve").status_code == 200
    assert (_review(a, cy)["next_id"], _review(a, ava)["next_id"]) == (ben, ben)
    assert _post(a, f"submissions/{ben}/approve").status_code == 200
    done = _review(a, ava)
    assert (done["next_id"], done["waiting"]) == (None, 0) and done["progress"] == {"reviewed": 3, "papers": 3}


def test_a_rescan_never_deletes_an_approved_paper(room, answers):
    a = room["a"]
    aid = _new_assignment(a["teacher_id"], room["class_id"])
    doc = _master(a, aid, room["class_id"])
    first, _ = _stack(a, [_scan(doc[0], number=1), _scan(doc[1])])
    sid = _view(a, first)["copies"][0]["submission_id"]
    assert _post(a, f"submissions/{sid}/approve").status_code == 200
    second, summary = _stack(a, [_scan(doc[0], number=1, rotate=1.0), _scan(doc[1])])
    assert summary["replaced"] == 0
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id = %s::uuid", sid) == [(True,)]
    new = _view(a, second)["copies"][0]
    assert new["status"] == "needs_review" and "corrected by hand" in new["note"]
    # Only one paper per student and sheet can count.
    refused = _post(a, f"submissions/{new['submission_id']}/approve")
    assert refused.status_code == 409 and "already has an approved" in refused.json()["error"]
    assert len(_mastery(sid)) == 1


def test_a_wrong_key_is_fixed_once_for_every_waiting_paper(room, answers):
    a = room["a"]
    # The key says 11 for question 2. Everyone wrote 12, which is right.
    answers.extend([{"1": "7", "2": "12", "3": "12"}, {"1": "7", "2": "12", "3": "12"}, {"1": "7", "2": "12", "3": "12"}])
    aid, _, copies = _papers(room, [1, 2, 3])
    sids = [c["submission_id"] for c in copies]
    assert all(c["earned"] == 3 for c in copies)
    assert _post(a, f"submissions/{sids[0]}/approve").status_code == 200
    teacher_marked = next(g for g in _review(a, sids[1])["grades"] if g["question_number"] == 2)
    _patch(a, teacher_marked["grade_id"], points_earned=0)
    fixed = _post(a, f"assignments/{aid}/key-fix", json={"question_number": 2, "correct_answer": "12"}).json()
    assert (fixed["rescored"], fixed["kept_your_marks"], fixed["approved_waiting"]) == (1, 1, 1)
    assert _review(a, sids[2])["earned"] == 4           # the waiting paper was marked again, with no model
    assert _review(a, sids[1])["earned"] == 3           # the teacher's own mark stands
    assert _review(a, sids[0])["earned"] == 3           # an approved paper waits ...
    _post(a, f"submissions/{sids[0]}/reopen")
    assert _review(a, sids[0])["earned"] == 4           # ... until it is reopened
    assert httpx.post(f"{API}/api/v1/assignments/{aid}/key-fix", headers=_auth(room["b"]), timeout=15,
                      json={"question_number": 2, "correct_answer": "1"}).status_code == 403


def test_the_key_fix_is_used_for_papers_scanned_later():
    item = grade_review.grading_key({"questions": [{"question_number": 2, "answer": "11"}],
                                     "key_corrections": {"2": "12"}})[0]
    assert item["correct_answer"] == "12"


def test_another_teacher_cannot_see_or_change_a_paper(room, answers):
    a, b = room["a"], room["b"]
    _, batch, copies = _papers(room, [1])
    sid = copies[0]["submission_id"]
    grade = _review(a, sid)["grades"][0]["grade_id"]
    assert httpx.get(f"{API}/api/v1/submissions/{sid}/review", headers=_auth(b), timeout=15).status_code == 403
    assert _patch(b, grade, points_earned=0).status_code == 403
    assert _post(b, f"submissions/{sid}/approve").status_code == 403
    assert _post(b, f"submissions/{sid}/reopen").status_code == 403
    assert _post(b, "submissions/approve", json={"submission_ids": [sid]}).status_code == 403
    assert _post(b, f"scan-batches/{batch}/approve-clean").status_code == 403
    assert httpx.post(f"{API}/api/v1/submissions/manual", headers=_auth(b), timeout=15,
                      json={"assignment_id": _new_assignment(b["teacher_id"], None),
                            "student_id": room["kids"][1], "scores": {"1": 1}}).status_code == 403


def test_a_manual_mark_is_the_teachers_so_it_counts_at_once(room):
    a = room["a"]
    aid = _new_assignment(a["teacher_id"], room["class_id"])
    made = httpx.post(f"{API}/api/v1/submissions/manual", headers=_auth(a), timeout=15,
                      json={"assignment_id": aid, "student_id": room["kids"][1], "scores": {"1": 5, "2": 0}}).json()
    assert made["total_earned"] == 1                    # 5 on a one-point question stays 1
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id = %s::uuid",
                made["submission_id"]) == [(True,)]
    assert len(_mastery(made["submission_id"])) == 1
