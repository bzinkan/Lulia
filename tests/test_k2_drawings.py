"""K-2 drawings: the analog clock, 2D shapes and solids, and picture choices.

The review set of 2026-11-09 showed kindergarten to grade 2 sheets with no
pictures: `picture_choice` printed the word "picture" over a label, and clocks
were written as a text description that named the time. These tests cover the
drawn types, what the student copy may never show (a clock's time, the hands
the student must draw, a shape's name), the label-only fallback, the templates,
the slides and the prompt wiring. No browser and no network are needed.

Run: docker compose exec api pytest tests/test_k2_drawings.py -v
"""
from __future__ import annotations

import copy
import re

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import deck_generator as dg
from src.lms_agents.tools import slide_html_builder as shb
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import visual_renderer as vr

HAND = 'stroke-linecap="round"/><polygon'          # one per clock hand drawn
DRAW_MINUTE = {"type": "clock", "time": "5:40", "hands": "hour", "label": "Draw the long hand."}
HEXAGON = {"type": "shapes", "shapes": [{"shape": "hexagon", "rotation": 15}]}
PICK_CIRCLE = {"type": "picture_choice", "label": "Circle the circle.",
               "options": [{"shape": "circle"}, {"shape": "square"}, {"shape": "triangle"}]}


def hands(svg: str) -> int:
    return svg.count(HAND)


# ---------------------------------------------------------------------------
# 1. The clock
# ---------------------------------------------------------------------------
def test_clock_reads_its_time_and_draws_both_hands():
    assert vr._clock_time({"time": "7:20"}) == (7, 20)
    assert vr._clock_time({"hour": 15, "minute": 5}) == (3, 5)                  # 24-hour input folds to the face
    assert vr._clock_time({"time": "12:45 p.m."}) == (12, 45)
    assert vr._clock_time("3") == (3, 0) and vr._clock_time({"time": "0:30"}) == (12, 30)
    for bad in ({"time": "half past ten"}, {"time": "25:00"}, {"time": "3:75"}, {"hour": "x"}, {}, None, True):
        assert vr._clock_time(bad) is None
    out = vr.render_visual({"type": "clock", "time": "3:00"})
    assert out.startswith('<div class="question-visual"><svg') and "visual-placeholder" not in out
    assert hands(out) == 2
    for n in range(1, 13):
        assert f">{n}</text>" in out                                             # the numbers 1-12
    assert ">3:00<" not in out and ">00</text>" not in out                       # no time, no minute ring by default
    # the hour hand is the short thick one, the minute hand the long thin one
    widths = sorted(float(w) for w in re.findall(r'stroke-width="([\d.]+)" stroke-linecap="round"/><polygon', out))
    assert len(widths) == 2 and widths[1] > widths[0] * 1.5


def test_clock_hand_angles():
    """3:00 points the hour hand at the 3 and the minute hand at the 12; at 5:40
    the hour hand sits two thirds of the way from 5 to 6."""
    def tips(svg):
        # each hand: line from the centre, then its arrowhead whose first point is the tip
        centre = re.search(r'<line x1="([\d.]+)" y1="([\d.]+)"', svg)
        cx, cy = float(centre.group(1)), float(centre.group(2))
        pts = re.findall(r'stroke-linecap="round"/><polygon points="([\d.-]+),([\d.-]+) ', svg)
        return cx, cy, [(float(x), float(y)) for x, y in pts]

    cx, cy, (minute, hour) = tips(vr._render_clock({"type": "clock", "time": "3:00"}))
    assert abs(minute[0] - cx) < 0.2 and minute[1] < cy                          # straight up
    assert abs(hour[1] - cy) < 0.2 and hour[0] > cx                              # straight right
    assert (cy - minute[1]) > (hour[0] - cx) * 1.3                               # and longer
    import math
    cx, cy, (minute, hour) = tips(vr._render_clock({"type": "clock", "time": "5:40"}))
    angle = math.degrees(math.atan2(hour[0] - cx, cy - hour[1])) % 360
    assert abs(angle - 170.0) < 1.0                                              # (5 + 40/60) * 30
    angle = math.degrees(math.atan2(minute[0] - cx, cy - minute[1])) % 360
    assert abs(angle - 240.0) < 1.0                                              # on the 8


