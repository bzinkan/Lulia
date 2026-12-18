"""Slides straight from a topic, and the standard a teacher typed (Phase 130).

Brian, on Create: "What I just tried to do is create a quick google slides and was unable to." He pasted "Lesson 3 Animal
Body Systems Open in HMH 6.LS.4", then typed "create Google SLIDES assingment for it." Both turns gave him a worksheet,
filed under 68.NS.2.

The models are scripted. Run: docker compose exec api pytest tests/test_create_slides.py -q
"""
from __future__ import annotations

import copy
import json
import uuid
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import create_slides as cs
from src.lms_agents.tools import deck_check as dc
from src.lms_agents.tools import deck_generator as dg
from src.lms_agents.tools import deck_patch as dp
from src.lms_agents.tools import topic_deck as td
from src.lms_agents.tools import topic_standards as ts
from src.lms_agents.tools.trust import trust_summary

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import ASSIGNMENT_ID, TEACHER_ID, _content, _inserted, _row, stored  # noqa: F401
    from test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401
    from test_chat_first_phase3b import DECK_RAW
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase1 import ASSIGNMENT_ID, TEACHER_ID, _content, _inserted, _row, stored  # noqa: F401
    from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401
    from tests.test_chat_first_phase3b import DECK_RAW

SCIENCE = {"grade_level": "6", "subject": "Science", "topic": "Animal body systems", "standards_ids": ["6.LS.4"],
           "output_template_id": "slide_deck", "deck_from": "topic", "teacher_id": TEACHER_ID, "class_id": CLASS_ID}


def _topic_raw(teach=4, questions=3):
    return {
        "title": "Animal Body Systems", "objective": "I can explain how two body systems work together.",
        "words": [{"term": "organ", "definition": "a body part with a job."}, {"term": "", "definition": "no term"}],
        "teach": [{"title": f"Idea number {n}", "bullets": [f"Organs make up a system {n}", f"Systems work together {n}"],
                   "notes": f"Say what system {n} does."} for n in range(1, teach + 1)],
        "worked_example": {"title": "Running", "problem": "Which systems help a dog run?", "steps": ["Muscles pull on bones", "The heart moves blood"],
                           "answer": "Muscles, bones and the heart work together", "notes": "Ask for each job."},
        "questions": [{"question_text": f"What does system {n} do for the body?", "answer": f"It does job {n}.", "note": f"Listen for job {n}."}
                      for n in range(1, questions + 1)],
        "closing": {"title": "Before you go", "prompt": "How do two systems work together?"},
    }


def _topic_content(teach=4, questions=3, **order):
    counts = {"teach": teach, "questions": questions, "goal": True, "worked": True, "closing": True, "total": 2 + teach + questions + 2}
    content, errors = td.build_content(_topic_raw(teach, questions), {**SCIENCE, **order}, counts)
    assert errors == []
    return content


class _Judge:
    """A model that answers the checker's calls in turn (a dict is a reply, an exception is raised)."""

    def __init__(self, *replies):
        self.replies, self.prompts, self.messages = list(replies), [], self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reply))], stop_reason="end_turn")


CLEAN = {"my_answers": {}, "problems": []}


def _problem(slide, kind="false_statement", what="it says organs are cells", right="organs are made of tissues"):
    return {"my_answers": {}, "problems": [{"slide": slide, "kind": kind, "what": what, "right": right, "fix": "Say so."}]}


# ---------------------------------------------------------------------------
# 1. The message: which slides, and what about
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message, kind", [
    ("create Google SLIDES assingment for it.", cs.STUDENT),
    ("google slides for students to fill in on ratios", cs.STUDENT),
    ("make a google slides activity on cells", cs.STUDENT),
    ("quiz in google slides on decimals", cs.STUDENT),
    ("make a presentation about volcanoes", cs.TEACH),
    ("powerpoint on the water cycle", cs.TEACH),
    ("lesson slides on adding fractions", cs.TEACH),
    ("I need slides to teach the heart tomorrow", cs.TEACH),
    ("make google slides on cells", cs.ASK),
    ("8 slides on cells", cs.ASK),
    ("turn this worksheet into google slides", cs.ASK),
    ("turn this into a google slides assignment", cs.STUDENT),
    ("worksheet on slides, flips and turns", None),
    ("a worksheet about microscope slides", None),
    ("probability with a deck of cards", None),
    ("worksheet on presentation skills", None),
    ("landslides and erosion", None),
    ("an exit ticket on fractions", None),
])
def test_which_slides_a_message_asks_for(message, kind):
    assert cs.kind(message, sheet_named=bool(orch.template_from_text(message))) == kind


def test_what_the_slides_are_about_or_what_they_point_at():
    assert cs.names_topic("make google slides on cells") and cs.topic_left("make google slides on cells") == "cells"
    assert cs.names_topic("make google slides for it on the heart")
    for message in ("create Google SLIDES assingment for it.", "make slides for this", "turn this worksheet into google slides",
                    "put it in google slides", "google slides", "student slides for this"):
        assert not cs.names_topic(message), message
    assert td.slide_count_from_text("8 slides on cells") == 8 and td.slide_count_from_text("10 google slides") == 10
    assert td.slide_count_from_text("2 slides") is None and td.slide_count_from_text("slides on 3 states of matter") is None


# ---------------------------------------------------------------------------
# 2. The standards
# ---------------------------------------------------------------------------
def test_a_typed_code_is_read_and_comes_off_the_topic():
    assert ts.typed_codes("Lesson 3 Animal Body Systems Open in HMH 6.LS.4") == ["6.LS.4"]
    assert ts.without_links("Lesson 3 Animal Body Systems Open in HMH 6.LS.4") == "Lesson 3 Animal Body Systems 6.LS.4"
    assert ts.topic_without("Animal Body Systems (6.LS.4)", ["6.LS.4"]) == "Animal Body Systems"
    assert ts.typed_codes("fractions 4.NF.A.2a.") == ["4.NF.A.2a"] and ts.typed_codes("MS-LS1-3, cells") == ["MS-LS1-3"]
    for words in ("2-digit-by-1-digit multiplication", "12-1-2026 review", "step-by-step fractions", "unit 1.2"):
        assert ts.typed_codes(words) == [], words


CATALOG = [
    {"code": "6.LS.1", "description": "Cells are the fundamental unit of life.", "grade": "6", "domain": "Life Science", "other_grade": False, "tier": "state"},
    {"code": "6.LS.4", "description": "Living systems at all levels of organization demonstrate structure and function.", "grade": "6",
     "domain": "Life Science", "other_grade": False, "tier": "state"},
    {"code": "7.LS.1", "description": "Energy flows and matter is transferred.", "grade": "7", "domain": "Ecosystems", "other_grade": True, "tier": "state"},
]


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setattr(ts, "catalog", lambda **kw: copy.deepcopy(CATALOG) if kw["state_code"] == "OH" else [])
    monkeypatch.setattr(ts, "_MEMO", {})


def _match(topic, client=None, state="OH"):
    return ts.match(topic, state_code=state, subject="Science", grade="6", teacher_id=TEACHER_ID, client=client)


def test_a_topic_is_matched_to_the_clean_list_and_nothing_else(catalog):
    model = _Judge({"codes": ["6.LS.4", "68.NS.2"]})
    out = _match("Animal Body Systems", model)
    assert [m["code"] for m in out["matches"]] == ["6.LS.4"] and out["fallback"] is None      # a code off the list is dropped
    assert "68.NS.2" not in model.prompts[0] and "6.LS.1" in model.prompts[0]
    assert _match("Animal Body Systems", _Judge())["matches"] == out["matches"]               # kept: not asked twice
    words = _match("cells", _Judge())
    assert [m["code"] for m in words["matches"]] == ["6.LS.1"]                                # the words alone, no model


def test_nothing_fits_is_an_answer_and_another_grades_code_says_so(catalog, monkeypatch):
    from src.lms_agents.tools.standards_match import fallback_note
    none = _match("the Civil War", _Judge({"codes": []}))
    assert none["matches"] == [] and "carries no standard code" in fallback_note(none["fallback"], "the Civil War")
    seventh = _match("food webs", _Judge({"codes": ["7.LS.1"]}))
    assert [m["code"] for m in seventh["matches"]] == ["7.LS.1"] and "Ohio 7th grade codes" in fallback_note(seventh["fallback"], "food webs")
    assert [m["code"] for m in _match("systems and energy", _Judge({"codes": ["7.LS.1", "6.LS.4"]}))["matches"]] == ["6.LS.4"]
    # no model: the class's own grade by its words, else none; a made-up answer is no answer
    monkeypatch.setattr(ts, "llm_api_key", lambda: None)
    assert [m["code"] for m in _match("living systems")["matches"]] == ["6.LS.4"]
    assert _match("volcanoes", _Judge({"codes": ["NOT.REAL"]}))["matches"] == []
    assert _match("cells", state="TX") is None                                                # not loaded: match_topic's job


