"""Teacher revisions of planned assessments, without models, student data or a database."""
from copy import deepcopy
import json
from uuid import uuid4

import pytest

from src.lms_agents.tools import assignment_refiner as refiner, grade_review, quiz_key, sheet_editor as editor, trust


def _row():
    questions = [
        {"question_number": 1, "question_text": "Explain how a puddle disappears.", "question_type": "open_response",
         "answer": "Heat changes water into vapor.", "skill": "Water", "points": 3, "difficulty": "medium",
         "criteria": ["Names heat", {"criterion": "Explains vapor", "points": 2}],
         "explanation": "The water evaporates.", "solution_work": "Old steps."},
        {"question_number": 2, "question_text": "What is frozen water called?", "question_type": "short_answer",
         "answer": "Ice", "skill": "Water", "points": 1, "difficulty": "easy", "explanation": "Old explanation.",
         "misconceptions": ["Old diagnosis."]},
    ]
    key = {"total_points": 4, "answer_key": [
        {"question_number": q["question_number"], "points": q["points"], "correct_answer": q["answer"],
         "acceptable_alternatives": ["Old alternative"], "scoring_notes": "Old notes."} for q in questions]}
    plan = {"purpose": "quiz", "question_count": 2, "total_points": 4,
            "skills": [{"name": "Water", "question_count": 2, "points": 4}]}
    return {"assignment_id": str(uuid4()), "teacher_id": str(uuid4()), "output_template_id": "quiz_test",
            "work_order": {"assessment_plan": plan, "output_template_id": "quiz_test", "grade_level": "4",
                           "subject": "Science", "question_count": 2}, "answer_key": key, "status": "complete",
            "content_json": {"title": "Water quiz", "instructions": "Answer both questions.", "questions": questions},
            "qa_report": {"approved": True, "score": 95, "key_check": {"ok": True}, "checks": {}}, "version": 1}


@pytest.fixture
def saved(monkeypatch):
    saved = {}

    def store(order, content, rubric, report, views, **kwargs):
        saved.update(work_order=order, content_json=content, answer_key=rubric, qa_report=report,
                     output_template_id=order["output_template_id"], **kwargs)
        return str(uuid4())

    def render(*args, **kwargs):
        return {"student_html": "<p>Student</p>", "answer_key_html": "<p>Teacher</p>"}

    monkeypatch.setattr(refiner.crew, "_store_assignment", store)
    monkeypatch.setattr(refiner, "render_views", render)
    monkeypatch.setattr(editor, "render_views", render)
    return saved


def test_reorder_keeps_the_weighted_guide_and_the_corrected_answer(saved):
    row = {**_row(), "key_corrections": {"2": "Ice crystals"}}
    before = deepcopy(row)
    edit = editor.editor_view(row)
    edit["questions"].reverse()
    editor.edit_sheet(row, row["teacher_id"], edit)
    corrected, open_item = saved["content_json"]["questions"]
    assert corrected["answer"] == saved["answer_key"]["answer_key"][0]["correct_answer"] == "Ice crystals"
    assert not set(quiz_key.ANSWER_DETAILS).intersection(corrected)
    assert open_item["criteria"] == row["content_json"]["questions"][0]["criteria"]
    assert saved["answer_key"]["total_points"] == 4
    assert saved["qa_report"]["assessment"]["coverage"][0]["questions"] == [1, 2]
    assert row == before


def test_file_quiz_without_a_scoring_guide_does_not_require_a_new_one():
    row = _row()
    row["work_order"].pop("assessment_plan")
    row["qa_report"] = {"from_file": {"kind": "pages"}}
    row["content_json"]["questions"][0].pop("criteria")
    assert "criteria" not in editor.editor_view(row)["questions"][0]


