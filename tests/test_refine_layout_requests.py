"""Phase 161: a change that is asked for is made, or the teacher is told it was not.

Brian asked a coordinate-plane sheet to "use the full width of the sheet. make the grid and grid boxes bigger
students should see all 4 quadrants with the origin centered". The reply said "Done. Changed question 4" and the
sheet looked the same: "4 quadrants" was read as question 4, so the change was held to that question, and a grid had
one size, so "bigger" had nowhere to go.

Covered here: which numbers name questions; a size for every drawing; square boxes on a grid; how a bigger drawing
sits on a printed worksheet; print size and room to work; a change that changed nothing.

No model, no database, no network.

Run: docker compose exec api pytest tests/test_refine_layout_requests.py -v
"""
from __future__ import annotations

import copy
import hashlib
import re

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import template_renderer, visual_renderer
from src.lms_agents.tools.slide_html_builder import _fit_svg
from tests.test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
    ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _all_ok, _inserted, _row, stored,
)

BRIANS_REQUEST = ("use the full width of the sheet. make the gride and gride boxes bigger students should see "
                  "all 4 quadrants with the orgin centered")
GRADE_6 = {"grade_level": "6", "subject": "Mathematics"}
GRADE_4 = {"grade_level": "4", "subject": "Mathematics"}


def _grid(a, b, **over):
    return {"type": "coordinate_grid", "x_min": -1, "x_max": 6, "y_min": -1, "y_max": 6,
            "points": [{"x": a[0], "y": a[1], "label": "P"}, {"x": b[0], "y": b[1], "label": "Q"}],
            "lines": [{"from": list(a), "to": list(b)}], **over}


def _grid_sheet(n=6):
    pairs = [((1, 3), (4, 3)), ((2, 1), (2, 5)), ((0, 2), (5, 2)), ((3, 0), (3, 4)), ((1, 1), (1, 6)), ((2, 4), (6, 4))]
    questions = []
    for i, (a, b) in enumerate(pairs[:n], start=1):
        questions.append({
            "question_number": i, "question_text": "Find the distance from P to Q in units.",
            "answer": f"{abs(a[0] - b[0]) + abs(a[1] - b[1])} units", "difficulty": "medium",
            "standard_code": "6.NS.8", "explanation": "Count the boxes between the points.", "visual": _grid(a, b),
        })
    # every stem is the same sentence, so the drawing is what tells two questions apart, as on the real sheet
    return {"title": "Finding Horizontal and Vertical Distance", "instructions": "Count the units.",
            "questions": questions, "scaffolds": {"worked_example": {"problem": "P(1, 2) to Q(4, 2)", "steps": ["Count"], "answer": "3 units"}}}


def _line_sheet(n=8):
    return {"title": "Number Line Sums", "instructions": "Use the number line.", "scaffolds": {}, "questions": [
        {"question_number": i, "question_text": f"What number is marked? Add {i + 1} to it.", "answer": str(2 * i + 1),
         "difficulty": "easy", "standard_code": "2.NBT.B.5",
         "visual": {"type": "number_line", "min": 0, "max": 10, "interval": 1, "highlights": [i]}}
        for i in range(1, n + 1)]}


def _grid_row(content, template="worksheet"):
    row = _row(content, standards_ids=["6.NS.8"], pack_id="g68_math", output_template_id=template)
    row["work_order"].update({"topic": "distance on the coordinate plane", "grade_level": "6", "output_template_id": template})
    for item in row["answer_key"]["answer_key"]:
        item["acceptable_alternatives"] = [str(item["correct_answer"]).split()[0]]
    return row


def _bigger(content, size="full", lo=-6, hi=6):
    out = copy.deepcopy(content)
    for q in out["questions"]:
        q["visual"].update({"size": size, "x_min": lo, "x_max": hi, "y_min": lo, "y_max": hi})
    return out


def _sheet(content, work_order=GRADE_6, template="worksheet", key=False):
    return crew.render_python_view(template, content, {"answer_key": []}, "retro_earth", answer_key=key, work_order=work_order)


