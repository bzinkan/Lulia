"""Key terms and what they mean, for a unit or a lesson (Phase 184).

Brian, on Create (2026-12-07): "create key terms and definitions of the force and motion unit" came back as a worksheet
of ten questions. These tests hold the list to what he asked for: the words of the unit, grouped by its lessons, held by
code and a checker, changed by message with the rest kept word for word.

Everything that would reach the database or a model is a fake here.
Run: docker compose exec api pytest tests/test_key_terms.py -v
"""
from __future__ import annotations

import copy
import io
import json

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import deck_generator as dg
from src.lms_agents.tools import grade_line, sheet_level
from src.lms_agents.tools import key_terms as kt
from src.lms_agents.tools.roster_privacy import Roster
from src.lms_agents.tools.trust import trust_summary
from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, TEACHER_ID, _artifact, turn, world  # noqa: F401

THREAD_ID = "55555555-5555-5555-5555-555555555555"

UNITS = [
    {"name": "Matter and Its Properties", "summary": "", "from": "pacing", "codes": ["5.PS.3"], "descriptions": {},
     "lessons": [{"title": "Solids, liquids and gases", "target_standards": ["5.PS.3"], "status": "completed"}]},
    {"name": "Force and Motion", "summary": "", "from": "pacing", "codes": ["5.PS.1", "5.PS.2"], "descriptions": {},
     "lessons": [
         {"title": "Pushes and pulls", "objective": "I can tell a push from a pull.", "target_standards": ["5.PS.1"],
          "status": "completed"},
         {"title": "Gravity pulls things down", "target_standards": ["5.PS.1"]},
         {"title": "Friction slows things", "target_standards": ["5.PS.2"]},
     ]},
]


def _roster(*names):
    return Roster([{"class_id": CLASS_ID, "class_name": "5th Grade Science", "class_number": i + 1, "display_name": n,
                    "student_id": f"s{i}"} for i, n in enumerate(names)])


@pytest.fixture
def units(monkeypatch):
    """Lulia's view of the class: two units of its plan, and no student whose name is in them."""
    state = {"units": copy.deepcopy(UNITS), "roster": _roster()}
    monkeypatch.setattr(kt, "class_units", lambda tid, cid: copy.deepcopy(state["units"]))
    monkeypatch.setattr(kt, "_roster", lambda tid: state["roster"])
    return state


@pytest.fixture
def models(monkeypatch):
    """A scripted model: each call takes the next reply. A reply that is an exception is raised."""
    state = {"replies": [], "calls": []}

    def _call(client, model, system, user, **kw):
        state["calls"].append({"model": model, "system": system, "user": user})
        reply = state["replies"].pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)

    monkeypatch.setattr(crew, "_call_claude", _call)
    monkeypatch.setattr(crew, "_get_client", lambda: object())
    monkeypatch.setattr(crew, "search_teacher_plans", lambda *a, **k: [])
    monkeypatch.setattr(dg, "hidden", lambda tid, text: text.replace("Maya", "a student"))
    monkeypatch.setattr(kt, "_constraints", lambda order: {"banned_terms": ["velocity"], "pack_id": "g35_science"})
    monkeypatch.setattr(sheet_level, "teach_block", lambda wo: "")
    monkeypatch.setattr(sheet_level, "judge_line", lambda wo: "")
    monkeypatch.setattr(grade_line, "of_work_order", lambda wo, meanings=None: None)
    monkeypatch.setattr(grade_line, "writer_block", lambda line: "")
    return state


def _term(term, definition, example="", code=""):
    return {"term": term, "definition": definition, "example": example, "standard_code": code}


def _plan(counts=(4,), scope="topic", name="force and motion", codes=("5.PS.1",)):
    groups = [{"title": f"Lesson {i}" if len(counts) > 1 else "", "words": f"lesson {i}", "objective": "",
               "codes": list(codes), "count": n} for i, n in enumerate(counts, 1)]
    return {"scope": scope, "name": name, "groups": groups, "codes": list(codes), "descriptions": {}, "from": None}


def _order(plan=None, **over):
    return {"teacher_id": TEACHER_ID, "class_id": CLASS_ID, "grade_level": "5", "subject": "Science",
            "output_template_id": "key_terms", "topic": "force and motion", kt.FIELD: plan or _plan(), **over}


def _content(*terms, groups=None):
    content = {"title": "Force and Motion — Key Terms", "scope": "unit", "unit": "Force and Motion",
               "groups": groups or [{"title": "", "terms": [dict(t) for t in terms]}]}
    return kt.number(content)