def test_manual_revision_requires_fresh_or_explicitly_confirmed_criteria(saved):
    row = _row()
    edit = editor.editor_view(row)
    first = edit["questions"][0]
    first["answer"] = "Water evaporates as the sun heats it."
    with pytest.raises(editor.EditProblem, match="Review"):
        editor.apply_edit(row, edit)
    first["criteria_confirmed"] = True
    editor.edit_sheet(row, row["teacher_id"], edit)
    question = saved["content_json"]["questions"][0]
    assert question["criteria"] == first["criteria"] and "explanation" not in question
    assert "solution_work" not in question
    assert not saved["answer_key"]["answer_key"][0]["scoring_notes"]
    assert not saved["qa_report"]["assessment"]["issues"]
    assert "key_check" not in saved["qa_report"] and "score" not in saved["qa_report"]
    assert trust.assessment_hold(saved)


def test_manual_guide_uses_the_existing_points_and_is_reviewed_even_if_only_the_guide_changed(saved):
    row = _row()
    edit = editor.editor_view(row)
    parts = edit["questions"][0]["criteria"]
    parts[1]["points"] = 1
    with pytest.raises(editor.EditProblem, match="adding up"):
        editor.apply_edit(row, edit)
    parts[1]["points"] = 2
    parts[1]["criterion"] = "Explains how water becomes vapor"
    editor.edit_sheet(row, row["teacher_id"], edit)
    assert saved["content_json"]["questions"][0]["criteria"] == parts
    assert saved["qa_report"]["edit"]["changed"] == [1]
    assert trust.assessment_hold(saved)


def test_deliberate_cut_updates_the_plan_and_still_waits_for_recheck(saved):
    row = _row()
    row["work_order"]["assessment_plan"]["skills"] = [
        {"name": "Water", "question_count": 1, "points": 3},
        {"name": "Ice", "question_count": 1, "points": 1}]
    row["content_json"]["questions"][1]["skill"] = "Ice"
    edit = editor.editor_view(row)
    edit["questions"].pop()
    editor.edit_sheet(row, row["teacher_id"], edit)
    assert saved["qa_report"]["assessment"]["coverage"][0]["points"] == 3
    assert saved["qa_report"]["checks"]["assessment_plan"]["pass"]
    plan = saved["work_order"]["assessment_plan"]
    assert (plan["question_count"], plan["total_points"]) == (1, 3)
    assert "Ice" in str(plan["notes"]) and row["work_order"]["assessment_plan"]["total_points"] == 4
    assert trust.assessment_hold(saved) and row["qa_report"]["approved"]


def test_adding_a_weighted_question_uses_a_selected_skill_and_its_code(saved):
    row = _row()
    row["work_order"]["assessment_plan"]["skills"].append(
        {"name": "Energy", "code": "4-PS3-1", "question_count": 1, "points": 1})
    edit = editor.editor_view(row)
    assert edit["quiz"]["skills"] == ["Water", "Energy"]
    edit["questions"].append({"question_text": "Explain the effect of heat.", "answer": "It raises temperature.",
                              "question_type": "open_response",
                              "criteria": [{"criterion": "Explains heat transfer", "points": 2}]})
    with pytest.raises(editor.EditProblem, match="skill"):
        editor.apply_edit(row, edit)
    edit["questions"][-1]["skill"] = "Energy"
    editor.edit_sheet(row, row["teacher_id"], edit)
    assert saved["content_json"]["questions"][-1]["standard_code"] == "4-PS3-1"
    assert saved["work_order"]["assessment_plan"]["total_points"] == 6
    assert saved["qa_report"]["checks"]["assessment_plan"]["pass"]
    assert trust.assessment_hold(saved)


def test_prompted_count_reduction_still_blocks_missing_criteria(saved, monkeypatch):
    row = {**_row(), "key_corrections": {"1": "Heat from the sun evaporates the water."}}
    candidate = deepcopy(quiz_key.corrected_copy(row)["content_json"])
    candidate["questions"].pop()
    monkeypatch.setattr(refiner, "_call_claude", lambda *a, **kw: json.dumps(candidate))
    result = refiner.refine_assignment(row, row["teacher_id"], "Remove question 2", client=object())
    assert result["applied"], result
    assert saved["work_order"]["assessment_plan"]["total_points"] == 3
    assert "criteria" in str(saved["qa_report"]["assessment"]["issues"])
    assert trust.assessment_hold(saved)


