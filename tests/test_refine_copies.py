"""Phase 182: a warm-up or an exit ticket one to a page, when the teacher asks.

Brian, under a 5th grade warm-up that printed two copies to a page with a cut line between, typed "do not split the
warm up on one sheet." and the refine answered that this kind of sheet keeps its print and spacing: a half-page
ticket had no page setting at all. Now `layout.copies` "one" prints it one to a page, with the room the page has left
under each question; the words are read by code and the change needs no model call. Bigger print and room to work
also reach a ticket, printed one to a page.

No model, no database, no network.

Run: docker compose exec api pytest tests/test_refine_copies.py -v
"""
from __future__ import annotations

import copy
import json

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import sheet_codes, template_renderer
from src.lms_agents.tools.create_orchestrator import asks_for_copies
from tests.test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
    TEACHER_ID, ScriptedClaude, _inserted, _row, stored,
)

BRIANS_REQUEST = "do not split the warm up on one sheet."
GRADE_5 = {"grade_level": "5", "subject": "Mathematics", "topic": "subtracting fractions with unlike denominators"}
GRADE_1 = {"grade_level": "1", "subject": "Mathematics", "topic": "adding within 10"}


def _warm_up():
    """The warm-up on Brian's screen: four questions, one with fraction bars."""
    bars = {"type": "fraction_bar", "bars": [{"numerator": 7, "denominator": 8, "label": "7/8"},
                                             {"numerator": 1, "denominator": 4, "label": "1/4"}]}
    questions = [
        ("Find 5/6 − 1/3.", "1/2", None),
        ("Find 7/8 − 1/4. Use the bars to help.", "5/8", bars),
        ("Find 5/6 − 3/8.", "11/24", None),
        ("A ribbon is 7/10 meter long. Priya cuts off 1/4 meter; how much remains?", "9/20 meter", None),
    ]
    out = []
    for n, (text, answer, visual) in enumerate(questions, start=1):
        q = {"question_number": n, "question_text": text, "answer": answer, "difficulty": "medium",
             "standard_code": "5.NF.A.1", "explanation": "Use a common denominator."}
        if visual:
            q["visual"] = visual
        out.append(q)
    return {"title": "Unlike Fraction Subtraction Warm-Up", "instructions": "Show your work.",
            "questions": out, "scaffolds": {}}


def _ticket_row(content, template="warm_up", **over):
    row = _row(content, output_template_id=template, standards_ids=["5.NF.A.1"], pack_id="g35_math", **over)
    row["work_order"].update({**GRADE_5, "output_template_id": template, "question_count": len(content["questions"])})
    return row


def _render(content, template="warm_up", key=False, work_order=GRADE_5):
    return crew.render_python_view(template, content, {"answer_key": []}, "retro_earth", answer_key=key,
                                   work_order=work_order)


def _no_model(*_a, **_k):
    raise AssertionError("asking for one to a page needs no model call")


# ---------------------------------------------------------------------------
# 1. What a message asks of the copies, read by code
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message", [
    BRIANS_REQUEST,
    "Do not split the warm-up",
    "don't split it",
    "one per page",
    "1 per page please",
    "print one warm up per page",
    "only one on each sheet",
    "one copy to a page",
    "I don't want two on a page",
    "not two per sheet",
    "no cut line",
    "put it on its own page",
    "give each student a full page",
    "make it a whole sheet",
])
def test_one_to_a_page_is_read_by_code(message):
    assert refiner.detect_copies(message) == "one"
    assert asks_for_copies(message)


@pytest.mark.parametrize("message", ["two per page", "put two on a page again", "split it again", "back to two"])
def test_two_to_a_page_again(message):
    assert refiner.detect_copies(message) == "two"


@pytest.mark.parametrize("message", [
    "make it easier",
    "do not split question 3 into two parts",
    "don't split the fractions",
    "make the grid a full page",
    "make the drawing take up the whole page",
    "add one more question",
    "make question 1 easier",
    "add 2 more questions",
])
def test_other_requests_are_not_about_copies(message):
    assert refiner.detect_copies(message) is None
    assert not asks_for_copies(message)


def test_only_a_request_about_copies_skips_the_model():
    assert refiner.only_copies(BRIANS_REQUEST)
    assert refiner.only_copies("Please print one warm-up per page for my students, thanks")
    assert not refiner.only_copies("one per page and make question 2 easier")
    assert not refiner.only_copies("make it easier")


def test_a_number_about_copies_is_not_a_count_or_a_question():
    intent = refiner.parse_intent("make it 1 per page", "warm_up", 4)
    assert intent.copies == "one" and intent.question_count is None and intent.named_questions == []
    intent = refiner.parse_intent("put 1 on each page", "exit_ticket", 4)
    assert intent.copies == "one" and intent.named_questions == []
    # naming the kind of sheet in the request does not turn an exit ticket into a warm-up
    assert refiner.parse_intent("make it one warm-up per page", "exit_ticket", 4).target_template is None
    assert refiner.parse_intent("turn it into a warm-up, one per page", "exit_ticket", 4).target_template == "warm_up"