def test_clock_hands_for_the_student_show_only_on_the_key():
    student = vr.render_visual(DRAW_MINUTE)
    key = vr.render_visual(vr.for_answer_key(DRAW_MINUTE))
    assert hands(student) == 1 and hands(key) == 2
    assert vr.PRIMARY not in student and f'stroke="{vr.PRIMARY}"' in key          # the key marks the drawn hand
    assert ">5:40<" not in student and ">5:40</text>" in key
    blank = vr.render_visual({"type": "clock", "time": "9:15", "hands": "none"})
    assert hands(blank) == 0 and ">9:15<" not in blank
    assert hands(vr.render_visual({"type": "clock", "time": "9:15", "hands": "minute"})) == 1
    assert hands(vr.render_visual({"type": "clock", "time": "half past nine"})) == 0   # unreadable time: a blank face
    assert hands(vr.render_visual({"type": "clock"})) == 0
    assert "reveal" not in DRAW_MINUTE                                           # for_answer_key copies


def test_clock_minute_labels_answer_box_and_several_clocks():
    ring = vr.render_visual({"type": "clock", "time": "2:15", "minute_labels": True, "answer_box": True})
    for label in ("00", "5", "30", "55"):
        assert f">{label}</text>" in ring
    assert ">:</text>" in ring and ">2:15<" not in ring                          # an empty box to write in
    assert ">2:15</text>" in vr.render_visual(vr.for_answer_key({"type": "clock", "time": "2:15", "answer_box": True}))
    row = {"type": "clock", "clocks": [{"time": "7:20"}, "4:35", {"time": "7:40", "hands": "none"}]}
    out = vr.render_visual(row)
    assert out.count("<circle") == 6 and hands(out) == 4                         # three faces (+ centre dots), two with hands
    assert ">A</text>" in out and ">B</text>" in out and ">C</text>" in out
    assert not re.search(r">\d{1,2}:\d{2}<", out)
    key = vr.render_visual(vr.for_answer_key(row))
    assert ">7:20</text>" in key and ">4:35</text>" in key and hands(key) == 6
    named = vr.render_visual({"type": "clock", "clocks": [{"time": "1:00", "label": "Clock 1"}, {"time": "2:00", "label": "Clock 2"}]})
    assert ">Clock 1</text>" in named and ">A</text>" not in named
    assert len(vr._clock_items({"clocks": ["1:00"] * 9})) == 6                   # at most six


def test_clock_choices_to_circle_and_to_match():
    one = {"type": "clock", "time": "10:30", "choices": ["10:00", "10:30", "6:10"]}
    out = vr.render_visual(one)
    assert out.count("<rect") == 3 and ">10:30</text>" in out and vr.PRIMARY not in out
    key = vr.render_visual(vr.for_answer_key(one))
    assert key.count(f'stroke="{vr.PRIMARY}" stroke-width="3"') == 1              # the key outlines the right box
    assert ">a.m.</text>" in vr.render_visual({"type": "clock", "time": "7:05", "choices": ["a.m.", "p.m."]})
    # a lone choice that is the clock's own time is the answer: dropped. Beside a clock to draw on it is the task.
    assert "<rect" not in vr.render_visual({"type": "clock", "time": "3:00", "choices": ["3:00"]})
    assert ">5:40</text>" in vr.render_visual({"type": "clock", "time": "5:40", "hands": "none", "choices": ["5:40"]})
    # matching: one time per clock, never left under its own clock even if the model wrote them in order
    match = {"type": "clock", "clocks": [{"time": "4:35"}, {"time": "9:50"}, {"time": "1:10"}]}
    times = [vr._clock_time(c) for c in match["clocks"]]
    assert vr._clock_choices({**match, "choices": ["4:35", "9:50", "1:10"]}, match["clocks"], times) == ["9:50", "1:10", "4:35"]
    assert vr._clock_choices({**match, "choices": ["1:10", "4:35", "9:50"]}, match["clocks"], times) == ["1:10", "4:35", "9:50"]
    assert vr._clock_choices({**match, "choices": ["04:35", " 9.50 ", None, ""]}, match["clocks"], times) == ["4:35", "9:50"]
    assert vr._clock_choices({**match, "choices": "4:35"}, match["clocks"], times) == []
    out = vr.render_visual({**match, "choices": ["4:35", "9:50", "1:10"]})
    assert out.count("<rect") == 3 and ">9:50</text>" in out and ">A</text>" in out
    key = vr.render_visual(vr.for_answer_key({**match, "choices": ["4:35", "9:50", "1:10"]}))
    assert key.count(">B</text>") == 2                                           # clock B, and under the 9:50 box


