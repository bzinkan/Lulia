"""Next Week covers what the teacher chose, and a preview changes only what they ask."""
from __future__ import annotations

import json
import uuid
from datetime import date
from types import SimpleNamespace

import httpx
import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.routers import next_week, teacher_calendar
from src.lms_agents.tools import plan_reviser, week_focus
from src.lms_agents.tools.plan_reviser import apply_changes, named_days, revise_preview, undo_preview
from src.lms_agents.tools.week_focus import FocusProblem, hold_days_to_focus, resolve_focus
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register


def _day(key, title="Lesson", codes=("A.1",), minutes=(20, 30)):
    return {
        "day": key,
        "date": "2026-11-30",
        "title": title,
        "topic": title,
        "standards": list(codes),
        "procedures": [
            {"phase": "Teach", "duration_minutes": minutes[0], "description": "Model it.", "standards_addressed": list(codes)},
            {"phase": "Practice", "duration_minutes": minutes[1], "description": "Try it.", "standards_addressed": list(codes)},
        ],
        "work_orders": [{
            "output_template_id": "worksheet", "variant": "worksheet", "question_count": 10,
            "standards_ids": list(codes), "config": {"question_count": 10}, "accommodations": [], "confirmed": False,
        }],
    }


FOCUS = {"unit_id": "u", "unit_name": "Cells", "summary": "", "note": "",
         "standards": [{"code": "A.1", "description": "One"}, {"code": "A.2", "description": "Two"}]}


class FakeModel:
    def __init__(self, reply):
        self.reply = reply
        self.sent = []
        self.messages = self

    def create(self, **kwargs):
        self.sent.append(kwargs)
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=None, model=kwargs.get("model"))


@pytest.fixture
def course():
    teacher = _register("weekfocus")
    class_id = _new_class(teacher)
    stem = f"WK{uuid.uuid4().hex[:8].upper()}"
    first, second, third = f"{stem}.1", f"{stem}.2", f"{stem}.3"
    unit_one, unit_two = str(uuid.uuid4()), str(uuid.uuid4())
    for unit_id, name, order, codes in ((unit_one, "Cells", 1, [first, second]), (unit_two, "Rocks", 2, [third])):
        _sql(
            """INSERT INTO curriculum_calendar
               (calendar_id, class_id, week_number, unit_name, topic, standards_scheduled, sort_order, generation_source)
               VALUES (%s::uuid, %s::uuid, %s, %s, 'About it', %s::jsonb, %s, 'ai_generated')""",
            unit_id, class_id, order, name, json.dumps(codes), order,
        )
    _sql(
        "INSERT INTO class_intelligence (class_id, has_curriculum, current_calendar_id) VALUES (%s::uuid, true, %s::uuid)",
        class_id, unit_one,
    )
    return {"teacher": teacher, "class_id": class_id, "first": first, "second": second, "third": third,
            "unit_one": unit_one, "unit_two": unit_two}


def _stored_plan(course, days=None, focus=None, status="suggested"):
    plan_id = str(uuid.uuid4())
    data = {"daily_plans": days or [_day("mon", "Monday lesson"), _day("wed", "Wednesday lesson")],
            "focus": focus or FOCUS, "grade_level": "6", "subject": "Science", "revision": 0}
    _sql(
        """INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date, status, plan_data)
           VALUES (%s::uuid, %s::uuid, %s::uuid, 'week', '["mon","wed"]'::jsonb, '2026-11-30', %s, %s::jsonb)""",
        plan_id, course["class_id"], course["teacher"]["teacher_id"], status, json.dumps(data),
    )
    return plan_id


def _plan_data(plan_id):
    return _sql("SELECT plan_data FROM lesson_plans WHERE plan_id = %s::uuid", plan_id)[0][0]


# ------------------------------------------------------------------ what the week covers

def test_the_current_unit_comes_first_with_what_is_left_to_teach(course):
    httpx.put(f"{API}/api/v1/classes/{course['class_id']}/intelligence/curriculum/standards/taught",
              headers=_auth(course["teacher"]), json={"code": course["first"], "taught": True}, timeout=15).raise_for_status()
    options = httpx.get(f"{API}/api/v1/next-week/focus", params={"class_id": course["class_id"]},
                        headers=_auth(course["teacher"]), timeout=15).json()
    assert options["source"] == "curriculum"
    assert options["current_unit_id"] == course["unit_one"]
    unit = next(u for u in options["units"] if u["unit_id"] == course["unit_one"])
    assert {s["code"]: s["taught"] for s in unit["standards"]} == {course["first"]: True, course["second"]: False}

    focus = week_focus.current_unit_focus(course["class_id"])
    assert focus["unit_name"] == "Cells"
    assert [s["code"] for s in focus["standards"]] == [course["second"]]


