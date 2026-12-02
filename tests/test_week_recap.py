"""How did this week go (Phase 131): the teacher's answers move the later lessons, a day's number counts real days, and
the planner is told what comes after."""
from copy import deepcopy
from datetime import date, timedelta
from uuid import uuid4

import pytest

from src.lms_agents.tools import calendar_grid, day_shape, pacing_week, week_recap

# Brian's 5th grade December, as his Drive calendar writes it.
BOXES = {
    "2026-11-30": ["Module 6", "Add & subtract", "Fractions with common", "denominators"],
    "2026-12-01": ["Adding fractions", "Unlike denominators"], "2026-12-02": ["Adding fractions", "Unlike denominators"],
    "2026-12-03": ["Subtracting fractions", "Unlike denominators"],
    "2026-12-04": ["Subtracting fractions", "Unlike denominators"],
    "2026-12-07": ["Add mixed numbers"], "2026-12-08": ["Add mixed numbers"],
    "2026-12-09": ["Subtract mixed numbers"], "2026-12-10": ["Subtract mixed numbers"],
    "2026-12-11": ["Borrowing from the", "whole"],
    "2026-12-14": ["Review"], "2026-12-15": ["Test"], "2026-12-16": ["Spiral review games"],
}
NOV30, DEC7, DEC14 = date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 14)
IDS = {}


def _units():
    days = {date.fromisoformat(key): words for key, words in BOXES.items()}
    units = calendar_grid.join_lesson_days(calendar_grid.dated_pacing(days)["units"])
    for unit in units:
        for lesson in unit["lessons"]:
            lesson.update(id=f"L{lesson['planned_date']}", status="pending", periods_taught=0, source="google_drive")
            IDS[lesson["title"].split(" ·")[0]] = lesson["id"]
    return units


UNITS = _units()
COMMON, ADDING, SUBTRACTING = "L2026-11-30", "L2026-12-01", "L2026-12-03"
ADD_MIXED, SUB_MIXED, BORROWING, REVIEW, TEST, GAMES = (
    "L2026-12-07", "L2026-12-09", "L2026-12-11", "L2026-12-14", "L2026-12-15", "L2026-12-16")


def school_day(day):
    return day.weekday() < 5 and day.isoformat() not in {"2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"}


def _recap(**outcomes):
    lessons = week_recap.week_lessons(UNITS, NOV30, None, school_day)
    raw = [{"lesson_id": key, **(value if isinstance(value, dict) else {"outcome": value})} for key, value in outcomes.items()]
    return {"week_start": NOV30, "move_later": True,
            "answers": week_recap.clean_answers(raw, lessons, UNITS, NOV30)}


def _dates(units):
    return {lesson["id"]: week_recap.lesson_dates(lesson) for unit in units for lesson in unit["lessons"]}


def _options(units, monday):
    week = [monday + timedelta(days=i) for i in range(5)]
    return pacing_week.pacing_options(
        {"revision": 1, "program": "Calendar", "edition": "Google Drive", "units": units}, [d for d in week if school_day(d)])


def _numbers(refs):
    return {day: (ref["lesson_id"], ref["period_number"], ref["estimated_periods"]) for day, ref in refs.items()}


# ---------------------------------------------------------------------------
# Moving the weeks after
# ---------------------------------------------------------------------------
def test_the_week_lists_its_lessons_once_each_with_their_days():
    lessons = week_recap.week_lessons(UNITS, NOV30, None, school_day)
    assert [(item["lesson_id"], len(item["days"]), item["later"], item["suggested"]) for item in lessons] == [
        (COMMON, 1, 0, "done"), (ADDING, 2, 0, "done"), (SUBTRACTING, 2, 0, "done")]


def test_everything_finished_moves_nothing():
    after = week_recap.overlay(UNITS, [_recap()], school_day)
    assert _dates(after) == _dates(UNITS)
    assert week_recap.moves(UNITS, after, DEC7) == []


