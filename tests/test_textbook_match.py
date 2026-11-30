"""Which HMH lesson a calendar day is: suggested by Lulia, used only when the teacher says so (Phase 115)."""
from datetime import date, timedelta
from uuid import uuid4

import pytest

from src.lms_agents.tools import class_textbook as ct, pacing_week, textbook_match as tm
from src.lms_agents.tools.lesson_standards import lesson_key
from tests.test_lesson_standards import _lesson, _Model, _teacher_class

PAGES = [
    {"unit_number": u, "lesson_number": n, "unit_name": unit, "title": title, "first_page": first, "last_page": first + 3,
     "book_id": "G5_PSE", "book_title": "HMH-Into Math Grade 5 Student"}
    for u, n, unit, title, first in (
        (2, 1, "Understand Division of Whole Numbers", "Relate Multiplication to Division", 33),
        (4, 1, "Expressions", "Write Numerical Expressions", 75),
        (6, 1, "Understand Addition and Subtraction of Fractions with Unlike Denominators", "Represent Fraction Sums and Differences", 129),
        (6, 2, "Understand Addition and Subtraction of Fractions with Unlike Denominators", "Represent Addition with Different-Sized Parts", 133),
        (6, 4, "Understand Addition and Subtraction of Fractions with Unlike Denominators", "Rewrite Fractions with a Common Denominator", 141),
        (7, 4, "Add and Subtract Fractions and Mixed Numbers with Unlike Denominators", "Rename Mixed Numbers to Subtract", 161))]


def _row(unit, number, title, **extra):
    return {"lesson_ref": extra.pop("ref", uuid4().hex.upper()), "program_id": "IM_NL20_G5", "program_name": "Into Math: Grade 5",
            "unit_label": f"Module {unit}", "unit_name": extra.pop("unit_name", "Fractions"), "unit_number": unit,
            "lesson_label": f"Lesson {number}", "lesson_number": number, "title": title, "hmh_url": f"https://www.hmhco.com/ui/#/{unit}-{number}",
            "i_can": None, "target_standards": [], "review_standards": [], "unknown_standards": [], "standards_read_at": None, "pieces": [], **extra}


def _by_key(rows, pages):
    return {c["key"]: c for c in tm.candidates(rows, pages)}


def test_the_list_is_every_lesson_of_the_book_whichever_was_read_first():
    rows = [_row(6, 2, "Represent Addition with Different-Sized Parts")]
    found = tm.candidates(rows, PAGES)
    assert [c["key"] for c in found] == ["2.1", "4.1", "6.1", "6.2", "6.4", "7.4"]
    both = next(c for c in found if c["key"] == "6.2")
    assert both["row"] is rows[0] and both["page"]["first_page"] == 133
    assert tm.public_candidate(both)["book_pages"] == "133–136"
    # Science numbers its units within each discipline: the number is not one lesson, so HMH's own id is the key.
    science = [_row(1, 1, "Cell Structure and Function", ref="A" * 32, unit_name="Cells"),
               _row(1, 1, "The Earth-Sun-Moon System", ref="B" * 32, unit_name="Patterns in the Solar System")]
    assert sorted(_by_key(science, [])) == ["A" * 32, "B" * 32]


@pytest.mark.parametrize("title,doubt", [
    ("L1 write expressions", True), ("L1", False), ("L1 - on your own · Practice page · Shared drive", False),
    ("L1 relate multiplication and division", False), ("L1 sticks and stones", False)])
def test_a_number_under_an_old_heading_is_doubted_when_the_words_name_another_lesson(title, doubt):
    by_key = _by_key([], PAGES)
    assert tm.doubtful(title, by_key["2.1"], by_key.values()) is doubt
    hmh, source = tm.resolve({"name": "Module 2"}, {"title": title}, {}, by_key, [])
    assert ([c["key"] for c in hmh], source) == (([], None) if doubt else (["2.1"], "page"))


def _unit():
    return [{"name": "Module 6", "lessons": [_lesson("Adding fractions · Unlike denominators"), _lesson("Games day"),
                                             _lesson("L1 · Fraction sums")]}]