# ---------------------------------------------------------------------------
# 1. A number is a question only when the words say so
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message", [
    BRIANS_REQUEST,
    "make the grid go from -5 to 5",
    "use numbers up to 10",
    "make the grid 10 by 10",
    "round to 2 decimal places",
    "use numbers between 1 and 6",
    "use numbers 1 to 5",
    "use a 4-quadrant grid",
    "the answer is 12, not 10",
    "start at 10:30",
    "align to 6.NS.8",
    "make it 8 questions for grade 4",
    "add 3 more questions",
])
def test_an_amount_is_not_a_question(message):
    assert refiner.parse_intent(message, "worksheet", 10).named_questions == []


@pytest.mark.parametrize("message, named", [
    ("make 3 easier", [3]),
    ("make 2 and 5 easier", [2, 5]),
    ("make 1, 2 and 3 easier", [1, 2, 3]),
    ("make 3-5 harder", [3, 4, 5]),
    ("fix 1 and 3", [1, 3]),
    ("4 is wrong", [4]),
    ("turn 6 into a word problem", [6]),
    ("change 4 to multiple choice", [4]),
    ("remove question 3", [3]),
    ("reword questions 3-5 and #1", [1, 3, 4, 5]),
    ("questions 2, 5, and 7 need visuals", [2, 5, 7]),
    ("number 7 needs a picture", [7]),
    ("make numbers 3 and 4 easier", [3, 4]),
    ("Q2 and Q9 are too hard", [2, 9]),
    ("make #2 shorter", [2]),
    ("the answer to 5 is 12, not 10", [5]),
    ("question 3 should use 4 digit numbers", [3]),
    ("change the 4 to a 5 in question 2", [2]),
    ("make the first 3 easier", [1, 2, 3]),
    ("make the last 2 questions harder", [9, 10]),
    ("make the grid on 3 bigger", [3]),
])
def test_a_question_named_in_words_is_still_read(message, named):
    assert refiner.parse_intent(message, "worksheet", 10).named_questions == named


def test_the_first_three_questions_is_not_a_count():
    it = refiner.parse_intent("make the first 3 questions easier", "worksheet", 10)
    assert it.question_count is None and it.named_questions == [1, 2, 3]
    assert refiner.parse_intent("make it 3 questions", "worksheet", 10).question_count == 3


def test_a_request_about_every_grid_is_a_whole_sheet_change():
    it = refiner.parse_intent(BRIANS_REQUEST, "worksheet", 10)
    assert it.scope_all and refiner.choose_model(it, _grid_sheet()) == refiner.ESCALATION_MODEL


# ---------------------------------------------------------------------------
# 2. A grid: the same drawing as before when its ranges match, square boxes always, bigger when asked
# ---------------------------------------------------------------------------
def test_a_square_grid_with_no_size_draws_exactly_as_it_did():
    grid = {"type": "coordinate_plane", "x_min": -5, "x_max": 5, "y_min": -5, "y_max": 5, "points": [[2, 3], [-4, -1]]}
    # md5 of the drawing as origin/main drew it before `size` existed
    assert hashlib.md5(visual_renderer.render_visual(grid).encode()).hexdigest() == "1edada50982266200d3a39ce6e474e5c"
    # a size nobody defined is the usual size
    assert visual_renderer.render_visual({**grid, "size": "medium"}) == visual_renderer.render_visual(grid)


def test_a_grid_of_many_boxes_grows_so_a_box_can_be_counted():
    def side(lo, hi, **more):
        return visual_renderer.natural_size({"type": "coordinate_grid", "x_min": lo, "x_max": hi, "y_min": lo, "y_max": hi, **more})

    # up to fourteen boxes across the usual 280 px holds a box of 17 px or more
    assert side(-5, 5) == side(-7, 7) == (280, 280)
    # more boxes: the grid grows to keep them 17 px, and stops at the size that still prints two to a page
    assert side(-8, 8) == (308, 308) and side(-10, 10) == (376, 376) and side(-12, 12) == (380, 380)
    assert visual_renderer.natural_size({"type": "coordinate_grid"}) == (376, 376)      # -10 to 10 when nothing is said
    # "large" is always a real step up from that, and "full" is the column
    assert side(-10, 10, size="large") == (510, 510) and side(-10, 10, size="full") == (640, 640)


