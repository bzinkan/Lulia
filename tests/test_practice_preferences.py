"""One-off worksheet and pack preferences never mutate the class or bypass an explicit request."""
from copy import deepcopy
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.tools.class_supports import PracticePreferences
from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401


@pytest.mark.parametrize("bad", [
    {"question_count": 3}, {"question_count": 25}, {"question_count": 6.5},
    {"worked_example": "yes"}, {"level": "unknown"}, {"student_name": "unwanted"},
    {"worksheet_columns": "force_two"}, {"worksheet_columns": 1}, {"worksheet_columns": ["single"]},
    {"worksheet_print_size": "12px"}, {"worksheet_print_size": True}, {"worksheet_print_size": ["large"]},
    {"answer_space": "free text"}, {"answer_space": True}, {"answer_space": ["box"]},
])
def test_invalid_preferences_are_rejected(bad):
    from src.lms_agents.routers.create import TurnRequest
    from src.lms_agents.routers.next_week import NextWeekPreviewRequest

    for model in (TurnRequest, NextWeekPreviewRequest):
        with pytest.raises(ValueError):
            model(class_id=CLASS_ID, practice_preferences=bad)


def test_one_worksheet_then_back_to_defaults(world):  # noqa: F811
    world["cls"].update(level="challenge", question_counts={"worksheet": 12},
                        instructional_supports=["worked_example", "reasoning"])
    once = PracticePreferences(level="easier", question_count=6, worked_example=False)
    out = turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=once)
    assert "6 questions" in out["message"]["text"]
    turn(thread_id=out["thread_id"], action="make", template_id="worksheet")
    (_, first), (_, second) = world["enqueued"]
    assert first["question_count"] == 6 and first["level"] == "easier"
    assert first["instructional_supports"] == ["reasoning"] and "student_support" not in first
    assert second["question_count"] == 12 and second["level"] == "challenge"
    assert second["student_support"] == "tutorial"
    assert world["cls"]["question_counts"] == {"worksheet": 12}


def test_worksheet_choices_yield_to_current_request_and_skip_other_materials(world):  # noqa: F811
    world["cls"].update(level="easier", question_counts={"worksheet": 10, "exit_ticket": 3})
    once = PracticePreferences(level="challenge", question_count=6, worked_example=True)
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=once)
    turn(message="8 questions on comparing fractions", class_id=CLASS_ID,
         student_support="reading", practice_preferences=once)
    turn(message="comparing fractions", class_id=CLASS_ID, template_id="exit_ticket", practice_preferences=once)
    (_, first), (_, second), (_, ticket) = world["enqueued"]
    assert first["question_count"] == 6 and first["student_support"] == "tutorial"
    assert second["question_count"] == 8 and second["student_support"] == "reading"
    assert ticket["question_count"] == 3 and ticket["level"] == "easier" and "student_support" not in ticket