def test_the_typed_code_is_found_however_the_list_spells_it():
    """Real SQL, on a list of its own: Ohio leaves Common Core's cluster letter out, and a teacher may type it."""
    from tests.test_print_for_class import _sql
    from psycopg2.extras import RealDictCursor

    from src.lms_agents.tools.db import get_connection
    # A domain of letters, as real codes have (NF, LS).
    framework, stem = str(uuid.uuid4()), "Q" + "".join(chr(65 + int(c, 16)) for c in uuid.uuid4().hex[:5])
    _sql("INSERT INTO standards_frameworks (framework_id, name, tier, priority, state_code) VALUES (%s::uuid, %s, 'state', 1, 'OH')",
         framework, f"Typed codes {stem}")
    for code, text, grade in ((f"6.{stem}.4", "Living systems work together.", "6"), (f"4.{stem}.2", "Compare two fractions.", "4"),
                              (f"CCSS.Math.Content.5.{stem}.B.7", "Add decimals.", "5")):
        _sql("INSERT INTO standards (framework_id, code, description, grade_level, subject, domain) VALUES (%s::uuid, %s, %s, %s, 'Science', 'Fixture')",
             framework, code, text, grade)
    try:
        def find(*codes):
            conn = get_connection()
            try:
                found = ts.find_typed(conn.cursor(cursor_factory=RealDictCursor), list(codes), state_code="OH", subject="Science",
                                      grade="6", teacher_id=TEACHER_ID)
            finally:
                conn.close()
            return {k: v["code"] for k, v in found.items()}

        assert find(f"6.{stem.lower()}.4") == {f"6.{stem.lower()}.4": f"6.{stem}.4"}
        assert find(f"4.{stem}.A.2") == {f"4.{stem}.A.2": f"4.{stem}.2"}                     # the cluster letter typed
        assert find(f"5.{stem}.7") == {f"5.{stem}.7": f"CCSS.Math.Content.5.{stem}.B.7"}     # and left out
        assert find(f"OH.Science.6.{stem}.4") == {f"OH.Science.6.{stem}.4": f"6.{stem}.4"}
        assert find(f"6.{stem}.9") == {}
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def test_the_states_clean_list_leaves_the_practices_out():
    """Real SQL: "Nature of Science" rows are practices, and the sheet that started this was filed under one."""
    from tests.test_print_for_class import _sql
    framework, stem, state = str(uuid.uuid4()), f"R{uuid.uuid4().hex[:5].upper()}", "WY"
    _sql("INSERT INTO standards_frameworks (framework_id, name, tier, priority, state_code) VALUES (%s::uuid, %s, 'state', 1, %s)",
         framework, f"Clean list {stem}", state)
    for code, text, domain in ((f"6.{stem}.4", "Living systems work together.", "Life Science"),
                               (f"68.{stem}.2", "Science knowledge of systems is based on evidence.", "Nature of Science"),
                               (f"6.{stem}.4.lp.a", "Point to a body system.", "Life Science")):
        _sql("INSERT INTO standards (framework_id, code, description, grade_level, subject, domain) VALUES (%s::uuid, %s, %s, '6', 'Science', %s)",
             framework, code, text, domain)
    try:
        listed = [s["code"] for s in ts.catalog(state_code=state, subject="Science", grade="6", teacher_id=TEACHER_ID)]
        assert f"6.{stem}.4" in listed and f"68.{stem}.2" not in listed and f"6.{stem}.4.lp.a" not in listed
        assert ts.catalog(state_code="ZZ", subject="Science", grade="6", teacher_id=TEACHER_ID) == []
    finally:
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


# ---------------------------------------------------------------------------
# 3. Create
# ---------------------------------------------------------------------------
@pytest.fixture
def science(world, monkeypatch):
    """Brian's class: 6th grade science, nothing on the shelf, and 6.LS.4 in the state's list."""
    from src.lms_agents.tools import google_connections
    world["cls"] = {"class_id": CLASS_ID, "name": "6th Grade Science", "grade_level": "6", "subject": "Science"}
    world["cards"] = []
    world["codes"] = [{"code": "68.NS.2", "short": "68.NS.2", "description": "Nature of science", "standard_id": None}]
    known = {"6.LS.4": {"code": "6.LS.4", "description": "Living systems at all levels work together.", "grade_level": "6", "standard_id": None},
             "7.LS.1": {"code": "7.LS.1", "description": "Energy flows.", "grade_level": "7", "standard_id": None}}
    monkeypatch.setattr(ts, "find_typed", lambda cur, codes, **kw: {c: known[c.upper()] for c in codes if c.upper() in known})
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")
    return world


def _intent(topic, action="find", **over):
    return {"action": action, "topic": topic, "template_id": None, "question_count": None, "grade": None, "subject": None,
            "confidence": 0.9, **over}


def test_the_conversation_that_started_this(science):
    science["intent"] = [_intent("Animal Body Systems (6.LS.4)")]
    first = turn(message="Lesson 3 Animal Body Systems Open in HMH 6.LS.4", class_id=CLASS_ID)
    # a topic alone is a worksheet, made at once under the typed code, with the slides a tap away
    assert first["message"]["text"] == "Requested a worksheet on Animal Body Systems (6.LS.4), 10 questions."
    assert [a["template_id"] for a in first["message"]["actions"]][:2] == ["slide_deck", "student_slides"]
    # the worksheet is still on its way, and the slides are not made to wait for it
    out = turn(thread_id=first["thread_id"], message="create Google SLIDES assingment for it.")
    order = science["enqueued"][-1][1]
    assert order["delivery"] == "student_slides" and order["standards_ids"] == ["6.LS.4"]
    assert out["message"]["text"].startswith("Requested slides students fill in on Animal Body Systems (6.LS.4), 8 questions.")


def test_a_google_slides_assignment_on_the_threads_topic(science):
    science["intent"] = [_intent("Animal Body Systems (6.LS.4)")]
    first = turn(message="ready-made sheets for Animal Body Systems 6.LS.4", class_id=CLASS_ID)
    assert first["message"]["text"].startswith("6.LS.4: Animal Body Systems.") and "68.NS.2" not in first["message"]["text"]
    out = turn(thread_id=first["thread_id"], message="create Google SLIDES assingment for it.")
    (_, order), = science["enqueued"]
    assert order["delivery"] == "student_slides" and order["standards_ids"] == ["6.LS.4"]
    assert order["topic"].startswith("Animal Body Systems (a Chromebook slides activity") and order["question_count"] == 8
    assert out["message"]["text"] == ("Requested slides students fill in on Animal Body Systems (6.LS.4), 8 questions. "
                                      "When they are ready, tap Google Slides above them to save them to your Drive.")
    assert out["context"]["google"] == "slides"


@pytest.mark.parametrize("message, what", [
    ("make a presentation about volcanoes", "slide_deck"), ("powerpoint on the water cycle", "slide_deck"),
    ("lesson slides on cells", "slide_deck"), ("google slides assignment on cells", "student_slides"),
    ("google slides students fill in on cells", "student_slides"),
])
def test_asking_for_slides_makes_slides(science, message, what):
    out = turn(message=message, class_id=CLASS_ID)
    (_, order), = science["enqueued"]
    assert (order["output_template_id"], order.get("delivery")) == (
        ("slide_deck", None) if what == "slide_deck" else ("worksheet", "student_slides"))
    assert out["message"]["kind"] == "make" and "worksheet" not in out["message"]["text"]


def test_google_slides_alone_asks_which_kind_and_the_button_makes_them(science):
    science["intent"] = [_intent("cells")]
    asked = turn(message="make 8 google slides on cells", class_id=CLASS_ID)
    assert asked["message"]["kind"] == "clarify" and science["enqueued"] == []
    assert asked["message"]["text"] == "Which slides on cells: ones you teach from, or ones students fill in and turn in?"
    out = turn(thread_id=asked["thread_id"], action="make", template_id="slide_deck")
    (_, order), = science["enqueued"]
    assert order["output_template_id"] == "slide_deck" and order["deck_from"] == "topic" and order["topic"] == "cells"
    assert order["slide_count"] == 8 and "8 slides" in out["message"]["text"] and "tap Google Slides" in out["message"]["text"]
    # the next sheet in the thread is not cut to the slides' few questions
    turn(thread_id=asked["thread_id"], action="make", template_id="worksheet")
    assert science["enqueued"][-1][1]["question_count"] == 10


