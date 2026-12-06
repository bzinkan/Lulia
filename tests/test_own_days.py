"""A class's own days (Phase 169): days the teacher keeps for their own plans in one class, where Lulia plans no lesson
or sheet and the class's lessons go round them the way they go round a day off."""
import json
from copy import deepcopy
from datetime import date, timedelta

import pytest

from src.lms_agents.tools import own_days, plan_reviser, week_recap
from tests.test_week_focus import course  # noqa: F401

TODAY = date.today()
MONDAY = TODAY + timedelta(days=7 - TODAY.weekday())         # next week's Monday, always still to come
THU, FRI = MONDAY + timedelta(days=3), MONDAY + timedelta(days=4)


# ---------------------------------------------------------------------------
# With no database
# ---------------------------------------------------------------------------
def test_kept_days_are_weekdays_with_the_teachers_own_words():
    prefs = {"own_days": [{"date": "2026-12-10", "label": "  Class   project "}, {"date": "2026-12-11"},
                          {"date": "2026-12-12", "label": "a Saturday"}, {"date": "soon"}, "junk"]}
    assert own_days.stored(prefs) == {"2026-12-10": "Class project", "2026-12-11": ""}
    assert own_days.stored(None) == {} and own_days.stored({"own_days": "2026-12-10"}) == {}
    assert own_days.shown("") == "Your own plans" and own_days.shown("x" * 80) == "x" * own_days.MAX_LABEL
    assert own_days.names(["2026-12-11", "2026-12-10"]) == "Thursday, Dec 10 and Friday, Dec 11"
    assert own_days.names(["2026-12-14", "2026-12-10", "2026-12-11"]) == \
        "Thursday, Dec 10, Friday, Dec 11 and Monday, Dec 14"


def test_only_school_days_still_to_come_can_be_kept():
    sunday = date(2026, 12, 6)
    assert own_days._checked(["2026-12-11", "2026-12-10", date(2026, 12, 10)], sunday) == \
        [date(2026, 12, 10), date(2026, 12, 11)]
    for dates, said in ((["2026-12-12"], "Saturday isn't a school day"),
                        (["2026-12-04"], "Friday, Dec 4 has passed, so it stays as it was"),
                        (["2028-03-01"], "more than a year away"),
                        (["soon"], "isn't a date"),
                        ([], "Choose the days")):
        with pytest.raises(own_days.OwnDaysProblem, match=said):
            own_days._checked(dates, sunday)


def test_a_dated_calendars_lessons_move_off_the_days_and_round_an_event():
    from tests.test_week_recap import UNITS, _dates, school_day
    kept = ["2026-12-10", "2026-12-11"]

    def teaching(day):
        return school_day(day) and day.isoformat() not in kept

    assert _dates(week_recap.overlay(UNITS, [], school_day)) == _dates(UNITS)
    after = _dates(week_recap.overlay(UNITS, [], teaching, own=kept))
    # Brian's December: day 2 of Subtract mixed numbers goes to Monday and the lessons after it follow.
    assert after["L2026-12-07"] == ["2026-12-07", "2026-12-08"]
    assert after["L2026-12-09"] == ["2026-12-09", "2026-12-14"]
    assert [after[key] for key in ("L2026-12-11", "L2026-12-14", "L2026-12-15", "L2026-12-16")] == \
        [["2026-12-15"], ["2026-12-16"], ["2026-12-17"], ["2026-12-18"]]
    # A dated event keeps its day, and the lessons go round it.
    units = deepcopy(UNITS)
    party = next(lesson for unit in units for lesson in unit["lessons"] if lesson["id"] == "L2026-12-15")
    party["title"] = "Class party"
    after = _dates(week_recap.overlay(units, [], teaching, own=kept))
    assert [after[key] for key in ("L2026-12-11", "L2026-12-14", "L2026-12-15", "L2026-12-16")] == \
        [["2026-12-16"], ["2026-12-17"], ["2026-12-15"], ["2026-12-18"]]


def test_lulia_reads_days_of_your_own_only_on_the_days_the_message_names():
    days = [{"day": "mon", "date": "2026-12-07"}, {"day": "thu", "date": "2026-12-10"},
            {"day": "fri", "date": "2026-12-11"}]
    assert plan_reviser.own_days_asked(["Friday", "thu", 3], days, {"thu", "fri"}) == ["thu", "fri"]
    assert plan_reviser.own_days_asked(["thu", "mon"], days, {"thu"}) == ["thu"]
    assert plan_reviser.own_days_asked(["tue"], days, set()) == []          # not a day of this preview
    assert plan_reviser.own_days_asked("thu", days, set()) == []
    assert plan_reviser.own_dates(["thu", "fri"], days) == ["2026-12-10", "2026-12-11"]


