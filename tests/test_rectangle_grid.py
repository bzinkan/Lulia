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
