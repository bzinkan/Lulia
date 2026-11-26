"""A pacing guide with one row a unit names a calendar's modules; Next Week recommends the week (Phase 81)."""
from datetime import date

from src.lms_agents.tools import calendar_grid, class_pacing, pacing_week, teacher_dna, unit_guide
from src.lms_agents.tools import google_integration_sync as sync
from tests.test_drive_planner import PLANNER

# The layout of a teacher's unit guide exported as CSV: a title row, a header naming
# the unit number, name and lesson count, two day columns, two month columns and an
# unnamed note column, rows out of number order (the teacher's order) and a blank row.
GUIDE = """6th grade- Into Math,,,,,,,
Unit #,Unit Name,# of lessons,predicted days 24-25,Actual # of Days,Dates,25 - 26,
1,Integer,3 lessons,,9 school days,Aug,Aug/Sept,
3,fraction division,5 lessons,,18 days,,October(18 days),Review fraction operations first (5 days)
4,multi-digit decimal operations,5 lessons,*long division,20 days,December,December (days),
,,,,,,,
5,rates & ratios,5 lessons,,,Jan,,
12,Area,4 lessons,,15 days (MAP),,,(MAP)
"""


def test_a_unit_guide_is_read_in_the_teachers_order():
    guide = unit_guide.read_unit_guide(GUIDE)
    assert guide["label"] == "Unit"
    assert [(u["number"], u["name"]) for u in guide["units"]] == [
        (1, "Integer"), (3, "Fraction division"), (4, "Multi-digit decimal operations"), (5, "Rates & ratios"), (12, "Area")]
    first, fractions, decimals, _, area = guide["units"]
    assert (first["lessons"], first["days"], first["months"]) == (3, 9, ["August", "September"])
    assert fractions["notes"] == ["Review fraction operations first (5 days)"]
    assert decimals["notes"] == ["long division"] and decimals["days"] == 20     # "actual" days win
    assert (area["days"], area["notes"]) == (15, ["MAP"])
    assert unit_guide.read_unit_guide("Date,Notes\n12/1,hello\n") is None


def test_a_sheet_of_units_is_kept_as_a_guide_not_as_lessons():
    data = sync.drive_signals(GUIDE, is_csv=True)
    assert data["pacing"] is None and len(data["units_guide"]["units"]) == 5
    lesson_sheet = "Unit,Lesson,Days\nModule 3,Ratio language,2\nModule 3,Unit rates,1\n"
    assert "units_guide" not in sync.drive_signals(lesson_sheet, is_csv=True)


def test_the_guide_names_the_modules_a_calendar_only_numbers():
    pacing = calendar_grid.dated_pacing(calendar_grid.calendar_days(PLANNER))
    guide = {"label": "Unit", "units": [{"number": 4, "name": "Multi-digit decimal operations", "lessons": 5, "days": 20,
                                         "months": [], "notes": ["long division"]}]}
    units = unit_guide.name_units(pacing["units"], guide)
    assert [unit["name"] for unit in units] == ["Module 4: Multi-digit decimal operations", "Module 5"]
    assert units[0]["lessons"][0]["objective"] == (
        "Mod 4 L1 · Decimal song, planned for 1 day. In Module 4: Multi-digit decimal operations, the pacing guide "
        "plans 5 lessons in about 20 days for the whole unit, about 4 days a lesson. Guide note: long division.")
    assert pacing["units"][0]["name"] == "Module 4"            # the stored pacing is not changed
    assert class_pacing._lesson(units[0]["lessons"][0])["objective"].startswith("Mod 4 L1")


def test_the_recommended_week_and_a_week_the_calendar_skips():
    units = calendar_grid.dated_pacing(calendar_grid.calendar_days(PLANNER))["units"]
    week = sync._week_lessons(units, date(2026, 11, 30))
    assert week["when"] == "this_week"
    assert [(d["date"], d["title"], d["kind"]) for d in week["days"]] == [
        ("2026-11-30", "Ratios intro", "lesson"), ("2026-12-01", "L1 rates", "lesson"),
        ("2026-12-02", "review", "lesson"), ("2026-12-03", "Test Mod 5", "assessment")]
    # After the last dated lesson there is nothing to recommend; a week the calendar
    # dates nothing in recommends the next lessons it does date.
    assert sync._week_lessons(units, date(2026, 12, 14)) is None
    skipped = sync._week_lessons(units, date(2026, 11, 9))
    assert skipped["when"] == "next" and skipped["days"][0]["date"] == "2026-11-23"


