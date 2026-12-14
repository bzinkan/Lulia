"""Planning ahead (Phase 145): up to four weeks of lessons, lessons that take more than one day, and each week's sheets
made after the check-in for the week before."""
import json
from copy import deepcopy
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import day_shape, plan_ahead, week_recap
from tests.test_week_recap import (
    ADD_MIXED, ADDING, BORROWING, COMMON, GAMES, REVIEW, SUB_MIXED, SUBTRACTING, TEST, UNITS, WEEK, _class_with_a_calendar,
    _client, _dates, _plan, _recap, school_day,
)


def _today(monkeypatch, day: date):
    monkeypatch.setattr("src.lms_agents.routers.next_week.date",
                        type("D", (date,), {"today": classmethod(lambda cls: day)}))


# ---------------------------------------------------------------------------
# Lengths, with no database
# ---------------------------------------------------------------------------
def test_a_shorter_lesson_pulls_the_lessons_after_it_back_to_the_first_empty_day():
    by_day = {"2026-12-03": "B", "2026-12-04": "B", "2026-12-07": "C"}
    assert plan_ahead.pull(by_day, ["2026-12-02"], school_day) == {
        "2026-12-02": "B", "2026-12-03": "B", "2026-12-04": "C"}
    # A day off is passed over, and a dated event keeps its day.
    off = lambda day: school_day(day) and day.isoformat() != "2026-12-04"
    assert plan_ahead.pull({"2026-12-03": "B", "2026-12-07": "C"}, ["2026-12-02"], off) == {
        "2026-12-02": "B", "2026-12-03": "C"}
    kept = plan_ahead.pull({"2026-12-03": "B", "2026-12-04": "E", "2026-12-07": "C"}, ["2026-12-02"], school_day, {"E"})
    assert kept == {"2026-12-02": "B", "2026-12-03": "C", "2026-12-04": "E"}


def test_a_longer_lesson_pushes_the_lessons_after_it_and_a_shorter_one_pulls_them():
    longer = deepcopy(UNITS)
    plan_ahead.apply_lengths(longer, [{"lesson_id": ADD_MIXED, "change": 1}], school_day)
    days = _dates(longer)
    assert days[ADD_MIXED] == ["2026-12-07", "2026-12-08", "2026-12-09"]
    assert days[SUB_MIXED] == ["2026-12-10", "2026-12-11"] and days[BORROWING] == ["2026-12-14"]
    assert days[GAMES] == ["2026-12-17"]
    assert days[SUBTRACTING] == ["2026-12-03", "2026-12-04"]                 # what came before stays
    lesson = next(l for u in longer for l in u["lessons"] if l["id"] == ADD_MIXED)
    assert lesson["length_change"] == 1 and lesson["periods"] == 3

    shorter = deepcopy(UNITS)
    plan_ahead.apply_lengths(shorter, [{"lesson_id": ADDING, "change": -1}], school_day)
    days = _dates(shorter)
    assert days[ADDING] == ["2026-12-01"] and days[SUBTRACTING] == ["2026-12-02", "2026-12-03"]
    assert days[GAMES] == ["2026-12-15"]


def test_a_length_finds_its_lesson_again_by_its_words_after_a_resync():
    units = deepcopy(UNITS)
    for unit in units:
        for lesson in unit["lessons"]:
            lesson["id"] = "new-" + lesson["id"]
    title = next(l["title"] for u in UNITS for l in u["lessons"] if l["id"] == ADD_MIXED)
    plan_ahead.apply_lengths(units, [{"lesson_id": ADD_MIXED, "unit": "Module 6", "title": title, "change": 1}], school_day)
    assert _dates(units)["new-" + ADD_MIXED] == ["2026-12-07", "2026-12-08", "2026-12-09"]


def test_a_lesson_with_no_dates_changes_its_count_and_keeps_the_days_already_taught():
    units = [{"name": "Unit 1", "lessons": [
        {"id": "a", "title": "Ratios", "periods": 2, "periods_taught": 0},
        {"id": "b", "title": "Rates", "periods": 3, "periods_taught": 2},
        {"id": "c", "title": "Percents", "periods": 1}]}]
    plan_ahead.apply_lengths(units, [{"lesson_id": "a", "change": 2}, {"lesson_id": "b", "change": -3},
                                     {"lesson_id": "c", "change": -1}], school_day)
    assert [l["periods"] for l in units[0]["lessons"]] == [4, 2, 1]


