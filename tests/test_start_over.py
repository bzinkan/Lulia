"""Starting a built week over (Phase 111): the new week takes the old one's place when it is approved,
the days already taught stay, a sheet the teacher used stays, and the daily limits are per kind."""
from datetime import date
from uuid import uuid4

import pytest

from src.lms_agents.tools import launch_limits, week_replace

MON, TUE, WED, THU, FRI = "2031-03-03", "2031-03-04", "2031-03-05", "2031-03-06", "2031-03-07"
WEEK = date(2031, 3, 3)
DAYS = {"mon": MON, "tue": TUE, "wed": WED, "thu": THU, "fri": FRI}


def _plan_data(days, sheets, **extra):
    return {
        "daily_plans": [{"day": d, "date": DAYS[d], "title": f"Lesson {d}", "work_orders": []} for d in days],
        "practice": [{"day": "mon", "site": "ixl", "site_name": "IXL", "what": "Fractions"},
                     {"day": "wed", "site": "ixl", "site_name": "IXL", "what": "Decimals"}],
        "generation_progress": {
            "completed": len(sheets), "total": len(sheets),
            "assignments": [{"day": d, "assignment_id": a, "status": "complete", "title": a[:4]} for d, a in sheets],
            "materials": [{"day": d, "assignment_id": a} for d, a in sheets],
        },
        **extra,
    }


# ---------------------------------------------------------------------------
# Rules with no database
# ---------------------------------------------------------------------------
def test_the_days_from_the_chosen_one_on_leave_the_plan_and_are_kept_aside():
    data = _plan_data(["mon", "tue", "wed", "thu"], [("mon", "a1"), ("wed", "a2"), ("thu", "a3")])
    out = week_replace.trimmed(data, WEEK, date(2031, 3, 5), "new-plan")
    assert [d["day"] for d in out["daily_plans"]] == ["mon", "tue"]
    assert [line["what"] for line in out["practice"]] == ["Fractions"]
    progress = out["generation_progress"]
    assert [e["assignment_id"] for e in progress["assignments"]] == ["a1"] == [e["assignment_id"] for e in progress["materials"]]
    assert (progress["completed"], progress["total"]) == (1, 1)
    gone = out["replaced"][0]
    assert (gone["by"], gone["from"]) == ("new-plan", WED) and [d["day"] for d in gone["daily_plans"]] == ["wed", "thu"]
    assert [line["what"] for line in gone["practice"]] == ["Decimals"] and len(gone["materials"]) == 2
    assert [d["day"] for d in data["daily_plans"]] == ["mon", "tue", "wed", "thu"]         # the input is left alone


def test_a_plan_replaces_from_the_day_the_teacher_chose_else_from_its_own_first_day():
    assert week_replace.first_day(_plan_data(["wed", "thu"], [], replace_from=TUE), WEEK) == date(2031, 3, 4)
    assert week_replace.first_day(_plan_data(["wed", "thu"], []), WEEK) == date(2031, 3, 5)
    assert week_replace.first_day({}, WEEK) == WEEK


@pytest.mark.parametrize("sheet, why", [
    ({}, None), ({"papers": True, "printed": True}, "it has student papers"), ({"printed": True}, "you printed it"),
    ({"downloaded": True}, "you downloaded it"), ({"google": True}, "you saved it to Google"),
    ({"classroom": True}, "you sent it to Google Classroom"), ({"grades": True}, "it has grades"),
])
def test_a_used_sheet_says_how_it_was_used(sheet, why):
    assert week_replace.why_kept(sheet) == why


def test_packs_have_their_own_limit_and_never_count_against_create(monkeypatch):
    monkeypatch.delenv("LULIA_BILLING_ENABLED", raising=False)
    monkeypatch.delenv("CREATE_DAILY_FRESH_CAP", raising=False)
    monkeypatch.delenv("NEXT_WEEK_DAILY_PACK_CAP", raising=False)
    assert (launch_limits.fresh_cap(), launch_limits.pack_cap()) == (30, 10)
    assert "plan_id IS NULL" in launch_limits.FRESH_DRAFTS_TODAY_SQL
    monkeypatch.setattr(launch_limits, "packs_today", lambda tid, pid, conn=None: 9)
    assert launch_limits.check_pack_cap("t", "p") == 1
    monkeypatch.setattr(launch_limits, "packs_today", lambda tid, pid, conn=None: 10)
    with pytest.raises(launch_limits.DailyCapReached) as exc:
        launch_limits.check_pack_cap("t", "p")
    assert "10 weeks today" in str(exc.value) and "previews are kept" in str(exc.value)
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    assert launch_limits.check_pack_cap("t", "p") == -1