def test_a_generated_unit_without_dates_reaches_the_planner(course, monkeypatch):
    seen = {}

    class Model:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            seen["prompt"] = kwargs["messages"][0]["content"]
            days = [_day("mon", "Cells", (course["first"], "RANDOM.9"))]
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"daily_plans": days}))], usage=None)

    monkeypatch.setattr(planning_crew, "_get_client", lambda: Model())
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    plan = planning_crew.run_planner(course["class_id"], course["teacher"]["teacher_id"], selected_days=["mon"],
                                     content_source="curriculum")
    assert "The teacher chose this week's unit: Cells" in seen["prompt"]
    assert course["first"] in seen["prompt"] and course["third"] not in seen["prompt"]
    assert plan["daily_plans"][0]["standards"] == [course["first"]], "a standard outside the choice is dropped"


def test_a_note_never_sends_a_student_name_to_the_model(course, monkeypatch):
    _roster(course["teacher"], course["class_id"], [(7, "Zandria")])
    seen = {}

    class Model:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            seen["prompt"] = kwargs["messages"][0]["content"]
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"daily_plans": [_day("mon")]}))], usage=None)

    monkeypatch.setattr(planning_crew, "_get_client", lambda: Model())
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    focus = resolve_focus(course["class_id"], course["unit_one"], [course["first"]], "Zandria needs a lab partner")
    planning_crew.run_planner(course["class_id"], course["teacher"]["teacher_id"], selected_days=["mon"], focus=focus)
    assert "Zandria" not in seen["prompt"]
    assert "needs a lab partner" in seen["prompt"]


@pytest.mark.parametrize("unit, codes, note", [
    (None, [], ""),
    ("not-a-unit", [], ""),
])
def test_a_focus_must_be_real(course, unit, codes, note):
    with pytest.raises(FocusProblem):
        resolve_focus(course["class_id"], unit, codes, note)


def test_a_standard_from_another_unit_is_refused(course):
    with pytest.raises(FocusProblem):
        resolve_focus(course["class_id"], course["unit_one"], [course["third"]], "")
    with pytest.raises(FocusProblem):
        resolve_focus(course["class_id"], course["unit_one"], [], "")


def test_a_note_alone_is_a_focus(course):
    focus = resolve_focus(course["class_id"], None, [], "  Review for the unit test  ")
    assert focus["note"] == "Review for the unit test" and focus["standards"] == []


def test_another_teacher_cannot_read_a_classs_focus(course):
    other = _register("weekother")
    response = httpx.get(f"{API}/api/v1/next-week/focus", params={"class_id": course["class_id"]},
                         headers=_auth(other), timeout=15)
    assert response.status_code == 403


def test_days_are_held_to_the_chosen_standards():
    days = hold_days_to_focus([_day("mon", "Cells", ("A.2", "Z.9"))], FOCUS)
    assert days[0]["standards"] == ["A.2"]
    assert days[0]["procedures"][0]["standards_addressed"] == ["A.2"]
    assert days[0]["work_orders"][0]["standards_ids"] == ["A.2"]
    assert days[0]["topic"] == "Cells"
    fallback = hold_days_to_focus([_day("mon", "Cells", ("Z.9",))], FOCUS)
    assert fallback[0]["standards"] == ["A.1", "A.2"]


def test_a_standard_no_day_teaches_is_reported():
    days = [_day("mon", "Cells", ("A.1",))]
    assert week_focus.missing_standards(days, FOCUS) == ["A.2"]
    days[0]["procedures"][1]["standards_addressed"] = ["A.2"]
    assert week_focus.missing_standards(days, FOCUS) == []


def test_every_checked_standard_is_asked_for_and_a_borrowed_one_is_named():
    focus = {**FOCUS, "standards": [{"code": "A.1", "description": "One"},
                                    {"code": "B.6", "description": "Six", "other_grade": True}]}
    section = week_focus.prompt_section(focus)
    assert "Teach each one on at least one day" in section
    assert "B.6 come from another grade" in section


def test_checked_standards_are_not_narrowed_by_a_topic():
    assert week_focus.brief_topic(FOCUS) is None
    assert week_focus.brief_topic({"unit_name": None, "standards": [], "note": "review"}, "review") == "review"
    assert "outranks the Pedagogy Brief" in week_focus.prompt_section(FOCUS)