def test_preview_overrides_are_grade_capped_and_do_not_change_saved_settings(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("practice-choices")
    cid = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '2', subject = 'Math' WHERE class_id = %s::uuid", cid)
    client = TestClient(app, headers=_auth(teacher))
    initial = {"class_id": cid, "level": "easier", "question_counts": {"worksheet": 5, "exit_ticket": 3},
               "instructional_supports": ["clear_steps", "worked_example"]}
    assert client.put("/api/v1/next-week/class-settings", json=initial).status_code == 200
    seen = []
    monkeypatch.setattr(next_week, "run_planner", lambda **kw: seen.append(kw) or {"daily_plans": []})
    body = {"class_id": cid, "week_start": "2026-11-30", "note": "Fractions"}
    once = {"level": "challenge", "question_count": 16, "worked_example": False,
            "answer_space": "box", "worksheet_print_size": "extra_large", "worksheet_columns": "single"}
    for data in ({**body, "practice_preferences": once}, body):
        assert client.post("/api/v1/next-week/preview", json=data).status_code == 200
    first, second = seen
    assert first["level"] == "challenge" and first["question_counts"]["worksheet"] == 8
    assert first["question_counts"]["exit_ticket"] == 3 and first["practice_preferences"] == once
    assert second["level"] == "easier" and second["question_counts"]["worksheet"] == 5
    assert "practice_preferences" not in second
    saved = client.get("/api/v1/next-week/focus", params={"class_id": cid}).json()["class_settings"]
    assert saved["instructional_supports"] == initial["instructional_supports"]
    assert saved["answer_space"] == saved["worksheet_print_size"] == saved["worksheet_columns"] == "normal"


def test_saved_answer_space_is_private_to_the_class_and_clearable():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("class-space")
    cid, other_class = _new_class(teacher), _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    other = TestClient(app, headers=_auth(_register("other-space")))
    settings = "/api/v1/next-week/class-settings"
    focus = "/api/v1/next-week/focus"
    saved = client.put(settings, json={"class_id": cid, "answer_space": "lines", "grouping": ["partner"]})
    assert saved.status_code == 200 and saved.json()["answer_space"] == "lines"
    assert client.get(focus, params={"class_id": other_class}).json()["class_settings"]["answer_space"] == "normal"
    assert other.get(focus, params={"class_id": cid}).status_code in (403, 404)
    assert other.put(settings, json={"class_id": cid, "answer_space": "box"}).status_code in (403, 404)
    assert client.put(settings, json={"class_id": cid, "answer_space": "3 inches"}).status_code == 422
    assert client.get(focus, params={"class_id": cid}).json()["class_settings"]["answer_space"] == "lines"
    changed = client.put(settings, json={"class_id": cid, "answer_space": "box"})
    assert changed.json()["answer_space"] == "box" and changed.json()["grouping"] == ["partner"]
    assert client.put(settings, json={"class_id": cid, "level": "easier"}).json()["answer_space"] == "box"
    cleared = client.put(settings, json={"class_id": cid, "answer_space": "normal"}).json()
    assert cleared["answer_space"] == "normal" and cleared["level"] == "easier"
    assert _sql("SELECT template_prefs ? 'answer_space' FROM classes WHERE class_id=%s::uuid "
                "AND teacher_id=%s::uuid", cid, teacher["teacher_id"]) == [(False,)]


def test_answer_space_resolves_request_then_once_then_class_for_questions_only(world):  # noqa: F811
    world["cls"].update(answer_space="lines", instructional_supports=["worked_example", "reasoning"])
    once = PracticePreferences(answer_space="box")
    turn(message="comparing fractions", class_id=CLASS_ID, student_support="questions_only", practice_preferences=once)
    turn(message="comparing fractions with writing lines", class_id=CLASS_ID, practice_preferences=once)
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=PracticePreferences(answer_space="normal"))
    turn(message="comparing fractions", class_id=CLASS_ID, student_support="questions_only")
    turn(message="comparing fractions", class_id=CLASS_ID, template_id="exit_ticket", practice_preferences=once)
    orders = [job for _, job in world["enqueued"]]
    assert [job.get("answer_space") for job in orders] == ["box", "lines", None, "lines", None]
    assert orders[0]["student_support"] == "questions_only" and "instructional_supports" not in orders[0]
    assert world["cls"]["answer_space"] == "lines"


@pytest.mark.parametrize("phrase,expected", [
    ("show a blank work box", "box"), ("provide calculation boxes", "box"),
    ("add three extra lines", "lines"), ("show ruled lines", "lines"), ("lines for writing", "lines"),
    ("no extra answer space", "normal"), ("avoid answer lines", "normal"),
    ("do not add a work box", "normal"), ("no extra lines", "normal"),
    ("skip my class defaults", "normal"), ("standard writing space", "normal"), ("standard space", "normal"),
    ("no work boxes, add ruled lines", "lines"), ("ignore defaults, draw an answer box", "box"),
    ("questions only about number lines", "box"),
])
def test_explicit_answer_space_language(phrase, expected):
    from src.lms_agents.tools import class_supports
    assert class_supports.answer_space({"answer_space": "box"}, phrase) == expected
    assert class_supports.answer_space({"answer_space": {"unknown": True}}) == "normal"


