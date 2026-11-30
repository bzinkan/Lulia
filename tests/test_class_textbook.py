"""A class's textbook lessons from HMH Ed, read by the teacher's bookmark (Phase 106)."""
import uuid

import pytest

from src.lms_agents.tools import class_textbook as ct

REF = "916F5F15BAE719E89283333F22B49A34"
REF1 = "87177AAC9DB5D29DDE495EE3ADB9BF2E"


def test_module_and_lesson_numbers_are_read_from_hmh_and_from_a_calendar():
    assert ct.unit_number("Module 11") == 11 and ct.unit_number("Module 11: Coordinate planes") == 11
    assert ct.unit_number("Unit 3: The Dynamic Earth") == 3 and ct.unit_number("Mod 4") == 4
    assert ct.unit_number("Fractions") is None
    assert ct.lesson_number("Lesson 2") == 2 and ct.lesson_number("L1 · Decimal song") == 1
    assert ct.lesson_number("3.1 Understand fraction division") == 1
    assert ct.lesson_number("Long division") is None and ct.lesson_number("Review: Lesson 4") == 4


def test_a_reading_keeps_only_a_program_lessons_an_i_can_and_codes():
    raw = {"kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IM_NL20_G6", "name": "Into Math: Grade 6"},
           "lessons": [{"unit_label": "Module 3", "unit_name": "Fraction Division", "label": "Lesson 1",
                        "title": "Understand Fraction Division", "ref": REF1.lower()},
                       {"label": "Lesson 9", "title": "No link", "ref": "javascript:alert(1)"}],
           "lesson": {"ref": REF, "unit_label": "Module 3", "label": "Lesson 2", "title": "Explore Division",
                      "i_can": "I can divide two fractions.", "standards": ["OH.Math.6.NS.1", "<script>", "6.NS.7a"],
                      "standards_shown": True}, "students": ["never"]}
    clean = ct.clean_reading(raw)
    assert [lesson["ref"] for lesson in clean["lessons"]] == [REF1]
    assert clean["lessons"][0]["unit_number"] == 3 and clean["lessons"][0]["number"] == 1
    assert clean["lesson"]["standards"] == ["OH.Math.6.NS.1", "6.NS.7a"] and clean["lesson"]["number"] == 2
    assert "students" not in clean
    assert ct.hmh_lesson_url("IM_NL20_G6", REF.lower()).endswith(f"/allResources/IM_NL20_G6/pCID/{REF}")
    for bad in ({**raw, "publisher": "ixl"}, {**raw, "program": {"id": "x y", "name": "Z"}}, {**raw, "lessons": [], "lesson": None}):
        with pytest.raises(ct.TextbookProblem):
            ct.clean_reading(bad)


def _row(unit, number, title, **extra):
    return {"unit_number": unit, "lesson_number": number, "title": title, "hmh_url": f"https://www.hmhco.com/ui/#/x{unit}{number}",
            "target_standards": extra.get("target", []), "review_standards": extra.get("review", []),
            "i_can": extra.get("i_can"), "program_name": "Into Math: Grade 6", "lesson_label": f"Lesson {number}",
            "unit_name": "Fraction Division", "standards_read_at": extra.get("read")}


def test_a_calendar_lesson_takes_its_textbook_lesson_but_never_loses_the_teachers_own_values():
    rows = [_row(3, 1, "Understand Fraction Division", target=["6.NS.1"], review=["5.NF.4"], i_can="I can divide.", read=True),
            _row(3, 2, "Explore Division of Fractions with Unlike Denominators"),
            _row(11, 1, "Polygons on the Coordinate Plane")]
    units = [
        {"name": "Module 3: Fraction Division", "lessons": [
            {"title": "L1 · Fraction strips", "target_standards": [], "review_standards": []},
            {"title": "L2 · Unlike denominators", "target_standards": ["6.NS.1"], "review_standards": [],
             "hmh_url": "https://www.hmhco.com/ui/#/discover/IM_NL20_G6"},
            {"title": "Quiz", "target_standards": [], "review_standards": []},
        ]},
        {"name": "Coordinate planes", "lessons": [
            {"title": "Polygons on the coordinate plane: practice", "target_standards": [], "review_standards": []}]},
        {"name": "Module 3", "lessons": [{"title": "L1", "archived": True, "target_standards": [], "review_standards": []}]},
    ]
    assert ct.enrich_units(units, rows) == 3
    first, second, quiz = units[0]["lessons"]
    assert first["target_standards"] == ["6.NS.1"] and first["review_standards"] == ["5.NF.4"] and first["i_can"] == "I can divide."
    assert first["hmh_url"].endswith("x31") and first["textbook"]["title"] == "Understand Fraction Division"
    assert second["target_standards"] == ["6.NS.1"] and second["hmh_url"].endswith("IM_NL20_G6")   # the teacher's own stay
    assert "textbook" not in quiz
    assert units[1]["lessons"][0]["textbook"]["title"] == "Polygons on the Coordinate Plane"    # by title, with no numbers
    assert "textbook" not in units[2]["lessons"][0]
    assert ct.enrich_units(units, []) == 0


