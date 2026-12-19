"""Two plans on a photocopy must stay distinguishable without a color legend."""
from xml.etree import ElementTree as ET

from src.lms_agents.tools.math_figures import math_visual_issues
from src.lms_agents.tools.visual_images import drawing_description
from src.lms_agents.tools.visual_renderer import _render_coordinate_grid

GRID = dict(type="coordinate_grid", x_min=0, x_max=6, y_min=0, y_max=14,
            show_axis_labels=True, size="large",
            lines=[{"from": [0, 6], "to": [6, 12]},
                   {"from": [0, 2], "to": [6, 14], "style": "dashed"}])


def _segments(grid):
    svg = ET.fromstring(_render_coordinate_grid(grid))
    return [e for e in svg.findall("{*}line") if e.get("stroke-width") == "2.5"]


def test_compared_segments_have_distinct_printed_and_spoken_patterns():
    first, second = _segments(GRID)
    assert not first.get("stroke-dasharray")
    assert second.get("stroke-dasharray") and first.get("stroke") != second.get("stroke")
    assert first.get("x1") == second.get("x1") and first.get("x2") == second.get("x2")
    description = drawing_description(GRID)
    assert "Solid segment from column line 1, row line 9" in description
    assert "Dashed segment from column line 1, row line 13" in description
    assert "Dashed line at" not in description


def test_projection_enlarges_tick_labels_and_keeps_the_same_numbered_lines():
    graph = dict(GRID, tick_size="large")
    svg = ET.fromstring(_render_coordinate_grid(graph))
    ticks = [e for e in svg.findall("{*}text") if e.get("font-size") == "22"]
    assert [e.text for e in ticks if e.get("text-anchor") == "middle"] == ["0", "2", "4", "6"]
    assert "14 on line 1" in drawing_description(graph)
    assert "2 on line 13" in drawing_description(graph)
    assert all(float(t.get("y")) < int(svg.get("height")) for t in ticks)
    assert [s.attrib for s in _segments(graph)] == [s.attrib for s in _segments(GRID)]


def test_private_pattern_does_not_disclose_an_answer():
    student = {**GRID, "lines": GRID["lines"][:1], "answer_lines": GRID["lines"][1:]}
    assert len(_segments(student)) == 1
    assert "ashed" not in drawing_description({**student, "reveal": True})
    assert _segments({**student, "reveal": True})[-1].get("stroke-dasharray")


def test_unrecognized_style_cannot_supply_svg_attributes():
    bad = {**GRID, "lines": [{**GRID["lines"][0], "style": 'dashed" id="bad'}]}
    assert "bad" not in _render_coordinate_grid(bad)
    assert math_visual_issues({"questions": [{"visual": bad}]})
    assert not math_visual_issues({"questions": [{"visual": GRID}]})


def test_y_intercepts_leave_the_tick_numbers_legible_in_both_copies():
    for field in ("points", "answer_points"):
        spec = {**GRID, field: [[0, 2], [0, 6]], "reveal": field == "answer_points"}
        svg = ET.fromstring(_render_coordinate_grid(spec))
        for dot in svg.findall("{*}circle"):
            labels = [t for t in svg.findall("{*}text") if t.text in {"2", "6"}
                      and abs(float(t.get("y")) - 3 - float(dot.get("cy"))) < .11]
            assert len(labels) == 1
            assert float(labels[0].get("x")) + float(dot.get("r")) + 2 <= float(dot.get("cx"))