# ---------------------------------------------------------------------------
# With a database
# ---------------------------------------------------------------------------
@pytest.fixture()
def room(monkeypatch):
    """A class with a week built on Monday to Thursday, and the job runner stood in for."""
    from fastapi.testclient import TestClient
    from psycopg2.extras import Json
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    sent = []

    async def _send(event):
        sent.append(event)

    monkeypatch.setattr(inngest_client, "send", _send)
    teacher = _register("start-over")
    other = _register("start-over-other")
    class_id = _new_class(teacher)
    tid = teacher["teacher_id"]

    def sheet(title, day=None, plan=None, source=None, status="complete", template="worksheet", work_order=None, minutes=5):
        aid = str(uuid4())
        _sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, plan_id, title, output_template_id, output_format,
                                         status, assigned_date, version, source_assignment_id, work_order, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, 'html', %s, %s, %s, %s, %s, NOW() - make_interval(mins => %s))""",
             aid, class_id, tid, plan, title, template, status, day, 2 if source else 1, source, Json(work_order or {}), minutes)
        return aid

    def plan(status, days, sheets=(), minutes=10, week=MON, **extra):
        pid = str(uuid4())
        _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date,
                                          status, plan_data, created_at, approved_at)
                VALUES (%s, %s, %s, 'week', %s, %s, %s, %s, NOW() - make_interval(mins => %s),
                        CASE WHEN %s THEN NOW() - make_interval(mins => %s) END)""",
             pid, class_id, tid, Json(list(days)), week, status, Json(_plan_data(days, list(sheets), **extra)), minutes,
             status != "suggested", minutes)
        return pid

    old = plan("complete", [])
    made = {d: sheet(f"Sheet {d}", DAYS[d], old) for d in ("mon", "tue", "wed", "thu")}
    _sql("UPDATE lesson_plans SET plan_data = %s WHERE plan_id = %s",
         Json(_plan_data(["mon", "tue", "wed", "thu"], list(made.items()))), old)

    class Room:
        pass

    r = Room()
    r.client = TestClient(app, headers=_auth(teacher))
    r.stranger = TestClient(app, headers=_auth(other))
    r.sql, r.sheet, r.plan, r.class_id, r.tid, r.old, r.made, r.sent = _sql, sheet, plan, class_id, tid, old, made, sent

    def status(*ids):
        rows = dict(_sql("SELECT assignment_id::text, status FROM assignments WHERE assignment_id = ANY(%s::uuid[])", list(ids)))
        return [rows[i] for i in ids]

    def calendar():
        body = r.client.get("/api/v1/teacher-calendar/days", params={"class_id": class_id, "start": MON, "end": FRI}).json()
        return {d["date"]: ((d["lesson"] or {}).get("title"), sorted(m["title"] for m in d["materials"])) for d in body["days"]}

    r.status, r.calendar = status, calendar
    r.built = lambda c=None: (c or r.client).get("/api/v1/next-week/built-week", params={"class_id": class_id, "week_start": MON})
    r.approve = lambda pid, **body: r.client.put(f"/api/v1/next-week/{pid}/approve", json=body)
    r.latest = lambda: r.client.get("/api/v1/next-week/latest", params={"class_id": class_id, "week_start": MON}).json()
    return r


def _new_preview(room, days, **extra):
    data = {d: f"New {d}" for d in days}
    pid = room.plan("suggested", days, minutes=1, **extra)
    from psycopg2.extras import Json
    room.sql("UPDATE lesson_plans SET plan_data = plan_data || %s WHERE plan_id = %s", Json({
        "daily_plans": [{"day": d, "date": DAYS[d], "title": data[d], "work_orders": []} for d in days]}), pid)
    return pid