def test_lengths_apply_after_the_check_in_answers():
    recap = _recap(**{SUBTRACTING: {"outcome": "more", "days": 1}})
    units = week_recap.overlay(UNITS, [recap], school_day, [{"lesson_id": ADD_MIXED, "change": 1}])
    days = _dates(units)
    assert days[SUBTRACTING][-1] == "2026-12-07"
    assert days[ADD_MIXED] == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert _dates(UNITS)[ADD_MIXED] == ["2026-12-07", "2026-12-08"]          # the units given are not changed


def test_the_weeks_ahead_pass_over_a_week_with_no_school():
    off = lambda day: school_day(day) and not date(2026, 12, 28) <= day <= date(2027, 1, 1)
    mondays, breaks = plan_ahead.span(date(2026, 12, 14), 3, off)
    assert mondays == [date(2026, 12, 14), date(2027, 1, 4), date(2027, 1, 11)]
    assert breaks == [{"after": 0, "from": "2026-12-21", "to": "2027-01-01"}]
    assert plan_ahead.span(date(2026, 12, 21), 1, off) == ([date(2027, 1, 4)], [])


def test_each_day_of_a_lesson_gets_its_own_sheets_and_the_worksheet_once():
    every = ["warm_up", "teacher_guide", "worksheet", "student_slides", "quiz_test"]
    assert plan_ahead.planned_materials(every, "lesson", True) == [
        "warm_up", "teacher_guide", "worksheet", "student_slides", "exit_ticket"]
    assert plan_ahead.planned_materials(every, "lesson", False) == ["warm_up", "teacher_guide", "exit_ticket"]
    assert plan_ahead.planned_materials(every, "assessment", True) == ["warm_up", "quiz_test"]
    assert plan_ahead.planned_materials(["worksheet"], "lesson", True) == ["worksheet"]


def test_a_lesson_that_began_in_a_built_week_is_not_given_a_second_worksheet():
    def day(lesson, number, sheet_made=False):
        return {"day": "mon", "pacing_lesson": {"lesson_id": lesson, "period_number": number,
                                                **({"sheet_made": True} if sheet_made else {})}, "standards": ["5.NF.1"]}

    kinds = lambda out: [[o["output_template_id"] for o in d["work_orders"]] for d in out]
    out = day_shape.settle_materials([day("a", 3, True), day("b", 1)], ["worksheet", "quiz_test"])
    assert kinds(out) == [["exit_ticket"], ["worksheet", "exit_ticket"]]
    # A week of nothing but a lesson going on gets no worksheet of its own either.
    assert kinds(day_shape.settle_materials([day("a", 3, True), day("a", 4, True)], ["worksheet", "quiz_test"])) == [
        ["exit_ticket"], ["exit_ticket"]]
    # Its day 1 was never built with Lulia: the week's first day of it has the worksheet, as before.
    assert kinds(day_shape.settle_materials([day("a", 3)], ["worksheet", "quiz_test"])) == [["worksheet", "exit_ticket"]]


def test_lulia_s_lessons_are_held_to_what_a_plan_can_hold():
    raw = [{"title": "  Add  unlike   fractions ", "days": 9, "standards": ["5.nf.1", "9.ZZ.9", "5.NF.1"]},
           {"title": "Quiz", "days": 1, "kind": "Assessment", "standards": []},
           {"title": "", "days": 2}, {"title": "Bad days", "days": True}, {"title": "Zero", "days": 0}, "not a lesson"]
    out = plan_ahead.clean_lessons(raw, ["5.NF.1", "5.NF.2"])
    assert [(l["title"], l["days"], l["standards"], l["kind"]) for l in out] == [
        ("Add unlike fractions", 5, ["5.NF.1"], "lesson"), ("Quiz", 1, [], "assessment"), ("Zero", 1, [], "lesson")]
    assert out[0]["objective"] == "Add unlike fractions"
    assert len(plan_ahead.clean_lessons([{"title": f"L{i}", "days": 1} for i in range(60)], [])) == 40


