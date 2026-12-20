"""One request creates a bounded editable preview. Only the teacher can approve the work."""
from copy import deepcopy
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from src.lms_agents.routers import next_week
from src.lms_agents.tools import lesson_collection as collection, package_request, plan_reviser
from tests.test_week_collection import _orders

DATES = [date(2027, 1, 11) + timedelta(days=i) for i in range(5)]


def request(count, **options):
    return package_request.PackageRequest(mode="lesson" if count == 1 else "unit", **options)


def outline(count=1, **options):
    req = request(count, **options)
    days = [dict(day=key, topic=f"Meadow {i}", date=DATES[i].isoformat(),
                 learning_objectives=["I can identify a food chain."], standards=["SCI.1"],
                 procedures=[dict(phase="Teach", description="Trace the arrows.", duration_minutes=15)],
                 lesson_connections={"terms": ["producer"], "example": "A rabbit eats grass.",
                                     "evidence": "Explain each arrow.", "visual": "A food web."},
                 asked_materials={"add": ["challenge"]}, asked_counts={"worksheet": 100},
                 work_orders=[{"output_template_id": "quiz_test", "config": {"teacher_changed": True},
                               "accommodations": ["injected"]}])
            for i, key in enumerate(["mon", "tue", "wed", "thu", "fri"][:count])]
    shape = {"by_lesson": True, "period": 40, "include": ["worksheet"], "print_look": "academic"}
    return {"day_shape": shape, "daily_plans": package_request.prepare(days, shape, req)}


@pytest.mark.parametrize("section,field", [("lesson_connections", "record"), ("materials_needed", "local_record")])
def test_private_dimensions_cannot_be_promoted_to_student_lesson_data(section, field):
    day = outline()["daily_plans"][0]
    day[section] = {"teacher_only": True, field: [["Plot", "Length"], ["PRIVATE", 4]]}
    with pytest.raises(ValueError, match="teacher-only"):
        package_request.prepare([day], {"period": 40}, request(1))


def test_no_private_caption_or_rule_on_a_public_record():
    day = outline()["daily_plans"][0]
    day["lesson_connections"]["record"] = [["Plot", "Length"], ["A", 4]]
    day["materials_needed"] = {"teacher_only": True, "caption": "PRIVATE",
                               "shared_generation_rules_for_all_days": "Caption: PRIVATE."}
    prepared = package_request.prepare([day], {"period": 40}, request(1))[0]["lesson_connections"]
    assert prepared["record"] == day["lesson_connections"]["record"] and prepared["caption"] == ""


def test_planned_activity_reaches_its_writer_without_other_assignments_or_contact_data():
    plan = outline(5)
    plan["daily_plans"][-1]["procedures"] = [
        {"phase": "Warm-up", "description": "Review yesterday’s row."},
        {"phase": "Independent application: Friday quiz", "description": "Compare Wed with Mon."},
        {"phase": "Check for learning", "description": "After the quiz, collect two unscored reflections."},
        {"phase": "Warm-up", "description": "Contact test@example.org."},
    ]
    refs = {o["template"]: collection.reference(o["work_order"]) for o in _orders(plan) if o["day"] == "fri"}
    assert "Review yesterday" in refs["warm_up"] and "example.org" not in refs["warm_up"]
    assert "Compare Wed with Mon." in refs["quiz_test"] and "two unscored" not in refs["quiz_test"]
    assert "two unscored" in refs["exit_ticket"] and "Compare Wed with Mon." not in refs["exit_ticket"]


def test_key_skips_the_student_reflection():
    from src.lms_agents.tools.template_renderer import _render_scaffolds

    data = {"scaffolds": {"self_check_prompt": "Did I check the row?"}}
    assert "Did I check the row?" in _render_scaffolds(data)[1]
    assert not _render_scaffolds(data, answer_key=True)[1]


