"""The rest of a class's year (Phase 164): units on school days to the last day of school, the review held to the
finish date, spare days and what to do when the year runs behind; lessons written one unit at a time."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import year_plan

FRIDAY = date(2026, 12, 4)
FINISH = date(2027, 4, 9)
LAST = date(2027, 5, 27)
OFF = {"2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28", "2026-12-29",
       "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26",
       "2027-03-29", "2027-03-30", "2027-03-31", "2027-04-01", "2027-04-02"}


def school_day(day: date) -> bool:
    return day.weekday() < 5 and day.isoformat() not in OFF


SCHOOL = year_plan.school_days(date(2026, 11, 30), LAST, school_day)


def _units(*days, after=()):
    return [{"key": f"u{i}", "name": f"Unit {i}", "days": d, "after_test": i in after} for i, d in enumerate(days)]


# ---------------------------------------------------------------------------
# Laying the year out, with no database
# ---------------------------------------------------------------------------
def test_units_follow_the_written_lessons_and_the_review_ends_on_the_finish_date():
    laid = year_plan.lay_out(SCHOOL, FINISH, 24, _units(20, 24), 5)
    assert laid["to_finish"] == 77 and len(SCHOOL) == 111
    first, second = laid["segments"]
    assert (SCHOOL[first["from"]], SCHOOL[first["to"]]) == (date(2027, 1, 15), date(2027, 2, 12))
    assert (SCHOOL[second["from"]], SCHOOL[second["to"]]) == (date(2027, 2, 16), date(2027, 3, 19))
    # The review is the last five school days before the finish date: after spring break.
    assert (SCHOOL[laid["review"]["from"]], SCHOOL[laid["review"]["to"]]) == (date(2027, 4, 5), FINISH)
    assert laid["spare"]["days"] == 4 and laid["over"] == 0
    assert (SCHOOL[laid["spare"]["from"]], SCHOOL[laid["spare"]["to"]]) == (date(2027, 3, 22), date(2027, 3, 25))
    assert laid["open"]["days"] == 34 and SCHOOL[laid["open"]["from"]] == date(2027, 4, 12)


def test_a_year_that_runs_long_is_behind_and_the_review_runs_past_the_finish():
    laid = year_plan.lay_out(SCHOOL, FINISH, 30, _units(20, 24), 5)
    assert laid["over"] == 2 and laid["spare"] is None
    assert SCHOOL[laid["review"]["to"]] == date(2027, 4, 13)


def test_units_after_the_test_follow_the_review_and_the_rest_is_open():
    laid = year_plan.lay_out(SCHOOL, FINISH, 24, _units(20, 24, 10, after={2}), 5)
    after = laid["segments"][-1]
    assert after["after_test"] and SCHOOL[after["from"]] == date(2027, 4, 12)
    assert laid["open"]["days"] == 24 and laid["over"] == 0


def test_fixes_are_offered_only_when_behind_and_never_shorten_a_unit_too_far():
    units = _units(20, 24)
    laid = year_plan.lay_out(SCHOOL, FINISH, 30, units, 5)
    found = year_plan.fixes(units, laid, 5, first_future=29)
    assert found == [{"kind": "unit", "key": "u1", "name": "Unit 1", "from": 24, "to": 22},
                     {"kind": "review", "from": 5, "to": 3}, {"kind": "late"}]
    assert year_plan.fixes(units, year_plan.lay_out(SCHOOL, FINISH, 24, units, 5), 5, 0) == []
    # A unit already begun is not offered, and a review too short to give the days is not either.
    short = _units(4)
    laid = year_plan.lay_out(SCHOOL, FINISH, 74, short, 2)
    assert laid["over"] == 3
    assert year_plan.fixes(short, laid, 2, first_future=80) == [{"kind": "late"}]


def test_a_plan_leaves_about_a_week_and_a_half_of_slack_in_a_term():
    assert (year_plan.slack(67), year_plan.slack(120), year_plan.slack(29), year_plan.slack(30)) == (62, 110, 29, 27)


# ---------------------------------------------------------------------------
# The model's units, held to the class's standards
# ---------------------------------------------------------------------------
GROUPS = [
    {"name": "Cycles and Patterns in the Solar System", "codes": ["5.ESS.1", "5.ESS.2", "5.ESS.3"]},
    {"name": "Light, Sound and Motion", "codes": ["5.PS.1", "5.PS.2"]},
]


def test_every_standard_is_planned_once_and_a_left_out_one_joins_its_topic():
    raw = [{"name": '  "The Solar  System" ', "standards": ["5.ess.1", "5.ESS.2", "9.ZZ.1"], "days": 24},
           {"name": "Forces and Motion", "standards": ["5.PS.1", "5.ESS.1"], "days": True},
           {"name": "Nothing", "standards": ["8.XX.1"], "days": 9}, "not a unit"]
    units = year_plan.settle_units(raw, GROUPS, target=100)
    assert [(u["name"], u["codes"], u["days"]) for u in units] == [
        ("The Solar System", ["5.ESS.1", "5.ESS.2", "5.ESS.3"], 24),
        ("Forces and Motion", ["5.PS.1", "5.PS.2"], 4)]


def test_units_are_cut_to_the_days_there_are_and_none_below_three():
    raw = [{"name": "A", "standards": ["5.ESS.1", "5.ESS.2", "5.ESS.3"], "days": 60},
           {"name": "B", "standards": ["5.PS.1", "5.PS.2"], "days": 40}]
    units = year_plan.settle_units(raw, GROUPS, target=50)
    assert sum(u["days"] for u in units) == 50 and units[0]["days"] > units[1]["days"]
    tiny = year_plan.settle_units(raw, GROUPS, target=4)
    assert [u["days"] for u in tiny] == [60, 40]            # cannot fit: kept, and the year says it is behind


def test_the_teachers_own_units_keep_their_names_and_order():
    raw = [{"name": "light, sound and motion", "days": 12}, {"name": "Something else", "days": 45}]
    units = year_plan.settle_units(raw, GROUPS, target=200, fixed=True)
    assert [(u["name"], u["days"]) for u in units] == [
        ("Cycles and Patterns in the Solar System", 45), ("Light, Sound and Motion", 12)]


def test_a_units_lessons_take_its_days_on_the_teaching_lessons():
    lessons = [{"title": "Forces", "days": 2, "kind": "lesson"}, {"title": "Speed", "days": 3, "kind": "lesson"},
               {"title": "Review", "days": 2, "kind": "lesson"}, {"title": "Unit quiz", "days": 1, "kind": "assessment"}]
    longer = year_plan.fit_lessons(lessons, 11)
    assert [l["days"] for l in longer] == [4, 4, 2, 1]
    shorter = year_plan.fit_lessons(lessons, 5)
    assert [l["days"] for l in shorter] == [1, 1, 2, 1]
    assert lessons[0]["days"] == 2                          # the lessons given are not changed


def test_a_units_lessons_are_told_what_only_a_later_grade_teaches(monkeypatch):
    from src.lms_agents.tools import grade_line
    seen = {}

    def line(**kwargs):
        seen.update(kwargs)
        return {"grade": "5", "own": ["Day and night"], "later": [{"grade": "6", "items": ["Seasons come from Earth's tilt"]}],
                "borrowed": []}

    monkeypatch.setattr(grade_line, "safe_build", line)
    info = {"grade_level": "5", "subject": "Science", "state_code": "OH"}
    note = year_plan.lessons_note(info, ["5.ESS.3"])
    assert note.startswith(year_plan.LESSONS_NOTE)
    assert note.endswith("Plan no lesson on what only a later grade teaches:\n- Only in grade 6: Seasons come from Earth's tilt")
    assert seen["standards"] == [{"code": "5.ESS.3", "grade_level": "5"}] and seen["state"] == "OH"
    monkeypatch.setattr(grade_line, "safe_build", lambda **kwargs: None)
    assert year_plan.lessons_note(info, ["5.ESS.3"]) == year_plan.LESSONS_NOTE


def test_why_the_year_moved_lists_the_check_ins_newest_first():
    recaps = [{"week_start": date(2026, 12, 7), "move_later": True, "answers": [
                  {"title": "Comparing the planets", "outcome": "more", "days": 1},
                  {"title": "Moons", "outcome": "done"}]},
              {"week_start": date(2027, 1, 4), "move_later": True, "answers": [
                  {"title": "Day and night", "outcome": "more", "days": 2},
                  {"title": "A year around the sun", "outcome": "not_taught", "planned": ["2027-01-07", "2027-01-08"]}]},
              {"week_start": date(2026, 11, 2), "answers": [{"title": "Old", "outcome": "more"}]}]
    lengths = [{"title": "Shadows", "change": -1}]
    items = year_plan.moved_items(recaps, lengths, since=date(2026, 11, 30))
    assert [(i["date"], i["text"], i["days"]) for i in items] == [
        ("2027-01-08", "Day and night needed 2 more days", 2),
        ("2027-01-08", "A year around the sun wasn't reached that week, so it moved later", 2),
        ("2026-12-11", "Comparing the planets needed another day", 1),
        (None, "You gave Shadows 1 fewer day", -1)]


# ---------------------------------------------------------------------------
# The year of a real class
# ---------------------------------------------------------------------------
class _Model:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.replies.pop(0))], usage=None,
                               model=kwargs.get("model"))


UNITS_REPLY = json.dumps({"units": [
    {"name": "The Solar System", "standards": ["5.ESS.1", "5.ESS.2", "5.ESS.3"], "days": 22},
    {"name": "Forces and Motion", "standards": ["5.PS.1"], "days": 18},
    {"name": "Light and Sound", "standards": ["5.PS.2"], "days": 20}]})


def _lessons_reply(*titles_days):
    return json.dumps({"lessons": [{"title": t, "days": d, "standards": [], "kind": "assessment" if t == "Unit quiz" else "lesson"}
                                   for t, d in titles_days]})


SUN_LESSONS = _lessons_reply(("The sun and its planets", 3), ("Comparing the planets", 2), ("Moons and comets", 2),
                             ("The sun is a star", 2), ("Day and night", 3), ("Review", 2), ("Unit quiz", 1))
FORCE_LESSONS = _lessons_reply(("Pushes and pulls", 2), ("Speed", 3), ("Finding speed", 2), ("Mass and motion", 3),
                               ("More force", 2), ("Review", 2), ("Unit quiz", 1))


@pytest.fixture
def science(monkeypatch):
    from tests.test_scan_batches import _auth, _new_class, _register
    from tests.test_print_for_class import _sql
    teacher = _register("year-plan")
    class_id = _new_class(teacher)
    for day in sorted(OFF):
        _sql("INSERT INTO school_calendar (teacher_id, date, day_type, label, school_year) VALUES (%s, %s, 'holiday', 'Break', '2026-2027')",
             teacher["teacher_id"], day)
    monkeypatch.setattr(year_plan, "_groups", lambda class_id, info, source, skip: [
        {"name": g["name"], "codes": [c for c in g["codes"] if c not in skip],
         "standards": [{"code": c, "description": f"About {c}."} for c in g["codes"] if c not in skip]}
        for g in GROUPS if any(c not in skip for c in g["codes"])])
    monkeypatch.setattr("src.lms_agents.routers.year_plan.date", type("D", (date,), {"today": classmethod(lambda cls: FRIDAY)}))
    return teacher, class_id, _auth(teacher)


def _client(headers):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app
    return TestClient(app, headers=headers)


def _plan(teacher, class_id):
    model = _Model(UNITS_REPLY, SUN_LESSONS)
    out = year_plan.plan_year(class_id, teacher["teacher_id"], "state", FINISH, LAST, 5, FRIDAY, client=model)
    return out, model


def test_planning_the_year_writes_the_first_units_lessons_and_dates_the_rest(science):
    teacher, class_id, headers = science
    client = _client(headers)
    before = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    assert before["planned"] is False and before["kind"] == "none" and before["can_plan"] is True
    assert [s["id"] for s in before["setup"]["sources"]] == ["state"]

    year, model = _plan(teacher, class_id)
    # Planned on a Friday with nothing built this week: the year starts on Monday, with about a week and a half of slack.
    assert len(model.calls) == 2 and "DAYS AVAILABLE: 62" in model.calls[0]["messages"][0]["content"]
    assert "SCHOOL DAYS TO PLAN: 22" in model.calls[1]["messages"][0]["content"]
    assert year["planned"] and year["kind"] == "lulia"
    names = [(u["name"], u["written"], u["days"], u["from"], u["to"]) for u in year["units"]]
    # The first unit's lessons fill its 22 days; the others follow on school days.
    assert names == [("The Solar System", True, 22, "2026-12-07", "2027-01-20"),
                     ("Forces and Motion", False, 18, "2027-01-21", "2027-02-16"),
                     ("Light and Sound", False, 20, "2027-02-17", "2027-03-16")]
    sun = year["units"][0]
    assert [l["total"] for l in sun["lessons"]] == [4, 4, 4, 4, 3, 2, 1]
    assert [l["state"] for l in sun["lessons"][:2]] == ["ahead", "ahead"] and sun["state"] == "ahead"
    assert year["units"][1]["can_write"] is True and year["units"][2]["can_write"] is False
    assert year["review"] == {"from": "2027-04-05", "to": "2027-04-09", "days": 5, "late": False}
    assert year["fit"] == {"from": "2026-12-07", "to_finish": 72, "planned": 65, "spare": 7, "over": 0, "late_ok": False}
    assert year["open"]["days"] == 34 and year["fixes"] == []
    cells = {c["date"]: c for c in year["cells"]}
    assert cells["2026-12-04"]["today"] and cells["2026-12-04"]["kind"] == "empty"
    assert cells["2026-12-07"]["unit"] == sun["id"]
    assert cells["2026-12-25"]["kind"] == "off" and cells["2027-03-23"]["kind"] == "spare"
    assert cells["2027-04-09"]["kind"] == "review" and cells["2027-04-12"]["kind"] == "open"
    assert cells["2027-01-25"]["unit"] == year["units"][1]["key"]


def test_a_week_being_planned_starts_the_year_this_monday(science):
    from tests.test_week_recap import _plan as _week
    teacher, class_id, headers = science
    _week(teacher, class_id, "2026-11-30", [], status="suggested")
    year, _ = _plan(teacher, class_id)
    assert (year["units"][0]["from"], year["fit"]["from"]) == ("2026-11-30", "2026-11-30")
    assert [l["state"] for l in year["units"][0]["lessons"][:2]] == ["past", "now"]


def test_lessons_are_written_one_unit_at_a_time_in_the_years_order(science):
    teacher, class_id, headers = science
    year, _ = _plan(teacher, class_id)
    force, light = year["units"][1]["key"], year["units"][2]["key"]
    with pytest.raises(year_plan.YearPlanProblem, match="Forces and Motion comes first"):
        year_plan.write_unit(class_id, teacher["teacher_id"], light, FRIDAY, client=_Model())
    year = year_plan.write_unit(class_id, teacher["teacher_id"], force, FRIDAY, client=_Model(FORCE_LESSONS))
    units = year["units"]
    assert [(u["name"], u["written"]) for u in units] == [
        ("The Solar System", True), ("Forces and Motion", True), ("Light and Sound", False)]
    assert units[1]["days"] == 18 and (units[1]["from"], units[1]["to"]) == ("2027-01-21", "2027-02-16")
    assert units[1]["planned_days"] == 18 and units[2]["can_write"] is True
    from src.lms_agents.tools.class_pacing import load_pacing
    plan = load_pacing(class_id)
    assert [u["name"] for u in plan["units"]] == ["The Solar System", "Forces and Motion"]
    assert plan["lulia_source"] == {"made": True}


def test_the_units_not_written_change_by_hand_and_undo_brings_one_back(science):
    teacher, class_id, headers = science
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    force, light = year["units"][1]["key"], year["units"][2]["key"]
    r = client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [
        {"key": light, "days": 27}, {"key": force, "days": 20}]})
    assert r.status_code == 200, r.text
    moved = r.json()
    assert [(u["name"], u["days"]) for u in moved["units"][1:]] == [("Light and Sound", 27), ("Forces and Motion", 20)]
    assert moved["fit"]["over"] == 2 and moved["review"]["late"] is True
    assert moved["fixes"][0] == {"kind": "unit", "key": light, "name": "Light and Sound", "from": 27, "to": 25}
    # Taken out, then put back with the list as it was.
    gone = client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [{"key": light, "days": 27}]}).json()
    assert [u["name"] for u in gone["units"]] == ["The Solar System", "Light and Sound"]
    back = client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [
        {"key": force, "days": 18}, {"key": light, "days": 20}]}).json()
    assert [u["name"] for u in back["units"]] == ["The Solar System", "Forces and Motion", "Light and Sound"]
    assert client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [
        {"key": "made-up", "days": 5}]}).status_code == 409
    # Letting it run past the finish date is the teacher's to say.
    client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [
        {"key": force, "days": 25}, {"key": light, "days": 22}]})
    late = client.put("/api/v1/year-plan/settings", json={"class_id": class_id, "finish": FINISH.isoformat(),
                                                          "last_day": LAST.isoformat(), "review_days": 5, "late_ok": True})
    assert late.status_code == 200 and late.json()["fit"]["over"] == 2 and late.json()["fixes"] == []


def test_next_week_names_the_unit_whose_lessons_come_first(science):
    teacher, class_id, headers = science
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    inside = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2026-12-07"}).json()
    assert "year_due" not in inside
    # The check-ins have marked all but the review and the quiz taught: Next Week's days run past them.
    from src.lms_agents.tools import class_pacing
    plan = class_pacing.load_pacing(class_id)
    for lesson in plan["units"][0]["lessons"][:-2]:
        plan = class_pacing.save_progress(class_id, teacher["teacher_id"], lesson["id"], {
            "revision": plan["revision"], "periods_taught": lesson["periods"], "status": "completed"})
    past = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2027-01-11"}).json()
    assert past["year_due"] == {"key": year["units"][1]["key"], "name": "Forces and Motion", "days": 18}


def test_a_class_with_its_own_calendar_shows_it_and_plans_nothing(monkeypatch):
    from tests.test_week_recap import _class_with_a_calendar
    teacher, class_id, ids, headers = _class_with_a_calendar("year-plan-calendar")
    monkeypatch.setattr("src.lms_agents.routers.year_plan.date", type("D", (date,), {"today": classmethod(lambda cls: FRIDAY)}))
    client = _client(headers)
    r = client.put("/api/v1/year-plan/settings", json={"class_id": class_id, "finish": FINISH.isoformat(),
                                                       "last_day": LAST.isoformat(), "review_days": 5})
    assert r.status_code == 200, r.text
    year = r.json()
    assert year["kind"] == "calendar" and year["can_plan"] is False
    assert year["units"] and all(u["written"] for u in year["units"])
    assert year["open"] is not None              # where the calendar ends, the rest of the year is open
    with pytest.raises(year_plan.YearPlanProblem, match="own calendar"):
        year_plan.plan_year(class_id, teacher["teacher_id"], "state", FINISH, LAST, 5, FRIDAY, client=_Model())


def test_dates_are_checked_and_another_teacher_sees_nothing(science):
    teacher, class_id, headers = science
    client = _client(headers)
    bad = client.put("/api/v1/year-plan/settings", json={"class_id": class_id, "finish": "2027-06-01",
                                                         "last_day": "2027-05-27"})
    assert bad.status_code == 400 and "on or after the finish date" in bad.json()["detail"]
    from tests.test_scan_batches import _auth, _register
    other = _client(_auth(_register("year-plan-other")))
    assert other.get("/api/v1/year-plan", params={"class_id": class_id}).status_code == 403
    assert other.put("/api/v1/year-plan/settings", json={"class_id": class_id, "finish": FINISH.isoformat(),
                                                         "last_day": LAST.isoformat()}).status_code == 403