def test_boxes_are_square_whatever_the_ranges():
    # six across and five up used to fill a 280 px square, with boxes taller than wide
    usual = {"type": "coordinate_grid", "x_min": -1, "x_max": 5, "y_min": -1, "y_max": 4}
    assert visual_renderer.natural_size(usual) == (280, 239)
    assert visual_renderer.natural_size({**usual, "x_max": 3, "y_max": 8}) == (144, 280)
    assert visual_renderer.natural_size({**usual, "size": "full", "x_min": -5, "y_min": -4}) == (640, 519)
    assert visual_renderer.natural_size({**usual, "size": "large", "x_min": -2, "x_max": 4, "y_min": -6, "y_max": 6}) == (208, 380)


def test_a_bigger_grid_is_bigger_and_never_wider_than_its_box():
    grid = _grid((1, 3), (4, 3), x_min=-6, x_max=6, y_min=-6, y_max=6)
    assert visual_renderer.natural_width(grid) == 280
    assert visual_renderer.natural_width({**grid, "size": "large"}) == 380
    assert visual_renderer.natural_width({**grid, "size": "full"}) == 640
    assert visual_renderer.drawing_size({"size": "Full Width"}) == "full" and visual_renderer.drawing_size({"size": "bigger"}) == "large"
    full = visual_renderer.render_visual({**grid, "size": "full"})
    assert 'width="640" height="640" style="max-width:100%;height:auto"' in full
    # twelve boxes across 604 px: each is 50.3 px against 20.3 in the usual drawing, and grid lines stay hairlines
    assert full.count('stroke-width="1"/>') == 26 and 'x1="18.0"' in full and 'x1="68.3"' in full
    # a slide fits the drawing to its own column, so the inline size and style are stripped there
    fitted = _fit_svg(full)
    assert 'width="100%" height="100%"' in fitted and "max-width" not in fitted


def test_off_grid_names_what_the_range_would_cut_off():
    grid = _grid((1, 3), (7, 3))
    assert visual_renderer.off_grid(grid) == ["(7, 3)"]
    assert visual_renderer.off_grid({**grid, "x_max": 7}) == []
    assert visual_renderer.off_grid({"type": "number_line", "min": 0, "max": 5}) == []
    assert visual_renderer.off_grid({"type": "coordinate_grid", "x_min": 3, "x_max": 3, "points": [[9, 9]]}) == []
    assert visual_renderer.off_grid(None) == []


# ---------------------------------------------------------------------------
# 3. Every other drawing takes a size too
# ---------------------------------------------------------------------------
def test_any_drawing_can_be_made_bigger():
    line = {"type": "number_line", "min": 0, "max": 10, "interval": 1}
    frame = {"type": "ten_frame", "value": 5}
    assert visual_renderer.natural_size(line) == (460, 70)
    # a wide drawing stops at the column: large and full are nearly the same for it
    assert visual_renderer.natural_size({**line, "size": "large"}) == (624, 95)
    assert visual_renderer.natural_size({**line, "size": "full"}) == (640, 97)
    # a small one grows by the same steps as the grid: about a third, and a little over twice
    assert visual_renderer.natural_size(frame) == (192, 84)
    assert visual_renderer.natural_size({**frame, "size": "large"}) == (261, 114)
    assert visual_renderer.natural_size({**frame, "size": "full"}) == (439, 192)
    big = visual_renderer.render_visual({**frame, "size": "full"})
    # the same drawing, scaled through its viewBox, and never wider than the box it sits in
    assert 'width="439" height="192" viewBox="0 0 192 84"' in big and 'style="max-width:100%;height:auto"' in big
    assert big.replace('width="439" height="192"', 'width="192" height="84"').replace(' style="max-width:100%;height:auto"', "") \
        == visual_renderer.render_visual(frame)
    assert "max-width" not in _fit_svg(big)
    # no size, or a word that is not one, is the drawing as it always was
    assert visual_renderer.render_visual({**frame, "size": "medium"}) == visual_renderer.render_visual(frame)


def test_picture_cards_grow_on_a_sheet_only():
    cards = {"type": "picture_choice", "options": ["cat", "dog", "sun"]}
    big = visual_renderer.render_visual({**cards, "size": "large"})
    assert '<div class="vis-zoom" style="--vis-zoom:1.36"><div class="pc-row' in big
    assert visual_renderer.natural_width(cards) == 332 and round(visual_renderer.natural_width({**cards, "size": "large"})) == 452
    # only a sheet turns the variable into a zoom: a slide enlarges picture cards its own way
    assert ".sheet .vis-zoom { zoom: var(--vis-zoom, 1); }" in visual_renderer.get_visual_css()
    assert "vis-zoom" not in visual_renderer.render_visual(cards)