def test_science_units_numbered_in_each_discipline_match_by_title():
    rows = [_row(1, 1, "Cell Structure and Function"), _row(1, 1, "Circulation in Earth's Atmosphere")]
    units = [{"name": "Unit 1: Cells", "lessons": [{"title": "Lesson 1 Cell structure and function", "target_standards": []}]}]
    assert ct.enrich_units(units, rows) == 1 and units[0]["lessons"][0]["textbook"]["title"] == "Cell Structure and Function"
    units = [{"name": "Unit 1", "lessons": [{"title": "Lesson 1", "target_standards": []}]}]
    assert ct.enrich_units(units, rows) == 0          # two Unit 1 Lesson 1s and no words to tell them apart


def test_saving_readings_splits_hmh_codes_and_the_calendar_takes_them():
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools.class_pacing import load_pacing
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("textbook"), _register("textbook-other")
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '6' WHERE class_id = %s::uuid", class_id)
    _sql("UPDATE teachers SET state_code = 'OH' WHERE teacher_id = %s::uuid", teacher["teacher_id"])
    framework, stem = str(uuid.uuid4()), f"T{uuid.uuid4().hex[:6].upper()}"
    _sql("""INSERT INTO standards_frameworks (framework_id, name, tier, priority, uploaded_by)
            VALUES (%s::uuid, 'Textbook test', 'custom', 1, %s::uuid)""", framework, teacher["teacher_id"])
    for code, grade in ((f"6.{stem}.1", "6"), (f"6.{stem}.7a", "6"), (f"5.{stem}.4", "5")):
        _sql("""INSERT INTO standards (framework_id, code, description, grade_level, subject)
                VALUES (%s::uuid, %s, 'A textbook fixture.', %s, 'Math')""", framework, code, grade)
    lesson_id = str(uuid.uuid4())
    _sql("INSERT INTO class_pacing_maps (class_id, revision, map_data) VALUES (%s::uuid, 1, %s)", class_id, Json({
        "program": "DeSales calendar", "edition": "2026", "units": [{"id": str(uuid.uuid4()), "name": "Module 3: Fraction Division", "lessons": [
            {"id": lesson_id, "title": "L2 · Dividing unlike fractions", "objective": "L2", "periods": 1, "target_standards": [],
             "review_standards": [], "hmh_url": None, "kind": "lesson", "archived": False, "source": "google_drive"}]}]}))
    client = TestClient(app, headers=_auth(teacher))
    module = {"kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IM_NL20_G6", "name": "Into Math: Grade 6"},
              "lessons": [{"unit_label": "Module 3", "unit_name": "Fraction Division", "label": f"Lesson {n}",
                           "title": title, "ref": ref} for n, title, ref in ((1, "Understand Fraction Division", REF1),
                                                                              (2, "Explore Division of Fractions", REF))]}
    try:
        saved = client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": module})
        assert saved.status_code == 200, saved.text
        body = saved.json()
        assert body["saved"] == 2 and [l["lesson_label"] for l in body["lessons"]] == ["Lesson 1", "Lesson 2"]
        assert body["pacing"] == {"lessons": 1, "matched": 1, "with_pages": 0}
        assert not body["lessons"][1]["standards_read"]

        lesson = {**module, "lessons": [], "lesson": {
            "ref": REF, "unit_label": "Module 3", "unit_name": "Fraction Division", "label": "Lesson 2",
            "title": "Explore Division of Fractions", "i_can": "I can divide two fractions with unlike denominators.",
            "standards": [f"OH.Math.5.{stem}.4", f"OH.Math.6.{stem}.1", f"OH.Math.6.{stem}.7a", "OH.Math.9.ZZ.1"],
            "standards_shown": True}}
        kept = client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": lesson}).json()
        assert kept["lesson"]["target_standards"] == [f"6.{stem}.1", f"6.{stem}.7a"]
        assert kept["lesson"]["review_standards"] == [f"5.{stem}.4"]
        assert kept["lesson"]["unknown_standards"] == ["OH.Math.9.ZZ.1"]
        assert kept["lessons"][1]["standards_read"] and kept["lessons"][1]["i_can"].startswith("I can divide")

        paced = load_pacing(class_id)["units"][0]["lessons"][0]
        assert paced["target_standards"] == [f"6.{stem}.1", f"6.{stem}.7a"] and paced["review_standards"] == [f"5.{stem}.4"]
        assert paced["hmh_url"] == f"https://www.hmhco.com/ui/#/allResources/IM_NL20_G6/pCID/{REF}"
        assert paced["i_can"].startswith("I can divide") and paced["textbook"]["title"] == "Explore Division of Fractions"
        assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["pacing"]["matched"] == 1

        stranger = TestClient(app, headers=_auth(other))
        assert stranger.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": module}).status_code == 403
        assert stranger.get(f"/api/v1/textbook/classes/{class_id}").status_code == 403
        assert client.put(f"/api/v1/textbook/classes/{class_id}/hmh",
                          json={"reading": {**module, "publisher": "ixl"}}).status_code == 422
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def test_what_the_calendar_needs_from_hmh_in_the_next_four_weeks():
    """Phase 107: the bookmark opens only the modules and lessons the calendar's next four weeks use."""
    from datetime import date
    today = date(2026, 11, 30)
    lesson = lambda title, day, **extra: {"title": title, "planned_date": day, "target_standards": [], **extra}  # noqa: E731
    units = [
        {"name": "Module 5: Volume", "lessons": [lesson("L3 · Volume review", "2026-11-10")]},              # taught already
        {"name": "Module 6: Understand +,- fractions", "lessons": [lesson("L1 · Represent sums", "2026-11-30"),
                                                                     lesson("L2 · Different-sized parts", "2026-12-01"),
                                                                     lesson("Quiz", "2026-12-02", kind="assessment")]},
        {"name": "Module 7", "lessons": [lesson("L1", "2026-12-08")]},
        {"name": "Fractions review", "lessons": [lesson("Games day", "2026-12-04")]},
        {"name": "Module 9", "lessons": [lesson("L1", "2027-02-01")]},                                     # too far ahead
    ]
    need = ct.needs_for(units, [], today)
    assert need["modules"] == [6, 7] and need["refs"] == [] and need["window"] == 4 and need["unnamed"] == 1
    rows = [{**_row(6, 1, "Represent Fraction Sums and Differences", read=True), "lesson_ref": "A" * 32, "program_id": "IM_NL20_G5"},
            {**_row(6, 2, "Represent Addition with Different-Sized Parts"), "lesson_ref": "B" * 32, "program_id": "IM_NL20_G5"},
            {**_row(6, 4, "Rewrite Fractions with a Common Denominator"), "lesson_ref": "C" * 32, "program_id": "IM_NL20_G5"}]
    rows = [{**row, "standards_read_at": row["standards_read_at"] or None} for row in rows]
    need = ct.needs_for(units, rows, today)
    assert need["modules"] == [7]                                         # Module 6 is read; Module 7 is not yet
    assert need["refs"] == [{"ref": "B" * 32, "program_id": "IM_NL20_G5"}]  # only the one the calendar uses, unread
    assert need["matched"] == 2
    undated = [{"name": "Module 1", "lessons": [lesson("L1", None, status="completed")]},
               {"name": "Module 2", "lessons": [lesson("L1", None)]}, {"name": "Module 3", "lessons": [lesson("L1", None)]},
               {"name": "Module 4", "lessons": [lesson("L1", None)]}]
    for unit in undated:
        unit["lessons"][0].pop("planned_date")
    assert ct.needs_for(undated, [], today)["modules"] == [2, 3]           # no dates: the next two units not taught