def test_a_change_updates_what_is_still_missing(course):
    focus = {**FOCUS, "standards": [{"code": "A.1", "description": "One"}, {"code": "A.2", "description": "Two"}]}
    plan_id = _stored_plan(course, days=[_day("mon", "Monday", ("A.1",))], focus=focus)
    model = FakeModel({"reply": "Added it.", "days": [_day("mon", "Both", ("A.1", "A.2"))]})
    result = revise_preview(plan_id, course["teacher"]["teacher_id"], "add A.2 on Monday", client=model)
    assert result["focus_missing"] == []
    undone = undo_preview(plan_id, course["teacher"]["teacher_id"])
    assert undone["focus_missing"] == ["A.2"]


def test_a_days_topic_reaches_its_sheet_and_a_named_change_is_made_fresh():
    plain, changed = _day("mon", "Plant cells"), _day("wed", "Microscope lab")
    changed["work_orders"][0]["config"]["teacher_changed"] = True
    built = planning_crew._build_plan_work_orders(str(uuid.uuid4()), {"daily_plans": [plain, changed]},
                                                  str(uuid.uuid4()), str(uuid.uuid4()), "Science", "6")
    assert [b["work_order"]["topic"] for b in built] == ["Plant cells", "Microscope lab"]
    assert [b["fresh"] for b in built] == [False, True]
    with_note = planning_crew._build_plan_work_orders(
        str(uuid.uuid4()), {"daily_plans": [plain], "focus": {"note": "lab on Monday"}},
        str(uuid.uuid4()), str(uuid.uuid4()), "Science", "6")
    assert with_note[0]["fresh"] is True


def test_paced_preview_uses_school_days_and_preserves_lesson_through_revision(course, monkeypatch):
    teacher = course["teacher"]
    class_id = course["class_id"]
    teacher_id = teacher["teacher_id"]
    _roster(teacher, class_id, [(7, "Zandria")])
    _sql("INSERT INTO teacher_feature_overrides VALUES (%s::uuid, 'class_pacing', true)", teacher_id)
    _sql(
        """INSERT INTO school_calendar (teacher_id, school_year, date, day_type)
           VALUES (%s::uuid, '2026-2027', '2026-11-30', 'holiday')""",
        teacher_id,
    )
    url = "https://www.hmhco.com/ui/#/discover/IM_NL20_G6"
    lessons = []
    for title, objective, periods in [
        ("Observe cells", "Give Zandria time to compare evidence", 2),
        ("Model membranes", "Explain the membrane's function", 1),
    ]:
        lessons.append({
            "title": title, "objective": objective, "periods": periods, "hmh_url": url,
            "target_standards": [], "review_standards": [], "kind": "lesson",
        })
    path = f"{API}/api/v1/classes/{class_id}/pacing"
    saved = httpx.put(path, headers=_auth(teacher), json={
        "revision": 0, "program": "Into Science pilot", "edition": "2026",
        "units": [{"name": "Cells", "lessons": lessons}],
    }, timeout=15)
    saved.raise_for_status()
    first, second = saved.json()["units"][0]["lessons"]

    monday = date(2026, 11, 30)
    options = next_week.next_week_focus(uuid.UUID(class_id), monday, teacher_id)
    assert options["pacing"]["days"][:3] == [
        {"date": "2026-12-01", "lesson_id": first["id"]},
        {"date": "2026-12-02", "lesson_id": first["id"]},
        {"date": "2026-12-03", "lesson_id": second["id"]},
    ]
    model = FakeModel({"daily_plans": [_day("tue", codes=("WRONG.1",)), _day("thu", codes=("WRONG.1",))]})
    monkeypatch.setattr(planning_crew, "_get_client", lambda: model)
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    request = next_week.NextWeekPreviewRequest(
        class_id=class_id, week_start=str(monday), period_length_minutes=50,
        pacing={"revision": 1, "days": [options["pacing"]["days"][0], options["pacing"]["days"][2]]},
    )
    preview = next_week.preview_next_week(request, teacher_id)
    prompt = model.sent[0]["messages"][0]["content"]
    assert "compare evidence" in prompt and "Model membranes" in prompt
    assert "Zandria" not in prompt and url not in prompt and first["id"] not in prompt
    assert "FINAL day must be a summative" not in prompt
    assert [(day["date"], day["topic"], day["standards"]) for day in preview["daily_plans"]] == [
        ("2026-12-01", "Observe cells", []), ("2026-12-03", "Model membranes", []),
    ]
    assert teacher_calendar.lessons_by_date(
        [{"plan_id": preview["plan_id"], "status": "approved", "week_start_date": monday, "plan_data": preview}],
        monday, date(2026, 12, 4),
    )["2026-12-01"]["pacing_lesson"]["hmh_url"] == url

    revision_model = FakeModel({"days": [_day("tue", "More modeling")]})
    revised = revise_preview(preview["plan_id"], teacher_id, "Change Tuesday", client=revision_model)
    revised_prompt = revision_model.sent[0]["messages"][0]["content"]
    assert "compare evidence" in revised_prompt
    assert "Zandria" not in revised_prompt and url not in revised_prompt and first["id"] not in revised_prompt
    assert revised["daily_plans"][0]["pacing_lesson"]["lesson_id"] == first["id"]
    assert revised["daily_plans"][1] == preview["daily_plans"][1]
    built = planning_crew._build_plan_work_orders(
        preview["plan_id"], _plan_data(preview["plan_id"]), class_id, teacher_id, "Science", "6",
    )
    assert all(item["fresh"] and item["work_order"]["standards_origin"] == "pacing" for item in built)
    assert "compare evidence" in built[0]["work_order"]["topic"] and "Zandria" not in built[0]["work_order"]["topic"]
    # Each lesson day gets its worksheet and an exit ticket (Phase 84).
    assert [(b["day"], b["template"]) for b in built] == [
        ("tue", "worksheet"), ("tue", "exit_ticket"), ("thu", "worksheet"), ("thu", "exit_ticket")]
    assert "membrane's function" in next(b for b in built if b["day"] == "thu")["work_order"]["topic"]
    plan_id = preview["plan_id"]
    forbidden_edit = httpx.put(f"{API}/api/v1/plans/{plan_id}/modify", headers=_auth(teacher),
                              json={"daily_plans": [_day("fri")]}, timeout=15)
    assert forbidden_edit.status_code == 409
    materials = planning_crew.prepare_plan_materials(plan_id)["materials"]
    assert planning_crew.prepare_plan_materials(plan_id)["materials"] == materials
    ids = [material["assignment_id"] for material in materials]
    assert _sql(
        "SELECT assigned_date FROM assignments WHERE assignment_id = ANY(%s::uuid[]) ORDER BY assigned_date", ids,
    ) == [(date(2026, 12, 1),), (date(2026, 12, 1),), (date(2026, 12, 3),), (date(2026, 12, 3),)]


