"""Entry point contract from Create to a stored week with an explicit teacher approval."""

import json

import pytest

from src.lms_agents.crews import planning_crew
from tests.test_reader_lesson import lesson  # noqa: F401 - authenticated teacher and test database fixture


def _preview(lesson, monkeypatch, count, *, preferences=None, grouping=None):
    dates = ["2026-12-16", "2026-12-17", "2026-12-18"]
    weekdays = ["Wednesday", "Thursday", "Friday"]
    if count == 5:
        dates = ["2026-12-14", "2026-12-15", *dates]
        weekdays = ["Monday", "Tuesday", *weekdays]
    dates = dates[:count]
    raw = [{
        "title": "Wetland food webs", "day": key,
        "learning_objectives": ["I can identify a producer in a wetland food web."],
        "standards": ["INVENTED"],
        "lesson_connections": {"terms": ["producer"], "evidence": "Explain where the energy comes from."},
        "procedures": [{"phase": "Warm-up", "duration_minutes": 5, "description": "Name a plant.",
                        "standards_addressed": ["INVENTED"]},
                       {"phase":"Direct Instruction", "duration_minutes": 15, "description":"Model a chain."},
                       {"phase":"Practice", "duration_minutes": 20, "description":"Label a chain."}],
    } for key in weekdays[:count]]

    def model(client, model, system, user, **kwargs):
        lesson.prompts.append(user)
        return json.dumps({"daily_plans": raw, "weeks": [{"daily_plans": raw}], "revision": 99,
                           "illustrated_worksheet_days": ["tue"], "sync_to_classroom": True})

    monkeypatch.setattr(planning_crew, "_call_claude", model)
    request = {"class_id": lesson.cid, "week_start": "2026-12-14", "days": count, "expected_dates": dates,
               "note": "A wetland lesson with illustrated worksheets for Rowan Sparks", "period_length_minutes": 40,
               "package_request": {"mode": "lesson" if count == 1 else "unit", "profiles": ["ell_beginner"],
                                   "quiz_day": "fri" if count > 1 else "wed"}}
    if grouping is not None:
        request["grouping"] = grouping
    if preferences is not None:
        request["practice_preferences"] = preferences
    response = lesson.client.post("/next-week/preview", json=request)
    assert response.status_code == 200, response.text
    pid = response.json()["plan_id"]
    saved = lesson.client.get("/next-week/latest", params={"class_id": lesson.cid, "plan_id": pid}).json()
    assert saved["pack"] is None
    assert saved["plan"]["status"] == "suggested"
    assert "COMPLETE PACKAGE" in lesson.prompts[-1] and "Rowan Sparks" not in lesson.prompts[-1]
    assert "Each day should have 1 work_order" not in lesson.prompts[-1]
    lesson.send.assert_not_awaited()
    return saved["plan"]


@pytest.mark.parametrize("days,once,expected", [
    (1, None, ["stations"]), (3, None, ["stations"]), (1, [], []), (3, ["partner", "partner"], ["partner"]),
])
def test_create_package_uses_class_grouping_unless_overridden(lesson, monkeypatch, days, once, expected):
    response = lesson.client.put("/next-week/class-settings", json={"class_id": lesson.cid, "grouping": ["stations"]})
    assert response.status_code == 200
    plan = _preview(lesson, monkeypatch, days, grouping=once)
    assert plan["day_shape"]["grouping"] == expected
    prompt = lesson.prompts[-1]
    assert ("- GROUPING:" in prompt) == bool(expected)
    if "stations" in expected:
        assert "named stations" in prompt and "15 to 25 minutes" not in prompt
        assert ("half the week" in prompt) == (days > 1)
    if "partner" in expected:
        assert "use partner work." in prompt and "named stations" not in prompt
    saved = lesson.client.get("/next-week/focus", params={"class_id": lesson.cid}).json()["class_settings"]
    assert saved["grouping"] == ["stations"]


@pytest.mark.parametrize("once,expected", [(None, "large"), ({"student_slide_space": "normal"}, None)])
def test_unit_snapshots_student_response_space_only_for_student_decks(lesson, monkeypatch, once, expected):
    settings = "/next-week/class-settings"
    assert lesson.client.put(settings, json={"class_id": lesson.cid, "student_slide_space": "large"}).status_code == 200
    plan = _preview(lesson, monkeypatch, 3, preferences=once)
    assert plan["day_shape"].get("student_slide_space") == expected
    saved = lesson.client.get("/next-week/focus", params={"class_id": lesson.cid}).json()["class_settings"]
    assert saved["student_slide_space"] == "large"
    # Edits to the class after the preview cannot silently change this unit.
    assert lesson.client.put(settings, json={"class_id": lesson.cid, "student_slide_space": "normal"}).status_code == 200
    orders = planning_crew._build_plan_work_orders(plan["plan_id"], lesson.stored()[-1]["plan_data"],
                                                  lesson.cid, lesson.teacher, "Science", "6")
    assert sum(item["template"] == "student_slides" for item in orders) == 3
    for item in orders:
        assert item["work_order"].get("student_slide_space") == (expected if item["template"] == "student_slides" else None)


