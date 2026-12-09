"""The rest of a class's year (Phase 164): units on school days to the last day of school, the review held to the
finish date, spare days and what to do when the year runs behind; lessons written one unit at a time. A unit the class
was taught before the year was planned is marked Already taught (Phase 166), and a unit still to come can be taught now,
ahead of written units nobody has started (Phase 168)."""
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


def test_a_week_being_planned_starts_the_year_this_week_but_not_on_its_past_days(science):
    from tests.test_week_recap import _plan as _week
    teacher, class_id, headers = science
    _week(teacher, class_id, "2026-11-30", [], status="suggested")
    year, _ = _plan(teacher, class_id)
    # Nobody taught the plan's first lesson on the days before today, so it starts today, where Next Week would put it
    # (Phase 168): it was shown as past, and the year said the class was on lesson 2.
    assert (year["units"][0]["from"], year["fit"]["from"]) == ("2026-12-04", "2026-12-04")
    assert [l["state"] for l in year["units"][0]["lessons"][:2]] == ["now", "ahead"]
    cells = {c["date"]: c for c in year["cells"]}
    assert cells["2026-12-01"]["kind"] == "empty" and cells["2026-12-04"]["unit"] == year["units"][0]["id"]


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


# ---------------------------------------------------------------------------
# The teacher's own units (Phase 165)
# ---------------------------------------------------------------------------
def test_a_teachers_unit_goes_where_they_put_it_and_takes_its_standards():
    units = [{"key": "w", "name": "Written", "written": True}, {"key": "a", "name": "A", "codes": ["5.PS.1"], "days": 18},
             {"key": "b", "name": "B", "codes": ["5.PS.2", "5.ESS.1"], "days": 20},
             {"key": "t", "name": "T", "codes": [], "days": 5, "after_test": True}]
    mine = {"key": "m", "name": "Mine", "codes": ["5.PS.1", "5.ess.1"], "days": 4, "calendar_id": "c"}
    assert [u["key"] for u in year_plan.place_unit(units, dict(mine), "next")] == ["w", "m", "a", "b", "t"]
    assert [u["key"] for u in year_plan.place_unit(units, dict(mine), "after:a")] == ["w", "a", "m", "b", "t"]
    last = year_plan.place_unit(units, dict(mine), None)
    assert [u["key"] for u in last] == ["w", "a", "b", "t", "m"] and last[-1]["after_test"] is False
    assert year_plan.place_of(last, last[-1]) == "after:b"
    after = year_plan.place_unit(units, dict(mine), "after_test")
    assert after[-1]["after_test"] is True and year_plan.place_of(after, after[-1]) == "after_test"
    placed = year_plan.place_unit(units, dict(mine), "after:a")
    year_plan.take_codes(placed, placed[2])
    # Each standard is planned once: A had only 5.PS.1, so it is set aside; B keeps half its days for 5.PS.2.
    assert placed[1]["removed"] is True and (placed[3]["codes"], placed[3]["days"]) == (["5.PS.2"], 10)


def test_a_teachers_lessons_are_held_to_plain_words_and_days():
    lessons = year_plan.clean_lessons([{"title": "  The Earth-Sun-Moon\n System ", "days": 3}, {"title": "  "},
                                       {"title": "Seasons", "days": 40}, {"title": "Tides", "days": True}, "no"], ["8.ESS.1"])
    assert lessons == [{"title": "The Earth-Sun-Moon System", "days": 3, "standards": ["8.ESS.1"]},
                       {"title": "Seasons", "days": 10, "standards": ["8.ESS.1"]},
                       {"title": "Tides", "days": 2, "standards": ["8.ESS.1"]}]
    plan = {"units": [{"lessons": [{"periods": 3}, {"periods": 2}, {"periods": 3}, {"periods": 1, "title": "Unit quiz"},
                                   {"periods": 4, "archived": True}]}]}
    assert year_plan.typical_lesson_days(plan) == 3 and year_plan.typical_lesson_days({"units": []}) == 2


