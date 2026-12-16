"""Synthetic, transaction-local papers for the read-only Lulia intervention suggestion."""
import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.routers import lulia
from src.lms_agents.tools import class_summary, class_summary_readings, lulia_ask, lulia_insights as insights
from src.lms_agents.tools.roster_privacy import load_roster
from tests.test_class_summary import new_id, paper, room  # noqa: F401


def _client(cur, teacher):
    app = FastAPI()
    app.include_router(lulia.router, prefix="/api/v1")
    app.dependency_overrides[lulia.require_teacher] = lambda: teacher
    app.dependency_overrides[lulia.get_db] = lambda: cur.connection
    return TestClient(app)


def _score(room, *, when=None, written="private learner response"):
    cur, _, _, group, _, _, sheet, kids = room
    for index, kid in enumerate(kids[:5]):
        marks = [(1, written, 1, 2)] if index < 3 else [(1, "3/4", 2, 2)]
        paper(cur, sheet, group, kid, marks, created=when or date.today())


def test_approved_shared_answer_card_keeps_only_aggregates_and_instructional_fields(room, monkeypatch):
    cur, owner, _, group, period, _, sheet, kids = room
    _score(room)
    paper(cur, sheet, group, kids[5], [(1, "draft", 0, 2)], approved=False)
    paper(cur, sheet, period, kids[-1], [(1, "other section", 0, 2)])
    cur.execute("""UPDATE assignments SET title = 'Fractions for Learner 1', version=2,
                    work_order=%s, questions=jsonb_set(questions, '{0,question_text}', '"Which fraction did Learner 2 pick?"')
                    WHERE assignment_id=%s""", (Json({"topic": "Compare fractions (Write new practice on this mistake: "
                                                             "An example answer was 'private'."}), sheet))
    monkeypatch.setattr(class_summary_readings, "ask", lambda *a, **k: pytest.fail("must not call a model"))
    with _client(cur, owner) as client:
        response = client.get("/api/v1/lulia/insights", params={"class_id": group})
        response.raise_for_status()
        assert response.json() == {"class_id": group, "insight": {
            "assignment_id": sheet, "title": "Fractions for a student", "version": 2, "counted": 5, "waiting": 1,
            "question_number": 1, "marked": 5, "lost_points": 3, "shared_count": 3, "standard_code": None,
            "question_text": "Which fraction did a student pick?", "focus": "Compare fractions", "related": None}}
    # 70% credit overall, but three equal partial-credit answers qualify. No saved labels are required.
    assert not class_summary.build(cur, owner, sheet, group)["questions"][0]["needs_look"]
    assert insights.review_insight(cur, owner, period, sheet) is None
    pattern = class_summary.build(cur, owner, sheet, group)["patterns"][0]
    cur.execute("INSERT INTO class_summary_readings(assignment_id,class_id,labels) VALUES(%s,%s,%s)",
                (sheet, group, Json({pattern["id"]: {"label": "Compared only denominators"}})))
    result = insights.intervention_focus(cur, owner, group, sheet, 1)
    assert result["focus"] == "Compare fractions · Compared only denominators"
    assert all(word not in json.dumps(result) for word in ("private", "Learner", "3/4", "STUDENT_", "draft", *kids))
    cur.execute("UPDATE class_summary_readings SET labels=%s WHERE assignment_id=%s",
                (Json({pattern["id"]: {"label": "Learner 2 skipped the fraction"}}), sheet))
    assert insights.intervention_focus(cur, owner, group, sheet, 1)["focus"] == "Compare fractions"