def test_needs_are_listed_for_the_teachers_own_classes_with_a_calendar():
    from datetime import date, timedelta

    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("textbook-needs"), _register("textbook-needs-other")
    with_calendar, without = _new_class(teacher), _new_class(teacher)
    soon = (date.today() + timedelta(days=2)).isoformat()
    _sql("INSERT INTO class_pacing_maps (class_id, revision, map_data) VALUES (%s::uuid, 1, %s)", with_calendar, Json({
        "program": "Calendar", "edition": "2026", "units": [{"id": str(uuid.uuid4()), "name": "Module 6: Fractions", "lessons": [
            {"id": str(uuid.uuid4()), "title": "L1 · Sums", "objective": "L1", "periods": 1, "target_standards": [], "review_standards": [],
             "hmh_url": None, "kind": "lesson", "archived": False, "planned_date": soon}]}]}))
    mine = TestClient(app, headers=_auth(teacher)).get("/api/v1/textbook/needs").json()
    assert [c["class_id"] for c in mine["classes"]] == [with_calendar] and without not in str(mine)
    assert mine["classes"][0]["modules"] == [6] and mine["classes"][0]["program"] is None
    assert TestClient(app, headers=_auth(other)).get("/api/v1/textbook/needs").json()["classes"] == []


PIECES = [
    {"group": "Planning", "title": "Represent Fraction Sums and Differences", "component": "Teacher eBook"},
    {"group": "Warm-up", "title": "Problem of the Day: Represent Fraction Sums and Differences", "component": "Problem of the Day"},
    {"group": "Instruction", "title": "Spark Your Learning - Represent Fraction Sums and Differences", "component": "Interactive Lesson"},
    {"group": "Independent Activities", "title": "More Practice/Homework: Represent Fraction Sums and Differences", "component": "Practice and Homework Journal"},
    {"group": "Independent Activities", "title": "On Your Own: Represent Fraction Sums and Differences", "component": "Interactive Lesson"},
    {"group": "Collaborative Activities", "title": "On Track: Represent Fraction Sums and Differences", "component": "Small Group Mini Lesson"},
    {"group": "Wrap-up", "title": "Exit Ticket: Represent Fraction Sums and Differences", "component": "Exit Ticket"},
    {"group": "Answer Keys", "title": "More Practice/Homework: Represent Fraction Sums and Differences - Answer Key", "component": "Practice and Homework Journal"},
]