def test_the_sentence_after_a_change_says_what_moved():
    moved = [{"lesson_id": "x", "title": "Add", "from": ["2026-12-07"], "to": ["2026-12-07"]},
             {"lesson_id": "y", "title": "Sub", "from": ["2026-12-09"], "to": ["2026-12-10"]},
             {"lesson_id": "z", "title": "Games", "from": ["2026-12-18"], "to": ["2026-12-21"]}]
    said = plan_ahead._moved_text("Add", 3, moved, "x", "2026-12-18")
    assert said == "Add has 3 days now. 2 lessons after it move later. Games now ends past this plan (Mon Dec 21)."
    assert plan_ahead._moved_text("Add", 1, [], "x", None) == "Add has 1 day now."


# ---------------------------------------------------------------------------
# The API
# ---------------------------------------------------------------------------
def _board(client, class_id, weeks=3, today="2026-11-30", monday=WEEK):
    r = client.get("/api/v1/next-week/ahead", params={"class_id": class_id, "week_start": monday, "weeks": weeks,
                                                       "today": today})
    assert r.status_code == 200, r.text
    return r.json()


def _cells(board):
    return {day["date"]: day for week in board["weeks"] for day in week["days"]}


def test_the_board_shows_each_lesson_across_its_days_with_its_sheets():
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-board")
    client = _client(headers)
    board = _board(client, class_id)
    assert board["has_plan"] is True and board["kind"] == "daily"
    assert [w["monday"] for w in board["weeks"]] == ["2026-11-30", "2026-12-07", "2026-12-14"]
    assert (board["through"], board["teaching_days"]) == ("2026-12-18", 15)
    cells = _cells(board)
    adding = (cells["2026-12-01"], cells["2026-12-02"])
    assert [(c["lesson_id"], c["number"], c["of"]) for c in adding] == [(ids[ADDING], 1, 2), (ids[ADDING], 2, 2)]
    assert adding[0]["materials"] == ["worksheet", "exit_ticket"] and adding[1]["materials"] == ["exit_ticket"]
    assert cells["2026-12-15"]["kind"] == "assessment" and cells["2026-12-15"]["materials"] == ["quiz_test"]
    assert cells["2026-12-17"].get("empty") is True
    lesson = next(l for l in board["lessons"] if l["lesson_id"] == ids[ADD_MIXED])
    assert (lesson["total"], lesson["change"], lesson["can_change"]) == (2, 0, True)
    assert [d["date"] for d in lesson["days"]] == ["2026-12-07", "2026-12-08"]
    # A week with no school is passed over and shown as a break.
    from tests.test_print_for_class import _sql
    for i in range(5):
        _sql("INSERT INTO school_calendar (teacher_id, date, day_type, label, school_year) VALUES (%s, %s, 'holiday', 'Winter break', '2026-2027')",
             teacher["teacher_id"], date(2026, 12, 21) + timedelta(days=i))
    later = _board(client, class_id, weeks=2, monday="2026-12-14", today="2026-12-14")
    assert [w["monday"] for w in later["weeks"]] == ["2026-12-14", "2026-12-28"]
    assert later["breaks"] == [{"after": 0, "from": "2026-12-21", "to": "2026-12-25", "label": "Winter break"}]