def test_explicitly_homework_free_packet_is_rejected_before_approval():
    plan = outline(5)
    for day in plan["daily_plans"]:
        day["homework"] = "No homework tonight."
    with pytest.raises(ValueError, match="No homework is scheduled"):
        package_request.prepare(plan["daily_plans"], plan["day_shape"], request(5))
    plan["daily_plans"][1]["homework"] = "Identify a producer."
    days = package_request.prepare(plan["daily_plans"], plan["day_shape"], request(5))
    assert collection.packet_nights({"daily_plans": days}) == ["tue"]


def test_source_table_reaches_every_writer_including_review_and_assessment():
    plan = outline(5)
    source = [["Day", "Sightings"], ["Mon", 3], ["Tue", 5], ["Wed", 4]]
    for day in plan["daily_plans"]:
        day["materials_needed"] = {"local_record": deepcopy(source), "selected": ["worksheet"]}
    plan["daily_plans"][0]["materials_needed"]["shared_generation_rules_for_all_days"] = (
        "Do not send this. Caption: Same spot, ten minutes per morning. No forwarding.")
    days = plan["daily_plans"] = package_request.prepare(plan["daily_plans"], plan["day_shape"], request(5))
    orders = _orders(plan)
    assert len(orders) == 36
    for item in orders:
        work = item["work_order"]
        assert work["lesson_collection"]["record"] == source
        text = collection.reference(work)
        assert '["Wed", 4]' in text and "Same spot, ten minutes per morning." in text
        assert "Do not send" not in text and "No forwarding" not in text
        assert "parallel example" not in text
    old = {item["template"]: item["work_order"] for item in orders if item["day"] == "fri"}
    days[1]["lesson_connections"]["record"][1][1] = 7
    new = {item["template"]: item["work_order"] for item in _orders(plan) if item["day"] == "fri"}
    assert old["worksheet"]["lesson_collection"] == new["worksheet"]["lesson_collection"]
    assert old["quiz_test"]["unit_sequence"] != new["quiz_test"]["unit_sequence"]
    assert '["Mon", 7]' in collection.reference(new["quiz_test"])


@pytest.mark.parametrize("cell", [True, None, float("inf"), -1e12, "=prompt()", "Student_123",
                                  "x@example.org", "https://test.test", {"rows": []}, "x" * 57])
def test_record_validation_rejects_the_entire_table(cell):
    plan = outline()
    plan["daily_plans"][0]["lesson_connections"]["record"] = [["Day", "Count"], ["Mon", cell]]
    with pytest.raises(ValueError, match="source table"):
        package_request.prepare(plan["daily_plans"], plan["day_shape"], request(1))
    assert not collection.table_rows([["Col", "col"], ["Name", 2]])
    assert not collection.table_rows([["First", "Second"], ["Name"]])


def test_editing_lesson_outline_does_not_drop_fixed_observations(monkeypatch):
    from tests.test_week_collection import _mock_preview, _edit
    plan = outline(1)
    plan["revision"] = 1
    table = [["Pencils", "Cost"], [3, 6], [2, 5]]
    plan["daily_plans"][0]["lesson_connections"].update(record=table, caption="Before tax")
    saved = []
    _mock_preview(monkeypatch, plan, saved)
    plan_reviser.set_lesson_outline("plan", "teacher", "mon", _edit())
    changed = saved[0][3]["daily_plans"][0]["lesson_connections"]
    assert changed["record"] == table and changed["caption"] == "Before tax"


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
def test_complete_lessons_survive_planner_choices_revisions_and_durable_orders(count):
    plan = outline(count)
    days = plan["daily_plans"]
    kinds = [[o["output_template_id"] for o in day["work_orders"]] for day in days]
    assert {x for row in kinds for x in row} == {*collection.CORE, *collection.FORMATS}
    assert all(len(row) == len(set(row)) for row in kinds)
    assert sum("quiz_test" in row for row in kinds) == 1 and "quiz_test" in kinds[-1]
    assert sum("homework_packet" in row for row in kinds) == 1
    again = plan_reviser._settle_revision(deepcopy(days), plan["day_shape"])
    assert [[o["output_template_id"] for o in d["work_orders"]] for d in again] == kinds
    orders = _orders(plan)
    assert len(orders) == sum(map(len, kinds))
    for item in orders:
        work = item["work_order"]
        assert work["design_theme"] == "academic" and work["question_count"] < 100
        assert item["fresh"] and not work["accommodation_versions"]
        if item["template"] == "warm_up" and item["day"] != "mon":
            previous = days[[day["day"] for day in days].index(item["day"]) - 1]
            assert work["topic"] == previous["topic"]
        assert work["lesson_collection"]["evidence"] == "Explain each arrow."


