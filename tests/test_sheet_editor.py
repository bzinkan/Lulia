"""Editing a sheet by hand (Phase 112): change, remove, reorder and add questions, with no model call
unless Lulia is asked to write one, and a new version every time."""
import json
from copy import deepcopy
from uuid import uuid4

import pytest

from src.lms_agents.tools import sheet_editor
from src.lms_agents.tools.assignment_refiner import RefineUnavailable
from src.lms_agents.tools.sheet_editor import EditProblem, apply_edit, clean_text, editor_view, summary
from src.lms_agents.tools.trust import trust_summary

CONTENT = {
    "title": "Adding Fractions", "instructions": "Show your work.",
    "questions": [
        {"question_number": 1, "question_text": "2/7 + 3/7 =", "answer": "5/7", "difficulty": "easy",
         "standard_code": "5.NF.A.1", "solution_work": "2 + 3 = 5", "points": 1},
        {"question_number": 2, "question_text": "Which is larger?", "answer": "3/4", "difficulty": "medium",
         "standard_code": "5.NF.A.1", "options": ["3/4", "1/2"],
         "visual": {"type": "picture_choice", "options": ["3/4", "1/2"], "letters": True}},
        {"question_number": 3, "question_text": "Use the bars.", "answer": "1 1/8", "difficulty": "hard",
         "standard_code": "5.NF.A.2", "explanation": "because", "visual": {"type": "fraction_bar", "numerator": 3, "denominator": 8}},
    ],
}
KEY = {"answer_key": [
    {"question_number": 1, "correct_answer": "5/7", "points": 2, "acceptable_alternatives": ["five sevenths"], "scoring_notes": "n1"},
    {"question_number": 2, "correct_answer": "3/4", "points": 1, "acceptable_alternatives": [], "scoring_notes": ""},
    {"question_number": 3, "correct_answer": "1 1/8", "points": 3, "acceptable_alternatives": ["9/8"], "scoring_notes": "n3"},
], "total_points": 6}


def _row(**over):
    return {"assignment_id": str(uuid4()), "teacher_id": str(uuid4()), "status": "complete", "output_template_id": "worksheet",
            "content_json": deepcopy(CONTENT), "answer_key": deepcopy(KEY), "qa_report": {"score": 92, "key_check": {"ok": True}},
            "work_order": {"subject": "Math", "grade_level": "5"}, "version": 1, "design_theme": "retro_earth",
            "key_corrections": {}, **over}


def _as_is(row=None):
    view = editor_view(row or _row())
    return {"title": view["title"], "instructions": view["instructions"], "lulia_adds": 0,
            "questions": [{"from": q["from"], "question_text": q["question_text"], "answer": q["answer"],
                           "choices": q["choices"], "drop_drawing": False} for q in view["questions"]]}


def test_the_editor_opens_with_every_question_its_answer_and_its_choices():
    view = editor_view(_row(key_corrections={"1": "5/7 exactly"}))
    assert view["can_edit"] and (view["title"], view["instructions"]) == ("Adding Fractions", "Show your work.")
    assert [(q["from"], q["answer"], q["choices"], q["drawing"]) for q in view["questions"]] == [
        (1, "5/7 exactly", None, None), (2, "3/4", ["3/4", "1/2"], "picture_choice"), (3, "1 1/8", None, "fraction_bar")]


@pytest.mark.parametrize("over, words", [
    ({"status": "generating"}, "finished"), ({"output_template_id": "slide_deck"}, "slide deck"),
    ({"output_template_id": "label_diagram"}, "can't be edited"), ({"content_json": None}, "fixed copy"),
    ({"status": "discarded"}, "finished"),
])
def test_what_cannot_be_edited_says_why(over, words):
    row = _row(**over)
    assert editor_view(row)["can_edit"] is False and words in editor_view(row)["reason"]
    with pytest.raises(RefineUnavailable):
        apply_edit(row, {"questions": [{"from": 1}]})


def test_an_untouched_sheet_is_not_saved_again():
    with pytest.raises(EditProblem, match="Nothing has changed"):
        apply_edit(_row(), _as_is())