def test_a_lesson_gains_and_loses_days_and_the_week_s_plan_follows(monkeypatch):
    _today(monkeypatch, date(2026, 12, 2))
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-length")
    client = _client(headers)

    def change(key, step):
        return client.put("/api/v1/next-week/lesson-days", json={
            "class_id": class_id, "lesson_id": ids[key], "step": step, "week_start": WEEK, "weeks": 3})

    r = change(ADD_MIXED, 1)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["said"].startswith("Add mixed numbers has 3 days now.") and "after it move later" in body["said"]
    cells = _cells(body)
    assert (cells["2026-12-09"]["lesson_id"], cells["2026-12-09"]["number"], cells["2026-12-09"]["of"]) == (ids[ADD_MIXED], 3, 3)
    assert cells["2026-12-17"]["lesson_id"] == ids[GAMES]
    assert next(l for l in body["lessons"] if l["lesson_id"] == ids[ADD_MIXED])["change"] == 1

    # Next Week plans the week from the same lessons.
    days = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2026-12-07"}).json()
    assert [d["lesson_id"] for d in days["pacing"]["days"]] == [ids[ADD_MIXED]] * 3 + [ids[SUB_MIXED]] * 2

    assert change(ADD_MIXED, -1).status_code == 200
    from tests.test_print_for_class import _sql
    assert _sql("SELECT COUNT(*) AS n FROM class_lesson_days WHERE class_id = %s", class_id)[0][0] == 0
    refused = change(BORROWING, -1)
    assert refused.status_code == 409 and "at least one day" in refused.json()["detail"]
    gone = client.put("/api/v1/next-week/lesson-days", json={
        "class_id": class_id, "lesson_id": "nope", "step": 1, "week_start": WEEK, "weeks": 3})
    assert gone.status_code == 404


def test_a_change_that_would_move_a_built_day_is_refused(monkeypatch):
    _today(monkeypatch, date(2026, 12, 2))
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-built")
    client = _client(headers)
    _plan(teacher, class_id, WEEK, [
        {"day": "thu", "date": "2026-12-03", "title": "Ribbon", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}},
        {"day": "fri", "date": "2026-12-04", "title": "Recipes", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}}])
    _plan(teacher, class_id, "2026-12-14", [
        {"day": "mon", "date": "2026-12-14", "title": "Review", "pacing_lesson": {"lesson_id": ids[REVIEW]}},
        {"day": "tue", "date": "2026-12-15", "title": "Test", "pacing_lesson": {"lesson_id": ids[TEST]}}])

    def change(key, step):
        return client.put("/api/v1/next-week/lesson-days", json={
            "class_id": class_id, "lesson_id": ids[key], "step": step, "week_start": WEEK, "weeks": 3})

    board = _board(client, class_id, today="2026-12-02")
    subtracting = next(l for l in board["lessons"] if l["lesson_id"] == ids[SUBTRACTING])
    assert subtracting["can_change"] is False and "check-in" in subtracting["why_not"]
    assert change(SUBTRACTING, 1).status_code == 409
    # A lesson in a week not built yet may not push a lesson out of a week that is.
    refused = change(ADD_MIXED, 1)
    assert refused.status_code == 409 and "Dec 14" in refused.json()["detail"]
    # A built week shows what was built.
    cells = _cells(board)
    assert cells["2026-12-03"]["built"] is True and cells["2026-12-03"]["heading"] == "Ribbon"
    assert [w["state"] for w in board["weeks"]] == ["made", None, "made"]


def test_answering_the_check_in_starts_the_next_week_when_the_class_plans_ahead(monkeypatch):
    from src.lms_agents.inngest.client import inngest_client
    sent = []
    monkeypatch.setattr(inngest_client, "send_sync", lambda event: sent.append(event))
    _today(monkeypatch, date(2026, 12, 3))
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-auto")
    client = _client(headers)
    _plan(teacher, class_id, WEEK, [
        {"day": "thu", "date": "2026-12-03", "title": "Ribbon", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}}])

    def answer():
        r = client.put("/api/v1/next-week/recap", json={"class_id": class_id, "week_start": WEEK, "lessons": [
            {"lesson_id": ids[key], "outcome": "done"} for key in (COMMON, ADDING, SUBTRACTING)]})
        assert r.status_code == 200, r.text
        return r.json()

    assert answer()["making"] is None and not sent                          # not planning ahead
    r = client.put("/api/v1/next-week/plan-ahead", json={"class_id": class_id, "week_start": WEEK, "weeks": 3, "auto": True})
    assert r.status_code == 200, r.text
    assert r.json()["settings"] == {"weeks": 3, "auto": True, "through": "2026-12-18", "last": None}
    assert answer()["making"] == "2026-12-07"
    assert sent[-1].name == plan_ahead.EVENT and sent[-1].data["week_start"] == "2026-12-07"
    assert _board(client, class_id, today="2026-12-03")["settings"]["last"]["status"] == "started"
    # A week that already has a plan is never made again.
    _plan(teacher, class_id, "2026-12-07", [], status="suggested")
    assert answer()["making"] is None and len(sent) == 1
    # Asking for a week by hand is refused for a planned week.
    asked = client.post("/api/v1/next-week/plan-ahead/build", json={"class_id": class_id, "week_start": "2026-12-07"})
    assert asked.status_code == 409