def test_a_caption_never_states_the_clocks_time():
    leak = {"type": "clock", "time": "3:00", "label": "Clock showing 3:00"}
    assert "visual-label" not in vr.render_visual(leak)
    assert "visual-label" not in vr.render_visual({**leak, "label": "It is 3 o'clock."})
    assert "Clock showing 3:00" in vr.render_visual(vr.for_answer_key(leak))      # the key keeps it
    # a list of times to choose from is not a leak; neither is the target time of a clock to draw on
    choices = vr.render_visual({"type": "clock", "time": "10:30", "label": "Choose: 10:00   10:30   6:10"})
    assert "Choose: 10:00   10:30   6:10" in choices
    assert "Show 5:40." in vr.render_visual({**DRAW_MINUTE, "label": "Show 5:40."})
    assert "Clock A" in vr.render_visual({"type": "clock", "time": "3:00", "label": "Clock A"})


# ---------------------------------------------------------------------------
# 2. Shapes
# ---------------------------------------------------------------------------
def test_every_named_shape_draws():
    names = vr.supported_shapes()
    assert {"circle", "square", "rectangle", "triangle", "hexagon", "oval", "rhombus", "trapezoid", "pentagon",
            "octagon", "semicircle", "quarter_circle", "cube", "sphere", "cone", "cylinder"} <= set(names)
    for name in names:
        out = vr.render_visual({"type": "shapes", "shapes": [name]})
        assert out.startswith('<div class="question-visual"><svg'), name
        assert "visual-placeholder" not in out and "stroke-dasharray=\"5 4\"" not in out, name
        assert "<text" not in out, name                                           # the drawing never names itself
        assert re.search(r"<(polygon|circle|ellipse|path) ", out), name
    for word, name in (("Hexagon", "hexagon"), ("half circle", "semicircle"), ("triangles", "triangle"),
                       ("a regular pentagon", "pentagon"), ("diamond", "rhombus"), ("Right Triangle", "right_triangle")):
        assert vr.shape_name(word) == name
    for word in ("ball", "drawn circle", "cat", "", None):
        assert vr.shape_name(word) is None


def test_shapes_rotation_size_letters_blank_and_unknown():
    row = {"type": "shapes", "letters": True,
           "shapes": [{"shape": "triangle", "rotation": 180}, {"shape": "hexagon", "size": "small"}, "?", "blob"]}
    out = vr.render_visual(row)
    assert 'transform="rotate(180 ' in out and out.count("<polygon") == 2
    assert ">A</text>" in out and ">D</text>" in out
    assert ">?</text>" in out and ">blob</text>" in out                          # an empty box; an unknown word in a box
    assert "triangle" not in out and "hexagon" not in out
    key = vr.render_visual(vr.for_answer_key(row))
    assert "A · triangle" in key and "B · hexagon" in key
    big = vr._render_shapes({"shapes": [{"shape": "circle", "size": "large"}]})
    small = vr._render_shapes({"shapes": [{"shape": "circle", "size": "small"}]})
    radius = lambda svg: float(re.search(r'<circle [^>]*r="([\d.]+)"', svg).group(1))  # noqa: E731
    assert radius(big) > radius(small) * 1.5
    # lists by position (the model reached for these in the review run) and a lone `shape`
    listed = vr._shape_items({"shapes": ["hexagon", "triangle"], "rotations": [20, 45], "sizes": ["large", "small"]})
    assert [i["rotation"] for i in listed] == [20.0, 45.0] and listed[0]["scale"] > listed[1]["scale"]
    assert vr._shape_items({"shape": "cone", "rotation": 90})[0]["name"] == "cone"
    assert len(vr._shape_items({"shapes": ["circle"] * 40})) == 24
    assert "no shapes" in vr.render_visual({"type": "shapes"})
    # a shape turned to any angle stays inside its cell (a tilted triangle was clipped in the first render)
    for name in vr.supported_shapes():
        pts = vr._POLYGON_SHAPES.get(name)
        if pts:
            assert max((x * x + y * y) ** 0.5 for x, y in pts) * vr._SHAPE_FILL < 0.49, name
    many = vr.render_visual({"type": "shapes", "shapes": ["circle", "triangle"] * 5})
    assert many.count('class="shape-item') == 10 and many.count("<polygon") == 5   # counting questions wrap to rows