def test_explicit_choices_and_nonfinal_quiz_override_defaults():
    plan = outline(3, formats=["worksheet", "quiz_test", "slide_deck"], quiz_day="tue", illustrated=False)
    orders = _orders(plan)
    assert {x["template"] for x in orders} == {"worksheet", "quiz_test", "slide_deck"}
    assert [x["day"] for x in orders if x["template"] == "quiz_test"] == ["tue"]
    assert not any(x["work_order"].get("illustrate_worksheet") for x in orders)


def test_unit_sequence_is_selective_and_time_ordered():
    plan = outline(5, quiz_day="wed")
    plan["daily_plans"][0]["lesson_connections"]["private"] = "PRIVATE"
    plan["daily_plans"][-1]["lesson_connections"]["fact"] = "A later concept"
    jobs = {(m["day"], m["template"]): m["work_order"] for m in _orders(plan)}
    assert "unit_sequence" not in jobs["tue","worksheet"]
    quiz = jobs["wed","quiz_test"]
    assert [x["day"] for x in quiz["unit_sequence"]] == ["mon","tue","wed"]
    assert "A later concept" not in collection.reference(quiz)
    homework = collection.reference(jobs["mon","homework_packet"])
    assert "A later concept" in homework and "PRIVATE" not in homework
    assert len(jobs["mon","vocab_cards"]["unit_sequence"]) == 5


def test_copy_budget_counts_each_profile_before_generation():
    plan = outline(5)
    selected = [{"day": day["day"], "template": order["output_template_id"],
                 "profiles": ["ell_beginner", "gifted_enriched", "504_extended_time", "ell_intermediate"]}
                for day in plan["daily_plans"] for order in day["work_orders"]
                if order["output_template_id"] in collection.ADAPTABLE]
    assert collection.checked_versions(plan, selected[:10])
    with pytest.raises(ValueError, match="40 adapted copies"):
        collection.checked_versions(plan, selected[:11])


def test_reject_unavailable_quiz_day_and_unchecked_inputs():
    with pytest.raises(ValueError):
        outline(2, quiz_day="fri")
    for fields in (dict(formats=["video"]), dict(formats=[]), dict(profiles=["student_22"]),
                   dict(approved=True), dict(formats=["worksheet", "worksheet"])):
        with pytest.raises(ValidationError):
            request(1, **fields)


def test_private_metadata_does_not_reach_role_neutral_reference():
    work = {"lesson_collection": {"version": "123", "terms": ["habitat", "student_234"],
            "evidence": "Follow two arrows.", "source": "https://private.example",
            "figures": [{"letter": "A", "caption": "The meadow", "key": "private.png", "encoded": "SECRET"}]}}
    text = collection.reference(work)
    assert "habitat" in text and "The meadow" in text and "Follow two arrows" in text
    assert not any(t in text for t in ("student_234", "private", "SECRET"))
    assert not collection.reference(dict(work, source_only=True))


def test_bad_schedule_and_long_notes_rejected_before_model(monkeypatch):
    monkeypatch.setattr(next_week, "_class_for_teacher", lambda *_: {"grade_level": "5", "subject": "Science"})
    monkeypatch.setattr(next_week, "run_planner", lambda **kw: pytest.fail("invalid request reached planner"))
    for change in ({"note": "x" * 601}, {"expected_dates": [DATES[2], DATES[1]]}, {"expected_dates": None},
                   {"note": " "}, {"days": 3}, {"collection_additions": ["task_cards"]}):
        data = dict(class_id="class", note="Grade 5 food chains", week_start=str(DATES[0]), days=2,
                    expected_dates=DATES[:2], package_request={"mode": "unit"})
        data.update(change)
        try:
            body = next_week.NextWeekPreviewRequest(**data)
        except ValidationError:
            continue
        assert next_week.preview_next_week(body, "teacher").status_code in (400, 422)