def test_minimum_sample_latest_attempt_overrides_and_revalidation_agree_with_ask(room):
    cur, owner, _, group, _, _, sheet, kids = room
    _score(room, when="2026-10-01")
    args = {"class_id": group, "assignment_id": sheet, "selected_material": True}
    roster = load_roster(cur, owner)
    assert insights.intervention_focus(cur, owner, group, sheet, 2) is None
    assert insights.intervention_focus(cur, owner, group, sheet, None) is None
    assert insights.intervention_focus(cur, owner, group, None, 1) is None
    newer = paper(cur, sheet, group, kids[0], [(1, "full", 2, 2)], created="2026-10-03")
    assert insights.intervention_focus(cur, owner, group, sheet, 1) is None
    cur.execute("UPDATE submissions SET approved_at=NULL WHERE submission_id=%s", (newer,))
    card = insights.intervention_focus(cur, owner, group, sheet, 1)
    results = lulia_ask._sheet_results(cur, owner, roster, args)
    assert card["counted"] == results["approved_papers"] == 5
    assert card["lost_points"] == results["questions"][0]["lost_points"] == 3
    assert "private learner response" not in json.dumps(results)
    cur.execute("INSERT INTO gradebook_columns(teacher_id,class_id,assignment_id) VALUES(%s,%s,%s) RETURNING column_id",
                (owner, group, sheet))
    cur.execute("INSERT INTO gradebook_marks(teacher_id,column_id,student_id,status) VALUES(%s,%s,%s,'excused')",
                (owner, cur.fetchone()["column_id"], kids[4]))
    assert insights.intervention_focus(cur, owner, group, sheet, 1) is None
    assert lulia_ask._sheet_results(cur, owner, roster, args)["approved_papers"] == 4
    paper(cur, sheet, group, kids[5], [(1, "blank", 0, 2)])
    assert insights.intervention_focus(cur, owner, group, sheet, 1)
    cur.execute("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json({"1": "7/8"}), sheet))
    assert insights.intervention_focus(cur, owner, group, sheet, 1) is None


def test_only_verified_question_standard_and_a_related_material_in_this_class(room):
    cur, owner, _, group, period, _, sheet, kids = room
    for i, kid in enumerate(kids[:5]):
        paper(cur, sheet, group, kid, [(1, f"unique {i}", 0, 2)])
    cur.execute("UPDATE assignments SET questions=jsonb_set(questions,'{0,standard_code}',%s) WHERE assignment_id=%s",
                (Json("6.NS.INSIGHT"), sheet))
    item = insights.intervention_focus(cur, owner, group, sheet, 1)
    assert item["shared_count"] == 0 and item["standard_code"] is None and item["focus"] == "Which fraction?"
    framework, related = new_id(), new_id()
    cur.execute("INSERT INTO standards_frameworks(framework_id,name,tier,uploaded_by,is_active,priority) "
                "VALUES(%s,'Class standards','custom',%s,true,1)", (framework, owner))
    cur.execute("INSERT INTO standards(framework_id,code,description,grade_level,subject) "
                "VALUES(%s,'6.NS.INSIGHT','Compare two fractions. Extra detail.', '6','Math')", (framework,))
    cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,output_format,"
                "status,standards_ids) VALUES(%s,%s,%s,'Practice with Learner 3','warm_up','print','ready',%s)",
                (related, owner, period, Json(["6.NS.INSIGHT"])))
    assert insights.intervention_focus(cur, owner, group, sheet, 1)["related"] is None
    cur.execute("INSERT INTO assignment_reuses (assignment_id,class_id) VALUES (%s,%s)", (related, group))
    result = insights.intervention_focus(cur, owner, group, sheet, 1)
    assert result["standard_code"] == "6.NS.INSIGHT" and result["focus"] == "Compare two fractions"
    assert result["related"] == {"assignment_id": related, "title": "Practice with a student", "version": 1,
                                 "label": "Warm-up"}
    cur.execute("UPDATE assignments SET status='prepared' WHERE assignment_id=%s", (related,))
    assert insights.intervention_focus(cur, owner, group, sheet, 1)["related"] is None


def test_latest_three_recent_sheets_only_and_no_fallback_on_selection(room):
    cur, owner, _, group, _, _, sheet, kids = room
    _score(room, when=date.today() - timedelta(days=40))
    assert insights.review_insight(cur, owner, group) is None
    assert insights.review_insight(cur, owner, group, sheet)["assignment_id"] == sheet
    cur.execute("UPDATE submissions SET approved_at = NOW() - INTERVAL '4 days' WHERE assignment_id = %s", (sheet,))
    for age in (3, 2, 1):
        other = new_id()
        cur.execute("INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,"
                    "output_format,status) VALUES(%s,%s,%s,'New','worksheet','print','ready')", (other, owner, group))
        paper(cur, other, group, kids[0], [(1, "3/4", 2, 2)], created=date.today() - timedelta(days=age))
        assert insights.review_insight(cur, owner, group, other) is None
        if age > 1:
            assert insights.review_insight(cur, owner, group)["assignment_id"] == sheet
    assert insights.review_insight(cur, owner, group) is None


def test_new_priority_invalidates_a_draft_link_and_keeps_the_writer_prompt_private(room):
    cur, owner, _, group, _, _, sheet, kids = room
    _score(room)
    cur.execute("UPDATE assignments SET work_order=%s WHERE assignment_id=%s",
                (Json({"topic": "Compare fractions", "lesson_step": "Private instructions"}), sheet))
    assert insights.intervention_focus(cur, owner, group, sheet, 1)["focus"] == "Compare fractions"
    for kid in kids[:5]:
        cur.execute("INSERT INTO grades(submission_id,question_number,student_response,points_earned,points_possible) "
                    "SELECT submission_id,2,'Repeated answer',0,1 FROM submissions WHERE assignment_id=%s AND student_id=%s",
                    (sheet, kid))
    assert insights.intervention_focus(cur, owner, group, sheet, 2)["shared_count"] == 5
    assert insights.intervention_focus(cur, owner, group, sheet, 1) is None


def test_wrong_owner_class_archived_and_quarantined_have_no_insights(room):
    cur, owner, other, group, period, foreign_group, sheet, _ = room
    _score(room)
    path = "/api/v1/lulia/insights"
    for teacher, target in ((other, group), (owner, foreign_group), (owner, period)):
        with _client(cur, teacher) as client:
            assert client.get(path, params={"class_id": target, "assignment_id": sheet}).status_code == 404
    cur.execute("UPDATE assignments SET work_order=%s WHERE assignment_id=%s", (Json({"quarantined": True}), sheet))
    assert insights.review_insight(cur, owner, group) is None
    with pytest.raises(LookupError):
        insights.intervention_focus(cur, owner, group, sheet, 1)
    cur.execute("UPDATE classes SET archived_at=NOW() WHERE class_id=%s", (group,))
    with _client(cur, owner) as client:
        assert client.get(path, params={"class_id": group}).status_code == 404
        assert client.get(path).status_code == 422
