"""Approved results and follow-up for individual skills. All examples are synthetic."""
from decimal import Decimal

from psycopg2.extras import Json

from src.lms_agents.tools import class_summary
from tests.test_class_summary import paper, room  # noqa: F401
from tests.test_lulia_insights import _client


def _row(sid, earned, possible, response):
    return {"submission_id": str(sid), "name": "Example", "correct_answer": "3/4", "criterion_scores": None,
            "submission_method": "scan_batch", "student_response": response,
            "points_earned": Decimal(earned), "points_possible": Decimal(possible)}


def _question(n):
    return {"question_number": n, "correct_answer": "3/4", "points": 2, "question": {
        "question_type": "multiple_choice", "skill": "Compare fractions", "standard_code": "4.NF.A.2",
        "question_text": "Which is greater?", "options": ["3/4", "1/2"],
        "misconceptions": ["", "Compared denominators without comparing the parts."]}}


def test_skills_use_real_points_distinct_papers_and_no_imputed_scores():
    items = {n: _question(n) for n in (1, 2, 3)}
    marks = {1: [_row(i, 0 if i < 3 else 2, 2, "B" if i < 2 else "1/2") for i in range(5)],
             2: [_row(1, 3, 4, "1/2")], 3: []}
    results = [class_summary._question(items[n], rows, 5)[0] for n, rows in marks.items()]
    skill, = class_summary._skill_results(items, results, marks)
    assert (skill["papers"], skill["marked"], skill["questions"]) == (5, 6, [1, 2])
    assert (skill["earned"], skill["possible"], skill["percent"]) == (7, 14, 50)
    assert skill["needs_look"] and skill["follow_up"] == 1
    assert results[0]["choice_evidence"] == [
        {"choice": "B", "students": 3, "possible_reason": "Compared denominators without comparing the parts."}]
    assert not results[1].get("choice_evidence")
    results[0]["old_key"] = 1
    assert class_summary._skill_results(items, results, marks)[0]["follow_up"] is None
    assert class_summary._skill_results(items, results[:1], marks)[0]["limited"]


def test_approved_skill_actions_recheck_a_selected_question_in_the_same_class(room):
    cur, owner, other, group, period, _, sheet, kids = room
    questions = [{"question_number": n, "question_text": "Which fraction?", "answer": "3/4", "skill": name}
                 for n, name in enumerate(("Compare fractions", "Order fractions"), 1)]
    cur.execute("UPDATE assignments SET questions=%s, output_template_id='quiz_test', work_order=%s "
                "WHERE assignment_id=%s", (Json(questions), Json({"assessment_plan": {"purpose": "unit_test"}}), sheet))
    for kid in kids[:5]:
        paper(cur, sheet, group, kid, [(1, "1/2", 0, 2), (2, "1/3", 0, 1)])
    paper(cur, sheet, group, kids[5], [(2, "private draft", 1, 1)], approved=False)
    paper(cur, sheet, period, kids[-1], [(2, "other class", 1, 1)])
    summary = class_summary.build(cur, owner, sheet, group)
    assert summary["purpose"] == "unit_test" and [s["follow_up"] for s in summary["skills"]] == [1, 2]
    assert all(s["papers"] == 5 and not s["earned"] for s in summary["skills"])
    path = "/api/v1/lulia/insights"
    params = {"assignment_id": sheet, "class_id": group}
    with _client(cur, owner) as client:
        assert client.get(path, params=params).json()["insight"]["question_number"] == 1
        params["question_number"] = 2
        selected = client.get(path, params=params).json()["insight"]
        assert selected["question_number"] == 2 and selected["focus"] == "Order fractions"
        assert client.get(path, params={**params, "class_id": period}).json()["insight"] is None
        assert client.get(path, params={"class_id": group, "question_number": 2}).status_code == 422
        cur.execute("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json({"2": "1/3"}), sheet))
        assert client.get(path, params=params).json()["insight"] is None
    with _client(cur, other) as client:
        assert client.get(path, params=params).status_code == 404
