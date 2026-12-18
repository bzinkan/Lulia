"""Descriptions carried by exported Office pictures, read back from actual files."""
import io

from docx import Document
from pptx import Presentation

from src.lms_agents.tools import assignment_docx, assignment_pptx, student_slides, teacher_guide_pages
from src.lms_agents.tools import visual_images
from tests.test_classroom_slide_layout import ANSWER, NOTE, lesson
from tests.test_teacher_guide import _content


def descriptions(data):
    deck = Presentation(io.BytesIO(data))
    return [node.get("descr", "") for slide in deck.slides
            for node in slide._element.xpath(".//p:pic/p:nvPicPr/p:cNvPr")]


def test_word_and_both_slide_paths_expose_the_visible_table_without_the_key():
    row = lesson(picture=True)
    doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    word = [pic._inline.docPr.get("descr", "") for pic in doc.inline_shapes]
    student = descriptions(student_slides.build_student_slides_bytes(row)[0])
    teaching = descriptions(assignment_pptx.build_editable_pptx_bytes(lesson(True, picture=True))[0])
    # The title slide may also carry decorative artwork.
    tables = [[alt for alt in group if "Time" in alt] for group in (word, student, teaching)]
    assert [len(group) for group in tables] == [1, 1, 2]
    for alt in word + student + teaching:
        assert NOTE not in alt and ANSWER not in alt
    for alt in tables[0] + tables[1] + tables[2]:
        assert "Time" in alt and "Length" in alt and "8 a.m." in alt and "6 m" in alt
        assert "Noon" in alt and "2 m" in alt and "2 p.m." in alt and "3 m" in alt


def test_guide_describes_the_board_without_copying_the_teacher_script():
    data, count = teacher_guide_pages.board_pptx(_content(), "Garden beds")
    alts = descriptions(data)
    assert count == len(alts) == 5
    assert "garden bed" in alts[0]
    assert "Clear two eighths" in alts[2] and "2 crossed out" in alts[2]
    assert "Is this right?" in alts[-1] and "7/12" in alts[-1]
    assert all("Listen for" not in alt and "The 8 stays" not in alt and ".png" not in alt for alt in alts)


def test_allowlist_describes_only_visible_fields_and_never_guesses_an_answer():
    describe = visual_images.drawing_description
    hidden = {"answer": "secret", "notes": "secret", "alt": "secret"}
    table = {"type": "data_table", "headers": ["Pack", "Cost"], "rows": [
        {"Cost": "$1.60", "Pack": "A", **hidden}, ["B", "$2.10"], ["C", ""], ["D", 0]], **hidden}
    alt = describe(table)
    assert "A" in alt and "$1.60" in alt and "$2.10" in alt and "blank" in alt and "0" in alt
    assert "secret" not in alt
    bar = {"type": "bar_model", "parts": [{"label": "?"}, {"label": "?", **hidden}], "total": "$1.20"}
    assert describe(bar).count("?") == 2 and "$1.20" in describe(bar)
    assert "secret" not in describe(bar) and "0.60" not in describe(bar)
    assert describe({"type": "cell", "hide_labels": True, "labels": ["secret"]}) == ""
    assert describe(None) == ""


def test_student_word_and_slides_keep_blanks_in_clock_grid_number_line_and_cross():
    questions = [
        ("Draw both hands.", {"type": "clock", "time": "7:35", "hands": "none", "answer_box": True}),
        ("Fill the empty cells.", {"type": "area_model", "row_parts": [20, 3], "col_parts": [10, 4], "products": 1}),
        ("Name the marked fraction.", {"type": "number_line", "denominator": 4, "end_labels_only": True,
                                       "highlights": ["3/4"]}),
        ("Complete the cross.", {"type": "punnett_square", "parents": ["Bb", "bb"]}),
    ]
    row, deck = lesson(), lesson(True)
    for sample in (row, deck):
        sample["content_json"]["questions"] = [
            {"question_number": n, "question_text": text, "answer": "PRIVATE KEY",
             "visual": {**visual, "alt": "PRIVATE ALT", "notes": "PRIVATE NOTES"}}
            for n, (text, visual) in enumerate(questions, 1)
        ]
    doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    word = [pic._inline.docPr.get("descr", "") for pic in doc.inline_shapes]
    student = descriptions(student_slides.build_student_slides_bytes(row)[0])
    teaching = descriptions(assignment_pptx.build_editable_pptx_bytes(deck, "student")[0])
    for group in (word, student, teaching):
        text = "\n".join(group)
        assert "No short hand. No long hand. Time box below." in text
        assert "Row 20. 200, blank." in text and "Row 3. blank, blank." in text
        assert "0, unlabeled, unlabeled, unlabeled with dot, 1" in text
        assert "uppercase B, lowercase b" in text and "Rows from top, lowercase b, lowercase b" in text
        assert all(s not in text for s in ("7:35", "3/4", "Bb", "PRIVATE", NOTE))