@pytest.mark.parametrize("words, kind", [("the ones students fill in", "student_slides"), ("to teach from", "slide_deck"), ("first one", "slide_deck")])
def test_the_answer_may_be_typed(science, words, kind):
    asked = turn(message="google slides on cells", class_id=CLASS_ID)
    turn(thread_id=asked["thread_id"], message=words)
    (_, order), = science["enqueued"]
    assert (order.get("delivery") or order["output_template_id"]) == kind


def test_slides_with_no_topic_ask_for_one_and_then_make_them(science):
    asked = turn(message="make a presentation", class_id=CLASS_ID)
    assert "What should the slides be on?" in asked["message"]["text"] and science["enqueued"] == []
    turn(thread_id=asked["thread_id"], message="photosynthesis")
    assert science["enqueued"][0][1]["output_template_id"] == "slide_deck" and science["enqueued"][0][1]["topic"] == "photosynthesis"


@pytest.mark.parametrize("template_id", ["worksheet", "student_slides", "slide_deck"])
@pytest.mark.parametrize("mode", ["questions_only", "tutorial", "reading"])
def test_create_support_choice_reaches_the_assignment_and_its_next_version(science, template_id, mode):
    from src.lms_agents.routers.assignments import WorkOrder, build_revision_work_order
    from src.lms_agents.routers.create import TurnRequest

    request = TurnRequest(message="Make a worksheet on animal body systems 6.LS.4", class_id=CLASS_ID,
                          template_id=template_id, student_support=mode)
    turn(**request.model_dump(exclude_none=True))
    (_, order), = science["enqueued"]
    assert order["student_support"] == WorkOrder(student_support=mode).student_support
    assert (order.get("delivery") or order["output_template_id"]) == template_id
    again = build_revision_work_order({"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID,
                                       "work_order": order}, "regenerate")
    assert again["student_support"] == mode


def test_regenerating_questions_only_keeps_the_requested_number_of_problems():
    from src.lms_agents.routers.assignments import build_revision_work_order

    source = {"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "output_template_id": "slide_deck",
              "questions": [{"question_number": n} for n in range(1, 13)],
              "work_order": {"student_support": "questions_only", "deck_from": "topic", "count_asked": True}}
    again = build_revision_work_order(source, "make_easier")
    assert again["count_asked"] and again["question_count"] == 12
    assert td.plan(question_count=again["question_count"], student_support=again["student_support"])["questions"] == 12


def test_clarification_keeps_the_choice_until_that_material_is_made(science):
    asked = turn(message="Make a presentation on body systems", student_support="questions_only")
    assert asked["message"]["pending"] == "grade_subject"
    made = turn(thread_id=asked["thread_id"], message="6th grade science")
    assert science["enqueued"][0][1]["student_support"] == "questions_only"
    assert "student_support" not in made["context"]


def test_the_pages_slides_choice_makes_that_kind(science):
    out = turn(message="Animal Body Systems 6.LS.4", class_id=CLASS_ID, google="slides", template_id="student_slides")
    (_, order), = science["enqueued"]
    assert order["delivery"] == "student_slides" and order["standards_ids"] == ["6.LS.4"] and out["message"]["kind"] == "make"


@pytest.mark.parametrize("template_id", ["slide_deck", "student_slides"])
def test_the_pages_photorealistic_choice_reaches_the_slides_job(science, template_id):
    turn(message="Animal Body Systems 6.LS.4", class_id=CLASS_ID, template_id=template_id,
         slide_image_style="photorealistic")
    (_, order), = science["enqueued"]
    assert order["slide_image_style"] == "photorealistic"


def test_a_teacher_with_no_class_is_asked_grade_and_subject_and_keeps_their_code(science):
    asked = turn(message="make a presentation on body systems 6.LS.4")
    assert asked["message"]["pending"] == "grade_subject" and science["enqueued"] == []
    turn(thread_id=asked["thread_id"], message="6th grade science")
    (_, order), = science["enqueued"]
    assert order["output_template_id"] == "slide_deck" and order["topic"] == "body systems" and order["standards_ids"] == ["6.LS.4"]


def test_the_classes_own_count_and_a_count_in_the_words(science):
    science["cls"]["question_counts"] = {"student_slides": 6}
    turn(message="google slides assignment on cells", class_id=CLASS_ID)
    assert science["enqueued"][-1][1]["question_count"] == 6
    turn(message="google slides assignment on cells with 12 questions", class_id=CLASS_ID)
    assert science["enqueued"][-1][1]["question_count"] == 12


def test_a_quiz_in_google_slides_keeps_its_format(science):
    turn(message="quiz in google slides on cells", class_id=CLASS_ID)
    (_, order), = science["enqueued"]
    assert order["output_template_id"] == "quiz_test" and order["delivery"] == "student_slides"


def test_a_code_lulia_does_not_have_and_another_grades_code_are_said(science):
    missing = turn(message="cells 6.LS.9", class_id=CLASS_ID)
    assert "I couldn't find 6.LS.9 in Ohio's standards." in missing["message"]["text"]
    other = turn(message="energy 7.LS.1", class_id=CLASS_ID)
    assert "worksheet on energy (7.LS.1)" in other["message"]["text"] and "That is a 7th grade standard." in other["message"]["text"]
    alone = turn(message="6.LS.4", class_id=CLASS_ID)          # the code by itself: its own words are the topic
    assert "worksheet on Living systems at all levels work together (6.LS.4)" in alone["message"]["text"]


def test_slides_in_words_the_reader_does_not_know(science):
    science["intent"] = [_intent("cells", action="slides", slides="teach")]
    turn(message="something to put up on the screen while I explain cells", class_id=CLASS_ID)
    assert science["enqueued"][0][1]["output_template_id"] == "slide_deck"


def test_the_daily_limit_is_said_for_slides_too(science, monkeypatch):
    from src.lms_agents.routers import assignments as router
    from src.lms_agents.tools.launch_limits import DailyCapReached

    async def _capped(payload):
        raise DailyCapReached(30, 30)
    monkeypatch.setattr(router, "enqueue_generation", _capped)
    assert "free-launch limit" in turn(message="powerpoint on cells", class_id=CLASS_ID)["message"]["text"]


def _with_artifact(world, **over):
    first = turn(message="ready-made sheets on cells", class_id=CLASS_ID)
    world["artifacts"][ARTIFACT_ID] = _artifact("complete", **over)
    t = world["threads"][first["thread_id"]]
    t["artifact_ids"].append(ARTIFACT_ID)
    t["context"]["artifact_id"] = ARTIFACT_ID
    return first["thread_id"]


def test_a_sheet_on_screen_becomes_slides_students_fill_in_with_no_model(science, monkeypatch):
    from src.lms_agents.tools import assignment_refiner
    made = str(uuid.uuid4())

    def _as(source, teacher, *, client=None, student_support=None):
        science["artifacts"][made] = _artifact("complete", assignment_id=made, delivery="student_slides")
        return {"applied": True, "assignment_id": made, "version": 2, "summary": "12 slides, one for each question, with a box to type in."}
    monkeypatch.setattr(assignment_refiner, "as_student_slides", _as)
    tid = _with_artifact(science)
    out = turn(thread_id=tid, message="turn this into a google slides assignment")
    assert out["message"]["kind"] == "student_slides" and out["message"]["artifact_id"] == made and science["enqueued"] == []
    # on student slides, "put it in google slides" is the save
    saved = turn(thread_id=tid, message="put it in google slides")
    assert saved["message"]["actions"] == [{"type": "google", "kind": "student_slides", "assignment_id": made,
                                           "label": "Save to Google Slides", "primary": True}]


def test_a_new_topic_is_not_made_from_the_sheet_on_screen(science):
    tid = _with_artifact(science)
    science["intent"] = [_intent("volcanoes")]
    turn(thread_id=tid, message="make a presentation on volcanoes")
    assert science["enqueued"][0][1]["topic"] == "volcanoes" and science["enqueued"][0][1]["output_template_id"] == "slide_deck"


def test_words_about_the_slides_on_screen_change_them(science, monkeypatch):
    asked = []

    def _change(source, teacher, message, client=None):
        asked.append(message)
        new_id = str(uuid.uuid4())
        science["artifacts"][new_id] = _artifact("complete", assignment_id=new_id, output_template_id="slide_deck")
        return {"applied": True, "assignment_id": new_id, "version": 2, "summary": "Changed slide 4. Every slide was checked."}
    monkeypatch.setattr(dg, "change_deck", _change)
    tid = _with_artifact(science, output_template_id="slide_deck")
    for message in ("make slide 4 simpler", "add a slide on the heart", "make the slides shorter", "make it easier"):
        out = turn(thread_id=tid, message=message)
        assert out["message"]["kind"] == "refine" and "Changed slide 4" in out["message"]["text"], message
    assert asked == ["make slide 4 simpler", "add a slide on the heart", "make the slides shorter", "make it easier"]
    for message in ("make slides for this", "turn this into a presentation"):
        again = turn(thread_id=tid, message=message)
        assert again["message"]["kind"] == "info" and "already a slide deck" in again["message"]["text"], message
    turn(thread_id=tid, message="make a presentation on volcanoes")
    assert science["enqueued"][0][1]["topic"] == "volcanoes" and len(asked) == 4
    # slides students fill in come from the topic, never from a deck's few questions
    turn(thread_id=tid, message="now a google slides assignment for it")
    assert science["enqueued"][-1][1]["delivery"] == "student_slides"


