"""A Drive pacing guide sets the week; a Drive school calendar offers its days off (Phase 74)."""
import asyncio
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from src.lms_agents.tools import class_pacing, pacing_week
from src.lms_agents.tools import google_integration_sync as sync

TODAY = date(2026, 11, 25)
TEACHER_SHEET = (
    "6th Grade Math Pacing Guide 2026-27,,,,\n"
    ",,,,\n"
    "Week of,Module,Lesson,Days,Standards,Notes\n"
    "11/30,Module 3: Ratios,Ratio language,2,6.RP.1,bring counters\n"
    "12/2,,Unit rates,1,6.RP.2,\n"
    "Dec 3,,Module 3 Quiz,1,,\n"
    ",,,,,winter concert\n"
    "2027-01-05,Module 4: Expressions,Writing expressions,3 days,6.EE.2,\n"
)


def test_a_teachers_own_pacing_sheet_reads_without_the_starter_columns():
    result = class_pacing.parse_import(TEACHER_SHEET, today=TODAY)
    assert result["errors"] == []
    assert [unit["name"] for unit in result["units"]] == ["Module 3: Ratios", "Module 4: Expressions"]
    ratios = result["units"][0]["lessons"]
    assert [lesson["title"] for lesson in ratios] == ["Ratio language", "Unit rates", "Module 3 Quiz"]
    assert [lesson["planned_date"] for lesson in ratios] == ["2026-11-30", "2026-12-02", "2026-12-03"]
    assert ratios[0]["objective"] == "Ratio language" and ratios[0]["periods"] == 2
    assert ratios[0]["target_standards"] == ["6.RP.1"] and ratios[2]["kind"] == "assessment"
    expressions = result["units"][1]["lessons"][0]
    assert (expressions["periods"], expressions["planned_date"]) == (3, "2027-01-05")


def test_a_sheet_with_no_unit_or_lesson_column_is_explained():
    result = class_pacing.parse_import("Date,Notes\n12/1,hello\n")
    assert result["units"] == [] and "Unit column" in result["errors"][0]["message"]


@pytest.mark.parametrize("cell,expected", [
    ("2026-12-01", "2026-12-01"), ("12/1", "2026-12-01"), ("1/4", "2027-01-04"), ("12/1/26", "2026-12-01"),
    ("Week of Dec 7", "2026-12-07"), ("Sept 8 - 12", "2026-09-08"), ("Week 14", None), ("", None), ("2/30", None),
])
def test_pacing_dates_are_read_for_this_school_year(cell, expected):
    assert class_pacing.planned_date(cell, 2026) == expected


def _map(lessons):
    return {"revision": 3, "program": "Sheet", "edition": "Google Drive",
            "units": [{"id": "u", "name": "Unit", "lessons": [
                {"id": lesson_id, "title": lesson_id, "periods": periods, "periods_taught": 0, "status": status,
                 "archived": False, **({"planned_date": day} if day else {})}
                for lesson_id, periods, status, day in lessons]}]}


def test_the_sheets_dates_decide_the_week_and_undated_maps_keep_their_order():
    week = [date(2026, 11, 30) + __import__("datetime").timedelta(days=i) for i in range(5)]
    dated = _map([
        ("old", 1, "pending", "2026-11-16"), ("ratio", 2, "pending", "2026-11-30"),
        ("rates", 1, "pending", "2026-12-02"), ("quiz", 1, "pending", "2026-12-03"), ("next", 2, "pending", None),
    ])
    days = [day["lesson_id"] for day in pacing_week.pacing_options(dated, week)["days"]]
    assert days == ["ratio", "ratio", "rates", "quiz", "next"]
    undated = _map([("a", 1, "completed", None), ("b", 2, "pending", None), ("c", 3, "pending", None)])
    assert [day["lesson_id"] for day in pacing_week.pacing_options(undated, week)["days"]] == ["b", "b", "c", "c", "c"]


def test_school_calendars_are_told_from_other_files():
    calendar = ("DeSales 2026-2027 Calendar\nAug 19 First day\nSep 7 Labor Day - no school\nOct 9 In-service\n"
                "Nov 25-27 Thanksgiving break\nDec 21 - Jan 1 Christmas break\nJan 18 MLK holiday\n")
    assert sync.looks_like_school_calendar(calendar, "26 - 27 DeSales Calendar")
    assert sync.looks_like_school_calendar(calendar, "dates.pdf")
    assert not sync.looks_like_school_calendar("# Lesson 1: Ratios\nWarm up 12/1", "Lesson plans")
    # Phase 79: a file named a calendar goes to the calendar reader whatever its date style.
    ordinals = "Monday, September 7th - Labor Day, no school\nThursday, November 26th - Thanksgiving"
    assert sync.looks_like_school_calendar(ordinals, "26 - 27 DeSales Calendar")
    assert sync.looks_like_school_calendar("| August | | |\n| 1 | 2 | 3 |", "School calendar")
    assert not sync.looks_like_school_calendar("Bell schedule and room numbers", "Calendar notes")
    assert sync.MONTH_DAY.search("September 7th")
    assert sync.calendar_school_year("26 - 27 DeSales Calendar", "") == "2026-2027"
    assert sync.calendar_school_year("calendar", "School year 2026-27") == "2026-2027"
    assert sync.calendar_school_year("calendar", "", today=date(2027, 3, 1)) == "2026-2027"