def test_generated_revision_carries_correction_and_checks_the_changed_question(saved, monkeypatch):
    row = {**_row(), "key_corrections": {"2": "Ice crystals"}}
    candidate = deepcopy(quiz_key.corrected_copy(row)["content_json"])
    candidate["questions"][0].update(question_text="Where did the puddle go? Explain.")
    candidate["questions"][0].pop("criteria")
    calls = []

    def respond(client, model, system, user, **kwargs):
        calls.append(user)
        if isinstance(system, list):
            return json.dumps(candidate)
        return json.dumps({"results": [{"question_number": 1, "correct": True}]})

    monkeypatch.setattr(refiner, "_call_claude", respond)
    result = refiner.refine_assignment(row, row["teacher_id"], "Reword question 1", client=object())
    assert result["applied"], result
    assert "Ice crystals" in calls[0] and "Old diagnosis." not in calls[0]
    assert len(calls) == 2 and "Ice crystals" not in calls[1]
    assert saved["answer_key"]["answer_key"][1]["correct_answer"] == "Ice crystals"
    assert saved["content_json"]["questions"][0]["criteria"] == row["content_json"]["questions"][0]["criteria"]
    assert not saved["answer_key"]["answer_key"][0]["scoring_notes"]
    assert trust.assessment_hold(saved)


def test_changed_model_answer_cannot_recycle_the_old_criteria(saved, monkeypatch):
    row = _row()
    candidate = deepcopy(row["content_json"])
    candidate["questions"][0].update(question_text="How does snow melt?", answer="It absorbs heat.")
    monkeypatch.setattr(refiner, "_call_claude", lambda *a, **kw: json.dumps(candidate))
    result = refiner.refine_assignment(row, row["teacher_id"], "Change question 1", client=object())
    assert not result["applied"] and not saved
    assert "criteria" in str(result["errors"])


@pytest.mark.parametrize("planned", [True, False])
def test_correct_key_drops_the_planned_review_and_keeps_approved_and_teacher_marks(monkeypatch, planned):
    row = _row()
    if not planned:
        row["work_order"].pop("assessment_plan")

    class Cursor:
        qa = None

        def execute(self, sql, params):
            if "UPDATE assignments SET key_corrections" in sql:
                row["key_corrections"] = params[0].adapted
            elif "UPDATE assignments SET qa_report" in sql:
                self.qa = params[0].adapted
            assert "UPDATE grades" not in sql and "UPDATE submissions" not in sql

        def fetchone(self):
            return row

        def fetchall(self):
            return [{"approved_at": True, "teacher_override": False}, {"approved_at": None, "teacher_override": True}]

    monkeypatch.setattr(grade_review, "lock_submissions", lambda *args, **kwargs: None)
    cur = Cursor()
    report = grade_review.fix_key(cur, row["assignment_id"], 2, "Ice crystals")
    assert report["approved_waiting"] == report["kept_your_marks"] == 1
    assert report["rescored"] == 0
    if planned:
        assert not cur.qa["approved"] and "key_check" not in cur.qa and "score" not in cur.qa
        assert trust.assessment_hold({**row, "qa_report": cur.qa})
    else:
        assert cur.qa is None


def test_correcting_an_approved_reading_cannot_leave_an_unresolved_partial_mark(monkeypatch):
    row = _row()

    class Cursor:
        def execute(self, sql, params):
            assert "UPDATE grades" not in sql

        def fetchone(self):
            return {"question_number": 1, "assignment_id": row["assignment_id"], "approved_at": True,
                    "points_possible": 3, "points_earned": 2, "student_response": "Water evaporates."}

    monkeypatch.setattr(grade_review, "_assignment", lambda *args: row)
    with pytest.raises(ValueError, match="reopen"):
        grade_review.change_grade(Cursor(), str(uuid4()), read="The sun heats the water.")