def test_a_caption_never_names_the_one_shape_shown():
    assert "visual-label" not in vr.render_visual({**HEXAGON, "label": "Regular hexagon"})
    assert "Regular hexagon" in vr.render_visual(vr.for_answer_key({**HEXAGON, "label": "Regular hexagon"}))
    assert "How many sides?" in vr.render_visual({**HEXAGON, "label": "How many sides?"})
    names = vr.render_visual({"type": "shapes", "shapes": [{"shape": "triangle", "rotation": 45}],
                              "label": "triangle      circle      square"})
    assert "triangle      circle      square" in names                           # choices, not the answer
    row = vr.render_visual({"type": "shapes", "shapes": ["circle", "triangle"], "label": "Circle the triangle."})
    assert "Circle the triangle." in row                                         # an instruction for a row


def test_polygon_and_its_shape_alias_keep_working():
    assert "<polygon" in vr.render_visual({"type": "polygon", "sides": 6})
    assert vr.render_visual({"type": "shape", "sides": 5}) == vr.render_visual({"type": "polygon", "sides": 5})
    assert "invalid polygon spec" in vr.render_visual({"type": "polygon"})
    named = vr.render_visual({"type": "shape", "shape": "cylinder"})
    assert "<ellipse" in named and "visual-placeholder" not in named             # a named shape draws
    for t in ("clock", "shapes"):
        assert t in vr.VISUAL_HANDLERS and t in vr.supported_visual_types()
    assert vr.VISUAL_HANDLERS["picture_options"] is vr._render_picture_choice


# ---------------------------------------------------------------------------
# 3. Picture choices
# ---------------------------------------------------------------------------
def test_picture_choice_without_a_drawing_is_a_clean_label():
    out = vr.render_visual({"type": "picture_choice", "options": ["mop", "jam", "stump"]})   # no picture for these
    assert ">picture<" not in out and "<svg" not in out
    assert out.count('class="pc-card"') == 3 and '<div class="pc-word">jam</div>' in out
    long = vr.render_visual({"type": "picture_choice",
                             "options": ["put toys away", "tall green plant in warm sunny window", "<b>run</b>"]})
    assert long.count('class="pc-card pc-wider"') == 3                           # wider cards; HTML wraps the words
    assert "&lt;b&gt;run&lt;/b&gt;" in long and "<b>run" not in long
    assert 'class="pc-card pc-wide"' in vr.render_visual({"type": "picture_choice", "options": ["crossing guard", "cat"]})
    css = vr.get_visual_css()
    assert "overflow-wrap: anywhere" in css and "flex-wrap: wrap" in css          # no label can leave its card
    counted = vr.render_visual({"type": "picture_choice", "count": 4})
    assert counted.count("pc-card") == 4 and '<div class="pc-word">D</div>' in counted
    assert vr.render_visual({"type": "picture_choice", "count": "many"}).count("pc-card") == 3
    lettered = vr.render_visual({"type": "picture_choice", "options": ["hop", "hops"], "letters": True})
    assert '<span class="pc-letter">B</span>' in lettered


def test_picture_choice_draws_shapes_and_clocks_without_naming_them():
    student = vr.render_visual(PICK_CIRCLE)
    assert student.count("<svg") == 3 and 'class="pc-word"' not in student and 'class="pc-key"' not in student
    assert "square" not in student and "triangle" not in student
    key = vr.render_visual(vr.for_answer_key(PICK_CIRCLE))
    assert key.count('class="pc-key"') == 3 and '<div class="pc-key">square</div>' in key
    # plain shape words are drawn too (sheet 02 of the review set), with the model's own size / rotation lists
    words = {"type": "picture_choice", "options": ["hexagon", "triangle", "rectangle"],
             "sizes": ["large", "small", "medium"], "rotations": [20, 45, 10]}
    out = vr.render_visual(words)
    assert out.count("<svg") == 3 and "hexagon" not in out and 'transform="rotate(45 ' in out
    assert '<div class="pc-key">hexagon</div>' in vr.render_visual(vr.for_answer_key(words))
    # plain words are all or nothing: one word without a drawing and the whole row prints as words
    mixed = vr.render_visual({"type": "picture_choice", "options": ["circle", "blob"]})
    assert "<svg" not in mixed and '<div class="pc-word">circle</div>' in mixed and '<div class="pc-word">blob</div>' in mixed
    both = vr.render_visual({"type": "picture_choice", "options": ["circle", "ball"]})   # a shape and a library picture
    assert both.count("<svg") == 2 and 'class="pc-word"' not in both
    labelled = vr.render_visual({"type": "picture_choice", "options": [{"shape": "sphere", "label": "ball"}]})
    assert '<div class="pc-word">ball</div>' in labelled and "<circle" in labelled
    clocks = {"type": "picture_choice", "letters": True, "options": [{"clock": "3:00"}, {"clock": "3:30"}, {"time": "6:15"}]}
    out = vr.render_visual(clocks)
    assert out.count("<svg") == 3 and hands(out) == 6 and not re.search(r">\d:\d\d<", out)
    assert 'class="pc-card pc-wide pc-lettered"' in out
    assert '<div class="pc-key">3:30</div>' in vr.render_visual(vr.for_answer_key(clocks))
    assert vr.render_visual({"type": "picture_choice", "options": [{"label": "cat"}, {"text": "dog"}, {}]}).count("pc-card") == 3


