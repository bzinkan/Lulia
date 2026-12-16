"""Teacher-selected tests survive the weekly preview, day edits and generation."""
import unittest

from src.lms_agents.tools import assessment_flow, assessment_plan, day_shape, sheet_counts, week_materials


def _day(name, kind="exit_ticket", *, paced=None):
    day = {"day": name, "topic": "Conditional probability", "work_orders": [week_materials.order(kind, [], 4)]}
    if paced:
        day["pacing_lesson"] = {"kind": paced, "lesson_id": name}
    return day


def _preview(days, settings):
    days = day_shape.settle_days(days, 50, ["quiz_test"], by_lesson=True,
                                 counts={"quiz_test": settings["question_count"]})
    day_shape.apply_assessment(days, settings)
    return days


def _build(day, settings):
    source = day["work_orders"][-1]
    count = sheet_counts.for_order(source, "quiz_test", {"quiz_test": settings.get("question_count", 10)}, 11, "Math")
    order = {"output_template_id": "quiz_test", "topic": day["topic"], "grade_level": "11", "question_count": count}
    assessment_flow.for_day(order, day, {"assessment_plan": settings}, source)
    return order


class AssessmentWeekTests(unittest.TestCase):
    def test_unpaced_missing_order_uses_final_teaching_day_not_friday(self):
        for count in (1, 41, 50):
            with self.subTest(count=count):
                plan = assessment_plan.week_settings({"purpose": "exam", "question_count": count}, "11")
                self.assertEqual(plan["skills"], [])
                original = [_day("mon"), _day("thu")]
                days = _preview(day_shape.schedule_assessment(original, ["mon", "thu"]), plan)
                self.assertEqual([d["work_orders"][0]["output_template_id"] for d in days], ["exit_ticket", "quiz_test"])
                self.assertEqual(original[-1]["work_orders"][0]["output_template_id"], "exit_ticket")
                self.assertEqual(days[-1]["work_orders"][0]["config"]["question_count"], count)
                order = _build(days[-1], plan)
                self.assertEqual(order["question_count"], count)
                self.assertEqual(order["assessment_plan"]["skills"][0]["name"], "Conditional probability")
                self.assertEqual(sum(order["difficulty_distribution"].values()), count)

    def test_existing_assessment_is_not_duplicated_or_replaced_by_variant(self):
        plan = assessment_plan.week_settings({"purpose": "unit_test"}, "K")
        self.assertEqual(plan["question_count"], 10)
        original = [_day("tue", "quiz_test"), _day("wed")]
        original[0]["work_orders"][0]["variant"] = "worksheet"
        days = _preview(day_shape.schedule_assessment(original, ["tue", "wed"]), plan)
        self.assertEqual([d["work_orders"][0]["variant"] for d in days], ["quiz_test", "exit_ticket"])
        self.assertEqual(_build(days[0], plan)["assessment_plan"]["purpose"], "unit_test")
        self.assertEqual(days, _preview(days, plan))

    def test_paced_lessons_keep_their_dates(self):
        plan = assessment_plan.week_settings({"purpose": "quiz", "question_count": 6}, "4")
        days = _preview([_day("mon", "quiz_test", paced="lesson"), _day("tue", paced="assessment"),
                         _day("wed", "quiz_test", paced="lesson")], plan)
        self.assertEqual([d["work_orders"][0]["output_template_id"] for d in days],
                         ["exit_ticket", "quiz_test", "exit_ticket"])
        self.assertEqual(_build(days[1], plan)["question_count"], 6)
        for d in (days[0], days[2]):
            self.assertNotIn("assessment_plan", d["work_orders"][0])

    def test_selected_standards_belong_to_test_and_drop_is_not_undone(self):
        plan = assessment_plan.week_settings({"purpose": "exam", "skills": [
            {"name": "Compute conditional probability", "code": "S-CP.3"},
            {"name": "Use a two-way table", "code": "S-CP.4"},
        ]}, "11")
        initial = {**_day("tue", "quiz_test"), "standards": ["S-CP.5"]}
        days = _preview([initial], plan)
        self.assertEqual(days[0]["standards"], ["S-CP.5"])
        self.assertEqual(days[0]["work_orders"][0]["standards_ids"], ["S-CP.3", "S-CP.4"])
        self.assertEqual(_build(days[0], plan)["standards_ids"], ["S-CP.3", "S-CP.4"])
        dropped = week_materials.apply(days, [{"day": "tue", "kind": "quiz_test", "do": "drop"}])
        self.assertFalse(_preview(dropped, plan)[0]["work_orders"])

    def test_revised_count_and_points_match_preview_without_changing_other_tests(self):
        plan = assessment_plan.week_settings({
            "purpose": "exam", "question_count": 20, "total_points": 40,
            "skills": [{"name": "Probability"}, {"name": "Distributions"}],
            "formats": ["multiple_choice", "short_answer"], "format_counts": {"multiple_choice": 12, "short_answer": 8}
        }, "11")
        days = _preview([_day("mon", "quiz_test"), _day("thu", "quiz_test")], plan)
        changes = week_materials.clean_changes(
            [{"day": "thu", "kind": "quiz_test", "do": "count", "questions": 48}],
            "Make Thursday's exam 48 questions", days, ["thu"])
        fresh = _preview(week_materials.apply(days, changes), plan)
        self.assertEqual(days[0], fresh[0])
        self.assertEqual(plan["question_count"], 20)
        preview = fresh[1]["work_orders"][0]["assessment_plan"]
        built = _build(fresh[1], plan)["assessment_plan"]
        self.assertEqual(built["question_count"], 48)
        self.assertEqual(sum(built["format_counts"].values()), 48)
        self.assertEqual(sum(s["question_count"] for s in built["skills"]), 48)
        self.assertEqual(built["total_points"], preview["total_points"])
        self.assertGreaterEqual(built["total_points"], 48)
        with self.assertRaisesRegex(ValueError, "per assessment skill"):
            assessment_plan.week_settings(plan, revised_count=1)

    def test_inferred_exam_respects_the_preview_count(self):
        day = _day("wed", "quiz_test")
        day["title"] = "Cumulative exam"
        built = _build(day, {})
        self.assertEqual(built["assessment_plan"]["purpose"], "exam")
        self.assertEqual(built["question_count"], 4)

    def test_pack_limits_and_ordinary_sheets_are_unchanged(self):
        self.assertEqual(sheet_counts.clean_counts({"quiz_test": 49})["quiz_test"], 24)
        source = {"config": {"question_count": 50, "count_from": "teacher"}}
        self.assertEqual(sheet_counts.for_order(source, "worksheet", None, 11, "Math"), 40)
        self.assertEqual(sheet_counts.for_order(source, "quiz_test", None, 11, "Math"), 50)


