"""The HMH tab of Curriculum: everything the bookmark saved for a class, in order (Phase 123)."""
from datetime import date, datetime, timezone

from src.lms_agents.tools import textbook_shelf as ts
from src.lms_agents.tools.lesson_standards import lesson_key
from tests.test_lesson_standards import _lesson, _teacher_class
from tests.test_textbook_match import PAGES, SOON, _book, _row

TODAY = date(2026, 11, 30)
LIFE, EARTH, MORE = "A" * 32, "B" * 32, "C" * 32


def _shelve(rows, pages=(), units=(), links=None, taught=()):
    return ts.shelve(list(rows), list(pages), "print", list(units), links or {}, set(taught), TODAY)


def _teacher(keys):
    return {"keys": keys, "source": "teacher", "listed": 6, "kept_at": None}


def test_the_student_books_lessons_are_listed_with_the_ones_read_in_hmh():
    rows = [_row(6, 2, "Represent Addition with Different-Sized Parts", unit_name="Fractions in HMH's words")]
    got = _shelve(rows, PAGES)
    assert [(u["program"], u["label"], u["name"], [(x["label"], x["book_only"]) for x in u["lessons"]]) for u in got["units"]] == [
        ("Into Math: Grade 5", "Module 2", "Understand Division of Whole Numbers", [("Lesson 1", True)]),
        ("Into Math: Grade 5", "Module 4", "Expressions", [("Lesson 1", True)]),
        # filed in the unit HMH's own page named, not a second Module 6
        ("Into Math: Grade 5", "Module 6", "Fractions in HMH's words", [("Lesson 1", True), ("Lesson 2", False), ("Lesson 4", True)]),
        ("Into Math: Grade 5", "Module 7", "Add and Subtract Fractions and Mixed Numbers with Unlike Denominators", [("Lesson 4", True)])]
    assert got["totals"] == {"lessons": 6, "standards_read": 0, "with_pages": 6, "on_calendar": 0}
    only_book = _shelve([], PAGES)
    assert {u["program"] for u in only_book["units"]} == {"HMH-Into Math Grade 5 Student"} and only_book["book"]["lessons"] == 6
    assert all(x["hmh_url"] is None for u in only_book["units"] for x in u["lessons"])


def test_science_is_listed_under_its_disciplines_in_order():
    science = {"program_name": "Into Science: Grades 6-8"}
    rows = [_row(1, 2, "Weathering", ref=EARTH, unit_name="Earth", group_name="Discipline 2: Earth Science", **{}),
            _row(1, 2, "Cell Structure and Function", ref=LIFE, unit_name="Cells", group_name="Discipline 1: Life Science"),
            _row(1, 1, "Characteristics of Life", ref=MORE, unit_name="Cells", group_name="Discipline 1: Life Science")]
    for row in rows:
        row.update(science)
    got = _shelve(rows)
    assert [(u["group"], [x["title"] for x in u["lessons"]]) for u in got["units"]] == [
        ("Discipline 1: Life Science", ["Characteristics of Life", "Cell Structure and Function"]), ("Discipline 2: Earth Science", ["Weathering"])]
    assert len({u["key"] for u in got["units"]}) == 2


