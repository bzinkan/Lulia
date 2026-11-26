"""A teacher's month-grid planner in Drive gives days off and dated lessons, read by code (Phase 80)."""
import asyncio
from datetime import date

import httpx

from src.lms_agents.tools import calendar_grid, pacing_week, teacher_dna
from src.lms_agents.tools import google_integration_sync as sync

# The shape Google Drive's markdown export gives a Doc of month tables: a bold month
# label, a weekday header, bold date rows, rows of words under each date, a cell the
# export broke across two lines, links and escaped characters.
PLANNER = """# 2026-27 Planner

**November 2026**

| SUN | MON | TUE | WED | THU | FRI | SAT |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **1** | **2** | **3** | **4** | **5** | **6** | **7** |
|  | No School | Mod 4 L1 | Add & subtract decimals | L2 multiply decimals | Quiz quiz trade |  |
|  |  | [Decimal song](https://example.test/song) | Pg.
25 \\#1- \\#3 |  |  |  |
| **22** | **23** | **24** | **25** | **26** | **27** | **28** |
|  | L4 decimal division | Brain break then review | No School | [Thanksgiving Day](https://example.test/t) | No School |  |
| **29** | **30** | **1** | **2** | **3** | **4** | **5** |
| Mod 5 | Ratios intro | L1 rates | review | Test Mod 5 | PD |  |

**December 2026**

| SUNDAY | MONDAY | TUESDAY | WEDNESDAY | THURSDAY | FRIDAY | SATURDAY |
| ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| **29** | **30** | **1** | **2** | **3** | **4** | **5** |
| **6** | **7** | **8** | **9** | **10** | **11** | **12** |
|  | Go over test | Test corrections | Half day | Early dismissal | L3 tables |  |
|  |  |  |  | L2 ratios |  |  |
| **20** | **21** | **22** | **23** | **24** | **25** | **26** |
|  | Winter Break | Winter Break |  |  | Christmas |  |
"""


def test_the_grid_reads_each_days_box_including_broken_cells_and_next_month_dates():
    days = calendar_grid.calendar_days(PLANNER)
    assert days[date(2026, 11, 3)] == ["Mod 4 L1", "Decimal song"]
    assert days[date(2026, 11, 4)] == ["Add & subtract decimals", "Pg. 25 #1- #3"]
    assert days[date(2026, 11, 26)] == ["Thanksgiving Day"]
    assert days[date(2026, 12, 1)] == ["L1 rates"]          # a December date in November's table
    assert days[date(2026, 11, 29)] == ["Mod 5"]            # a Sunday note is kept for the module
    assert days[date(2026, 12, 10)] == ["Early dismissal", "L2 ratios"]
    assert date(2026, 12, 24) not in days


def test_days_off_come_from_the_boxes_with_no_model_and_never_from_a_lesson():
    off = {row["date"]: (row["day_type"], row["label"]) for row in calendar_grid.days_off(calendar_grid.calendar_days(PLANNER))}
    assert off == {
        "2026-11-02": ("no_school", "No School"), "2026-11-25": ("no_school", "No School"),
        "2026-11-26": ("holiday", "Thanksgiving Day"), "2026-11-27": ("no_school", "No School"),
        "2026-12-04": ("professional_development", "PD"), "2026-12-09": ("half_day", "Half day"),
        "2026-12-10": ("half_day", "Early dismissal"), "2026-12-21": ("break", "Winter Break"),
        "2026-12-22": ("break", "Winter Break"), "2026-12-25": ("holiday", "Christmas"),
    }
    assert calendar_grid.off_line("Brain break then review") is None
    assert calendar_grid.off_line("M L King Day") == "holiday"
    assert calendar_grid.off_line("Spring break - no school") == "break"


def test_dated_lessons_follow_the_module_the_planner_names():
    pacing = calendar_grid.dated_pacing(calendar_grid.calendar_days(PLANNER))
    assert pacing["errors"] == []
    units = {unit["name"]: unit["lessons"] for unit in pacing["units"]}
    assert list(units) == ["Module 4", "Module 5"]
    assert [lesson["planned_date"] for lesson in units["Module 4"]] == [
        "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-23", "2026-11-24"]
    assert units["Module 4"][0]["title"] == "Mod 4 L1 · Decimal song"
    module5 = {lesson["planned_date"]: lesson for lesson in units["Module 5"]}
    assert "2026-12-04" not in module5 and "2026-12-09" not in module5     # PD, and a half day with no lesson
    assert module5["2026-12-10"]["title"] == "L2 ratios"                     # a half day keeps its lesson
    assert module5["2026-12-03"]["kind"] == "assessment"                     # "Test Mod 5"
    assert {module5[day]["kind"] for day in ("2026-12-07", "2026-12-08")} == {"lesson"}   # going over a test
    assert units["Module 4"][3]["kind"] == "lesson"                          # "Quiz quiz trade" is an activity
    # Each lesson passes the pacing map's own checks.
    from src.lms_agents.tools.class_pacing import _lesson
    assert all(_lesson(lesson)["planned_date"] for lesson in units["Module 5"])


def test_a_few_dated_boxes_are_not_a_planner_and_a_doc_table_can_be_a_pacing_guide():
    assert calendar_grid.read_planner("**May 2027**\n\n| SUN | MON | TUE | WED | THU | FRI | SAT |\n"
                                      "| **2** | **3** | **4** | **5** | **6** | **7** | **8** |\n"
                                      "|  | Field day |  |  |  |  |  |\n") is None
    doc = ("# Pacing\n\n| Module | Lesson | Days | Standards |\n| --- | --- | --- | --- |\n"
           "| Module 3: Ratios | Ratio language | 2 | 6.RP.1 |\n|  | Unit rates | 1 | 6.RP.2 |\n")
    pacing = sync.drive_signals(doc)["pacing"]
    assert [lesson["title"] for lesson in pacing["units"][0]["lessons"]] == ["Ratio language", "Unit rates"]
    assert "id" not in pacing["units"][0]