@pytest.fixture
def own(science, monkeypatch):
    every = [{"code": c} for g in GROUPS for c in g["codes"]]
    monkeypatch.setattr("src.lms_agents.tools.custom_units.unit_catalog", lambda class_id: {"standards": every, "state_units": []})
    # The class's list: grade 5's codes are its own, another grade's only something a lesson reviews.
    monkeypatch.setattr("src.lms_agents.tools.class_pacing._standards", lambda cur, info, codes, *, target: {
        c: {"code": c, "description": f"About {c}.", "grade_level": c.split(".")[0]} for c in codes
        if c[:2] in ("5.", "8.") and (not target or c.startswith("5."))})
    return science


PATTERNS = {"name": "Patterns in the Solar System", "summary": "Earth, sun and moon",
            "lessons": [{"title": "The Earth-Sun-Moon System", "days": 3}, {"title": "Seasons", "days": 2}]}


def test_a_unit_with_lessons_joins_the_year_and_its_plan_when_its_turn_comes(own):
    teacher, class_id, headers = own
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    force, light = year["units"][1]["key"], year["units"][2]["key"]
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id}).json()
    assert options["can_take_lessons"] and options["planned"] and options["lesson_days"] == 4
    assert [p["label"] for p in options["places"]] == ["Now, before The Solar System", "Next, after The Solar System",
                                                       "After Forces and Motion", "After Light and Sound", "After the test"]
    assert options["default_place"] == f"after:{light}"

    r = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS, "place": f"after:{force}"})
    assert r.status_code == 200, r.text
    added = r.json()
    assert added["in_plan"] and added["said"] == ("Patterns in the Solar System is in the year, after Forces and Motion. "
                                                  "Its lessons join your plan when its turn comes.")
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    assert [(u["name"], u["written"], u["days"]) for u in year["units"]] == [
        ("The Solar System", True, 22), ("Forces and Motion", False, 18), ("Patterns in the Solar System", False, 5),
        ("Light and Sound", False, 20)]
    patterns = year["units"][2]
    assert patterns["mine"] and patterns["calendar_id"] == added["calendar_id"] and patterns["can_write"] is False
    assert [(l["title"], l["from"], l["to"]) for l in patterns["lessons"]] == [
        ("The Earth-Sun-Moon System", "2027-02-17", "2027-02-19"), ("Seasons", "2027-02-22", "2027-02-23")]
    # The unit is on Curriculum too, and the Lessons and units list shows what is still to come.
    gaps = client.get(f"/api/v1/classes/{class_id}/intelligence/curriculum/gaps").json()
    assert "Patterns in the Solar System" in [u["unit_name"] for u in gaps["units"]]
    coming = client.get("/api/v1/year-plan/coming", params={"class_id": class_id}).json()
    assert [u["name"] for u in coming["units"]] == ["Forces and Motion", "Patterns in the Solar System", "Light and Sound"]

    # Forces and Motion's lessons are written, and the teacher's lessons follow it into the plan with no model call.
    year = year_plan.write_unit(class_id, teacher["teacher_id"], force, FRIDAY, client=_Model(FORCE_LESSONS))
    assert [(u["name"], u["written"]) for u in year["units"]] == [
        ("The Solar System", True), ("Forces and Motion", True), ("Patterns in the Solar System", True), ("Light and Sound", False)]
    from src.lms_agents.tools.class_pacing import load_pacing
    plan = load_pacing(class_id)
    assert [u["name"] for u in plan["units"]] == ["The Solar System", "Forces and Motion", "Patterns in the Solar System"]
    assert [(l["title"], l["periods"]) for l in plan["units"][2]["lessons"]] == [("The Earth-Sun-Moon System", 3), ("Seasons", 2)]
    edit = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id, "calendar_id": added["calendar_id"]}).json()
    assert edit["unit"]["written"] is True and edit["unit"]["place"] is None

    # Planning the units again keeps a unit of the teacher's still to come, after Lulia's.
    client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, "name": "Tides", "lessons": [{"title": "Tides", "days": 2}]})
    again = year_plan.plan_year(class_id, teacher["teacher_id"], "state", FINISH, LAST, 5, FRIDAY,
                                client=_Model(json.dumps({"units": [{"name": "Light and Sound", "standards": ["5.PS.2"], "days": 20}]})))
    names = [(u["name"], u["written"]) for u in again["units"]]
    assert ("Light and Sound", False) in names and names[-1] == ("Tides", False)