def test_week_worksheet_uses_reviewed_space_and_leaves_teacher_revisions_alone():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders

    def orders(edited):
        day = {"day": "mon", "date": "2027-01-11", "topic": "Fractions",
               "work_orders": [dict(output_template_id=t, variant=t, question_count=4,
                                    config={"teacher_changed": edited}) for t in ("worksheet", "student_slides")]}
        plan = {"daily_plans": [day], "day_shape": {"answer_space": "lines"}}
        return _build_plan_work_orders(str(uuid4()), plan, "class", "teacher", "Math", "6")

    work, slides = orders(False)
    assert work["fresh"] and work["work_order"]["answer_space"] == "lines"
    assert "answer_space" not in slides["work_order"]
    assert all("answer_space" not in job["work_order"] for job in orders(True))


def question(number, **extra):
    return {"question_number": number, "question_text": f"Explain solution {number}.",
            "question_type": "short_answer", "answer": f"PRIVATE_{number}", **extra}


@pytest.mark.parametrize("space", ["lines", "box"])
def test_only_eligible_writing_tasks_gain_space_and_answers_stay_private(space):
    from src.lms_agents.tools import worksheet_layout
    from src.lms_agents.tools.template_renderer import render_template

    as_order = dict(output_template_id="worksheet", answer_space=space, subject="Math", grade_level="7")
    other = "box" if space == "lines" else "lines"
    qs = [question(1, print_layout={"labels": True}), question(2, print_layout={"space": other}),
          question(3, choices=["A", "B"]), question(4, options=["A", "B"]),
          question(5, question_type="true_false"), question(6, question_type="multiple_choice"),
          question(7, question_type="fill_in_blank"), question(8, question_type="multi_select"),
          question(9, question_type="matching"), question(10, question_type="fill_in_the_blank")]
    content = {"title": "Practice", "questions": qs}
    original = deepcopy(content)
    worksheet_layout.apply_answer_space(as_order, content)
    worksheet_layout.apply_answer_space(as_order, content)
    assert qs[0]["print_layout"] == {"labels": True, "space": space}
    assert qs[1:] == original["questions"][1:]
    assert all(new["answer"] == old["answer"] for new, old in zip(qs, original["questions"]))
    pages = {"title": "Practice", "questions": qs[:2]}
    student = render_template("worksheet", pages, answer_key=False)
    key = render_template("worksheet", pages, answer_key=True)
    assert student.count('<div data-extra-space="lines">') == student.count('<div data-extra-space="box">') == 1
    assert '<div data-extra-space=' not in key and "PRIVATE_1" in key and "PRIVATE_" not in student


def test_space_exclusions_cover_picture_responses_sources_and_assessments():
    from src.lms_agents.tools import class_supports, worksheet_layout

    for isolated in ({"output_template_id": "quiz_test"}, {"delivery": "student_slides"}, {"browser_material": True},
                     {"reader_source": True}, {"sources": ["text"]}, {"assessment_plan": {"purpose": "quiz"}},
                     {"no_standards": True}, {"shape_reference": {"questions": [1]}}):
        order = {"output_template_id": "worksheet", **isolated}
        class_supports.apply(order, {"answer_space": "lines", "worksheet_print_size": "large", "worksheet_columns": "single"})
        assert not any(key in order for key in class_supports.LAYOUT_FIELDS)
        content = {"questions": [question(1)]}
        worksheet_layout.apply_answer_space(
            {**order, "answer_space": "box", "worksheet_print_size": "large", "worksheet_columns": "single"}, content)
        assert "print_layout" not in content["questions"][0] and "layout" not in content
    order = {"output_template_id": "worksheet", "answer_space": "box"}
    for content in ({"questions": [question(1)], "figures": [{}]}, {"questions": [question(1)], "sources": [{}]},
                    {"questions": [question(1, visual={"type": "unknown_drawing"})]},
                    {"questions": [question(1, visual={"type": "clock", "time": "3:00", "answer_box": True})]}):
        worksheet_layout.apply_answer_space(order, content)
        assert "print_layout" not in content["questions"][0]