def test_five_day_layout_choices_survive_default_reset_between_preview_and_approval(lesson, monkeypatch):
    """A teacher reviews one package, changes future defaults and then approves the reviewed week."""
    client = lesson.client
    defaults = {"answer_space": "lines", "worksheet_print_size": "large", "worksheet_columns": "single",
                "student_slide_intro": "tutorial", "student_slide_space": "large"}
    once = {"answer_space": "box", "worksheet_print_size": "extra_large", "student_slide_intro": "questions_only"}
    settings = "/next-week/class-settings"
    assert client.put(settings, json={"class_id": lesson.cid, **defaults}).status_code == 200
    plan = _preview(lesson, monkeypatch, 5, preferences=once)
    saved = client.get("/next-week/focus", params={"class_id": lesson.cid}).json()["class_settings"]
    assert {key: saved[key] for key in defaults} == defaults

    reset = dict.fromkeys(defaults, "normal")
    assert client.put(settings, json={"class_id": lesson.cid, **reset}).status_code == 200
    lesson.send.assert_not_awaited()
    path = f"/next-week/{plan['plan_id']}/approve"
    assert client.put(path, json={"revision": 0, "sync_to_classroom": False}).status_code == 200
    lesson.send.assert_awaited_once()
    assert client.put(path, json={"revision": 0}).status_code == 409
    lesson.send.assert_awaited_once()
    stored = lesson.stored()[-1]["plan_data"]
    orders = planning_crew._build_plan_work_orders(plan["plan_id"], stored, lesson.cid, lesson.teacher, "Science", "6")
    assert len(orders) == 36
    assert sum(o["template"] == "student_slides" for o in orders) == 5
    assert any(o["template"] == "worksheet" for o in orders)
    for item in orders:
        work = item["work_order"]
        layout = {key: work[key] for key in defaults if key in work}
        if item["template"] == "student_slides":
            assert layout == {"student_slide_space": "large"}
            assert work["student_support"] == "questions_only" and work["retain_slide_record"]
        elif item["template"] == "worksheet":
            assert layout == {"answer_space": "box", "worksheet_print_size": "extra_large",
                              "worksheet_columns": "single"}
        else:
            assert layout == {}
    saved = client.get("/next-week/focus", params={"class_id": lesson.cid}).json()["class_settings"]
    assert {key: saved[key] for key in defaults} == reset


@pytest.mark.parametrize("count", [1, 3])
def test_create_preview_approve_once(lesson, monkeypatch, count):
    plan = _preview(lesson, monkeypatch, count)
    assert plan["day_shape"]["by_lesson"]
    assert plan["day_shape"]["package_request"]["profiles"] == ["ell_beginner"]
    assert len(plan["daily_plans"]) == count
    assert plan.get("revision", 0) == 0
    assert not any(k in plan for k in ["illustrated_worksheet_days", "weeks", "sync_to_classroom", "replace_from"])
    assert "INVENTED" not in json.dumps(plan)
    assert sum(len(d["work_orders"]) for d in plan["daily_plans"]) == 6 * count + 6
    path = f"/next-week/{plan['plan_id']}/approve"
    for payload in [{}, {"revision": 9}, {"print_look": "academic"}, {"revision": 0, "sync_to_classroom": True},
                    {"revision": 0, "illustrated_worksheet_days": ["mon"]}]:
        assert lesson.client.put(path, json=payload).status_code in (409, 422)
    lesson.send.assert_not_awaited()
    approved = lesson.client.put(path, json={"revision": 0, "print_look": "workbook",
        "illustrated_worksheet_days": ["wed"], "sync_to_classroom": False,
        "collection_versions": [{"day": "wed", "template": "worksheet", "profiles": ["ell_beginner"]}]})
    assert approved.status_code == 200, approved.text
    lesson.send.assert_awaited_once()
    result = lesson.stored()[-1]["plan_data"]
    assert result["day_shape"]["print_look"] == "workbook"
    assert result["illustrated_worksheet_days"] == ["wed"]
    assert result["collection_versions"] == {"wed": {"worksheet": ["ell_beginner"]}}
    assert lesson.client.put(path, json={"revision": 0}).status_code == 409
    for legacy in (path, f"/plans/{plan['plan_id']}/approve"):
        assert lesson.client.put(legacy, json={"sync_to_classroom": True}).status_code == 409
    assert lesson.client.put(f"/plans/{plan['plan_id']}/modify", json={"daily_plans": []}).status_code == 409
    assert lesson.stored()[-1]["plan_data"] == result
    lesson.send.assert_awaited_once()