FORCE = _term("force", "A push or a pull on an object.", "You use a force to open a door.", "5.PS.1")
GRAVITY = _term("gravity", "The pull that makes things fall toward Earth.", "A dropped ball falls to the floor.", "5.PS.1")
FRICTION = _term("friction", "A force that slows things that rub together.", "A sled slows down on dry grass.", "5.PS.2")
MOTION = _term("motion", "A change in where something is.", "A rolling ball is in motion.", "5.PS.1")
MASS = _term("mass", "How much matter is in an object.", "", "")


# ---------------------------------------------------------------------------
# 1. Reading the request, with no model call
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message, topic", [
    ("key terms and definitions of the force and motion unit", "force and motion"),
    ("create key terms for the water cycle", "water cycle"),
    ("a word wall for photosynthesis", "photosynthesis"),
    ("vocabulary words and definitions for our fractions module", "fractions"),
    ("key terms", ""),
])
def test_what_the_list_is_for_is_read_from_the_words(message, topic):
    assert kt.wanted_topic(orch.strip_request_words(message), message) == topic


def test_this_unit_names_no_topic_but_the_unit_the_class_is_on():
    assert kt.wanted_topic("vocabulary for this unit") == ""
    assert kt.asks_for_current_unit("key terms for this unit") and kt.asks_for_current_unit("our current module's words")
    assert not kt.asks_for_current_unit("key terms for the force and motion unit")


@pytest.mark.parametrize("message, template", [
    ("create key terms and definitions of the force and motion unit", "key_terms"),
    ("a vocabulary list for cells", "key_terms"),
    ("terms and definitions for rocks", "key_terms"),
    ("a vocabulary quiz on force and motion", "quiz_test"),      # a quiz on the words is a quiz
    ("a worksheet on force and motion", "worksheet"),
    ("key terms for this worksheet", "key_terms"),               # the sheet is what they are for
    ("the vocabulary from the quiz", "key_terms"),
    ("a quiz on the key terms of the unit", "quiz_test"),
    ("force and motion", None),
])
def test_key_terms_are_named_only_when_no_other_format_is(message, template):
    assert orch.template_from_text(message) == template


def test_how_many_words_each_lesson_gets():
    assert kt.counts(3, "unit", None) == [5, 5, 5]
    assert kt.counts(3, "unit", 16) == [6, 5, 5]               # the teacher's number, extras on the first lessons
    assert kt.counts(20, "unit", None) == [2] * 20              # never more than forty in all
    assert kt.counts(1, "lesson", None) == [8] and kt.counts(1, "topic", None) == [10] and kt.counts(1, "unit", None) == [12]
    assert kt.counts(1, "topic", 2) == [4] and kt.counts(1, "topic", 99) == [40]


def test_fewer_words_than_lessons_is_one_list_that_covers_them():
    plan = kt._settled({"scope": "unit", "name": "Force and Motion", "codes": ["5.PS.1"],
                        "groups": [{"title": f"L{i}", "words": f"lesson {i}", "codes": []} for i in range(6)]}, 4)
    assert len(plan["groups"]) == 1 and plan["groups"][0]["count"] == 4
    assert plan["covers"] == [f"lesson {i}" for i in range(6)]
    assert kt.reply_line(plan) == ("Requested the key terms for your unit Force and Motion",
                                   ": 4 words across its 6 lessons, each with what it means.")


# ---------------------------------------------------------------------------
# 2. What the list is for: the class's unit, a lesson, or the topic
# ---------------------------------------------------------------------------
def test_the_unit_the_words_name_with_its_lessons_in_order(units):
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "force and motion", "key terms of the force and motion unit", codes=[])
    assert plan["scope"] == "unit" and plan["name"] == "Force and Motion"
    assert [g["title"] for g in plan["groups"]] == ["Pushes and pulls", "Gravity pulls things down", "Friction slows things"]
    assert [g["count"] for g in plan["groups"]] == [5, 5, 5]
    assert plan["codes"] == ["5.PS.1", "5.PS.2"]
    assert plan["groups"][0]["objective"] == "I can tell a push from a pull."
    assert kt.reply_line(plan) == ("Requested the key terms for your unit Force and Motion",
                                   ": 15 words, grouped by its 3 lessons, each with what it means.")
    assert kt.title_for(plan) == "Force and Motion — Key Terms"


def test_this_unit_is_the_first_with_a_lesson_not_yet_taught(units):
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "", "key terms for this unit", codes=[])
    assert plan["scope"] == "unit" and plan["name"] == "Force and Motion"