@pytest.mark.parametrize("extra", [True, False])
def test_reduced_copy_keeps_actual_retained_layout_and_rejects_model_layouts(monkeypatch, extra):
    from src.lms_agents.tools import accommodation_engine as engine

    source = {"layout": {"text_size": "large", "columns": "single"}, "_font_size_min": 18,
              "questions": [question(1, print_layout={"space": "lines"}), question(2),
                            question(3, print_layout={"space": "box"}), question(4)]}
    replies = iter([{"questions": [question(3), question(2, print_layout={"space": "box"})],
                     "layout": {"text_size": "normal"}, "_font_size_min": 10,
                     "_extra_answer_space": not extra, "_checklist_format": True},
                    {"supports_ok": True, "verified_numbers": [3, 2]}])

    def respond(**_):
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(next(replies)))])

    monkeypatch.setattr(engine, "llm_api_key", lambda: "stub")
    monkeypatch.setattr(engine, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=respond)))
    profile = {"modifications": {"reduce_questions_pct": 50, "extra_answer_space": extra}}
    result = engine.apply_modifications(source, profile, grade="4")
    assert result["layout"] == {"text_size": "large", "columns": "single"}
    assert result["_font_size_min"] == 18 and "_checklist_format" not in result
    assert result.get("_extra_answer_space", False) is extra
    assert result["questions"] == [source["questions"][2], source["questions"][1]]
    assert source["questions"][0]["print_layout"] == {"space": "lines"}


def test_saved_print_size_is_private_reversible_and_preserves_other_defaults():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("class-print")
    cid, sibling = _new_class(teacher), _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    other = TestClient(app, headers=_auth(_register("other-print")))
    settings = "/api/v1/next-week/class-settings"
    focus = "/api/v1/next-week/focus"
    payload = {"class_id": cid, "worksheet_print_size": "extra_large"}
    assert client.put(settings, json={**payload, "answer_space": "box"}).json()["worksheet_print_size"] == "extra_large"
    assert other.put(settings, json=payload).status_code in (403, 404)
    assert client.put(settings, json={**payload, "worksheet_print_size": "12px"}).status_code == 422
    assert client.get(focus, params={"class_id": sibling}).json()["class_settings"]["worksheet_print_size"] == "normal"
    assert client.get(focus, params={"class_id": cid}).json()["class_settings"]["worksheet_print_size"] == "extra_large"
    result = client.put(settings, json={**payload, "worksheet_print_size": "normal"}).json()
    assert result["worksheet_print_size"] == "normal" and result["answer_space"] == "box"
    assert _sql("SELECT template_prefs ? 'worksheet_print_size' FROM classes WHERE class_id=%s::uuid "
                "AND teacher_id=%s::uuid", cid, teacher["teacher_id"]) == [(False,)]


def test_print_size_resolves_request_then_once_then_class(world):  # noqa: F811
    world["cls"]["worksheet_print_size"] = "large"
    once = PracticePreferences(worksheet_print_size="extra_large")
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=once)
    turn(message="comparing fractions with standard print", class_id=CLASS_ID, practice_preferences=once)
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=PracticePreferences(worksheet_print_size="normal"))
    turn(message="comparing fractions", class_id=CLASS_ID, student_support="questions_only")
    turn(message="comparing fractions", class_id=CLASS_ID, template_id="exit_ticket", practice_preferences=once)
    assert [job.get("worksheet_print_size") for _, job in world["enqueued"]] == ["extra_large", None, None, "large", None]
    assert world["cls"]["worksheet_print_size"] == "large"


