"""An approved class pattern can make fresh practice through the normal Create turn."""
import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools import class_summary_readings, create_orchestrator as orch, roster_privacy
from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, TEACHER_ID, turn, world  # noqa: F401

FIRST = "a" * 64
SECOND = "b" * 64


@pytest.fixture
def classroom(world, monkeypatch):
    world["cls"]["question_counts"] = {"warm_up": 5}
    sheet = {"title": "Fraction practice", "questions": [
        {"question_number": 1, "standard_code": "4.NF.A.2"},
        {"question_number": 2, "standard_code": "4.NF.A.1"}]}
    patterns = [
        {"id": FIRST, "label": "Added the denominators", "questions": [2],
         "example": {"n": 2, "wrote": "2/8", "key": "5/8"}},
        {"id": SECOND, "label": "Subtracted the numerators", "questions": [2],
         "example": {"n": 2, "wrote": "1/8", "key": "5/8"}}]
    def summary(cur, teacher_id, assignment_id, class_id):
        assert (teacher_id, assignment_id, class_id) == (TEACHER_ID, ARTIFACT_ID, CLASS_ID)
        return {"patterns": patterns}

    roster = roster_privacy.Roster([{"class_id": CLASS_ID, "class_number": 1, "display_name": "Nora Test"}])
    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, tid, aid: sheet)
    monkeypatch.setattr(orch, "_codes_of", lambda tid, cid, codes: [{"code": c, "short": c} for c in codes])
    monkeypatch.setattr(class_summary_readings, "read_summary", summary)
    monkeypatch.setattr(roster_privacy, "load_roster", lambda cur, tid: roster)
    return world, sheet, patterns


def make(pattern=FIRST):
    return turn(class_id=CLASS_ID, action="from_mistake", summary_id=ARTIFACT_ID,
                question_numbers=[2], pattern_id=pattern)


def test_create_makes_the_selected_mistake_with_its_standard_and_class_count(classroom):
    world, sheet, _ = classroom
    sheet["work_order"] = {"topic": "Adding fractions"}
    make(SECOND)
    (_, made), = world["enqueued"]
    assert made["original_prompt"] == "Adding fractions"
    assert "Subtracted the numerators" in made["topic"] and "1/8" in made["topic"]
    assert "Added the denominators" not in made["topic"]
    assert made["output_template_id"] == "warm_up" and made["question_count"] == 5
    assert made["standards_ids"] == ["4.NF.A.1"] and made["standards_origin"] == "matched"
    assert "_assigned_date" not in made and "prepared" not in made


def test_own_sheet_can_make_fresh_practice_without_a_standard_or_private_example(classroom):
    world, sheet, patterns = classroom
    sheet["questions"][1].pop("standard_code")
    sheet["title"] = "Fractions with Nora Test"
    patterns[0]["example"]["wrote"] = "Nora Test wrote 2/8"
    make()
    (_, made), = world["enqueued"]
    assert made["standards_ids"] == [] and made["standards_origin"] == "matched"
    assert made["original_prompt"] == "Fractions with a student"
    assert "Added the denominators" in made["topic"] and "Nora" not in str(made)
    assert "2/8" not in made["topic"] and "STUDENT_" not in made["topic"]


def test_stale_unnamed_and_ambiguous_patterns_make_nothing(classroom):
    world, _, patterns = classroom
    with pytest.raises(orch.CreateError, match="choose it again"):
        make(None)
    patterns[0]["label"] = None
    with pytest.raises(orch.CreateError, match="choose it again"):
        make()
    patterns[1]["questions"] = [1, 2]
    with pytest.raises(orch.CreateError, match="choose it again"):
        make(SECOND)
    assert not world["enqueued"]


def test_create_refuses_a_sheet_owned_by_another_teacher():
    from tests.test_scan_batches import _auth, _new_assignment, _new_class, _register

    owner, other = _register("mistake-owner"), _register("mistake-other")
    sheet = _new_assignment(owner["teacher_id"], _new_class(owner))
    response = TestClient(app).post("/api/v1/create/turns", headers=_auth(other), json={
        "action": "from_mistake", "class_id": _new_class(other), "summary_id": sheet,
        "question_numbers": [1], "pattern_id": FIRST})
    assert response.status_code == 404, response.text