# ---------------------------------------------------------------------------
# A real class
# ---------------------------------------------------------------------------
@pytest.fixture
def science():
    from tests.test_scan_batches import _auth, _new_class, _register
    teacher = _register("own-days")
    return teacher, _new_class(teacher), _new_class(teacher), _auth(teacher)


def _client(headers):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app
    return TestClient(app, headers=headers)


def _keep(client, class_id, dates, **extra):
    return client.put("/api/v1/own-days", json={"class_id": class_id, "dates": [str(d) for d in dates], **extra})


def test_days_kept_are_the_classs_alone_and_every_reader_of_its_days_leaves_them_out(science):
    from src.lms_agents.routers.next_week import _school_dates
    from src.lms_agents.tools.class_pacing import _cursor
    from src.lms_agents.tools.school_calendar import get_school_days
    teacher, class_id, other_class, headers = science
    client = _client(headers)
    kept = _keep(client, class_id, [FRI, THU], label="Class project")
    assert kept.status_code == 200, kept.text
    assert kept.json()["kept"] == [str(THU), str(FRI)]
    assert [(d["date"], d["label"], d["name"]) for d in kept.json()["days"]] == [
        (str(THU), "Class project", own_days.day_name(str(THU))), (str(FRI), "Class project", own_days.day_name(str(FRI)))]
    assert client.get("/api/v1/own-days", params={"class_id": class_id}).json() == {"days": kept.json()["days"]}

    with _cursor() as cur:
        teaching = week_recap.school_day_check(cur, teacher["teacher_id"], class_id)
        other = week_recap.school_day_check(cur, teacher["teacher_id"], other_class)
    assert (teaching(MONDAY), teaching(THU), teaching(FRI)) == (True, False, False)
    assert (other(THU), other(FRI)) == (True, True)                    # the teacher's other class keeps them
    week = get_school_days(teacher["teacher_id"], MONDAY, class_id=class_id)
    assert [(d["day_type"], d["is_school_day"]) for d in week] == [("school_day", True)] * 3 + [("own_day", False)] * 2
    assert week[3]["label"] == "Class project"
    assert all(d["is_school_day"] for d in get_school_days(teacher["teacher_id"], MONDAY, class_id=other_class))
    assert all(d["is_school_day"] for d in get_school_days(teacher["teacher_id"], MONDAY))
    assert _school_dates(teacher["teacher_id"], MONDAY, class_id) == [MONDAY + timedelta(days=i) for i in range(3)]

    def calendar(of):
        days = client.get("/api/v1/teacher-calendar/days",
                          params={"start": str(MONDAY), "end": str(FRI), "class_id": of}).json()["days"]
        return [day["own_day"] for day in days]

    assert calendar(class_id) == [None, None, None, {"label": "Class project"}, {"label": "Class project"}]
    assert calendar(other_class) == [None] * 5

    back = _keep(client, class_id, [FRI], own=False)
    assert back.status_code == 200, back.text
    assert back.json()["given_back"] == [str(FRI)] and [d["date"] for d in back.json()["days"]] == [str(THU)]
    assert calendar(class_id)[3:] == [{"label": "Class project"}, None]


def test_a_built_day_a_day_gone_by_and_another_teachers_class_are_refused(science):
    from tests.test_scan_batches import _auth, _register
    from tests.test_week_recap import _plan
    teacher, class_id, _, headers = science
    client = _client(headers)
    _plan(teacher, class_id, MONDAY, [{"day": "thu", "title": "Tissues"}])           # a week built with Lulia
    refused = _keep(client, class_id, [THU, FRI])
    assert refused.status_code == 409
    assert f"{own_days.day_name(str(THU))} is in a week you built. Start that week over on Next Week first." in refused.text
    assert client.get("/api/v1/own-days", params={"class_id": class_id}).json() == {"days": []}   # nothing kept
    gone = _keep(client, class_id, [MONDAY - timedelta(days=14)])
    assert gone.status_code == 400 and "has passed" in gone.text
    stranger = _client(_auth(_register("own-days-stranger")))
    assert _keep(stranger, class_id, [FRI]).status_code == 404
    assert stranger.get("/api/v1/own-days", params={"class_id": class_id}).status_code == 404


def test_a_preview_with_a_lesson_on_a_day_kept_since_is_built_again_before_it_is_approved(science):
    from tests.test_week_recap import _plan
    teacher, class_id, _, headers = science
    client = _client(headers)
    plan_id = _plan(teacher, class_id, MONDAY, [{"day": "mon", "title": "Cells"}, {"day": "thu", "title": "Tissues"}],
                    status="suggested")
    assert _keep(client, class_id, [THU]).status_code == 200          # a preview holds nothing yet
    approved = client.put(f"/api/v1/next-week/{plan_id}/approve", json={})
    assert approved.status_code == 409
    assert approved.json()["error"] == \
        f"{own_days.day_name(str(THU))} is yours now. Build the preview again so Lulia plans round it."