@pytest.mark.parametrize("request_text,expected", [
    ("Use extra-large print", "extra_large"), ("make the font bigger", "large"),
    ("Don't make the text larger", "normal"), ("do not make the font bigger", "normal"),
    ("Please don’t make print larger", "normal"), ("do not make the diagram bigger", "extra_large"),
    ("large print please", "large"), ("no large print", "normal"), ("use normal text", "normal"),
    ("skip my class defaults", "normal"), ("large numbers", "extra_large"), ("larger diagrams", "extra_large"),
])
def test_class_print_size_request_language(request_text, expected):
    from src.lms_agents.tools.class_supports import worksheet_print_size
    assert worksheet_print_size({"worksheet_print_size": "extra_large"}, request_text) == expected
    assert worksheet_print_size({"worksheet_print_size": {"invalid": True}}) == "normal"


def test_approved_print_size_requires_a_fresh_worksheet_and_preserves_key_and_supports():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders
    from src.lms_agents.tools import worksheet_layout
    from src.lms_agents.tools.template_renderer import render_template

    day = {"day": "mon", "date": "2027-01-11", "topic": "Fractions",
           "work_orders": [dict(output_template_id=t, variant=t, question_count=4, config={})
                           for t in ("worksheet", "student_slides")]}
    plan = {"daily_plans": [day], "day_shape": {"worksheet_print_size": "large"}}
    job, slides = _build_plan_work_orders(str(uuid4()), plan, "class", "teacher", "Math", "6")
    order = job["work_order"]
    assert job["fresh"] and order["worksheet_print_size"] == "large"
    assert "worksheet_print_size" not in slides["work_order"]
    sheet = {"title": "Practice", "questions": [question(1)], "layout": {"work_space": "medium"}}
    original = deepcopy(sheet)
    worksheet_layout.apply_answer_space(order, sheet)
    worksheet_layout.apply_answer_space(order, sheet)
    assert sheet == {**original, "layout": {"work_space": "medium", "text_size": "large"}}
    student = render_template("worksheet", sheet)
    key = render_template("worksheet", sheet, answer_key=True)
    assert 'zoom: 1.2;' in student and 'zoom: 1.2;' in key
    assert 'PRIVATE_1' not in student and 'PRIVATE_1' in key
    no_layout = {**original, "layout": None}
    worksheet_layout.apply_answer_space(order, no_layout)
    assert no_layout["layout"] == {"text_size": "large"}
    supported = {**original, "_font_size_min": 18, "layout": {"text_size": "extra_large"}}
    before = deepcopy(supported)
    worksheet_layout.apply_answer_space(order, supported)
    assert supported == before
    assert 'zoom: 1.45;' in render_template("worksheet", supported)


@pytest.mark.parametrize("phrase,expected", [
    ("Use a single-column worksheet", "single"), ("use one question per row", "single"),
    ("print 1 problem on each line", "single"), ("questions in a single column", "single"),
    ("no side-by-side questions", "single"), ("don't use a single column", "normal"),
    ("two-column worksheet", "normal"), ("use automatic columns", "normal"),
    ("skip my class defaults", "normal"), ("skip my defaults, use a single-column worksheet", "single"),
    ("do not print 1 question per row", "normal"), ("avoid two items on each row", "single"),
])
def test_worksheet_columns_resolve_explicit_layout(phrase, expected):
    from src.lms_agents.tools.class_supports import worksheet_columns

    for saved in ("single", "normal"):
        assert worksheet_columns({"worksheet_columns": saved}, phrase) == expected


@pytest.mark.parametrize("phrase", [
    "a data table with two columns", "read one column of a table", "use column graphs",
    "use a single column of numbers", "1 question per line graph",
])
def test_worksheet_columns_ignore_table_data(phrase):
    from src.lms_agents.tools.class_supports import worksheet_columns

    assert worksheet_columns({"worksheet_columns": "single"}, phrase) == "single"
    assert worksheet_columns({}, phrase) == "normal"
    assert worksheet_columns({"worksheet_columns": ["single"]}) == "normal"


def test_row_instruction_is_not_the_total_question_count(monkeypatch):
    from src.lms_agents.tools import create_orchestrator as create

    monkeypatch.setattr(create, "_call_claude", lambda *_args, **_kw: '{"question_count":1}')
    for message, count in (("1 question per row, 12 problems", 12),
                           ("1 question per row", None), ("1 question per line graph", 1)):
        assert create.count_from_text(message) == count
        assert create.intent_llm(None, message, {}, None)["question_count"] == count


