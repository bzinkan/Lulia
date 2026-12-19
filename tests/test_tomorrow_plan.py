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
                        "complete_on_both": 5,
                        "before": {"papers": 5, "questions": 2, "full_credit": 0, "marked": 10},
                        "after": {"papers": 5, "questions": 2, "full_credit": 5, "marked": 10}}
    assert "followup_comparison" not in class_summary.build(cur, owner, follow_up, period)
    cur.execute("UPDATE assignments SET questions=%s WHERE assignment_id=%s",
                (Json(_questions("Order fractions")), follow_up))
    assert result()["assignment_id"] == sheet and "after" not in result()
    assert result()["gaps"] == [{"side": "after", "reason": "skill_mismatch"}]
    cur.execute("UPDATE assignments SET questions=%s, key_corrections=%s WHERE assignment_id=%s",
                (Json(_questions()), Json({"2": "1/3"}), follow_up))
    assert "after" not in result()
    assert result()["gaps"] == [{"side": "after", "n": 2, "reason": "old_key", "count": 5}]
    cur.execute("UPDATE assignments SET teacher_id=%s WHERE assignment_id=%s", (other, sheet))
    assert not result()


def test_coverage_is_complete_on_both_not_just_total_papers(room):
    cur, owner, _, group, _, _, sheet, kids = room
    _score(room)
    ticket = new_id()
    order = {"review_origin": {"assignment_id": sheet, "question_number": 1, "class_id": group}}
    cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,"
                "output_format,questions,work_order,status) VALUES (%s,%s,%s,'Exit','exit_ticket','print',"
                "%s,%s,'complete')", (ticket, owner, group, Json(_questions()), Json(order)))

    def compare():
        result = class_summary.build(cur, owner, ticket, group)["followup_comparison"]
        assert not any(student in str(result) for student in kids)
        assert "private" not in str(result) and "Learner" not in str(result)
        return result

    assert compare()["gaps"] == [{"side": "after", "reason": "no_marks"}]
    for student in kids[1:5]:
        paper(cur, ticket, group, student, [(1, "private", 2, 2), (2, "private", 2, 2)])
    paper(cur, ticket, group, kids[0], [(1, "private", 2, 2)])
    pending = paper(cur, ticket, group, kids[5], [(2, "private", 2, 2)], approved=False)
    gap = {"reason": "too_few", "n": 2, "marked": 4, "required": 5}
    assert compare()["gaps"] == [{"side": "after", **gap}]
    skill, = class_summary.build(cur, owner, ticket, group)["skills"]
    assert skill["limited"] and skill["evidence_gaps"] == [gap]
    cur.execute("UPDATE submissions SET approved_at=NOW() WHERE submission_id=%s", (pending,))
    current = compare()
    assert current["complete_on_both"] == 4
    assert current["before"]["papers"] == 5
    assert current["after"] == {"papers": 6, "questions": 2, "full_credit": 10, "marked": 10}
    cur.execute("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json({"1": "1/3"}), sheet))
    result = compare()
    assert result["gaps"] == [{"side": "before", "reason": "old_key", "n": 1, "count": 5}]
    assert "before" not in result and "complete_on_both" not in result
    cur.execute("UPDATE submissions SET approved_at=NULL WHERE assignment_id=%s", (sheet,))
    assert compare()["gaps"] == [{"side": "before", "reason": "no_original"}]


def test_changed_score_basis_links_even_full_credit_and_holds_planning(room):
    cur, owner, _, group, _, _, sheet, kids = room
    _score(room)
    sid = paper(cur, sheet, group, kids[6], [(1, "3/4", 2, 2), (2, "3/4", 2, 2)])

    def checked(reason):
        summary = class_summary.build(cur, owner, sheet, group)
        skill, = summary["skills"]
        assert skill["limited"] and not skill["planning_evidence"]
        assert skill["evidence_gaps"] == [{"reason": reason, "n": 2, "count": 1}]
        question = summary["questions"][1]
        assert sid not in {p["submission_id"] for p in question["papers"]}
        assert question["check_papers"] == [{"submission_id": sid, "n": 2, "name": "Learner 7"}]

    update = ("UPDATE grades SET correct_answer=%s, points_earned=%s, points_possible=%s "
              "WHERE submission_id=%s AND question_number=2")
    cur.execute(update, ("1/3", 2, 2, sid))
    checked("old_key")
    cur.execute(update, (None, 2, 2, sid))
    checked("unverified_key")
    cur.execute(update, ("3/4", 1, 1, sid))
    checked("different_points")
    cur.execute(update, ("3/4", 2, 2, sid))
    assert class_summary.build(cur, owner, sheet, group)["skills"][0]["planning_evidence"]


def test_duplicate_marks_cannot_substitute_for_a_fifth_paper(room):
    cur, owner, _, group, _, _, sheet, kids = room
    cur.execute("UPDATE assignments SET questions=%s WHERE assignment_id=%s", (Json(_questions()), sheet))
    for student in kids[:4]:
        paper(cur, sheet, group, student, [(1, "private", 0, 2), (2, "private", 1, 2)])
    paper(cur, sheet, group, kids[4], [(1, "private", 0, 2)])
    cur.execute("INSERT INTO grades(submission_id,question_number,correct_answer,points_earned,points_possible) "
                "SELECT submission_id,2,'3/4',1,2 FROM submissions WHERE assignment_id=%s AND student_id=%s",
                (sheet, kids[0]))
    skill, = class_summary.build(cur, owner, sheet, group)["skills"]
    assert skill["papers"] == 5 and not skill["planning_evidence"]
    assert skill["evidence_gaps"] == [{"reason": "duplicate", "n": 2, "count": 1},
                                       {"reason": "too_few", "n": 2, "marked": 4, "required": 5}]
    cur.execute("DELETE FROM grades WHERE question_number=2 AND submission_id IN "
                "(SELECT submission_id FROM submissions WHERE assignment_id=%s)", (sheet,))
    skill, = class_summary.build(cur, owner, sheet, group)["skills"]
    assert skill["marked"] == 5 and skill["possible"] == 10
    assert skill["evidence_gaps"] == [{"reason": "too_few", "n": 2, "marked": 0, "required": 5}]