def test_a_unit_put_next_joins_the_plan_at_once_and_takes_lulias_unit_with_its_standard(own):
    teacher, class_id, headers = own
    _plan(teacher, class_id)
    client = _client(headers)
    r = client.post("/api/v1/year-plan/own-units", json={
        "class_id": class_id, "name": "Pushes and Pulls", "standards": ["5.PS.1"], "place": "next",
        "lessons": [{"title": "Pushes and pulls", "days": 3}, {"title": "Speed", "days": 3}]})
    assert r.status_code == 200, r.text
    assert r.json()["said"] == "Pushes and Pulls and its 2 lessons are in your plan."
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    # Forces and Motion had only 5.PS.1, so it is set aside; the teacher's unit is written straight after the first.
    assert [(u["name"], u["written"]) for u in year["units"]] == [
        ("The Solar System", True), ("Pushes and Pulls", True), ("Light and Sound", False)]
    lessons = year["units"][1]["lessons"]
    assert [l["standards"] for l in lessons] == [["5.PS.1"], ["5.PS.1"]] and lessons[0]["from"] == "2027-01-21"

    # A lesson the teacher ticks is taught, and the lessons after it move up.
    from src.lms_agents.tools import class_pacing
    plan = class_pacing.load_pacing(class_id)
    first = plan["units"][0]["lessons"][0]
    class_pacing.save_progress(class_id, teacher["teacher_id"], first["id"],
                               {"revision": plan["revision"], "periods_taught": 0, "status": "completed"})
    ticked = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    sun = ticked["units"][0]["lessons"]
    assert (sun[0]["state"], sun[0]["checked"]) == ("taught", True) and sun[1]["from"] == "2026-12-07"


def test_an_hmh_unit_from_another_grade_comes_with_its_lessons(own, monkeypatch):
    teacher, class_id, headers = own
    _plan(teacher, class_id)
    shelf = {"class_grade": "5", "units": [{
        "key": "Into Science|Earth|Unit 2|Patterns in the Solar System", "program": "Into Science", "group": "Earth",
        "label": "Unit 2", "name": "Patterns in the Solar System", "number": 2, "lessons": [
            {"key": "hmh-1", "label": "Lesson 1", "title": "The Earth-Sun-Moon System",
             "standards": [{"code": "8.ESS.1", "grade": "8"}], "grades": ["8"], "place": "other"},
            {"key": "hmh-2", "label": "Lesson 2", "title": "Seasons",
             "standards": [{"code": "8.ESS.1", "grade": "8"}, {"code": "8.ESS.2", "grade": "8"}], "grades": ["8"], "place": "other"}]}]}
    monkeypatch.setattr("src.lms_agents.tools.textbook_shelf.shelf", lambda class_id, teacher_id, **kw: shelf)
    client = _client(headers)
    body = {"class_id": class_id, "unit_key": shelf["units"][0]["key"], "lesson_days": 3, "place": "next"}
    r = client.post("/api/v1/year-plan/hmh-units", json=body)
    assert r.status_code == 200, r.text
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    unit = year["units"][1]
    assert (unit["name"], unit["written"], unit["mine"], unit["days"]) == ("Patterns in the Solar System", True, True, 6)
    # Another grade's codes reach a lesson from its HMH match when the plan is read, as on a calendar the teacher matched.
    assert [l["title"] for l in unit["lessons"]] == ["Lesson 1: The Earth-Sun-Moon System", "Lesson 2: Seasons"]
    from src.lms_agents.tools import textbook_match
    from src.lms_agents.tools.class_pacing import _cursor
    with _cursor() as cur:
        links = textbook_match.links_for(cur, class_id)
    kept = {key: link for key, link in links.items() if link["source"] == "teacher"}
    assert sorted(k for link in kept.values() for k in link["keys"]) == ["hmh-1", "hmh-2"]
    gaps = client.get(f"/api/v1/classes/{class_id}/intelligence/curriculum/gaps").json()
    assert any(u["unit_name"] == "Patterns in the Solar System" and u["standards_total"] == 2 for u in gaps["units"])
    again = client.post("/api/v1/year-plan/hmh-units", json=body)
    assert again.status_code == 409 and "in your plan already" in again.json()["detail"]
    missing = client.post("/api/v1/year-plan/hmh-units", json={**body, "unit_key": "Into Science|Nothing"})
    assert missing.status_code == 404