def test_the_next_topic_after_slides_is_a_sheet_again(science):
    first = turn(message="powerpoint on cells", class_id=CLASS_ID)
    out = turn(thread_id=first["thread_id"], message="photosynthesis")
    assert out["message"]["kind"] == "make" and science["enqueued"][-1][1]["output_template_id"] == "worksheet"
    assert not science["enqueued"][-1][1].get("delivery")


def test_a_slides_kind_is_not_a_sheet_to_switch_to(science):
    tid = _with_artifact(science)
    with pytest.raises(orch.CreateError):
        turn(thread_id=tid, action="refine", template_id="slide_deck")


def test_student_slides_are_named_and_staged_as_slides():
    row = {"assignment_id": ARTIFACT_ID, "title": "Cells", "status": "generating", "stage": "rendering",
           "output_template_id": "worksheet", "delivery": "student_slides", "has_content": True}
    summary = orch._artifact_summary(row)
    assert summary["template_label"] == "Student slides" and summary["delivery"] == "student_slides"
    assert summary["stage_label"] == "Laying out the slides" and summary["looks"] == []
    deck = orch._artifact_summary({**row, "delivery": None, "output_template_id": "slide_deck", "stage": "checking"})
    assert deck["template_label"] == "Teaching slides" and deck["stage_label"] == "Checking the slides"
    assert orch._artifact_summary({**row, "delivery": None})["stage_label"] == "Laying out the sheet"


# ---------------------------------------------------------------------------
# 4. Writing slides from a topic
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["questions_only", "reading", "tutorial"])
def test_teaching_deck_matches_selected_introduction_in_preview_and_export(mode):
    from src.lms_agents.tools.assignment_pptx import deck_outline
    from src.lms_agents.tools.slide_html_builder import deck_slides

    order = {**SCIENCE, "student_support": mode}
    counts = td.plan(None, 3, student_support=mode)
    raw = {**_topic_raw(teach=6), "reading": {"title": "Background", "paragraphs": ["Tissues form organs."]}}
    content, errors = td.build_content(raw, order, counts)
    assert not errors
    preview = deck_slides(content, order)
    export = deck_outline(content, order)
    kinds = [s["kind"] for s in preview]
    assert kinds == [s["kind"] for s in export]
    assert len(kinds) == counts["total"] and kinds.count("practice") == 3
    assert kinds.count("passage") == int(mode == "reading")
    assert ("teach" in kinds) == ("worked" in kinds) == (mode == "tutorial")
    assert all("It does job" not in s["body"] for s in preview)
    assert all(not s.get("answer") for s in export if s["kind"] == "practice")
    assert deck_outline(content, order, teacher=True)[-1]["kind"] == "answer_key"


def test_background_reading_and_source_are_both_kept_when_a_sheet_becomes_teaching_slides(stored, monkeypatch):
    content = {**_content(3), "student_support": "reading", "student_intro": "A grid locates points.",
               "passage": {"title": "The source map", "text": "The fountain is at the origin."}}
    monkeypatch.setattr(dg, "_call_claude", lambda *_args, **_kwargs: pytest.fail("the sheet already has a reading"))
    out = dg.make_deck(_row(content), TEACHER_ID, client=object(), student_support="reading")
    assert out["applied"]
    assert out["student_html"].count("A grid locates points.") == 1
    assert out["student_html"].count("The fountain is at the origin.") == 1
    assert "Show your work" not in out["student_html"]
    assert _inserted(stored)[2]["questions"] == content["questions"]


def test_small_plain_tutorial_deck_keeps_practice_and_large_decks_keep_the_tutorial_short():
    for plain in (True, False):
        small = td.plan(4, 1, plain=plain, student_support="tutorial")
        assert small == {"teach": 1, "questions": 1, "goal": False, "worked": True, "closing": False, "total": 4}
        assert td.plan(3, plain=plain, student_support="tutorial")["questions"] == 1
        long = td.plan(20, plain=plain, student_support="tutorial")
        assert long["total"] == 20 and long["questions"] == 17 and long["teach"] == 1 and long["worked"]


@pytest.mark.parametrize("mode", ["tutorial", "questions_only", "reading"])
def test_fixing_a_practice_question_keeps_exactly_the_selected_introduction(mode, monkeypatch):
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools.slide_html_builder import deck_slides

    order = {**SCIENCE, "student_support": mode}
    raw = {**_topic_raw(), "reading": {"title": "Background", "paragraphs": ["Tissues form organs."]}}
    counts = td.plan(3, student_support=mode)
    original, errors = td.build_content(raw, order, counts)
    assert not errors and counts["teach"] == 0
    patch = {**raw, "questions": [{"from": 1, "question_text": "Which organs help a dog run?", "answer": "Muscles."}]}
    monkeypatch.setattr(dg, "hidden", lambda _teacher_id, text: text)
    monkeypatch.setattr(assignment_crew, "_call_claude", lambda *_, **__: json.dumps(patch))
    revised = dp.rewriter(order, {}, own_questions=True, client=object())(
        original, [{"path": ("question", 1), "what": "Ambiguous question.", "fix": "Clarify."}])
    assert revised and revised["questions"][0]["question_text"] == "Which organs help a dog run?"
    assert [s["kind"] for s in deck_slides(revised, order)] == [s["kind"] for s in deck_slides(original, order)]


def test_generated_background_can_be_corrected_without_changing_the_original_document():
    order = {**SCIENCE, "student_support": "reading"}
    raw = {**_topic_raw(), "reading": {"title": "Background", "paragraphs": ["The original line."]}}
    content, errors = td.build_content(raw, order, td.plan(4, student_support="reading"))
    assert not errors
    content["passage"] = {"title": "Observation log", "text": "The sample has three layers."}
    change = {"reading": {"title": "Background", "paragraphs": ["An accurate introduction."]},
              "passage": {"text": "Invented document."}}
    assert "The original line." in dp.indexed(content, own_questions=True)
    parts = dc.slide_parts(content, order)
    for slide, expected in ((2, "An accurate introduction."), (3, "The original line.")):
        patched, problems = dp.apply_patch(content, change, own_questions=True, only={parts[slide - 1]})
        assert not problems and patched["deck"]["reading"]["paragraphs"] == [expected]
        assert patched["passage"] == content["passage"]


def test_how_many_slides_there_are():
    assert td.plan() == {"teach": 4, "questions": 3, "goal": True, "worked": True, "closing": True, "total": 11}
    for n in range(td.FEWEST, td.MOST + 1):
        plan = td.plan(n)
        assert plan["total"] == n and plan["teach"] >= 2, plan
    assert td.plan(8)["teach"] == 3 and td.plan(None, 6)["questions"] == 6 and td.plan(None, 6)["total"] == 14
    assert td.plan("nonsense")["total"] == 11 and td.plan(500)["total"] == td.MOST


def test_the_reply_becomes_stored_content_held_to_the_count():
    counts = td.plan()
    content, errors = td.build_content(_topic_raw(teach=6, questions=5), SCIENCE, counts)
    assert errors == [] and len(content["deck"]["teach"]) == 4 and len(content["questions"]) == 3
    assert content["title"] == "Animal Body Systems — Slides" and content["deck"]["meta"]["codes"] == ["6.LS.4"]
    assert content["scaffolds"]["vocabulary_box"] == [{"term": "organ", "definition": "a body part with a job."}]
    assert content["deck"]["objective_notes"] == "organ: a body part with a job."
    assert content["questions"][0] == {"question_number": 1, "question_text": "What does system 1 do for the body?", "question_type": "short_answer",
                                       "answer": "It does job 1.", "difficulty": "medium", "points": 1, "standard_code": "6.LS.4"}
    assert content["deck"]["practice_notes"] == {"1": "Listen for job 1.", "2": "Listen for job 2.", "3": "Listen for job 3."}
    from src.lms_agents.tools.slide_html_builder import deck_slides
    assert len(deck_slides(content, SCIENCE, teacher=False)) == counts["total"] == 11
    short, errors = td.build_content(_topic_raw(teach=2, questions=1), SCIENCE, counts)
    assert any("4 teach slides" in e for e in errors) and any("3 practice questions" in e for e in errors)
    assert td.build_content(["no"], SCIENCE, counts)[1] == ["the response was not a JSON object"]