@pytest.mark.parametrize("visual, grows", [
    ({"type": "number_line", "min": 0, "max": 10}, True),
    ({"type": "clock", "time": "3:30"}, True),
    ({"type": "polygon", "sides": 6}, True),
    ({"type": "picture_choice", "options": ["cat", "dog"]}, True),
    ({"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus"]}, True),
    ({"type": "coordinate_grid"}, True),
    ({"type": "data_table", "headers": ["a"], "rows": [[1]]}, False),
    ({"type": "function_table", "rows": [{"x": 1, "y": 2}]}, False),
    ({"type": "cycle_diagram", "steps": ["egg", "larva", "adult"]}, False),
    ({"type": "labeled_diagram", "subject": "my own map", "labels": ["river"]}, False),   # a word-bank task, no drawing
    ({"type": "nothing_like_this"}, False),
])
def test_can_resize_says_which_drawings_a_size_changes(visual, grows):
    assert visual_renderer.can_resize(visual) is grows


def test_layout_keys_are_what_never_changes_an_answer():
    assert visual_renderer.layout_keys({"type": "coordinate_grid"}) == {"size", "x_min", "x_max", "y_min", "y_max"}
    assert visual_renderer.layout_keys({"type": "number_line"}) == {"size"}


# ---------------------------------------------------------------------------
# 4. How a bigger drawing sits on a printed worksheet
# ---------------------------------------------------------------------------
def test_a_full_width_grid_prints_one_to_a_row():
    content = _bigger(_grid_sheet())
    content.pop("scaffolds")
    assert not template_renderer.two_column(content["questions"])
    assert _sheet(content).count('width="640" height="640"') == len(content["questions"])


def test_the_first_question_under_a_box_fits_page_one_in_print_only():
    # with a worked example on page one a full-size grid has no room under it: the question would start on page
    # two and page one would be a header and a box. In print the first drawing is held to the height that is left.
    content = _bigger(_grid_sheet())
    html = _sheet(content)
    # on screen every grid is the size asked for, the first one too
    assert html.count('width="640" height="640"') == 6
    assert html.count('<div class="question first-fit">') == 1 and html.count('<div class="question">') == 5
    assert html.index('class="question first-fit"') < html.index('<div class="question">')
    rule = re.search(r'<style id="first-fit">@media print \{ \.sheet \.question\.first-fit > \.question-visual > svg '
                     r'\{ max-height: (\d+)px; width: auto; \} \}</style>', html)
    assert rule and 300 <= int(rule.group(1)) < 640
    # nothing before the questions but the directions: the question fits as it is, and nothing is added
    alone = _bigger(_grid_sheet())
    alone.pop("scaffolds")
    assert "first-fit" not in _sheet(alone)
    # a large grid has room under a short box, and a sheet with no sizes is as it was
    assert "first-fit" not in _sheet(_bigger(_grid_sheet(), size="large")) and "first-fit" not in _sheet(_grid_sheet())


def test_first_drawing_cap_is_worked_out_from_the_words():
    cap = template_renderer.first_drawing_cap
    grid = {"type": "coordinate_grid", "x_min": -6, "x_max": 6, "y_min": -6, "y_max": 6, "size": "full"}
    box = '<div class="scaffold"><div class="scaffold-title">Worked Example</div><div>Find it.</div><ol><li>Count.</li></ol></div>'
    directions = '<div class="instructions">Count the units.</div>'
    # 970 px of page, less the header (170), one line of directions (21 + 18), a box of three lines (63 + 120),
    # the question's own stem and answer line (96) and a little air (12)
    assert cap(grid, directions, [box]) == 970 - 170 - 39 - 183 - 96 - 12 == 470
    # each box is counted once, whatever its class list; two of them leave under 300 px, so the question goes whole
    # to page two
    assert cap(grid, directions, [box + box.replace("scaffold\">", "scaffold cer\">")]) is None
    assert cap({**grid, "y_min": -3, "y_max": 3}, directions, [box]) is None      # full width but 338 px tall: it fits
    assert cap(grid, directions, ["", "  "]) is None                              # nothing before the questions
    assert cap({**grid, "size": "large"}, directions, [box]) is None             # 380 px fits in 470
    assert cap({k: v for k, v in grid.items() if k != "size"}, directions, [box]) is None
    assert cap({"type": "data_table", "headers": ["a"], "rows": [[1]], "size": "full"}, directions, [box]) is None
    # bigger print and room to work take room; a long box leaves too little, and the question goes to page two whole
    assert cap(grid, directions, [box], {"text_size": "large", "work_space": "medium"}) < 480
    long_box = box.replace("<li>Count.</li>", "<li>" + "word " * 60 + "</li>" * 1 + "".join(f"<li>Step {i} of the long way.</li>" for i in range(12)))
    assert cap(grid, directions, [long_box]) is None


