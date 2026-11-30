"""What a teacher saved stays saved and stays shown: curriculum loads, HMH matches, uploaded standards, the Drive map."""
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from src.lms_agents.tools import class_textbook as ct, textbook_match as tm
from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.lesson_standards import lesson_key
from tests.test_lesson_standards import _lesson, _teacher_class
from tests.test_textbook_match import SOON, _row

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
LIFE, EARTH = "A" * 32, "B" * 32


def _client(teacher):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth
    return TestClient(app, headers=_auth(teacher))


# --- A load that fails is not an empty curriculum --------------------------------------------------------------------
def test_a_failed_load_is_an_error_not_a_class_with_no_curriculum(monkeypatch):
    from src.lms_agents.tools import class_intelligence
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("loadfail")
    class_id = _new_class(teacher)
    client = _client(teacher)
    url = f"/api/v1/classes/{class_id}/intelligence/curriculum/gaps"
    assert client.get(url).json()["has_curriculum"] is False

    def broken(*_):
        raise RuntimeError("secret database detail")
    monkeypatch.setattr(class_intelligence, "_taught_codes", broken)
    from tests.test_print_for_class import _sql
    _sql("INSERT INTO class_intelligence (class_id, has_curriculum) VALUES (%s::uuid, true) "
         "ON CONFLICT (class_id) DO UPDATE SET has_curriculum = true", class_id)
    failed = client.get(url)
    assert failed.status_code == 500 and "has_curriculum" not in failed.json()
    assert "secret" not in failed.text


# --- An HMH match keeps its lesson ------------------------------------------------------------------------------------
def _science(*rows):
    return {c["key"]: c for c in tm.candidates(list(rows), [])}


def test_a_match_kept_by_number_survives_a_second_discipline():
    unit, lesson = {"name": "Cells"}, {"title": "Cells all around"}
    life = _row(1, 2, "Cell Structure and Function", ref=LIFE, created_at=NOW - timedelta(days=2))
    earth = _row(1, 2, "Weathering", ref=EARTH, created_at=NOW + timedelta(days=1))
    old = {lesson_key("Cells", "Cells all around"): {"keys": ["1.2"], "source": "teacher", "listed": 1, "kept_at": NOW}}
    for by_key, rows in ((_science(life), [life]), (_science(life, earth), [life, earth])):
        found, source = tm.resolve(unit, lesson, old, by_key, rows)
        assert ([c["title"] for c in found], source) == (["Cell Structure and Function"], "teacher")
    new = {lesson_key("Cells", "Cells all around"): {"keys": [LIFE], "source": "teacher", "listed": 1, "kept_at": NOW}}
    for by_key, rows in ((_science(life), [life]), (_science(life, earth), [life, earth])):
        assert tm.resolve(unit, lesson, new, by_key, rows)[0][0]["row"] is life


def test_a_match_that_cannot_be_placed_is_open_again_never_none_of_hmhs():
    unit, lesson = {"name": "Cells"}, {"title": "Cells all around"}
    both = [_row(1, 2, "Cell Structure and Function", ref=LIFE, created_at=NOW - timedelta(days=2)),
            _row(1, 2, "Weathering", ref=EARTH, created_at=NOW - timedelta(days=1))]
    key = lesson_key("Cells", "Cells all around")
    by_key = _science(*both)
    for keys, kept_at in ((["1.2"], NOW), (["1.2"], None), (["9.9"], NOW), (["C" * 32], NOW)):
        assert tm.resolve(unit, lesson, {key: {"keys": keys, "source": "teacher", "listed": 2, "kept_at": kept_at}}, by_key, both) == ([], None)
    assert tm.resolve(unit, lesson, {key: {"keys": [], "source": "teacher", "listed": 2, "kept_at": NOW}}, by_key, both) == ([], "teacher")


