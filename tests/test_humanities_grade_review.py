"""Teacher criterion marks persist in the ordinary review and approval workflow."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.main import app
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.humanities_rubrics import build_rubric


@pytest.fixture
def writing_paper():
    teacher, other, course, student, assignment = [str(uuid4()) for _ in range(5)]
    rubric = {**build_rubric("classroom_dbq"), "question_number": "2"}
    questions = [{"question_number": 1, "question_text": "What is 2+2?", "answer": "4"},
                 {"question_number": 2, "question_text": "Use the documents to support your claim.", "answer": "Example"}]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for owner in (teacher, other):
                cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES (%s,%s,'Teacher')", (owner, owner+'@example.test'))
            cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                        "VALUES (%s,%s,'Period 2','Social Studies','10','2026-27')", (course, teacher))
            cur.execute("INSERT INTO students(student_id,class_id,class_number) VALUES (%s,%s,1)", (student, course))
            cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,output_format,questions,content_json,status) "
                        "VALUES (%s,%s,%s,'Writing','worksheet','print',%s,%s,'complete')",
                        (assignment,teacher,course,Json(questions),Json({"questions": questions, "analytic_rubric": rubric})))
        conn.commit()
        yield teacher, other, student, assignment, rubric
    finally:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM grades WHERE submission_id IN (SELECT submission_id FROM submissions WHERE assignment_id=%s)", (assignment,))
            cur.execute("DELETE FROM student_mastery WHERE submission_id IN (SELECT submission_id FROM submissions WHERE assignment_id=%s)", (assignment,))
            cur.execute("DELETE FROM submissions WHERE assignment_id=%s", (assignment,))
            cur.execute("DELETE FROM assignments WHERE assignment_id=%s", (assignment,))
            cur.execute("DELETE FROM classes WHERE class_id=%s", (course,))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher,other))
        conn.commit()
        conn.close()


@pytest.mark.parametrize("method,payload", [("digital", {"responses":{"1":"4","2":"Example"}}),
                                            ("manual", {"scores":{"1":1,"2":20}})])
def test_review_a_writing_paper(writing_paper, method, payload):
    owner, other, student, aid, rubric = writing_paper
    client = TestClient(app)
    def headers(who):
        return {"Authorization": "Bearer " + make_token(who, who+'@example.test')}
    def get(url):
        return client.get("/api/v1/"+url, headers=headers(owner))
    def post(url, body=None):
        return client.post("/api/v1/"+url, headers=headers(owner), json=body)
    res = post("submissions/"+method, {"assignment_id":aid, "student_id":student, **payload})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "needs_review"
    paper = "submissions/"+res.json()["submission_id"]
    review = get(paper+"/review").json()
    assert review["earned"] == 1 and review["possible"] == 21
    assert post(paper+"/approve").status_code == 409
    essay = next(row for row in review["grades"] if row["question_number"] == 2)
    assert essay["analytic_rubric"] == rubric and essay["ai_points"] is None
    endpoint = "/api/v1/grades/"+essay["grade_id"]
    marks = {c["id"]: 3 for c in rubric["criteria"]}
    assert client.patch(endpoint, headers=headers(other), json={"criterion_scores":marks}).status_code == 403
    for change in ({"points_earned":18}, {"criterion_scores":{"claim":2}}, {"criterion_scores":{**marks,"claim":5}}):
        assert client.patch(endpoint, headers=headers(owner), json=change).status_code == 422
    assert client.patch(endpoint, headers=headers(owner), json={"criterion_scores":marks}).json()["points_earned"] == 15
    assert get(paper+"/review").json()["earned"] == 16
    assert post(paper+"/approve").status_code == 200
    assert post(paper+"/reopen").status_code == 200
    revised = {**marks, "claim":1}
    assert client.patch(endpoint, headers=headers(owner), json={"criterion_scores":revised}).json()["points_earned"] == 13
    saved = get(paper+"/review").json()
    assert saved["grades"][1]["ai_points"] is None
    assert saved["earned"] == 14 and saved["grades"][1]["criterion_scores"] == revised