def test_removing_a_question_renumbers_and_leaves_the_others_exactly_as_they_were():
    edit = _as_is()
    edit["questions"].pop(0)
    content, rubric, record = apply_edit(_row(), edit)
    assert [q["question_number"] for q in content["questions"]] == [1, 2]
    for new, old in zip(content["questions"], CONTENT["questions"][1:]):
        assert {**new, "question_number": None} == {**old, "question_number": None}
    assert [(i["question_number"], i["correct_answer"], i["points"]) for i in rubric["answer_key"]] == [(1, "3/4", 1), (2, "1 1/8", 3)]
    assert rubric["answer_key"][1]["acceptable_alternatives"] == ["9/8"] and rubric["total_points"] == 4
    assert record["removed"] == [1] and record["reordered"] is False and summary(record) == "Removed 1 question."


def test_changing_words_and_answers_updates_the_key_and_drops_what_was_worked_out_for_the_old_ones():
    edit = _as_is()
    edit["questions"][0].update(question_text="3/9 + 4/9 =", answer="7/9")
    edit["questions"][2].update(answer="9/8")
    content, rubric, record = apply_edit(_row(), edit)
    first, third = content["questions"][0], content["questions"][2]
    assert (first["question_text"], first["answer"]) == ("3/9 + 4/9 =", "7/9") and "solution_work" not in first
    assert rubric["answer_key"][0] == {"question_number": 1, "correct_answer": "7/9", "acceptable_alternatives": [],
                                       "points": 2, "scoring_notes": ""}
    assert third["answer"] == "9/8" and "explanation" not in third and third["visual"] == CONTENT["questions"][2]["visual"]
    assert record["changed"] == [1, 3] and summary(record) == "Changed questions 1, 3."


def test_a_corrected_key_travels_with_its_question():
    edit = _as_is(_row(key_corrections={"3": "9/8"}))
    edit["questions"].pop(1)
    _, rubric, record = apply_edit(_row(key_corrections={"3": "9/8"}), edit)
    assert rubric["answer_key"][1]["correct_answer"] == "9/8" and record["changed"] == []


def test_order_new_questions_and_directions():
    edit = _as_is()
    edit["questions"] = [edit["questions"][2], edit["questions"][0], edit["questions"][1],
                         {"from": None, "question_text": "What is 1/2 of 8?", "answer": "4", "choices": ["2", "4"]}]
    edit["instructions"] = "Use a pencil."
    content, rubric, record = apply_edit(_row(), edit)
    assert [q["question_text"] for q in content["questions"]] == ["Use the bars.", "2/7 + 3/7 =", "Which is larger?", "What is 1/2 of 8?"]
    added = content["questions"][3]
    assert added == {"question_number": 4, "question_text": "What is 1/2 of 8?", "answer": "4", "difficulty": "medium",
                     "standard_code": "5.NF.A.1", "visual": {"type": "picture_choice", "options": ["2", "4"]}}
    assert rubric["answer_key"][3]["correct_answer"] == "4" and rubric["total_points"] == 7
    assert content["instructions"] == "Use a pencil." and record["added"] == [4] and record["reordered"] is True


def test_choices_can_be_changed_and_taken_out_and_a_drawing_removed():
    edit = _as_is()
    edit["questions"][1]["choices"] = ["3/4", "2/3", "1/2"]
    edit["questions"][2]["drop_drawing"] = True
    content, _, record = apply_edit(_row(), edit)
    assert content["questions"][1]["visual"] == {"type": "picture_choice", "options": ["3/4", "2/3", "1/2"], "letters": True}
    assert content["questions"][1]["options"] == ["3/4", "2/3", "1/2"] and "visual" not in content["questions"][2]
    assert record["changed"] == [2, 3]
    edit = _as_is()
    edit["questions"][1]["choices"] = []
    assert "visual" not in apply_edit(_row(), edit)[0]["questions"][1]