def test_drawings_report_their_width_and_choice_cards_flex():
    """Worksheets print compact questions two across (about 3.6 in a cell): a layout
    can ask how wide a drawing is, and a row of drawn choices shrinks before it wraps."""
    assert vr.natural_width({"type": "clock", "time": "3:00"}) == 162
    assert vr.natural_width({"type": "clock", "time": "3:00", "minute_labels": True}) == 211
    assert vr.natural_width({"type": "clock", "clocks": ["1:00", "2:00", "3:00"]}) == 406
    assert vr.natural_width({"type": "shapes", "shapes": ["circle", "square", "triangle"]}) == 308
    assert vr.natural_width({"type": "ten_frame", "value": 4}) == 192            # any SVG visual answers
    assert vr.natural_width(PICK_CIRCLE) == 3 * 104 + 20
    assert vr.natural_width({"type": "picture_choice", "options": ["crossing guard", "cat"]}) == 2 * 138 + 10
    for unknown in (None, {}, {"type": "sundial"}, {"type": "data_table", "headers": ["a"], "rows": []},
                    {"type": "cycle_diagram", "nodes": ["a", "b", "c"]}):
        assert vr.natural_width(unknown) is None
    css = vr.get_visual_css()
    card = css.split(".pc-card {", 1)[1].split("}", 1)[0]
    assert "flex: 1 1 0" in card and " width:" not in card                        # never a fixed width
    assert "calc((100% - (var(--pc-n) - 1) * 10px) / var(--pc-n))" in card         # no card wider than its share
    assert ".pc-row.pc-drawn { --pc-min: 58px; }" in css and ".pc-art svg { display: block; max-width: 100%; height: auto; }" in css
    assert '<div class="pc-row pc-drawn" style="--pc-n:3">' in vr.render_visual(PICK_CIRCLE)   # drawings only: may shrink
    assert '<div class="pc-row" style="--pc-n:2">' in vr.render_visual({"type": "picture_choice", "options": ["hop", "hops"]})   # a word keeps its width
    assert '<div class="pc-row pc-wide pc-drawn" style="--pc-n:2">' in vr.render_visual(
        {"type": "picture_choice", "options": [{"clock": "3:00"}, {"clock": "4:00"}]})


def test_unknown_types_still_fall_back_to_a_placeholder():
    out = vr.render_visual({"type": "western_hemisphere_map", "label": "North and South America"})
    assert "visual-placeholder" in out and "western_hemisphere_map" in out
    assert vr.render_visual({"type": "clock", "clocks": "nonsense"}).count("<svg") == 1   # bad input never raises
    assert vr.render_visual({"type": "shapes", "shapes": [None, 3, {"shape": "circle"}]}).count('class="shape-item') == 1
    assert vr.for_answer_key(None) is None and vr.for_answer_key({"type": "ten_frame", "value": 3}) == {"type": "ten_frame", "value": 3}


# ---------------------------------------------------------------------------
# 4. Through the templates: student copy against the key
# ---------------------------------------------------------------------------
def _sheet() -> dict:
    return {
        "title": "Time and Shapes", "instructions": "Look at each picture.",
        "questions": [
            {"question_number": 1, "question_text": "Draw the minute hand.", "answer": "The long hand points at the 8.",
             "difficulty": "medium", "standard_code": "2.MD.C.7", "visual": copy.deepcopy(DRAW_MINUTE)},
            {"question_number": 2, "question_text": "What shape is this?", "answer": "a six-sided shape",
             "difficulty": "easy", "standard_code": "K.G.A.2", "visual": copy.deepcopy(HEXAGON)},
            {"question_number": 3, "question_text": "Which one is round?", "answer": "the first one",
             "difficulty": "easy", "standard_code": "K.G.A.2", "visual": copy.deepcopy(PICK_CIRCLE)},
        ],
    }


