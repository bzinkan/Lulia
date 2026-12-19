"""Room for actual drawings and reasoning on worksheets and short homework nights."""
from copy import deepcopy

import pytest

from src.lms_agents.tools.template_renderer import render_template


META = {"grade": "4", "subject": "Math"}
LINE = '<div class="line"></div>'
SKETCH = 'class="sketch-space"'


def question(text, number=1, **kwargs):
    return {"question_text": text, "question_number": number, "answer": "Private solution", **kwargs}


def test_two_question_night_has_room_for_both_the_sketch_and_the_reasoning():
    content = {"packet_nights": ["mon"], "questions": [
        question("Draw Hill as a rectangle. Explain how to find the area."),
        question("Justify why your sum gives its perimeter.", 2),
    ]}
    original = deepcopy(content)
    page = render_template("homework_packet", content, meta=META)
    key = render_template("homework_packet", content, answer_key=True, meta=META)
    first, second = page.split("Justify why")
    assert first.count(SKETCH) == 1 and first.count(LINE) == 3
    assert SKETCH not in second and second.count(LINE) == 5
    assert "Parent/Guardian Signature" in second
    assert "Private solution" not in page
    assert key.count("Private solution") == 2 and SKETCH not in key and LINE not in key
    assert original == content


def test_multi_row_night_preserves_the_compact_layout():
    content = {"packet_nights": ["mon"], "questions": [
        question("Draw the garden and explain.", i) for i in range(1, 4)
    ]}
    page = render_template("homework_packet", content, meta=META)
    assert SKETCH not in page and LINE not in page
    assert page.count('class="answer-line"') == 3


def test_worksheet_uses_the_source_table_and_keeps_the_full_grid_next_to_the_work():
    content = {"questions": [
        question("Use the table to sketch Pond.", visual={
            "type": "data_table", "headers": ["Garden", "Length", "Width"], "rows": [["Pond", 6, 4]]}),
        question("Write a four-side sum.", 2, visual={
            "type": "rectangle_grid", "rows": 3, "columns": 5, "name": "Gate", "unit": "m"}),
        question("Explain why your sum is the perimeter.", 3),
    ]}
    page = render_template("worksheet", content, meta=META)
    key = render_template("worksheet", content, meta=META, answer_key=True)
    sketch, rest = page.split("Write a four-side")
    calculation, explanation = rest.split("Explain why")
    assert "Garden" in sketch and sketch.count(SKETCH) == 1
    assert "Gate" in calculation and calculation.count(LINE) == 2
    assert SKETCH not in rest and explanation.count(LINE) == 3
    assert "Private solution" not in page and key.count("Private solution") == 3
    assert LINE not in key and SKETCH not in key


@pytest.mark.parametrize("item", [
    {"print_layout": {"space": "box"}},
    {"response_mode": "oral"},
    {"question_type": "multiple_choice"},
    {"visual": {"type": "clock", "time": "3:00", "answer_box": True}},
])
def test_no_duplicate_space_for_explicit_formats_or_in_picture_answers(item):
    content = {"questions": [question("Draw the hands. Explain your answer.", **item)]}
    page = render_template("worksheet", content, meta=META)
    assert SKETCH not in page and LINE not in page
    if "print_layout" in item:
        assert page.count('<div data-extra-space="box">') == 1


def test_non_math_uses_explicit_drawing_requests_only():
    content = {"questions": [question("Draw a conclusion."), question("Sketch the scene.", 2, response_mode="draw")]}
    page = render_template("worksheet", content, meta={**META, "subject": "ELA"})
    first, second = page.split("Sketch the scene")
    assert SKETCH not in first and SKETCH in second
