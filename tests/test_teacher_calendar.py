"""
Teacher calendar (Phase 50): the week view's data and the teacher's own items.

Covers: lessons read from a plan (pure), item add / edit / delete, the four
kinds of content on a day, validation, and tenant isolation (Teacher B cannot
read, change or delete Teacher A's items, nor read A's class).

Run: docker compose exec api pytest tests/test_teacher_calendar.py -v
"""
import os
import uuid
from datetime import date

import httpx
import pytest
from psycopg2.extras import Json

from src.lms_agents.routers.teacher_calendar import lessons_by_date
from src.lms_agents.tools.db import get_connection

API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")
BASE = f"{API}/api/v1/teacher-calendar"

MON, TUE, WED, FRI = "2031-03-03", "2031-03-04", "2031-03-05", "2031-03-07"


def _register(suffix: str) -> dict:
    email = f"calendar_{suffix}_{uuid.uuid4().hex[:8]}@lulia.example"
    r = httpx.post(f"{API}/api/v1/auth/register",
                   json={"email": email, "password": "TestPass123", "name": f"Cal {suffix}"},
                   timeout=15)
    r.raise_for_status()
    return r.json()


def _auth(t: dict) -> dict:
    return {"Authorization": f"Bearer {t['access_token']}"}


def _teacher_id(t: dict) -> str:
    r = httpx.get(f"{API}/api/v1/auth/me", headers=_auth(t), timeout=15)
    r.raise_for_status()
    return r.json()["teacher_id"]


def _day(body: dict, iso: str) -> dict:
    return next(d for d in body["days"] if d["date"] == iso)


@pytest.fixture(scope="module")
def teachers():
    a, b = _register("a"), _register("b")
    a["teacher_id"], b["teacher_id"] = _teacher_id(a), _teacher_id(b)
    yield a, b
    conn = get_connection()
    try:
        cur = conn.cursor()
        for t in (a, b):
            tid = t["teacher_id"]
            cur.execute("DELETE FROM calendar_items WHERE teacher_id = %s::uuid", (tid,))
            cur.execute("DELETE FROM school_calendar WHERE teacher_id = %s::uuid", (tid,))
            cur.execute("""DELETE FROM grades g USING submissions s, assignments a
                           WHERE g.submission_id = s.submission_id AND s.assignment_id = a.assignment_id
                             AND a.teacher_id = %s::uuid""", (tid,))
            cur.execute("""DELETE FROM submissions s USING assignments a
                           WHERE s.assignment_id = a.assignment_id AND a.teacher_id = %s::uuid""", (tid,))
            cur.execute("DELETE FROM students WHERE class_id IN (SELECT class_id FROM classes WHERE teacher_id = %s)", (tid,))
            cur.execute("DELETE FROM assignments WHERE teacher_id = %s::uuid", (tid,))
            cur.execute("DELETE FROM lesson_plans WHERE teacher_id = %s::uuid", (tid,))
            cur.execute("DELETE FROM classes WHERE teacher_id = %s::uuid", (tid,))
        conn.commit()
        cur.close()
    finally:
        conn.close()