@pytest.mark.parametrize("template", ["worksheet", "exit_ticket", "quiz_test", "homework_packet", "task_cards", "study_guide"])
def test_templates_draw_for_the_student_and_answer_only_on_the_key(template):
    content = _sheet()
    before = copy.deepcopy(content)
    student = tr.render_template(template, content)
    key = tr.render_template(template, content, answer_key=True)
    copies = 2 if student.count("Draw the minute hand.") == 2 else 1             # a short exit ticket prints twice
    assert hands(student) == copies and hands(key) == 2, template                # the minute hand: key only
    assert ">5:40</text>" not in student and ">5:40</text>" in key, template
    assert ">hexagon</text>" not in student and ">hexagon</text>" in key, template
    assert 'class="pc-key"' not in student and '<div class="pc-key">circle</div>' in key, template
    assert ">picture<" not in student and 'class="visual-placeholder"' not in student, template
    assert student.count('class="pc-card"') == 3 * copies, template
    assert content == before, template                                           # stored content is never mutated
    assert student == tr.render_template(template, content), template            # and re-renders the same


def test_stored_review_sheet_shapes_render_without_edits():
    """Sheet 02 of the review set as the model wrote it: shape words in a
    picture_choice. Every one that names a shape is now a drawing."""
    content = {"title": "Shape Fun", "questions": [
        {"question_number": 1, "question_text": "Which shape is a circle?", "answer": "circle", "difficulty": "easy",
         "visual": {"type": "picture_choice", "label": "Circle the circle.", "options": ["circle", "square", "triangle"]}},
        {"question_number": 2, "question_text": "Circle the ball next to the box.", "answer": "ball", "difficulty": "hard",
         "visual": {"type": "picture_choice", "options": ["ball next to box", "block far from box", "can far from box"]}},
    ]}
    student = tr.render_template("worksheet", content)
    assert student.count('<div class="pc-art"><svg') == 3 and ">picture<" not in student
    assert '<div class="pc-word">ball next to box</div>' in student
    assert '<div class="pc-word">circle</div>' not in student                    # the answer is not printed under it


# ---------------------------------------------------------------------------
# 5. Slides
# ---------------------------------------------------------------------------
def test_slides_size_the_drawings_and_the_teacher_deck_reveals():
    assert {"clock", "shapes"} <= shb._BIG_VISUALS
    content = _sheet()
    content["deck"] = {"objective": "I can tell time.", "teach": [{"title": "The hands", "bullets": ["Short hand: hour"],
                                                                  "visual": {"type": "clock", "time": "3:00"}}],
                       "worked_example": {}}
    wo = {"grade_level": "2", "subject": "Math"}
    student = {s["n"]: s["body"] for s in shb.deck_slides(content, wo) if s["kind"] == "practice"}
    teacher = {s["n"]: s["body"] for s in shb.deck_slides(content, wo, teacher=True) if s["kind"] == "practice"}
    assert hands(student[1]) == 1 and hands(teacher[1]) == 2
    assert 'width="100%" height="100%"' in student[1]                            # one SVG fills the column
    assert ">hexagon</text>" not in student[2] and ">hexagon</text>" in teacher[2]
    # choice cards are HTML: the row is enlarged by CSS and no card's drawing is stretched to the column
    assert 'class="vcol"><div class="question-visual"><div class="pc-row pc-drawn" style="--pc-n:3">' in student[3]
    assert 'width="100%"' not in student[3] and student[3].count('<svg width="80"') == 3
    assert 'class="pc-key"' not in student[3] and 'class="pc-key"' in teacher[3]
    assert ".vcol .pc-row" in shb.slide_css("retro_earth", "k2")
    teach = [s["body"] for s in shb.deck_slides(content, wo) if s["kind"] == "teach"][0]
    assert hands(teach) == 2
    # the older question-slide builder: word cards for words, the renderer's cards for drawn choices
    assert shb._choice_options({"options": ["hop", "hops"]}) == ["hop", "hops"]
    assert shb._choice_options({"options": ["circle", "dog"]}) == [] and shb._choice_options(PICK_CIRCLE) == []
    htmls = shb.build_slide_htmls({"title": "t", "questions": [{"question_text": "Which is round?", "visual": PICK_CIRCLE}]},
                                  None, {"grade_level": "K", "subject": "Math"})
    assert 'class="drawn-choices"' in htmls[1] and htmls[1].count('<svg width="80"') == 3