def test_a_lesson_the_words_name_is_one_list(units):
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "friction", "key terms for the friction lesson", codes=[])
    assert plan["scope"] == "lesson" and plan["name"] == "Friction slows things"
    assert len(plan["groups"]) == 1 and plan["groups"][0]["count"] == 8 and plan["codes"] == ["5.PS.2"]
    assert kt.reply_line(plan)[0] == "Requested the key terms for the lesson Friction slows things"


def test_a_topic_the_class_has_no_unit_for_is_the_topic(units):
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "volcanoes", "key terms on volcanoes",
                       codes=[{"code": "5.ESS.1", "description": "Earth's surface changes."}])
    assert plan["scope"] == "topic" and plan["name"] == "volcanoes" and plan["codes"] == ["5.ESS.1"]
    assert kt.reply_line(plan) == ("Requested key terms on volcanoes", ": 10 words, each with what it means.")


def test_no_class_is_the_topic_and_reads_nothing(monkeypatch):
    monkeypatch.setattr(kt, "class_units", lambda *a: pytest.fail("no class to read"))
    plan = kt.plan_for(TEACHER_ID, None, "force and motion", "key terms for the force and motion unit", codes=[], asked=6)
    assert plan["scope"] == "topic" and plan["groups"][0]["count"] == 6


def test_a_lesson_title_with_a_students_name_never_reaches_the_writer_or_the_page(units):
    units["roster"] = _roster("Maya Lopez")
    units["units"][1]["lessons"][1]["title"] = "Maya's gravity drop"
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "force and motion", "key terms for the force and motion unit", codes=[])
    group = plan["groups"][1]
    assert group["words"] == "" and group["title"] == "Lesson 2"
    assert "Maya" not in json.dumps(plan)


def test_a_drive_calendars_words_go_to_a_model_only_with_a_class_list(units):
    units["units"][1]["from"] = "calendar"
    for lesson in units["units"][1]["lessons"]:
        lesson["source"] = "google_drive"
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "force and motion", "key terms for the force and motion unit", codes=[])
    assert plan["unit_words"] == "" and [g["words"] for g in plan["groups"]] == ["", "", ""]
    assert plan["groups"][1]["title"] == "Gravity pulls things down"          # printed for the teacher, never sent
    units["roster"] = _roster("Ana Ruiz")
    plan = kt.plan_for(TEACHER_ID, CLASS_ID, "force and motion", "key terms for the force and motion unit", codes=[])
    assert plan["unit_words"] == "Force and Motion" and plan["groups"][1]["words"] == "Gravity pulls things down"


# ---------------------------------------------------------------------------
# 3. Writing, held by code
# ---------------------------------------------------------------------------
def test_code_holds_every_term_to_the_rules():
    rules = {"banned_terms": ["velocity"]}
    keep = lambda item: kt.clean_term(item, grade="5", codes={"5.PS.1"}, constraints=rules)  # noqa: E731
    term, why = keep(_term("force", "A push or a pull on an object", "You use a force to open a door.", "5.PS.1"))
    assert why is None and term["definition"].endswith(".") and term["standard_code"] == "5.PS.1"
    assert keep(_term("force", "A push or a pull.", code="6.PS.9"))[0]["standard_code"] == ""   # a code not in the list
    assert "uses the term itself" in keep(_term("friction", "Frictional rubbing that slows things."))[1]
    assert "uses the term itself" in keep(_term("balanced forces", "When two balanced forces cancel out."))[1]
    assert "banned" in keep(_term("speed", "The velocity of a moving thing."))[1]
    assert "longer than" in keep(_term("the force that slows a sled", "It slows sleds."))[1]
    assert "has no definition" in keep(_term("force", ""))[1]
    assert "student token" in keep(_term("force", "What STUDENT_1_3 uses."))[1]
    long = " ".join(["word"] * 30)
    assert "words (at most 16)" in keep(_term("force", long))[1]
    assert keep(_term("force", "A push or a pull.", " ".join(["very"] * 30)))[0]["example"] == ""    # a long example is dropped