@pytest.fixture(scope="module")
def alice_week(teachers):
    """A class for Teacher A with an approved plan, a dated sheet, a refined
    version of it and a slide deck made from it."""
    a, _ = teachers
    tid = a["teacher_id"]
    class_id, plan_id = str(uuid.uuid4()), str(uuid.uuid4())
    sheet, refined, deck = (str(uuid.uuid4()) for _ in range(3))
    plan_data = {"daily_plans": [
        {"day": "mon", "date": MON, "title": "Fraction Strips", "standards": ["5.NF.A.1"],
         "procedures": [{"phase": "Warm-up", "duration_minutes": 5, "description": "Fold a strip."},
                        {"phase": "Practice", "duration_minutes": 20, "description": "Partner work."}],
         "work_orders": [{"output_template_id": "worksheet"}]},
        {"day": "tue", "date": TUE, "title": "Common Denominators", "standards": [], "procedures": []},
    ]}
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year)
               VALUES (%s, %s::uuid, 'Calendar test', '5', 'Math', '2030-2031')""",
            (class_id, tid))
        cur.execute(
            """INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
               VALUES (%s, %s, %s::uuid, 'week', %s, 'approved', %s)""",
            (plan_id, class_id, tid, MON, Json(plan_data)))
        ins = """INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id,
                                          output_format, status, assigned_date, version, source_assignment_id)
                 VALUES (%s, %s, %s::uuid, %s, %s, 'html', 'complete', %s, %s, %s)"""
        cur.execute(ins, (sheet, class_id, tid, "Equivalent Fractions", "worksheet", MON, 1, None))
        cur.execute(ins, (refined, class_id, tid, "Equivalent Fractions (easier)", "worksheet", None, 2, sheet))
        cur.execute(ins, (deck, class_id, tid, "Equivalent Fractions slides", "slide_deck", None, 3, refined))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return {"class_id": class_id, "plan_id": plan_id, "sheet": sheet, "refined": refined, "deck": deck}


# ---------------------------------------------------------------------------
# Lessons from a plan (no database)
# ---------------------------------------------------------------------------

class TestLessonsByDate:
    def test_days_land_on_week_start_plus_weekday(self):
        plan = {"plan_id": "p1", "status": "approved", "week_start_date": date(2031, 3, 3),
                "plan_data": {"daily_plans": [
                    {"day": "mon", "title": "A", "procedures": [{"phase": "Hook", "duration_minutes": 5, "description": "x"}]},
                    {"day": "Fri", "title": "B"}]}}
        out = lessons_by_date([plan], date(2031, 3, 3), date(2031, 3, 7))
        assert out[MON]["title"] == "A"
        assert out[MON]["procedures"] == [{"phase": "Hook", "duration_minutes": 5, "description": "x"}]
        assert out[FRI]["title"] == "B"
        assert out[MON]["plan_id"] == "p1"

    def test_unit_plan_weeks_follow_each_other(self):
        plan = {"plan_id": "p2", "status": "complete", "week_start_date": date(2031, 2, 24),
                "plan_data": {"daily_plans": [{"day": "mon", "title": "W1"}],
                              "weeks": [{"week_number": 1, "daily_plans": [{"day": "mon", "title": "W1"}]},
                                        {"week_number": 2, "daily_plans": [{"day": "mon", "title": "W2"}]}]}}
        out = lessons_by_date([plan], date(2031, 3, 3), date(2031, 3, 7))
        assert list(out) == [MON] and out[MON]["title"] == "W2"

    def test_newer_plan_replaces_older_and_bad_rows_are_skipped(self):
        old = {"plan_id": "old", "status": "complete", "week_start_date": date(2031, 3, 3),
               "plan_data": {"daily_plans": [{"day": "mon", "title": "Old"}, "junk", {"day": "", "date": "nope"}]}}
        new = {"plan_id": "new", "status": "approved", "week_start_date": date(2031, 3, 3),
               "plan_data": {"daily_plans": [{"day": "mon", "title": "New"}]}}
        none = {"plan_id": "x", "status": "approved", "week_start_date": None, "plan_data": None}
        out = lessons_by_date([old, new, none], date(2031, 3, 3), date(2031, 3, 7))
        assert out[MON]["title"] == "New" and len(out) == 1

    def test_date_is_the_fallback_when_day_is_missing(self):
        plan = {"plan_id": "p", "status": "approved", "week_start_date": date(2031, 3, 3),
                "plan_data": {"daily_plans": [{"date": WED, "title": "Dated"}]}}
        assert lessons_by_date([plan], date(2031, 3, 3), date(2031, 3, 7))[WED]["title"] == "Dated"


# ---------------------------------------------------------------------------
# The teacher's own items
# ---------------------------------------------------------------------------

class TestItems:
    def test_requires_auth(self):
        r = httpx.post(f"{BASE}/items", json={"date": MON, "kind": "note", "title": "x"}, timeout=15)
        # 401 with real auth. Under the dev bypass the call lands on the dev
        # teacher instead: take the row back out so nothing is left behind.
        if r.status_code == 201:
            httpx.delete(f"{BASE}/items/{r.json()['item_id']}", timeout=15)
            pytest.skip("dev auth bypass is on")
        assert r.status_code == 401, r.text

    def test_add_edit_delete(self, teachers):
        a, _ = teachers
        r = httpx.post(f"{BASE}/items", headers=_auth(a), timeout=15, json={
            "date": WED, "kind": "meeting", "title": "  IEP meeting  ",
            "details": "Room 114", "start_time": "15:15", "end_time": "16:00"})
        assert r.status_code == 201, r.text
        item = r.json()
        assert item["title"] == "IEP meeting" and item["kind"] == "meeting"
        assert item["start_time"] == "15:15" and item["end_time"] == "16:00" and item["date"] == WED

        r = httpx.put(f"{BASE}/items/{item['item_id']}", headers=_auth(a), timeout=15, json={
            "date": FRI, "kind": "event", "title": "Moved", "start_time": ""})
        assert r.status_code == 200, r.text
        moved = r.json()
        assert moved["date"] == FRI and moved["kind"] == "event" and moved["start_time"] is None
        assert moved["details"] is None

        body = httpx.get(f"{BASE}/days", headers=_auth(a), params={"start": MON, "end": FRI}, timeout=15).json()
        assert [i["title"] for i in _day(body, FRI)["items"]] == ["Moved"]
        assert _day(body, WED)["items"] == []

        r = httpx.delete(f"{BASE}/items/{item['item_id']}", headers=_auth(a), timeout=15)
        assert r.status_code == 200, r.text
        assert httpx.delete(f"{BASE}/items/{item['item_id']}", headers=_auth(a), timeout=15).status_code == 404

    def test_several_items_a_day_in_time_order(self, teachers):
        a, _ = teachers
        made = []
        for kind, title, start in (("note", "Forms home", None), ("meeting", "Staff", "15:30"),
                                   ("reminder", "Copies", "07:45")):
            r = httpx.post(f"{BASE}/items", headers=_auth(a), timeout=15,
                           json={"date": TUE, "kind": kind, "title": title, "start_time": start})
            assert r.status_code == 201, r.text
            made.append(r.json()["item_id"])
        body = httpx.get(f"{BASE}/days", headers=_auth(a), params={"start": TUE, "end": TUE}, timeout=15).json()
        assert [i["title"] for i in body["days"][0]["items"]] == ["Copies", "Staff", "Forms home"]
        for item_id in made:
            httpx.delete(f"{BASE}/items/{item_id}", headers=_auth(a), timeout=15)

    @pytest.mark.parametrize("payload", [
        {"date": MON, "kind": "party", "title": "x"},
        {"date": "03/03/2031", "kind": "note", "title": "x"},
        {"date": MON, "kind": "note", "title": "   "},
        {"date": MON, "kind": "note", "title": "x", "start_time": "half past"},
        {"date": MON, "kind": "note"},
    ])
    def test_bad_items_are_refused(self, teachers, payload):
        a, _ = teachers
        r = httpx.post(f"{BASE}/items", headers=_auth(a), json=payload, timeout=15)
        assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# A day's four kinds of content
# ---------------------------------------------------------------------------

class TestDays:
    def test_week_has_lesson_materials_day_type_and_items(self, teachers, alice_week):
        a, _ = teachers
        r = httpx.put(f"{API}/api/v1/manager/school-calendar/{WED}", headers=_auth(a), timeout=15,
                      json={"day_type": "half_day", "label": "Conferences"})
        assert r.status_code == 200, r.text
        note = httpx.post(f"{BASE}/items", headers=_auth(a), timeout=15,
                          json={"date": MON, "kind": "note", "title": "Bring fraction tiles"}).json()

        r = httpx.get(f"{BASE}/days", headers=_auth(a), timeout=15,
                      params={"start": MON, "end": FRI, "class_id": alice_week["class_id"]})
        assert r.status_code == 200, r.text
        body = r.json()
        assert [d["weekday"] for d in body["days"]] == ["mon", "tue", "wed", "thu", "fri"]

        mon = _day(body, MON)
        assert mon["lesson"]["title"] == "Fraction Strips"
        assert mon["lesson"]["plan_id"] == alice_week["plan_id"]
        assert mon["lesson"]["standards"] == ["5.NF.A.1"]
        assert [p["phase"] for p in mon["lesson"]["procedures"]] == ["Warm-up", "Practice"]
        assert [i["title"] for i in mon["items"]] == ["Bring fraction tiles"]
        # The dated sheet shows as its newest version; the deck made from it shows too.
        by_template = {m["output_template_id"]: m for m in mon["materials"]}
        assert set(by_template) == {"worksheet", "slide_deck"}
        assert by_template["worksheet"]["assignment_id"] == alice_week["refined"]
        assert by_template["slide_deck"]["assignment_id"] == alice_week["deck"]

        assert _day(body, TUE)["lesson"]["title"] == "Common Denominators"
        wed = _day(body, WED)
        assert wed["school"] == {"day_type": "half_day", "label": "Conferences", "is_school_day": True}
        assert wed["lesson"] is None and wed["materials"] == []
        assert _day(body, FRI)["school"] is None

        httpx.delete(f"{BASE}/items/{note['item_id']}", headers=_auth(a), timeout=15)

    def test_a_days_sheets_say_whether_they_print_and_whether_they_were_printed(self, teachers, alice_week):
        """A sheet prints from its day (Phase 153): slides do not, and a sheet printed for this class and then
        refined still reads as printed. A copy printed for another class is not this class's."""
        a, _ = teachers
        tid, cid = a["teacher_id"], alice_week["class_id"]
        slides = str(uuid.uuid4())

        def run(sql, *args):
            conn = get_connection()
            try:
                cur = conn.cursor()
                cur.execute(sql, args)
                conn.commit()
                cur.close()
            finally:
                conn.close()

        def week():
            r = httpx.get(f"{BASE}/days", headers=_auth(a), timeout=15,
                          params={"start": MON, "end": FRI, "class_id": cid})
            assert r.status_code == 200, r.text
            return r.json()

        def code(assignment_id, class_id, when):
            run("INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, class_id, created_at) "
                "VALUES (%s, %s::uuid, %s::uuid, 1, %s::uuid, %s)", uuid.uuid4().hex[:10].upper(), tid, assignment_id,
                class_id, when)

        run("""INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
                                        status, assigned_date, version, work_order)
               VALUES (%s, %s, %s::uuid, 'Fractions on a Chromebook', 'worksheet', 'html', 'complete', %s, 1, %s)""",
            slides, cid, tid, TUE, Json({"delivery": "student_slides"}))

        body = week()
        mon = {m["output_template_id"]: m for m in _day(body, MON)["materials"]}
        assert (mon["worksheet"]["printable"], mon["worksheet"]["printed_at"]) == (True, None)
        assert (mon["slide_deck"]["printable"], mon["slide_deck"]["printed_at"]) == (False, None)
        (tue,) = _day(body, TUE)["materials"]
        assert (tue["assignment_id"], tue["delivery"], tue["printable"]) == (slides, "student_slides", False)

        code(alice_week["sheet"], str(uuid.uuid4()), "2031-02-27 08:00")          # printed for another class
        assert {m["output_template_id"]: m for m in _day(week(), MON)["materials"]}["worksheet"]["printed_at"] is None

        code(alice_week["sheet"], cid, "2031-02-28 08:00")                        # the first version, for this class
        code(alice_week["refined"], cid, "2031-03-02 08:00")                      # and its newest, later
        sheet = {m["output_template_id"]: m for m in _day(week(), MON)["materials"]}["worksheet"]
        assert (sheet["assignment_id"], sheet["printed_at"]) == (alice_week["refined"], "2031-02-28")

    def test_student_slides_made_from_a_sheet_are_their_own_and_a_reteach_says_so(self, teachers, alice_week):
        """Student slides made from a day's sheet are a material of their own, not a newer version of the worksheet,
        and a worksheet with a job carries it so the day names it (Phase 154)."""
        a, _ = teachers
        tid, cid = a["teacher_id"], alice_week["class_id"]
        slides, reteach = str(uuid.uuid4()), str(uuid.uuid4())
        conn = get_connection()
        try:
            cur = conn.cursor()
            ins = """INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
                                              status, assigned_date, version, source_assignment_id, work_order)
                     VALUES (%s, %s, %s::uuid, %s, 'worksheet', 'html', 'complete', %s, %s, %s, %s)"""
            cur.execute(ins, (slides, cid, tid, "Equivalent Fractions", None, 3, alice_week["refined"],
                              Json({"delivery": "student_slides"})))
            cur.execute(ins, (reteach, cid, tid, "Reteach: Equivalent Fractions", WED, 1, None, Json({"sheet_job": "reteach"})))
            conn.commit()
            cur.close()
        finally:
            conn.close()
        r = httpx.get(f"{BASE}/days", headers=_auth(a), timeout=15, params={"start": MON, "end": FRI, "class_id": cid})
        assert r.status_code == 200, r.text
        mon = {(m["output_template_id"], m["delivery"]): m["assignment_id"] for m in _day(r.json(), MON)["materials"]}
        assert mon[("worksheet", None)] == alice_week["refined"] and mon[("worksheet", "student_slides")] == slides
        (wed,) = _day(r.json(), WED)["materials"]
        assert (wed["assignment_id"], wed["job"]) == (reteach, "reteach")

    def test_a_break_is_marked_in_one_save_and_weekends_are_left_alone(self, teachers):
        a, b = teachers
        url = f"{API}/api/v1/manager/school-calendar/range"
        # Thursday 2031-04-10 through Tuesday 2031-04-15: four weekdays, one weekend between.
        r = httpx.post(url, headers=_auth(a), timeout=15,
                       json={"start": "2031-04-10", "end": "2031-04-15", "day_type": "break", "label": "  Spring break  "})
        assert r.status_code == 200, r.text
        assert r.json()["marked"] == 4 and r.json()["label"] == "Spring break"
        assert r.json()["dates"] == ["2031-04-10", "2031-04-11", "2031-04-14", "2031-04-15"]
        days = httpx.get(f"{BASE}/days", headers=_auth(a), timeout=15,
                         params={"start": "2031-04-10", "end": "2031-04-16"}).json()["days"]
        kinds = {d["date"]: d["school"] for d in days}
        assert kinds["2031-04-14"] == {"day_type": "break", "label": "Spring break", "is_school_day": False}
        assert kinds["2031-04-12"] is None and kinds["2031-04-13"] is None and kinds["2031-04-16"] is None
        # Teacher B's calendar is untouched.
        other = httpx.get(f"{BASE}/days", headers=_auth(b), timeout=15,
                          params={"start": "2031-04-10", "end": "2031-04-15"}).json()["days"]
        assert all(d["school"] is None for d in other)
        # Back to school days for part of it: the type changes and the label goes.
        r = httpx.post(url, headers=_auth(a), timeout=15,
                       json={"start": "2031-04-14", "end": "2031-04-15", "day_type": "school_day", "label": "x"})
        assert r.status_code == 200 and r.json()["marked"] == 2 and r.json()["label"] is None
        days = httpx.get(f"{BASE}/days", headers=_auth(a), timeout=15,
                         params={"start": "2031-04-10", "end": "2031-04-15"}).json()["days"]
        kinds = {d["date"]: d["school"] for d in days}
        assert kinds["2031-04-11"]["day_type"] == "break" and kinds["2031-04-15"]["is_school_day"] is True

    @pytest.mark.parametrize("payload", [
        {"start": "2031-04-15", "end": "2031-04-10", "day_type": "break"},          # backwards
        {"start": "2031-04-10", "end": "2031-04-15", "day_type": "vacation"},       # not a day type
        {"start": "2031-01-01", "end": "2032-06-01", "day_type": "no_school"},      # more than a year
    ])
    def test_a_bad_range_is_refused(self, teachers, payload):
        a, _ = teachers
        r = httpx.post(f"{API}/api/v1/manager/school-calendar/range", headers=_auth(a), json=payload, timeout=15)
        assert r.status_code == 400, r.text

    def test_without_a_class_only_the_teachers_own_things_show(self, teachers, alice_week):
        a, _ = teachers
        body = httpx.get(f"{BASE}/days", headers=_auth(a), params={"start": MON, "end": MON}, timeout=15).json()
        assert body["days"][0]["lesson"] is None and body["days"][0]["materials"] == []

    @pytest.mark.parametrize("params,code", [
        ({"start": "nope", "end": FRI}, 400),
        ({"start": FRI, "end": MON}, 400),
        ({"start": "2031-01-01", "end": "2031-12-31"}, 400),
        ({"start": MON, "end": FRI, "class_id": str(uuid.uuid4())}, 404),
    ])
    def test_bad_ranges(self, teachers, params, code):
        a, _ = teachers
        r = httpx.get(f"{BASE}/days", headers=_auth(a), params=params, timeout=15)
        assert r.status_code == code, r.text