def test_pieces_are_suggested_as_the_class_uses_hmh():
    """Phase 108: print for Brian (student book and PDFs), online for a teacher whose students work in HMH, or both."""
    assert ct.piece_kind("Practice and Homework Journal") == "print" and ct.piece_kind("Interactive Lesson") == "online"
    assert ct.piece_kind("Teacher eBook") == "teacher" and ct.piece_kind("Small Group Mini Lesson") == "teacher"
    assert ct.piece_kind("Practice and Homework Journal", "Answer Keys") == "teacher"
    printed = ct.pieces_for(PIECES, "print")
    assert [p["component"] for p in printed] == ["Problem of the Day", "Practice and Homework Journal", "Exit Ticket"]
    online = ct.pieces_for(PIECES, "online")
    assert [p["title"].split(":")[0].split(" - ")[0] for p in online] == ["Spark Your Learning", "On Your Own"]
    assert len(ct.pieces_for(PIECES, "both")) == 5 and ct.pieces_for(PIECES, "nonsense") == printed
    assert ct.clean_pieces([{"title": "<b>x</b>", "component": ""}, "junk", PIECES[1], PIECES[1]]) == [PIECES[1]]
    assert ct.page_range(129, 132) == "129–132" and ct.page_range(129, None) == "129" and ct.page_range(None, 5) is None


