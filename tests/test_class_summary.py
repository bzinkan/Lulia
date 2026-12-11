"""Approved question marks, scope, and distinct student patterns on a clean database."""
from uuid import uuid4

import pytest
from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools import class_summary
from src.lms_agents.tools.db import get_connection


def new_id():
    return str(uuid4())


@pytest.fixture
def room():
    owner, other, course, period, foreign_course, assignment = [new_id() for _ in range(6)]
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        for teacher in (owner, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Teacher')",
                        (teacher, teacher + "@example.test"))
        for class_id, teacher in ((course, owner), (period, owner), (foreign_course, other)):
            cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                        "VALUES (%s,%s,'Period','Math','6','2026-27')", (class_id, teacher))
        questions = [{"question_number": 1, "question_text": "Which fraction?", "answer": "3/4", "points": 2},
                     {"question_number": 2, "question_text": "Which is greater?", "answer": "3/4", "points": 1},
                     {"question_number": 3, "question_text": "Explain.", "answer": "Explain with evidence."}]
        rubric = {"question_number": "3", "total_points": 4, "criteria": [
            {"id": "claim", "label": "Claim", "max_points": 1},
            {"id": "reason", "label": "Reasoning", "max_points": 3}]}
        cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,"
                    "output_format,questions,content_json,status) VALUES (%s,%s,%s,'Fractions','worksheet','print',"
                    "%s,%s,'complete')", (assignment, owner, course, Json(questions), Json({"analytic_rubric": rubric})))
        kids = [new_id() for _ in range(8)]
        for i, student in enumerate(kids, 1):
            cur.execute("INSERT INTO students(student_id,class_id,class_number,display_name) VALUES (%s,%s,%s,%s)",
                        (student, period if i == 8 else course, i, f"Learner {i}"))
        yield cur, owner, other, course, period, foreign_course, assignment, kids
    finally:
        cur.close()
        conn.rollback()
        conn.close()