# ------------------------------------------------------------------ telling Lulia what to change

@pytest.mark.parametrize("message, days", [
    ("change Wednesday to a lab", {"wed"}),
    ("swap mon and fri", {"mon", "fri"}),
    ("less on Thurs, more on Tues", {"thu", "tue"}),
    ("make it more hands-on", set()),
    ("more money examples and a monster theme", set()),
])
def test_named_days(message, days):
    assert named_days(message) == days


def test_only_the_changed_day_differs():
    days = [_day("mon", "Monday"), _day("wed", "Wednesday")]
    change = {**_day("wed", "Microscope lab"), "topic": "Using a microscope"}
    week, changed = apply_changes(days, [change], FOCUS, {"wed"})
    assert changed == ["wed"]
    assert week[0] == days[0], "an untouched day is copied through"
    assert week[1]["title"] == "Microscope lab" and week[1]["date"] == days[1]["date"]
    assert week[1]["work_orders"][0]["config"]["teacher_changed"] is True


def test_a_change_to_a_day_nobody_named_is_ignored():
    days = [_day("mon", "Monday"), _day("wed", "Wednesday")]
    week, changed = apply_changes(days, [_day("mon", "Sneaky"), _day("wed", "Lab")], FOCUS, {"wed"})
    assert changed == ["wed"] and week[0]["title"] == "Monday"


def test_a_changed_day_keeps_the_class_period():
    days = [_day("mon", "Monday", minutes=(20, 30))]
    week, _ = apply_changes(days, [_day("mon", "Longer", minutes=(25, 40))], FOCUS, set())
    assert sum(p["duration_minutes"] for p in week[0]["procedures"]) == 50


def test_a_broken_change_leaves_the_day_alone():
    days = [_day("mon", "Monday")]
    broken = {**_day("mon", "Broken"), "procedures": [{"phase": "", "duration_minutes": "x", "description": ""}]}
    week, changed = apply_changes(days, [broken], FOCUS, set())
    assert changed == [] and week == days


def test_a_new_format_replaces_the_old_variant():
    days = [_day("mon", "Monday")]
    change = {**_day("mon", "Quiz day"), "work_orders": [{"output_template_id": "quiz_test", "question_count": 8}]}
    week, _ = apply_changes(days, [change], FOCUS, set())
    order = week[0]["work_orders"][0]
    assert (order["output_template_id"], order["variant"], order["question_count"]) == ("quiz_test", "quiz_test", 10)   # code's count
    week, _ = apply_changes(days, [change], FOCUS, set(), count_asked=True)
    assert week[0]["work_orders"][0]["question_count"] == 8                                  # the teacher asked for a number