@pytest.fixture
def writing(monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools import standards_match
    calls = []

    def script(*replies):
        queue = [r if isinstance(r, str) else json.dumps(r) for r in replies]

        def _call(client, model, system, user, max_tokens=0):
            calls.append({"system": system, "user": user})
            return queue.pop(0)
        monkeypatch.setattr(crew, "_call_claude", _call)
        monkeypatch.setattr(dg, "_call_claude", _call)
        return calls
    monkeypatch.setattr(crew, "search_teacher_plans", lambda *a, **k: [{"source_name": "My unit · Drive 1", "content": "Use the dog example."}])
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: {c: "Living systems work together." for c in codes})
    monkeypatch.setattr(dg, "hidden", lambda tid, text: text.replace("Maya", "a student"))
    return script


def test_the_topic_comes_first_and_the_standards_serve_it(writing):
    calls = writing(_topic_raw())
    content = td.write({**SCIENCE, "topic": "Animal body systems for Maya"}, client=object())
    assert len(content["questions"]) == 3 and len(calls) == 1
    user = calls[0]["user"]
    assert user.startswith("LESSON\n- TOPIC: Animal body systems for a student") and "6.LS.4: Living systems work together." in user
    assert "4 teach slides" in user and "3 practice questions" in user and "Use the dog example." in user and "Maya" not in user
    assert "TOPIC is the boundary" in calls[0]["system"][1]["text"] and calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_a_short_reply_is_asked_for_again_and_then_given_up(writing):
    calls = writing(_topic_raw(teach=2), _topic_raw())
    assert len(td.write(SCIENCE, client=object())["deck"]["teach"]) == 4
    assert "PREVIOUS ATTEMPT FAILED" in calls[1]["user"] and "4 teach slides (got 2)" in calls[1]["user"]
    writing(_topic_raw(teach=2), _topic_raw(teach=2))
    with pytest.raises(td.SlidesProblem):
        td.write(SCIENCE, client=object())
    wordy = _topic_raw()
    wordy["teach"][0]["bullets"][0] = "a bullet that goes on for a good deal longer than twelve words does here"
    writing(wordy, wordy)
    assert td.write(SCIENCE, client=object())["deck"]["teach"][0]["bullets"][0].startswith("a bullet")     # wordy is still slides