# ---------------------------------------------------------------------------
# 2. The page
# ---------------------------------------------------------------------------
def test_a_warm_up_prints_two_to_a_page_until_asked():
    two = _render(_warm_up())
    assert two.count('class="half-page ticket"') == 2 and 'class="cut-line sheet-cut"' in two
    assert 'style="--ticket-room' not in two


def test_one_to_a_page_fills_the_page_with_room_to_work():
    content = {**_warm_up(), "layout": {"copies": "one"}}
    html = _render(content)
    assert html.count('class="half-page ticket"') == 1 and 'class="cut-line sheet-cut"' not in html
    assert '<div class="instructions">Show your work.</div>' in html          # one copy prints its directions
    room = template_renderer.ticket_page_room(content, "warm_up")
    assert 0.3 <= room <= template_renderer.ONCE_ROOM_MAX_IN
    assert f'<div class="once" style="--ticket-room: {room:g}in">' in html
    assert ".sheet .ticket .once .question > .answer-line { height: calc(22px + var(--ticket-room, 0in)); }" in html
    # the key is one ticket as before, with no room to write
    key = _render(content, key=True)
    assert key.count('class="half-page ticket"') == 1 and 'style="--ticket-room' not in key
    # the scan stamp finds the one ticket and leaves it as it is
    assert sheet_codes.one_ticket(html) == html


def test_the_room_is_worked_out_from_the_words():
    base = _warm_up()
    room = template_renderer.ticket_page_room({**base, "layout": {"copies": "one"}}, "warm_up")
    bigger = template_renderer.ticket_page_room({**base, "layout": {"copies": "one", "text_size": "large"}}, "warm_up")
    six = {**base, "questions": base["questions"] + copy.deepcopy(base["questions"][:2])}
    fuller = template_renderer.ticket_page_room({**six, "layout": {"copies": "one"}}, "warm_up")
    assert 0 < bigger < room and 0 < fuller < room
    # a teacher's own room to work, or a reading of unknown length, leaves the answer lines as they are
    assert template_renderer.ticket_page_room({**base, "layout": {"copies": "one", "work_space": "medium"}}, "warm_up") == 0
    reading = {**base, "passage": {"title": "Ribbons", "text": "One.\n\nTwo."}, "layout": {"copies": "one"}}
    assert template_renderer.ticket_page_room(reading, "warm_up") == 0
    assert template_renderer.ticket_page_room({**base, "layout": {"copies": "one"}}, "worksheet") == 0
    assert template_renderer.ticket_page_room(base, "warm_up") == 0          # two to a page: nothing to fill


def test_bigger_print_or_room_on_a_ticket_prints_it_one_to_a_page():
    html = _render({**_warm_up(), "layout": {"work_space": "medium"}}, template="exit_ticket")
    assert html.count('class="half-page ticket"') == 1 and 'id="page-layout"' in html
    assert ".sheet .question > .answer-line { height: 1.1in !important; }" in html and 'style="--ticket-room' not in html
    big = _render({**_warm_up(), "layout": {"text_size": "large"}})
    assert big.count('class="half-page ticket"') == 1 and "zoom: 1.2;" in big and 'style="--ticket-room' in big
    # one copy alone adds no stylesheet: the room is the ticket's own
    assert 'id="page-layout"' not in _render({**_warm_up(), "layout": {"copies": "one"}})


def test_a_k2_ticket_already_prints_one_to_a_page_and_keeps_its_page():
    plain = _render(_warm_up(), work_order=GRADE_1)
    assert plain.count('class="half-page ticket"') == 1 and 'style="--ticket-room' not in plain
    # its large boxes fill the page already: printed with more room, it spilled onto a second page
    once = _render({**_warm_up(), "layout": {"copies": "one"}}, work_order=GRADE_1)
    assert once == plain
    assert template_renderer.ticket_page_room({**_warm_up(), "layout": {"copies": "one"}}, "warm_up", "cut_paper") == 0


