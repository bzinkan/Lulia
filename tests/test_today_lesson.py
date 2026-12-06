"""Create's first screen (Phase 140): the Today card, "Use today's lesson", and a warm-up made on Create."""
from copy import deepcopy
from datetime import date

import pytest

from src.lms_agents.tools import create_orchestrator as orch, school_calendar, today_lesson as tl, week_recap
from src.lms_agents.tools.roster_privacy import Roster
from tests.test_chat_first_phase2 import CLASS_ID, TEACHER_ID, _Cur, turn, world  # noqa: F401 - world is a fixture
from tests.test_lesson_days import _map, _units

WED, THU = date(2026, 12, 2), date(2026, 12, 3)
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]

PLAN_DAY = {
    "plan_id": "p1", "plan_status": "approved", "title": "Animal Body Systems", "objective": "Explain how systems work together.",
    "standards": ["6.LS.4"], "learning_objectives": ["I can explain how body systems work together."],
    "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Review cells and tissues."},
                   {"phase": "Direct instruction", "duration_minutes": 20, "description": "Model the digestive system."}],
}
CELLS_DAY = {**PLAN_DAY, "title": "Cells and Tissues", "standards": ["6.LS.1"], "learning_objectives": ["I can name a cell's parts."]}


def _roster(*names):
    return Roster([{"class_id": CLASS_ID, "class_name": "6th Grade Science", "class_number": n + 1, "display_name": name,
                    "student_id": f"s{n}"} for n, name in enumerate(names)])


@pytest.fixture
def days(monkeypatch):
    """The class's lessons as the test sets them: plans by date, a pacing map, the school days, a class list."""
    state = {"plans": {}, "previews": {}, "map": None, "off": set(), "roster": _roster("Maya Lopez")}
    # "previews" are the days of a week named by its plan id (Phase 160): they decide over the approved plans.
    monkeypatch.setattr(tl, "_plan_lessons", lambda cur, tid, cid, first, last, plan_id=None: {
        k: v for k, v in {**state["plans"], **state["previews"].get(plan_id, {})}.items()
        if first.isoformat() <= k <= last.isoformat()})
    monkeypatch.setattr(tl, "_pacing_map", lambda tid, cid: deepcopy(state["map"]))

    def _days(tid, first, last, class_id=None):
        out, day = [], first
        while day <= last:
            if day.weekday() < 5 and day not in state["off"]:
                out.append(day)
            day = date.fromordinal(day.toordinal() + 1)
        return out
    monkeypatch.setattr(tl, "_school_days", _days)
    monkeypatch.setattr(school_calendar, "filter_school_days_for_planner", lambda tid, monday, wanted, class_id=None: (
        [d for d in wanted if date.fromordinal(monday.toordinal() + WEEKDAYS.index(d)) not in state["off"]], []))
    monkeypatch.setattr(week_recap, "with_answers", lambda pacing_map, tid, cid, monday: pacing_map)
    import src.lms_agents.tools.roster_privacy as rp
    monkeypatch.setattr(rp, "load_roster", lambda cur, tid: state["roster"])
    return state


def _drive_map():
    """Module 11 of a teacher's Drive calendar (tests/test_lesson_days.py): L2 graph polygons on Wed Dec 2 and Thu Dec 3."""
    pacing_map = _map(_units())
    for lesson in pacing_map["units"][0]["lessons"]:
        lesson["source"] = "google_drive"
    return {**pacing_map, "drive_source": {"file_id": "f1"}}


# --- Which day, and which lesson ----------------------------------------------------------------------------------------
def test_the_card_starts_from_the_teachers_day_when_it_is_near_the_servers():
    assert tl.first_day(date(2026, 12, 7), date(2026, 12, 4)) == date(2026, 12, 7)      # Friday after 3: the Monday after
    assert tl.first_day(date(2026, 12, 1), date(2026, 12, 2)) == date(2026, 12, 1)      # a teacher west of the server
    assert tl.first_day(date(2027, 3, 1), date(2026, 12, 2)) == date(2026, 12, 2)
    assert tl.first_day(None, WED) == WED


def test_an_approved_plan_decides_the_day_as_the_calendar_shows_it(days):
    days["plans"] = {"2026-12-02": PLAN_DAY}
    days["map"] = _drive_map()                      # the plan wins over the calendar's lesson that day
    got = tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)
    assert got == {"date": "2026-12-02", "title": "Animal Body Systems", "standards": ["6.LS.4"],
                   "i_can": "I can explain how body systems work together.", "source": "plan", "lesson_key": None, "kind": "lesson"}


def test_a_day_with_no_lesson_gives_the_next_school_day_that_has_one(days):
    days["plans"] = {"2026-12-07": PLAN_DAY}
    days["off"] = {date(2026, 12, 4)}
    assert tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)["date"] == "2026-12-07"
    days["plans"] = {}
    assert tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED) is None               # no plan and no calendar: no card