def test_the_slides_are_stored_as_a_deck_with_no_sheet_behind_it(monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew
    saved = {}
    monkeypatch.setattr(crew, "_store_assignment", lambda order, content, rubric, qa, views, **kw: saved.update(
        order=order, content=content, rubric=rubric, qa=qa, views=views, kw=kw) or kw["assignment_id"])
    report = {"checked": True, "check_these": [], "fixed": 0}
    assert td.store(SCIENCE, _topic_content(), report, "row-1") == "row-1"
    assert saved["content"]["deck"]["slide_count"] == 11 and saved["order"]["question_count"] == 3
    assert saved["rubric"] == {"answer_key": [{"question_number": n, "correct_answer": f"It does job {n}.", "points": 1} for n in (1, 2, 3)],
                               "total_points": 3}
    assert saved["qa"]["deck_check"] == report and "score" not in saved["qa"] and saved["qa"]["approved"] is True
    assert saved["views"]["student_html"].count('class="slide-page"') == 11 and "It does job 1." not in saved["views"]["student_html"]
    assert "It does job 1." in saved["views"]["answer_key_html"] and saved["kw"]["assignment_id"] == "row-1"


def test_slides_from_a_topic_have_a_job_of_their_own_and_count_as_fresh():
    from src.lms_agents.inngest.functions import all_functions, slides_generation
    from src.lms_agents.routers.assignments import build_revision_work_order
    from src.lms_agents.tools import launch_limits
    from src.lms_agents.tools.teacher_guide import event_name
    assert event_name(SCIENCE) == td.EVENT and slides_generation in all_functions
    assert event_name({"output_template_id": "slide_deck"}) == "assignment/generation.requested"      # a deck of a sheet
    assert "work_order->>'deck_from' = 'topic'" in launch_limits.FRESH_DRAFTS_TODAY_SQL
    again = build_revision_work_order({"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "output_template_id": "slide_deck",
                                       "work_order": {"deck_from": "topic", "slide_count": 8, "topic": "cells"}}, "regenerate")
    assert event_name(again) == td.EVENT and again["slide_count"] == 8 and again["topic"] == "cells"


# ---------------------------------------------------------------------------
# 5. The check
# ---------------------------------------------------------------------------
def test_slides_are_numbered_as_they_are_on_the_screen():
    content = _topic_content()
    parts = dc.slide_parts(content, SCIENCE)
    assert parts[:3] == [("title",), ("objective",), ("teach", 1)] and parts[6] == ("worked_example",) and parts[-1] == ("closing",)
    rows = dc.plain(content, SCIENCE)
    assert rows[1]["words"][0]["term"] == "organ" and rows[7] == {
        "slide": 8, "practice_question": "What does system 1 do for the body?", "key_answer": "It does job 1.", "teacher_note": "Listen for job 1."}


@pytest.mark.parametrize("question, answer, given", [
    ("Its lungs take in oxygen, while its heart moves blood. Which task does each organ perform?", "lungs; heart", True),
    ("The stomach breaks down food. What breaks down food?", "the stomach", True),
    ("What breaks down food?", "the stomach", False),
    ("Is the heart an organ or a tissue?", "an organ", False),          # the choices are printed on purpose
    ("True or false: the skin is an organ.", "true", False),
    ("What is 3/4 + 1/4?", "1", False),
    ("Put in order: organ, cell, system, tissue.", "cell, tissue, organ, system", False),      # a list to sort holds its answer
    ("What is the difference between a tissue and an organ?", "An organ is made of tissue", False),
    ("Why does a runner breathe faster?", "The muscles need more oxygen so the lungs work harder", False),
])
def test_a_question_that_gives_itself_away(question, answer, given):
    assert dc.gives_itself_away(question, answer) is given


def test_what_code_is_certain_of():
    content = _topic_content()
    deck = content["deck"]
    deck["teach"][0]["bullets"][0] = "3/4 + 1/4 = 2"
    deck["teach"][1]["notes"] = "Watch for students who write 1/2 + 1/3 = 2/5. It is common."
    deck["worked_example"] = {"problem": "What is 1/2 + 1/4?", "steps": ["Rename 1/2 as 2/4"], "answer": "2/6"}
    content["questions"][0].update(question_text="The lungs take in air. What takes in air?", answer="the lungs")
    content["questions"][1].update(question_text="What is 1/2 + 1/4?", answer="2/6")
    content["questions"][2].update(question_text="Is 2/4 = 1/3? Explain.", answer="no, 2/4 is 1/2")
    found = dc.problems(content, SCIENCE)
    assert {(f["path"], f["kind"]) for f in found if f["sure"]} == {
        (("teach", 1), "false_statement"), (("worked_example",), "wrong_answer"), (("question", 2), "wrong_answer")}
    assert [(f["path"], f["kind"]) for f in found if not f["sure"]] == [(("question", 1), "answer_given_away")]    # only suspected
    mended, left = dc.without(content, [f for f in found if f["sure"]])
    assert left == [] and "worked_example" not in mended["deck"] and mended["deck"]["teach"][0]["bullets"] == ["Systems work together 1"]
    assert [q["question_number"] for q in mended["questions"]] == [1, 2]
    assert mended["deck"]["practice_notes"] == {"1": "Listen for job 1.", "2": "Listen for job 3."}      # each note stays with its question
    # the sheet's own questions are not this check's business
    assert not any(f["path"][0] == "question" for f in dc.problems(content, SCIENCE, own_questions=False))


def test_a_banned_word_goes_back_unless_it_is_the_topic(monkeypatch):
    from src.lms_agents.tools import pedagogy_director
    monkeypatch.setattr(pedagogy_director, "judge_rails", lambda grade, subject: {"banned_terms": ["organelle"]})
    content = _topic_content()
    content["deck"]["teach"][2]["bullets"][0] = "Each organelle has a job"
    assert [f["kind"] for f in dc.problems(content, SCIENCE)] == ["above_grade"]
    assert dc.problems(content, {**SCIENCE, "topic": "What an organelle does"}) == []


def test_the_judges_reports_are_held_to_the_kinds_and_the_slides():
    content = _topic_content()
    reply = {"my_answers": {}, "problems": [
        {"slide": 4, "kind": "false_statement", "what": "it says cells are organs", "right": "cells make up organs"},
        {"slide": 99, "kind": "wrong_answer", "what": "the key is wrong", "right": "lungs"},
        {"slide": 5, "kind": "false_statement", "what": "a doubt with nothing better"},
        {"slide": 6, "kind": "style", "what": "it is plain", "right": "x"},
        {"slide": 3, "kind": "off_topic", "what": "no error here"}]}
    found = dc.judge(SCIENCE, content, client=_Judge(reply))
    assert [(f["path"], f["kind"]) for f in found] == [(("teach", 2), "false_statement"), (("deck",), "wrong_answer")]
    sheet = {"my_answers": {}, "problems": [{"slide": 8, "kind": "wrong_answer", "what": "the key is wrong", "right": "lungs"}]}
    assert dc.judge(SCIENCE, content, own_questions=False, client=_Judge(sheet)) == []       # the sheet's key was checked with the sheet
    with pytest.raises(dc.NotChecked):
        dc.judge(SCIENCE, content, client=_Judge({"verdict": "fine"}, {}))


def test_sound_slides_are_checked_once():
    model = _Judge(CLEAN)
    content, report = dc.checked(SCIENCE, _topic_content(), lambda c, f: pytest.fail("nothing to fix"), client=model)
    assert report == {"checked": True, "check_these": [], "fixed": 0} and len(model.prompts) == 1


def test_what_is_found_goes_back_once_and_is_read_again():
    fixed = _topic_content()
    fixed["deck"]["teach"][1]["bullets"][0] = "Cells make up organs"
    model = _Judge(_problem(4), CLEAN)
    content, report = dc.checked(SCIENCE, _topic_content(), lambda c, f: fixed, client=model)
    assert content == fixed and report == {"checked": True, "check_these": [], "fixed": 1}


def test_what_the_judge_still_doubts_is_read_once_more_and_shown():
    model = _Judge(_problem(4), _problem(4), {"verdicts": [{"n": 1, "true_answer": "tissues", "wrong": True}]})
    _, report = dc.checked(SCIENCE, _topic_content(), lambda c, f: None, client=_Judge(_problem(4), {"verdicts": [{"n": 1, "wrong": True}]}))
    assert report["checked"] and report["check_these"] == [{"slide": 4, "what": "it says organs are cells. Should be: organs are made of tissues"}]
    _, report = dc.checked(SCIENCE, _topic_content(), lambda c, f: copy.deepcopy(c), client=model)
    assert len(report["check_these"]) == 1
    _, dropped = dc.checked(SCIENCE, _topic_content(), None, client=_Judge(_problem(4), {"verdicts": [{"n": 1, "wrong": False}]}))
    assert dropped["check_these"] == []                     # a teacher is not sent to look at a line that is right
    _, taste = dc.checked(SCIENCE, _topic_content(), None, client=_Judge(_problem(4, kind="above_grade", what="hard words", right="")))
    assert taste["check_these"] == []


def test_no_verdict_is_not_the_same_as_nothing_wrong():
    _, report = dc.checked(SCIENCE, _topic_content(), None, client=_Judge(RuntimeError("down"), RuntimeError("down")))
    assert report["checked"] is False
    bad = _topic_content()
    bad["questions"][0].update(question_text="What is 3 + 4?", answer="8")
    mended, report = dc.checked(SCIENCE, bad, None, client=_Judge(RuntimeError("down")))
    assert report["checked"] is False and len(mended["questions"]) == 2        # what code is certain of goes either way


def test_what_code_only_suspects_is_asked_about_and_never_taken_out():
    """Seen in the browser: a sound "put in order" question was taken out because its list is its answer."""
    content = _topic_content()
    content["questions"][0].update(question_text="The skin covers us. What covers us?", answer="the skin")
    upheld = _Judge(CLEAN, {"verdicts": [{"n": 1, "true_answer": "the skin", "wrong": True}]})
    kept, report = dc.checked(SCIENCE, content, None, client=upheld)
    assert len(kept["questions"]) == 3 and report["check_these"][0]["slide"] == 8 and "gives its own answer away" in report["check_these"][0]["what"]
    kept, report = dc.checked(SCIENCE, content, None, client=_Judge(CLEAN, {"verdicts": [{"n": 1, "wrong": False}]}))
    assert len(kept["questions"]) == 3 and report["check_these"] == []
    # the judge and code saying the same thing is one report
    same = {"my_answers": {}, "problems": [{"slide": 8, "kind": "answer_given_away", "what": "it names the skin", "right": ""}]}
    _, report = dc.checked(SCIENCE, content, None, client=_Judge(same, {"verdicts": [{"n": 1, "wrong": True}]}))
    assert [c["what"] for c in report["check_these"]] == ["it names the skin."]


def test_the_teacher_sees_what_the_check_came_to():
    def label(qa):
        return trust_summary(qa, has_content=True, source=None)
    sound = label({"deck_check": {"checked": True, "check_these": []}, "deck": {}})
    assert (sound["label"], sound["key_checked"], sound["check_these"]) == ("Slides checked", True, [])
    doubt = label({"deck_check": {"checked": True, "check_these": [{"slide": 4, "what": "Look."}]}})
    assert doubt["label"] == "Slides checked · 1 to look at" and doubt["key_problems"] == 1 and doubt["check_these"][0]["slide"] == 4
    assert label({"deck_check": {"checked": False}})["key_checked"] is False
    # a deck made before the check carried its sheet's score as its own
    old = label({"score": 90, "deck": {"slide_count": 17}})
    assert old["qa_score"] is None and "teaching slides not checked" in old["label"]
    assert label({"score": 90})["label"] == "Quality 90 · key checked by the judge"


def test_slides_made_from_a_sheet_are_checked_and_never_carry_its_score(stored, monkeypatch):
    from src.lms_agents.tools import slide_artwork
    monkeypatch.setattr(dg, "_call_claude", lambda *a, **k: json.dumps(DECK_RAW))
    monkeypatch.setattr(slide_artwork, "make_cover_art", lambda *a, **k: pytest.fail("Deck generation requested new cover art"))
    judge = _Judge(CLEAN)
    out = dg.make_deck({**_row(_content(8)), "qa_report": {"score": 90, "approved": True}}, TEACHER_ID, client=judge)
    assert out["applied"] and out["checked"] == {"checked": True, "check_these": [], "fixed": 0} and out["summary"].endswith("Every slide was checked.")
    assert '"checked_before": true' in judge.prompts[0] and "What a fraction shows" in judge.prompts[0]
    report = next(p.adapted for sql, params in stored if "INSERT" in sql for p in params
                  if hasattr(p, "adapted") and isinstance(p.adapted, dict) and "deck_check" in p.adapted)
    assert "score" not in report and report["approved"] is True


# ---------------------------------------------------------------------------
# 6. Changing slides by message
# ---------------------------------------------------------------------------
def test_slides_that_are_not_named_stay_and_stay_in_place():
    assert dp.sequence([1, 2, 3], [{"keep": 1}, {"from": 2, "title": "New"}], may_drop=False) == [(1, None), (2, {"title": "New"}), (3, None)]
    assert dp.sequence([1, 2, 3], [{"keep": 1}, {"title": "Added"}, {"keep": 3}], may_drop=True) == [(1, None), (None, {"title": "Added"}), (3, None)]
    assert dp.sequence([1, 2], [{"keep": 2}, {"keep": 1}, {"keep": 2}, {"keep": 9}, "x"], may_drop=False) == [(2, None), (1, None)]
    assert dp.named_slides("make slide 4 simpler") == {4} and dp.named_slides("slides 3, 5 and 7 are too long") == {3, 5, 7}
    parts = dc.slide_parts(_topic_content(), SCIENCE)
    assert dp.held_to("make slide 4 simpler", parts) == {("teach", 2)}
    assert dp.held_to("add a slide after slide 4", parts) is None and dp.held_to("remove slide 4", parts) is None and dp.held_to("make it fun", parts) is None


def test_a_change_to_one_slide_changes_nothing_else():
    content = _topic_content()
    patch = {"title": "Another title", "teach": [{"from": 1, "title": "Changed too", "bullets": ["one thing", "two things"], "notes": "n"},
                                                 {"from": 2, "title": "Simpler", "bullets": ["Lungs take in air", "The heart pumps"], "notes": "Say it."}],
             "questions": [{"from": 1, "question_text": "New?", "answer": "yes"}]}
    only = dp.held_to("make slide 4 simpler", dc.slide_parts(content, SCIENCE))
    new, errors = dp.apply_patch(content, patch, own_questions=True, only=only)
    assert errors == [] and new["deck"]["teach"][1]["title"] == "Simpler"
    assert new["deck"]["title"] == content["deck"]["title"] and new["questions"] == content["questions"]
    assert [t for i, t in enumerate(new["deck"]["teach"]) if i != 1] == [t for i, t in enumerate(content["deck"]["teach"]) if i != 1]
    assert dp.what_changed(content, new, SCIENCE) == "Changed slide 4."


def test_adding_and_taking_out_slides_says_so():
    content = _topic_content()
    added, errors = dp.apply_patch(content, {"teach": [{"keep": 1}, {"title": "The heart", "bullets": ["It pumps blood", "It never rests"], "notes": "n"},
                                                       {"keep": 2}, {"keep": 3}, {"keep": 4}]}, own_questions=True)
    assert errors == [] and len(added["deck"]["teach"]) == 5 and dp.what_changed(content, added, SCIENCE) == "Added slide 4."
    out, errors = dp.apply_patch(content, {"questions": [{"keep": 1}, {"keep": 3}]}, own_questions=True, may_drop=True)
    assert errors == [] and [q["question_number"] for q in out["questions"]] == [1, 2] and out["questions"][1]["answer"] == "It does job 3."
    assert out["deck"]["practice_notes"] == {"1": "Listen for job 1.", "2": "Listen for job 3."} and "Took out 1 slide." in dp.what_changed(content, out, SCIENCE)
    kept, _ = dp.apply_patch(content, {"questions": [{"keep": 1}], "worked_example": None}, own_questions=True)
    assert len(kept["questions"]) == 3 and kept["deck"]["worked_example"]           # left out without being asked for
    sheets, _ = dp.apply_patch(content, {"questions": [{"from": 1, "question_text": "New?", "answer": "yes"}]}, own_questions=False)
    assert sheets["questions"] == content["questions"]


def _deck_source(content=None, **over):
    return {"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "class_id": CLASS_ID, "status": "complete", "version": 1,
            "output_template_id": "slide_deck", "design_theme": "retro_earth", "content_json": content or _topic_content(),
            "answer_key": {}, "work_order": dict(SCIENCE), "plan_id": None, "pack_id": None, **over}


def test_changing_slides_makes_a_new_version(stored, writing):
    calls = writing({"teach": [{"keep": 1}, {"from": 2, "title": "Simpler", "bullets": ["Lungs take in air", "The heart pumps"], "notes": "Say it."}]})
    out = dg.change_deck(_deck_source(), TEACHER_ID, "make slide 4 simpler for Maya", client=_Judge(CLEAN))
    assert out["applied"] and out["version"] == 2 and out["summary"] == "Changed slide 4. Every slide was checked."
    assert "make slide 4 simpler for a student" in calls[0]["user"] and "slide 4: teach 2" in calls[0]["user"] and "Maya" not in calls[0]["user"]
    _, params, content, rubric, order = _inserted(stored)
    assert content["deck"]["teach"][1]["title"] == "Simpler" and content["deck"]["teach"][0]["title"] == "Idea number 1"
    assert order["deck_from"] == "topic" and order["source_assignment_id"] == ASSIGNMENT_ID and rubric["total_points"] == 3


def test_what_slides_cannot_do_is_said_and_nothing_is_stored(stored, writing):
    writing({})
    out = dg.change_deck(_deck_source(), TEACHER_ID, "play a video", client=_Judge())
    assert out["applied"] is False and "isn't something I can change" in out["note"]
    writing({"teach": [{"keep": 1}]})
    assert "Nothing on the slides changed" in dg.change_deck(_deck_source(), TEACHER_ID, "hmm", client=_Judge())["note"]
    writing({})
    from_sheet = _deck_source(work_order={**SCIENCE, "deck_from": None, "deck_of": "sheet"})
    assert "the sheet's own questions" in dg.change_deck(from_sheet, TEACHER_ID, "make the questions harder", client=_Judge())["note"]
    writing({"teach": [{"from": 1, "title": "", "bullets": []}]}, {"teach": [{"from": 1, "title": "", "bullets": []}]})
    assert "could not make that change cleanly" in dg.change_deck(_deck_source(), TEACHER_ID, "fix slide 3", client=_Judge())["note"]
    assert not [s for s, _ in stored if "INSERT" in s]
    for bad in ({"status": "generating"}, {"output_template_id": "worksheet"},
                {"work_order": {**SCIENCE, "browser_material": {"video": {"url": "u"}}}}):
        with pytest.raises(dg.DeckUnavailable):
            dg.change_deck(_deck_source(**bad), TEACHER_ID, "shorter", client=_Judge())


# ---------------------------------------------------------------------------
# 7. A sheet as slides students fill in
# ---------------------------------------------------------------------------
def test_a_sheet_is_copied_as_student_slides(stored):
    from src.lms_agents.tools import assignment_refiner as refiner
    source = {**_row(_content(4)), "qa_report": {"score": 96}}
    out = refiner.as_student_slides(source, TEACHER_ID)
    assert out["applied"] and out["version"] == 2 and out["slide_count"] == 6       # cover, four questions, done
    _, params, content, rubric, order = _inserted(stored)
    assert order["delivery"] == "student_slides" and order["source_assignment_id"] == ASSIGNMENT_ID
    assert json.dumps(content, sort_keys=True, default=str) == json.dumps(source["content_json"], sort_keys=True, default=str)
    already = {**source, "work_order": {**source["work_order"], "delivery": "student_slides"}}
    assert refiner.as_student_slides(already, TEACHER_ID)["applied"] is False
    for bad in ({"output_template_id": "slide_deck"}, {"status": "generating"}, {"content_json": {"questions": []}}):
        with pytest.raises(refiner.RefineUnavailable):
            refiner.as_student_slides({**source, **bad}, TEACHER_ID)


def test_the_planner_and_create_tell_the_writer_the_same_thing():
    from src.lms_agents.crews import planning_crew
    from src.lms_agents.tools.student_slides import WRITER_NOTE
    assert planning_crew.STUDENT_SLIDES_NOTE is WRITER_NOTE and WRITER_NOTE.startswith("(a Chromebook slides activity:")


# ---------------------------------------------------------------------------
# 8. No standards: "can Create make something without referencing the standards? Google Slides on horses."
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message, left", [
    ("google slides on horses, no standards", "google slides on horses"),
    ("a worksheet on horses without standards please", "a worksheet on horses"),
    ("slides about our pizza party just for fun", "slides about our pizza party"),
    ("horses, not tied to the curriculum", "horses"),
    ("slides on horses that don't need to match any standards", "slides on horses"),
    ("no standards", ""), ("no standards please", ""), ("no standards for this one", ""), ("ok, no standards", ""),
])
def test_no_standards_is_read_and_comes_off_the_message(message, left):
    assert ts.wants_none(message) and ts.without_none(message) == left