def test_a_drive_calendar_offers_its_days_off_and_skips_planning_notes(monkeypatch):
    text = "Sep 7 Labor Day no school\nNov 26 Thanksgiving break\nNov 27 Thanksgiving break\nDec 24 holiday"

    class Drive:
        async def json(self, method, url, params):
            return {"id": "cal", "name": "26-27 Calendar", "mimeType": sync.DRIVE_DOC, "version": "4"}

        async def request(self, method, url, params):
            return httpx.Response(200, text=text)

    entries = [{"date": "2026-09-07", "day_type": "holiday", "label": "Labor Day"}]
    monkeypatch.setattr(sync, "_drive_calendar", lambda teacher_id, name, content: {"school_year": "2026-2027", "entries": entries})
    source = {"external_id": "cal", "teacher_id": "t", "version": None, "data": {}, "directly_selected": True}
    item, data, recs = asyncio.run(sync._read_drive(Drive(), source))
    assert data["calendar"]["entries"] == entries
    assert [rec["kind"] for rec in recs] == ["calendar"] and "1 days off" in recs[0]["detail"]
    # Read again unchanged: no second card.
    source["data"] = data
    source["version"] = None
    _, _, again = asyncio.run(sync._read_drive(Drive(), source))
    assert again == []
    assert sync.planner_note("calendar", {}) is None


def test_a_named_calendar_with_no_days_off_is_read_as_a_document(monkeypatch):
    class Drive:
        async def json(self, method, url, params):
            return {"id": "cal", "name": "Calendar of reading nights", "mimeType": sync.DRIVE_DOC, "version": "2"}

        async def request(self, method, url, params):
            return httpx.Response(200, text="September reading night: bring a book")

    monkeypatch.setattr(sync, "_drive_calendar", lambda *_args: None)
    source = {"external_id": "cal", "teacher_id": "t", "version": None, "data": {}, "directly_selected": True}
    _, data, recs = asyncio.run(sync._read_drive(Drive(), source))
    assert "calendar" not in data and data["_text"].startswith("September")
    assert all(rec["kind"] != "calendar" for rec in recs)


def test_a_linked_pacing_sheet_becomes_the_class_map_and_keeps_progress(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("drive-pacing")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    pacing = sync.drive_signals(TEACHER_SHEET, is_csv=True)["pacing"]
    from psycopg2.extras import Json
    source_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, version, data)
                        VALUES (gen_random_uuid(), %s, 'drive', %s, 'sheet', '6th grade pacing', 'https://docs.google.com/x', '7', %s)
                        RETURNING id::text""", teacher["teacher_id"], class_id, Json({"pacing": pacing}))[0][0]
    client = TestClient(app, headers=_auth(teacher))

    offer = sync.drive_pacing_offer(teacher["teacher_id"], class_id)
    assert offer == {"source_id": source_id, "name": "6th grade pacing", "lessons": 4, "dated": True, "status": "new"}
    used = client.post(f"/api/v1/integrations/google/sources/{source_id}/pacing/use")
    assert used.status_code == 200, used.text
    assert used.json()["lessons"] == 4
    saved = class_pacing.load_pacing(class_id)
    assert saved["drive_source"] == {"id": source_id, "version": "7"}
    assert all(lesson["source"] == "google_drive" for unit in saved["units"] for lesson in unit["lessons"])
    assert sync.drive_pacing_offer(teacher["teacher_id"], class_id)["status"] == "in_use"

    # Next Week plans from it without the class_pacing switch, on the sheet's dates.
    monkeypatch.setattr(next_week, "is_feature_enabled", lambda *_args: False)
    options = next_week._pacing_options(class_id, teacher["teacher_id"], date(2026, 11, 30))
    first = next(lesson for lesson in options["lessons"] if lesson["title"] == "Ratio language")
    assert options["days"][0]["lesson_id"] == first["id"]

    # Progress survives an update from Drive when the lesson keeps its unit and title.
    class_pacing.save_progress(class_id, teacher["teacher_id"], first["id"],
                               {"revision": saved["revision"], "periods_taught": 1, "status": "pending"})
    _sql("UPDATE google_integration_sources SET version = '8' WHERE id = %s", source_id)
    assert sync.drive_pacing_offer(teacher["teacher_id"], class_id)["status"] == "changed"
    assert client.post(f"/api/v1/integrations/google/sources/{source_id}/pacing/use").status_code == 200
    again = class_pacing.load_pacing(class_id)
    kept = next(lesson for unit in again["units"] for lesson in unit["lessons"] if lesson["title"] == "Ratio language")
    assert kept["id"] == first["id"] and kept["periods_taught"] == 1
    assert again["drive_source"]["version"] == "8"


def test_a_map_made_another_way_is_never_replaced_from_next_week(monkeypatch):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("drive-pacing-kept")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    class_pacing.save_pacing(class_id, teacher["teacher_id"], {"program": "HMH", "edition": "2026", "revision": 0, "units": [
        {"name": "Ratios", "lessons": [{"title": "Mine", "objective": "Mine", "periods": 1}]}]})
    pacing = sync.drive_signals(TEACHER_SHEET, is_csv=True)["pacing"]
    from psycopg2.extras import Json
    source_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, version, data)
                        VALUES (gen_random_uuid(), %s, 'drive', %s, 'sheet', 'Sheet', 'https://docs.google.com/x', '1', %s)
                        RETURNING id::text""", teacher["teacher_id"], class_id, Json({"pacing": pacing}))[0][0]
    assert sync.drive_pacing_offer(teacher["teacher_id"], class_id)["status"] == "map_exists"
    with pytest.raises(sync.SyncError) as refused:
        sync.use_drive_pacing(teacher["teacher_id"], source_id)
    assert refused.value.code == "pacing_exists"
    assert class_pacing.load_pacing(class_id)["program"] == "HMH"
