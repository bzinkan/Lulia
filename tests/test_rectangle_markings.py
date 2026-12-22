"""Optional cues on exact unit grids must survive through print and both Office formats."""
from copy import deepcopy
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from src.lms_agents.tools import assignment_docx, rectangle_grid, student_slides, template_renderer, visual_images
from tests.test_unit_grid_authoring import order, prepare, task


def _grid(**flags):
    content = task("Use Gate's grid.", visual=dict(type="rectangle_grid", name="Gate", **flags))
    assert not prepare(order(), content)
    return content["questions"][0]["visual"]


def _svg(v):
    root = ET.fromstring(rectangle_grid.svg(v))
    assert root.get("aria-label") == visual_images.drawing_description(v)
    return root


@pytest.mark.parametrize("kind", ["worksheet", "warm_up", "exit_ticket", "quiz_test"])
@pytest.mark.parametrize("flags, cue", [
    ({"unmarked": True}, "grid is unmarked"),
    ({"edge_bracket": True, "edge_dots": True}, "bracket spans the first top interval"),
    ({"boundary_arrows": True}, "Arrows point right"),
])
def test_markings_print_on_the_right_question_without_a_solution(kind, flags, cue):
    work = order(kind)
    content = task("On Gate's grid, how many intervals fit across the top?",
                   visual=dict(type="rectangle_grid", name="Gate", rows=8, columns=9,
                               answer="Secret", **flags))
    assert not prepare(work, content)
    before = deepcopy(content)
    assert not prepare(work, content) and content == before
    v = content["questions"][0]["visual"]
    assert (v["rows"], v["columns"]) == (3, 5)
    description = _svg(v).get("aria-label")
    assert cue in description and "4 horizontal and 6 vertical lines" in description
    assert "5 columns" not in description and "3 rows" not in description
    for teacher in (False, True):
        page = template_renderer.render_template(kind, content, teacher)
        assert description in page and "Secret" not in page
        assert ("15 square meters" in page) == teacher


def test_unmarked_has_no_start_dot_on_either_grid():
    root = _svg(_grid(compare="Park", unmarked=True))
    assert len(root.findall(".//{*}rect")) == 2 and not root.findall(".//{*}circle")
    assert "Both grids are unmarked" in root.get("aria-label") and "dot" not in root.get("aria-label")


def test_one_bracket_per_grid_spans_only_one_top_interval_and_does_not_cover_dots():
    root = _svg(_grid(edge_bracket=True, edge_dots=True, compare="Park"))
    for group, cols, rows in zip(root.findall(".//{*}g"), (5, 9), (3, 7), strict=True):
        cell = int(group.find("{*}rect").get("width")) // cols
        assert len(group.findall("{*}circle")) == 2 * (cols + rows)
        _, bracket = group.findall("{*}path")
        assert bracket.get("d") == f"M0 -7V-14H{cell}V-7"


@pytest.mark.parametrize("cols, rows", [(1, 20), (20, 1), (1, 1), (5, 3), (20, 20)])
def test_direction_at_each_side_and_unique_corner_start(cols, rows):
    v = dict(type="rectangle_grid", name="Gate", rows=rows, columns=cols, boundary_arrows=True)
    root = _svg(v)
    w, h = (int(root.find(".//{*}rect").get(k)) for k in ("width", "height"))
    assert int(root.get("width")) >= w + 40 and int(root.get("height")) >= h + 64
    dot, = root.findall(".//{*}circle")
    assert dot.get("cx", "0") == dot.get("cy", "0") == "0"
    arrows = root.findall(".//{*}path")[1:]
    assert [a.get("transform") for a in arrows] == [
        f"translate({w/2},-10) rotate(0)", f"translate({w+10},{h/2}) rotate(90)",
        f"translate({w/2},{h+10}) rotate(180)", f"translate(-10,{h/2}) rotate(270)"]
    assert "top left corner" in root.get("aria-label")


@pytest.mark.parametrize("flags", [
    {"unmarked": 1}, {"edge_bracket": "yes"}, {"boundary_arrows": None},
    {"unmarked": True, "edge_dots": True}, {"unmarked": True, "edge_bracket": True},
    {"unmarked": True, "boundary_arrows": True}, {"boundary_arrows": True, "edge_dots": True},
    {"boundary_arrows": True, "edge_bracket": True},
])
def test_invalid_options_cannot_render_or_silently_lose_a_required_mark(flags):
    v = {**_grid(), **flags}
    assert rectangle_grid.describe(v) == ""
    with pytest.raises(ValueError):
        rectangle_grid.svg(v)
    assert "Question 1" in prepare(order(), task("Trace Gate.", visual=v))


def test_no_new_cues_guessed_from_prose_on_existing_drafts():
    content = task("On Gate's grid, add your own arrows and bracket to the unmarked edge.")
    assert not prepare(order(), content)
    assert content["questions"][0]["visual"] == _grid()
    assert _grid(unmarked=False, edge_bracket=False, boundary_arrows=False) == _grid()


def test_real_office_files_keep_three_distinct_drawings_and_their_public_descriptions():
    questions = []
    options = ({"edge_bracket": True, "edge_dots": True}, {"unmarked": True}, {"boundary_arrows": True})
    for n, flags in enumerate(options, 1):
        questions.append(dict(question_number=n, question_type="short_answer", points=1,
                              question_text="Describe the grid.", answer="Secret answer", visual=_grid(**flags)))
    row = dict(output_template_id="worksheet", work_order=order(),
               content_json=dict(title="Outside edges", questions=questions))
    expected = [rectangle_grid.describe(q["visual"]) for q in questions]
    assert "Dots mark the endpoints of unit intervals" in expected[0]
    before = deepcopy(row)
    with visual_images.reuse_drawings():
        docx = assignment_docx.build_docx_bytes(row)
        pptx, _ = student_slides.build_student_slides_bytes(row)
    assert row == before
    pictures = []
    for binary, prefix, tag in [(docx, "word/", "docPr"), (pptx, "ppt/", "cNvPr")]:
        with ZipFile(BytesIO(binary)) as package:
            # The slide deck can also have a JPEG on the cover.
            images = {package.read(name) for name in package.namelist()
                      if name.startswith(prefix + "media/") and name.endswith(".png")}
            assert len(images) == 3
            pictures.append(images)
            xml = [package.read(name) for name in package.namelist()
                   if (name.startswith("ppt/slides/slide") or name == "word/document.xml") and name.endswith(".xml")]
            assert b"Secret answer" not in b"".join(xml)
            labels = [p.get("descr") for part in xml for p in ET.fromstring(part).findall(".//{*}" + tag)]
            assert all(label in labels for label in expected)
    assert pictures[0] == pictures[1]