def test_nothing_changes_until_the_new_week_is_approved(room):
    new = _new_preview(room, ["mon", "tue", "wed", "thu"])
    assert room.calendar()[MON] == ("Lesson mon", ["Sheet mon"])
    assert room.status(*room.made.values()) == ["complete"] * 4
    answer = room.approve(new)                                       # a page that never asked the teacher
    assert answer.status_code == 409 and "already built this week" in answer.json()["error"]
    assert room.sent == [] and room.calendar()[MON] == ("Lesson mon", ["Sheet mon"])


def test_the_new_week_takes_the_place_of_the_old_one(room):
    edited = room.sheet("Sheet tue, easier", None, None, source=room.made["tue"])
    other_week = room.plan("complete", ["mon"], week="2031-03-10")
    loose = room.sheet("My own sheet", TUE)                          # not from the pack, so not the pack's to remove
    new = _new_preview(room, ["mon", "tue", "wed", "thu"])
    answer = room.approve(new, replace_built=True)
    assert answer.status_code == 200, answer.text
    assert answer.json()["replaced"] == {"lessons": 4, "sheets": 5, "kept": 0} and len(room.sent) == 1
    assert room.status(*room.made.values(), edited) == ["discarded"] * 5
    days = room.calendar()
    assert days[MON] == ("New mon", []) and days[TUE] == ("New tue", ["My own sheet"]) and days[THU] == ("New thu", [])
    assert room.sql("SELECT status FROM lesson_plans WHERE plan_id = %s", room.old) == [("discarded",)]
    assert room.sql("SELECT status FROM lesson_plans WHERE plan_id = %s", other_week) == [("complete",)]
    assert room.status(loose) == ["complete"] and room.latest()["plan"]["plan_id"] == new
    titles = [m["title"] for m in room.client.get(f"/api/v1/class-folders/{room.class_id}/materials").json()["items"]]
    assert titles == ["My own sheet"]


def test_days_already_taught_keep_their_lessons_and_sheets(room):
    new = _new_preview(room, ["wed", "thu", "fri"], replace_from=WED)
    assert room.approve(new, replace_built=True).json()["replaced"] == {"lessons": 2, "sheets": 2, "kept": 0}
    days = room.calendar()
    assert days[MON] == ("Lesson mon", ["Sheet mon"]) and days[TUE] == ("Lesson tue", ["Sheet tue"])
    assert days[WED] == ("New wed", []) and days[FRI] == ("New fri", [])
    status, data = room.sql("SELECT status, plan_data FROM lesson_plans WHERE plan_id = %s", room.old)[0]
    assert status == "complete" and [d["day"] for d in data["daily_plans"]] == ["mon", "tue"]
    assert set(data["replaced"][0]["sheets"]) == {room.made["wed"], room.made["thu"]}
    assert room.latest()["plan"]["plan_id"] == new


def test_a_dropped_day_leaves_the_calendar_too(room):
    new = _new_preview(room, ["mon", "tue"])                          # two days now, where four were built
    room.approve(new, replace_built=True)
    assert room.calendar()[WED] == (None, []) and room.calendar()[THU] == (None, [])


def test_sheets_the_teacher_used_stay_on_their_day_and_in_materials(room):
    printed, downloaded, saved, copy = room.made["mon"], room.made["tue"], room.made["wed"], room.sheet(
        "Sheet thu, harder", None, None, source=room.made["thu"])
    room.sql("INSERT INTO sheet_codes (code, assignment_id, teacher_id, class_id) VALUES (%s, %s, %s, %s)",
             uuid4().hex[:10], printed, room.tid, room.class_id)
    for aid, kind in ((downloaded, "docx"), (saved, "drive_save"), (copy, "pdf")):
        room.sql("INSERT INTO assignment_events (assignment_id, teacher_id, kind) VALUES (%s, %s, %s)", aid, room.tid, kind)
    room.sql("INSERT INTO assignment_events (assignment_id, teacher_id, kind) VALUES (%s, %s, 'key_check')",
             room.made["thu"], room.tid)                              # checking a key is not using a sheet

    days = {d["date"]: d for d in room.built().json()["days"]}
    assert [(d["keep"][0]["why"], d["remove"]) for d in (days[MON], days[TUE], days[WED])] == [
        ("you printed it", []), ("you downloaded it", []), ("you saved it to Google", [])]
    assert [s["title"] for s in days[THU]["remove"]] == ["Sheet thu"] and days[THU]["keep"][0]["title"] == "Sheet thu, harder"

    new = _new_preview(room, ["mon", "tue", "wed", "thu"])
    assert room.approve(new, replace_built=True).json()["replaced"] == {"lessons": 4, "sheets": 1, "kept": 4}
    shown = room.calendar()
    assert [shown[d] for d in (MON, TUE, WED, THU)] == [
        ("New mon", ["Sheet mon"]), ("New tue", ["Sheet tue"]), ("New wed", ["Sheet wed"]), ("New thu", ["Sheet thu, harder"])]


