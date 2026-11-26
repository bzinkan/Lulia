"""A calendar's lesson over several days is one lesson, and each day knows which day it is (Phase 83)."""
from datetime import date, timedelta

from src.lms_agents.tools import calendar_grid, class_pacing, pacing_week, unit_guide
from src.lms_agents.tools import google_integration_sync as sync

# Module 11 as a teacher's calendar writes it: two days for each of L1 to L4, then a
# review day and a test. L3 runs over a weekend.
MODULE_11 = {
    date(2026, 11, 30): ["Module 11", "Coordinate planes", "L1"],
    date(2026, 12, 1): ["L1 all quadrants"],
    date(2026, 12, 2): ["L2 graph polygons"],
    date(2026, 12, 3): ["L2 graph polygons"],
    date(2026, 12, 4): ["L3 find distance"],
    date(2026, 12, 7): ["L3 find distance"],
    date(2026, 12, 8): ["L4 find perimeter"],
    date(2026, 12, 9): ["L4 find area"],
    date(2026, 12, 10): ["review"],
    date(2026, 12, 11): ["test"],
}
GUIDE = {"units": [{"number": 11, "name": "Coordinate planes", "lessons": 4, "days": 14, "notes": []}]}


def _units():
    return calendar_grid.join_lesson_days(calendar_grid.dated_pacing(MODULE_11)["units"])


def test_a_lessons_days_become_one_lesson_with_every_date():
    lessons = _units()[0]["lessons"]
    assert [(lesson["title"], lesson["periods"]) for lesson in lessons] == [
        ("L1 all quadrants", 2), ("L2 graph polygons", 2), ("L3 find distance", 2), ("L4 find perimeter", 2),
        ("review", 1), ("test", 1)]
    l3 = lessons[2]
    assert l3["planned_date"] == "2026-12-04" and l3["planned_dates"] == ["2026-12-04", "2026-12-07"]
    assert l3["objective"].startswith("L3 find distance, 2 days in your calendar. Fri, Dec 4: L3 find distance;")
    assert "Wed, Dec 9: L4 find area" in lessons[3]["objective"]
    assert lessons[5]["kind"] == "assessment" and "planned_dates" not in lessons[5]
    assert all(class_pacing._lesson(lesson) for lesson in lessons)      # the pacing map accepts them
    assert class_pacing._lesson(l3)["planned_dates"] == ["2026-12-04", "2026-12-07"]


def test_days_join_by_repeated_words_but_never_across_a_test():
    days = {date(2026, 11, 3): ["Mod 4 L1", "Add & subtract decimals"],
            date(2026, 11, 4): ["Add & subtract decimals"],
            date(2026, 11, 5): ["L2 multiply decimals"],
            date(2026, 11, 6): ["Multiply decimals"],
            date(2026, 11, 9): ["Quiz"],
            date(2026, 11, 10): ["Quiz"]}
    lessons = calendar_grid.join_lesson_days(calendar_grid.dated_pacing(days)["units"])[0]["lessons"]
    assert [lesson["periods"] for lesson in lessons] == [2, 2, 1, 1]


def _map(units):
    lessons = []
    for unit in units:
        for index, lesson in enumerate(unit["lessons"]):
            lessons.append({**class_pacing._lesson({**lesson, "id": f"{unit['name']}-{index}"}),
                            "status": "pending", "periods_taught": 0})
    return {"revision": 1, "program": "Calendar", "edition": "Google Drive", "units": [{"name": "Module 11", "lessons": lessons}]}


def test_each_school_day_gets_its_own_day_of_the_lesson_even_after_a_weekend():
    pacing_map = _map(_units())
    week = [date(2026, 12, 7) + timedelta(days=i) for i in range(5)]
    options = pacing_week.pacing_options(pacing_map, week)
    titles = {lesson["id"]: lesson["title"] for lesson in options["lessons"]}
    assert [titles[day["lesson_id"]] for day in options["days"]] == [
        "L3 find distance", "L4 find perimeter", "L4 find perimeter", "review", "test"]
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    assert (refs["mon"]["period_number"], refs["mon"]["estimated_periods"]) == (2, 2)   # Monday is L3's second day
    assert (refs["tue"]["period_number"], refs["wed"]["period_number"]) == (1, 2)
    first = pacing_week.pacing_options(pacing_map, [date(2026, 11, 30) + timedelta(days=i) for i in range(5)])
    assert [titles[day["lesson_id"]] for day in first["days"]] == [
        "L1 all quadrants", "L1 all quadrants", "L2 graph polygons", "L2 graph polygons", "L3 find distance"]


def test_the_guide_speaks_for_the_whole_unit_never_one_lesson():
    assert unit_guide.per_lesson(4, 14) == "about 3–4 days a lesson"
    assert unit_guide.per_lesson(5, 20) == "about 4 days a lesson"
    assert unit_guide.per_lesson(5, 3) == "about 1 day a lesson"
    named = unit_guide.name_units(_units(), GUIDE)[0]["lessons"]
    assert named[1]["objective"].endswith(
        "In Module 11: Coordinate planes, the pacing guide plans 4 lessons in about 14 days for the whole unit, "
        "about 3–4 days a lesson.")
    assert "planned for 1 day" in named[4]["objective"]                  # the review day
    assert "planned for 1 day" not in named[1]["objective"]


def test_what_lulia_learned_counts_a_calendars_school_days():
    from src.lms_agents.tools import teacher_dna
    assert teacher_dna._google_line({"provider": "drive", "name": "Calendar", "lessons": 57, "dated": True,
                                     "planner": True, "days_off": 12}) == (
        "Google Drive: “Calendar” gave Lulia lessons for 57 school days for your pacing and 12 days off for your Calendar.")


def test_the_recommendation_lists_every_day_of_a_lesson():
    data = {"pacing": calendar_grid.dated_pacing(MODULE_11), "planner": {"days": 10}}
    week = sync._week_lessons(sync._drive_units(data, GUIDE), date(2026, 11, 30))
    assert [day["title"] for day in week["days"]] == [
        "L1 all quadrants (day 1 of 2)", "L1 all quadrants (day 2 of 2)", "L2 graph polygons (day 1 of 2)",
        "L2 graph polygons (day 2 of 2)", "L3 find distance (day 1 of 2)"]
    assert {day["unit"] for day in week["days"]} == {"Module 11: Coordinate planes"}