def test_a_bigger_drawing_takes_its_own_row_and_the_rest_stay_two_across():
    content = _line_sheet()
    usual = _sheet(content, GRADE_4)
    assert template_renderer.two_column(content["questions"]) and usual.count('<div class="q-row">') == 4
    content["questions"][2]["visual"]["size"] = "full"
    # the sheet is still two across: a size never flips that
    assert template_renderer.two_column(content["questions"]) and template_renderer.own_row(content["questions"][2])
    html = _sheet(content, GRADE_4)
    rows = re.findall(r'<div class="q-row">', html)
    assert len(rows) == 4                               # 1-2, then 3 alone outside a row, 4-5, 6-7, 8
    assert html.count('width="640" height="97"') == 1
    before_big = html[:html.index('width="640" height="97"')]
    assert before_big.count('<div class="q-row">') == 1 and before_big.rstrip().count("</div>") > 0
    # a drawing made bigger but still narrower than a cell stays in its pair
    small = _line_sheet()
    small["questions"][0]["visual"] = {"type": "ten_frame", "value": 5, "size": "large"}
    assert not template_renderer.own_row(small["questions"][0])


def test_a_sheet_with_no_sizes_renders_as_it_did():
    # rows are built pair by pair now: the same markup as slicing the list in twos
    content = _line_sheet(7)
    html = _sheet(content, GRADE_4)
    assert html.count('<div class="q-row">') == 4 and 'id="page-layout"' not in html and "vis-zoom\"" not in html


# ---------------------------------------------------------------------------
# 5. Bigger print and room to work
# ---------------------------------------------------------------------------
def test_page_layout_keeps_only_what_a_page_can_do():
    assert template_renderer.page_layout({"layout": {"text_size": "Large", "work_space": "more", "font": "Comic Sans"}}) \
        == {"text_size": "large", "work_space": "medium"}
    assert template_renderer.page_layout({"layout": {"text_size": "normal", "work_space": "large"}}) == {"work_space": "large"}
    assert template_renderer.page_layout({"layout": {"text_size": "extra-large"}}) == {"text_size": "extra_large"}
    assert template_renderer.page_layout({"layout": "big"}) == {} and template_renderer.page_layout({}) == {}
    # a packet's boxes and task cards have no room to give
    for fixed in ("homework_packet", "task_cards", "study_guide"):
        assert template_renderer.page_layout({"layout": {"text_size": "large", "copies": "one"}}, fixed) == {}
    # a warm-up or an exit ticket takes them, printed one to a page (Phase 182); only a ticket has copies
    for ticket in ("exit_ticket", "warm_up"):
        assert template_renderer.page_layout({"layout": {"text_size": "large", "copies": "one"}}, ticket) \
            == {"text_size": "large", "copies": "one"}
    assert template_renderer.page_layout({"layout": {"copies": "one"}}) == {}