def test_retry_before_allocation_reuses_original_selections(lesson, monkeypatch):
    from src.lms_agents.tools.google_integration_sync import transaction

    plan = _preview(lesson, monkeypatch, 1)
    pid = plan["plan_id"]
    assert lesson.client.put(f"/plans/{pid}/modify", json={"daily_plans": []}).status_code == 409
    path = f"/next-week/{pid}/approve"
    assert lesson.client.put(path, json={"revision": 0, "print_look": "academic"}).status_code == 200
    with transaction() as cur:
        cur.execute("UPDATE lesson_plans SET status='failed' WHERE plan_id=%s", (pid,))
    assert lesson.client.put(path, json={"revision": 0, "print_look": "workbook"}).status_code == 409
    assert lesson.client.put(path, json={"revision": 0}).status_code == 200
    assert lesson.stored()[-1]["plan_data"]["day_shape"]["print_look"] == "academic"
    assert lesson.send.await_count == 2


def test_conflict_stops_before_a_model_call(lesson):
    lesson.built()
    response = lesson.client.post("/next-week/preview", json={
        "class_id": lesson.cid, "days": 1, "week_start": "2026-12-14", "expected_dates": ["2026-12-16"],
        "package_request": {"mode": "lesson"}, "note": "Wetlands"})
    assert response.status_code == 409
    assert not lesson.prompts


def test_package_cannot_replace_an_existing_week(lesson, monkeypatch):
    plan = _preview(lesson, monkeypatch, 1)
    lesson.built()
    before = lesson.stored()
    response = lesson.client.put(f"/next-week/{plan['plan_id']}/approve",
                                 json={"revision": 0, "replace_built": True})
    assert response.status_code == 409
    assert lesson.stored() == before
    lesson.send.assert_not_awaited()


def test_five_day_grid_preview_is_private_and_never_stored(lesson, monkeypatch):
    from uuid import uuid4

    from src.lms_agents.tools import auth, plan_reviser
    from src.lms_agents.tools.google_integration_sync import transaction

    with transaction() as cur:
        cur.execute("UPDATE classes SET subject='Math', grade_level='4' WHERE class_id=%s", (lesson.cid,))
    raw = [{
        "title": "Compare courts", "day": key,
        "learning_objectives": ["I can compare rectangles."],
        "measurement_preview": {"unit": "fake"},
        "lesson_connections": {"terms": ["rectangle"], "evidence": "Label the sides.",
                               "record": [["Court", "Length in meters", "Width in meters"],
                                          ["Willow", 8, 4], ["Cedar", 7, 5], ["Maple", 6, 3], ["Pine", 9, 2]]},
        "procedures": [{"phase": "Practice", "duration_minutes": 40, "description": "Trace each side."}],
    } for key in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]]
    monkeypatch.setattr(planning_crew, "_call_claude", lambda *a, **kw: json.dumps({"daily_plans": raw}))
    response = lesson.client.post("/next-week/preview", json={
        "class_id": lesson.cid, "days": 5, "week_start": "2026-12-14", "period_length_minutes": 40,
        "expected_dates": [f"2026-12-{d}" for d in range(14, 19)],
        "package_request": {"mode": "unit"}, "note": "Compare rectangular courts."})
    assert response.status_code == 200, response.text
    days = response.json()["daily_plans"]
    assert len(days) == 5
    for day in days:
        grid = day["measurement_preview"]
        assert grid["unit"] == "m" and len(grid["rectangles"]) == 4
        assert grid["rectangles"][0] == {"name": "Willow", "columns": 8, "rows": 4}
    params = {"class_id": lesson.cid, "plan_id": response.json()["plan_id"]}
    reopened = lesson.client.get("/next-week/latest", params=params).json()
    assert reopened["plan"]["daily_plans"] == days
    assert "measurement_preview" not in json.dumps(lesson.stored())
    assert "measurement_preview" not in json.dumps(plan_reviser._model_view(days))
    monkeypatch.setitem(lesson.app.dependency_overrides, auth.require_teacher, lambda: str(uuid4()))
    assert lesson.client.get("/next-week/latest", params=params).json() == {"plan": None, "pack": None}
    lesson.send.assert_not_awaited()