def test_what_is_kept_is_hmhs_own_id_or_the_number_of_a_page():
    pages = [{"unit_number": 6, "lesson_number": 1, "unit_name": "Fractions", "title": "Sums", "first_page": 129, "last_page": 132,
              "book_id": "G5", "book_title": "Into Math Grade 5"}]
    found = tm.candidates([_row(6, 2, "Represent Addition", ref=LIFE)], pages)
    assert tm.permanent(["6.1", "6.2"], found) == ["6.1", LIFE]
    read_later = {c["key"]: c for c in tm.candidates([_row(6, 1, "Sums", ref=EARTH)], pages)}
    assert tm.find("6.1", read_later, NOW)["row"]["lesson_ref"] == EARTH       # kept from the eBook, then its HMH page was read


def _hmh(client, class_id, group, title, ref, *, unit="Unit 1", name="Cells"):
    reading = {"kind": "lulia-hmh-reading", "publisher": "hmh", "group": group,
               "program": {"id": "IS_NL_68", "name": "Into Science: Grades 6-8"},
               "lessons": [{"unit_label": unit, "unit_name": name, "label": "Lesson 2", "title": title, "ref": ref}]}
    saved = client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": reading, "chosen": True})
    assert saved.status_code == 200, saved.text
    return saved.json()


def test_a_saved_match_and_its_discipline_stay_through_the_next_reading():
    from src.lms_agents.tools.class_pacing import load_pacing
    from tests.test_print_for_class import _sql

    teacher, class_id, _, ids, clean = _teacher_class("sciencekeep", grade="6", lessons=[("Cells all around", SOON[0])])
    try:
        _sql("UPDATE classes SET subject = 'Science', name = '6th Grade Science' WHERE class_id = %s::uuid", class_id)
        client = _client(teacher)
        _hmh(client, class_id, "Discipline 1: Life Science", "Cell Structure and Function", LIFE)
        url = f"/api/v1/textbook/classes/{class_id}/matches"
        used = client.put(url, json={"choices": [{"lesson_id": ids["Cells all around"], "keys": ["1.2"]}]})
        assert used.status_code == 200, used.text
        assert _sql("SELECT hmh_keys FROM class_lesson_textbook WHERE class_id = %s::uuid", class_id) == [([LIFE],)]

        after = _hmh(client, class_id, "Discipline 2: Earth Science", "Weathering", EARTH, name="Earth")
        assert [(item["group_name"], item["title"]) for item in after["lessons"]] == [
            ("Discipline 1: Life Science", "Cell Structure and Function"), ("Discipline 2: Earth Science", "Weathering")]
        assert load_pacing(class_id)["units"][0]["lessons"][0]["textbook"]["title"] == "Cell Structure and Function"
        listed = client.get(url).json()["lessons"][0]
        assert (listed["keys"], listed["source"]) == ([LIFE], "teacher")

        # A match kept by number before this change is found too, and a reading with no discipline does not erase one.
        _sql("UPDATE class_lesson_textbook SET hmh_keys = '[\"1.2\"]'::jsonb WHERE class_id = %s::uuid", class_id)
        _sql("UPDATE class_textbook_lessons SET created_at = NOW() + interval '1 hour' WHERE lesson_ref = %s AND class_id = %s::uuid", EARTH, class_id)
        assert load_pacing(class_id)["units"][0]["lessons"][0]["textbook"]["title"] == "Cell Structure and Function"
        again = _hmh(client, class_id, None, "Cell Structure and Function", LIFE)
        assert again["lessons"][0]["group_name"] == "Discipline 1: Life Science"
    finally:
        clean()


# --- A lesson the teacher rewords ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("old,new,same", [
    ("Cells all around", "Cells all around us", True), ("Adding fractions · Unlike denominators", "Unlike denominators: adding fractions", True),
    ("Equivalent fraction", "Equivalent fractions", True), ("Adding fractions", "Subtracting fractions", False),
    ("Add and subtract fractions", "Subtract fractions", False), ("Multiply by 10", "Multiply by 100", False),
    ("L1 Fraction sums", "L2 Fraction sums", False), ("", "", False)])
def test_the_same_words_are_the_same_lesson_and_nothing_looser(old, new, same):
    assert tm.same_words(old, new) is same