def test_a_sheet_still_being_made_stops_the_swap_and_an_abandoned_one_does_not(room):
    making = room.sheet("Generating…", FRI, room.old, status="generating", minutes=2)
    new = _new_preview(room, ["mon", "tue", "wed", "thu", "fri"])
    assert room.built().json()["busy"] is True
    answer = room.approve(new, replace_built=True)
    assert answer.status_code == 409 and "still making sheets" in answer.json()["error"]
    assert room.status(*room.made.values()) == ["complete"] * 4 and room.sent == []
    room.sql("UPDATE assignments SET created_at = NOW() - INTERVAL '3 hours' WHERE assignment_id = %s", making)
    assert room.approve(new, replace_built=True).status_code == 200 and room.status(making) == ["discarded"]


def test_a_failure_to_start_puts_everything_back(room, monkeypatch):
    from src.lms_agents.inngest.client import inngest_client

    async def _broken(event):
        raise RuntimeError("no job runner")

    monkeypatch.setattr(inngest_client, "send", _broken)
    new = _new_preview(room, ["mon", "tue", "wed", "thu"])
    assert room.approve(new, replace_built=True).status_code == 500
    assert room.status(*room.made.values()) == ["complete"] * 4 and room.calendar()[MON] == ("Lesson mon", ["Sheet mon"])
    assert room.sql("SELECT status, approved_at FROM lesson_plans WHERE plan_id = %s", new) == [("suggested", None)]


def test_keeping_the_built_week_drops_only_the_previews(room):
    _new_preview(room, ["mon", "tue"])
    _new_preview(room, ["wed"])
    assert room.latest()["plan"]["status"] == "suggested"
    body = {"class_id": room.class_id, "week_start": MON}
    assert room.stranger.post("/api/v1/next-week/keep-built", json=body).status_code in (403, 404)
    assert room.client.post("/api/v1/next-week/keep-built", json=body).json() == {"dropped": 2}
    back = room.latest()
    assert back["plan"]["plan_id"] == room.old and len(back["pack"]["assignments"]) == 4
    # A week nobody built keeps its preview.
    room.sql("UPDATE lesson_plans SET status = 'suggested' WHERE plan_id = %s", room.old)
    assert room.client.post("/api/v1/next-week/keep-built", json=body).json() == {"dropped": 0}


def test_a_replaced_week_cannot_be_approved_or_brought_back(room):
    from src.lms_agents.crews.planning_crew import finalize_plan, replace_plan_progress_assignment
    room.approve(_new_preview(room, ["mon", "tue", "wed", "thu"]), replace_built=True)
    answer = room.approve(room.old, replace_built=True)
    assert answer.status_code == 409 and "was replaced" in answer.json()["error"]
    assert replace_plan_progress_assignment(room.old, room.made["mon"], str(uuid4()), "refine") is False
    finalize_plan(room.old)                                           # a job that was still watching it
    assert room.sql("SELECT status FROM lesson_plans WHERE plan_id = %s", room.old) == [("discarded",)]


def test_a_first_build_needs_no_question_and_another_teacher_sees_nothing(room):
    assert room.built(room.stranger).status_code in (403, 404)
    assert room.built().json()["built"] is True
    later = room.plan("suggested", ["mon"], week="2031-03-17")
    assert "replaced" not in room.approve(later).json()
    # Days nobody built yet can be added to a week with no question either.
    friday = _new_preview(room, ["fri"])
    assert "replaced" not in room.approve(friday).json() and room.status(*room.made.values()) == ["complete"] * 4