def test_a_lesson_that_needs_another_day_takes_monday_and_pushes_the_rest():
    after = week_recap.overlay(UNITS, [_recap(**{SUBTRACTING: {"outcome": "more", "days": 1}})], school_day)
    dates = _dates(after)
    assert dates[SUBTRACTING] == ["2026-12-03", "2026-12-04", "2026-12-07"]
    assert dates[ADD_MIXED] == ["2026-12-08", "2026-12-09"]
    assert dates[SUB_MIXED] == ["2026-12-10", "2026-12-11"]
    assert dates[BORROWING] == ["2026-12-14"]
    assert (dates[REVIEW], dates[TEST]) == (["2026-12-15"], ["2026-12-16"])
    assert dates[GAMES] == ["2026-12-17"]                       # the empty Thursday takes up the move
    assert [move["lesson_id"] for move in week_recap.moves(UNITS, after, DEC7)] == [
        SUBTRACTING, ADD_MIXED, SUB_MIXED, BORROWING, REVIEW, TEST, GAMES]
    assert _dates(UNITS)[ADD_MIXED] == ["2026-12-07", "2026-12-08"]       # the map itself is not touched


def test_that_week_is_planned_as_day_three_and_the_next_lesson_starts_on_day_one():
    units = week_recap.overlay(UNITS, [_recap(**{SUBTRACTING: "more"})], school_day)
    options = _options(units, DEC7)
    assert [day["lesson_id"] for day in options["days"]] == [SUBTRACTING, ADD_MIXED, ADD_MIXED, SUB_MIXED, SUB_MIXED]
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    assert _numbers(refs) == {"mon": (SUBTRACTING, 3, 3), "tue": (ADD_MIXED, 1, 2), "wed": (ADD_MIXED, 2, 2),
                              "thu": (SUB_MIXED, 1, 2), "fri": (SUB_MIXED, 2, 2)}
    assert refs["mon"]["carried_over"] is True and not any(refs[day].get("carried_over") for day in ("tue", "wed", "thu", "fri"))
    assert pacing_week.lesson_before(options, refs)["title"].startswith("Subtracting fractions")


def test_a_moved_lessons_own_words_take_its_new_days():
    units = week_recap.overlay(UNITS, [_recap(**{SUBTRACTING: "more"})], school_day)
    words = {lesson["id"]: lesson["objective"] for unit in units for lesson in unit["lessons"]}
    assert words[ADD_MIXED] == "Add mixed numbers, 2 days. Tue, Dec 8: Add mixed numbers; Wed, Dec 9: Add mixed numbers"
    assert "3 days. Thu, Dec 3:" in words[SUBTRACTING]
    assert words[ADDING] == next(lesson["objective"] for lesson in UNITS[0]["lessons"] if lesson["id"] == ADDING)


def test_a_lesson_they_did_not_get_to_moves_whole_and_starts_on_day_one():
    units = week_recap.overlay(UNITS, [_recap(**{SUBTRACTING: "not_taught"})], school_day)
    assert _dates(units)[SUBTRACTING] == ["2026-12-07", "2026-12-08"]
    refs = pacing_week.resolve_pacing(_options(units, DEC7), 1, _options(units, DEC7)["days"])
    assert _numbers(refs)["mon"] == (SUBTRACTING, 1, 2) and not refs["mon"].get("carried_over")
    assert pacing_week.lesson_before(_options(units, DEC7), refs)["title"].startswith("Adding fractions")


def test_a_lesson_left_out_moves_nothing_and_no_warm_up_reviews_it():
    units = week_recap.overlay(UNITS, [_recap(**{SUBTRACTING: "drop"})], school_day)
    assert _dates(units)[SUBTRACTING] == [] and _dates(units)[ADD_MIXED] == ["2026-12-07", "2026-12-08"]
    options = _options(units, DEC7)
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    assert pacing_week.lesson_before(options, refs)["title"].startswith("Adding fractions")


def test_two_lessons_carry_in_their_own_order():
    units = week_recap.overlay(UNITS, [_recap(**{ADDING: "more", SUBTRACTING: "not_taught"})], school_day)
    options = _options(units, DEC7)
    assert [day["lesson_id"] for day in options["days"]] == [ADDING, SUBTRACTING, SUBTRACTING, ADD_MIXED, ADD_MIXED]


def test_the_teacher_may_leave_the_later_lessons_where_they_are():
    recap = {**_recap(**{SUBTRACTING: "more"}), "move_later": False}
    assert _dates(week_recap.overlay(UNITS, [recap], school_day)) == _dates(UNITS)