def test_a_week_with_no_dated_lessons_continues_after_the_last_dated_one():
    lessons = []
    for index, day in enumerate(["2026-11-17", "2026-11-18", None, None, "2026-11-30"]):
        lesson = {"id": f"l{index}", "title": f"Lesson {index}", "periods": 1, "periods_taught": 0, "status": "pending",
                  "archived": False}
        if day:
            lesson["planned_date"] = day
        lessons.append(lesson)
    pacing_map = {"revision": 1, "program": "Calendar", "edition": "Google Drive",
                  "units": [{"id": "u", "name": "Module 4", "lessons": lessons}]}
    thanksgiving = [date(2026, 11, 23), date(2026, 11, 24)]
    days = pacing_week.pacing_options(pacing_map, thanksgiving)["days"]
    assert [day["lesson_id"] for day in days] == ["l2", "l3"]        # not back at l0


def test_the_planner_sees_the_unit_only_where_drive_words_may_go():
    lesson = class_pacing._lesson({"id": "l", "title": "L1 all quadrants", "objective": "L1 all quadrants",
                                   "periods": 1, "source": "google_drive"})
    lesson.update(status="pending", periods_taught=0)
    options = pacing_week.pacing_options({"revision": 1, "program": "Calendar", "edition": "Google Drive",
                                          "units": [{"name": "Module 11: Coordinate planes", "lessons": [lesson]}]},
                                         [date(2026, 11, 30)])
    refs = pacing_week.resolve_pacing(options, 1, options["days"])
    assert pacing_week.pacing_model_days(refs, str, drive_text=True)["mon"]["unit"] == "Module 11: Coordinate planes"
    assert pacing_week.pacing_model_days(refs, str)["mon"]["unit"] == ""


def test_what_lulia_learned_counts_a_guides_units():
    assert teacher_dna._google_line({"provider": "drive", "name": "6th grade pacing guide", "units": 16}) == (
        "Google Drive: “6th grade pacing guide” gave Lulia 16 units with their names, lesson counts and days.")


def test_next_week_recommends_the_calendar_week_named_from_the_guide(monkeypatch):
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("drive-unit-guide")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    planner = calendar_grid.read_planner(PLANNER)
    calendar_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url,
                                                                  version, data, last_success_at)
                          VALUES (gen_random_uuid(), %s, 'drive', %s, 'cal', '26- 27 Calendar', 'https://docs.google.com/c',
                                  '9', %s, NOW()) RETURNING id::text""",
                       teacher["teacher_id"], class_id, Json({"pacing": planner["pacing"]}))[0][0]
    guide = {"label": "Unit", "units": [{"number": 5, "name": "Rates & ratios", "lessons": 5, "days": None,
                                         "months": [], "notes": []}]}
    guide_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url,
                                                               version, data, last_success_at)
                       VALUES (gen_random_uuid(), %s, 'drive', %s, 'guide', 'Pacing guide', 'https://docs.google.com/g',
                               '3', %s, NOW()) RETURNING id::text""",
                    teacher["teacher_id"], class_id, Json({"units_guide": guide}))[0][0]
    client = TestClient(app, headers=_auth(teacher))

    focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2026-11-30"}).json()
    offer = focus["drive_pacing"]
    assert offer["source_id"] == calendar_id and offer["status"] == "new"
    assert offer["week"]["when"] == "this_week"
    assert {day["unit"] for day in offer["week"]["days"]} == {"Module 5: Rates & ratios"}
    assert offer["week"]["days"][0]["title"] == "Ratios intro"

    used = client.post(f"/api/v1/integrations/google/sources/{calendar_id}/pacing/use")
    assert used.status_code == 200, used.text
    saved = class_pacing.load_pacing(class_id)
    assert [unit["name"] for unit in saved["units"]] == ["Module 4", "Module 5: Rates & ratios"]
    assert saved["drive_source"] == {"id": calendar_id, "version": "9|3"}
    focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2026-11-30"}).json()
    assert focus["drive_pacing"]["status"] == "in_use"
    picked = {lesson["id"]: lesson for lesson in focus["pacing"]["lessons"]}
    assert [picked[day["lesson_id"]]["title"] for day in focus["pacing"]["days"]][:2] == ["Ratios intro", "L1 rates"]

    # A changed guide offers an update, as a changed calendar does.
    _sql("UPDATE google_integration_sources SET version = '4' WHERE id = %s", guide_id)
    assert sync.drive_pacing_offer(teacher["teacher_id"], class_id)["status"] == "changed"
