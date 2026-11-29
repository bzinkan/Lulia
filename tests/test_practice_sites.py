"""Practice on the teacher's own sites, planned in Next Week and shown on the Calendar (Phase 82)."""
from datetime import date
from uuid import uuid4

import pytest

from src.lms_agents.tools import practice_sites, unit_guide
from src.lms_agents.tools.practice_sites import PracticeProblem


class Roster:
    def hide(self, text):
        return text.replace("Ava", "STUDENT_1_1")


def test_a_teacher_adds_sites_from_the_list_or_by_name():
    sites = practice_sites.clean_sites([{"id": "ixl"}, {"name": "quill"}, {"name": "Reflex Math"}, {"id": "ixl"}], Roster())
    assert [(s["id"], s["name"]) for s in sites] == [("ixl", "IXL"), ("quill", "Quill"), ("own:reflex-math", "Reflex Math")]
    assert sites[2]["url"] is None                                   # a site Lulia does not know has no link
    with pytest.raises(PracticeProblem, match="without a link"):
        practice_sites.clean_sites([{"name": "www.example.com"}], Roster())
    with pytest.raises(PracticeProblem, match="student names"):
        practice_sites.clean_sites([{"name": "Ava's club"}], Roster())
    with pytest.raises(PracticeProblem, match="up to 10"):
        practice_sites.clean_sites([{"name": f"Site {letter}"} for letter in "ABCDEFGHIJK"], Roster())
    assert [s["id"] for s in practice_sites.clean_sites([{"name": "HMH Ed"}, {"name": "reflex"}], Roster())] == [
        "hmhed", "reflex"]


def test_practice_lines_are_checked_and_kept_in_day_order():
    sites = practice_sites.clean_sites([{"id": "ixl"}, {"id": "quill"}], Roster())
    days = ["mon", "tue", "wed"]
    lines = practice_sites.clean_lines([
        {"day": "wed", "site": "quill", "what": "  Combining  sentences  "},
        {"day": "Tuesday", "site": "ixl", "what": "Graph points on a coordinate plane", "ref": "TQ7"},
        {"day": "wed", "site": "quill", "what": "Combining sentences"},
    ], sites, days, Roster())
    assert lines == [
        {"day": "tue", "site": "ixl", "site_name": "IXL", "what": "Graph points on a coordinate plane", "ref": "TQ7",
         "url": "https://www.ixl.com"},
        {"day": "wed", "site": "quill", "site_name": "Quill", "what": "Combining sentences", "url": "https://www.quill.org"},
    ]
    for bad, message in (
        ({"day": "fri", "site": "ixl", "what": "Area"}, "planned days"),
        ({"day": "mon", "site": "khan", "what": "Area"}, "Add the site first"),
        ({"day": "mon", "site": "ixl", "what": "see https://ixl.com/x"}, "without links"),
        ({"day": "mon", "site": "ixl", "what": "Ava's catch-up skill"}, "student names"),
    ):
        with pytest.raises(PracticeProblem, match=message):
            practice_sites.clean_lines([bad], sites, days, Roster())


def test_a_line_on_several_days_counts_as_one_line():
    """Phase 105: a practice line on Mon to Fri is five entries but one line of the ten."""
    sites = practice_sites.clean_sites([{"id": "ixl"}], Roster())
    week = list(practice_sites.WEEKDAYS)
    every_day = [{"day": day, "site": "ixl", "what": f"Skill {n}"} for n in range(10) for day in week]
    lines = practice_sites.clean_lines(every_day, sites, week, Roster())
    assert len(lines) == 50 and [line["day"] for line in lines[:10]] == ["mon"] * 10
    assert [line["what"] for line in practice_sites.for_weekday({"practice": lines}, "thu")] == [f"Skill {n}" for n in range(10)]
    with pytest.raises(PracticeProblem, match="up to 10 practice lines"):
        practice_sites.clean_lines(every_day[:5] + [{"day": "mon", "site": "ixl", "what": f"Other {n}"} for n in range(10)],
                                   sites, week, Roster())


def test_the_planner_is_told_about_practice_it_must_not_repeat():
    text = practice_sites.prompt_section([{"day": "tue", "site": "ixl", "site_name": "IXL", "what": "Graph points"}])
    assert "Tuesday: IXL: Graph points" in text and "do not make a worksheet that repeats it" in text
    assert practice_sites.prompt_section([]) == ""


def test_the_calendar_shows_a_days_practice_under_its_lesson():
    from src.lms_agents.routers.teacher_calendar import lessons_by_date
    plan = {"plan_id": uuid4(), "status": "approved", "week_start_date": date(2026, 11, 30), "plan_data": {
        "daily_plans": [{"day": "Monday", "title": "Coordinate planes"}, {"day": "Tuesday", "title": "All quadrants"}],
        "practice": [{"day": "tue", "site": "ixl", "site_name": "IXL", "what": "Graph points"}],
    }}
    lessons = lessons_by_date([plan], date(2026, 11, 30), date(2026, 12, 4))
    assert "practice" not in lessons["2026-11-30"]
    assert lessons["2026-12-01"]["practice"][0]["what"] == "Graph points"