def test_days_off_are_passed_over_and_a_dated_event_stays():
    units = _units()
    units[-1]["lessons"].append({"id": "party", "title": "Holiday math/party", "objective": "x", "periods": 1, "kind": "lesson",
                                 "planned_date": "2026-12-17", "status": "pending", "periods_taught": 0})
    units[-1]["lessons"].append({"id": "jan", "title": "Multiply fractions", "objective": "x", "periods": 1, "kind": "lesson",
                                 "planned_date": "2026-12-18", "status": "pending", "periods_taught": 0})
    dates = _dates(week_recap.overlay(units, [_recap(**{SUBTRACTING: "more"})], school_day))
    assert dates["party"] == ["2026-12-17"]
    assert dates[GAMES] == ["2026-12-18"]
    assert dates["jan"] == ["2026-12-28"]              # past the 18th, over the no-school week
    assert week_recap.is_event("9:20 math map 5th") and week_recap.is_event("MAP-science · MASS")
    assert not week_recap.is_event("Story map") and not week_recap.is_event("Mass and weight") and not week_recap.is_event("Map skills")


def test_a_day_the_teacher_adds_in_drive_is_not_added_twice():
    recap = _recap(**{SUBTRACTING: "more"})
    moved = deepcopy(UNITS)                     # the teacher redates it in Drive: Thursday, Friday and Monday
    lesson = next(item for item in moved[0]["lessons"] if item["id"] == SUBTRACTING)
    lesson.update(planned_dates=["2026-12-03", "2026-12-04", "2026-12-07"], periods=3)
    later = next(item for item in moved[0]["lessons"] if item["id"] == ADD_MIXED)
    later.update(planned_date="2026-12-08", planned_dates=["2026-12-08", "2026-12-09"])
    third = next(item for item in moved[0]["lessons"] if item["id"] == SUB_MIXED)
    third.update(planned_date="2026-12-10", planned_dates=["2026-12-10"], periods=1)
    assert _dates(week_recap.overlay(moved, [recap], school_day)) == _dates(moved)


def test_a_lesson_a_re_sync_gave_a_new_id_is_found_by_its_words():
    renamed = deepcopy(UNITS)
    next(item for item in renamed[0]["lessons"] if item["id"] == SUBTRACTING)["id"] = "new-id"
    assert _dates(week_recap.overlay(renamed, [_recap(**{SUBTRACTING: "more"})], school_day))["new-id"][-1] == "2026-12-07"


def test_two_weeks_of_answers_build_on_each_other():
    first = _recap(**{SUBTRACTING: "more"})
    units = week_recap.overlay(UNITS, [first], school_day)
    lessons = week_recap.week_lessons(units, DEC7, None, school_day)
    assert [item["lesson_id"] for item in lessons] == [SUBTRACTING, ADD_MIXED, SUB_MIXED]
    second = {"week_start": DEC7, "move_later": True,
              "answers": week_recap.clean_answers([{"lesson_id": SUB_MIXED, "outcome": "more"}], lessons, UNITS, DEC7)}
    dates = _dates(week_recap.overlay(UNITS, [second, first], school_day))
    assert dates[SUB_MIXED] == ["2026-12-10", "2026-12-11", "2026-12-14"]
    assert (dates[BORROWING], dates[TEST]) == (["2026-12-15"], ["2026-12-17"])


# ---------------------------------------------------------------------------
# What the week held
# ---------------------------------------------------------------------------
def test_a_built_weeks_own_lessons_are_asked_about_and_the_ones_it_left_out():
    # The teacher gave Monday to last week's lesson by hand, so Borrowing lost its Friday.
    built = {"2026-12-07": SUBTRACTING, "2026-12-08": ADD_MIXED, "2026-12-09": ADD_MIXED, "2026-12-10": SUB_MIXED,
             "2026-12-11": SUB_MIXED}
    lessons = {item["lesson_id"]: item for item in week_recap.week_lessons(UNITS, DEC7, built, school_day)}
    assert list(lessons) == [SUBTRACTING, ADD_MIXED, SUB_MIXED, BORROWING]
    assert (lessons[BORROWING]["in_week"], lessons[BORROWING]["suggested"]) == (False, "not_taught")
    assert lessons[SUBTRACTING]["suggested"] == "done"
    short = week_recap.week_lessons(UNITS, DEC7, {"2026-12-07": SUBTRACTING, "2026-12-08": ADD_MIXED}, school_day)
    assert next(item for item in short if item["lesson_id"] == ADD_MIXED)["suggested"] == "more"


def test_a_week_built_from_units_has_nothing_to_move():
    assert week_recap.week_lessons(UNITS, DEC7, {}, school_day) == []