def test_the_runner_says_why_it_could_not_make_a_week():
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-runner")
    _plan(teacher, class_id, WEEK, [])
    assert plan_ahead.build_week(class_id, teacher["teacher_id"], date(2026, 11, 30)) == {"error": "That week is already planned."}
    assert "No lessons" in plan_ahead.build_week(class_id, teacher["teacher_id"], date(2027, 3, 1))["error"]
    plan_ahead.record(class_id, teacher["teacher_id"], date(2026, 12, 7), "failed", "Lulia couldn't plan that week.")
    board = _board(_client(headers), class_id)
    assert board["settings"]["last"]["status"] == "failed" and board["settings"]["last"]["week"] == "2026-12-07"


def test_a_week_whose_sheets_could_not_start_says_so_in_plain_words(monkeypatch):
    import asyncio

    from src.lms_agents.routers import plans

    async def broken(plan_id, *, teacher_id):
        raise RuntimeError("connection pool exhausted")

    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-approve")
    ours = _plan(teacher, class_id, "2026-12-07", [], status="suggested")
    monkeypatch.setattr(plans, "start_plan_generation", broken)
    got = asyncio.run(plan_ahead.approve_week(class_id, teacher["teacher_id"], date(2026, 12, 7), ours))
    assert got == {"error": plan_ahead.NOT_STARTED, "detail": "connection pool exhausted"}
    plan_ahead.record(class_id, teacher["teacher_id"], date(2026, 12, 7), "failed", got["error"], ours, detail=got["detail"])
    last = _board(_client(headers), class_id)["settings"]["last"]
    assert last["message"] == plan_ahead.NOT_STARTED and last["detail"] == "connection pool exhausted"
    # A week the teacher planned meanwhile is left alone, and nothing is started.
    _plan(teacher, class_id, "2026-12-07", [], status="approved")
    got = asyncio.run(plan_ahead.approve_week(class_id, teacher["teacher_id"], date(2026, 12, 7), ours))
    assert got == {"error": plan_ahead.NOT_OURS}


def test_lulia_never_approves_a_week_the_teacher_built_meanwhile():
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-race")
    ours = _plan(teacher, class_id, "2026-12-07", [], status="suggested")
    assert plan_ahead.still_ours(class_id=class_id, teacher_id=teacher["teacher_id"], monday=date(2026, 12, 7), plan_id=ours)
    _plan(teacher, class_id, "2026-12-07", [], status="approved")
    assert not plan_ahead.still_ours(class_id=class_id, teacher_id=teacher["teacher_id"], monday=date(2026, 12, 7), plan_id=ours)


def test_the_job_is_registered():
    from src.lms_agents.inngest.functions import all_functions, plan_ahead_week
    assert plan_ahead_week in all_functions


# ---------------------------------------------------------------------------
# A class with no calendar
# ---------------------------------------------------------------------------
class _Model:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = self.replies.pop(0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=None, model=kwargs.get("model"))