@pytest.mark.parametrize("message", ["standards review for 6.LS.4", "a fun quiz about dogs", "no calculators worksheet on decimals",
                                     "curriculum night presentation", "what are the standards of living"])
def test_other_words_do_not_turn_standards_off(message):
    assert ts.wants_none(message) is False


@pytest.fixture
def nothing_looked_up(science, monkeypatch):
    monkeypatch.setattr(orch, "match_codes", lambda *a, **k: pytest.fail("no standard is looked up"))
    return science


def test_horses_made_from_the_topic_and_the_grade_alone(nothing_looked_up):
    science = nothing_looked_up
    science["intent"] = [_intent("horses")]
    out = turn(message="make a presentation on horses, no standards", class_id=CLASS_ID)
    (_, order), = science["enqueued"]
    assert order["topic"] == "horses" and order["no_standards"] is True and order["standards_ids"] == [] and order["standards_note"] is None
    assert order["grade_level"] == "6" and order["subject"] == "General" and order["standards_origin"] == "matched"
    assert out["message"]["text"] == "Requested slides to show the class on horses, 8 slides."
    assert out["context"]["no_standards"] is True
    # it stays with the thread: the next thing is made the same way
    turn(thread_id=out["thread_id"], message="a worksheet on dogs")
    assert science["enqueued"][-1][1]["no_standards"] is True and science["enqueued"][-1][1]["output_template_id"] == "worksheet"


def test_the_choice_on_the_page_does_the_same_and_is_turned_off_again(science):
    out = turn(message="horses", class_id=CLASS_ID, no_standards=True)
    assert science["enqueued"][-1][1]["no_standards"] is True and out["message"]["text"] == "Requested a worksheet on horses, 10 questions."
    assert not out["message"].get("cards")
    again = turn(thread_id=out["thread_id"], action="make", template_id="exit_ticket", no_standards=False)   # turned off, then a button
    assert "no_standards" not in science["enqueued"][-1][1] and science["enqueued"][-1][1]["standards_ids"] == ["68.NS.2"]
    assert science["enqueued"][-1][1]["subject"] == "Science" and again["context"]["no_standards"] is False