def test_a_snow_day_is_suggested_as_a_day_still_owed():
    snow = lambda day: school_day(day) and day.isoformat() not in {"2026-12-04"}      # noqa: E731
    lessons = {item["lesson_id"]: item for item in week_recap.week_lessons(UNITS, NOV30, None, snow)}
    assert (lessons[SUBTRACTING]["suggested"], lessons[SUBTRACTING]["more_days"]) == ("more", 1)
    assert lessons[SUBTRACTING]["taught"] == ["2026-12-03"] and lessons[SUBTRACTING]["off"] == ["2026-12-04"]
    both = lambda day: school_day(day) and day.isoformat() not in {"2026-12-03", "2026-12-04"}      # noqa: E731
    lessons = {item["lesson_id"]: item for item in week_recap.week_lessons(UNITS, NOV30, None, both)}
    assert lessons[SUBTRACTING]["suggested"] == "not_taught"
    # A snow day's lesson is its own first and second day, not its third.
    recap = {"week_start": NOV30, "move_later": True, "answers": week_recap.clean_answers(
        [{"lesson_id": SUBTRACTING, "outcome": "more"}], week_recap.week_lessons(UNITS, NOV30, None, snow), UNITS, NOV30)}
    options = _options(week_recap.overlay(UNITS, [recap], snow), DEC7)
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    assert _numbers(refs)["mon"] == (SUBTRACTING, 2, 2) and not refs["mon"].get("carried_over")


def test_answers_are_held_to_the_weeks_lessons():
    lessons = week_recap.week_lessons(UNITS, NOV30, None, school_day)
    with pytest.raises(week_recap.RecapProblem):
        week_recap.clean_answers([{"lesson_id": "someone-else", "outcome": "more"}], lessons, UNITS, NOV30)
    answers = week_recap.clean_answers([{"lesson_id": ADDING, "outcome": "more", "days": 99}], lessons, UNITS, NOV30)
    assert [item["outcome"] for item in answers] == ["done", "more", "done"]
    assert answers[1]["days"] == week_recap.MAX_MORE_DAYS


def test_lessons_with_no_dates_continue_where_the_teacher_stopped():
    units = [{"id": "u", "name": "Unit 1", "lessons": [
        {"id": "a", "title": "Ratios", "periods": 2, "periods_taught": 2, "status": "pending"},
        {"id": "b", "title": "Rates", "periods": 1, "periods_taught": 0, "status": "pending"}]}]
    recap = {"week_start": NOV30, "move_later": True, "answers": [
        {"lesson_id": "a", "unit": "Unit 1", "title": "Ratios", "outcome": "more", "days": 2, "planned": [], "taught": [], "later": 0}]}
    options = _options(week_recap.overlay(units, [recap], school_day), DEC7)
    assert [day["lesson_id"] for day in options["days"]] == ["a", "a", "b", None, None]
    refs = pacing_week.resolve_pacing(options, 1, options["days"][:3])
    assert _numbers(refs) == {"mon": ("a", 3, 4), "tue": ("a", 4, 4), "wed": ("b", 1, 1)}
    assert refs["mon"]["carried_over"] and not refs["wed"].get("carried_over")


def test_a_sheet_dated_by_the_week_starts_with_the_unfinished_lesson():
    units = [{"id": "u", "name": "Unit 1", "lessons": [
        {"id": "a", "title": "Ratios", "periods": 4, "periods_taught": 4, "status": "pending", "planned_date": "2026-11-30"},
        {"id": "b", "title": "Rates", "periods": 5, "periods_taught": 0, "status": "pending", "planned_date": "2026-12-07"}]}]
    recap = {"week_start": NOV30, "move_later": True, "answers": [
        {"lesson_id": "a", "unit": "Unit 1", "title": "Ratios", "outcome": "more", "days": 1, "planned": [], "taught": [], "later": 0}]}
    assert week_recap.map_kind(units[0]["lessons"]) == "weekly"
    options = _options(week_recap.overlay(units, [recap], school_day), DEC7)
    assert [day["lesson_id"] for day in options["days"]] == ["a", "b", "b", "b", "b"]