def test_a_calendar_lesson_does_not_repeat_its_unit():
    assert unit_guide.tidy_title("Module 11 · Coordinate planes · L1", 11, "Coordinate planes") == "L1"
    assert unit_guide.tidy_title("Mod 4 L1 · Add & subtract decimals", 4, None) == "L1 · Add & subtract decimals"
    assert unit_guide.tidy_title("Module 3", 3, "Fraction division") == "Module 3"     # nothing else to say
    assert unit_guide.tidy_title("Test Mod 3", 3, None) == "Test Mod 3"
    units = unit_guide.name_units([{"name": "Module 11", "lessons": [
        {"title": "Module 11 · Coordinate planes · L1", "objective": "Module 11 · Coordinate planes · L1"}]}],
        {"units": [{"number": 11, "name": "Coordinate planes", "lessons": 4, "days": 14, "notes": []}]})
    assert units[0]["name"] == "Module 11: Coordinate planes" and units[0]["lessons"][0]["title"] == "L1"
    assert units[0]["lessons"][0]["objective"] == (
        "Module 11 · Coordinate planes · L1. In Module 11: Coordinate planes, the pacing guide plans 4 lessons in "
        "about 14 days for the whole unit, about 3–4 days a lesson.")


def test_a_calendar_map_in_use_is_offered_the_clearer_names(monkeypatch):
    from psycopg2.extras import Json
    from src.lms_agents.tools import calendar_grid, class_pacing, google_connections
    from src.lms_agents.tools import google_integration_sync as sync
    from tests.test_drive_planner import PLANNER
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("practice-naming")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    planner = calendar_grid.read_planner(PLANNER)
    source_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url,
                                                                version, data, last_success_at)
                        VALUES (gen_random_uuid(), %s, 'drive', %s, 'cal', 'Calendar', 'https://docs.google.com/c', '9', %s, NOW())
                        RETURNING id::text""",
                     teacher["teacher_id"], class_id, Json({"pacing": planner["pacing"], "planner": {"days": 24}}))[0][0]
    sync.use_drive_pacing(teacher["teacher_id"], source_id)
    saved = class_pacing.load_pacing(class_id)
    assert saved["drive_source"]["version"] == f"9|{sync.PLANNER_NAMING}"
    assert saved["units"][0]["lessons"][0]["title"] == "L1 · Decimal song"
    assert sync.drive_pacing_offer(teacher["teacher_id"], class_id)["status"] == "in_use"
    # A map saved before the naming changed is offered the clearer names, not "changed in Drive".
    _sql("UPDATE class_pacing_maps SET map_data = jsonb_set(map_data, '{drive_source,version}', '\"9\"') WHERE class_id = %s",
         class_id)
    offer = sync.drive_pacing_offer(teacher["teacher_id"], class_id)
    assert (offer["status"], offer["why"]) == ("changed", "details")


def test_next_week_keeps_the_teachers_sites_and_sends_checked_lines(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("practice-sites")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    first = client.get("/api/v1/next-week/practice-sites", params={"class_id": class_id}).json()
    assert first["sites"] == [] and {site["id"] for site in first["catalog"]} >= {"ixl", "quill"}
    assert first["saved"] == []
    saved = client.put("/api/v1/next-week/practice-sites", json={"sites": [{"id": "ixl"}, {"name": "Boddle"}]})
    assert saved.status_code == 200, saved.text
    assert [site["id"] for site in client.get("/api/v1/next-week/practice-sites").json()["sites"]] == ["ixl", "own:boddle"]

    seen = {}

    def planner(**kwargs):
        seen.update(kwargs)
        return {"daily_plans": [], "practice": kwargs["practice"]}

    monkeypatch.setattr(next_week, "run_planner", planner)
    body = {"class_id": class_id, "week_start": "2026-11-30", "days": 3, "note": "Coordinate planes",
            "practice": [{"day": "tue", "site": "ixl", "what": "Graph points on a coordinate plane"}]}
    made = client.post("/api/v1/next-week/preview", json=body)
    assert made.status_code == 200, made.text
    assert seen["practice"] == [{"day": "tue", "site": "ixl", "site_name": "IXL",
                                 "what": "Graph points on a coordinate plane", "url": "https://www.ixl.com"}]
    refused = client.post("/api/v1/next-week/preview", json={**body, "practice": [
        {"day": "fri", "site": "ixl", "what": "Area"}]})
    assert refused.status_code == 400 and "planned days" in refused.json()["error"]


def test_practice_added_after_the_preview_goes_onto_it_without_a_new_preview():
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("practice-after-preview")
    other = _register("practice-other-teacher")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    assert client.put("/api/v1/next-week/practice-sites", json={"sites": [{"id": "ixl"}]}).status_code == 200
    days = [{"day": "Monday", "title": "Coordinate planes", "procedures": []},
            {"day": "Tuesday", "title": "All quadrants", "procedures": []}]
    plan_id = str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date,
                                      status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, '2026-11-30', 'suggested', %s)""",
         plan_id, class_id, teacher["teacher_id"], Json(["mon", "tue"]), Json({"daily_plans": days, "revision": 2}))
    line = {"day": "tue", "site": "ixl", "what": "Graph points on a coordinate plane"}

    saved = client.put(f"/api/v1/next-week/{plan_id}/practice", json={"practice": [line]})
    assert saved.status_code == 200, saved.text
    stored = client.get(f"/api/v1/next-week/{plan_id}").json()["plan_data"]
    assert stored["practice"][0]["what"] == "Graph points on a coordinate plane"
    assert stored["daily_plans"] == days and stored["revision"] == 2          # the days are untouched
    assert client.put(f"/api/v1/next-week/{plan_id}/practice",
                      json={"practice": [{**line, "day": "wed"}]}).status_code == 400
    assert TestClient(app, headers=_auth(other)).put(
        f"/api/v1/next-week/{plan_id}/practice", json={"practice": []}).status_code == 403
    cleared = client.put(f"/api/v1/next-week/{plan_id}/practice", json={"practice": []})
    assert cleared.json()["practice"] == []