def test_a_calendar_lesson_gets_its_book_pages_and_pieces_and_lulia_skips_what_hmh_covers():
    from src.lms_agents.tools import day_shape, pacing_week
    rows = [{**_row(6, 1, "Represent Fraction Sums and Differences", read=True), "pieces": PIECES}]
    pages = [{"unit_number": 6, "lesson_number": 1, "first_page": 129, "last_page": 132},
             {"unit_number": 6, "lesson_number": 2, "first_page": 133, "last_page": 136}]
    units = [{"name": "Module 6: Understand +,- fractions", "lessons": [
        {"title": "L1 · Fraction sums", "target_standards": []}, {"title": "L2 · Different sizes", "target_standards": [],
                                                                  "hmh_pieces": [{"title": "stale"}]}]}]
    ct.enrich_units(units, rows, pages, "print")
    first, second = units[0]["lessons"]
    assert first["book_pages"] == "129–132" and second["book_pages"] == "133–136"     # pages need no HMH lesson read
    assert [p["component"] for p in first["hmh_pieces"]] == ["Problem of the Day", "Practice and Homework Journal", "Exit Ticket"]
    assert "hmh_pieces" not in second                                                 # a stale list goes
    ct.enrich_units(units, rows, pages, "online")
    assert {p["kind"] for p in units[0]["lessons"][0]["hmh_pieces"]} == {"online"}
    ct.enrich_units(units, rows, pages, "print")

    printed = {**units[0]["lessons"][0], "lesson_id": "L1", "kind": "lesson"}
    assert day_shape.hmh_covers(printed) == {"worksheet", "exit_ticket"}
    assert day_shape.hmh_covers({"book_pages": "133–136"}) == {"worksheet"}
    assert day_shape.hmh_covers({}) == set()
    week = [{"day": "mon", "standards": ["5.NF.2"], "pacing_lesson": printed, "work_orders": []},
            {"day": "tue", "standards": ["5.NF.2"], "pacing_lesson": {"lesson_id": "L2", "kind": "lesson", "book_pages": "133–136"}, "work_orders": []},
            {"day": "wed", "standards": [], "pacing_lesson": {"lesson_id": "L3", "kind": "lesson"}, "work_orders": []}]
    settled = day_shape.settle_materials(week, ["worksheet", "quiz_test"])
    assert [[o["output_template_id"] for o in d["work_orders"]] for d in settled] == [[], ["exit_ticket"], ["worksheet", "exit_ticket"]]
    assert settled[0]["hmh_covers"] == ["exit_ticket", "worksheet"] and "hmh_covers" not in settled[2]

    lines = pacing_week.textbook_lines(printed)
    assert lines[0] == "Student book pp. 129–132" and any(line.startswith("Exit Ticket:") for line in lines)
    days = pacing_week.pacing_model_days({"mon": {"date": "2026-11-30", "title": "L1", "objective": "L1", "kind": "lesson",
                                                  "period_number": 1, "estimated_periods": 1, **printed}}, lambda t: t)
    assert days["mon"]["from_textbook"] == lines


def test_a_book_and_the_classes_hmh_choice_are_kept():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("textbook-book"), _register("textbook-book-other")
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '5' WHERE class_id = %s::uuid", class_id)      # a book is kept for its own grade
    client = TestClient(app, headers=_auth(teacher))
    book = {"id": "G5_PSE", "title": "HMH-Into Math Grade 5 Student", "lessons": [
        {"unit_number": 6, "unit_name": "Fractions", "lesson_number": 1, "title": "Represent Fraction Sums and Differences",
         "first_page": 129, "last_page": 132},
        {"unit_number": 6, "unit_name": "Fractions", "lesson_number": 2, "title": "Bad pages", "first_page": 140, "last_page": 120},
        {"unit_number": "x", "lesson_number": 1, "title": "Bad unit", "first_page": 1}]}
    saved = client.put(f"/api/v1/textbook/classes/{class_id}/book", json={"book": book})
    assert saved.status_code == 200, saved.text
    assert saved.json()["saved"] == 1 and saved.json()["book"] == {"title": "HMH-Into Math Grade 5 Student", "lessons": 1, "modules": [6]}
    assert TestClient(app, headers=_auth(other)).put(f"/api/v1/textbook/classes/{class_id}/book", json={"book": book}).status_code == 403
    assert client.put(f"/api/v1/textbook/classes/{class_id}/book", json={"book": {**book, "lessons": []}}).status_code == 422
    assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["hmh_use"] == "print"
    changed = client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "hmh_use": "online"})
    assert changed.status_code == 200 and changed.json()["hmh_use"] == "online"
    assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["hmh_use"] == "online"
    assert client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "hmh_use": "paper"}).status_code == 422


def test_the_planner_and_the_board_use_the_textbooks_title_and_i_can():
    from src.lms_agents.tools import day_shape, pacing_week
    ref = {"date": "2026-12-01", "unit_name": "Module 3", "title": "L2 · Dividing", "objective": "L2", "kind": "lesson",
           "period_number": 1, "estimated_periods": 1, "source": "google_drive", "i_can": "I can divide two fractions.",
           "textbook": {"title": "Explore Division of Fractions"}}
    days = pacing_week.pacing_model_days({"tue": ref}, lambda text: text, drive_text=False)
    assert days["tue"]["title"] == "Explore Division of Fractions" and days["tue"]["objective"] == "I can divide two fractions."
    plain = pacing_week.pacing_model_days({"tue": {**ref, "i_can": None, "textbook": None}}, lambda text: text, drive_text=False)
    assert plain["tue"]["title"] == "Scheduled standards practice"
    day = {"pacing_lesson": ref, "learning_objectives": ["I can model division."]}
    assert day_shape.learning_objectives(day) == ["I can divide two fractions.", "I can model division."]