# ---------------------------------------------------------------------------
# A day's number, with no answers at all
# ---------------------------------------------------------------------------
def test_picking_a_lesson_again_by_hand_continues_it_and_the_next_starts_at_day_one():
    options = _options(deepcopy(UNITS), DEC7)
    slots = [{**day, "lesson_id": SUBTRACTING} if day["date"] == "2026-12-07" else day for day in options["days"]]
    refs = pacing_week.resolve_pacing(options, 1, slots)
    assert _numbers(refs)["mon"] == (SUBTRACTING, 3, 3) and refs["mon"]["carried_over"]
    assert _numbers(refs)["tue"] == (ADD_MIXED, 1, 2)          # it was "day 2 of 2", with day 1 never taught
    assert pacing_week.lesson_before(options, refs)["title"].startswith("Subtracting fractions")


# ---------------------------------------------------------------------------
# What the planner and the sheets are told
# ---------------------------------------------------------------------------
def _refs(monday=NOV30):
    options = _options(deepcopy(UNITS), monday)
    return pacing_week.resolve_pacing(options, 1, [day for day in options["days"] if day["lesson_id"]])


def test_each_day_names_the_lessons_the_class_has_not_reached():
    days = pacing_week.pacing_model_days(_refs(), lambda text: text, drive_text=True)
    assert days["fri"]["comes_later"] == ["Add mixed numbers", "Subtract mixed numbers", "Borrowing from the · whole"]
    assert days["wed"]["comes_later"][0] == "Subtracting fractions · Unlike denominators"
    assert not any(word in str(days) for word in ("Spiral review games", "'Test'", "'Review'"))
    assert "comes_later" not in pacing_week.pacing_model_days(_refs(DEC14), lambda t: t, drive_text=True)["wed"]


def test_without_a_class_list_a_drive_lessons_words_stay_out():
    days = pacing_week.pacing_model_days(_refs(), lambda text: text, drive_text=False)
    assert not any("comes_later" in day for day in days.values())
    week = {"lessons": [{"title": "Give Ana extra help", "source": "google_drive", "textbook": None, "how": "finished", "results": ""}],
            "titles": ["Ribbon Remnants for Ana"]}
    hidden = pacing_week.last_week_words(week, lambda text: text.replace("Ana", "[S1]"), drive_text=False)
    assert hidden == {"lines": ["A lesson: finished."], "titles": ["Ribbon Remnants for [S1]"]}


def test_names_are_hidden_in_the_lessons_to_come():
    refs = _refs()
    refs["fri"]["comes_later"][0]["title"] = "Conference with Ana"
    days = pacing_week.pacing_model_days(refs, lambda text: text.replace("Ana", "[S1]"), drive_text=True)
    assert days["fri"]["comes_later"][0] == "Conference with [S1]"


def test_a_days_sheets_carry_what_is_still_to_come(monkeypatch):
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders
    from src.lms_agents.tools.pedagogy_director import _build_user_prompt
    refs = _refs()
    instruction = pacing_week.pacing_model_days(refs, lambda text: text, drive_text=True)
    day = pacing_week.bind_pacing_day({"day": "fri", "title": "Recipe Leftovers", "procedures": [], "work_orders": []},
                                      refs["fri"], instruction["fri"])
    assert day["comes_later"][0] == "Add mixed numbers" and "comes_later" not in day["pacing_lesson"]
    day = day_shape.settle_materials([day], ["worksheet", "quiz_test", "warm_up"], None)[0]
    orders = {item["template"]: item["work_order"] for item in _build_plan_work_orders(
        str(uuid4()), {"daily_plans": [day]}, str(uuid4()), str(uuid4()), "Mathematics", "5")}
    assert orders["worksheet"]["later_lessons"][0] == "Add mixed numbers" == orders["exit_ticket"]["later_lessons"][0]
    prompt = _build_user_prompt(orders["worksheet"], {"standards": []}, None, None)
    assert "NOT TAUGHT YET" in prompt and "Add mixed numbers" in prompt
    assert "NOT TAUGHT YET" not in _build_user_prompt({**orders["worksheet"], "later_lessons": []}, {"standards": []}, None, None)
    # A message that changes the day keeps it.
    again = pacing_week.bind_pacing_day(day, refs["fri"], instruction["fri"])
    assert again["comes_later"] == day["comes_later"]


def test_the_planners_words_about_last_week():
    week = {"lines": ["Subtracting fractions: not finished: the class gets another day on it. Exit ticket class average 61% on 19 papers."],
            "titles": ["Garden Beds", "Recipe Strips"]}
    text = pacing_week.last_week_section(week)
    assert "HOW LAST WEEK WENT" in text and "61%" in text and "Garden Beds; Recipe Strips" in text
    assert pacing_week.last_week_section(None) == "" == pacing_week.last_week_section({"lines": [], "titles": []})