def test_only_the_teachers_own_answer_reaches_a_day():
    rows = [_row(6, 1, "Represent Fraction Sums and Differences", target_standards=["5.NF.2"], i_can="I can model sums.",
                 standards_read_at="now"),
            _row(6, 2, "Represent Addition with Different-Sized Parts", target_standards=["5.NF.1"], i_can="I can add.",
                 standards_read_at="now")]
    key = lesson_key("Module 6", "Adding fractions · Unlike denominators")
    units = _unit()
    ct.enrich_units(units, rows, PAGES, "print", {key: {"keys": ["6.1", "6.2"], "source": "suggested", "listed": 6}})
    assert "textbook" not in units[0]["lessons"][0] and "book_pages" not in units[0]["lessons"][0]    # a suggestion does nothing

    units = _unit()
    links = {key: {"keys": ["6.1", "6.2"], "source": "teacher", "listed": 6},
             lesson_key("Module 6", "Games day"): {"keys": [], "source": "teacher", "listed": 6},
             lesson_key("Module 6", "L1 · Fraction sums"): {"keys": ["7.4"], "source": "teacher", "listed": 6}}
    assert ct.enrich_units(units, rows, PAGES, "print", links) == 2
    first, games, numbered = units[0]["lessons"]
    assert first["book_pages"] == "129–132, 133–136" and first["target_standards"] == ["5.NF.2", "5.NF.1"]
    assert first["textbook"]["title"] == "Represent Fraction Sums and Differences; Represent Addition with Different-Sized Parts"
    assert first["standards_from"] == "textbook" and [p["label"] for p in first["textbook"]["parts"]] == ["Lesson 1", "Lesson 2"]
    assert "textbook" not in games and "book_pages" not in games                                     # "none of HMH's"
    assert numbered["book_pages"] == "161–164" and numbered["textbook"]["title"] == "Rename Mixed Numbers to Subtract"   # over its number


def test_a_lesson_of_several_days_takes_its_hmh_lessons_one_after_the_other():
    for parts, days, expected in ((["a", "b"], 2, [["a"], ["b"]]), (["a"], 2, [["a"], ["a"]]), (["a", "b", "c"], 2, [["a"], ["b", "c"]]),
                                  (["a", "b"], 3, [["a"], ["a"], ["b"]]), (["a", "b"], 1, [["a", "b"]])):
        assert [tm.parts_for_day(parts, day, days) for day in range(1, days + 1)] == expected, (parts, days)
    rows = [_row(6, 1, "Represent Fraction Sums and Differences", i_can="I can model sums."),
            _row(6, 2, "Represent Addition with Different-Sized Parts", i_can="I can add.")]
    lesson = _lesson("Adding fractions", periods=2, planned_date="2026-12-01", planned_dates=["2026-12-01", "2026-12-02"],
                     status="pending", periods_taught=0)
    units = [{"name": "Module 6", "lessons": [lesson]}]
    ct.enrich_units(units, rows, PAGES, "print", {lesson_key("Module 6", "Adding fractions"): {"keys": ["6.1", "6.2"], "source": "teacher", "listed": 6}})
    options = pacing_week.pacing_options({"revision": 1, "program": "p", "edition": "e", "units": units}, [date(2026, 12, 1), date(2026, 12, 2)])
    week = pacing_week.resolve_pacing(options, 1, options["days"])
    assert (week["tue"]["book_pages"], week["wed"]["book_pages"]) == ("129–132", "133–136")
    assert (week["tue"]["i_can"], week["wed"]["i_can"]) == ("I can model sums.", "I can add.")
    assert week["wed"]["textbook"]["title"] == "Represent Addition with Different-Sized Parts" and "parts" not in week["wed"]["textbook"]
    assert week["wed"]["hmh_url"].endswith("6-2") and lesson["textbook"]["parts"]                      # the map keeps them