def test_revise_keeps_names_from_the_model_and_the_stored_days(course):
    _roster(course["teacher"], course["class_id"], [(4, "Quillon")])
    plan_id = _stored_plan(course)
    token = "STUDENT_1_4"
    model = FakeModel({
        "reply": f"I gave {token} a partner on Wednesday.",
        "days": [{**_day("wed", f"Lab with {token}"), "topic": "Microscope lab"}],
    })
    result = revise_preview(plan_id, course["teacher"]["teacher_id"], "Give Quillon a partner on Wednesday", client=model)
    assert "Quillon" not in json.dumps(model.sent)
    assert token in model.sent[0]["messages"][0]["content"]
    assert result["reply"] == "I gave Quillon a partner on Wednesday."
    stored = _plan_data(plan_id)
    assert "Quillon" not in json.dumps(stored["daily_plans"]) and token not in json.dumps(stored["daily_plans"])
    assert stored["daily_plans"][1]["title"] == "Lab with a student"


def test_undo_puts_the_week_back(course):
    plan_id = _stored_plan(course)
    before = _plan_data(plan_id)["daily_plans"]
    model = FakeModel({"reply": "Done.", "days": [_day("wed", "Microscope lab")]})
    assert revise_preview(plan_id, course["teacher"]["teacher_id"], "lab on Wednesday", client=model)["can_undo"] is True
    assert _plan_data(plan_id)["daily_plans"] != before
    result = undo_preview(plan_id, course["teacher"]["teacher_id"])
    assert result["can_undo"] is False
    assert _plan_data(plan_id)["daily_plans"] == before


def test_a_question_changes_nothing(course):
    plan_id = _stored_plan(course)
    before = _plan_data(plan_id)["daily_plans"]
    result = revise_preview(plan_id, course["teacher"]["teacher_id"], "why this order?",
                            client=FakeModel({"reply": "Cells come first.", "days": []}))
    assert result["applied"] is False and result["reply"] == "Cells come first."
    assert _plan_data(plan_id)["daily_plans"] == before
    assert [m["role"] for m in _plan_data(plan_id)["chat"]] == ["teacher", "lulia"]


def test_an_unreadable_reply_changes_nothing(course):
    plan_id = _stored_plan(course)
    before = _plan_data(plan_id)["daily_plans"]
    result = revise_preview(plan_id, course["teacher"]["teacher_id"], "change Monday", client=FakeModel("not json"))
    assert result["applied"] is False and result["reply"] == plan_reviser.TROUBLE
    assert _plan_data(plan_id)["daily_plans"] == before


def test_a_week_being_built_cannot_change(course):
    plan_id = _stored_plan(course, status="generating")
    with pytest.raises(plan_reviser.PlanProblem):
        revise_preview(plan_id, course["teacher"]["teacher_id"], "change Monday", client=FakeModel({"days": []}))


def test_a_preview_approved_during_the_model_call_is_not_overwritten(course):
    plan_id = _stored_plan(course)
    before = _plan_data(plan_id)["daily_plans"]

    class ApprovedMeanwhile(FakeModel):
        def create(self, **kwargs):
            _sql("UPDATE lesson_plans SET status = 'generating' WHERE plan_id = %s::uuid", plan_id)
            return super().create(**kwargs)

    with pytest.raises(plan_reviser.PlanProblem):
        revise_preview(plan_id, course["teacher"]["teacher_id"], "lab on Wednesday",
                       client=ApprovedMeanwhile({"reply": "Done.", "days": [_day("wed", "Lab")]}))
    assert _plan_data(plan_id)["daily_plans"] == before


def test_another_teacher_cannot_change_a_preview(course):
    plan_id = _stored_plan(course)
    other = _register("weekother2")
    for path, body in (("revise", {"message": "change Monday"}), ("undo", None)):
        response = httpx.post(f"{API}/api/v1/next-week/{plan_id}/{path}", headers=_auth(other), json=body, timeout=15)
        assert response.status_code == 403


def test_the_preview_routes_do_not_hold_the_event_loop():
    import inspect

    from src.lms_agents.routers import next_week, plans

    for route in (next_week.preview_next_week, next_week.revise_next_week, plans.suggest_plan):
        target = getattr(route, "__wrapped__", route)
        assert not inspect.iscoroutinefunction(target), route.__name__