def test_the_reply_is_grouped_numbered_cut_to_size_and_kept_for_games():
    plan = _plan(counts=(2, 2))
    raw = {"groups": [{"lesson": 1, "terms": [FORCE, MOTION, MASS]},
                      {"lesson": 2, "terms": [GRAVITY, dict(FORCE), FRICTION]}]}
    content, errors = kt.settle(raw, plan, _order(plan), {})
    assert errors == ["\"force\" is on the list twice"]
    assert [[t["term"] for t in g["terms"]] for g in content["groups"]] == [["force", "motion"], ["gravity", "friction"]]
    assert [t["n"] for t in kt.terms_of(content)] == [1, 2, 3, 4] and content["questions"] == []
    assert [w["term"] for w in content["scaffolds"]["vocabulary_box"]] == ["force", "motion", "gravity", "friction"]
    assert content["title"] == "Force and motion — Key Terms"
    short, errors = kt.settle({"groups": [{"lesson": 1, "terms": [FORCE]}]}, plan, _order(plan), {})
    assert "lesson 1 needs 2 terms (got 1)" in errors and "lesson 2 needs 2 terms (got 0)" in errors
    assert kt.settle({"terms": []}, plan, _order(plan), {})[1] == ["the response was not a JSON object with \"groups\""]


def test_a_failed_first_try_goes_back_with_what_was_wrong(models):
    plan = _plan(counts=(4,))
    models["replies"] = [
        {"groups": [{"lesson": 1, "terms": [FORCE, _term("speed", "The velocity of a thing."), GRAVITY]}]},
        {"groups": [{"lesson": 1, "terms": [FORCE, GRAVITY, FRICTION, MOTION]}]},
    ]
    content = kt.write(_order(plan, topic="Maya's force and motion"))
    assert [t["term"] for t in kt.terms_of(content)] == ["force", "gravity", "friction", "motion"]
    second = models["calls"][1]["user"]
    assert "YOUR PREVIOUS ATTEMPT FAILED THESE CHECKS" in second and "banned at this grade" in second
    assert "Maya" not in models["calls"][0]["user"] and "a student" in models["calls"][0]["user"]    # decision 10
    assert "velocity" in models["calls"][0]["system"][0]["text"]                                   # the pack's bans


def test_a_list_that_never_passes_is_kept_only_when_it_is_nearly_whole(models):
    plan = _plan(counts=(6,))
    models["replies"] = [{"groups": [{"lesson": 1, "terms": [FORCE, GRAVITY, FRICTION, MOTION, MASS]}]},
                         {"groups": [{"lesson": 1, "terms": [FORCE]}]}]
    assert len(kt.terms_of(kt.write(_order(plan)))) == 5          # 5 of 6: the better try is kept
    models["replies"] = [{"groups": [{"lesson": 1, "terms": [FORCE, GRAVITY, FRICTION]}]}, "not json at all"]
    with pytest.raises(kt.KeyTermsProblem):
        kt.write(_order(plan))
    with pytest.raises(kt.KeyTermsProblem):
        kt.write(_order({"scope": "topic", "groups": []}))


# ---------------------------------------------------------------------------
# 4. Checking: a verdict on every term, from the other family
# ---------------------------------------------------------------------------
def test_no_verdict_for_every_term_is_not_checked(models):
    content = _content(FORCE, GRAVITY)
    models["replies"] = [{"verdicts": [{"n": 1, "ok": True}, {"n": 2, "ok": False, "kind": "wrong", "why": "Not quite."}]}]
    assert kt.judge(_order(), content) == {2: {"kind": "wrong", "why": "Not quite."}}
    assert models["calls"][0]["model"] == crew.QA_MODEL
    models["replies"] = [{"verdicts": [{"n": 1, "ok": True}]}]          # term 2 left out
    assert kt.judge(_order(), content) is None
    models["replies"] = [RuntimeError("refused")]
    assert kt.judge(_order(), content) is None
    models["replies"] = [{"verdicts": [{"n": 1, "ok": True}, {"n": 2, "ok": True}]}]
    assert kt.judge(_order(), content) == {}
    models["replies"] = ["{}"]
    stored, report = kt.check(_order(), content)
    assert report == {"checked": False, "check_these": [], "taken_out": []} and stored == content


