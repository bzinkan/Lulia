"""Comparison slides use approved measurements in both editable output and classroom preview."""
from copy import deepcopy
from io import BytesIO

from pptx import Presentation
import pytest

from src.lms_agents.tools import student_slides as ss
from tests.test_slide_edits import _row


def _lesson(lines):
    row = _row()
    row["work_order"].update(subject="Math", package_mode="unit", lesson_collection={
        "record": [["Court", "Length in meters", "Width in meters"],
                   ["Willow", 8, 4], ["Cedar", 7, 5], ["Maple", 6, 3], ["Pine", 9, 2]],
        "caption": "Each square covers a square meter.", "teacher_notes": "Do not share this note."})
    row["content_json"][ss.LESSON_FIELD] = {"slides": [
        {"kind": "hook", "title": "Hidden hook", "pictures": ["Private hook"], "lines": ["A question?"]},
        {"kind": "compare", "title": "Compare the courts", "pictures": ["Private art prompt", "Private detail"],
         "lines": lines}]}
    return row


def _render(row):
    before = deepcopy(row)
    editable = {}
    markup, html_count = ss.student_slides_html(row, texts=editable)
    binary, file_count = ss.build_student_slides_bytes(row, pictures=False)
    slides = Presentation(BytesIO(binary)).slides
    assert row == before
    assert file_count == html_count == len(slides)
    native = " ".join(shape.text for slide in slides for shape in slide.shapes if shape.has_text_frame)
    for output in (markup, native):
        assert all(text not in output for text in ("Private art prompt", "Private detail", "Do not share this note."))
    return markup, native, editable, slides


def test_missing_comparison_replaced_by_grids_with_exact_common_scale():
    row = _lesson(["On Cedar, notice the whole face of a paver. A square meter measures that much surface.",
                   "On Pine, notice the cord along an edge. A meter measures that length."])
    markup, text, edits, slides = _render(row)
    for output in (markup, text):
        for fragment in ("paver", "the cord", "that length", "that much surface"):
            assert fragment not in output
        assert "Cedar   7 m by 5 m" in output and "Pine   9 m by 2 m" in output
        assert "Each square covers 1 m²" in output and "Trace only its thick top edge" in output
    assert edits["lesson:slide:1:title"] == "Compare the courts"
    assert "Trace only" not in str(edits)
    plan = ss.tutorial_plan(row["content_json"], row["work_order"])
    assert [s["layout"] for s in plan] == ["record", "grids"]
    # Confirm actual PowerPoint grid lines, including the four sides, at the shared scale.
    step = 2.32 / 5
    shapes = list(slides[2].shapes)
    for start, cols, rows in [(.6, 7, 5), (6.78, 9, 2)]:
        group = [s for s in shapes if start < s.left.inches < start + 5.95]
        vertical = [s for s in group if s.width.inches < .04 and s.height.inches > .25]
        horizontal = [s for s in group if s.height.inches < .04 and s.width.inches > .25]
        assert len(vertical) == cols + 1 and len(horizontal) == rows + 1
        for lines, attr in [(vertical, "left"), (horizontal, "top")]:
            centers = [getattr(s, attr).inches + (s.width if attr == "left" else s.height).inches / 2 for s in lines]
            assert all(b - a == pytest.approx(step, abs=.00001) for a, b in zip(centers, centers[1:]))


def test_teacher_words_keep_their_keys_and_named_positions_even_in_reverse_order():
    lines = ["Cedar, on the right, is 7 m by 5 m. Willow, on the left, is 8 m by 4 m.",
             "Notice that Cedar is shorter but wider. Both boundaries are 24 m long.",
             "Give a reason to your partner."]
    row = _lesson(lines)
    markup, text, edits, slides = _render(row)
    for n, line in enumerate(lines):
        assert edits[f"lesson:slide:1:line:{n}"] == line
        assert line in text and line in markup
    labels = {s.text: s.left for s in slides[2].shapes if s.has_text_frame}
    assert labels["Willow   8 m by 4 m"] < labels["Cedar   7 m by 5 m"]
    assert "Cedar   7 m by 5 m" not in edits.values()


def test_private_record_and_caption_never_reach_public_renderers():
    row = _lesson(["Compare the lengths for Willow and Cedar."])
    order = row["work_order"]
    order["lesson_collection"]["teacher_only"] = True
    order["lesson_collection"]["caption"] = "Private table caption"
    assert ss._record_slide(order) is None
    assert ss._comparison_grids(order, "Compare", [(0, "Willow and Cedar")], 0) is None
    markup, text, _, _ = _render(row)
    for output in (markup, text):
        assert all(v not in output for v in ("Private table caption", "Maple", "Pine", "7 m by 5 m", "Read one row"))


@pytest.mark.parametrize("lines", [
    ["Willow is on the left.", "Cedar is on the left.", "Read the measurements."],
    ["Compare Willow, Cedar and Maple."], ["Compare Willow."], ["Start with the table."],
])
def test_ambiguous_or_incomplete_names_never_trigger_guessed_measurements(lines):
    row = _lesson(lines)
    order = row["work_order"]
    assert ss._comparison_grids(order, "Compare", list(enumerate(lines)), 0) is None
    assert all(s["layout"] != "grids" for s in ss.tutorial_plan(row["content_json"], order))


def test_card_shows_the_actual_interval_and_never_requires_an_absent_start_dot():
    from pptx.enum.shapes import MSO_SHAPE

    row = _lesson(["On the grid, each cell edge is 1 meter. Count a meter when you reach the next dot."])
    intro = row["content_json"][ss.LESSON_FIELD]["slides"]
    intro[1].update(kind="idea", title="Count the spaces between dots")
    intro.append({"kind": "idea", "title": "Follow the edge", "pictures": ["Missing start scene"],
                  "lines": ["Walking each side once brings you back to the dot."]})
    markup, text, edits, slides = _render(row)
    for output in (markup, text):
        assert "Each side measures 1 m." in output
        assert "back to the starting point" in output and "back to the dot" not in output
    assert sum(s.auto_shape_type == MSO_SHAPE.OVAL for s in slides[2].shapes if s.shape_type == 1) == 4
    assert edits["lesson:slide:2:line:0"] == intro[2]["lines"][0]
    assert not any("Each side measures" in value for value in edits.values())