# ---------------------------------------------------------------------------
# Tenant isolation
# ---------------------------------------------------------------------------

def test_reusing_a_version_keeps_each_periods_date_and_print_history(teachers, alice_week):
    teacher, stranger = teachers
    target, sheet = str(uuid.uuid4()), alice_week["sheet"]
    with httpx.Client(base_url=f"{API}/api/v1", headers=_auth(teacher), timeout=15) as client:
        conn = get_connection()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("""INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year)
                               VALUES (%s, %s, 'Second period', '5', 'Math', '2030-2031')""",
                            (target, teacher["teacher_id"]))
        finally:
            conn.close()
        use = client.post(f"/assignments/{sheet}/use-in-class", json={"class_id": target, "assigned_date": WED})
        use.raise_for_status()

        def materials(cid, day):
            response = client.get("/teacher-calendar/days", params={"start": day, "end": day, "class_id": cid})
            response.raise_for_status()
            return response.json()["days"][0]["materials"]

        assert [row["assignment_id"] for row in materials(target, WED)] == [sheet]
        assert materials(target, WED)[0]["printed_at"] is None
        move = f"/manager/assignments/{sheet}/reschedule"
        assert client.post(move, headers=_auth(stranger), json={"class_id": target, "assigned_date": FRI}).status_code == 404
        client.post(move, json={"class_id": target, "assigned_date": FRI}).raise_for_status()
        assert materials(target, WED) == []
        assert [row["assignment_id"] for row in materials(target, FRI)] == [sheet]
        assert alice_week["refined"] in {row["assignment_id"] for row in materials(alice_week["class_id"], MON)}
        week = client.get(f"/manager/classes/{target}/week", params={"date": MON})
        week.raise_for_status()
        assert [item["assignment_id"] for item in week.json()["days"]["fri"]["assignments"]] == [sheet]

        conn = get_connection()
        try:
            with conn, conn.cursor() as cur:
                for cid in (alice_week["class_id"], target):
                    cur.execute("""INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, class_id)
                                   VALUES (%s, %s, %s, 1, %s)""",
                                (uuid.uuid4().hex[:10].upper(), teacher["teacher_id"], sheet, cid))
        finally:
            conn.close()
        from tests.test_gradebook import _paper
        from tests.test_print_for_class import _roster

        for cid, name, score in ((target, "Jo", 4), (alice_week["class_id"], "Sam", 9)):
            student = _roster(teacher, cid, [(1, name)])[1]
            _paper(sheet, cid, student, [(score, 10)], approved=True)
        for cid, day, name, score in ((target, FRI, "Jo", 4), (alice_week["class_id"], MON, "Sam", 9)):
            gradebook = client.get(f"/gradebook/classes/{cid}", params={"term_id": "all"})
            gradebook.raise_for_status()
            column = next(row for row in gradebook.json()["columns"] if row["assignment_id"] == sheet)
            assert column["date"] == day
            student, = gradebook.json()["students"]
            assert student["display_name"] == name
            assert student["cells"][column["key"]]["earned"] == score