def test_planner_to_build_with_and_without_a_selected_exam(monkeypatch):
    import json
    from src.lms_agents.crews import analytics_crew, planning_crew as planner
    from src.lms_agents.tools import school_calendar

    prompts = []
    monkeypatch.setattr(planner, "_get_class_info", lambda _: {"subject": "Math", "grade_level": "11"})
    monkeypatch.setattr(planner, "_get_calendar_week", lambda *_: [])
    monkeypatch.setattr(school_calendar, "filter_school_days_for_planner", lambda *_a, **_kw: (["mon", "wed"], []))
    monkeypatch.setattr(planner.plan_humanities, "permitted", lambda *_: False)
    monkeypatch.setattr(planner, "query_history", lambda *_a, **_kw: [])
    monkeypatch.setattr(analytics_crew, "get_planner_analytics", lambda *_: {})
    monkeypatch.setattr(planner, "_get_client", lambda: None)
    monkeypatch.setattr(planner, "generate_brief", lambda **kw: None)
    monkeypatch.setattr(planner, "_store_plan", lambda **kw: "testplan")
    monkeypatch.setattr(planner, "_call_claude", lambda _client, _model, _system, user, **kw:
                        prompts.append(user) or json.dumps({"daily_plans": [_day("mon"), _day("wed")]}))
    args = dict(class_id="class", teacher_id="owner", selected_days=["mon", "wed"], material_types=["quiz_test"],
                materials_by_lesson=True, content_source="custom", custom_prompt="Conditional probability")
    default = planner.run_planner(**args)
    assert [d["work_orders"][0]["output_template_id"] for d in default["daily_plans"]] == ["exit_ticket"] * 2
    selected = {"purpose": "exam", "question_count": 50, "minutes": 90}
    plan = planner.run_planner(**args, assessment_plan=selected)
    assert "Cumulative exam with 50 questions" in prompts[-1]
    assert plan["day_shape"]["counts"]["quiz_test"] == 50
    rows = planner._build_plan_work_orders("testplan", plan, "class", "owner", "Math", "11")
    assert [(m["day"], m["template"]) for m in rows] == [("mon", "exit_ticket"), ("wed", "quiz_test")]
    assert rows[-1]["fresh"] and rows[-1]["work_order"]["question_count"] == 50
    assert rows[-1]["work_order"]["assessment_plan"]["minutes"] == 90
    # An explicitly chosen plan must not turn a paced lesson into an unscheduled test.
    missing = planner.run_planner(**args, assessment_plan=selected,
                                  focus={"pacing_days": {key: {"kind": "lesson"} for key in args["selected_days"]}})
    assert "scheduled assessment" in missing["error"]
    assert len(prompts) == 2


def test_live_week_release_status_is_scoped_and_rechecks_corrections(monkeypatch):
    from unittest.mock import MagicMock
    from src.lms_agents.crews import planning_crew as planner

    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(planner, "get_connection", lambda: conn)
    item = {"template": "quiz_test", "assignment_id": "a", "status": "complete"}
    result = {"assignment_id": "a", "output_template_id": "quiz_test", "qa_report": {"approved": False},
              "assessment_plan": {"purpose": "exam", "question_count": 50, "skills": [{"name": "Reasoning"}]}}
    cursor.fetchall.return_value = [result]
    planner.refresh_assessment_status([item], "owner", "class")
    assert cursor.execute.call_args.args[1] == ("owner", "class", ["a"])
    assert item["release_blocked"]
    assert item["assessment_plan"] == {"purpose": "exam", "question_count": 50}
    assert "qa_report" not in item
    result["qa_report"] = {"approved": True}
    planner.refresh_assessment_status([item], "owner", "class")
    assert not item["release_blocked"]