def test_a_reworded_lesson_is_found_by_its_id_or_its_own_days():
    kept, moved, gone = _lesson("Games"), _lesson("Adding fractions", planned_date="2026-12-01"), _lesson("Cells", planned_date="2026-12-02")
    before = [{"name": "Module 6", "lessons": [kept, moved, gone]}]
    after = [{"name": "Module 6", "lessons": [{**kept, "title": "Review games"}, moved, _lesson("Cells all around", planned_date="2026-12-02"),
                                              {**gone, "archived": True}]}]
    assert tm.reworded(before, after) == [("Module 6", "Games", "Module 6", "Review games"), ("Module 6", "Cells", "Module 6", "Cells all around")]
    two = [{"name": "Module 6", "lessons": [_lesson("X", planned_date="2026-12-02"), _lesson("Y", planned_date="2026-12-02")]}]
    assert tm.reworded([{"name": "Module 6", "lessons": [gone]}], two) == []          # two lessons that day: not plain which


def test_the_teachers_match_follows_a_reworded_drive_lesson():
    from src.lms_agents.tools.class_pacing import load_pacing, save_pacing
    from tests.test_print_for_class import _sql
    from tests.test_textbook_match import _book

    titles = ["Adding fractions · Unlike denominators", "Subtract mixed numbers", "Games"]
    teacher, class_id, _, ids, clean = _teacher_class("reword", lessons=list(zip(titles, SOON)))
    try:
        client = _book(class_id, teacher)
        url = f"/api/v1/textbook/classes/{class_id}/matches"
        saved = client.put(url, json={"choices": [{"lesson_id": ids[titles[0]], "keys": ["6.1"]}, {"lesson_id": ids[titles[1]], "keys": ["7.4"]},
                                                  {"lesson_id": ids[titles[2]], "keys": []}]})
        assert saved.status_code == 200, saved.text
        now = load_pacing(class_id)
        reworded = ["Unlike denominators: adding fractions", "Mixed numbers, regrouping", "Field trip"]
        save_pacing(class_id, teacher["teacher_id"], {
            "program": "Calendar", "edition": "Google Drive", "revision": now["revision"], "drive_source": now["drive_source"],
            "units": [{"id": now["units"][0]["id"], "name": "Module 6", "lessons": [
                _lesson(title, source="google_drive", planned_date=day) for title, day in zip(reworded, SOON)]}]})
        got = {item["title"]: (item["keys"], item["source"]) for item in client.get(url).json()["lessons"]}
        assert got == {reworded[0]: (["6.1"], "teacher"),          # the same words: still the teacher's answer
                       reworded[1]: (["7.4"], "suggested"),        # other words on the same skill: offered, on no day
                       reworded[2]: ([], None)}                    # another thing altogether
        days = {lesson["title"]: lesson for unit in load_pacing(class_id)["units"] for lesson in unit["lessons"] if not lesson["archived"]}
        assert days[reworded[0]]["book_pages"] == "129–132" and "book_pages" not in days[reworded[1]]
        assert len(_sql("SELECT 1 FROM class_lesson_textbook WHERE class_id = %s::uuid", class_id)) == 5     # the old answers stay
    finally:
        clean()


# --- Standards a teacher uploads are theirs -----------------------------------------------------------------------------
@pytest.mark.parametrize("value,label", [("Grade 5", "5"), ("5th", "5"), (5, "5"), ("5", "5"), ("Grades 6 to 8", "6-8"), ("6-8", "6-8"),
                                         ("Kindergarten", "K"), ("K-2", "K-2"), ("", None), (None, None), ("HigherEducation", "HigherEducation")])
def test_a_grade_is_kept_as_the_standards_table_writes_it(value, label):
    assert grade_label(value) == label


