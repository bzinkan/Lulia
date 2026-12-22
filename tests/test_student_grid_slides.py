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


def test_renamed_dots_slide_shows_a_single_cell_after_a_picture_cue_is_removed():
    from pptx.enum.shapes import MSO_SHAPE

    row = _lesson(["Notice the dot in the first picture.",
                   "In the next picture, notice the two dots. On a court grid, each such edge is 1 meter."])
    row["content_json"][ss.LESSON_FIELD]["slides"][1]["title"] = "A dot marks a spot. An edge is a distance."
    markup, native, edits, slides = _render(row)
    for text in (markup, native):
        assert "Each side measures 1 m." in text and "in the first picture" not in text
    assert sum(s.auto_shape_type == MSO_SHAPE.OVAL for s in slides[2].shapes if s.shape_type == 1) == 4
    assert "lesson:slide:1:line:1" in edits and "lesson:slide:1:line:0" not in edits


@pytest.mark.parametrize("line", ["Each cell edge is 1 foot.", "Is the cell edge 1 meter?",
                                  "Each cell edge is 1 meter. How many dots do you need?"])
def test_card_cannot_supply_a_conflicting_unit_or_an_answer_to_a_question(line):
    row = _lesson([line])
    row["content_json"][ss.LESSON_FIELD]["slides"][1]["title"] = "Where are the dots?"
    plan = ss.tutorial_plan(row["content_json"], row["work_order"])
    assert not any(part[5] == "dot" for page in plan for part in page["panels"])


def _paths():
    row = _lesson(["Look at the ribbon in each picture. Each path follows a length and a width.",
                   "Opposite sides of a rectangle are equal, so the paths are equally long.",
                   "Together the paths cover the boundary. Double the length plus width to find the perimeter."])
    pages = row["content_json"][ss.LESSON_FIELD]["slides"]
    pages[1]["title"] = "Compare two paths between corners"
    pages.append(dict(kind="idea", title="Finish where you started", pictures=["Private art prompt"],
                      lines=["Notice where the ribbon ends meet. The ribbon follows the boundary without a gap.",
                             "Its length is the perimeter: the distance once around the court."]))
    return row


def test_native_ribbon_and_complementary_paths_are_visible_but_unmeasured():
    from pptx.enum.shapes import MSO_SHAPE

    row = _paths()
    markup, native, edits, slides = _render(row)
    for text in (markup, native):
        assert "Path A" in text and "Path B" in text and "Ribbon" in text
        assert text.count("2 × (length + width)") == 1
    assert "Path A" not in edits.values() and "Ribbon" not in edits.values()
    assert edits["lesson:slide:1:line:2"].startswith("Together")
    for page, expected in [(slides[2], 4), (slides[3], 1)]:
        circles = [s for s in page.shapes if s.shape_type == 1 and s.auto_shape_type == MSO_SHAPE.OVAL]
        assert len(circles) == expected
        assert not any(" m" in s.text and any(c.isdigit() for c in s.text)
                       for s in page.shapes if s.has_text_frame)
    plan = ss.tutorial_plan(row["content_json"], row["work_order"])
    routes = [p for p in plan[1]["panels"] if p[4] == ss.CORAL]
    assert len(routes) == 4
    # Path A joins the lower left and upper right along the bottom and right. B uses the other two sides.
    assert routes[0][1] > routes[1][1] and routes[1][0] > routes[0][0]
    assert routes[2][:2] == routes[3][:2]
    assert len([p for p in plan[2]["panels"] if p[4] == ss.CORAL]) == 4


def test_path_diagram_does_not_answer_a_student_question_or_supply_an_untaught_formula():
    row = _paths()
    page = row["content_json"][ss.LESSON_FIELD]["slides"][1]
    page["lines"][-1] = "Together the paths cover the boundary. How can we find the perimeter?"
    markup, text, _, _ = _render(row)
    assert all("Path A" not in x and "2 ×" not in x for x in (markup, text))
    page["lines"][-1] = "Together the paths cover the boundary."
    markup, text, _, _ = _render(row)
    assert all("Path A" in x and "2 ×" not in x for x in (markup, text))


def test_generic_diagram_never_supplies_a_named_route_or_relies_on_private_measurements():
    row = _paths()
    page = row["content_json"][ss.LESSON_FIELD]["slides"][1]
    page["title"] += " on Willow"
    _, text, _, _ = _render(row)
    assert "Path A" not in text
    row["work_order"]["lesson_collection"]["teacher_only"] = True
    assert not any(p.get("layout") == "record" or any(part[5] == "dot" for part in p["panels"])
                   for p in ss.tutorial_plan(row["content_json"], row["work_order"]))