def test_what_the_bookmark_still_has_to_read():
    today = date(2026, 11, 30)
    units = [{"name": "Module 6", "lessons": [_lesson(title, planned_date=day) for title, day in (
        ("Adding fractions", "2026-12-01"), ("Add mixed numbers", "2026-12-07"), ("Review", "2026-12-14"), ("Games day", "2026-12-16"),
        ("Subtracting", "2026-12-03"))]}]
    rows = [_row(6, 1, "Represent Fraction Sums and Differences", ref="A" * 32)]
    links = {lesson_key("Module 6", title): {"keys": keys, "source": "teacher", "listed": 6}
             for title, keys in (("Adding fractions", ["6.1"]), ("Add mixed numbers", ["7.4"]), ("Games day", []))}
    need = ct.needs_for(units, rows, today, PAGES, links)
    assert need["refs"] == [{"ref": "A" * 32, "program_id": "IM_NL20_G5"}] and need["modules"] == [7]    # 7.4 is known by its pages only
    assert need["matched"] == 4 and need["unmatched"] == 1                                              # "Subtracting" is the one left


SOON = [(date.today() + timedelta(days=n)).isoformat() for n in (1, 2, 3, 4)]


def _book(class_id, teacher, pages=PAGES):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth

    client = TestClient(app, headers=_auth(teacher))
    fields = ("unit_number", "unit_name", "lesson_number", "title", "first_page", "last_page")
    saved = client.put(f"/api/v1/textbook/classes/{class_id}/book", json={"book": {
        "id": "G5_PSE", "title": "HMH-Into Math Grade 5 Student", "lessons": [{k: p[k] for k in fields} for p in pages]}})
    assert saved.status_code == 200, saved.text
    return client


def _sources(body):
    return {item["title"]: item["source"] for item in body["lessons"]}


def test_lulia_suggests_and_the_teacher_decides():
    from src.lms_agents.tools.class_pacing import load_pacing

    fractions, mixed, games = "Adding fractions · Unlike denominators", "Subtract mixed numbers", "Games with Avery Stone"
    words = [(fractions, SOON[0]), (mixed, SOON[1]), (games, SOON[2]), ("Test", SOON[3])]
    teacher, class_id, _, ids, clean = _teacher_class("tbmatch", lessons=words)
    try:
        client = _book(class_id, teacher)
        model = _Model(lambda prompt: {"lessons": [{"index": 0, "textbook": ["6.1", "6.2", "9.9"]}, {"index": 1, "textbook": ["8.8"]},
                                                   {"index": 2, "textbook": []}]})
        got = tm.suggest(class_id, teacher["teacher_id"], client=model)
        by = {item["title"]: item for item in got["lessons"]}
        assert by[fractions]["keys"] == ["6.1", "6.2"]                                        # 9.9 is no lesson of the book
        assert by[mixed]["keys"] == ["7.4"]                                                   # no real answer: code matched its words
        assert (by[games]["keys"], by[games]["source"]) == ([], "suggested")
        assert "Test" not in by and got["waiting"] == 2 and len(model.prompts) == 1             # "found none" waits for nobody
        assert "Avery" not in model.prompts[0] and "pp. 129–132" in model.prompts[0]
        assert all("textbook" not in lesson and "book_pages" not in lesson for lesson in load_pacing(class_id)["units"][0]["lessons"])
        assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["pacing"] == {"lessons": 4, "matched": 0, "with_pages": 0}

        again = tm.suggest(class_id, teacher["teacher_id"], client=model)                      # asked about once
        assert len(model.prompts) == 1 and again["waiting"] == 2

        url = f"/api/v1/textbook/classes/{class_id}/matches"
        used = client.put(url, json={"choices": [{"lesson_id": ids[fractions], "keys": ["6.2", "6.1"]}, {"lesson_id": ids[games], "keys": []}]})
        assert used.status_code == 200, used.text
        assert _sources(used.json()) == {fractions: "teacher", mixed: "suggested", games: "teacher"}
        day = load_pacing(class_id)["units"][0]["lessons"][0]
        assert day["book_pages"] == "129–132, 133–136" and day["textbook"]["from"] == "teacher"   # in the book's order
        assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["pacing"]["with_pages"] == 1
        need = client.get("/api/v1/textbook/needs").json()["classes"][0]
        assert need["modules"] == [6] and need["unmatched"] + need["unnamed"] <= 1

        forgot = client.put(url, json={"choices": [{"lesson_id": ids[games], "keys": None}]}).json()
        assert _sources(forgot)[games] is None

        bad = client.put(url, json={"choices": [{"lesson_id": ids[mixed], "keys": ["7.4"]}, {"lesson_id": ids[games], "keys": ["99.1"]}]})
        assert bad.status_code in (400, 422) and "no longer in this class" in bad.json()["error"]
        assert _sources(client.get(url).json())[mixed] == "suggested"                           # all of them or none
        assert client.put(url, json={"choices": [{"lesson_id": str(uuid4()), "keys": []}]}).status_code == 404
    finally:
        clean()