def test_column_choice_is_private_reversible_and_separate_from_print_size():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("class-columns")
    cid, sibling = _new_class(teacher), _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    other = TestClient(app, headers=_auth(_register("other-columns")))
    settings = "/api/v1/next-week/class-settings"
    focus = "/api/v1/next-week/focus"
    payload = {"class_id": cid, "worksheet_columns": "single"}
    saved = client.put(settings, json={**payload, "worksheet_print_size": "large"}).json()
    assert saved["worksheet_columns"] == "single"
    assert other.put(settings, json=payload).status_code in (403, 404)
    assert client.put(settings, json={**payload, "worksheet_columns": "force_two"}).status_code == 422
    assert client.get(focus, params={"class_id": sibling}).json()["class_settings"]["worksheet_columns"] == "normal"
    assert client.get(focus, params={"class_id": cid}).json()["class_settings"]["worksheet_columns"] == "single"
    removed = client.put(settings, json={**payload, "worksheet_columns": "normal"}).json()
    assert removed["worksheet_columns"] == "normal" and removed["worksheet_print_size"] == "large"
    assert _sql("SELECT template_prefs ? 'worksheet_columns' FROM classes WHERE class_id=%s::uuid "
                "AND teacher_id=%s::uuid", cid, teacher["teacher_id"]) == [(False,)]


def test_column_choice_respects_current_request_and_retains_question_count(world):  # noqa: F811
    world["cls"].update(worksheet_columns="single", question_counts={"worksheet": 8})
    auto = PracticePreferences(worksheet_columns="normal")
    turn(message="comparing fractions", class_id=CLASS_ID, practice_preferences=auto)
    turn(message="comparing fractions, 1 question per row", class_id=CLASS_ID, practice_preferences=auto)
    turn(message="comparing fractions, use automatic columns", class_id=CLASS_ID)
    turn(message="comparing fractions", class_id=CLASS_ID, student_support="questions_only")
    turn(message="comparing fractions", class_id=CLASS_ID, template_id="exit_ticket")
    orders = [job for _, job in world["enqueued"]]
    assert [job.get("worksheet_columns") for job in orders] == [None, "single", None, "single", None]
    assert [job["question_count"] for job in orders[:4]] == [8, 8, 8, 8]
    assert world["cls"]["worksheet_columns"] == "single"


def test_approved_columns_render_for_question_and_key_and_preserve_adapted_layout():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders
    from src.lms_agents.tools import worksheet_layout
    from src.lms_agents.tools.template_renderer import render_template

    day = {"day": "mon", "date": "2027-01-11", "topic": "Fractions",
           "work_orders": [dict(output_template_id=t, variant=t, question_count=8, config={})
                           for t in ("worksheet", "student_slides")]}
    plan = {"daily_plans": [day], "day_shape": {"worksheet_columns": "single"}}
    job, slides = _build_plan_work_orders(str(uuid4()), plan, "class", "teacher", "Math", "5")
    order = job["work_order"]
    assert job["fresh"] and order["worksheet_columns"] == "single"
    assert "worksheet_columns" not in slides["work_order"]
    sheet = {"title": "Practice", "questions": [question(n) for n in range(1, 9)],
             "layout": {"text_size": "extra_large"}, "_font_size_min": 18}
    before = deepcopy(sheet)
    assert render_template("worksheet", sheet).count('<div class="q-row">') == 4
    worksheet_layout.apply_answer_space(order, sheet)
    worksheet_layout.apply_answer_space(order, sheet)
    assert sheet == {**before, "layout": {"text_size": "extra_large", "columns": "single"}}
    for key in (False, True):
        html = render_template("worksheet", sheet, answer_key=key)
        assert '<div class="q-row">' not in html and 'zoom: 1.45;' in html
        assert html.count('class="qnum"') == 8
        assert ("PRIVATE_8" in html) == key