def test_a_term_held_back_is_fixed_once_and_only_that_term_changes(models):
    content = _content(FORCE, GRAVITY, FRICTION)
    models["replies"] = [
        {"verdicts": [{"n": 1, "ok": True}, {"n": 2, "ok": False, "kind": "wrong", "why": "Gravity pulls on everything."},
                      {"n": 3, "ok": False, "kind": "unclear", "why": "Could be clearer."}]},
        {"terms": [{"n": 2, "term": "gravity", "definition": "The pull between any two objects, like Earth and you.",
                    "example": "Earth's pull keeps your feet on the ground."},
                   {"n": 1, "term": "force", "definition": "Something else entirely."}]},     # not asked: ignored
        {"verdicts": [{"n": 2, "ok": True}]},
    ]
    fixed, report = kt.check(_order(), content)
    assert report == {"checked": True, "taken_out": [], "check_these": []}
    assert kt.terms_of(fixed)[0] == kt.terms_of(content)[0]                                      # word for word
    assert kt.terms_of(fixed)[1]["definition"] == "The pull between any two objects, like Earth and you."
    assert kt.terms_of(fixed)[1]["standard_code"] == "5.PS.1"
    assert kt.terms_of(fixed)[2] == kt.terms_of(content)[2]                                      # a note is not a fix


def test_what_stays_wrong_is_taken_out_and_listed_for_the_teacher(models):
    content = _content(FORCE, GRAVITY, FRICTION)
    models["replies"] = [
        {"verdicts": [{"n": 1, "ok": True}, {"n": 2, "ok": False, "kind": "wrong", "why": "Gravity pulls on everything."},
                      {"n": 3, "ok": True}]},
        {"terms": []},
    ]
    fixed, report = kt.check(_order(), content)
    assert [t["term"] for t in kt.terms_of(fixed)] == ["force", "friction"] and [t["n"] for t in kt.terms_of(fixed)] == [1, 2]
    assert report["checked"] and report["check_these"] == ["Took out \"gravity\": Gravity pulls on everything."]
    assert kt.report_of(report) == {"approved": False, kt.FIELD: {"checked": True, "check_these": report["check_these"],
                                                                  "taken_out": report["taken_out"]}}


def test_the_page_says_what_the_checker_did():
    said = lambda qa: trust_summary(qa, has_content=True, source=None)  # noqa: E731
    assert said({kt.FIELD: {"checked": True}})["label"] == "Definitions checked"
    one = said({kt.FIELD: {"checked": True, "check_these": ["Took out \"gravity\": it was wrong."]}})
    assert one["label"] == "Definitions checked · 1 to look at" and one["check_these"][0]["what"].startswith("Took out")
    assert said({kt.FIELD: {"checked": False}})["label"].startswith("Definitions not checked")
    assert said({kt.FIELD: {"checked": True}})["qa_score"] is None          # never a quality score


# ---------------------------------------------------------------------------
# 5. Changing by message: only what was asked, the rest word for word
# ---------------------------------------------------------------------------
def test_a_change_keeps_every_term_it_does_not_name():
    stored = _content(FORCE, GRAVITY, MASS)
    raw = {"change": [{"n": 2, "definition": "The pull that makes a dropped ball fall."}], "remove": [3],
           "add": [{"lesson": 1, "term": "friction", "definition": "A force that slows things that rub together."},
                   {"lesson": 1, "term": "Force", "definition": "A second force entry."}]}
    content, written = kt.apply_change(stored, raw, _order(), {})
    assert [t["term"] for t in kt.terms_of(content)] == ["force", "gravity", "friction"]
    assert kt.terms_of(content)[0] == kt.terms_of(stored)[0]
    assert kt.terms_of(content)[1]["example"] == GRAVITY["example"]          # a field not named stays
    assert written == {2, 3}
    assert [w["term"] for w in content["scaffolds"]["vocabulary_box"]] == ["force", "gravity", "friction"]
    with pytest.raises(kt.KeyTermsProblem):
        kt.apply_change(stored, {"remove": [1, 2, 3]}, _order(), {})


def test_a_change_that_changes_nothing_is_said_and_stored_never(models):
    stored = _content(FORCE, GRAVITY)
    models["replies"] = [{"change": [], "remove": [], "add": []}]
    with pytest.raises(kt.KeyTermsProblem, match="left the key terms as they were"):
        kt.change(_order(key_terms_change="use simpler words"), stored)
    blank = {**stored, "layout": {"definitions": kt.BLANK}}
    models["replies"] = [{"change": [{"n": 1, "definition": "A push or a pull."}]}]
    content, written = kt.change(_order(key_terms_change="say 1 more simply"), blank)
    assert written == {1} and content["layout"] == {"definitions": kt.BLANK}       # the blanks stay blank
    assert "THE TEACHER ASKED\nsay 1 more simply" in models["calls"][-1]["user"]


