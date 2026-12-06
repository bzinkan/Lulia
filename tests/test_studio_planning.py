"""A Studio course has the same standards in Curriculum, Next Week and year planning."""
from uuid import uuid4

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import curriculum_generator, standards_shelf, week_focus, year_plan
from tests.test_curriculum_tabs import lists  # noqa: F401 - shared fixture
from tests.test_onboarding_classes import teacher  # noqa: F401 - shared fixture
from tests.test_print_for_class import _sql
from tests.test_week_focus import FakeModel, _day


@pytest.fixture
def studio(lists, teacher):
    owner = teacher["id"]
    _sql("UPDATE teachers SET workspace_environment='high_school' WHERE teacher_id=%s", owner)
    course_id, class_id = str(uuid4()), str(uuid4())
    _sql("INSERT INTO teacher_courses (course_id,teacher_id,name,subject) VALUES (%s,%s,'Local Algebra','Math')",
         course_id, owner)
    _sql("""INSERT INTO classes (class_id,teacher_id,course_id,period,grade_level,subject,name,school_year)
            VALUES (%s,%s,%s,'P1','9','Mathematics','Local Algebra','2026-2027')""", class_id, owner, course_id)
    stem = uuid4().hex[:5].upper()
    equations, lines, matrices = [f"A.{stem}.{n}" for n in (1, 2, 3)]
    framework = lists("state", [(equations, "Solve one-variable equations.", "9-12", "Math", "Equations"),
                                (lines, "Compare linear equations.", "9-12", "Math", "Equations"),
                                (matrices, "Multiply matrices.", "9-12", "Math", "Matrices")], state="OH")
    _sql("""INSERT INTO course_standard_selections (course_id,state_code,standard_ids)
           SELECT %s,'OH',array_agg(standard_id) FROM standards WHERE framework_id=%s AND code <> %s""",
        course_id, framework, matrices)
    yield class_id, owner, equations, lines, matrices
    _sql("DELETE FROM lesson_plans WHERE class_id=%s", class_id)
    _sql("DELETE FROM class_intelligence WHERE class_id=%s", class_id)
    _sql("DELETE FROM curriculum_calendar WHERE class_id=%s", class_id)


def test_course_catalog_limits_every_planning_picker_and_written_unit(studio, monkeypatch):
    class_id, owner, equations, lines, _ = studio
    expected = {equations, lines}
    picker = curriculum_generator.units_for_class(class_id, "9", "Math", "OH")
    assert {c for unit in picker["units"] for c in unit["codes"]} == expected
    assert {s["code"] for unit in week_focus.focus_options(class_id)["units"] for s in unit["standards"]} == expected
    assert {s["code"] for unit in standards_shelf.state_shelf(class_id)["units"] for s in unit["standards"]} == expected
    info = {"teacher_id": owner, "state_code": "OH", "grade_level": "9", "subject": "Math"}
    assert {code for group in year_plan._groups(class_id, info, "state", set()) for code in group["codes"]} == expected
    monkeypatch.setattr(curriculum_generator, "_ask_for_json", lambda *args, **kwargs: None)
    built = curriculum_generator.generate_curriculum_from_standards(
        "9", "Math", "OH", scope="one_unit", unit_id=picker["units"][0]["unit_id"], teacher_id=owner, class_id=class_id)
    assert set(built["units"][0]["standards"]) == expected


@pytest.mark.parametrize("note", ["", "Compare a pair of linear equations."])
def test_unbound_week_only_claims_course_standards_it_actually_teaches(studio, monkeypatch, note):
    class_id, owner, equations, lines, matrices = studio
    model = FakeModel({"daily_plans": [_day("mon", "Linear equations", (equations, matrices)),
                                      _day("tue", "Graphing", (matrices,))]})
    monkeypatch.setattr(planning_crew, "_get_client", lambda: model)
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    focus = week_focus.resolve_focus(class_id, None, [], note) if note else None
    plan = planning_crew.run_planner(class_id, owner, selected_days=["mon", "tue"], focus=focus)
    prompt = model.sent[-1]["messages"][0]["content"]
    assert equations in prompt and lines in prompt and matrices not in prompt
    assert "address ALL listed standards" not in prompt
    assert plan["focus_missing"] == []
    monday, tuesday = plan["daily_plans"]
    assert monday["standards"] == [equations] and not tuesday["standards"]
    assert all(phase["standards_addressed"] == [equations] for phase in monday["procedures"])
    assert all(order["standards_ids"] == [equations] for order in monday["work_orders"])