def paper(cur, assignment, class_id, student, marks, *, method="scan_batch", approved=True,
          status="graded", created="2026-10-01"):
    sid = new_id()
    cur.execute("INSERT INTO submissions(submission_id,assignment_id,class_id,student_id,submission_method,status,"
                "approved_at,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (sid, assignment, class_id, student, method, status, created if approved else None, created))
    for n, wrote, earned, possible in marks:
        key = "3/4" if n in (1, 2) else "Explain with evidence."
        cur.execute("INSERT INTO grades(submission_id,question_number,student_response,correct_answer,points_earned,"
                    "points_possible) VALUES (%s,%s,%s,%s,%s,%s)", (sid, n, wrote, key, earned, possible))
    return sid


def test_scope_waiting_newest_and_gradebook_overrides(room):
    cur, owner, other, course, period, foreign_course, assignment, kids = room
    marks = [(1, "3/4", 2, 2)]
    latest = paper(cur, assignment, None, kids[0], marks, method="digital", created="2026-10-02")
    paper(cur, assignment, course, kids[0], [(1, "1/4", 0, 2)], method="digital")
    first_id = paper(cur, assignment, course, kids[0], [], approved=False, status="needs_review", created="2026-10-04")
    ready_id = paper(cur, assignment, course, None, [], approved=False)
    for kid in kids[1:4]:
        paper(cur, assignment, course, kid, marks)
    paper(cur, assignment, period, kids[-1], [(1, "1/4", 0, 2)])
    cur.execute("INSERT INTO gradebook_columns(teacher_id,class_id,assignment_id) VALUES (%s,%s,%s) RETURNING column_id",
                (owner, course, assignment))
    column = cur.fetchone()["column_id"]
    for kid, status in zip(kids[:4], ("score", "score", "excused", "missing")):
        cur.execute("INSERT INTO gradebook_marks(teacher_id,column_id,student_id,status,points,updated_at) "
                    "VALUES (%s,%s,%s,%s,1,%s)", (owner, column, kid, status, "2026-10-03"))
    summary = class_summary.build(cur, owner, assignment, course)
    assert summary["counted"] == 1 and summary["left_out"] == 3
    assert summary["average"] == 100 and summary["under"] == []
    assert summary["waiting"] == {"needs": 1, "ready": 1, "first_id": first_id, "ready_ids": [ready_id]}
    assert summary["questions"][0]["right"] == 1 and summary["questions"][0]["papers"] == []
    assert summary["questions"][1]["marked"] == 0
    assert class_summary.build(cur, owner, assignment, period)["average"] == 0
    for teacher, class_id in [(other, course), (other, foreign_course), (owner, foreign_course)]:
        with pytest.raises(LookupError):
            class_summary.build(cur, teacher, assignment, class_id)
    cur.execute("UPDATE submissions SET approved_at=NULL WHERE submission_id=%s", (latest,))
    assert class_summary.build(cur, owner, assignment, course)["average"] == 0


def test_counts_current_key_representation_and_one_vote_per_pattern(room):
    cur, owner, _, course, _, _, assignment, kids = room
    # Five scores on Q1 and four on Q2. Missing question evidence is never a blank.
    scores = [
        [(1, "1/2", 0, 2), (2, "1/2", 0, 1), (3, "Example A", 4, 4)],
        [(1, "2/4", 1, 2), (2, "2/4", 0, 1), (3, "Example B", 2, 4)],
        [(1, "1/2", 0, 2), (2, "nothing written", 0, 1)],
        [(1, "no answer", 0, 2), (2, "1/2", 0, 1)],
        [(1, "(0 pts)", 0, 2)],
    ]
    methods = ("scan_batch", "classroom_slides", "digital", "scan_batch", "manual")
    sids = [paper(cur, assignment, course, kid, marks, method=method)
            for kid, marks, method in zip(kids, scores, methods)]
    for sid, value in zip(sids, ({"claim": 1, "reason": 3}, {"claim": 0, "reason": 2})):
        cur.execute("UPDATE grades SET criterion_scores=%s WHERE submission_id=%s AND question_number=3",
                    (Json(value), sid))
    cur.execute("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json({"1": "7/8"}), assignment))
    summary = class_summary.build(cur, owner, assignment, course)
    q1, q2, q3 = summary["questions"]
    assert summary["counted"] == 5 and summary["to_name"] == 2
    assert summary["average"] == round(((4 / 7 + 3 / 7) * 100) / 5, 1)
    assert len(summary["under"]) == 5
    assert (q1["right"], q1["part"], q1["wrong"], q1["blank"], q1["scored_only_zero"]) == (0, 1, 2, 1, 1)
    assert q1["needs_look"] and q1["marked"] == 5 and len(q1["papers"]) == 5
    assert q1["old_key"] == 5 and q1["key"] == "7/8" and q2["old_key"] == 0
    a = q1["answers"][0]
    assert a["wrote"] == "1/2" and a["shared"] and a["students"] == 3
    assert len(a["id"]) == 64 and all(p["n"] == 1 for p in a["papers"])
    assert q2["marked"] == 4 and (q2["wrong"], q2["blank"]) == (3, 1)
    assert q3["rubric"] and q3["answers"] == [] and q3["part"] == 1 and not q3["needs_look"]
    assert q3["criteria"] == [{"label": "Claim", "max_points": 1, "average": 0.5},
                              {"label": "Reasoning", "max_points": 3, "average": 2.5}]

    labels = {p["id"]: {"label": "Used one half"} for p in summary["patterns"]}
    merged = class_summary.apply_readings(summary, labels)
    pattern, = merged["patterns"]
    assert merged["to_name"] == 0 and pattern["questions"] == [1, 2] and pattern["students"] == 4
    assert {p["submission_id"] for p in pattern["papers"]} == set(sids[:4])
    assert pattern["id"] in labels and pattern["example"]["n"] in pattern["questions"]
    assert merged["questions"][0]["answers"][0]["label"] == "Used one half"
    assert summary["to_name"] == 2 and a["label"] is None
    assert class_summary.apply_readings(summary, {a["id"]: {"label": None}})["to_name"] == 1

    cur.execute("UPDATE assignments SET key_corrections='{}' WHERE assignment_id=%s", (assignment,))
    changed = class_summary.build(cur, owner, assignment, course)
    assert class_summary.apply_readings(changed, labels)["to_name"] == 1
    cur.execute("UPDATE submissions SET approved_at=NULL WHERE submission_id=%s", (sids[-1],))
    small = class_summary.build(cur, owner, assignment, course)
    assert small["counted"] == 4 and small["patterns"] == []


def test_grouping_uses_numbers_units_and_preserves_notation():
    group = class_summary._answer_group
    assert group("2/4", False) == group("1/2", False)
    assert group("3 feet", False) != group("3 inches", False)
    assert group("in the ground.", False) == group("In the   ground", False)
    assert group("5!", False) != group("5", False)
    assert group("x=1", False) != group("y=1", False)
    assert group("Co", False) != group("CO", False)
    assert group("x", True) != group("X", True)


def test_shared_answer_and_credit_boundaries():
    from decimal import Decimal

    item = {"question_number": 1, "correct_answer": "10", "points": 1, "question": {}}
    rows = [{"submission_id": str(i), "name": str(i), "submission_method": "digital",
             "points_earned": Decimal(0), "points_possible": Decimal(1), "correct_answer": "10",
             "student_response": "6", "criterion_scores": None} for i in range(3)]
    assert len(class_summary._question(item, rows, 12)[1]) == 1   # exactly one quarter
    assert class_summary._question(item, rows, 13)[1] == []
    assert class_summary._question(item, rows[:2], 5)[1] == []
    assert class_summary._question(item, rows, 4)[1] == []
    at_line = {**rows[0], "points_earned": Decimal("0.07"), "points_possible": Decimal("0.10")}
    assert not class_summary._question(item, [at_line], 1)[0]["needs_look"]
    assert class_summary._question(item, [{**at_line, "points_earned": Decimal("0.0699")}], 1)[0]["needs_look"]


def test_teacher_and_class_scope_at_http_boundary(room):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.lms_agents.routers import class_summary as routes

    cur, owner, other, course, _, foreign_course, assignment, _ = room
    app = FastAPI()
    app.include_router(routes.router, prefix="/api/v1")
    app.dependency_overrides[routes.get_db] = lambda: cur.connection
    with TestClient(app) as client:
        for teacher, target in ((other, course), (owner, foreign_course)):
            app.dependency_overrides[routes.require_teacher] = lambda: teacher
            base = f"/api/v1/class-summaries/{assignment}"
            assert client.get(base, params={"class_id": target}).status_code == 404
            assert client.post(base + "/names", params={"class_id": target}).status_code == 404