def test_the_reminder_opens_the_week_it_is_about():
    import inspect

    from src.lms_agents.tools import lulia_watchers
    assert "/next-week?week=" in inspect.getsource(lulia_watchers._next_week_items)


# ---------------------------------------------------------------------------
# The API
# ---------------------------------------------------------------------------
WEEK, NEXT = "2026-11-30", "2026-12-07"


def _class_with_a_calendar(email):
    from psycopg2.extras import Json

    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register
    teacher = _register(email)
    class_id = _new_class(teacher)
    units = deepcopy(UNITS)
    ids = {}
    for unit in units:
        unit["id"] = str(uuid4())
        for lesson in unit["lessons"]:
            ids[lesson["id"]] = lesson["id"] = str(uuid4())
            lesson["archived"] = False
            lesson.setdefault("hmh_url", None)
    ids = dict(zip([lesson["id"] for unit in UNITS for lesson in unit["lessons"]],
                   [lesson["id"] for unit in units for lesson in unit["lessons"]]))
    _sql("INSERT INTO class_pacing_maps (class_id, revision, map_data) VALUES (%s, 1, %s)", class_id,
         Json({"program": "Calendar", "edition": "Google Drive", "units": units, "drive_source": {"id": "x", "version": "1"}}))
    return teacher, class_id, ids, _auth(teacher)


def _client(headers):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app
    return TestClient(app, headers=headers)