def test_a_change_is_a_new_version_of_its_own_job():
    source = {"assignment_id": ARTIFACT_ID, "teacher_id": TEACHER_ID, "class_id": CLASS_ID, "version": 2,
              "content_json": _content(FORCE), "work_order": _order(key_terms_change="old", _assigned_date="2026-12-08")}
    order = kt.again(source, change="add inertia")
    assert order["key_terms_change"] == "add inertia" and order["source_assignment_id"] == ARTIFACT_ID
    assert order["source_version"] == 3 and "_assigned_date" not in order and order[kt.FIELD] == _plan()
    from src.lms_agents.tools.teacher_guide import event_name
    assert event_name(order) == kt.EVENT
    with pytest.raises(kt.KeyTermsProblem):
        kt.again({**source, "content_json": {}}, change="x")


@pytest.mark.parametrize("words, wanted", [
    ("leave the definitions blank", kt.BLANK), ("make the meanings empty for students", kt.BLANK),
    ("fill in the blank version", kt.BLANK), ("guided notes please", kt.BLANK),
    ("students write the definitions", kt.BLANK), ("put the definitions back", "full"),
    ("use simpler words", None), ("add 3 more words", None),
])
def test_blank_definitions_are_read_by_code(words, wanted):
    assert kt.layout_from_text(words) == wanted


@pytest.mark.parametrize("words, change", [
    ("use simpler words", True), ("say 3 more simply", True), ("take out 7", True), ("add an example to each word", True),
    ("thanks!", False), ("rocks and minerals", False),
])
def test_words_that_change_the_list_on_screen(words, change):
    assert kt.asks_to_change(words) is change


# ---------------------------------------------------------------------------
# 6. On paper, in Word, and among the class's materials
# ---------------------------------------------------------------------------
def _groups():
    return _content(groups=[{"title": "Pushes and pulls", "terms": [dict(FORCE), dict(MOTION)]},
                            {"title": "Friction slows things", "terms": [dict(FRICTION)]}])


def test_the_list_prints_with_its_lessons_and_the_blanks_only_on_the_student_copy():
    from src.lms_agents.tools.template_renderer import render_key_terms
    content = _groups()
    student = render_key_terms(content, {"name": "Key Terms"})
    assert "Pushes and pulls" in student and "A push or a pull on an object." in student and 'class="kt-code"' not in student
    teacher = render_key_terms(content, {"name": "Key Terms"}, answer_key=True)
    assert 'class="kt-code"' in teacher and "A force that slows things that rub together." in teacher
    content["layout"] = {"definitions": kt.BLANK}
    blank = render_key_terms(content, {"name": "Key Terms"})
    assert 'class="kt-line"' in blank and "A push or a pull on an object." not in blank and "friction" in blank
    assert "A push or a pull on an object." in render_key_terms(content, {"name": "Key Terms"}, answer_key=True)


def test_the_grade_look_draws_it_like_any_sheet():
    from src.lms_agents.tools.assignment_refiner import render_views
    views = render_views("key_terms", _groups(), {}, "retro_earth", work_order=_order())
    assert "friction" in views["student_html"] and "Teacher copy" in views["answer_key_html"]
    assert views["renderer"] == "python"


def test_the_word_file_is_a_table_a_lesson():
    from docx import Document
    row = {"content_json": _groups(), "work_order": _order()}
    doc = Document(io.BytesIO(kt.docx_bytes(row)))
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    assert len(doc.tables) == 2 and "1. force" in cells and any("A push or a pull" in c for c in cells)
    row["content_json"]["layout"] = {"definitions": kt.BLANK}
    blank = [c.text for t in Document(io.BytesIO(kt.docx_bytes(row))).tables for r in t.rows for c in r.cells]
    assert not any("A push or a pull" in c for c in blank) and any("____" in c for c in blank)
    teacher = [c.text for t in Document(io.BytesIO(kt.docx_bytes(row, "teacher"))).tables for r in t.rows for c in r.cells]
    assert any("A push or a pull" in c for c in teacher) and any("5.PS.1" in c for c in teacher)


def test_key_terms_are_a_material_of_their_own_that_prints_plain():
    from src.lms_agents.tools import class_materials, print_shelf, sheet_codes, sheet_editor
    assert class_materials.kind_of("key_terms") == "key_terms" and class_materials.KINDS["key_terms"] == "Key terms"
    assert not print_shelf.can_print("key_terms")              # kept, never handed in
    assert "without a scan code" in sheet_codes.print_block({"output_template_id": "key_terms"})
    assert "key terms" in sheet_editor.why_not({"output_template_id": "key_terms", "content_json": _groups()}).lower()


