"""An approved class pattern can make fresh practice through the normal Create turn."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools import class_summary_readings, create_orchestrator as orch, roster_privacy
from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, TEACHER_ID, turn, world  # noqa: F401
from tests.test_class_summary import new_id, paper, room  # noqa: F401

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


def intervention(template="warm_up"):
    return dict(class_id=CLASS_ID, action="from_mistake", summary_id=ARTIFACT_ID,
                intervention_question=2, template_id=template)


@pytest.mark.parametrize("template,count,support", [
    ("warm_up", 5, "questions_only"), ("worksheet", 6, "tutorial"), ("exit_ticket", 2, "questions_only"),
])
def test_intervention_rechecks_question_and_uses_only_instructional_text(classroom, monkeypatch, template, count, support):
    from src.lms_agents.tools import lulia_insights

    world, _, _ = classroom
    world["cls"]["question_counts"].update(worksheet=6, exit_ticket=2)

    def selected(cur, teacher_id, class_id, assignment_id, number):
        assert (teacher_id, class_id, assignment_id, number) == (TEACHER_ID, CLASS_ID, ARTIFACT_ID, 2)
        return {"question_number": 2, "focus": "Adding fractions", "standard_code": "4.NF.A.1",
                "question_text": "How many slices did Nora Test buy?", "title": "Private title",
                "example": {"wrote": "2/8", "key": "5/8"}, "lost_points": 12345}

    monkeypatch.setattr(lulia_insights, "intervention_focus", selected)
    turn(**intervention(template))
    (_, made), = world["enqueued"]
    assert made["topic"] == made["original_prompt"] == "Adding fractions"
    assert "How many slices" in made["lesson_step"]
    assert all(text not in str(made) for text in ["Nora", "STUDENT_", "2/8", "5/8", "Private title"])
    assert "12345" not in made["lesson_step"]
    assert made["class_id"] == CLASS_ID and made["standards_ids"] == ["4.NF.A.1"]
    assert (made["output_template_id"], made["question_count"], made["student_support"]) == (template, count, support)
    assert "_assigned_date" not in made and "source_assignment_id" not in made
    assert made["review_origin"] == {"class_id": CLASS_ID, "assignment_id": ARTIFACT_ID, "question_number": 2}


def test_intervention_stale_or_changed_priority_starts_no_thread(classroom, monkeypatch):
    from src.lms_agents.tools import lulia_insights

    world, _, _ = classroom
    for result in [None, {"question_number": 1, "focus": "New priority"}]:
        monkeypatch.setattr(lulia_insights, "intervention_focus", lambda *args: result)
        with pytest.raises(orch.CreateError, match="results have changed"):
            turn(**intervention())
    assert not world["enqueued"] and not world["saved"]


def test_create_api_rechecks_real_approved_marks_before_starting_each_material(room, monkeypatch):
    from src.lms_agents.routers import assignments, create

    cur, teacher, _, cls, _, _, sheet, kids = room
    for kid in kids[:5]:
        paper(cur, sheet, cls, kid, [(1, "private learner response", 1, 2)])
    made = []

    async def enqueue(order):
        made.append(order)
        return new_id()

    monkeypatch.setattr(assignments, "enqueue_generation", enqueue)
    monkeypatch.setattr(orch, "save_thread", lambda *args: None)  # keep the fixture transaction open
    api = FastAPI()
    api.include_router(create.router, prefix="/api/v1")
    api.dependency_overrides[create.get_db] = lambda: cur.connection
    api.dependency_overrides[create.require_teacher] = lambda: teacher
    body = {**intervention("exit_ticket"), "class_id": cls, "summary_id": sheet, "intervention_question": 1}
    with TestClient(api) as client:
        response = client.post("/api/v1/create/turns", json=body)
        assert response.status_code == 200 and response.json()["message"]["kind"] == "make", response.text
        cur.execute("UPDATE submissions SET approved_at=NULL WHERE assignment_id=%s", (sheet,))
        assert client.post("/api/v1/create/turns", json=body).status_code == 400
    order, = made
    assert (order["teacher_id"], order["class_id"], order["output_template_id"]) == (teacher, cls, "exit_ticket")
    assert order["topic"] == "Which fraction?" and not order["standards_ids"]
    assert all(word not in str(order) for word in ("private learner response", "Learner", "3/4", *kids))


def test_intervention_accepts_only_the_reviewed_identifiers_and_an_owned_sheet():
    from tests.test_scan_batches import _auth, _new_assignment, _new_class, _register

    owner, other = _register("intervention-owner"), _register("intervention-other")
    sheet = _new_assignment(owner["teacher_id"], _new_class(owner))
    client = TestClient(app)
    request = {**intervention(), "class_id": _new_class(other), "summary_id": sheet}
    for bad in ({"message": "Any text"}, {"thread_id": ARTIFACT_ID}, {"pattern_id": FIRST},
                {"template_id": "quiz_test"}, {"intervention_question": True}, {"intervention_question": 0},
                {"action": "make"}, {"class_id": "broken"}):
        response = client.post("/api/v1/create/turns", headers=_auth(other), json={**request, **bad})
        assert response.status_code == 422, response.text
    response = client.post("/api/v1/create/turns", headers=_auth(other), json=request)
    assert response.status_code == 404, response.text