def test_a_longer_list_is_looked_at_again_and_a_choice_is_never_replaced():
    teacher, class_id, _, ids, clean = _teacher_class("tbagain", lessons=[("Adding fractions", SOON[0]), ("Subtract mixed numbers", SOON[1])])
    try:
        client = _book(class_id, teacher, PAGES[2:4])
        model = _Model(lambda prompt: {"lessons": [{"index": i, "textbook": []} for i in range(2)]})
        tm.suggest(class_id, teacher["teacher_id"], client=model)
        client.put(f"/api/v1/textbook/classes/{class_id}/matches", json={"choices": [{"lesson_id": ids["Adding fractions"], "keys": ["6.1"]}]})
        _book(class_id, teacher)
        second = _Model(lambda prompt: {"lessons": [{"index": 0, "textbook": ["7.4"]}]})
        got = {i["title"]: i for i in tm.suggest(class_id, teacher["teacher_id"], client=second)["lessons"]}
        assert "Adding fractions" not in second.prompts[0].split("TEXTBOOK LESSONS")[0]
        assert got["Subtract mixed numbers"]["keys"] == ["7.4"]
        assert (got["Adding fractions"]["keys"], got["Adding fractions"]["source"]) == (["6.1"], "teacher")
    finally:
        clean()


def test_a_drive_lessons_words_need_a_class_list():
    teacher, class_id, _, _, clean = _teacher_class("tbnolist", roster=False, lessons=[("Subtract mixed numbers", SOON[0]), ("Borrowing from the whole", SOON[1])])
    try:
        _book(class_id, teacher)
        model = _Model(lambda prompt: {"lessons": []})
        got = tm.suggest(class_id, teacher["teacher_id"], client=model)
        assert model.prompts == [] and got["note"] == tm.NO_CLASS_LIST
        assert _sources(got) == {"Subtract mixed numbers": "suggested", "Borrowing from the whole": None}
    finally:
        clean()


def test_another_teacher_sees_and_changes_nothing():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth, _register

    teacher, class_id, _, ids, clean = _teacher_class("tbmine", lessons=[("Adding fractions", SOON[0])])
    try:
        _book(class_id, teacher)
        other = TestClient(app, headers=_auth(_register("tbother")))
        url = f"/api/v1/textbook/classes/{class_id}/matches"
        assert other.get(url).status_code == 403 and other.post(f"{url}/suggest").status_code == 403
        assert other.put(url, json={"choices": [{"lesson_id": ids["Adding fractions"], "keys": []}]}).status_code == 403
        assert TestClient(app).get(url).status_code in (401, 403)
    finally:
        clean()


def test_next_week_says_how_many_lessons_have_no_hmh_lesson():
    today = date.today()
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    teacher, class_id, _, ids, clean = _teacher_class("tbweek", lessons=[
        ("Adding fractions", monday.isoformat()), ("Subtract mixed numbers", (monday + timedelta(days=1)).isoformat())])
    try:
        client = _book(class_id, teacher)

        def focus():
            return client.get(f"/api/v1/next-week/focus?class_id={class_id}&week_start={monday.isoformat()}").json()["pacing"]

        assert focus()["hmh_open"] == 2
        client.put(f"/api/v1/textbook/classes/{class_id}/matches", json={"choices": [{"lesson_id": ids["Adding fractions"], "keys": ["6.1"]}]})
        after = focus()
        assert after["hmh_open"] == 1
        assert {lesson["title"]: lesson.get("book_pages") for lesson in after["lessons"]} == {"Adding fractions": "129–132", "Subtract mixed numbers": None}
    finally:
        clean()