def test_with_no_year_a_units_lessons_start_the_classs_plan(own):
    teacher, class_id, headers = own
    client = _client(headers)
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id}).json()
    assert options["can_take_lessons"] and options["places"] == [] and not options["planned"]
    r = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS})
    assert r.status_code == 200 and r.json()["in_plan"] is True, r.text
    from src.lms_agents.tools.class_pacing import load_pacing
    plan = load_pacing(class_id)
    assert plan["lulia_source"] == {"made": True} and [u["name"] for u in plan["units"]] == ["Patterns in the Solar System"]
    # A unit with no lessons is the unit on Curriculum alone, as before.
    plain = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, "name": "Rocks", "standards": ["5.ESS.2"]})
    assert plain.status_code == 200 and plain.json()["in_plan"] is False
    assert [u["name"] for u in load_pacing(class_id)["units"]] == ["Patterns in the Solar System"]


def test_a_unit_waiting_in_the_year_changes_and_leaves_with_its_unit(own):
    teacher, class_id, headers = own
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    light = year["units"][2]["key"]
    added = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS}).json()
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id, "calendar_id": added["calendar_id"]}).json()
    assert options["unit"]["place"] == f"after:{light}" and len(options["unit"]["lessons"]) == 2
    assert [p["id"] for p in options["places"]][-2:] == [f"after:{light}", "after_test"]
    changed = client.put(f"/api/v1/year-plan/own-units/{added['calendar_id']}", json={
        "class_id": class_id, "name": "Sun, Earth and Moon", "place": "after_test",
        "lessons": [{"title": "Day and night", "days": 2}, {"title": "Seasons", "days": 2}, {"title": "Moon phases", "days": 3}]})
    assert changed.status_code == 200, changed.text
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    mine = year["units"][-1]
    assert (mine["name"], mine["after_test"], mine["days"], len(mine["lessons"])) == ("Sun, Earth and Moon", True, 7, 3)
    gone = client.delete(f"/api/v1/classes/{class_id}/intelligence/curriculum/own-units/{added['calendar_id']}")
    assert gone.status_code == 200
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    assert "Sun, Earth and Moon" not in [u["name"] for u in year["units"]]


def test_a_unit_made_before_takes_its_lessons_through_edit(own):
    teacher, class_id, headers = own
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    # A unit saved the old way, its lessons typed into What's in it?, is on Curriculum but not in the year.
    old = client.post(f"/api/v1/classes/{class_id}/intelligence/curriculum/own-units", json={"units": [{
        "name": "Patterns in the Solar System", "summary": "Lesson 1 The Earth-Sun-Moon System Lesson 2 Seasons", "standards": []}]})
    calendar_id = old.json()["units"][0]["calendar_id"]
    assert "Patterns in the Solar System" not in [u["name"] for u in client.get("/api/v1/year-plan", params={"class_id": class_id}).json()["units"]]
    edit = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id, "calendar_id": calendar_id}).json()
    assert edit["unit"] is None and edit["can_take_lessons"]
    r = client.put(f"/api/v1/year-plan/own-units/{calendar_id}", json={"class_id": class_id, **PATTERNS, "place": "after_test"})
    assert r.status_code == 200 and r.json()["calendar_id"] == calendar_id, r.text
    after = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()["units"][-1]
    assert (after["name"], after["after_test"], after["calendar_id"], len(after["lessons"])) == (
        "Patterns in the Solar System", True, calendar_id, 2)


# ---------------------------------------------------------------------------
# Already taught (Phase 166)
# ---------------------------------------------------------------------------
def test_a_unit_is_taught_by_the_button_or_by_every_one_of_its_marks():
    lulia = {"key": "a", "codes": ["6.ESS.1", "6.ESS.2"]}
    assert not year_plan.is_taught(lulia, {"6.ESS.1"}) and year_plan.is_taught(lulia, {"6.ess.1", "6.ESS.2 "})
    assert year_plan.is_taught({**lulia, "taught": True}) and not year_plan.is_taught({**lulia, "taught": True, "removed": True})
    # A unit of the teacher's own and a review may hold standards taught on purpose: only the button makes them taught.
    assert not year_plan.is_taught({**lulia, "calendar_id": "c"}, {"6.ESS.1", "6.ESS.2"})
    assert not year_plan.is_taught({**lulia, "review_of": "x"}, {"6.ESS.1", "6.ESS.2"})
    assert not year_plan.is_taught({"key": "b", "codes": []}, set())
    units = [{"key": "a", "codes": ["X.1"], "days": 5}, {"key": "b", "codes": ["X.2"], "days": 5, "taught": True},
             {"key": "c", "codes": ["X.3"], "days": 5, "after_test": True}]
    assert [u["key"] for u in year_plan.waiting_units(units)] == ["a", "c"]
    assert [u["key"] for u in year_plan.waiting_units(units, {"X.1"})] == ["c"]


