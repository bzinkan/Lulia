"""The shape of a planned day: warm-up, short activities, objectives, grouping, materials (Phase 84)."""
from datetime import date
from uuid import uuid4

from src.lms_agents.tools import day_shape


def _minutes(day):
    return sum(p["duration_minutes"] for p in day["procedures"])


def test_the_planner_is_told_the_days_shape():
    text = day_shape.prompt_section(90, ["partner", "stations"], by_lesson=True)
    assert 'named "Warm-up" and lasts 10 minutes' in text
    assert "no phase is longer than 30 minutes" in text and "A 90-minute class has about 3 activities" in text
    assert '"I can"' in text
    assert "partner work, stations" in text and "3 or 4 named stations" in text
    assert "Do not plan teaching slides" in text and "Chromebook activity" in text
    short = day_shape.prompt_section(40)
    assert "lasts 5 minutes" in short and "GROUPING" not in short and "MATERIALS" not in short


def test_every_day_opens_with_a_warm_up_and_keeps_its_minutes():
    day = {"day": "mon", "procedures": [
        {"phase": "Direct Instruction", "duration_minutes": 40, "description": "Model graphing"},
        {"phase": "Partner Practice", "duration_minutes": 30, "description": "Pairs"},
        {"phase": "Exit Ticket", "duration_minutes": 20, "description": "Check"}]}
    shaped = day_shape.settle_days([day], 90)[0]
    assert shaped["procedures"][0]["phase"] == "Warm-up" and shaped["procedures"][0]["duration_minutes"] == 10
    assert shaped["procedures"][1]["duration_minutes"] == 30 and _minutes(shaped) == 90
    bell = {"day": "tue", "procedures": [{"phase": "Bell Ringer", "duration_minutes": 5},
                                          {"phase": "Stations", "duration_minutes": 85}]}
    resized = day_shape.settle_days([bell], 90)[0]
    assert [(p["phase"], p["duration_minutes"]) for p in resized["procedures"]] == [("Warm-up", 10), ("Stations", 80)]
    science = day_shape.settle_days([{"day": "wed", "procedures": [{"phase": "Lab", "duration_minutes": 40}]}], 40)[0]
    assert science["procedures"][0]["duration_minutes"] == 5 and _minutes(science) == 40
    # Settling twice changes nothing.
    assert day_shape.settle_days([shaped], 90)[0]["procedures"] == shaped["procedures"]


def test_learning_objectives_are_i_can_statements_for_the_board():
    assert day_shape.learning_objectives({"learning_objectives": ["graph points in all four quadrants", "I can find distance",
                                                                  "a third one"]}) == [
        "I can graph points in all four quadrants.", "I can find distance."]
    assert day_shape.learning_objectives({"objective": "Students will compare ratios using tables. Then practice."}) == [
        "I can compare ratios using tables."]
    assert day_shape.learning_objectives({"title": "No objective"}) == []


def test_spanish_can_do_statements_survive_planning_and_revisions():
    day = {"pacing_lesson": {"i_can": "Puedo leer un horario."},
           "learning_objectives": ["puedo leer un horario", "Yo puedo decir a qué hora empieza."]}
    goals = ["Puedo leer un horario.", "Yo puedo decir a qué hora empieza."]
    assert day_shape.learning_objectives(day) == goals
    assert day_shape.learning_objectives({"learning_objectives": goals}) == goals
    assert day_shape.learning_objectives({"objective": "I can puedo invitar a mi pareja."}) == [
        "Puedo invitar a mi pareja."]
    assert day_shape.learning_objectives({"objective": "Identify the verb puedo."}) == [
        "I can identify the verb puedo."]


def _paced(day, lesson_id, kind="lesson", orders=None):
    return {"day": day, "standards": ["6.NS.8"], "pacing_lesson": {"lesson_id": lesson_id, "kind": kind},
            "procedures": [], "work_orders": orders or []}


def test_materials_come_from_the_teachers_choices_one_worksheet_a_lesson():
    week = [
        _paced("mon", "L1", orders=[{"output_template_id": "slides"}, {"output_template_id": "worksheet", "question_count": 12}]),
        _paced("tue", "L1", orders=[{"output_template_id": "worksheet"}, {"output_template_id": "interactive"}]),
        _paced("wed", "L2"),
        _paced("thu", "L2", orders=[{"output_template_id": "quiz_test"}]),
        _paced("fri", "T", kind="assessment", orders=[{"output_template_id": "exit_ticket"}]),
    ]
    settled = day_shape.settle_materials(week, ["worksheet", "quiz_test"])
    kinds = [[o["output_template_id"] for o in day["work_orders"]] for day in settled]
    assert kinds == [["worksheet", "exit_ticket"], ["exit_ticket"], ["worksheet", "exit_ticket"], ["exit_ticket"],
                     ["quiz_test"]]
    assert settled[0]["work_orders"][0]["question_count"] == 10          # the planner's sheet, with code's count (Phase 109)
    assert settled[2]["work_orders"][0]["standards_ids"] == ["6.NS.8"]
    only_checks = day_shape.settle_materials(week, ["quiz_test"])
    assert all(len(day["work_orders"]) == 1 for day in only_checks)