def test_lulias_lessons_go_round_the_days_and_a_later_week_on_the_calendar_goes_on_from_them(science, monkeypatch):
    teacher, class_id, _, headers = science
    client = _client(headers)
    lessons = [{"title": "Cells", "days": 2, "standards": []}, {"title": "Tissues", "days": 3, "standards": []},
               {"title": "Organs", "days": 2, "standards": []},
               {"title": "Quiz", "days": 1, "kind": "assessment", "standards": []}]
    saved = client.put("/api/v1/next-week/lessons", json={"class_id": class_id, "unit": "Body systems",
                                                          "lessons": lessons, "week_start": str(MONDAY), "weeks": 1})
    assert saved.status_code == 200, saved.text
    assert _keep(client, class_id, [THU, FRI], label="Tissue project").status_code == 200
    monkeypatch.setattr("src.lms_agents.routers.teacher_calendar.date",
                        type("D", (date,), {"today": classmethod(lambda cls: MONDAY - timedelta(days=1))}))

    def shown(start, end):
        days = client.get("/api/v1/teacher-calendar/days",
                          params={"start": str(start), "end": str(end), "class_id": class_id}).json()["days"]
        return [((day["planned"] or {}).get("title"), (day["planned"] or {}).get("number"),
                 (day["own_day"] or {}).get("label")) for day in days if date.fromisoformat(day["date"]).weekday() < 5]

    both = shown(MONDAY, MONDAY + timedelta(days=11))
    assert both == [("Cells", 1, None), ("Cells", 2, None), ("Tissues", 1, None),
                    (None, None, "Tissue project"), (None, None, "Tissue project"),
                    ("Tissues", 2, None), ("Tissues", 3, None), ("Organs", 1, None), ("Organs", 2, None), ("Quiz", 1, None)]
    # The week after on its own shows the same days: the plan is laid from this week, not from the week on screen.
    assert shown(MONDAY + timedelta(days=7), MONDAY + timedelta(days=11)) == both[5:]


def test_a_dated_calendar_moves_its_lessons_for_next_week_and_the_year(monkeypatch):
    from psycopg2.extras import Json

    from src.lms_agents.tools.class_pacing import load_pacing
    from tests.test_print_for_class import _sql
    from tests.test_week_recap import ADDING, DEC7, SUB_MIXED, TEST, _class_with_a_calendar
    teacher, class_id, ids, _ = _class_with_a_calendar("own-days-calendar")
    _sql("UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb) || %s WHERE class_id = %s",
         Json({"own_days": [{"date": "2026-12-10", "label": "Class project"}, {"date": "2026-12-11", "label": ""}]}),
         class_id)
    units = week_recap.with_answers(load_pacing(class_id), teacher["teacher_id"], class_id, DEC7)["units"]
    dates = {lesson["id"]: week_recap.lesson_dates(lesson) for unit in units for lesson in unit["lessons"]}
    assert dates[ids[ADDING]] == ["2026-12-01", "2026-12-02"]               # the weeks before are as they were
    assert dates[ids[SUB_MIXED]] == ["2026-12-09", "2026-12-14"]
    assert dates[ids[TEST]] == ["2026-12-17"]


def test_lulia_asks_before_keeping_days_a_message_leaves_to_the_teacher(course):  # noqa: F811
    from tests.test_week_focus import FakeModel, _day, _plan_data, _stored_plan
    setup = course
    days = [{**_day("mon", "Cells"), "date": "2026-11-30"}, {**_day("thu", "Tissues"), "date": "2026-12-03"},
            {**_day("fri", "Organs"), "date": "2026-12-04"}]
    plan_id = _stored_plan(setup, days=days)
    model = FakeModel({"reply": "I'll leave those to you.", "days": [_day("thu", "Project day")],
                       "own_days": ["thu", "fri", "mon"]})
    result = plan_reviser.revise_preview(
        plan_id, setup["teacher"]["teacher_id"],
        "I'm running a project of my own Thursday and Friday, so Lulia doesn't need to plan those", client=model)
    assert "own_days" in json.dumps(model.sent[0])
    assert result["own_days"] == ["2026-12-03", "2026-12-04"]              # Monday was never named
    assert (result["applied"], result["changed_days"]) == (False, [])
    assert result["reply"] == "Keep Thursday and Friday as your own? Lulia will plan no lesson or sheet on them."
    assert [day["title"] for day in _plan_data(plan_id)["daily_plans"]] == ["Cells", "Tissues", "Organs"]