def test_bigger_print_and_work_space_are_a_stylesheet_added_last():
    content = _grid_sheet()
    plain = _sheet(content)
    assert 'id="page-layout"' not in plain
    html = _sheet({**content, "layout": {"text_size": "large", "work_space": "medium"}})
    style = html[html.index('<style id="page-layout">'):html.index("</head>")]
    assert ".sheet .question > div:first-child" in style and "zoom: 1.2;" in style
    assert ".sheet .question > .answer-line { height: 1.1in !important; }" in style
    # nothing else about the page changes: the same document with one stylesheet more
    assert html.replace("\n" + style, "") == plain
    # it is the last thing in <head>, after the look's own rules, and the ink saver still goes after it
    assert html.index('id="page-layout"') > html.index("look-workbook")
    extra = _sheet({**content, "layout": {"text_size": "extra_large", "work_space": "large"}})
    assert "zoom: 1.45;" in extra and "height: 2.4in !important" in extra
    inked = crew.render_python_view("worksheet", {**content, "layout": {"work_space": "large"}}, {"answer_key": []},
                                    "ink_saver", answer_key=False, work_order=GRADE_6)
    assert inked.index('id="page-layout"') < inked.index('id="ink-saver"')
    # a quiz takes it, a packet does not
    quiz = _sheet({**content, "layout": {"work_space": "medium"}}, template="quiz_test")
    assert ".sheet .question > .answer-lines-multi { padding-top: 1.1in; }" in quiz
    assert 'id="page-layout"' not in _sheet({**content, "layout": {"work_space": "medium"}}, template="homework_packet")


# ---------------------------------------------------------------------------
# 6. The request Brian sent changes every grid, with no key check to trip on
# ---------------------------------------------------------------------------
def test_bigger_grids_on_every_question_are_stored_without_a_key_check(stored, monkeypatch):
    content = _grid_sheet()
    fake = ScriptedClaude([_bigger(content)])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, BRIANS_REQUEST, client=object())

    assert out["applied"] is True and out["version"] == 2
    assert out["changed_questions"] == [1, 2, 3, 4, 5, 6] and out["summary"] == "Made the drawings bigger on all 6 questions."
    assert out["intent"]["named_questions"] == [] and out["model"] == refiner.ESCALATION_MODEL
    # one edit call, and no answer is checked: no stem, answer or point changed
    assert len(fake.edit_calls()) == 1 and fake.check_calls() == [] and out["key_check"]["checked"] == 0
    assert "`size` (bigger drawings)" in fake.edit_calls()[0]["system"][1]["text"]
    _, _, stored_content, rubric, _ = _inserted(stored)
    assert all(q["visual"]["size"] == "full" and q["visual"]["x_min"] == -6 for q in stored_content["questions"])
    # each key item is carried whole, accepted alternatives and all
    assert [it["acceptable_alternatives"] for it in rubric["answer_key"]] == [[str(q["answer"]).split()[0]] for q in content["questions"]]
    # all six are full size on screen; in print the first, under the worked example, is held to page one
    assert out["student_html"].count('width="640" height="640"') == 6 and 'class="question first-fit"' in out["student_html"]


def test_a_grid_change_that_moves_a_point_is_still_key_checked(stored, monkeypatch):
    content = _grid_sheet()
    edited = _bigger(content)
    edited["questions"][1]["visual"]["points"][1]["y"] = 4          # Q moved: the answer may have changed
    edited["questions"][1]["visual"]["lines"][0]["to"] = [2, 4]
    edited["questions"][1]["answer"] = "3 units"
    fake = ScriptedClaude([edited], [_all_ok([edited["questions"][1]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, BRIANS_REQUEST, client=object())

    assert out["applied"] is True and out["key_check"]["checked"] == 1 and len(fake.check_calls()) == 1
    assert out["summary"] == "Made the drawings bigger on questions 1, 3, 4, 5 and 6; changed question 2."
    assert fake.check_calls()[0]["user"].count('"visual"') == 1 and '"y": 4' in fake.check_calls()[0]["user"]
    _, _, _, rubric, _ = _inserted(stored)
    assert rubric["answer_key"][1]["correct_answer"] == "3 units" and rubric["answer_key"][1]["acceptable_alternatives"] == []


def test_a_range_that_cuts_off_a_point_is_sent_back(stored, monkeypatch):
    content = _grid_sheet()
    cut = _bigger(content, lo=-4, hi=4)                            # questions 2, 3, 5 and 6 reach 5 or 6
    fake = ScriptedClaude([cut, _bigger(content)])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, BRIANS_REQUEST, client=object())

    assert out["applied"] is True and len(fake.edit_calls()) == 2
    retry = fake.edit_calls()[1]["user"]
    assert "question 3: (5, 2) is outside the grid's x / y range" in retry and "question 6: (6, 4)" in retry
    assert "question 1:" not in retry


def test_one_named_drawing_is_made_bigger_and_nothing_else(stored, monkeypatch):
    content = _line_sheet()
    edited = copy.deepcopy(content)
    edited["questions"][2]["visual"]["size"] = "bigger"            # a word for it, as a model might write
    fake = ScriptedClaude([edited])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "make the number line on 3 bigger", client=object())

    assert out["applied"] is True and out["changed_questions"] == [3] and out["intent"]["named_questions"] == [3]
    assert out["summary"] == "Made the drawing bigger on question 3."
    assert fake.check_calls() == []                                # only its size changed
    _, _, stored_content, _, _ = _inserted(stored)
    assert stored_content["questions"][2]["visual"]["size"] == "large"
    assert all("size" not in q["visual"] for i, q in enumerate(stored_content["questions"]) if i != 2)


# ---------------------------------------------------------------------------
# 7. Print size and room to work, by message
# ---------------------------------------------------------------------------
def test_bigger_print_and_room_to_work_are_stored_on_the_sheet(stored, monkeypatch):
    content = _grid_sheet()
    edited = {**copy.deepcopy(content), "layout": {"text_size": "large", "work_space": "more", "columns": 3}}
    fake = ScriptedClaude([edited])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, "bigger print please, and room to show work", client=object())

    assert out["applied"] is True and out["changed_questions"] == [] and fake.check_calls() == []
    assert out["summary"] == "The page now has bigger print and more room to show work."
    _, _, stored_content, _, _ = _inserted(stored)
    assert stored_content["layout"] == {"text_size": "large", "work_space": "medium"}
    assert stored_content["questions"] == content["questions"]
    assert 'id="page-layout"' in out["student_html"] and "zoom: 1.2;" in out["student_html"]