def test_a_calendar_lesson_is_the_one_next_week_would_plan(days):
    days["map"] = _drive_map()
    got = tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)
    assert (got["date"], got["title"], got["source"]) == ("2026-12-02", "L2 graph polygons", "calendar")
    days["off"] = {WED}                                 # a snow day: the card moves to the next day of school
    assert tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)["date"] == "2026-12-03"
    hmh = {**_drive_map(), "drive_source": None, "textbook_source": {"program": "Into Science"}}
    days["map"], days["off"] = hmh, set()
    assert tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)["source"] == "hmh"


# --- What a model may be told ------------------------------------------------------------------------------------------
def test_a_drive_lessons_words_go_on_only_with_a_class_list(days):
    days["map"] = _drive_map()
    days["roster"] = _roster()
    lesson = tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED)
    assert lesson["topic"] == "" and lesson["shown"]["title"] == "L2 graph polygons"       # the teacher still sees it
    days["roster"] = _roster("Maya Lopez")
    assert tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED)["topic"] == "L2 graph polygons"


def test_words_a_name_was_found_in_never_go_on(days):
    days["plans"] = {"2026-12-02": {**PLAN_DAY, "title": "Body systems with Maya", "learning_objectives": ["Maya leads the review."]}}
    lesson = tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED)
    assert lesson["topic"] == "" and lesson["objective"] == "" and lesson["codes"] == ["6.LS.4"]
    assert lesson["step"] == "Review cells and tissues."


def test_a_textbook_lesson_is_named_by_the_publisher(days):
    pacing_map = _drive_map()
    for lesson in pacing_map["units"][0]["lessons"]:
        lesson["textbook"] = {"key": f"hmh-{lesson['id']}", "title": "Graph Polygons on the Coordinate Plane"}
    days["map"], days["roster"] = pacing_map, _roster()       # no class list, and still the publisher's words go on
    key = next(lesson["textbook"]["key"] for lesson in pacing_map["units"][0]["lessons"] if lesson["title"] == "L2 graph polygons")
    lesson = tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED)
    assert lesson["topic"] == "Graph Polygons on the Coordinate Plane"
    assert lesson["textbook"] == {"key": key, "title": "Graph Polygons on the Coordinate Plane"}
    assert tl.next_lesson(_Cur(), TEACHER_ID, CLASS_ID, WED)["lesson_key"] == key
    assert tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED, warm_up=True)["textbook"] is None


# --- A warm-up reviews the lesson before ------------------------------------------------------------------------------
def test_a_warm_up_reviews_the_lesson_before(days):
    days["map"] = _drive_map()
    assert tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED, warm_up=True)["topic"] == "L1 all quadrants"
    # the second day of a lesson reviews its first
    assert tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, THU, warm_up=True)["topic"] == "L2 graph polygons"
    days["map"] = None
    days["plans"] = {"2026-12-01": CELLS_DAY, "2026-12-02": PLAN_DAY}
    warm = tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED, warm_up=True)
    assert (warm["topic"], warm["codes"], warm["step"]) == ("Cells and Tissues", ["6.LS.1"], "Review cells and tissues.")
    days["plans"] = {"2026-12-02": PLAN_DAY}
    warm = tl.for_create(_Cur(), TEACHER_ID, CLASS_ID, WED, warm_up=True)
    assert warm["topic"] == "Earlier skills students need before: Animal Body Systems" and warm["codes"] == ["6.LS.4"]


# --- Create ------------------------------------------------------------------------------------------------------------
CODES = [{"code": "6.LS.4", "short": "6.LS.4", "description": "Living systems at all levels work together.", "standard_id": None}]


@pytest.fixture
def science(world, days, monkeypatch):
    world["cls"] = {"class_id": CLASS_ID, "name": "6th Grade Science", "grade_level": "6", "subject": "Science",
                    "question_counts": {"warm_up": 5}}
    monkeypatch.setattr(orch, "_codes_of", lambda tid, cid, codes: [
        {**CODES[0], "code": code, "short": code} if code != "6.LS.4" else dict(CODES[0]) for code in codes])
    days["plans"] = {"2026-12-01": CELLS_DAY, "2026-12-02": PLAN_DAY}
    return world


