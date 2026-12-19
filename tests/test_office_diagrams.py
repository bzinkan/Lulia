"""Office diagrams describe public marks, including blanks and axes, not hidden constructions."""
import io

from docx import Document

from src.lms_agents.tools import assignment_docx, assignment_pptx, mermaid_renderer, student_slides
from src.lms_agents.tools.visual_images import drawing_description as describe
from src.lms_agents.tools.visual_renderer import supported_shapes
from tests.test_classroom_slide_layout import NOTE, lesson
from tests.test_office_descriptions import descriptions


GRID = {
    "type": "coordinate_plane", "x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2,
    "points": [{"x": 1, "y": -1, "label": "J"}], "lines": [{"from": [0, 0], "to": [1, -1]}],
    "answer_points": [{"x": 1, "y": 1, "label": "PRIVATE"}],
    "answer_lines": [{"from": [1, 1], "to": [1, -1]}],
    "answer_functions": [{"family": "linear", "m": 1, "b": 0, "relation": ">"}],
}
SHAPES = {"type": "shape_row", "shapes": ["square", {"shape": "cone", "size": "small"}, "?"], "letters": True}
CYCLE = {"type": "cycle_diagram", "stages": ["Cloud", "PRIVATE", "Stream"], "blanks": [1]}
ANGLE = {"type": "angle", "degrees": 37, "measure_label": "?"}


def test_docx_and_both_pptx_paths_describe_the_student_drawing(monkeypatch):
    monkeypatch.setattr(mermaid_renderer, "enabled", lambda: False)
    tasks = [("Plot a point.", GRID), ("Complete the pattern.", SHAPES),
             ("Fill the missing stage.", CYCLE), ("Estimate the angle.", ANGLE)]
    row, deck = lesson(), lesson(True)
    for sample in (row, deck):
        sample["content_json"]["questions"] = [
            {"question_number": n, "question_text": prompt, "answer": "PRIVATE KEY",
             "visual": {**v, "notes": "PRIVATE NOTES", "alt": "PRIVATE ALT"}}
            for n, (prompt, v) in enumerate(tasks, 1)
        ]
    doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    word = [pic._inline.docPr.get("descr", "") for pic in doc.inline_shapes]
    student = descriptions(student_slides.build_student_slides_bytes(row)[0])
    teaching = descriptions(assignment_pptx.build_editable_pptx_bytes(deck, "student")[0])
    for group in (word, student, teaching):
        text = "\n".join(group)
        assert "Dot J at column line 4, row line 4" in text
        assert "C. Dashed box with a question mark" in text
        assert "Cloud then blank then Stream" in text
        assert "A curved arc. Printed label, ?" in text
        assert all(word not in text for word in ["PRIVATE", NOTE, "square", "cone", "37°", "Dashed plot"])


def test_grid_positions_follow_visible_ticks_and_never_use_the_solution_layer():
    text = describe({**GRID, "reveal": True})
    assert "Printed x labels, -2, -1, 0, 1, 2" in text and "Axis at row line 3" in text
    assert "Printed y labels, -2 on line 5, -1 on line 4, 1 on line 2, 2 on line 1." in text
    assert "Segment from column line 3, row line 3 to column line 4, row line 4" in text
    assert text.count("Segment") == text.count("Dot") == 1
    assert "(1, -1)" not in text and "PRIVATE" not in text and "plot" not in text
    graph = describe({**GRID, "type": "coordinate_grid", "show_axis_labels": False,
                      "points": [[0.5, 1]], "functions": GRID["answer_functions"]})
    assert "Dot at column line between 3 and 4, row line 2" in graph and "Printed" not in graph
    assert "Dashed plot" in graph and "Shading above the boundary." in graph
    curve = describe({"type": "coordinate_grid", "x_min": -2, "x_max": 2, "y_min": -2, "y_max": 2,
                      "functions": [{"family": "quadratic", "a": 1, "h": 1, "k": -2}]})
    assert "column line 4, row line 5" in curve and "(1, -2)" not in curve