@pytest.fixture
def marks(science, monkeypatch):
    # The made-up codes are the class's own, so a tap can mark them taught.
    monkeypatch.setattr("src.lms_agents.tools.class_standards._known", lambda cur, class_id, info, code: True)
    return science


def _taught(class_id):
    from tests.test_print_for_class import _sql
    return {row[0] for row in _sql("SELECT standard_code FROM class_standards_taught WHERE class_id = %s::uuid", class_id)}


def test_a_unit_already_taught_leaves_the_year_with_its_standards_marked_and_a_review_later(marks):
    teacher, class_id, headers = marks
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    force, light = year["units"][1]["key"], year["units"][2]["key"]
    r = client.put(f"/api/v1/year-plan/units/{force}/taught", json={
        "class_id": class_id, "review_days": 3, "review_place": f"after:{light}"})
    assert r.status_code == 200, r.text
    year = r.json()
    # Light and Sound takes Forces and Motion's days, and the review waits after it.
    assert [(u["name"], u["written"], u["days"], u["from"], u["to"]) for u in year["units"]] == [
        ("The Solar System", True, 22, "2026-12-07", "2027-01-20"),
        ("Light and Sound", False, 20, "2027-01-21", "2027-02-18"),
        ("Review: Forces and Motion", False, 3, "2027-02-19", "2027-02-23")]
    review = year["units"][2]
    assert year["units"][1]["can_write"] is True and review["can_write"] is False
    assert (review["review_of"], review["codes"]) == ("Forces and Motion", ["5.PS.1"])
    assert year["taught_units"] == [{"key": force, "name": "Forces and Motion", "codes": ["5.PS.1"], "by_marks": False,
                                     "review": "Review: Forces and Motion"}]
    assert "5.PS.1" in _taught(class_id)
    # Lessons and units says the same, Next Week's next unit is Light and Sound, and the taught one is not written.
    coming = client.get("/api/v1/year-plan/coming", params={"class_id": class_id}).json()
    assert [u["name"] for u in coming["units"]] == ["Light and Sound", "Review: Forces and Motion"]
    assert [t["name"] for t in coming["taught"]] == ["Forces and Motion"]
    assert year_plan.due(class_id, teacher["teacher_id"], None)["name"] == "Light and Sound"
    with pytest.raises(year_plan.YearPlanProblem, match="marked taught"):
        year_plan.write_unit(class_id, teacher["teacher_id"], force, FRIDAY, client=_Model())
    assert client.put(f"/api/v1/year-plan/units/{force}/taught", json={"class_id": class_id}).status_code == 409
    assert client.put(f"/api/v1/year-plan/units/{review['key']}/taught", json={"class_id": class_id}).status_code == 400
    # A review may be short, and moving the units leaves the taught one taught.
    moved = client.put("/api/v1/year-plan/units", json={"class_id": class_id, "units": [
        {"key": review["key"], "days": 2}, {"key": light, "days": 20}]})
    assert moved.status_code == 200, moved.text
    moved = moved.json()
    assert [(u["name"], u["days"]) for u in moved["units"][1:]] == [("Review: Forces and Motion", 2), ("Light and Sound", 20)]
    assert [t["name"] for t in moved["taught_units"]] == ["Forces and Motion"]
    # Put it back: the mark it made comes off, its review goes, and it is the next unit again.
    back = client.put(f"/api/v1/year-plan/units/{force}/taught", json={"class_id": class_id, "taught": False}).json()
    assert [u["name"] for u in back["units"]] == ["The Solar System", "Forces and Motion", "Light and Sound"]
    assert back["taught_units"] == [] and back["units"][1]["can_write"] is True
    assert "5.PS.1" not in _taught(class_id)