def test_google_slides_on_horses_still_asks_which_kind(nothing_looked_up):
    science = nothing_looked_up
    asked = turn(message="make me Google Slides on horses", class_id=CLASS_ID, no_standards=True)
    assert asked["message"]["kind"] == "clarify" and "horses" in asked["message"]["text"]
    turn(thread_id=asked["thread_id"], action="make", template_id="student_slides", no_standards=True)
    order = science["enqueued"][-1][1]
    assert order["delivery"] == "student_slides" and order["no_standards"] is True and order["subject"] == "General"


def test_with_no_class_only_the_grade_is_asked(nothing_looked_up):
    science = nothing_looked_up
    asked = turn(message="make a presentation on horses", no_standards=True)
    assert asked["message"]["text"] == "Happy to help with horses. What grade is this for? (For example: 4th grade.)"
    turn(thread_id=asked["thread_id"], message="5", no_standards=True)
    (_, order), = science["enqueued"]
    assert order["grade_level"] == "5" and order["subject"] == "General" and order["topic"] == "horses"


def test_no_standards_alone_turns_them_off_and_makes_nothing(science):
    first = turn(message="no standards please", class_id=CLASS_ID)
    assert first["message"]["kind"] == "info" and "No standards from here" in first["message"]["text"] and science["enqueued"] == []
    turn(thread_id=first["thread_id"], message="horses")
    assert science["enqueued"][0][1]["no_standards"] is True


def test_a_typed_code_is_a_standard_they_want(science):
    out = turn(message="cells 6.LS.4", class_id=CLASS_ID, no_standards=True)
    assert science["enqueued"][0][1]["standards_ids"] == ["6.LS.4"] and out["context"]["no_standards"] is False


def test_ready_made_sheets_can_still_be_asked_for(science):
    science["cards"] = [{"activity_id": "ws-1", "title": "T"}]
    out = turn(message="show me ready-made sheets on cells", class_id=CLASS_ID, no_standards=True)
    assert out["message"]["kind"] == "find" and len(out["message"]["cards"]) == 1


def test_nothing_fits_is_said_in_three_words(science):
    def _none(cur, topic, ctx, teacher_id, limit=4):
        ctx["codes_note"] = "I found no Ohio 6th grade standard on horses, so the sheet carries no standard code."
        return []
    orch_match = orch.match_codes
    try:
        orch.match_codes = _none
        out = turn(message="horses", class_id=CLASS_ID)
    finally:
        orch.match_codes = orch_match
    assert out["message"]["text"] == "Requested a worksheet on horses, 10 questions. No standard attached."
    assert "found no Ohio" in science["enqueued"][0][1]["standards_note"]           # the writer is still told why
    seventh = "I found no Ohio 6th grade standard on webs, so these are Ohio 7th grade codes."
    assert orch._note_shown(seventh) == seventh


PLAIN = {**SCIENCE, "topic": "horses", "standards_ids": [], "subject": "General", "no_standards": True}


def test_how_many_plain_slides_there_are():
    assert td.plan(plain=True) == {"teach": 7, "questions": 0, "goal": False, "worked": False, "closing": False, "total": 8}
    for n in range(td.PLAIN_FEWEST, td.MOST + 1):
        assert td.plan(n, plain=True)["total"] == n and td.plan(n, 3, plain=True)["teach"] >= 2
    assert td.plan(None, 3, plain=True)["total"] == 11 and td.plan(6, 3, plain=True) == {
        "teach": 2, "questions": 3, "goal": False, "worked": False, "closing": False, "total": 6}
    assert td.asks_for_questions("slides on horses with a quiz at the end") and not td.asks_for_questions("slides on horses")


def test_plain_slides_have_no_goal_practice_or_exit_question():
    counts = td.plan(5, plain=True)
    content, errors = td.build_content(_topic_raw(teach=4, questions=3), PLAIN, counts)
    assert errors == [] and content["questions"] == [] and "scaffolds" not in content
    assert set(content["deck"]) == {"title", "teach", "practice_notes", "meta"} and content["deck"]["meta"]["plain"] is True
    from src.lms_agents.tools.assignment_pptx import deck_outline
    from src.lms_agents.tools.slide_html_builder import deck_slides
    slides = deck_slides(content, PLAIN, teacher=False)
    assert [s["kind"] for s in slides] == ["title", "teach", "teach", "teach", "teach"]
    page = "".join(s["body"] for s in slides)
    assert "Teach 1 of" not in page and "General" not in page and "Grade 6" in page and "Our goal" not in page
    outline = deck_outline(content, PLAIN)
    assert [o["kind"] for o in outline] == [s["kind"] for s in slides] and outline[1]["chip"] == "Animal Body Systems · Grade 6"


def test_plain_slides_are_written_from_the_topic_and_checked(writing, monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew
    monkeypatch.setattr(crew, "search_teacher_plans", lambda *a, **k: pytest.fail("no lesson plans"))
    calls = writing(_topic_raw(teach=7, questions=0))
    content = td.write(PLAIN, client=object())
    user, rules = calls[0]["user"], calls[0]["system"][1]["text"]
    assert user.startswith("SLIDES\n- TOPIC: horses\n- Grade: 6") and "Standards" not in user and "General" not in user and "7 slides" in user
    assert "They are not a lesson" in rules and "Never make up a date" in rules
    model = _Judge(CLEAN)
    _, report = dc.checked(PLAIN, content, None, client=model)
    assert report["checked"] is True and "General" not in model.prompts[0]


def test_plain_slides_are_changed_and_stay_plain(stored, writing):
    content, _ = td.build_content(_topic_raw(teach=4, questions=0), PLAIN, td.plan(5, plain=True))
    writing({"teach": [{"keep": 1}, {"from": 2, "title": "Wild horses", "bullets": ["They live in herds", "A mare leads them"], "notes": "n"},
                       {"keep": 3}, {"keep": 4}]})
    out = dg.change_deck(_deck_source(content, work_order=dict(PLAIN)), TEACHER_ID, "make slide 3 about wild horses", client=_Judge(CLEAN))
    assert out["applied"] and out["summary"].startswith("Changed slide 3.")
    saved = [p.adapted for sql, params in stored if "INSERT" in sql for p in params if isinstance(getattr(p, "adapted", None), dict)]
    kept = next(p for p in saved if "deck" in p and "questions" in p)
    order, rubric = next(p for p in saved if "work_order_id" in p), next(p for p in saved if "answer_key" in p)
    assert "objective" not in kept["deck"] and order["no_standards"] is True and rubric["total_points"] == 0


def test_a_sheet_made_without_standards_is_given_nothing_of_the_class(monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools import class_intelligence, generation_history
    order = {"no_standards": True, "class_id": CLASS_ID, "teacher_id": TEACHER_ID, "has_kb_coverage": True, "subject": "General", "grade_level": "6"}
    monkeypatch.setattr(crew, "search_kb", lambda *a, **k: pytest.fail("no knowledge base"))
    assert crew._fetch_kb_chunks_for_brief(order, {"standards": []}) is None
    assert crew._fetch_class_intel_prompt(order) is None and crew._fetch_textbook_grounding(order, {"standards": []}) is None
    # and it says nothing about what the class is learning, while still never repeating itself
    learned, kept = [], []
    monkeypatch.setattr(class_intelligence, "auto_extract_from_assignment", lambda *a: learned.append(a))
    monkeypatch.setattr(class_intelligence, "auto_advance_position", lambda *a: None)
    monkeypatch.setattr(generation_history, "store_generation", lambda **k: kept.append(k))
    crew.record_made(order, "row", [], {"questions": []})
    assert learned == [] and len(kept) == 1
    crew.record_made({**order, "no_standards": False}, "row", [], {"questions": []})
    assert len(learned) == 1


def test_general_is_never_printed():
    from src.lms_agents.tools.sheet_looks import meta_from
    from src.lms_agents.tools.slide_html_builder import shown_subject
    assert meta_from({"grade_level": "6", "subject": "General", "topic": "horses"}) == {"grade": "6", "subject": None, "topic": "horses"}
    assert meta_from({"grade_level": "6", "subject": "Science"})["subject"] == "Science"
    assert shown_subject("General") == "" and shown_subject("Science") == "Science" and shown_subject(None) == ""


def test_slides_made_again_stay_without_standards():
    from src.lms_agents.routers.assignments import build_revision_work_order
    again = build_revision_work_order({"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "output_template_id": "slide_deck",
                                       "class_subject": "Science", "class_grade": "6",
                                       "work_order": {"deck_from": "topic", "no_standards": True, "topic": "horses"}}, "regenerate")
    assert again["no_standards"] is True and again["subject"] == "General" and again["grade_level"] == "6"