def test_todays_lesson_is_made_and_goes_on_its_day(science):
    out = turn(class_id=CLASS_ID, action="from_day", day="2026-12-02", message="Animal Body Systems")
    (_, made), = science["enqueued"]
    assert made["_assigned_date"] == "2026-12-02" and made["output_template_id"] == "worksheet"
    assert made["standards_ids"] == ["6.LS.4"] and made["standards_origin"] == "matched"
    assert made["topic"] == "Animal Body Systems. Learning objective: I can explain how body systems work together."
    assert out["message"]["text"].endswith("It goes on your Calendar for Wednesday, Dec 2.")
    assert out["title"] == "Animal Body Systems" and "textbook_lesson" not in made
    # slides from the same lesson go on the same day
    turn(thread_id=out["thread_id"], action="make", template_id="slide_deck")
    assert science["enqueued"][-1][1]["_assigned_date"] == "2026-12-02"
    # another topic in the thread is not that day's lesson
    turn(thread_id=out["thread_id"], message="a worksheet on dogs")
    assert "_assigned_date" not in science["enqueued"][-1][1]


def test_a_warm_up_from_the_day_takes_the_class_count_and_the_plans_step(science):
    first = turn(class_id=CLASS_ID, message="10 questions on photosynthesis")
    assert science["enqueued"][-1][1]["question_count"] == 10
    turn(thread_id=first["thread_id"], class_id=CLASS_ID, action="from_day", day="2026-12-02", template_id="warm_up")
    made = science["enqueued"][-1][1]
    assert made["output_template_id"] == "warm_up" and made["question_count"] == 5      # never the 10 left over
    assert made["topic"] == "Cells and Tissues" and made["standards_ids"] == ["6.LS.1"]   # the lesson before, and its standard
    assert made["lesson_step"] == "Review cells and tissues." and made["_assigned_date"] == "2026-12-02"
    # a count asked for is held to what a half page takes
    turn(thread_id=first["thread_id"], message="a warm-up on adding fractions with 12 questions")
    made = science["enqueued"][-1][1]
    assert made["output_template_id"] == "warm_up" and made["question_count"] == 6 and "_assigned_date" not in made


def test_a_drive_lesson_with_no_class_list_asks_for_the_topic(science, days):
    days["plans"], days["map"], days["roster"] = {}, _drive_map(), _roster()
    out = turn(class_id=CLASS_ID, action="from_day", day="2026-12-02")
    assert out["message"]["kind"] == "clarify" and "Type the topic" in out["message"]["text"]
    assert science["enqueued"] == []


def test_a_day_with_no_lesson_is_refused(science):
    with pytest.raises(orch.CreateError):
        turn(class_id=CLASS_ID, action="from_day", day="2026-12-05")
    with pytest.raises(orch.CreateError):
        turn(class_id=CLASS_ID, action="from_day", day="not a day")
    with pytest.raises(orch.CreateError):
        turn(action="from_day", day="2026-12-02")                                             # no class


def test_a_warm_up_is_named_in_words():
    for said in ("a warm-up on fractions", "warm up for tomorrow", "bell ringer on decimals", "a do now on area"):
        assert orch.template_from_text(said) == "warm_up", said
    assert orch.strip_request_words("make a warm-up on adding fractions") == "adding fractions"
    assert "warm_up" in orch.MAKE_KINDS

# --- A day of the week open on Next Week or the Calendar (Phase 160) ---------------------------------------------------
PREVIEW = "0b6f2f0e-6a52-4d0e-9f43-0a1b2c3d4e5f"
DISTANCE_DAY = {**PLAN_DAY, "plan_id": PREVIEW, "plan_status": "suggested", "title": "Across the Axis: Map a Distance",
                "standards": ["6.NS.8"], "learning_objectives": ["I can find a horizontal or vertical distance."]}


def test_the_named_week_decides_its_days_even_as_a_preview():
    from src.lms_agents.routers.teacher_calendar import lessons_by_date
    monday, friday = date(2026, 11, 30), date(2026, 12, 4)
    approved = {"plan_id": "p1", "status": "approved", "week_start_date": monday,
                "plan_data": {"daily_plans": [{"day": "thu", "title": "Thursday"}, {"day": "fri", "title": "Old Friday"}]}}
    preview = {"plan_id": PREVIEW, "status": "suggested", "week_start_date": monday,
               "plan_data": {"daily_plans": [{"day": "fri", "title": "New Friday"}]}}
    for rows in ([approved, preview], [preview, approved]):
        got = lessons_by_date(tl.named_last(rows, PREVIEW), monday, friday)
        assert got["2026-12-04"]["title"] == "New Friday" and got["2026-12-04"]["plan_id"] == PREVIEW
        assert got["2026-12-03"]["title"] == "Thursday"              # a day the named week does not have keeps its own
    assert tl.named_last([preview, approved], None) == [preview, approved]
    assert tl.named_last([approved], "another-week") == [approved]