def test_a_unit_whose_standards_are_all_marked_taught_leaves_the_year_and_planning_again_keeps_it(marks):
    from src.lms_agents.tools.class_standards import set_standard_taught
    teacher, class_id, headers = marks
    year, _ = _plan(teacher, class_id)
    light = year["units"][2]["key"]
    set_standard_taught(class_id, teacher["teacher_id"], "5.PS.2", True)
    year = year_plan.year(class_id, teacher["teacher_id"], FRIDAY)
    assert [u["name"] for u in year["units"]] == ["The Solar System", "Forces and Motion"]
    assert year["taught_units"] == [{"key": light, "name": "Light and Sound", "codes": ["5.PS.2"], "by_marks": True,
                                     "review": None}]
    # Planning the units again plans its standard nowhere and keeps it taught.
    again = year_plan.plan_year(class_id, teacher["teacher_id"], "state", FINISH, LAST, 5, FRIDAY, client=_Model(json.dumps(
        {"units": [{"name": "Forces and Motion", "standards": ["5.PS.1"], "days": 18}]})))
    assert "Forces and Motion" in [u["name"] for u in again["units"]]
    assert not any("5.PS.2" in u["codes"] for u in again["units"] if not u["written"])
    assert [t["name"] for t in again["taught_units"]] == ["Light and Sound"]
    # Put it back takes its mark off, or it would stay taught.
    back = year_plan.mark_taught(class_id, teacher["teacher_id"], light, False, FRIDAY)
    assert "Light and Sound" in [u["name"] for u in back["units"] if not u["written"]]
    assert back["taught_units"] == [] and "5.PS.2" not in _taught(class_id)


def test_a_teachers_unit_already_taught_never_joins_the_plan(own):
    teacher, class_id, headers = own
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    force = year["units"][1]["key"]
    added = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS, "place": f"after:{force}"})
    assert added.status_code == 200, added.text
    mine = next(u for u in client.get("/api/v1/year-plan", params={"class_id": class_id}).json()["units"]
                if u["name"] == "Patterns in the Solar System")
    taught = client.put(f"/api/v1/year-plan/units/{mine['key']}/taught", json={"class_id": class_id}).json()
    assert [t["name"] for t in taught["taught_units"]] == ["Patterns in the Solar System"]
    # Forces and Motion is written; the teacher's taught unit, next after it, does not follow it into the plan.
    year_plan.write_unit(class_id, teacher["teacher_id"], force, FRIDAY, client=_Model(FORCE_LESSONS))
    from src.lms_agents.tools.class_pacing import load_pacing
    assert [u["name"] for u in load_pacing(class_id)["units"]] == ["The Solar System", "Forces and Motion"]


# ---------------------------------------------------------------------------
# Teach it now (Phase 168)
# ---------------------------------------------------------------------------
TWO_UNITS = json.dumps({"units": [
    {"name": "The Solar System", "standards": ["5.ESS.1", "5.ESS.2", "5.ESS.3"], "days": 22},
    {"name": "Forces, Light and Sound", "standards": ["5.PS.1", "5.PS.2"], "days": 20}]})


def _live_units(class_id):
    from src.lms_agents.tools.class_pacing import load_pacing
    return [u["name"] for u in load_pacing(class_id)["units"] if any(not l.get("archived") for l in u["lessons"])]


