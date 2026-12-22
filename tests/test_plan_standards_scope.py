"""A calendar or typed list cannot side-step the class's standards catalog."""
import json

import pytest

from src.lms_agents.crews import analytics_crew, planning_crew as planner
from src.lms_agents.tools import school_calendar, standards_match


@pytest.fixture
def planning(monkeypatch):
    prompts = []
    monkeypatch.setattr(planner, "_get_class_info", lambda _: {"grade_level": "4", "subject": "Math"})
    monkeypatch.setattr(planner, "_get_calendar_week",
                        lambda *_: [{"week_number": 4, "standards_scheduled": ["4.OA.3", "4.OLD", "4.OA.3"]}])
    monkeypatch.setattr(school_calendar, "filter_school_days_for_planner", lambda *a, **kw: (["mon"], []))
    monkeypatch.setattr(planner.plan_humanities, "permitted", lambda *_: False)
    monkeypatch.setattr(planner, "query_history", lambda *a, **kw: [])
    monkeypatch.setattr(analytics_crew, "get_planner_analytics", lambda *_: {})
    monkeypatch.setattr(planner, "_get_client", lambda: None)
    monkeypatch.setattr(planner, "generate_brief", lambda **kw: None)
    monkeypatch.setattr(planner, "_store_plan", lambda **kw: "plan")
    monkeypatch.setattr(planner, "_call_claude", lambda a, b, c, user, **kw:
                        prompts.append(user) or json.dumps({"daily_plans": [{"day": "mon", "title": "Models"}]}))

    def lookup(cur, codes, *, teacher_id, class_id):
        assert (teacher_id, class_id) == ("owner", "class")
        return {"4.OA.3": "The scoped statement"} if "4.OA.3" in codes else {}

    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lookup)
    return prompts


def test_week_calendar_uses_only_usable_descriptions(planning):
    planner.run_planner("class", "owner", selected_days=["mon"])
    assert planning[0].count("The scoped statement") == 1
    assert "4.OLD" not in planning[0]


def test_ambiguous_explicit_selection_requires_review_before_generation(planning):
    result = planner.run_planner("class", "owner", content_source="standards", standards_input="4.OA.3, 4.OLD",
                                 selected_days=["mon"])
    assert "4.OLD" in result["error"] and "4.OA.3" not in result["error"]
    assert planning == []