def court_day():
    return {"day": "mon", "package_request": {"mode": "unit"},
            "work_orders": [{"output_template_id": "worksheet"}],
            "lesson_connections": {"example": "Do not copy explanations into the grid.",
                                   "record": [["Court", "Width (m)", "Length (m)"],
                                              ["Willow", 4, 8], ["Cedar", 5, 7],
                                              ["Maple", 3, 6], ["Pine", 2, 9]]}}


def test_math_preview_uses_the_print_dimensions_once_without_mutating_the_planner(monkeypatch):
    from unittest.mock import Mock
    from src.lms_agents.tools import rectangle_plate

    source = {"daily_plans": [court_day(), dict(court_day(), day="tue", work_orders=[])]}
    original = deepcopy(source)
    parse = Mock(wraps=rectangle_plate.dimensions)
    monkeypatch.setattr(rectangle_plate, "dimensions", parse)
    monkeypatch.setattr(next_week, "_class_for_teacher", lambda *_: {"grade_level": "4", "subject": "Math"})
    monkeypatch.setattr(next_week, "run_planner", lambda **kw: source)
    req = next_week.NextWeekPreviewRequest(class_id="class")
    first, second = next_week.preview_next_week(req, "teacher")["daily_plans"]
    parse.assert_called_once_with(source["daily_plans"][0]["lesson_connections"])
    assert first["measurement_preview"] == {
        "unit": "m", "rectangles": [{"name": "Willow", "columns": 8, "rows": 4},
                                    {"name": "Cedar", "columns": 7, "rows": 5},
                                    {"name": "Maple", "columns": 6, "rows": 3},
                                    {"name": "Pine", "columns": 9, "rows": 2}]}
    assert "measurement_preview" not in second
    assert source == original
    source.clear()
    assert "daily_plans" not in next_week.preview_next_week(req, "teacher")


@pytest.mark.parametrize("subject,changes", [
    ("Science", {}), (None, {}), ("Math", {"package_request": {"mode": "lesson"}}),
    ("Math", {"work_orders": [{"output_template_id": "quiz_test"}]}),
    ("Math", {"lesson_connections": dict(court_day()["lesson_connections"], teacher_only=True)}),
    ("Math", {"lesson_connections": {"record": [["Name", "Length (m)", "Width (m)"], ["Field", 7, 0]]}}),
])
def test_reopening_drops_ineligible_or_injected_grids(subject, changes):
    day = dict(court_day(), measurement_preview={"unit": "fake"}, **changes)
    row = dict(plan_id="p", class_id="c", status="suggested", plan_data={"subject": subject, "daily_plans": [day]})
    assert "measurement_preview" not in next_week.reopened_preview(row)["daily_plans"][0]
    assert day["measurement_preview"]["unit"] == "fake"


def test_undo_restores_the_original_geometry_without_storing_a_preview(monkeypatch):
    changed = court_day()
    changed["lesson_connections"]["record"][1][2] = 12
    data = {"subject": "Mathematics", "daily_plans": [changed], "undo": [[court_day()]]}
    row = dict(plan_id="p", class_id="c", status="suggested", plan_data=data)
    before = deepcopy(row)
    monkeypatch.setattr(plan_reviser, "_load_plan", lambda *_: row)
    saved = {}
    monkeypatch.setattr(plan_reviser, "_save", lambda p, t, rev, updates: saved.update(updates))
    shown = next_week.reopened_preview(row)
    assert shown["daily_plans"][0]["measurement_preview"]["rectangles"][0]["columns"] == 12
    assert "undo" not in shown
    restored = plan_reviser.undo_preview("p", "teacher")
    assert restored["daily_plans"][0]["measurement_preview"]["rectangles"][0]["columns"] == 8
    assert saved["daily_plans"] == [court_day()]
    assert row == before