def test_a_unit_taught_now_goes_ahead_of_a_written_unit_nobody_started_with_lessons_for_what_is_left(marks):
    from src.lms_agents.tools.class_standards import set_standard_taught
    from src.lms_agents.tools.plan_ahead import board
    teacher, class_id, headers = marks
    year_plan.plan_year(class_id, teacher["teacher_id"], "state", FINISH, LAST, 5, FRIDAY,
                        client=_Model(TWO_UNITS, SUN_LESSONS))
    # Brian's class: the unit he is on is half taught, and the written unit after it has not started.
    set_standard_taught(class_id, teacher["teacher_id"], "5.PS.1", True)
    year = year_plan.year(class_id, teacher["teacher_id"], FRIDAY)
    forces = year["units"][1]
    assert forces["teach"] == {"can": True, "why": None, "passes": ["The Solar System"], "waiting": [], "after": None,
                               "left": ["5.PS.2"], "taught": ["5.PS.1"], "days": 10, "max_days": 20}
    model = _Model(_lessons_reply(("Sound waves", 2), ("Light and sound check", 1)))
    out = year_plan.teach_now(class_id, teacher["teacher_id"], forces["key"], FRIDAY, days=3, client=model)
    asked = model.calls[0]["messages"][0]["content"]
    assert "SCHOOL DAYS TO PLAN: 3" in asked and "5.PS.2" in asked and "5.PS.1" not in asked
    assert [(u["name"], u["written"], u["days"], u["from"], u["to"]) for u in out["units"]] == [
        ("Forces, Light and Sound", True, 3, "2026-12-07", "2026-12-09"),
        ("The Solar System", True, 22, "2026-12-10", "2027-01-25")]
    # Its three days are what the teacher planned for what is left, so it is not "17 days shorter than planned".
    assert out["units"][0]["planned_days"] == 3
    assert _live_units(class_id) == ["Forces, Light and Sound", "The Solar System"]
    # Next Week puts the same lesson on Monday.
    monday = board(class_id, teacher["teacher_id"], date(2026, 12, 7), 1, FRIDAY)["weeks"][0]["days"][0]
    assert (monday["unit"], monday["title"], monday["number"]) == ("Forces, Light and Sound", "Sound waves", 1)
    # Undo: its lessons leave the plan and it is a unit still to come again, with its days.
    client = _client(headers)
    back = client.put(f"/api/v1/year-plan/units/{forces['key']}/now", json={"class_id": class_id, "now": False})
    assert back.status_code == 200, back.text
    assert [(u["name"], u["written"], u["days"], u["planned_days"], u["from"]) for u in back.json()["units"]] == [
        ("The Solar System", True, 22, 22, "2026-12-07"), ("Forces, Light and Sound", False, 20, 20, "2027-01-21")]
    assert _live_units(class_id) == ["The Solar System"]
    again = client.put(f"/api/v1/year-plan/units/{forces['key']}/now", json={"class_id": class_id, "now": False})
    assert again.status_code == 409