class TestIsolation:
    def test_other_teacher_cannot_see_change_or_delete(self, teachers, alice_week):
        a, b = teachers
        item = httpx.post(f"{BASE}/items", headers=_auth(a), timeout=15,
                          json={"date": FRI, "kind": "reminder", "title": "Alice only"}).json()

        # B's own calendar for the same days is empty, with or without a class.
        body = httpx.get(f"{BASE}/days", headers=_auth(b), params={"start": MON, "end": FRI}, timeout=15).json()
        assert all(d["items"] == [] and d["school"] is None for d in body["days"])

        # B cannot read A's class through the calendar.
        r = httpx.get(f"{BASE}/days", headers=_auth(b), timeout=15,
                      params={"start": MON, "end": FRI, "class_id": alice_week["class_id"]})
        assert r.status_code == 403, r.text

        # B cannot edit or delete A's item.
        r = httpx.put(f"{BASE}/items/{item['item_id']}", headers=_auth(b), timeout=15,
                      json={"date": FRI, "kind": "note", "title": "Taken over"})
        assert r.status_code == 403, r.text
        r = httpx.delete(f"{BASE}/items/{item['item_id']}", headers=_auth(b), timeout=15)
        assert r.status_code == 403, r.text

        # It is untouched for A.
        body = httpx.get(f"{BASE}/days", headers=_auth(a), params={"start": FRI, "end": FRI}, timeout=15).json()
        assert [(i["title"], i["kind"]) for i in body["days"][0]["items"]] == [("Alice only", "reminder")]
        httpx.delete(f"{BASE}/items/{item['item_id']}", headers=_auth(a), timeout=15)

    def test_an_item_always_belongs_to_the_caller(self, teachers):
        """A teacher_id in the body is ignored: the token decides the owner."""
        a, b = teachers
        r = httpx.post(f"{BASE}/items", headers=_auth(b), timeout=15, json={
            "date": MON, "kind": "note", "title": "Mine", "teacher_id": a["teacher_id"]})
        assert r.status_code == 201, r.text
        mine = httpx.get(f"{BASE}/days", headers=_auth(b), params={"start": MON, "end": MON}, timeout=15).json()
        theirs = httpx.get(f"{BASE}/days", headers=_auth(a), params={"start": MON, "end": MON}, timeout=15).json()
        assert [i["title"] for i in mine["days"][0]["items"]] == ["Mine"]
        assert "Mine" not in [i["title"] for i in theirs["days"][0]["items"]]
        httpx.delete(f"{BASE}/items/{r.json()['item_id']}", headers=_auth(b), timeout=15)
