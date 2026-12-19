"""Exact named grids use the same measurements in planning, the page and review."""
from xml.etree import ElementTree as ET

import pytest

from src.lms_agents.tools import lesson_tables, rectangle_grid, unit_author, visual_images, visual_renderer


def order():
    return {"package_mode": "unit", "subject": "Math", "output_template_id": "warm_up",
            "lesson_collection": {"record": [["Site", "Width in meters", "Length in meters"],
                                               ["Gate", 3, 5], ["Park", 7, 9]]}}


def test_only_approved_dimensions_are_drawn_or_described():
    work = order()
    assert "rectangle_grid" in unit_author.instructions(work)
    content = {"questions": [{"question_text": "Trace the boundary.",
                              "visual": {"type": "rectangle_grid", "name": " gate ", "rows": 12, "columns": 4,
                                         "label": "Private", "reveal": True}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    picture = content["questions"][0]["visual"]
    assert not lesson_tables.issue(work, content)
    assert picture == dict(type="rectangle_grid", rows=3, columns=5, unit="m", name="Gate")
    rendered = visual_renderer.render_visual(picture)
    desc = visual_images.drawing_description(picture)
    assert "5 columns and 3 rows" in desc and "dot" in desc
    assert all(s not in rendered + desc for s in ("Private", "15 square", "16 meters"))
    root = ET.fromstring(rectangle_grid.svg(picture))
    rect = root.find(".//{*}rect")
    assert 3 * int(rect.get("width")) == 5 * int(rect.get("height"))
    assert len(root.findall(".//{*}circle")) == 1
    path = root.find(".//{*}path").get("d")
    assert path.count("V") == 4 and path.count("H") == 2
    picture["columns"] = 4
    assert "exactly matching" in lesson_tables.issue(work, content)


@pytest.mark.parametrize("name", ["Unlisted", 14, None, "Gate and Park"])
def test_no_invented_grid(name):
    work = order()
    content = {"questions": [{"visual": {"type": "rectangle_grid", "name": name}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    assert "Question 1" in lesson_tables.issue(work, content)


@pytest.mark.parametrize("drawing", ["●━━━┯━━━┓", "□" * 3, "+--+"])
def test_text_art_in_a_measured_diagram_stops_generation(drawing):
    work = order()
    content = {"questions": [{"question_text": "Each gap is one meter.\n" + drawing}]}
    assert "typed drawing" in lesson_tables.issue(work, content)
    work["lesson_collection"]["record"] = [["Tree", "Count"], ["Green", 1]]
    assert lesson_tables.issue(work, content) is None


def test_two_gardens_use_one_scale_and_describe_each_approved_row():
    work = order()
    content = {"questions": [{"visual": {"type": "rectangle_grid", "name": "Gate", "compare": " park ",
                                         "other_columns": 3, "other_rows": 12, "answer": "private"}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    picture = content["questions"][0]["visual"]
    assert (picture["compare"], picture["other_columns"], picture["other_rows"]) == ("Park", 9, 7)
    assert not lesson_tables.issue(work, content)
    root = ET.fromstring(rectangle_grid.svg(picture))
    assert [t.text for t in root.findall(".//{*}text")] == ["Gate", "Park"]
    left, right = root.findall(".//{*}rect")
    cell = int(left.get("width")) // 5
    assert int(left.get("height")) == 3 * cell
    assert int(right.get("width")) == 9 * cell
    assert int(right.get("height")) == 7 * cell
    assert len(root.findall(".//{*}circle")) == 2
    cue = visual_images.drawing_description(picture)
    assert cue == root.get("aria-label") and "same scale" in cue and "9 columns and 7 rows" in cue
    assert "private" not in visual_renderer.render_visual(picture)
    picture["other_columns"] = 8
    assert "exactly matching" in lesson_tables.issue(work, content)


@pytest.mark.parametrize("compare", [" gate ", "Unlisted", "", 5, None])
def test_comparison_never_degrades_to_one_rectangle(compare):
    work = order()
    content = {"questions": [{"visual": {"type": "rectangle_grid", "name": "Gate", "compare": compare}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    assert "Question 1" in lesson_tables.issue(work, content)


def test_boundary_dots_define_five_horizontal_and_three_vertical_intervals():
    work = order()
    content = {"questions": [{"visual": {"type": "rectangle_grid", "name": "Gate", "edge_dots": True}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    assert not lesson_tables.issue(work, content)
    picture = content["questions"][0]["visual"]
    root = ET.fromstring(rectangle_grid.svg(picture))
    rect = root.find(".//{*}rect")
    cell = int(rect.get("width")) // 5
    points = [(int(p.get("cx")), int(p.get("cy"))) for p in root.findall(".//{*}circle")]
    assert len(points) == 16
    assert set(points) == {(x * cell, y * cell) for x in range(6) for y in range(4)
                           if x in (0, 5) or y in (0, 3)}
    cue = visual_images.drawing_description(picture)
    assert "Dots mark the endpoints of unit intervals" in cue and "top left" not in cue
    picture["edge_dots"] = 1
    assert "exactly matching" in lesson_tables.issue(work, content)


@pytest.mark.parametrize("task", ["How many rows does Gate need?", "Count the rows of tiles.",
                                 "Find the number of complete rows."])
def test_count_rows_describes_visible_lines_without_counting_the_intervals(task):
    work = order()
    content = {"questions": [{"question_text": task, "visual": {"type": "rectangle_grid", "name": "Gate"}}]}
    rectangle_grid.bind(work["lesson_collection"], content)
    picture = content["questions"][0]["visual"]
    assert picture["count_rows"] is True
    assert not lesson_tables.issue(work, content)
    desc = visual_images.drawing_description(picture)
    assert "4 horizontal and 6 vertical lines including the outside edges." in desc
    assert "3 rows" not in desc and "5 columns" not in desc and "top left" in desc
    root = ET.fromstring(rectangle_grid.svg(picture))
    assert root.get("aria-label") == desc
    lines = root.find(".//{*}path").get("d")
    assert lines.count("H") + 2 == 4 and lines.count("V") + 2 == 6


def test_explicit_count_rows_preserves_both_names_and_the_boundary_style():
    work = order()
    q = {"question_text": "What is the partner's mistake?",
         "visual": {"type": "rectangle_grid", "name": "Gate", "compare": "Park",
                    "edge_dots": True, "count_rows": True}}
    content = {"questions": [q]}
    rectangle_grid.bind(work["lesson_collection"], content)
    assert not lesson_tables.issue(work, content)
    desc = rectangle_grid.describe(q["visual"])
    assert "4 horizontal and 6 vertical lines" in desc and "8 horizontal and 10 vertical lines" in desc
    assert "3 rows" not in desc and "7 rows" not in desc
    assert desc.index("Gate") < desc.index("Park") and "Dots mark" in desc
    q["visual"]["count_rows"] = 1
    assert "exactly matching" in lesson_tables.issue(work, content)