def test_clock_hand_masks_and_matching_order_apply_even_if_reveal_is_requested():
    describe = visual_images.drawing_description
    v = {"type": "clock_face", "time": "9:21", "reveal": True}
    both = describe({**v, "choices": ["9:21"]})
    assert "Short hand between 9 and 10" in both and "Long hand 1 tick past 4" in both
    assert "9:21" not in both  # lone matching choice is suppressed on the image
    assert "between 9 and 10. No long hand." in describe({**v, "hands": "hour"})
    assert "No short hand. Long hand 1 tick past 4" in describe({**v, "hands": "minute"})
    assert describe({**v, "hands": "none"}) == describe({**v, "hands": "none", "time": "6:55"})
    clocks = ["2:21", "3:35"]
    matching = describe({"type": "clocks", "clocks": clocks, "choices": clocks})
    assert "Clock A" in matching and "Clock B" in matching
    assert "Choices, left to right. 3:35, 2:21." in matching


def test_counting_groups_rows_and_place_value_keep_the_work_with_the_student():
    describe = visual_images.drawing_description
    stars = describe({"type": "counting_objects", "groups": [3, 2], "icon": "star", "answer": 5})
    assert "star, star, star. Gap. star, star." in stars and "5" not in stars
    fruit = describe({"type": "counting_objects", "count": 23, "icon": "apple"})
    assert fruit.count("apple") == 20 and fruit.count("Next row") == 1
    frame = describe({"type": "ten_frame", "value": 7})
    assert "Bottom row. dot, dot, empty, empty, empty" in frame and "7" not in frame
    bond = describe({"type": "number_bond", "whole": 15, "part1": 6, "answer": 9})
    assert "Whole above, 15" in bond and "Lower right part, ?" in bond and "9" not in bond
    blocks = describe({"type": "base_ten_blocks", "hundreds": 2, "tens": 1, "ones": 6})
    assert "Hundreds flats, 2. Tens rods, 1. Single squares, 6." in blocks and "216" not in blocks
    dots = describe({"type": "array", "rows": 4, "cols": 6})
    assert "Rows, 4. Dots in each row, 6." in dots and "24" not in dots


def test_fraction_models_keep_multiple_wholes_relative_size_and_fill_order():
    describe = visual_images.drawing_description
    a = {"label": "A", "numerator": 5, "denominator": 4}
    b = {"label": "B", "numerator": 3, "denominator": 6}
    bars = describe({"type": "fraction_bar", "bars": [a, b]})
    assert "A. Bar with 4 equal parts. First 4 shaded. Bar with 4 equal parts. First 1 shaded." in bars
    assert "B. Bar with 6 equal parts. First 3 shaded." in bars
    assert "5/4" not in bars and "1/2" not in bars
    circles = describe({"type": "fraction_circle", "circles": [
        {**b, "size": "large"}, {**b, "label": "C", "size": "small"}]})
    assert "B. Size 2 of 2" in circles and "C. Size 1 of 2" in circles
    assert circles.count("Circle with 6 equal parts. First 3 shaded.") == 2
    grid = describe({"type": "hundredths_grid", "shaded": 96, "shaded_more": 12, "fill": "columns"})
    assert "down each column" in grid and "square 6 of column 10" in grid and "square 10 of column 10" in grid
    assert "96" not in grid and "12" not in grid and "unshaded" not in grid


def test_transcripts_follow_printed_labels_and_aliases_without_hidden_fields():
    describe = visual_images.drawing_description
    hidden = {"notes": "PRIVATE", "alt": "PRIVATE", "label": "PRIVATE", "answer": "PRIVATE", "reveal": True}
    for visual, expected in [
        ({"type": "equation_box", "top": 18, "bottom": 9, "operator": "-"}, "Top, 18. Below, minus 9."),
        ({"type": "letter_box", "letter": "n"}, "Uppercase N. Lowercase n."),
        ({"type": "sight_word_box", "word": "together"}, "Word in a box. together."),
        ({"type": "handwriting_lines", "lines": 15}, "Writing rows, 8."),
        ({"type": "input_output_table", "rows": [[3, 7, "PRIVATE"], {"x": 4, **hidden}]}, "3 | 7\n4 | blank"),
        ({"type": "tape_diagram", "parts": [{"label": "?"}], "total": "12"}, "?. Total 12."),
        ({"type": "number_line", "min": 0, "max": 2, "highlights": [0.5]}, "0, dot between ticks, 1, 2"),
        ({"type": "number_line", "show_labels": False, "highlights": [6]}, "unlabeled with dot"),
        ({"type": "punnett_square", "parents": ["Bb", "bb"]}, "uppercase B, lowercase b"),
        ({"type": "analog_clock", "hands": "none", "time": "3:45", "choices": [hidden]}, "No short hand."),
    ]:
        alt = describe({**visual, **hidden})
        assert expected in alt and "PRIVATE" not in alt
        assert describe({**visual, **hidden, "hide_labels": True}) == ""
    assert "Bb" not in describe({"type": "punnett_square", "parents": ["Bb", "bb"], "reveal": True})
    assert describe({"type": "letter_box", "letter": "b", "case": "lower"}) == "Lowercase b."
    assert describe({"type": "word_box", "word": "A\x00B"}) == "Word in a box. AB."
    assert describe({"type": "word_box", "word": hidden}) == "Word in a box. blank."
    assert describe({"type": "number_line", "min": 8, "max": 2}) == ""
    assert describe({"type": "fraction_circle", "numerator": hidden}) == ""
    assert describe({"type": "unknown", **hidden}) == ""