def test_uploaded_standards_belong_to_their_teacher_and_work_in_their_classes(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.crews.planning_crew import _get_standards_for_codes
    from src.lms_agents.main import app
    from src.lms_agents.tools.class_pacing import known_codes
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    mine, theirs = _register("ownstandards"), _register("otherstandards")
    stem = f"ADC{uuid4().hex[:6].upper()}"
    code = f"{stem}.5.NF.1"
    upload = {"framework": {"name": f"Archdiocese {stem}", "authority": "A", "subjects": ["Math"]}, "standards": [
        {"code": code, "description": "Add fractions with care.", "grade": "Grade 5", "subject": "Mathematics", "domain": "Fractions"}]}
    client, other = _client(mine), _client(theirs)
    sent = client.post("/api/v1/upload/standards", files={"file": ("own.json", json.dumps(upload), "application/json")})
    assert sent.status_code == 200, sent.text
    framework = sent.json()["framework_id"]
    try:
        assert _sql("SELECT uploaded_by::text FROM standards_frameworks WHERE framework_id = %s::uuid", framework) == [(mine["teacher_id"],)]
        assert _sql("SELECT grade_level, subject FROM standards WHERE framework_id = %s::uuid", framework) == [("5", "Math")]

        class_id = _new_class(mine)
        _sql("UPDATE classes SET grade_level = '5' WHERE class_id = %s::uuid", class_id)
        assert known_codes(class_id, mine["teacher_id"], [code], [])[0] == {code}

        for who, seen in ((client, 1), (other, 0)):
            assert who.get("/api/v1/standards", params={"code": code}).json()["total"] == seen
            names = [f["name"] for f in who.get("/api/v1/standards/frameworks", params={"tier": "custom"}).json()["frameworks"]]
            assert (f"Archdiocese {stem}" in names) is bool(seen)
        assert len(_get_standards_for_codes([code], mine["teacher_id"])) == 1
        assert _get_standards_for_codes([code], theirs["teacher_id"]) == []

        nobody = TestClient(app)
        assert nobody.get("/api/v1/standards").status_code == 401
        assert nobody.get("/api/v1/standards/frameworks").status_code == 401
        assert nobody.get("/api/v1/standards/states").status_code == 200          # sign-up picks a state before there is an account
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


# --- A pacing map made from Drive shows on Curriculum -------------------------------------------------------------------
def test_a_drive_map_is_shown_without_the_switch_and_only_to_its_teacher():
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _register

    teacher, class_id, _, ids, clean = _teacher_class("drivemap", lessons=[("Adding fractions", SOON[0])])
    try:
        client, path = _client(teacher), f"/api/v1/classes/{class_id}/pacing"
        shown = client.get(path).json()
        assert shown["editable"] is False and shown["units"][0]["lessons"][0]["title"] == "Adding fractions"
        done = client.put(f"{path}/progress/{ids['Adding fractions']}", json={"revision": 1, "periods_taught": 1, "status": "completed"})
        assert done.status_code == 200 and done.json()["editable"] is False
        draft = {"revision": 2, "program": "x", "edition": "y", "units": []}
        assert client.put(path, json=draft).status_code == 404 and client.post(f"{path}/import-preview", json={"csv_text": "a"}).status_code == 404
        assert _client(_register("drivemap-other")).get(path).status_code == 404

        _sql("INSERT INTO teacher_feature_overrides VALUES (%s::uuid, 'class_pacing', true)", teacher["teacher_id"])
        assert client.get(path).json()["editable"] is True
        _sql("DELETE FROM teacher_feature_overrides WHERE teacher_id = %s::uuid", teacher["teacher_id"])
        _sql("UPDATE class_pacing_maps SET map_data = map_data - 'drive_source' WHERE class_id = %s::uuid", class_id)
        assert client.get(path).status_code == 404                               # a typed map still waits for the switch
    finally:
        clean()


def test_the_bookmarks_discipline_is_read():
    raw = {"kind": "lulia-hmh-reading", "publisher": "hmh", "group": " Discipline 1:  Life Science ",
           "program": {"id": "IS_NL_68", "name": "Into Science: Grades 6-8"},
           "lessons": [{"unit_label": "Unit 1", "label": "Lesson 1", "title": "Cells", "ref": LIFE}]}
    assert ct.clean_reading(raw)["group"] == "Discipline 1: Life Science"