def test_a_unit_of_the_teachers_lessons_taught_next_follows_the_unit_begun_and_keeps_its_ticks(own):
    from src.lms_agents.tools.class_pacing import load_pacing, save_progress
    from tests.test_print_for_class import _sql
    from tests.test_week_recap import _plan as _week
    teacher, class_id, headers = own
    year, _ = _plan(teacher, class_id)
    client = _client(headers)
    force = year["units"][1]["key"]
    added = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS, "place": f"after:{force}"})
    assert added.status_code == 200, added.text
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    patterns = next(u for u in year["units"] if u["name"] == "Patterns in the Solar System")
    assert patterns["teach"] == {"can": True, "why": None, "passes": ["The Solar System"], "waiting": ["Forces and Motion"],
                                 "after": None}
    # The Solar System's first lesson is ticked: it has begun, so a unit taught now comes after it.
    sun = year["units"][0]["lessons"][0]
    save_progress(class_id, teacher["teacher_id"], sun["lesson_id"],
                  {"revision": year["revision"], "periods_taught": 0, "status": "completed"})
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    forces = next(u for u in year["units"] if u["key"] == force)
    assert forces["teach"]["can"] is False and forces["teach"]["why"] == \
        "Forces and Motion is next already. Write its lessons now instead."
    with pytest.raises(year_plan.YearPlanProblem, match="is next already"):
        year_plan.teach_now(class_id, teacher["teacher_id"], force, FRIDAY)
    patterns = next(u for u in year["units"] if u["key"] == patterns["key"])
    assert (patterns["teach"]["passes"], patterns["teach"]["after"]) == ([], "The Solar System")
    # Its own lessons, the first already taught: no model call.
    r = client.put(f"/api/v1/year-plan/units/{patterns['key']}/now", json={"class_id": class_id, "ticked": [0, 7]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert [(u["name"], u["written"]) for u in out["units"]] == [
        ("The Solar System", True), ("Patterns in the Solar System", True), ("Forces and Motion", False),
        ("Light and Sound", False)]
    assert [l["state"] for l in out["units"][1]["lessons"]] == ["taught", "ahead"]
    assert _live_units(class_id) == ["The Solar System", "Patterns in the Solar System"]
    seasons = next(l for u in load_pacing(class_id)["units"] for l in u["lessons"] if l["title"] == "Seasons")
    # A week built with one of its lessons holds it in the plan: Undo is refused until that week is started over.
    plan_id = _week(teacher, class_id, "2027-01-25", [
        {"day": "mon", "date": "2027-01-25", "title": "Seasons", "pacing_lesson": {"lesson_id": seasons["id"]}}])
    held = client.put(f"/api/v1/year-plan/units/{patterns['key']}/now", json={"class_id": class_id, "now": False})
    assert held.status_code == 409 and "in a week you built" in held.json()["detail"]
    _sql("UPDATE lesson_plans SET status = 'discarded' WHERE plan_id = %s::uuid", plan_id)
    back = client.put(f"/api/v1/year-plan/units/{patterns['key']}/now", json={"class_id": class_id, "now": False}).json()
    assert [(u["name"], u["written"], u["days"]) for u in back["units"]] == [
        ("The Solar System", True, 22), ("Forces and Motion", False, 18), ("Patterns in the Solar System", False, 5),
        ("Light and Sound", False, 20)]
    assert _live_units(class_id) == ["The Solar System"]



def test_a_unit_put_now_goes_before_the_written_unit_nobody_started(own):
    """Phase 194 (Brian, 2026-12-09: "should be an option to 'teach before Force and Motion'"): Where in the year? offers
    Now, which is Teach it now from the unit's window, and says why when a built week holds the unit it would go before."""
    from src.lms_agents.tools.class_pacing import load_pacing
    from tests.test_print_for_class import _sql
    from tests.test_week_recap import _plan as _week
    teacher, class_id, headers = own
    _plan(teacher, class_id)
    client = _client(headers)
    first = load_pacing(class_id)["units"][0]["lessons"][0]["id"]

    # A built week holds The Solar System's first lesson and nothing is ticked: Now is there, greyed out with why.
    plan_id = _week(teacher, class_id, "2026-12-07", [
        {"day": "mon", "date": "2026-12-07", "title": "The sun and its planets", "pacing_lesson": {"lesson_id": first}}])
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id}).json()
    assert options["places"][0] == {"id": "now", "label": "Now, before The Solar System", "disabled": True,
                                    "why": "The Solar System is in a week you built. To teach this unit first, start that "
                                           "week over on Next Week."}
    assert options["default_place"] != "now"
    held = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS, "place": "now"})
    assert held.status_code == 409 and "start that week over" in held.json()["detail"]
    gaps = client.get(f"/api/v1/classes/{class_id}/intelligence/curriculum/gaps").json()
    assert "Patterns in the Solar System" not in [u["unit_name"] for u in gaps.get("units") or []]   # nothing was saved

    # With that week started over, Now puts the unit and its lessons in the plan first; The Solar System follows it.
    _sql("UPDATE lesson_plans SET status = 'discarded' WHERE plan_id = %s::uuid", plan_id)
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id}).json()
    assert options["places"][0] == {"id": "now", "label": "Now, before The Solar System"}
    empty = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, "name": "Tides", "place": "now",
                                                              "standards": ["5.ESS.1"]})
    assert empty.status_code == 400 and "Type the unit's lessons" in empty.json()["detail"]
    r = client.post("/api/v1/year-plan/own-units", json={"class_id": class_id, **PATTERNS, "place": "now"})
    assert r.status_code == 200, r.text
    assert r.json()["said"] == ("Patterns in the Solar System and its 2 lessons are in your plan now, before The Solar "
                                "System. The Solar System keeps its lessons and follows it.")
    assert _live_units(class_id) == ["Patterns in the Solar System", "The Solar System"]
    year = client.get("/api/v1/year-plan", params={"class_id": class_id}).json()
    assert [(u["name"], u["written"], u["from"]) for u in year["units"]][:2] == [
        ("Patterns in the Solar System", True, "2026-12-07"), ("The Solar System", True, "2026-12-14")]

    # The class starts it in a built week: a unit put now goes after it, before The Solar System, and says so.
    seasons = next(l for u in load_pacing(class_id)["units"] for l in u["lessons"] if l["title"] == "The Earth-Sun-Moon System")
    _week(teacher, class_id, "2026-12-07", [
        {"day": "mon", "date": "2026-12-07", "title": "The Earth-Sun-Moon System", "pacing_lesson": {"lesson_id": seasons["id"]}}])
    options = client.get("/api/v1/year-plan/unit-options", params={"class_id": class_id}).json()
    assert options["places"][0] == {"id": "now", "label": "After Patterns in the Solar System, before The Solar System"}