@pytest.mark.parametrize("change, words", [
    (lambda e: e["questions"].clear(), "at least one question"),
    (lambda e: e["questions"][0].update(question_text="  "), "Question 1 has no words"),
    (lambda e: e["questions"][0].update(answer=""), "Question 1 needs an answer"),
    (lambda e: e["questions"].append({"from": None, "question_text": "Why?", "answer": ""}), "Question 4 needs an answer"),
    (lambda e: e["questions"].append({"from": 9, "question_text": "x", "answer": "y"}), "Reload the page"),
    (lambda e: e["questions"].append(dict(e["questions"][0])), "Reload the page"),
    (lambda e: e["questions"][1].update(choices=["only one"]), "at least two choices"),
    (lambda e: e["questions"][2].update(choices=["a", "b"]), "already has a drawing"),
    (lambda e: e.update(title=" "), "Give the sheet a title"),
    (lambda e: e.update(lulia_adds=13), "up to 12"),
    (lambda e: e["questions"].extend({"from": None, "question_text": "q", "answer": "a"} for _ in range(38)), "up to 40"),
])
def test_what_cannot_be_saved_is_said_plainly(change, words):
    edit = _as_is()
    change(edit)
    with pytest.raises(EditProblem, match=words):
        apply_edit(_row(), edit)


def test_what_a_teacher_types_never_becomes_markup():
    assert clean_text("Is 3 < 5 or 5<7 ?", 99) == "Is 3 < 5 or 5<7 ?"
    assert clean_text("H<sub>2</sub>O is <b>wet</b>", 99) == "H<sub>2</sub>O is <b>wet</b>"
    for bad in ("<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<b onclick=x>", "<iframe src='file:///etc/passwd'>",
                "</style><!-- x", "<IMG/SRC=x>"):
        cleaned = clean_text(bad, 99)
        assert not __import__("re").search(r"<(?!/?b>)[A-Za-z/!?]", cleaned), cleaned
    edit = _as_is()
    edit["questions"][0]["question_text"] = "<img src=x onerror=alert(1)> Add"
    row = _row()
    content, rubric, _ = apply_edit(row, edit)
    from src.lms_agents.tools.assignment_refiner import render_views
    views = render_views("worksheet", content, rubric, "retro_earth", work_order=row["work_order"])
    assert "<img src=x" not in views["student_html"] and "<img src=x" not in views["answer_key_html"]


def test_the_illustration_follows_its_question_or_goes_with_it():
    content = deepcopy(CONTENT)
    content.update(instructional_image={"question_number": 2, "description": "A bar cut into eight equal parts"}, worksheet_artwork="/9j/abc")
    row = _row(content_json=content)
    edit = _as_is(row)
    edit["questions"].pop(0)
    assert apply_edit(row, edit)[0]["instructional_image"]["question_number"] == 1
    edit = _as_is(row)
    edit["questions"][1]["question_text"] = "Something else entirely"
    moved = apply_edit(row, edit)[0]
    assert "instructional_image" not in moved and "worksheet_artwork" not in moved


def test_words_the_teacher_wrote_are_not_called_checked():
    qa = {"score": 92, "edit": {"changed": [1], "added": [], "removed": []}}
    assert trust_summary(qa, has_content=True, source=None)["key_checked"] is False
    assert "Edited by you" in trust_summary(qa, has_content=True, source=None)["label"]
    assert trust_summary({"score": 92, "edit": {"changed": [], "added": [], "removed": [2]}}, has_content=True, source=None)["key_checked"]
    assert trust_summary({**qa, "key_check": {"problems": []}}, has_content=True, source=None)["key_checked"]


def test_lulia_writes_only_the_questions_asked_for(monkeypatch):
    asked = {}

    def refine(source, teacher_id, message, *, question_count=None, client=None):
        asked.update(source=source, message=message, count=question_count)
        return {"applied": True, "assignment_id": "new", "version": 2, "summary": "Added 2."}

    monkeypatch.setattr(sheet_editor, "refine_assignment", refine)
    edit = _as_is()
    edit["questions"].pop(2)
    edit["questions"][0]["answer"] = "five sevenths"
    edit["lulia_adds"] = 2
    out = sheet_editor.edit_sheet(_row(), "t", edit)
    assert asked["count"] == 4 and "Add 2 more questions" in asked["message"] and "unchanged" in asked["message"]
    sent = asked["source"]
    assert [q["question_text"] for q in sent["content_json"]["questions"]] == ["2/7 + 3/7 =", "Which is larger?"]
    assert sent["answer_key"]["answer_key"][0]["correct_answer"] == "five sevenths" and sent["key_corrections"] == {}
    assert "key_check" not in sent["qa_report"] and out["summary"] == "Changed question 1; removed 1 question; added 2 questions."

    monkeypatch.setattr(sheet_editor, "refine_assignment", lambda *a, **k: {"applied": False, "note": "x"})
    failed = sheet_editor.edit_sheet(_row(), "t", edit)
    assert failed["applied"] is False and "nothing was saved" in failed["note"]


