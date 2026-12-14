"""A model edit of a Reader sheet must still be backed by what the teacher selected."""
import json
from copy import deepcopy

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.routers import assignments
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools.google_integration_sync import transaction
from tests.test_reader_sources import lab


@pytest.fixture
def quiz(lab, monkeypatch):
    lab.app.include_router(assignments.router)
    monkeypatch.setattr(crew, "_get_client", object)
    source = {"kind": "pdf", "action": "quiz_test", "title": "Pond life", "blocks": [
        {"id": 2, "text": "Algae use sunlight to grow. Snails eat algae."},
        {"id": 5, "text": "Fish in the pond eat snails."},
    ]}
    made = lab.post(source, question_count=2)
    assert made.status_code == 200, made.text
    aid = made.json()["artifact"]["assignment_id"]
    order = lab.send.call_args.args[0].data["work_order"]
    content = {"title": "Pond life", "questions": [
        {"question_number": 1, "question_text": "What helps algae grow?", "answer": "Sunlight", "difficulty": "easy"},
        {"question_number": 2, "question_text": "What do snails eat?", "answer": "Algae", "difficulty": "easy"},
    ]}
    key = {"answer_key": [
        {"question_number": 1, "correct_answer": "Sunlight", "source_ref": "Page 2", "points": 2},
        {"question_number": 2, "correct_answer": "Algae", "source_ref": "Page 2", "points": 1},
    ]}
    crew._store_assignment(order, content, key, {"checks": {"reader_evidence": {"pass": True}}}, {},
                           assignment_id=aid, generated=True)
    changed = deepcopy(content)
    changed["questions"][1].update(question_text="Which animal eats snails?", answer="Fish")
    return f"/assignments/{aid}/refine", changed


def test_reader_edit_checks_new_evidence_and_keeps_untouched_key(lab, quiz, monkeypatch):
    path, changed = quiz
    prompts = []

    def model(client, model, system, user, **kwargs):
        prompts.append(user)
        return json.dumps(changed if isinstance(system, list) else {
            "results": [{"question_number": 2, "correct": True, "source_ref": "Page 5"}]})

    monkeypatch.setattr(refiner, "_call_claude", model)
    response = lab.client.post(path, json={"message": "Replace question 2."})
    assert response.status_code == 200 and response.json()["applied"], response.text[:250]
    with transaction() as cur:
        cur.execute("SELECT answer_key, file_paths FROM assignments WHERE assignment_id=%s",
                    (response.json()["assignment_id"],))
        saved = cur.fetchone()
    first, second = saved["answer_key"]["answer_key"]
    assert first["source_ref"] == "Page 2" and first["points"] == 2
    assert second.get("source_ref") == "Page 5" and second["correct_answer"] == "Fish"
    assert "Page 5" in saved["file_paths"]["answer_key_html"]
    assert "Page 5" not in saved["file_paths"]["student_html"]
    assert len(prompts) == 2 and all("Fish in the pond eat snails." in p and "Page 2" in p for p in prompts)
    assert "What helps algae grow?" not in prompts[1]


@pytest.mark.parametrize("verdict", [
    {}, {"results": [{"question_number": 2, "correct": True}]},
    {"results": [{"question_number": 2, "correct": True, "source_ref": "Page 3"}]},
    {"results": [{"question_number": 2, "correct": True, "source_ref": "Page 5"}] * 2},
])
def test_reader_edit_cannot_inherit_old_check_when_new_answer_is_unsupported(lab, quiz, monkeypatch, verdict):
    path, changed = quiz
    monkeypatch.setattr(refiner, "_call_claude", lambda c, m, system, *a, **kw:
                        json.dumps(changed if isinstance(system, list) else verdict))
    response = lab.client.post(path, json={"message": "Replace question 2."})
    assert response.status_code == 200 and not response.json()["applied"], response.text[:250]
    with transaction() as cur:
        cur.execute("SELECT count(*) AS n FROM assignments WHERE teacher_id=%s", (lab.teacher,))
        assert cur.fetchone()["n"] == 1


def test_reader_edit_rechecks_grade_before_model(lab, quiz, monkeypatch):
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='6' WHERE class_id=%s", (lab.classroom,))
    calls = []
    monkeypatch.setattr(refiner, "_call_claude", lambda *a, **kw: calls.append(a) or "{}")
    response = lab.client.post(quiz[0], json={"message": "Replace question 2."})
    assert response.status_code == 409 and not calls


def test_reader_edit_rechecks_grade_before_saving(lab, quiz, monkeypatch):
    path, changed = quiz

    def model(client, model, system, user, **kwargs):
        if isinstance(system, list):
            return json.dumps(changed)
        with transaction() as cur:
            cur.execute("UPDATE classes SET grade_level='6' WHERE class_id=%s", (lab.classroom,))
        return json.dumps({"results": [{"question_number": 2, "correct": True, "source_ref": "Page 5"}]})

    monkeypatch.setattr(refiner, "_call_claude", model)
    response = lab.client.post(path, json={"message": "Replace question 2."})
    assert response.status_code == 409
    with transaction() as cur:
        cur.execute("SELECT count(*) AS n FROM assignments WHERE teacher_id=%s", (lab.teacher,))
        assert cur.fetchone()["n"] == 1


def test_reader_edit_keeps_roster_out_of_model(lab, quiz, monkeypatch):
    calls = []
    monkeypatch.setattr(refiner, "_call_claude", lambda *a, **kw: calls.append(a) or "{}")
    response = lab.client.post(quiz[0], json={"message": "Rewrite for Rowan Sparks."})
    assert response.status_code in (409, 422) and not calls
    assert "Rowan" not in response.text


@pytest.mark.parametrize("failure", ["writer", "checker", "rejected"])
def test_reader_edit_diagnostics_never_echo_source(lab, quiz, monkeypatch, caplog, failure):
    path, changed = quiz
    secret = "Fish in the pond eat snails."
    caplog.set_level("INFO", logger=refiner.__name__)

    def model(client, model, system, user, **kwargs):
        if isinstance(system, list) and failure != "writer":
            return json.dumps(changed)
        if failure == "rejected":
            return json.dumps({"results": [{"question_number": 2, "correct": False, "note": secret}]})
        raise RuntimeError(secret)

    monkeypatch.setattr(refiner, "_call_claude", model)
    response = lab.client.post(path, json={"message": "Replace question 2."})
    assert response.status_code == (200 if failure == "rejected" else 502)
    assert secret not in caplog.text


def test_reader_edit_blocks_new_student_details_before_answer_checker(lab, quiz, monkeypatch):
    path, changed = quiz
    changed["questions"][1]["question_text"] = "What animal does Rowan Sparks feed?"
    prompts = []

    def model(client, model, system, user, **kwargs):
        prompts.append(user)
        return json.dumps(changed if isinstance(system, list) else {
            "results": [{"question_number": 2, "correct": True, "source_ref": "Page 5"}]})

    monkeypatch.setattr(refiner, "_call_claude", model)
    response = lab.client.post(path, json={"message": "Replace question 2."})
    assert response.status_code == 409
    assert not any("Rowan" in prompt for prompt in prompts)
