"""Curriculum's tabs (Phase 124): taught marks from any of them, a state's standards, the teacher's own, and planning from HMH."""
import json
from datetime import date, timedelta
from uuid import uuid4

import pytest

from src.lms_agents.routers import upload
from src.lms_agents.tools import textbook_plan as tp
from tests.test_class_textbook import REF, REF1
from tests.test_curriculum_saves import EARTH, LIFE, _client, _hmh
from tests.test_textbook_match import _book

MONDAY = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)


def _room(tag, *, grade="5", subject="Math", state="OH"):
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register(tag)
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = %s, subject = %s, name = %s WHERE class_id = %s::uuid", grade, subject, f"{subject} {grade}", class_id)
    _sql("UPDATE teachers SET state_code = %s WHERE teacher_id = %s::uuid", state, teacher["teacher_id"])
    return teacher, class_id, _client(teacher), _sql


@pytest.fixture
def lists():
    """Standards of three kinds, with codes of their own, taken out again afterwards."""
    from tests.test_print_for_class import _sql

    made = []

    def make(tier, rows, *, state=None, owner=None, name="Tabs test"):
        framework = str(uuid4())
        made.append(framework)
        _sql("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, priority, uploaded_by, subjects_covered)
                VALUES (%s::uuid, %s, %s, %s, 2, %s, '[]'::jsonb)""", framework, name, tier, state, owner)
        for code, text, grade, subject, domain in rows:
            _sql("""INSERT INTO standards (framework_id, code, description, grade_level, subject, domain)
                    VALUES (%s::uuid, %s, %s, %s, %s, %s)""", framework, code, text, grade, subject, domain)
        return framework

    yield make
    for framework in made:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def _url(class_id, path):
    return f"/api/v1/classes/{class_id}/intelligence/curriculum{path}"


def _mark(client, class_id, code, taught=True):
    return client.put(_url(class_id, "/standards/taught"), json={"code": code, "taught": taught})


# --- Taught marks from any tab ------------------------------------------------------------------------------------------
def test_a_class_with_no_units_can_mark_a_standard_and_every_tab_shows_it(lists):
    teacher, class_id, client, sql = _room("tabsmark")
    stem = f"T{uuid4().hex[:6].upper()}"
    one, two = f"5.{stem}.1", f"5.{stem}.2"
    lists("state", [(one, "Add fractions.", "5", "Math", "Fractions"), (two, "Subtract fractions.", "5", "Math", "Fractions")], state="OH")
    own = f"ADC.{stem}.1"
    lists("custom", [(own, "Add with care.", "5", "Math", "Number")], owner=teacher["teacher_id"], name=f"Diocese {stem}")

    assert client.get(_url(class_id, "/gaps")).json()["has_curriculum"] is False
    marked = _mark(client, class_id, one)
    assert marked.status_code == 200 and marked.json()["taught"] is True, marked.text
    assert _mark(client, class_id, own).status_code == 200
    shown = {s["code"]: s["taught"] for u in client.get(_url(class_id, "/state-standards")).json()["units"] for s in u["standards"]}
    assert shown[one] is True and shown[two] is False
    body = client.get(_url(class_id, "/own-standards")).json()
    assert [s["taught"] for fw in body["frameworks"] for u in fw["units"] for s in u["standards"] if s["code"] == own] == [True]
    assert client.get(_url(class_id, "/standard"), params={"code": one}).json()["taught"] is True

    assert _mark(client, class_id, one, taught=False).json()["taught"] is False
    assert client.get(_url(class_id, "/standard"), params={"code": one}).json()["taught"] is False
    assert client.get(_url(class_id, "/gaps")).json()["has_curriculum"] is False       # a mark is not a unit


def test_a_mark_is_refused_for_another_subject_another_teachers_upload_and_a_made_up_code(lists):
    from tests.test_scan_batches import _register

    _, class_id, client, _ = _room("tabsrefuse")
    stem = f"R{uuid4().hex[:6].upper()}"
    lists("state", [(f"5.{stem}.S", "A science standard.", "5", "Science", "Life")], state="OH")
    lists("custom", [(f"X.{stem}.1", "Theirs.", "5", "Math", "Number")], owner=_register("tabsother")["teacher_id"])
    for code in (f"5.{stem}.S", f"X.{stem}.1", f"NOPE.{stem}"):
        assert _mark(client, class_id, code).status_code == 404, code
        assert client.get(_url(class_id, "/standard"), params={"code": code}).status_code == 404, code
        assert _mark(client, class_id, code, taught=False).status_code == 404, code


def test_one_tap_marks_the_units_own_spelling_too_and_can_always_be_taken_back(lists):
    teacher, class_id, client, sql = _room("tabsspell")
    stem = f"S{uuid4().hex[:5].upper()}"
    unit_code, list_code = f"CCSS.Math.Content.5.{stem}.1", f"5.{stem}.1"
    framework = lists("state", [(list_code, "Add fractions.", "5", "Math", "Fractions")], state="OH")
    sql("""INSERT INTO curriculum_calendar (class_id, week_number, unit_name, standards_scheduled, sort_order, generation_source)
           VALUES (%s::uuid, 1, 'Fractions', %s::jsonb, 1, 'teacher')""", class_id, json.dumps([unit_code]))
    sql("INSERT INTO class_intelligence (class_id, has_curriculum) VALUES (%s::uuid, true) ON CONFLICT (class_id) DO UPDATE SET has_curriculum = true", class_id)
    assert _mark(client, class_id, list_code).status_code == 200
    assert client.get(_url(class_id, "/gaps")).json()["total_covered"] == 1            # My Plan's own spelling counts
    detail = client.get(_url(class_id, "/standard"), params={"code": list_code}).json()
    assert detail["plan"] == ["Fractions"] and detail["description"] == "Add fractions."
    sql("UPDATE standards_frameworks SET is_active = false WHERE framework_id = %s::uuid", framework)
    sql("DELETE FROM curriculum_calendar WHERE class_id = %s::uuid", class_id)
    assert _mark(client, class_id, list_code, taught=False).status_code == 200         # in no list any more, still the teacher's mark
    assert sql("SELECT COUNT(*) FROM class_standards_taught WHERE class_id = %s::uuid", class_id) == [(0,)]


# --- A state's list -----------------------------------------------------------------------------------------------------
def test_the_state_tab_shows_the_teachers_state_or_another_with_what_covers_each(lists):
    teacher, class_id, client, _ = _room("tabsstate", grade="6", subject="Science")
    stem = f"Q{uuid4().hex[:5].upper()}"
    cells = f"6.{stem}.1"
    lists("state", [(cells, "Cells are alive.", "6", "Science", f"Life {stem}")], state="OH", name="Ohio test")
    lists("state", [(f"TX.{stem}.1", "Texas cells.", "6", "Science", f"Organisms {stem}")], state="TX", name="Texas test")
    reading = {"kind": "lulia-hmh-reading", "publisher": "hmh", "group": "Discipline 1: Life Science", "lessons": [],
               "program": {"id": "IS_NL_68", "name": "Into Science: Grades 6-8"},
               "lesson": {"ref": LIFE, "unit_label": "Unit 1", "unit_name": "Cells", "label": "Lesson 2", "title": "Cell Structure", "i_can": "I can.",
                          "standards": [cells], "standards_shown": True}}
    assert client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": reading}).status_code == 200

    home = client.get(_url(class_id, "/state-standards")).json()
    mine = next(s for u in home["units"] for s in u["standards"] if s["code"] == cells)
    assert (home["state_code"], home["home_state"]) == ("OH", "OH") and {"OH", "TX"} <= set(home["states"])
    assert mine["hmh"] == [{"key": "1.2", "unit": "Unit 1", "label": "Lesson 2", "title": "Cell Structure"}] and mine["sheets"] == 0
    assert home["totals"]["with_hmh"] >= 1

    texas = client.get(_url(class_id, "/state-standards"), params={"state_code": "tx"}).json()
    assert texas["state_code"] == "TX" and texas["home_state"] == "OH"
    assert [s["code"] for u in texas["units"] for s in u["standards"] if stem in s["code"]] == [f"TX.{stem}.1"]
    assert _mark(client, class_id, f"TX.{stem}.1").status_code == 200
    assert client.get(_url(class_id, "/state-standards"), params={"state_code": "Texas"}).status_code == 422
    from tests.test_scan_batches import _register
    assert _client(_register("tabsstate2")).get(_url(class_id, "/state-standards")).status_code == 403


# --- The teacher's own --------------------------------------------------------------------------------------------------
def test_my_standards_are_by_file_for_the_class_and_can_be_taken_off_and_brought_back(lists):
    from tests.test_scan_batches import _register

    teacher, class_id, client, _ = _room("tabsown")
    stem = f"O{uuid4().hex[:5].upper()}"
    framework = lists("custom", [
        (f"{stem}.5.10", "Ten.", "5", "Math", "Number"), (f"{stem}.5.2", "Two.", "5", "Math", "Number"), (f"{stem}.5.2", "Two again.", "5", "Math", "Number"),
        (f"{stem}.6.1", "Sixth grade.", "6", "Math", "Number"), (f"{stem}.5.R", "Religion.", "5", "Religion", "Faith"), (f"{stem}.ANY", "Any grade.", None, None, None),
    ], owner=teacher["teacher_id"], name=f"Diocese {stem}")
    body = client.get(_url(class_id, "/own-standards")).json()
    fw = next(f for f in body["frameworks"] if f["framework_id"] == framework)
    assert (fw["total"], fw["here"]) == (6, 4)
    assert {u["name"]: [s["code"] for s in u["standards"]] for u in fw["units"]} == {
        "Number": [f"{stem}.5.2", f"{stem}.5.10"], "Standards": [f"{stem}.ANY"]}             # once each, 2 before 10
    every = client.get(_url(class_id, "/own-standards"), params={"everything": True}).json()
    assert sum(len(u["standards"]) for u in every["frameworks"][0]["units"]) == 5

    url = f"/api/v1/standards/frameworks/{framework}"
    assert _client(_register("tabsown2")).patch(url, json={"active": False}).status_code == 404
    assert client.patch(url, json={"active": False, "name": f"  Our  list {stem} "}).json() == {"framework_id": framework, "name": f"Our list {stem}", "active": False}
    gone = client.get(_url(class_id, "/own-standards")).json()
    assert gone["frameworks"] == [] and [f["name"] for f in gone["removed"]] == [f"Our list {stem}"]
    assert _mark(client, class_id, f"{stem}.5.2").status_code == 404
    assert client.patch(url, json={"active": True}).json()["active"] is True
    assert _mark(client, class_id, f"{stem}.5.2").status_code == 200


def test_a_long_document_is_read_to_its_end_and_each_standard_is_kept_once(monkeypatch):
    lines = [f"M.5.{n} Standard number {n} says what students can do with it in fifth grade mathematics." for n in range(1, 401)]
    text = "\n".join(lines)
    assert len(text) > 30_000
    parts = upload.standards_parts(text)
    assert len(parts) > 3 and all(len(p) <= upload.STANDARDS_PART for p in parts) and parts[-1].endswith(lines[-1])
    assert all(line in "\n".join(parts) for line in lines)

    calls = []

    def read(part, filename, where=""):
        calls.append(where)
        found = [line for line in part.split("\n") if line.startswith("M.5.")]
        return {"framework": {"name": "Math", "subjects": ["Math"]}, "standards": [
            {"code": line.split()[0], "description": " ".join(line.split()[1:]), "grade": "5", "subject": "Math"} for line in found]}
    monkeypatch.setattr(upload, "_haiku_extract_standards", read)
    got = upload.read_standards(text, "math.pdf", str(uuid4()))
    assert len(got["standards"]) == 400 and got["failed"] == 0 and got["parts"] == len(parts)
    assert all(s["description"].endswith("mathematics.") for s in got["standards"])      # the whole wording, not a cut one
    assert sorted(calls)[0].startswith("part 1 of")

    def one_fails(part, filename, where=""):
        if "M.5.200 " in part:
            raise ValueError("Could not parse standards from Haiku response")
        return read(part, filename, where)
    monkeypatch.setattr(upload, "_haiku_extract_standards", one_fails)
    partly = upload.read_standards(text, "math.pdf", str(uuid4()))
    assert 0 < partly["failed"] < partly["parts"] and len(partly["standards"]) >= 300    # the half without it is still read

    def all_fail(part, filename, where=""):
        raise ValueError("no key")
    monkeypatch.setattr(upload, "_haiku_extract_standards", all_fail)
    with pytest.raises(ValueError):
        upload.read_standards(text, "math.pdf", str(uuid4()))


def test_odd_replies_are_kept_out_of_the_list():
    got = upload.merge_standards([{"framework": "x", "standards": "none"}, {"standards": [None, {"code": "A"}, {"code": "A", "description": "One"}]},
                                  {"framework": {"name": "N", "subjects": ["Math", 3]}, "standards": [{"code": "a ", "description": "One, in full"}]}])
    assert [s["description"] for s in got["standards"]] == ["One, in full"] and got["framework"] == {"name": "N", "subjects": ["Math"]}


def test_an_upload_says_what_it_could_not_read(monkeypatch):
    _, _, client, sql = _room("tabsupload")
    stem = f"U{uuid4().hex[:5].upper()}"
    monkeypatch.setattr(upload, "_haiku_extract_standards", lambda part, filename, where="": {
        "framework": {"name": f"List {stem}"}, "standards": [{"code": f"{stem}.1", "description": "One.", "grade": "5th", "subject": "Mathematics"}]})
    sent = client.post("/api/v1/upload/standards", files={"file": ("a.txt", ("word " * 30_000).encode(), "text/plain")})
    try:
        body = sent.json()
        assert sent.status_code == 200, sent.text
        assert (body["standards_loaded"], body["truncated"], body["parts_failed"]) == (1, True, 0) and body["parts"] > 10
    finally:
        sql("DELETE FROM standards WHERE code = %s", f"{stem}.1")
        sql("DELETE FROM standards_frameworks WHERE name = %s", f"List {stem}")


# --- Planning from HMH --------------------------------------------------------------------------------------------------
def _science(tag):
    teacher, class_id, client, sql = _room(tag, grade="6", subject="Science")
    _hmh(client, class_id, "Discipline 1: Life Science", "Cell Structure", LIFE)
    _hmh(client, class_id, "Discipline 2: Earth Science", "Weathering", EARTH, name="Earth")
    return teacher, class_id, client, sql


def _focus(client, class_id):
    return client.get(f"/api/v1/next-week/focus?class_id={class_id}&week_start={MONDAY.isoformat()}").json().get("pacing")


def test_next_week_plans_from_hmh_lessons_when_the_class_has_no_calendar():
    from src.lms_agents.tools.class_pacing import load_pacing

    teacher, class_id, client, sql = _science("planhmh")
    assert _focus(client, class_id) is None
    shelf = client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()
    assert shelf["plan"] == {"from": None, "keys": []}
    url = f"/api/v1/textbook/classes/{class_id}/plan"
    made = client.put(url, json={"keys": [EARTH, LIFE], "periods": 2})
    assert made.status_code == 200, made.text
    assert made.json()["plan"] == {"from": "hmh", "keys": [LIFE, EARTH]}

    week = _focus(client, class_id)
    titles = {lesson["id"]: lesson["title"] for lesson in week["lessons"]}
    assert [titles.get(day["lesson_id"]) for day in week["days"]] == ["Lesson 2: Cell Structure"] * 2 + ["Lesson 2: Weathering"] * 2 + [None]
    assert week["program"] == "Into Science: Grades 6-8" and week["hmh_open"] == 0
    # Both are Unit 1 Lesson 2: each day has its own HMH lesson, by the teacher's choice and not its number.
    assert [lesson["textbook"]["title"] for lesson in week["lessons"]] == ["Cell Structure", "Weathering"]
    assert all(lesson["textbook"]["from"] == "teacher" and lesson["hmh_url"] for lesson in week["lessons"])
    assert load_pacing(class_id)["units"][0]["lessons"][0]["target_standards"] == []              # nothing made up for a lesson not read
    assert sql("SELECT COUNT(*) FROM class_lesson_standards WHERE class_id = %s::uuid", class_id) == [(0,)]


def test_choosing_again_keeps_what_was_taught_and_what_the_teacher_changed():
    from src.lms_agents.tools.class_pacing import load_pacing

    teacher, class_id, client, _ = _science("planagain")
    url, pacing = f"/api/v1/textbook/classes/{class_id}/plan", f"/api/v1/classes/{class_id}/pacing"
    client.put(url, json={"keys": [LIFE]})
    shown = client.get(pacing).json()
    assert shown["editable"] is True and shown["edition"] == "HMH lessons"
    unit = shown["units"][0]
    lesson = unit["lessons"][0]
    draft = {"revision": shown["revision"], "program": shown["program"], "edition": shown["edition"], "units": [{"id": unit["id"], "name": unit["name"], "lessons": [
        {"id": lesson["id"], "title": "Lesson 2: Cell Structure", "objective": "Look at cells", "periods": 4},
        {"title": "My microscope day", "objective": "Use a microscope", "periods": 1}]}]}
    saved = client.put(pacing, json=draft)
    assert saved.status_code == 200 and saved.json()["editable"] is True, saved.text
    done = client.put(f"{pacing}/progress/{lesson['id']}", json={"revision": saved.json()["revision"], "periods_taught": 4, "status": "completed"})
    assert done.status_code == 200, done.text

    again = client.put(url, json={"keys": [LIFE, EARTH]})
    assert again.status_code == 200, again.text
    live = [x for u in load_pacing(class_id)["units"] for x in u["lessons"] if not x["archived"]]
    assert {x["title"]: (x["periods"], x["status"]) for x in live} == {
        "Lesson 2: Cell Structure": (4, "completed"), "My microscope day": (1, "pending"), "Lesson 2: Weathering": (1, "pending")}
    out = client.put(url, json={"keys": [EARTH]}).json()
    assert out["plan"]["keys"] == [EARTH]
    back = client.put(url, json={"keys": [LIFE, EARTH]}).json()
    assert back["plan"]["keys"] == [LIFE, EARTH]
    cell = next(x for u in load_pacing(class_id)["units"] for x in u["lessons"] if x["title"] == "Lesson 2: Cell Structure" and not x["archived"])
    assert (cell["periods"], cell["status"]) == (4, "completed")
    assert client.put(url, json={"keys": []}).json()["plan"]["keys"] == []


def test_only_a_class_with_no_calendar_of_its_own_plans_from_hmh_and_only_its_teacher():
    from tests.test_lesson_standards import _teacher_class
    from tests.test_scan_batches import _register
    from tests.test_textbook_match import SOON

    teacher, class_id, _, _, clean = _teacher_class("plandrive", lessons=[("Adding fractions", SOON[0])])
    try:
        client = _book(class_id, teacher)
        url = f"/api/v1/textbook/classes/{class_id}/plan"
        refused = client.put(url, json={"keys": ["6.1"]})
        assert refused.status_code == 409 and "already plans" in refused.json()["error"]
        assert client.put(f"/api/v1/classes/{class_id}/pacing", json={"revision": 1, "program": "x", "edition": "y", "units": []}).status_code == 404
    finally:
        clean()
    _, science, mine, _ = _science("planother")
    url = f"/api/v1/textbook/classes/{science}/plan"
    assert _client(_register("planother2")).put(url, json={"keys": [LIFE]}).status_code == 403
    assert mine.put(url, json={"keys": ["9.9"]}).status_code == 409
    assert mine.put(url, json={"keys": []}).status_code == 422 and mine.put(url, json={"keys": [LIFE], "periods": 9}).status_code == 422
    assert mine.get(f"/api/v1/classes/{science}/pacing").status_code == 404                        # nothing was made


def test_a_book_known_only_by_its_pages_can_be_planned_from():
    from src.lms_agents.tools.class_pacing import load_pacing

    teacher, class_id, client, _ = _room("planbook")
    _book(class_id, teacher)
    made = client.put(f"/api/v1/textbook/classes/{class_id}/plan", json={"keys": ["6.1", "6.2"]})
    assert made.status_code == 200, made.text
    live = [x for u in load_pacing(class_id)["units"] for x in u["lessons"]]
    assert [(x["title"], x["book_pages"]) for x in live] == [
        ("Lesson 1: Represent Fraction Sums and Differences", "129–132"), ("Lesson 2: Represent Addition with Different-Sized Parts", "133–136")]
    # Its HMH page is read later: the same lesson, now with its link, still in the plan.
    reading = {"kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IM_NL20_G5", "name": "Into Math: Grade 5"}, "lessons": [
        {"unit_label": "Module 6", "unit_name": "Fractions", "label": f"Lesson {n}", "title": title, "ref": ref}
        for n, title, ref in ((1, "Represent Fraction Sums and Differences", REF1), (2, "Represent Addition with Different-Sized Parts", REF))]}
    assert client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": reading}).status_code == 200
    assert all(x["hmh_url"] for u in load_pacing(class_id)["units"] for x in u["lessons"])
    assert client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()["plan"]["keys"] == ["6.1", "6.2"]
    again = client.put(f"/api/v1/textbook/classes/{class_id}/plan", json={"keys": ["6.1", "6.2"]}).json()
    live = [x for u in load_pacing(class_id)["units"] for x in u["lessons"] if not x["archived"]]
    assert len(live) == 2 and again["plan"]["keys"] == ["6.1", "6.2"]


def test_the_drive_calendar_takes_the_place_of_an_hmh_plan(monkeypatch):
    from src.lms_agents.tools import google_integration_sync as sync
    from src.lms_agents.tools.class_pacing import load_pacing

    teacher, class_id, client, _ = _science("planswap")
    client.put(f"/api/v1/textbook/classes/{class_id}/plan", json={"keys": [LIFE]})
    source = str(uuid4())
    monkeypatch.setattr(sync, "pacing_preview", lambda *_: {"class_id": class_id, "version": "1", "preview": {"units": [{"id": str(uuid4()), "name": "Unit 1", "lessons": [
        {"id": str(uuid4()), "title": "Cells day", "objective": "Cells day", "periods": 1, "target_standards": [], "review_standards": [], "hmh_url": None,
         "kind": "lesson", "archived": False}]}]}})
    got = sync.use_drive_pacing(teacher["teacher_id"], source)
    assert got["drive_source"]["id"] == source and "textbook_source" not in got
    live = [x["title"] for u in load_pacing(class_id)["units"] for x in u["lessons"] if not x["archived"]]
    assert live == ["Cells day"]
    assert client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()["plan"] == {"from": "drive", "keys": []}
    assert client.put(f"/api/v1/textbook/classes/{class_id}/plan", json={"keys": [LIFE]}).status_code == 409


def test_two_lessons_with_one_title_are_told_apart():
    home = lambda group: {"program": "P", "group": group, "label": "Unit 1", "name": group, "number": 1}      # noqa: E731
    lesson = lambda key: {"key": key, "lesson_label": "Lesson 1", "title": "Introduction"}                     # noqa: E731
    titles = tp._titles([(lesson("a"), home("Life")), (lesson("b"), home("Earth")), ({**lesson("c"), "title": "Rocks"}, home("Earth"))])
    assert titles == {"a": "Lesson 1: Introduction (Life)", "b": "Lesson 1: Introduction (Earth)", "c": "Lesson 1: Rocks"}


def test_picker_compares_the_whole_grade_before_filtering_and_matches_curriculum(lists):
    teacher, class_id, client, _ = _room("publicationcheck", grade="7", state="FL")
    unique = f"Search{uuid4().hex[:8]}"
    lists("state", [("MA.7.AR.1.1", unique, "6–8", "Math", "Algebra"),
                    ("MA.7.AR.1.2", "A second example.", "7", "Math", "Algebra"),
                    ("MA.6.AR.1.1", unique, "6", "Math", "Algebra")], state="FL")
    lists("custom", [("MA.7.AR.1.1", unique, "7", "Math", "Algebra")], owner=teacher["teacher_id"])
    # A user-owned import with an incorrectly assigned tier cannot affect the public list or its review.
    lists("state", [("MA.7.AR.1.1", "Uploaded text", "7", "Math", "Algebra")],
          owner=teacher["teacher_id"], state="FL")
    params = dict(state_code="FL", grade="Grade 7", subject="Mathematics", search=unique,
                  limit=1, tier="state", curriculum_view="true")
    response = client.get("/api/v1/standards", params=params)
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["total"] == 1 and view["standards"][0]["code"] == "MA.7.AR.1.1"
    assert view["coverage"]["count"] >= 2 and view["coverage"]["publication"]["matched"] >= 2
    assert view["coverage"]["publication"]["expected"] == 34
    assert view["coverage"]["code_checks"]["MA.7.AR.1.1"] == "wording"
    assert view["coverage"]["code_checks"]["MA.7.AR.1.2"] == "wording"
    shelf = client.get(_url(class_id, "/state-standards")).json()
    assert view["coverage"] == shelf["coverage"]
    assert client.get("/api/v1/standards", params={**params, "state_code": ""}).status_code == 422
    lists("state", [("MA.7.AR.1.1", "An incompatible edition.", "7", "Math", "Algebra")], state="FL")
    ambiguous = client.get("/api/v1/standards", params=params).json()
    assert ambiguous["coverage"]["status"] == "ambiguous" and not ambiguous["standards"]
    assert "MA.7.AR.1.1" in ambiguous["coverage"]["conflicting_codes"]
    assert ambiguous["coverage"]["code_checks"]["MA.7.AR.1.1"] == "conflict"
    assert ambiguous["coverage"]["code_checks"]["MA.7.AR.1.2"] == "wording"
    assert client.get(_url(class_id, "/state-standards")).json()["coverage"] == ambiguous["coverage"]


def test_publication_choice_agrees_across_planning_search_typed_codes_and_review(lists, monkeypatch):
    from contextlib import closing
    from dataclasses import replace
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools import standards_sources as sources
    from src.lms_agents.tools.curriculum_units import load_state_units
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.standards_match import rank_topic_candidates
    from src.lms_agents.tools.topic_standards import find_typed

    teacher, cid, client, _ = _room("standardsmatch", grade="4", state="OH")
    name = sources.REFERENCE["OH", "4", "Math"]
    source = sources.PUBLICATIONS[name]
    code, other = "4.OA.1", "4.OA.2"
    text = "Demonstrate equivalent groups."
    digests = {**source.wording, "4": {**source.wording["4"], code: sources.wording_digest(text)}}
    monkeypatch.setitem(sources.PUBLICATIONS, name, replace(source, wording=digests))
    lists("state", [(c, t, "4", "Math", "Operations") for c, t in [
        (code, "Discarded example."), (code, text), (other, "Cartwheels"), (other, "Diving")]], state="OH")
    shelf = client.get(_url(cid, "/state-standards")).json()
    review = shelf["coverage"]
    assert review["status"] == "ambiguous" and code in review["source_matches"]
    assert other in review["conflicting_codes"] and code not in review["conflicting_codes"]
    assert any(s["code"] == other for unit in shelf["units"] for s in unit["standards"])
    planned = load_state_units("OH", "4", "Math")
    choices = {s["code"]: s["description"] for s in planned["standards"]}
    assert choices[code] == text and other not in choices and not planned["is_fallback"]
    params = dict(grade="4", subject="Math", state_code="OH", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        found = find_typed(cur, [code, other], **params)
        assert found[code]["description"] == text and other not in found
        _, candidates = rank_topic_candidates(cur, "Cartwheels", **params)
        assert not any(row["code"] == other for row in candidates)
    results = client.get("/api/v1/standards", params=dict(state_code="OH", grade="4", subject="Math",
                         tier="state", curriculum_view="true", search="4.OA.")).json()
    assert results["coverage"] == review
    assert [r["description"] for r in results["standards"] if r["code"] in (code, other)] == [text]
    # A different framework is an edition decision and never resolved from text alone.
    lists("state", [(code, "Same code elsewhere", "4", "Math", "Operations")], state="OH")
    after = load_state_units("OH", "4", "Math")
    assert code in after["conflicting_codes"] and not any(s["code"] == code for s in after["standards"])


def test_topic_catalog_keeps_private_uploads_separate_and_only_adds_the_selected_child(lists):
    from src.lms_agents.tools.topic_standards import catalog

    teacher, _, _, sql = _room("privatechoices", grade="4", state="OH")
    code = f"4.F{uuid4().hex[:6]}.1"
    args = dict(state_code="OH", subject="Math", grade="4", teacher_id=teacher["teacher_id"])
    parent = lists("state", [(code, "Public wording.", "4", "Math", "Fractions")], state="OH")
    sql("""INSERT INTO standards (framework_id, parent_id, code, description, grade_level, subject)
           SELECT framework_id, standard_id, code || '.a', 'Use a model.', grade_level, subject
           FROM standards WHERE framework_id=%s::uuid AND code=%s""", parent, code)
    def choices(**changes):
        return [r["full"] for r in catalog(**{**args, **changes}) if r["code"] == code]
    assert choices() == ["Public wording. Use a model."]
    lists("state", [(code, "Conflicting edition.", "4", "Math", "Fractions")], state="OH")
    assert choices() == []
    lists("custom", [(code, "My wording.", "4", "Math", "Fractions")], owner=teacher["teacher_id"])
    assert choices() == choices(state_code=None) == ["My wording."]
    assert choices(teacher_id=str(uuid4())) == []
    lists("custom", [(code, "Different wording.", "4", "Math", "Fractions")], owner=teacher["teacher_id"])
    assert choices() == []


def test_disputed_keys_cannot_return_via_cluster_alias_or_grade_and_national_search(lists):
    from contextlib import closing
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.standards_match import match_topic
    from src.lms_agents.tools.topic_standards import find_typed

    teacher, _, _, _ = _room("aliasconflict", grade="4", state="OH")
    clue = "magnetodynamics"
    code = "4-PS3-1"
    lists("state", [(code, clue, "4", "Science", "Physical Science"),
                    (code, "An unrelated statement.", "4", "Science", "Physical Science"),
                    (code, clue, "5", "Science", "Physical Science"),
                    ("4.NF.2", "First meaning.", "4", "Math", "Number"),
                    ("4.NF.2", "Second meaning.", "4", "Math", "Number")], state="OH")
    lists("national", [("CCSS.Math.Content.4.NF.A.2", "A tempting alternative.", "4", "Math", "Number")])
    params = dict(state_code="OH", grade="4", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        assert not find_typed(cur, ["4.NF.2"], subject="Math", **params)
        result = match_topic(cur, clue, subject="Science", use_haiku=False, **params)
        assert not result["matches"] and result["fallback"]["used"] is None