def test_a_look_change_keeps_a_list_of_words():
    from src.lms_agents.tools import assignment_refiner
    stored = {}

    def _store(order, content, rubric, qa, views, **kw):
        stored.update(content=content, views=views, kw=kw)
        return "new-row"
    import unittest.mock as mock
    with mock.patch.object(crew, "_store_assignment", _store):
        out = assignment_refiner.change_look(
            {"assignment_id": ARTIFACT_ID, "output_template_id": "key_terms", "content_json": _groups(), "version": 1,
             "work_order": _order(), "qa_report": {kt.FIELD: {"checked": True}}, "rubric": {}}, TEACHER_ID, "ink_saver")
    assert out["applied"] and stored["content"]["groups"] == _groups()["groups"]


# ---------------------------------------------------------------------------
# 7. On Create
# ---------------------------------------------------------------------------
@pytest.fixture
def fifth(world, units, monkeypatch):  # noqa: F811
    """Brian's 5th grade science class: its Force and Motion unit has three lessons."""
    world["cls"] = {"class_id": CLASS_ID, "name": "5th Grade Science", "grade_level": "5", "subject": "Science"}
    world["cards"] = [{"activity_id": "ws-1", "title": "Forces", "activity_type": "worksheet_lesson", "standards": ["5.PS.1"]}]
    monkeypatch.setattr(orch, "_codes_of", lambda tid, cid, codes: [
        {"code": c, "short": c, "description": "", "standard_id": None} for c in codes])
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("key terms are read with no model call"))
    world["units"] = units
    return world


def test_the_message_that_started_this_makes_the_units_key_terms(fifth):
    out = turn(message="create key terms and definitions of the force and motion unit", class_id=CLASS_ID)
    order = fifth["enqueued"][-1][1]
    assert order["output_template_id"] == "key_terms" and order["question_count"] == 0
    plan = order[kt.FIELD]
    assert plan["scope"] == "unit" and plan["name"] == "Force and Motion"
    assert [g["title"] for g in plan["groups"]] == ["Pushes and pulls", "Gravity pulls things down", "Friction slows things"]
    assert order["standards_ids"] == ["5.PS.1", "5.PS.2"]
    text = out["message"]["text"]
    assert text.startswith("Requested the key terms for your unit Force and Motion")
    assert "15 words, grouped by its 3 lessons, each with what it means." in text
    assert "worksheet" not in text.lower() and "questions" not in text
    assert not out["message"].get("cards")                     # ready-made worksheets are no answer


def test_this_unit_is_the_one_the_class_is_on(fifth):
    out = turn(message="make key terms for this unit", class_id=CLASS_ID)
    assert fifth["enqueued"][-1][1][kt.FIELD]["name"] == "Force and Motion"
    assert out["message"]["text"].startswith("Requested the key terms for your unit Force and Motion")


def test_a_number_a_lesson_and_a_topic(fifth):
    turn(message="12 key terms for the force and motion unit", class_id=CLASS_ID)
    assert [g["count"] for g in fifth["enqueued"][-1][1][kt.FIELD]["groups"]] == [4, 4, 4]
    turn(message="vocabulary for the friction lesson", class_id=CLASS_ID)
    plan = fifth["enqueued"][-1][1][kt.FIELD]
    assert plan["scope"] == "lesson" and plan["name"] == "Friction slows things"
    assert fifth["enqueued"][-1][1]["standards_ids"] == ["5.PS.2"]
    out = turn(message="key terms on volcanoes", class_id=CLASS_ID)
    assert fifth["enqueued"][-1][1][kt.FIELD]["scope"] == "topic"
    assert out["message"]["text"].startswith("Requested key terms on volcanoes")


def test_key_terms_for_nothing_named_ask_what_they_are_for(fifth):
    fifth["units"]["units"] = []
    out = turn(message="key terms for this unit", class_id=CLASS_ID)
    assert out["message"]["kind"] == "clarify" and "which unit the class is on" in out["message"]["text"]
    out = turn(message="key terms", class_id=CLASS_ID)
    assert out["message"]["kind"] == "clarify" and "Which unit, lesson or topic" in out["message"]["text"]
    assert not fifth["enqueued"]


def _on_screen(world):
    world["threads"][THREAD_ID] = {"thread_id": THREAD_ID, "title": "t", "class_id": CLASS_ID, "messages": [],
                                   "artifact_ids": [ARTIFACT_ID],
                                   "context": {"artifact_id": ARTIFACT_ID, "topic": "Force and Motion", "grade": "5",
                                               "subject": "Science", "codes": [], "template_id": "key_terms"}}
    world["artifacts"][ARTIFACT_ID] = _artifact(output_template_id="key_terms", title="Force and Motion — Key Terms")