def _plan(teacher, class_id, week, days, status="complete"):
    from psycopg2.extras import Json

    from tests.test_print_for_class import _sql
    plan_id = str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date, status,
                                      plan_data, approved_at) VALUES (%s, %s, %s, 'week', %s, %s, %s, %s, NOW())""",
         plan_id, class_id, teacher["teacher_id"], Json([]), week, status, Json({"daily_plans": days}))
    return plan_id


def test_the_answers_are_kept_move_the_next_week_and_can_be_changed(monkeypatch):
    from src.lms_agents.tools import week_recap as recaps
    monkeypatch.setattr("src.lms_agents.routers.next_week.date", type("D", (date,), {"today": classmethod(lambda cls: date(2026, 12, 4))}))
    teacher, class_id, ids, headers = _class_with_a_calendar("week-recap")
    client = _client(headers)
    _plan(teacher, class_id, WEEK, [
        {"day": "thu", "date": "2026-12-03", "title": "Ribbon Remnants", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}},
        {"day": "fri", "date": "2026-12-04", "title": "Recipe Leftovers", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}}])

    def ask():
        return client.get("/api/v1/next-week/recap", params={"class_id": class_id, "week_start": NEXT}).json()["recap"]

    asked = ask()
    assert (asked["week_start"], asked["answered"], asked["dated"]) == (WEEK, False, True)
    subtracting = next(item for item in asked["lessons"] if item["lesson_id"] == ids[SUBTRACTING])
    assert subtracting["days"] == ["2026-12-03", "2026-12-04"] and subtracting["outcome"] == "done"
    # The calendar's earlier lessons were not in the week that was built.
    assert {item["lesson_id"] for item in asked["lessons"] if not item["in_week"]} == {ids[COMMON], ids[ADDING]}

    def put(outcomes, **extra):
        return client.put("/api/v1/next-week/recap", json={
            "class_id": class_id, "week_start": WEEK, "lessons": [{"lesson_id": ids[k], **v} for k, v in outcomes.items()], **extra})

    answers = {SUBTRACTING: {"outcome": "more", "days": 1}, COMMON: {"outcome": "done"}, ADDING: {"outcome": "done"}}
    tried = put(answers, dry_run=True).json()["recap"]
    assert tried["moves"][0]["to"] == ["2026-12-07"] and tried["answered"] is False
    assert ask()["answered"] is False                                   # looking is not answering

    def days():
        return [day["lesson_id"] for day in client.get(
            "/api/v1/next-week/focus", params={"class_id": class_id, "week_start": NEXT}).json()["pacing"]["days"]]

    assert days() == [ids[ADD_MIXED]] * 2 + [ids[SUB_MIXED]] * 2 + [ids[BORROWING]]
    assert put(answers).status_code == 200
    assert days() == [ids[SUBTRACTING]] + [ids[ADD_MIXED]] * 2 + [ids[SUB_MIXED]] * 2
    kept = ask()
    assert kept["answered"] is True and kept["moves"] == tried["moves"]
    assert client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": WEEK}).json()[
        "pacing"]["days"][0]["lesson_id"] == ids[COMMON]                # the week looked back on is not moved

    # Curriculum's progress follows, and answering again does not count a day twice.
    from src.lms_agents.tools.class_pacing import load_pacing

    def stored(key):
        return next(lesson for unit in load_pacing(class_id)["units"] for lesson in unit["lessons"] if lesson["id"] == ids[key])

    assert (stored(SUBTRACTING)["periods_taught"], stored(SUBTRACTING)["status"]) == (2, "pending")
    assert stored(SUBTRACTING)["planned_dates"] == ["2026-12-03", "2026-12-04"]      # the calendar's dates are kept
    assert put(answers).status_code == 200 and stored(SUBTRACTING)["periods_taught"] == 2
    assert put({SUBTRACTING: {"outcome": "done"}, COMMON: {"outcome": "done"}, ADDING: {"outcome": "done"}}).status_code == 200
    assert days() == [ids[ADD_MIXED]] * 2 + [ids[SUB_MIXED]] * 2 + [ids[BORROWING]]
    assert stored(SUBTRACTING)["status"] == "completed"

    told = recaps.for_planner(class_id, teacher["teacher_id"], date.fromisoformat(NEXT))
    assert told["titles"] == ["Ribbon Remnants", "Recipe Leftovers"]
    assert [line["how"] for line in told["lessons"]] == ["finished"] * 3


def test_nothing_is_asked_about_a_week_that_has_not_begun_or_held_nothing(monkeypatch):
    monkeypatch.setattr("src.lms_agents.routers.next_week.date", type("D", (date,), {"today": classmethod(lambda cls: date(2026, 12, 4))}))
    teacher, class_id, ids, headers = _class_with_a_calendar("week-recap-none")
    client = _client(headers)

    def ask(week):
        return client.get("/api/v1/next-week/recap", params={"class_id": class_id, "week_start": week})

    assert ask("2026-12-14").json()["recap"] is None            # the week before it starts on Dec 7, after today
    assert ask("2026-11-30").json()["recap"] is None            # nothing before the first lesson
    assert ask("2026-12-08").status_code == 400                 # not a Monday
    assert ask(NEXT).json()["recap"]["week_start"] == WEEK
    from tests.test_scan_batches import _auth, _register
    other = _client(_auth(_register("week-recap-other")))
    assert other.get("/api/v1/next-week/recap", params={"class_id": class_id, "week_start": NEXT}).status_code in (403, 404)
    assert other.put("/api/v1/next-week/recap", json={"class_id": class_id, "week_start": WEEK, "lessons": []}).status_code in (403, 404)
    stale = client.put("/api/v1/next-week/recap", json={
        "class_id": class_id, "week_start": WEEK, "lessons": [{"lesson_id": str(uuid4()), "outcome": "more"}]})
    assert stale.status_code == 409 and "Reload" in stale.json()["detail"]


def test_results_are_class_averages_of_approved_papers_only():
    from psycopg2.extras import Json

    from src.lms_agents.tools import week_recap as recaps
    from src.lms_agents.tools.class_pacing import _cursor
    from tests.test_print_for_class import _sql
    teacher, class_id, ids, headers = _class_with_a_calendar("week-recap-results")
    sheet = str(uuid4())
    _sql("""INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, status, assigned_date, work_order)
            VALUES (%s, %s, %s, 'Exit Ticket', 'exit_ticket', 'html', 'complete', '2026-12-04', %s)""",
         sheet, teacher["teacher_id"], class_id, Json({}))
    for earned, approved in ((2, True), (4, True), (0, False)):
        paper = str(uuid4())
        _sql("""INSERT INTO submissions (submission_id, assignment_id, student_id, status, class_id, approved_at)
                VALUES (%s, %s, %s, 'graded', %s, CASE WHEN %s THEN NOW() END)""", paper, sheet, str(uuid4()), class_id, approved)
        _sql("""INSERT INTO grades (grade_id, submission_id, question_number, points_earned, points_possible)
                VALUES (%s, %s, 1, %s, 4)""", str(uuid4()), paper, earned)
    with _cursor() as cur:
        rows = recaps.results(cur, teacher["teacher_id"], class_id, NOV30)
    assert rows == {"2026-12-04": [{"date": "2026-12-04", "label": "Exit ticket", "papers": 2, "waiting": 1, "average": 75}]}