def test_a_layout_the_sheet_has_survives_a_change_that_forgets_it(stored, monkeypatch):
    content = {**_grid_sheet(), "layout": {"text_size": "large", "work_space": "medium"}}
    edited = copy.deepcopy(content)
    edited.pop("layout")                                           # the model left it out
    edited["questions"][1]["question_text"] = "How far is it from P to Q, in units?"
    fake = ScriptedClaude([edited], [_all_ok([edited["questions"][1]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, "reword question 2", client=object())

    assert out["applied"] is True and out["summary"] == "Changed question 2."
    _, _, stored_content, _, _ = _inserted(stored)
    assert stored_content["layout"] == {"text_size": "large", "work_space": "medium"}


def test_normal_takes_a_page_setting_off(stored, monkeypatch):
    content = {**_grid_sheet(), "layout": {"text_size": "large", "work_space": "medium"}}
    edited = {**copy.deepcopy(content), "layout": {"text_size": "normal"}}
    fake = ScriptedClaude([edited])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, "put the print back to the usual size", client=object())

    assert out["applied"] is True and out["summary"] == "The page now has print back to its usual size."
    _, _, stored_content, _, _ = _inserted(stored)
    assert stored_content["layout"] == {"work_space": "medium"}


# ---------------------------------------------------------------------------
# 8. A change that changed nothing is not "Done"
# ---------------------------------------------------------------------------
def test_a_sheet_handed_back_unchanged_stores_nothing_and_says_so(stored, monkeypatch):
    content = _grid_sheet()
    same = copy.deepcopy(content)
    same["word_bank"] = []                                         # an empty box is not a change
    fake = ScriptedClaude([same, copy.deepcopy(content)])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, "use a different font", client=object())

    assert out["applied"] is False and out["unchanged"] is True and out["note"] == refiner.NOTHING_CHANGED
    assert out["assignment_id"] == ASSIGNMENT_ID and out["version"] == 1
    assert "no new version" in out["note"] and "Done" not in out["note"]
    # tried once more with the stronger model before saying so, and nothing was stored or key-checked
    assert [c["model"] for c in fake.edit_calls()] == [refiner.REFINE_MODEL, refiner.ESCALATION_MODEL]
    assert "you returned the sheet unchanged" in fake.edit_calls()[1]["user"]
    assert fake.check_calls() == [] and not [s for s, _ in stored if "INSERT INTO assignments" in s]


def test_a_size_on_a_drawing_that_cannot_grow_is_not_a_change(stored, monkeypatch):
    content = _line_sheet(4)
    for q in content["questions"]:
        q["visual"] = {"type": "data_table", "headers": ["Trial", "Mass"], "rows": [[1, "10g"], [2, "15g"]]}
    edited = copy.deepcopy(content)
    for q in edited["questions"]:
        q["visual"]["size"] = "full"
    fake = ScriptedClaude([edited, copy.deepcopy(edited)])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "make the tables bigger", client=object())

    # a table flows as text and has one size: nothing would look different, so nothing is stored
    assert out["applied"] is False and out["note"] == refiner.NOTHING_CHANGED
    assert not [s for s, _ in stored if "INSERT INTO assignments" in s]