def test_saving_makes_a_new_version_and_takes_its_place_on_the_calendar_and_in_the_pack():
    from fastapi.testclient import TestClient
    from psycopg2.extras import Json
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("sheet-editor"), _register("sheet-editor-other")
    class_id, tid = _new_class(teacher), teacher["teacher_id"]
    plan_id, aid = str(uuid4()), str(uuid4())
    progress = {"completed": 1, "total": 1, "assignments": [{"day": "mon", "assignment_id": aid, "status": "complete"}],
                "materials": [{"day": "mon", "assignment_id": aid}]}
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', '2031-03-03', 'complete', %s)""", plan_id, class_id, tid,
         Json({"daily_plans": [{"day": "mon", "title": "Fractions"}], "generation_progress": progress}))
    _sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, plan_id, title, output_template_id, output_format, status,
                                     assigned_date, version, content_json, questions, answer_key, work_order, qa_report, design_theme)
            VALUES (%s, %s, %s, %s, 'Adding Fractions', 'worksheet', 'html', 'complete', '2031-03-03', 1, %s, %s, %s, %s, %s, 'retro_earth')""",
         aid, class_id, tid, plan_id, Json(CONTENT), Json(CONTENT["questions"]), Json(KEY),
         Json({"subject": "Math", "grade_level": "5"}), Json({"score": 92}))
    client, stranger = TestClient(app, headers=_auth(teacher)), TestClient(app, headers=_auth(other))

    opened = client.get(f"/api/v1/assignments/{aid}").json()["editor"]
    assert opened["can_edit"] and len(opened["questions"]) == 3
    body = {"title": opened["title"], "instructions": opened["instructions"], "questions": [
        {"from": 1, "question_text": "2/7 + 3/7 =", "answer": "5/7"},
        {"from": None, "question_text": "1/5 + 1/5 =", "answer": "2/5"}]}
    assert stranger.post(f"/api/v1/assignments/{aid}/edit", json=body).status_code == 403
    assert client.post(f"/api/v1/assignments/{uuid4()}/edit", json=body).status_code == 404
    bad = client.post(f"/api/v1/assignments/{aid}/edit", json={**body, "questions": []})
    assert bad.status_code == 400 and "at least one question" in bad.json()["error"]

    saved = client.post(f"/api/v1/assignments/{aid}/edit", json=body)
    assert saved.status_code == 200, saved.text
    out = saved.json()
    assert out["applied"] and out["version"] == 2 and out["plan_replaced"] is True and out["summary"] == "Removed 2 questions; added 1 question."
    new = client.get(f"/api/v1/assignments/{out['assignment_id']}").json()
    assert (new["question_count"], new["version"], new["source_assignment_id"]) == (2, 2, aid)
    assert "1/5" not in json.dumps(client.get(f"/api/v1/assignments/{aid}").json()["questions"])      # the old one is kept
    assert "2/5" not in new["student_html"] and "lulia-editing" not in new["student_html"]
    day = client.get("/api/v1/teacher-calendar/days", params={"class_id": class_id, "start": "2031-03-03", "end": "2031-03-07"}).json()["days"][0]
    assert [m["assignment_id"] for m in day["materials"]] == [out["assignment_id"]]
    pack = client.get(f"/api/v1/next-week/{plan_id}").json()
    assert pack["status"] == "complete" and [a["assignment_id"] for a in pack["assignments"]] == [out["assignment_id"]]