def test_named_constructions_describe_marks_and_labels_without_measures():
    tri = {"vertices": "ABC", "sides": [3, 4, 5], "ticks": {"AB": 1}, "side_labels": {"AB": "x"},
           "angles": [{"at": "B", "right": True}]}
    text = describe({"type": "geometry_figure", "kind": "triangles", "triangles": [tri]})
    assert "Triangle ABC" in text and "AB has 1 tick mark" in text and "AB labeled x" in text
    assert "Angle B. square corner" in text and all(n not in text for n in ["3", "4", "5", "90"])
    circle = describe({"type": "geometry_figure", "kind": "circle", "points": {"X": 172, "Y": 30},
                       "tangents": ["Y"], "arcs": [{"from": "Y", "to": "X"}], "segments": ["XY", "OX"]})
    assert "center O" in circle and "Line touches at Y" in circle and "Segment OX" in circle
    assert "short arc from Y to X" in circle and "172" not in circle and "30" not in circle
    lines = describe({"type": "geometry_figure", "kind": "lines", "segments": ["AB", "BC"],
                      "points": {"A": [-2, 0], "B": [0, 0], "C": [0, 3]},
                      "angles": [{"at": "B", "from": "A", "to": "C", "right": True}]})
    assert "Segment AB" in lines and "Angle ABC. square corner" in lines and "-2" not in lines


def test_polygon_transcribes_labels_in_order_and_keeps_missing_measures_unknown():
    text = describe({"type": "shape", "vertices": [[0, 0], [3, 0], [3, 4]],
                     "vertex_labels": ["A", "B", "C"], "angle_labels": ["n", "90°", "x"],
                     "side_labels": ["3", "4", "?"], "highlighted_side": 2})
    assert "Corner B, square corner marker, side 4, side highlighted" in text
    assert "Corner C, angle x, side ?" in text and "90" not in text and "5" not in text
    assert "37" not in describe({**ANGLE, "reveal": True})
    assert "square marker. Printed label, 90°" in describe({"type": "angle", "degrees": 90})
    assert "curved arc" not in describe({**ANGLE, "show_arc": False})


def test_shape_names_are_left_for_students_including_aliases_sizes_and_pattern_blanks():
    for name in supported_shapes():
        desc = describe({"type": "shape", "shape": name, "reveal": True})
        assert desc and name.replace("_", " ") not in desc.lower()
    text = describe({**SHAPES, "reveal": True})
    assert "A. Equal edges" in text and "B. Round base" in text and "size 1 of 2" in text
    assert "C. Dashed box" in text
    text = describe({**SHAPES, "shapes": [{"shape": "diamond", "label": "left", "rotation": 42}, "hexagon"]})
    assert "left. Equal edges" in text and "turned clockwise" in text and "B." not in text
    assert all(s not in text for s in ["42", "diamond", "rhombus", "hexagon"])


def test_ordered_diagrams_filter_empty_nodes_before_hiding_blanks_and_cap_labels():
    flow = describe({"type": "flowchart", "nodes": ["Go?", "", {"label": "PRIVATE"}, "Stay"],
                     "edges": [[0, 1, "Yes"], {"from": 0, "to": 2, "label": "No"}, [0, 4, "PRIVATE"]],
                     "blanks": ["1"], "reveal": True})
    assert "2. blank" in flow and "Arrow from 1 to 2, Yes" in flow and "Arrow from 1 to 3, No" in flow
    timeline = describe({"type": "timeline", "title": "Trip", "events": [
        {"year": 2021, "label": "Start"}, {"year": 2022, "event": "PRIVATE"}], "blanks": [1], "reveal": True})
    assert "Trip" in timeline and "2021. Start." in timeline and "2022. blank." in timeline
    concept = describe({"type": "mind_map", "topic": "Trees", "details": [
        {"name": "Leaves", "children": ["Green", {"text": "Gold"}]}, "PRIVATE"], "blanks": [1], "reveal": True})
    assert "Center, Trees" in concept and "Detail, Gold" in concept and "Branch, blank." in concept
    cycle = describe({**CYCLE, "reveal": True})
    assert "Arrow back to the first step" in cycle
    capped = describe({"type": "sequence_chart", "steps": ["A" * 60 + "PRIVATE"] * 12 + ["PRIVATE"]})
    assert "PRIVATE" not in flow + timeline + concept + cycle + capped