def test_the_preview_covers_only_the_days_being_replaced(room, monkeypatch):
    from src.lms_agents.routers import next_week
    asked = {}

    def planner(**kw):
        asked.update(kw)
        return {"plan_id": room.plan("suggested", kw["selected_days"], minutes=0), "daily_plans": []}

    monkeypatch.setattr(next_week, "run_planner", planner)
    body = {"class_id": room.class_id, "week_start": MON, "days": 5, "note": "Hands-on this week", "replace_from": WED}
    out = room.client.post("/api/v1/next-week/preview", json=body)
    assert out.status_code == 200, out.text
    assert asked["selected_days"] == ["wed", "thu", "fri"] and out.json()["replace_from"] == WED
    assert room.latest()["plan"]["replace_from"] == WED
    assert room.client.post("/api/v1/next-week/preview", json={**body, "replace_from": "2031-03-12"}).status_code == 400
    assert room.client.post("/api/v1/next-week/preview", json={**body, "days": 2}).status_code == 400


def test_a_week_nobody_built_can_start_on_wednesday(room, monkeypatch):
    """Phase 138: planning on Tuesday evening, the teacher starts next week on Wednesday. Three teaching days are
    Wednesday to Friday, and with nothing built there is nothing to ask or replace."""
    from src.lms_agents.routers import next_week
    asked = {}

    def planner(**kw):
        asked.update(kw)
        return {"plan_id": room.plan("suggested", kw["selected_days"], minutes=0, week=kw["week_start_date"]), "daily_plans": []}

    monkeypatch.setattr(next_week, "run_planner", planner)
    later, wednesday = "2031-03-10", "2031-03-12"
    body = {"class_id": room.class_id, "week_start": later, "days": 5, "note": "Ecosystems", "replace_from": wednesday}
    out = room.client.post("/api/v1/next-week/preview", json=body)
    assert out.status_code == 200, out.text
    assert asked["selected_days"] == ["wed", "thu", "fri"] and out.json()["replace_from"] == wednesday
    out = room.client.post("/api/v1/next-week/preview", json={**body, "days": 4})       # two days from Wednesday
    assert out.status_code == 200 and asked["selected_days"] == ["wed", "thu"]
    approved = room.approve(out.json()["plan_id"])
    assert approved.status_code == 200, approved.text
    assert "replaced" not in approved.json() and room.status(*room.made.values()) == ["complete"] * 4


def test_ten_weeks_a_day_then_a_plain_message(room, monkeypatch):
    monkeypatch.setenv("NEXT_WEEK_DAILY_PACK_CAP", "1")
    room.plan("complete", [], minutes=0)                                # today's first, even just after midnight
    late = room.plan("suggested", ["mon"], week="2031-03-17")
    answer = room.approve(late)
    assert answer.status_code == 429 and "free-launch limit" in answer.json()["error"]
    assert room.sql("SELECT status FROM lesson_plans WHERE plan_id = %s", late) == [("suggested",)] and room.sent == []
    # A pack's sheets never use up Create.
    assert launch_limits.fresh_drafts_today(room.tid) == 0
    room.sheet("From Create", minutes=0)
    assert launch_limits.fresh_drafts_today(room.tid) == 1


def test_student_slides_say_so_on_the_calendar_and_in_the_folder(room):
    slides = room.sheet("Fraction slides", FRI, room.old, work_order={"delivery": "student_slides"})
    room.sheet("Fraction slides, again", None, None, source=slides)    # a Regenerate from before this was carried
    friday = next(d for d in room.client.get("/api/v1/teacher-calendar/days", params={
        "class_id": room.class_id, "start": MON, "end": FRI}).json()["days"] if d["date"] == FRI)
    assert [(m["title"], m["delivery"]) for m in friday["materials"]] == [("Fraction slides, again", "student_slides")]
    items = {m["title"]: m for m in room.client.get(f"/api/v1/class-folders/{room.class_id}/materials").json()["items"]}
    assert (items["Fraction slides, again"]["delivery"], items["Fraction slides, again"]["kind"]) == ("student_slides", "slides")
    assert (items["Sheet mon"]["delivery"], items["Sheet mon"]["kind"]) == (None, "sheet")


def test_a_regenerated_student_slide_set_is_still_student_slides():
    from src.lms_agents.routers.assignments import build_revision_work_order
    row = {"assignment_id": str(uuid4()), "teacher_id": str(uuid4()), "work_order": {"delivery": "student_slides", "topic": "x"}}
    assert build_revision_work_order(row, "regenerate")["delivery"] == "student_slides"
    assert "delivery" not in build_revision_work_order({**row, "work_order": {"topic": "x"}}, "regenerate")
