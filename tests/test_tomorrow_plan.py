"""Class planning uses approved, current, skill-level marks. No outside services."""
from psycopg2.extras import Json

from src.lms_agents.tools import class_summary
from tests.test_class_summary import new_id, paper, room  # noqa: F401
from tests.test_lulia_insights import _client


def _questions(skill="Compare fractions"):
    return [{"question_number": n, "skill": skill, "question_text": f"Which fraction? Example {n}",
             "answer": "3/4", "points": 2} for n in (1, 2)]


def _score(room):
    cur, _, _, group, _, _, sheet, kids = room
    cur.execute("UPDATE assignments SET questions=%s WHERE assignment_id=%s", (Json(_questions()), sheet))
    for student in kids[:5]:
        paper(cur, sheet, group, student, [(1, "private response", 0, 2), (2, "private response", 1, 2)])
    paper(cur, sheet, group, kids[5], [(1, "draft", 2, 2), (2, "draft", 2, 2)], approved=False)


def test_plan_requires_two_current_questions_and_rechecks_evidence(room):
    cur, owner, _, group, _, _, sheet, _ = room
    _score(room)
    skill, = class_summary.build(cur, owner, sheet, group)["skills"]
    assert skill["planning_evidence"] and skill["papers"] == 5 and skill["marked"] == 10
    params = {"class_id": group, "assignment_id": sheet, "question_number": skill["follow_up"]}
    with _client(cur, owner) as client:
        def check():
            return client.get("/api/v1/lulia/insights", params=params).json()["insight"] or {}

        checked = check()
        assert checked["planning_focus"] == "Compare fractions"
        assert checked["planning_evidence"] == skill["planning_evidence"]
        assert "private" not in str(checked)
        cur.execute("UPDATE grades SET points_earned=0 WHERE submission_id IN "
                    "(SELECT submission_id FROM submissions WHERE assignment_id=%s) AND question_number=2", (sheet,))
        assert check()["planning_evidence"] != skill["planning_evidence"]
        cur.execute("UPDATE grades SET correct_answer=NULL WHERE submission_id IN "
                    "(SELECT submission_id FROM submissions WHERE assignment_id=%s) AND question_number=2", (sheet,))
        assert "planning_evidence" not in check()
        cur.execute("UPDATE grades SET correct_answer='3/4' WHERE submission_id IN "
                    "(SELECT submission_id FROM submissions WHERE assignment_id=%s) AND question_number=2", (sheet,))
        cur.execute("UPDATE submissions SET approved_at=NULL WHERE submission_id IN "
                    "(SELECT submission_id FROM submissions WHERE assignment_id=%s AND approved_at IS NOT NULL LIMIT 1)",
                    (sheet,))
        assert not check()


def test_reassessment_links_only_same_class_and_compares_only_verified_skill_counts(room):
    cur, owner, other, group, period, _, sheet, kids = room
    _score(room)
    follow_up = new_id()
    origin = {"assignment_id": sheet, "question_number": 1, "class_id": group}
    order = {"review_origin": origin}
    cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,"
                "output_format,questions,work_order,status) VALUES (%s,%s,%s,'New examples','exit_ticket','print',"
                "%s,%s,'complete')", (follow_up, owner, group, Json(_questions()), Json(order)))
    for student in kids[:5]:
        paper(cur, follow_up, group, student, [(1, "3/4", 2, 2), (2, "private response", 1, 2)])
    paper(cur, follow_up, group, kids[5], [(1, "3/4", 2, 2)], approved=False)

    def result():
        return class_summary.build(cur, owner, follow_up, group).get("followup_comparison", {})

    assert result() == {"assignment_id": sheet, "question_number": 1, "skill": "Compare fractions",
                        "before": {"papers": 5, "questions": 2, "full_credit": 0, "marked": 10},
                        "after": {"papers": 5, "questions": 2, "full_credit": 5, "marked": 10}}
    assert "followup_comparison" not in class_summary.build(cur, owner, follow_up, period)
    cur.execute("UPDATE assignments SET questions=%s WHERE assignment_id=%s",
                (Json(_questions("Order fractions")), follow_up))
    assert result()["assignment_id"] == sheet and "after" not in result()
    cur.execute("UPDATE assignments SET questions=%s, key_corrections=%s WHERE assignment_id=%s",
                (Json(_questions()), Json({"2": "1/3"}), follow_up))
    assert "after" not in result()
    cur.execute("UPDATE assignments SET teacher_id=%s WHERE assignment_id=%s", (other, sheet))
    assert not result()