def test_unmapped_course_waits_for_a_choice_and_keeps_the_teachers_pacing(studio, monkeypatch):
    class_id, owner, _, _, matrices = studio
    _sql("""UPDATE course_standard_selections SET standard_ids='{}' FROM classes c
            WHERE c.class_id=%s AND c.course_id=course_standard_selections.course_id""", class_id)
    info = {"teacher_id": owner, "state_code": "OH", "grade_level": "9", "subject": "Math"}
    assert not curriculum_generator.units_for_class(class_id, "9", "Math", "OH")["units"]
    assert not year_plan._groups(class_id, info, "state", set())
    assert not standards_shelf.state_shelf(class_id)["units"]
    assert not week_focus.focus_options(class_id)["units"]
    result = curriculum_generator.generate_curriculum_from_standards("9", "Math", "OH", class_id=class_id)
    assert "Curriculum" in result["error"]
    monkeypatch.setattr(planning_crew, "_get_client", lambda: pytest.fail("An empty course needs no model call"))
    assert "Curriculum" in planning_crew.run_planner(class_id, owner, selected_days=["mon"])["error"]
    _sql("""INSERT INTO curriculum_calendar (class_id, week_number, unit_name, standards_scheduled, generation_source)
            VALUES (%s, 1, 'My review unit', jsonb_build_array(%s::text), 'teacher')""", class_id, matrices)
    _sql("""INSERT INTO class_intelligence (class_id, has_curriculum) VALUES (%s, true)
            ON CONFLICT (class_id) DO UPDATE SET has_curriculum=true""", class_id)
    options = week_focus.focus_options(class_id)
    assert options["source"] == "curriculum"
    assert {s["code"] for s in week_focus.current_unit_focus(class_id)["standards"]} == {matrices}
    assert [g["codes"] for g in year_plan._groups(class_id, info, "curriculum", set())] == [[matrices]]


def test_pacing_suggests_course_codes_and_keeps_the_teachers_choice(studio):
    from psycopg2.extras import Json
    from src.lms_agents.tools import custom_units, lesson_standards
    from tests.test_lesson_standards import _Model, _answer, _lesson

    class_id, owner, equations, _, matrices = studio
    lesson = _lesson("Solving equations", status="pending", periods_taught=0)
    unit = {"id": str(uuid4()), "name": "Algebra", "lessons": [lesson]}
    _sql("INSERT INTO class_pacing_maps (class_id, revision, map_data) VALUES (%s,1,%s)",
         class_id, Json({"units": [unit]}))

    # A suggestion saved before the teacher linked this class to Algebra must be reviewed again.
    _sql("""INSERT INTO class_lesson_standards (class_id, teacher_id, lesson_key, unit_name, title, codes, source)
            VALUES (%s,%s,%s,%s,%s,%s,'lulia')""", class_id, owner,
         lesson_standards.lesson_key(unit["name"], lesson["title"]), unit["name"], lesson["title"], Json([matrices]))
    model = _Model(_answer({lesson["title"]: [equations, matrices]}))
    answer = lesson_standards.match_lessons(class_id, owner, [lesson["id"]], client=model)
    assert len(model.prompts) == 1 and matrices not in model.prompts[0]
    assert answer["lessons"][lesson["id"]]["target_standards"] == [equations]
    picker = custom_units.unit_catalog(class_id)
    assert matrices in {s["code"] for s in picker["standards"]}
    assert matrices not in {code for u in picker["state_units"] for code in u["codes"]}
    chosen = lesson_standards.save_choice(class_id, owner, lesson["id"], [matrices])
    assert chosen["lessons"][lesson["id"]]["standards_from"] == "teacher"
    answer = lesson_standards.match_lessons(class_id, owner, [lesson["id"]], client=model)
    assert len(model.prompts) == 1 and answer["lessons"][lesson["id"]]["target_standards"] == [matrices]