def test_a_k2_warm_up_says_it_already_prints_one_to_a_page(stored, monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    source = _ticket_row(_warm_up())
    source["work_order"].update(GRADE_1)

    out = refiner.refine_assignment(source, TEACHER_ID, BRIANS_REQUEST, client=object())
    assert out["applied"] is False and out["note"] == "It already prints one to a page."
    out = refiner.refine_assignment(source, TEACHER_ID, "two per page", client=object())
    assert out["applied"] is False and "kindergarten to 2nd grade print one to a page" in out["note"]
    assert not [s for s, _ in stored if "INSERT INTO assignments" in s]


# ---------------------------------------------------------------------------
# 3. The refine: no model, a new version, the rest copied through
# ---------------------------------------------------------------------------
def test_brians_request_makes_a_new_version_with_no_model_call(stored, monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    content = _warm_up()
    source = _ticket_row(content)

    out = refiner.refine_assignment(source, TEACHER_ID, BRIANS_REQUEST, client=object())

    assert out["applied"] is True and out["version"] == 2 and out["model"] is None
    assert out["summary"] == "It now prints one copy to a page, with room to work under each question."
    assert out["changed_questions"] == [] and out["intent"]["copies"] == "one"
    assert out["student_html"].count('class="half-page ticket"') == 1
    _, _, saved, rubric, work_order = _inserted(stored)
    assert saved["layout"] == {"copies": "one"}
    assert {k: v for k, v in saved.items() if k != "layout"} == content
    assert rubric == source["answer_key"]
    assert work_order["source_assignment_id"] == source["assignment_id"] and work_order["output_template_id"] == "warm_up"
    assert work_order["refine_message"] == BRIANS_REQUEST


def test_a_key_fix_travels_with_the_new_version(monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    saved = {}

    def save(order, content, rubric, qa, views, **kwargs):
        saved.update(order=order, content=content, rubric=rubric, qa=qa, views=views, **kwargs)
        return "new-version"

    monkeypatch.setattr(refiner.crew, "_store_assignment", save)
    source = _ticket_row(_warm_up(), key_corrections={"3": "eleven twenty-fourths"})

    out = refiner.refine_assignment(source, TEACHER_ID, "one per page", client=object())

    assert out["applied"] is True and out["assignment_id"] == "new-version"
    assert saved["key_corrections"] == {"3": "eleven twenty-fourths"} and saved["generated"] is False
    assert saved["qa"] == source["qa_report"] and saved["rubric"] == source["answer_key"]
    assert "eleven twenty-fourths" in saved["views"]["answer_key_html"]


def test_asking_again_stores_nothing(stored, monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    source = _ticket_row({**_warm_up(), "layout": {"copies": "one"}})

    out = refiner.refine_assignment(source, TEACHER_ID, "one per page", client=object())

    assert out["applied"] is False and out["note"] == "It already prints one to a page."
    assert not [s for s, _ in stored if "INSERT INTO assignments" in s]


def test_two_to_a_page_again(stored, monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    source = _ticket_row({**_warm_up(), "layout": {"copies": "one"}}, version=2)

    out = refiner.refine_assignment(source, TEACHER_ID, "put two on a page again", client=object())

    assert out["applied"] is True and out["version"] == 3
    assert out["summary"] == "It now prints two copies to a page again where they fit."
    assert "layout" not in _inserted(stored)[2]
    assert out["student_html"].count('class="half-page ticket"') == 2


def test_a_worksheet_already_prints_one_to_a_page(stored, monkeypatch):
    monkeypatch.setattr(refiner, "_call_claude", _no_model)
    source = _ticket_row(_warm_up(), template="worksheet")

    out = refiner.refine_assignment(source, TEACHER_ID, "one per page", client=object())

    assert out["applied"] is False and "already prints one to a page" in out["note"]
    assert not [s for s, _ in stored if "INSERT INTO assignments" in s]


def test_a_request_with_more_in_it_goes_to_the_model_and_code_keeps_the_copies(stored, monkeypatch):
    content = _warm_up()
    edited = copy.deepcopy(content)
    edited["questions"][1]["question_text"] = "Find 3/4 − 1/2. Use the bars to help."
    edited["questions"][1]["answer"] = "1/4"
    edited["questions"][1]["visual"]["bars"] = [{"numerator": 3, "denominator": 4, "label": "3/4"},
                                                {"numerator": 1, "denominator": 2, "label": "1/2"}]
    fake = ScriptedClaude([edited])           # the model wrote no layout: the copies come from the words
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_ticket_row(content), TEACHER_ID,
                                    "one per page and make question 2 easier", client=object())

    assert out["applied"] is True and out["changed_questions"] == [2] and len(fake.edit_calls()) == 1
    assert out["summary"] == ("Changed question 2; it now prints one copy to a page, with room to work under each "
                              "question.")
    assert _inserted(stored)[2]["layout"] == {"copies": "one"}
    # the model was told about the field
    prompt = json.dumps(fake.edit_calls()[0]["system"])
    assert 'copies`: \\"one\\" prints one to a page' in prompt


def test_the_model_may_set_bigger_print_on_a_ticket(stored, monkeypatch):
    content = _warm_up()
    fake = ScriptedClaude([{**copy.deepcopy(content), "layout": {"text_size": "large"}}])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_ticket_row(content, template="exit_ticket"), TEACHER_ID,
                                    "make the print bigger", client=object())

    assert out["applied"] is True
    assert out["summary"] == ("The page now has bigger print; it now prints one copy to a page, with room to work "
                              "under each question.")
    assert _inserted(stored)[2]["layout"] == {"text_size": "large"}