def test_the_list_on_screen_is_changed_by_message(fifth, monkeypatch):
    import src.lms_agents.routers.assignments as router
    sent = []

    async def dispatch(aid, work_order):
        sent.append((aid, work_order))
    monkeypatch.setattr(router, "dispatch_generation", dispatch)
    monkeypatch.setattr(crew, "create_pending_assignment", lambda wo: "new-terms")
    monkeypatch.setattr(kt, "again", lambda source, change="": {"output_template_id": "key_terms", "key_terms_change": change,
                                                                "teacher_id": TEACHER_ID})
    _on_screen(fifth)
    out = turn(thread_id=THREAD_ID, message="use simpler words")
    assert sent == [("new-terms", {"output_template_id": "key_terms", "key_terms_change": "use simpler words",
                                   "teacher_id": TEACHER_ID})]
    assert out["message"]["artifact_id"] == "new-terms" and out["message"]["text"].startswith("Changing the key terms.")
    assert not fifth["enqueued"] and not fifth["refined"]          # never a fresh list, never the sheet refiner


def test_blank_definitions_are_a_new_version_at_once(fifth, monkeypatch):
    asked = []

    def _layout(source, teacher_id, wanted):
        asked.append(wanted)
        return {"applied": True, "assignment_id": "blank-terms", "note": "Made a copy with lines in place of the definitions."}
    monkeypatch.setattr(kt, "change_layout", _layout)
    _on_screen(fifth)
    out = turn(thread_id=THREAD_ID, message="leave the definitions blank for students")
    assert asked == [kt.BLANK] and out["message"]["artifact_id"] == "blank-terms"
    assert out["message"]["text"] == "Done. Made a copy with lines in place of the definitions. The earlier one is kept."


def test_another_format_on_the_same_unit_is_made_never_taken_for_a_change(fifth, monkeypatch):
    monkeypatch.setattr(kt, "again", lambda *a, **k: pytest.fail("not a change to the key terms"))
    monkeypatch.setattr(orch, "intent_llm", lambda client, message, ctx, artifact, *a: {
        "action": "find", "topic": "force and motion", "template_id": "quiz_test", "question_count": None,
        "grade": None, "subject": None, "confidence": 0.9})          # an ordinary request is read by the model
    _on_screen(fifth)
    turn(thread_id=THREAD_ID, message="make a quiz on force and motion")
    assert fifth["enqueued"][-1][1]["output_template_id"] == "quiz_test"


def test_key_terms_chosen_on_the_page_take_the_topic_typed_under_them(fifth, monkeypatch):
    monkeypatch.setattr(orch, "intent_llm", lambda client, message, ctx, artifact, *a: {
        "action": "find", "topic": "force and motion", "template_id": None, "question_count": None,
        "grade": None, "subject": None, "confidence": 0.9})
    out = turn(message="force and motion", class_id=CLASS_ID, template_id="key_terms")
    order = fifth["enqueued"][-1][1]
    assert order["output_template_id"] == "key_terms" and order[kt.FIELD]["scope"] == "unit"
    assert len(order[kt.FIELD]["groups"]) == 3
    assert out["message"]["text"].startswith("Requested the key terms for your unit Force and Motion")


def test_with_a_worksheet_on_screen_an_edit_changes_it_and_a_request_makes_a_list(fifth):
    fifth["threads"][THREAD_ID] = {"thread_id": THREAD_ID, "title": "t", "class_id": CLASS_ID, "messages": [],
                                   "artifact_ids": [ARTIFACT_ID],
                                   "context": {"artifact_id": ARTIFACT_ID, "topic": "Force and Motion", "grade": "5",
                                               "subject": "Science", "codes": [], "template_id": "worksheet"}}
    fifth["artifacts"][ARTIFACT_ID] = _artifact(output_template_id="worksheet", title="Force and Motion")
    for edit in ("add key terms to this worksheet", "add a vocabulary box"):
        turn(thread_id=THREAD_ID, message=edit)
        assert fifth["refined"][-1][1] == edit and fifth["refined"][-1][2]["target_template"] is None
    assert not fifth["enqueued"]
    for ask in ("make key terms for this worksheet", "give me a key terms version of this"):
        turn(thread_id=THREAD_ID, message=ask)
        plan = fifth["enqueued"][-1][1][kt.FIELD]
        assert plan["scope"] == "unit" and plan["name"] == "Force and Motion", ask     # the thread's topic
