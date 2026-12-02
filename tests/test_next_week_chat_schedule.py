from datetime import date

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import school_calendar


WEEK = date(2026, 11, 30)
WED = date(2026, 12, 2)
THU = date(2026, 12, 3)


def test_rebuilding_stops_before_calling_the_model_if_school_dates_changed(monkeypatch):
    monkeypatch.setattr(planning_crew, "_get_class_info", lambda _: {"subject": "Science", "grade_level": "5"})
    monkeypatch.setattr(planning_crew, "_get_client", lambda: pytest.fail("The dates changed before generation"))
    monkeypatch.setattr(school_calendar, "filter_school_days_for_planner",
                        lambda *args: (["wed"], [{"day": "thu", "label": "Closure"}]))

    result = planning_crew.run_planner("class", "teacher", selected_days=["wed", "thu"],
                                       week_start_date=WEEK, expected_dates=[WED, THU])

    assert result["schedule_conflict"] is True


def test_rebuilt_lessons_are_dated_and_ordered_by_the_confirmed_schedule():
    result = planning_crew._confirmed_daily_plans(
        [{"day": "Thu", "date": "2026-11-30", "title": "Second"},
         {"day": "Wednesday", "date": "2026-11-30", "title": "First"}],
        [WED, THU],
    )
    assert [(day["day"], day["date"], day["title"]) for day in result] == [
        ("wed", WED.isoformat(), "First"), ("thu", THU.isoformat(), "Second"),
    ]


@pytest.mark.parametrize("days", [
    [],
    [{"day": "wed"}, {"day": "fri"}],
    [{"day": "wed"}, {"day": "wed"}, {"day": "thu"}],
])
def test_incomplete_or_duplicate_days_cannot_be_saved_as_a_confirmed_rebuild(days):
    with pytest.raises(ValueError, match="confirmed teaching days"):
        planning_crew._confirmed_daily_plans(days, [WED, THU])