def test_a_ticket_says_its_drawings_are_fixed_and_is_not_asked_twice(stored, monkeypatch):
    content = _grid_sheet(4)
    edited = copy.deepcopy(content)
    for q in edited["questions"]:
        q["visual"]["size"] = "full"                               # a ticket's half page holds a drawing at one size
    fake = ScriptedClaude([edited])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content, template="exit_ticket"), TEACHER_ID, "make the grids bigger", client=object())

    assert out["applied"] is False and "worksheet first" in out["note"]
    assert out["note"].startswith("An exit ticket keeps its drawings at one size") and "one to a page" in out["note"]
    assert len(fake.edit_calls()) == 1 and not [s for s, _ in stored if "INSERT INTO assignments" in s]


def test_a_second_try_that_makes_the_change_is_stored(stored, monkeypatch):
    content = _grid_sheet()
    fake = ScriptedClaude([copy.deepcopy(content), _bigger(content, size="large", lo=-1, hi=6)])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_grid_row(content), TEACHER_ID, "make the grids bigger", client=object())

    assert out["applied"] is True and out["changed_questions"] == [1, 2, 3, 4, 5, 6] and len(fake.edit_calls()) == 2


def test_the_reply_says_what_happened_to_the_drawings():
    old = {n: {"question_number": n, "visual": {"type": "coordinate_grid", **({"size": "full"} if n == 4 else {})}} for n in (1, 2, 3, 4)}
    new = [
        {"question_number": 1, "visual": {"type": "coordinate_grid", "size": "large"}},
        {"question_number": 2, "visual": {"type": "coordinate_grid", "x_min": -6, "x_max": 6}},     # another window
        {"question_number": 3, "visual": {"type": "coordinate_grid"}},                             # not among the changed
        {"question_number": 4, "visual": {"type": "coordinate_grid"}},                             # back to the usual size
    ]
    assert refiner._drawing_bits(old, new, {1, 2, 4}, 4) == [
        "made the drawing bigger on question 1", "made the drawing smaller on question 4", "redrew the grid on question 2"]
    assert refiner._which([1, 2, 4], 10) == "questions 1, 2 and 4" and refiner._which(list(range(1, 11)), 10) == "all 10 questions"


def test_nothing_changed_sees_a_change_outside_the_questions():
    content = _grid_sheet()
    diff = refiner.diff_questions(content["questions"], content["questions"])
    assert refiner.nothing_changed(content, copy.deepcopy(content), diff)
    assert refiner.nothing_changed(content, {**copy.deepcopy(content), "word_bank": [], "passage": None}, diff)
    assert not refiner.nothing_changed(content, {**copy.deepcopy(content), "instructions": "Count the boxes."}, diff)
    assert not refiner.nothing_changed(content, {**copy.deepcopy(content), "word_bank": ["axis"]}, diff)
    assert not refiner.nothing_changed(content, {**copy.deepcopy(content), "layout": {"work_space": "medium"}}, diff)
    changed = _bigger(content)
    assert not refiner.nothing_changed(content, changed, refiner.diff_questions(content["questions"], changed["questions"]))


def test_the_writer_and_the_editor_are_told_what_the_page_can_do():
    rules = crew._CONTENT_STATIC_RULES
    assert 'Any visual may carry "size", only when the teacher asks for bigger drawings' in rules
    assert '"layout": {"text_size": "large", "work_space": "medium", "copies": "one"}' in rules
    assert "`layout` is OPTIONAL" in rules and '"copies": "one" is for a warm-up or an exit ticket only' in rules
    assert "one whole number N on every side" in rules
    assert "Never change something else instead." in refiner._REFINE_RULES
    assert sorted(visual_renderer.GRID_SIDES) == ["full", "large"] == sorted(visual_renderer.SIZE_SCALE)