def test_lulia_suggests_lessons_and_their_days_and_they_become_the_plan(monkeypatch):
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register
    from src.lms_agents.tools import week_focus
    _today(monkeypatch, date(2026, 12, 2))      # the week of 2026-12-07 is still ahead, as when this was written
    teacher = _register("plan-ahead-lulia")
    class_id = _new_class(teacher)
    client = _client(_auth(teacher))
    assert _board(client, class_id)["has_plan"] is False

    monkeypatch.setattr(week_focus, "resolve_focus", lambda *a, **k: {"unit_name": "Fractions", "standards": [
        {"code": "5.NF.1", "description": "Add unlike fractions."}, {"code": "5.NF.2", "description": "Word problems."}]})
    model = _Model("not json", json.dumps({"lessons": [
        {"title": "Add unlike fractions", "objective": "I can add fractions.", "days": 2, "standards": ["5.NF.1"]},
        {"title": "Quiz", "days": 1, "kind": "assessment", "standards": ["5.NF.1"]}]}))
    out = plan_ahead.suggest_lessons(class_id, teacher["teacher_id"], "u1", ["5.NF.1", "5.NF.2"], "", 10, client=model)
    assert (out["unit"], out["days"], out["missing"]) == ("Fractions", 3, ["5.NF.2"])
    assert len(model.calls) == 2 and "SCHOOL DAYS TO PLAN: 10" in model.calls[0]["messages"][0]["content"]

    # Codes this test database has no standards for are left off: the save checks every code (``save_pacing``).
    lessons = [dict(l, days=3 if i == 0 else l["days"], standards=[]) for i, l in enumerate(out["lessons"])]
    r = client.put("/api/v1/next-week/lessons", json={"class_id": class_id, "unit": out["unit"], "lessons": lessons,
                                                      "week_start": "2026-12-07", "weeks": 1})
    assert r.status_code == 200, r.text
    board = r.json()
    assert board["has_plan"] is True
    shown = [(d.get("title"), d.get("number"), d.get("of")) for d in board["weeks"][0]["days"]]
    assert shown[:4] == [("Add unlike fractions", 1, 3), ("Add unlike fractions", 2, 3), ("Add unlike fractions", 3, 3),
                         ("Quiz", 1, 1)]
    stored = _sql("SELECT map_data FROM class_pacing_maps WHERE class_id = %s ORDER BY revision DESC LIMIT 1", class_id)[0][0]
    assert stored["lulia_source"] == {"made": True}
    # Saved again, Lulia's lessons replace the ones before.
    again = client.put("/api/v1/next-week/lessons", json={"class_id": class_id, "unit": "Fractions", "lessons": lessons[:1],
                                                          "week_start": "2026-12-07", "weeks": 1})
    assert again.status_code == 200 and [d.get("title") for d in again.json()["weeks"][0]["days"]][3] is None


def test_lessons_are_never_saved_over_a_class_s_own_calendar():
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-own")
    r = _client(headers).put("/api/v1/next-week/lessons", json={
        "class_id": class_id, "unit": "Mine", "lessons": [{"title": "Anything", "days": 1}], "week_start": WEEK})
    assert r.status_code == 409 and "own calendar" in r.json()["detail"]


def test_the_calendar_shows_the_plan_s_lessons_on_the_days_not_built_yet(monkeypatch):
    monkeypatch.setattr("src.lms_agents.routers.teacher_calendar.date",
                        type("D", (date,), {"today": classmethod(lambda cls: date(2026, 12, 2))}))
    teacher, class_id, ids, headers = _class_with_a_calendar("plan-ahead-calendar")
    _plan(teacher, class_id, WEEK, [
        {"day": "thu", "date": "2026-12-03", "title": "Ribbon", "pacing_lesson": {"lesson_id": ids[SUBTRACTING]}}])
    r = _client(headers).get("/api/v1/teacher-calendar/days", params={"start": "2026-11-30", "end": "2026-12-18", "class_id": class_id})
    assert r.status_code == 200, r.text
    days = {day["date"]: day for day in r.json()["days"]}
    assert days["2026-12-03"]["lesson"]["title"] == "Ribbon" and days["2026-12-03"]["planned"] is None
    planned = days["2026-12-08"]["planned"]
    assert (planned["lesson_id"], planned["number"], planned["of"]) == (ids[ADD_MIXED], 2, 2)
    assert days["2026-12-15"]["planned"]["kind"] == "assessment"
    assert days["2026-12-17"]["planned"] is None
    # Without a class there is no plan to show.
    alone = _client(headers).get("/api/v1/teacher-calendar/days", params={"start": "2026-12-07", "end": "2026-12-11"}).json()
    assert all(day["planned"] is None for day in alone["days"])