def test_a_drive_planner_offers_days_off_and_dated_pacing_and_keeps_no_text(monkeypatch):
    class Drive:
        async def json(self, method, url, params):
            return {"id": "plan", "name": "26- 27 Calendar", "mimeType": sync.DRIVE_DOC, "version": "9"}

        async def request(self, method, url, params):
            return httpx.Response(200, text=PLANNER)

    def no_model(*_args):
        raise AssertionError("a month-grid planner is read without a model")

    monkeypatch.setattr(sync, "_drive_calendar", no_model)
    source = {"external_id": "plan", "teacher_id": "t", "version": None, "data": {}, "directly_selected": True}
    item, data, recs = asyncio.run(sync._read_drive(Drive(), source))
    assert "_text" not in data
    assert data["calendar"]["school_year"] == "2026-2027" and len(data["calendar"]["entries"]) == 10
    assert data["planner"] == {"days": 24, "lessons": 14, "days_off": 10}
    assert data["changes"] == {"pacing": {"before": 0, "after": 14}}
    assert [rec["kind"] for rec in recs] == ["calendar"] and "10 days off" in recs[0]["detail"]
    lessons = [lesson for unit in data["pacing"]["units"] for lesson in unit["lessons"]]
    assert all(lesson["planned_date"] for lesson in lessons)
    # Read again unchanged: no new card and no change.
    source.update(data=data, version=None)
    _, again_data, again = asyncio.run(sync._read_drive(Drive(), source))
    assert again == [] and "changes" not in again_data


def test_drive_lesson_words_reach_the_planner_only_with_names_hidden():
    from src.lms_agents.tools import class_pacing
    lesson = class_pacing._lesson({"id": "l", "title": "L2 graph polygons with Ava", "objective": "Ava leads",
                                   "periods": 1, "source": "google_drive"})
    lesson.update(status="pending", periods_taught=0)
    options = pacing_week.pacing_options({"revision": 1, "program": "Calendar", "edition": "Google Drive",
                                          "units": [{"name": "Module 11", "lessons": [lesson]}]}, [date(2026, 12, 2)])
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    hide = lambda text: text.replace("Ava", "STUDENT_1_1")  # noqa: E731
    shown = pacing_week.pacing_model_days(refs, hide, drive_text=True)["wed"]
    assert shown["title"] == "L2 graph polygons with STUDENT_1_1" and "Ava" not in repr(shown)
    kept_out = pacing_week.pacing_model_days(refs, hide)["wed"]
    assert kept_out["title"] == "Scheduled standards practice" and "polygons" not in repr(kept_out)


def test_what_lulia_learned_names_each_linked_google_source():
    line = teacher_dna._google_line
    assert line({"provider": "drive", "name": "26- 27 Calendar", "lessons": 57, "dated": True, "days_off": 9,
                 "passages": 0}) == ("Google Drive: “26- 27 Calendar” gave Lulia 57 dated lessons for your pacing "
                                     "and 9 days off for your Calendar.")
    assert line({"provider": "drive", "name": "Unit 3 plans", "passages": 4}) == (
        "Google Drive: “Unit 3 plans” gave Lulia lesson plans it follows when it makes sheets.")
    assert "could not be read" in line({"provider": "drive", "name": "Scan.pdf", "error": "unreadable_pdf"})
    assert "found no lessons" in line({"provider": "drive", "name": "Guide", "last_success_at": "x"})
    assert line({"provider": "classroom", "name": "6th Math"}).startswith("Google Classroom: “6th Math” is linked")
    assert teacher_dna._headline({"grade_level": "6", "subject": "Mathematics"},
                                 {"sources_total": 0, "google_sources": 2}, {}) == (
        "Lulia knows this Grade 6 Mathematics class from 2 linked Google sources.")


def test_the_class_summary_builds_itself_and_follows_new_drive_reads(monkeypatch):
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("drive-planner-dna")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    first = client.get(f"/api/v1/classes/{class_id}/dna")
    assert first.status_code == 200, first.text
    assert first.json()["summary_json"]["headline"].startswith("Upload a pacing guide")

    pacing = calendar_grid.dated_pacing(calendar_grid.calendar_days(PLANNER))
    calendar = {"school_year": "2026-2027", "entries": calendar_grid.days_off(calendar_grid.calendar_days(PLANNER))}
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, version,
                                                    data, last_success_at)
            VALUES (gen_random_uuid(), %s, 'drive', %s, 'plan', '26- 27 Calendar', 'https://docs.google.com/x', '9', %s,
                    NOW() + interval '1 second')""",
         teacher["teacher_id"], class_id, Json({"pacing": pacing, "calendar": calendar}))
    summary = client.get(f"/api/v1/classes/{class_id}/dna").json()["summary_json"]
    assert summary["headline"].endswith("from 1 linked Google source.")
    assert ("Google Drive: “26- 27 Calendar” gave Lulia 14 dated lessons for your pacing and 10 days off for your Calendar."
            in summary["what_lulia_learned"])
    assert "Use my pacing guide" in summary["next_best_action"]

    # A summary the teacher edited stays as they left it.
    client.put(f"/api/v1/classes/{class_id}/dna", json={"edits": {"headline": "My own words"}})
    _sql("UPDATE google_integration_sources SET last_success_at = NOW() + interval '1 minute' WHERE class_id = %s", class_id)
    assert client.get(f"/api/v1/classes/{class_id}/dna").json()["summary_json"]["headline"] == "My own words"