# ---------------------------------------------------------------------------
# 6. The prompts know the types; refine and decks accept them
# ---------------------------------------------------------------------------
def test_prompts_teach_the_clock_and_the_shapes():
    rules = crew._CONTENT_STATIC_RULES
    assert '"type": "clock"' in rules and '"type": "shapes"' in rules
    assert '"hands": "hour" | "minute" | "none"' in rules and '"minute_labels": true' in rules
    assert '"choices": ["10:00", "10:30", "6:10"]' in rules and "MATCHING clocks to digital times" in rules
    assert '{"shape": "circle"}' in rules and '{"clock": "3:00"}' in rules
    for name in ("circle", "square", "rectangle", "triangle", "hexagon", "trapezoid", "sphere", "cylinder"):
        assert name in rules and name in vr.supported_shapes()                   # the prompt lists only what draws
    assert "PRINTED on the student copy" in rules and "Never caption a clock with its time" in rules
    assert "NEVER let shapes, polygon, bar_model, array or a box stand in for a real thing" in rules     # Phase 173
    assert "Telling time" in rules and "never a description of a clock" in rules

    old = {"questions": [{"question_number": 1, "question_text": "What time is it?", "answer": "3:00",
                          "difficulty": "easy", "standard_code": "2.MD.C.7"}]}
    for visual in (DRAW_MINUTE, HEXAGON, PICK_CIRCLE, {"type": "Clock", "time": "3:00"}):
        new = copy.deepcopy(old)
        new["questions"][0]["visual"] = copy.deepcopy(visual)
        content, _, errors = refiner.normalize_and_check(old, new, refiner.parse_intent("give question 1 a picture", "worksheet", 1))
        assert not [e for e in errors if "visual" in e], visual
        assert content["questions"][0]["visual"]["type"] == str(visual["type"]).lower()
    errors: list[str] = []
    assert dg._check_visual({"type": "clock", "time": "3:00"}, "teach 1", errors)["type"] == "clock" and not errors
    assert dg._check_visual({"type": "sundial"}, "teach 1", errors) is None and errors


# ---------------------------------------------------------------------------
# 7. Look hooks: handles for a page look's stylesheet, all off by default
# ---------------------------------------------------------------------------
def test_look_hooks_change_nothing_until_a_stylesheet_uses_them():
    """The cut-paper look colours shapes, shows faces and puts pictures on paper
    tiles from CSS alone. The drawings only offer the handles."""
    row = vr.render_visual({"type": "shapes", "shapes": ["circle", {"shape": "triangle", "rotation": 45}, "cube", "square", "oval", "?"]})
    assert row.count('class="shape-item') == 5                                      # the blank is not a shape
    for slot in ("c0", "c1", "c2", "c3", "c0"):
        assert f'class="shape-item shape-{slot}"' in row
    assert 'class="shape-item shape-c1" transform="rotate(45 ' in row               # the face turns with its shape
    assert row.count("var(--shape-fill, var(--t-bg, #FFFFFF))") == 5                # falls back to the page colour
    assert row.count('<g class="shape-face" display="none">') == 4                  # hidden; none on the cube
    assert set(vr._FACE_ROOM) == set(vr.supported_shapes()) - set(vr._SOLID_SHAPES)
    assert all(r > 0.3 for _, _, r in vr._FACE_ROOM.values())                       # every flat shape has room for one
    cards = vr.render_visual(PICK_CIRCLE)
    assert cards.count('<g class="shape-face" display="none">') == 3 and 'class="pc-art"><svg' in cards
    for slot in ("c0", "c1", "c2"):
        assert f'class="shape-item shape-{slot}"' in cards
    assert "pc-tile" not in cards and "shape-face" not in vr.render_visual({"type": "clock", "time": "3:00"})
    css = vr.get_visual_css()
    assert ".pc-tile { background: var(--pic-tile, transparent);" in css
    assert "shape-face" not in css and "--shape-fill" not in css                    # no rule turns anything on here