def test_each_unpaced_day_is_its_own_lesson_and_a_test_day_keeps_its_quiz():
    week = [{"day": "mon", "standards": [], "work_orders": [{"output_template_id": "slides"}]},
            {"day": "tue", "standards": [], "work_orders": [{"output_template_id": "quiz_test"}]}]
    settled = day_shape.settle_materials(week, ["worksheet", "quiz_test"])
    assert [[o["output_template_id"] for o in d["work_orders"]] for d in settled] == [
        ["worksheet", "exit_ticket"], ["quiz_test"]]


def test_class_length_and_grouping_are_kept_on_the_class_and_reach_the_planner(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("day-shape")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    saved = client.put("/api/v1/next-week/class-settings",
                       json={"class_id": class_id, "period_length_minutes": 90, "grouping": ["partner", "stations"]})
    assert saved.status_code == 200, saved.text
    kept = {"period_length_minutes": 90, "grouping": ["partner", "stations"], "print_look": "retro_earth", "hmh_use": "print"}
    assert {key: saved.json()[key] for key in kept} == kept
    focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id}).json()
    assert {key: focus["class_settings"][key] for key in kept} == kept
    assert client.put("/api/v1/next-week/class-settings",
                      json={"class_id": class_id, "period_length_minutes": 5}).status_code == 422

    seen = {}
    monkeypatch.setattr(next_week, "run_planner", lambda **kwargs: seen.update(kwargs) or {"daily_plans": []})
    made = client.post("/api/v1/next-week/preview", json={
        "class_id": class_id, "week_start": "2026-11-30", "days": 5, "note": "Coordinate planes",
        "include": ["worksheet", "quiz_test", "slides", "interactive"], "period_length_minutes": 90,
        "grouping": ["stations"]})
    assert made.status_code == 200, made.text
    assert seen["material_types"] == ["worksheet", "quiz_test"]          # slides come after approval
    assert seen["grouping"] == ["stations"] and seen["materials_by_lesson"] is True
    assert seen["period_length_minutes"] == 90


def test_slides_are_made_from_a_finished_sheet_of_the_week(monkeypatch):
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools import deck_generator
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("week-slides")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    plan_id, sheet_id, stray_id = str(uuid4()), str(uuid4()), str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date,
                                      status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, '2026-11-30', 'complete', %s)""",
         plan_id, class_id, teacher["teacher_id"], Json(["mon"]), Json({"daily_plans": []}))
    for assignment_id, owner_plan in ((sheet_id, plan_id), (stray_id, None)):
        _sql("""INSERT INTO assignments (assignment_id, teacher_id, class_id, plan_id, title, output_template_id,
                                         output_format, status, content_json)
                VALUES (%s, %s, %s, %s, 'Graph points', 'worksheet', 'html', 'complete', %s)""",
             assignment_id, teacher["teacher_id"], class_id, owner_plan, Json({"questions": [{"number": 1}]}))
    made_from = []

    def fake_deck(source, teacher_id, client=None, student_support=None):
        made_from.append(str(source["assignment_id"]))
        return {"applied": True, "assignment_id": "deck-1", "summary": "6 slides", "slide_count": 6}

    monkeypatch.setattr(deck_generator, "make_deck", fake_deck)
    ok = client.post(f"/api/v1/next-week/{plan_id}/slides", json={"assignment_id": sheet_id})
    assert ok.status_code == 200, ok.text
    assert ok.json()["deck_id"] == "deck-1" and made_from == [sheet_id]
    assert client.post(f"/api/v1/next-week/{plan_id}/slides", json={"assignment_id": stray_id}).status_code == 404


def test_the_calendar_lesson_carries_its_learning_objectives():
    from src.lms_agents.routers.teacher_calendar import lessons_by_date
    plan = {"plan_id": uuid4(), "status": "approved", "week_start_date": date(2026, 11, 30), "plan_data": {
        "daily_plans": [{"day": "mon", "title": "Coordinate planes", "learning_objectives": ["I can graph points."]}]}}
    lesson = lessons_by_date([plan], date(2026, 11, 30), date(2026, 11, 30))["2026-11-30"]
    assert lesson["learning_objectives"] == ["I can graph points."]


def test_station_rotation_fits_short_periods_and_includes_transitions():
    for minutes in (20, 35, 40, 49, 50, 60, 75, 90, 120, 180):
        prompt = day_shape.prompt_section(minutes, ["stations"], single_day=True)
        assert "half the week" not in prompt
        assert "transitions" in prompt
        assert "15 to 25 minutes" not in prompt
        assert "named stations" in prompt
        assert "stations" not in day_shape.prompt_section(minutes, ["group"])