def test_invalid_or_hidden_drawing_metadata_cannot_become_a_transcript():
    private = {"answer": "PRIVATE"}
    for v in [{**GRID, "hide_labels": True}, {**GRID, "points": [{"x": 1, "y": 2, "label": private}]},
              {**SHAPES, "shapes": [{"shape": "cube", "label": private}]},
              {"type": "cycle", "stages": ["Rain", {"label": private}]},
              {"type": "geometry_figure", "kind": "triangles", "triangles": [private]},
              {"type": "polygon", "side_labels": private, "sides": 4}]:
        assert describe(v) == ""


def test_map_preserves_printed_features_positions_legend_and_credit_without_interpreting_them():
    text = describe({"type": "historical_map", "map_id": "federal_capitals", "feature_ids": ["PRIVATE"]})
    assert "North is up" in text and "upper right.\n1\nNew York City" in text
    assert "lower left.\n3\nWashington" in text and "from 1800" in text
    assert "Dashed lines" in text and "U.S. Senate Historical Office" in text
    assert "southwest" not in text and "PRIVATE" not in text and "-77.01" not in text
    assert describe({"type": "historical_map", "map_id": "missing"}) == ""


def test_matching_items_keep_the_word_bank_separate_from_the_tasks_and_key():
    text = describe({"type": "match_list", "items": ["Leaves", "Bark"], "choices": ["Outside", "Top"],
                     "picture": {"alt": "PRIVATE", "key": "PRIVATE"}, "answers": ["PRIVATE"]})
    assert "Choose from Outside, Top." in text and "a. Blank. Leaves\nb. Blank. Bark" in text
    assert "accompanying picture" in text and "PRIVATE" not in text


def test_picture_rows_use_printed_captions_and_pattern_repetitions_without_naming_hidden_images():
    row = {"type": "picture_row", "letters": True, "reveal": True,
           "pictures": ["cat", {"picture": "apple", "label": "middle"}, {"picture": "cat", "size": "small"}]}
    text = describe(row)
    assert "B. Picture, middle" in text and "C. Same picture as item 1, size 1 of 2" in text
    assert "cat" not in text and "apple" not in text
    captioned = describe({**row, "words": True})
    assert "Picture, cat" in captioned and "middle" in captioned and "apple" not in captioned
    assert not describe({"type": "picture", "items": [{"picture": "cat", "label": {"answer": "PRIVATE"}}]})


def test_choice_cards_follow_public_word_visibility_and_mask_nested_clocks():
    text = describe({"type": "picture_choice", "reveal": True, "letters": True,
                     "options": [{"clock": {"time": "1:35", "hands": "none", "choices": ["PRIVATE"]}},
                                 {"picture": "cat"}, "triangle", "square", "cat"]})
    assert "No short hand. No long hand." in text and "B. Picture." in text
    assert "C. Straight base" in text and "D. Equal edges" in text and "E. Same picture as item 2" in text
    assert all(word not in text for word in ["1:35", "cat", "triangle", "square", "PRIVATE"])
    assert "Picture. cat." in describe({"type": "picture_options", "options": ["cat", "bird"]})
    assert "cat.\nlarge." in describe({"type": "picture_options", "options": ["cat", "large"]})
    assert not describe({"type": "picture_choice", "options": [{"label": {"answer": "PRIVATE"}}]})