def test_each_lesson_has_its_days_and_a_suggestion_gives_none():
    rows = [_row(6, 1, "Represent Fraction Sums and Differences"), _row(6, 2, "Represent Addition with Different-Sized Parts")]
    two = _lesson("Adding fractions", periods=2, planned_date="2026-12-01", planned_dates=["2026-12-01", "2026-12-02"])
    short = _lesson("Both in one", periods=1, planned_date="2026-12-03")
    undated = _lesson("No date")
    guess = _lesson("A guess", planned_date="2026-12-04")
    gone = _lesson("Adding fractions", planned_date="2026-12-09", archived=True)
    units = [{"name": "Fractions", "lessons": [two, short, undated, guess, gone]}]
    links = {lesson_key("Fractions", "Adding fractions"): _teacher(["6.1", "6.2"]), lesson_key("Fractions", "Both in one"): _teacher(["6.1", "6.2"]),
             lesson_key("Fractions", "No date"): _teacher(["6.2"]),
             lesson_key("Fractions", "A guess"): {"keys": ["6.1"], "source": "suggested", "listed": 2, "kept_at": None}}
    got = _shelve(rows, units=units, links=links)
    days = {x["key"]: [(d["date"], d["title"]) for d in x["days"]] for x in got["units"][0]["lessons"]}
    assert days == {"6.1": [("2026-12-01", "Adding fractions"), ("2026-12-03", "Both in one")],            # one HMH lesson a day
                    "6.2": [("2026-12-02", "Adding fractions"), ("2026-12-03", "Both in one"), (None, "No date")]}
    assert got["totals"]["on_calendar"] == 2
    assert got["calendar"] == {"lessons": 4, "to_check": 1}                      # only the guess waits for the teacher


def test_the_teachers_taught_marks_and_what_was_read_show():
    when = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
    later = datetime(2026, 11, 30, 9, tzinfo=timezone.utc)
    rows = [_row(6, 1, "Sums", target_standards=["5.NF.1", "5.NF.2"], review_standards=["4.NF.3"], unknown_standards=["OH.X.1"], i_can="I can add.",
                 standards_read_at=when, updated_at=when, pieces=[
                     {"title": "Journal 6.1", "component": "Practice and Homework Journal", "group": ""},
                     {"title": "Answers", "component": "Answer Key", "group": "Answer Keys"}]),
            _row(6, 2, "Not read", updated_at=later)]
    got = _shelve(rows, taught=["5.NF.1", "4.NF.3"])
    first, second = got["units"][0]["lessons"]
    assert first["target_standards"] == [{"code": "5.NF.1", "taught": True}, {"code": "5.NF.2", "taught": False}]
    assert first["review_standards"] == [{"code": "4.NF.3", "taught": True}] and first["unknown_standards"] == ["OH.X.1"]
    assert (first["standards_read"], first["read_at"], first["i_can"]) == (True, when.isoformat(), "I can add.")
    assert [p["title"] for p in first["pieces"]] == ["Journal 6.1"]               # never the teacher's answer key
    assert second["standards_read"] is False and got["last_read"] == later.isoformat()
    assert _shelve([])["last_read"] is None and _shelve([])["units"] == []


def test_the_shelf_is_the_teachers_own_and_changes_nothing():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.tools.class_pacing import load_pacing
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _register

    teacher, class_id, _, ids, clean = _teacher_class("shelf", lessons=[("Adding fractions", SOON[0]), ("Subtract mixed numbers", SOON[1])])
    try:
        client = _book(class_id, teacher)
        url = f"/api/v1/textbook/classes/{class_id}/shelf"
        client.put(f"/api/v1/textbook/classes/{class_id}/matches", json={"choices": [{"lesson_id": ids["Adding fractions"], "keys": ["6.1"]}]})
        before = load_pacing(class_id)
        got = client.get(url)
        assert got.status_code == 200, got.text
        body = got.json()
        assert body["totals"] == {"lessons": 6, "standards_read": 0, "with_pages": 6, "on_calendar": 1} and body["last_read"]
        assert body["calendar"] == {"lessons": 2, "to_check": 1} and body["hmh_use"] == "print"
        taught_on = next(x for u in body["units"] for x in u["lessons"] if x["key"] == "6.1")
        assert taught_on["days"] == [{"date": SOON[0], "title": "Adding fractions", "done": False}] and taught_on["book_pages"] == "129–132"
        assert load_pacing(class_id) == before

        # Math kept in a science class by an old bug is never shown (Phase 114).
        _sql("UPDATE classes SET subject = 'Science', name = 'Science' WHERE class_id = %s::uuid", class_id)
        assert client.get(url).json()["units"] == []
        assert TestClient(app, headers=_auth(_register("shelf-other"))).get(url).status_code == 403
        assert TestClient(app).get(url).status_code in (401, 403)
    finally:
        clean()