def test_the_named_week_is_read_only_as_the_teachers_own_plan_of_that_class():
    cur = _Cur(rows={"FROM lesson_plans": []})
    assert tl._plan_lessons(cur, TEACHER_ID, CLASS_ID, WED, THU, PREVIEW) == {}
    sql, params = cur.sink[-1]
    # ... and never a week the teacher started over or turned down, which an old tab may still name
    assert ("class_id = %s::uuid AND teacher_id = %s::uuid AND (status = ANY(%s) OR (plan_id = %s::uuid AND status <> 'discarded'))"
            in " ".join(sql.split()))
    assert params[:2] == (CLASS_ID, TEACHER_ID) and params[3] == PREVIEW
    tl._plan_lessons(cur, TEACHER_ID, CLASS_ID, WED, THU)
    assert cur.sink[-1][1][3] is None                               # no week named: approved plans only


def test_a_day_of_a_preview_is_made_from_the_lesson_on_screen(science, days):
    days["previews"] = {PREVIEW: {"2026-12-04": DISTANCE_DAY}}
    with pytest.raises(orch.CreateError):                           # Friday is in no approved plan
        turn(class_id=CLASS_ID, action="from_day", day="2026-12-04")
    out = turn(class_id=CLASS_ID, action="from_day", day="2026-12-04", plan_id=PREVIEW, template_id="exit_ticket")
    made = science["enqueued"][-1][1]
    assert made["output_template_id"] == "exit_ticket" and made["_assigned_date"] == "2026-12-04"
    assert made["standards_ids"] == ["6.NS.8"] and made["topic"].startswith("Across the Axis: Map a Distance")
    assert out["title"] == "Across the Axis: Map a Distance"
    assert out["message"]["text"].endswith("It goes on your Calendar for Friday, Dec 4.")


def test_the_week_on_screen_wins_over_an_approved_plan_for_the_same_day(science, days):
    days["previews"] = {PREVIEW: {"2026-12-02": DISTANCE_DAY}}       # the teacher is starting Wednesday over
    turn(class_id=CLASS_ID, action="from_day", day="2026-12-02", plan_id=PREVIEW)
    assert science["enqueued"][-1][1]["standards_ids"] == ["6.NS.8"]
    turn(class_id=CLASS_ID, action="from_day", day="2026-12-02")    # no week named: the approved plan, as before
    assert science["enqueued"][-1][1]["standards_ids"] == ["6.LS.4"]
    # a warm-up for the preview's day reviews the lesson before it, from the approved days
    turn(class_id=CLASS_ID, action="from_day", day="2026-12-02", plan_id=PREVIEW, template_id="warm_up")
    assert science["enqueued"][-1][1]["topic"] == "Cells and Tissues"


def test_a_plan_day_is_written_from_its_plain_topic_as_the_weeks_own_sheets_are(science, days):
    plain = {**DISTANCE_DAY, "topic": "Find Distance on the Coordinate Plane"}
    days["previews"] = {PREVIEW: {"2026-12-04": plain}}
    out = turn(class_id=CLASS_ID, action="from_day", day="2026-12-04", plan_id=PREVIEW)
    made = science["enqueued"][-1][1]
    assert made["topic"] == "Find Distance on the Coordinate Plane. Learning objective: I can find a horizontal or vertical distance."
    assert out["title"] == "Across the Axis: Map a Distance"            # the thread keeps the teacher's own title
    assert made["_assigned_date"] == "2026-12-04"
    # the card still shows the lesson's title, and a name in the topic keeps it from the writer
    assert tl.shown({"source": "plan", "date": "2026-12-04", "plan": plain})["title"] == "Across the Axis: Map a Distance"
    days["previews"] = {PREVIEW: {"2026-12-04": {**plain, "topic": "Maya Lopez's map"}}}
    turn(class_id=CLASS_ID, action="from_day", day="2026-12-04", plan_id=PREVIEW)
    assert science["enqueued"][-1][1]["topic"].startswith("Across the Axis: Map a Distance")


def test_the_calendar_lesson_carries_the_days_plain_topic():
    from src.lms_agents.routers.teacher_calendar import lessons_by_date
    monday = date(2026, 11, 30)
    plan = {"plan_id": "p1", "status": "approved", "week_start_date": monday, "plan_data": {"daily_plans": [
        {"day": "fri", "title": "Across the Axis: Map a Distance", "topic": "Find Distance on the Coordinate Plane"},
        {"day": "thu", "title": "No plain topic"}]}}
    got = lessons_by_date([plan], monday, date(2026, 12, 4))
    assert got["2026-12-04"]["topic"] == "Find Distance on the Coordinate Plane" and got["2026-12-03"]["topic"] == ""


def test_the_turn_takes_a_plan_id_and_nothing_else_as_one():
    from pydantic import ValidationError
    from src.lms_agents.routers.create import TurnRequest
    assert str(TurnRequest(action="from_day", day="2026-12-04", plan_id=PREVIEW).plan_id) == PREVIEW
    assert TurnRequest(action="from_day", day="2026-12-04").plan_id is None
    with pytest.raises(ValidationError):
        TurnRequest(action="from_day", day="2026-12-04", plan_id="1; DROP TABLE lesson_plans")
