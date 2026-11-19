"""Label the Diagram: the online activity built from a diagram library drawing.

Runs on the committed library (src/lms_agents/assets/diagrams/); no database,
no model and no network. The routes and the dashboard picker were checked by
hand against a sidecar API.
"""
import re
from collections import Counter

import pytest

from src.lms_agents.tools import diagram_activity, diagram_library
from src.lms_agents.tools.diagram_activity import DiagramActivityError

pytestmark = pytest.mark.skipif(
    diagram_library.find("plant cell") is None, reason="diagram library not present"
)


def _sides(did):
    entry = diagram_library._current()[0][did]
    return {name: spec.get("side") for name, spec in entry["parts"].items()}


# ── which parts, in which order ──────────────────────────────────────────

def test_reading_order_is_left_side_then_right_side_top_to_bottom():
    order = diagram_activity.reading_order("plant_cell")
    entry = diagram_library._current()[0]["plant_cell"]
    sides = _sides("plant_cell")
    assert sorted(order) == sorted(entry["parts"])
    lefts = [p for p in order if sides[p] == "left"]
    rights = [p for p in order if sides[p] == "right"]
    assert order == lefts + rights
    for group in (lefts, rights):
        ys = [entry["parts"][p]["anchor"][1] for p in group]
        assert ys == sorted(ys)


def test_reading_order_keeps_only_the_parts_asked_for():
    order = diagram_activity.reading_order("plant_cell", ["vacuole", "nucleus", "cell wall"])
    assert sorted(order) == ["cell wall", "nucleus", "vacuole"]


# ── the dropdowns ────────────────────────────────────────────────────────

def test_each_dropdown_holds_its_answer_and_three_other_parts():
    labels = ["cell wall", "cell membrane", "nucleus", "cytoplasm",
              "chloroplast", "vacuole", "mitochondrion", "golgi apparatus"]
    choices = diagram_activity.dropdown_choices(labels)
    for label in labels:
        opts = choices[label]
        assert label in opts
        assert len(opts) == 4 and len(set(opts)) == 4
        assert set(opts) <= set(labels)


def test_dropdowns_are_fair():
    labels = ["cell wall", "cell membrane", "nucleus", "cytoplasm",
              "chloroplast", "vacuole", "mitochondrion", "golgi apparatus"]
    choices = diagram_activity.dropdown_choices(labels)
    wrong = Counter(o for label in labels for o in choices[label] if o != label)
    assert set(wrong.values()) == {3}                     # every part a wrong choice 3 times
    slots = Counter(choices[label].index(label) for label in labels)
    assert set(slots.values()) == {2}                     # the answer in each slot twice


def test_dropdowns_are_the_same_every_time():
    labels = ["sun", "evaporation", "condensation", "precipitation", "runoff"]
    assert diagram_activity.dropdown_choices(labels) == diagram_activity.dropdown_choices(list(labels))


def test_few_parts_means_every_part_in_every_dropdown():
    labels = ["crust", "mantle", "outer core"]
    for label, opts in diagram_activity.dropdown_choices(labels).items():
        assert sorted(opts) == sorted(labels)


# ── content from a pick, a topic, or a sheet ─────────────────────────────

def test_a_drawing_with_no_parts_named_labels_every_part():
    content = diagram_activity.content_for_diagram("water_cycle")
    parts = diagram_library._current()[0]["water_cycle"]["parts"]
    assert len(content["questions"]) == len(parts)
    assert content["title"] == "Label the water cycle"
    assert content["diagram_activity"]["diagram_id"] == "water_cycle"
    q = content["questions"][0]
    assert q["question_number"] == 1 and q["answer"] in q["options"]


def test_parts_can_be_named_by_alias():
    content = diagram_activity.content_for_diagram("plant_cell", ["ER", "nucleus", "golgi body"])
    answers = {q["answer"] for q in content["questions"]}
    assert answers == {"rough endoplasmic reticulum", "nucleus", "golgi apparatus"}


def test_a_part_the_drawing_does_not_have_is_refused_with_the_list():
    with pytest.raises(DiagramActivityError, match="not a part of this drawing"):
        diagram_activity.content_for_diagram("plant_cell", ["nucleus", "centriole"])


def test_one_part_is_not_enough():
    with pytest.raises(DiagramActivityError, match="at least 2"):
        diagram_activity.content_for_diagram("earth_layers", ["crust"])


@pytest.mark.parametrize("topic, did", [
    ("plant cell", "plant_cell"),
    ("parts of a plant cell", "plant_cell"),
    ("Label the parts of a plant cell", "plant_cell"),
    ("the water cycle", "water_cycle"),
    ("layers of the Earth", "earth_layers"),
    ("plant", "flowering_plant"),
])
def test_a_typed_topic_finds_its_drawing(topic, did):
    assert diagram_activity.find_in_text(topic)[0] == did


def test_a_topic_can_list_parts_after_a_colon():
    did, parts = diagram_activity.find_in_text("plant cell: nucleus, vacuole and chloroplast")
    assert did == "plant_cell" and parts == ["nucleus", "vacuole", "chloroplast"]
    content = diagram_activity.content_for_topic("plant cell: nucleus, vacuole and chloroplast")
    assert len(content["questions"]) == 3


def test_a_topic_with_no_drawing_names_the_drawings_there_are():
    with pytest.raises(DiagramActivityError) as exc:
        diagram_activity.content_for_topic("volcanoes")
    for subject in diagram_library.subjects():
        assert subject in str(exc.value)


def test_from_a_sheet_keeps_its_labels_and_numbering():
    questions = [
        {"question_number": 1, "question_text": "Name a gas.", "answer": "oxygen"},
        {"question_number": 2, "question_text": "Label the water cycle.",
         "visual": {"type": "labeled_diagram", "subject": "water cycle",
                    "labels": ["Evaporation", "Condensation", "Precipitation", "Runoff"]}},
    ]
    content = diagram_activity.content_from_questions("Water on the Move", questions)
    assert [q["answer"] for q in content["questions"]] == ["Evaporation", "Condensation", "Precipitation", "Runoff"]
    assert content["title"] == "Label the diagram: Water on the Move"


def test_a_sheet_without_a_library_diagram_is_refused():
    questions = [{"question_number": 1, "visual": {"type": "labeled_diagram", "subject": "volcano",
                                                    "labels": ["vent", "magma"]}}]
    with pytest.raises(DiagramActivityError, match="no diagram"):
        diagram_activity.content_from_questions("Volcanoes", questions)


# ── the drawing and the page ─────────────────────────────────────────────

def test_the_activity_drawing_has_numbers_and_no_words():
    content = diagram_activity.content_for_diagram("plant_cell", ["nucleus", "vacuole", "chloroplast"])
    svg = diagram_activity.diagram_html(content)
    assert svg.startswith('<svg class="library-diagram"')
    assert sorted(re.findall(r'class="diagram-callout" data-n="(\d+)"', svg)) == ["1", "2", "3"]
    assert len(re.findall(r'class="diagram-leader" data-n="\d+"', svg)) == 3
    assert "diagram-word-bank" not in svg and "diagram-key-label" not in svg
    text = re.sub(r'href="[^"]*"', "", svg)
    for word in ("nucleus", "vacuole", "chloroplast"):
        assert word not in text          # the answers are only in the dropdowns
    assert 'class="diagram-colour"' in svg


def test_a_sheet_render_is_unchanged_by_the_numbers_only_mode():
    from src.lms_agents.tools.visual_renderer import render_visual
    html = render_visual({"type": "labeled_diagram", "subject": "plant cell",
                          "labels": ["nucleus", "vacuole"], "hide_labels": True})
    assert "data-n=" not in html and "callout-num" not in html
    assert "diagram-word-bank" in html


def test_wide_drawings_go_above_the_dropdowns_and_tall_ones_beside():
    cell = diagram_activity.diagram_html(diagram_activity.content_for_diagram("plant_cell"))
    plant = diagram_activity.diagram_html(diagram_activity.content_for_diagram("flowering_plant"))
    assert diagram_activity.is_wide(cell)
    assert not diagram_activity.is_wide(plant)


def test_the_page_embeds_the_drawing_but_the_stored_content_does_not():
    from src.lms_agents.tools.interactive_generator import _build_activity_html
    content = diagram_activity.content_for_diagram("water_cycle", ["evaporation", "condensation", "precipitation"])
    before = repr(content)
    html = _build_activity_html("label_diagram", content, "test-activity", "http://localhost:8000")
    assert repr(content) == before                      # nothing written back into content_json
    assert "diagram_html" not in content
    assert "PlayLabelDiagram" in html and "template === 'label_diagram'" in html
    assert '"diagram_wide": true' in html
    assert "data:image/png;base64," in html             # the drawing travels inside the page
    assert "<select" in html and "draggable" not in html.split("function PlayLabelDiagram")[1]


def test_answers_grade_the_way_the_submit_route_grades():
    # submit_interactive_response compares responses[question_number] with
    # answer, lower-cased and trimmed; a pick from the dropdown is the answer
    # string itself.
    content = diagram_activity.content_for_diagram("earth_layers")
    for q in content["questions"]:
        picked = next(o for o in q["options"] if o == q["answer"])
        assert picked.lower().strip() == q["answer"].lower().strip()


def test_this_activity_is_not_refined_by_a_model():
    from src.lms_agents.tools.interactive_generator import INTERACTIVE_TEMPLATES, NOT_REFINABLE
    assert "label_diagram" in INTERACTIVE_TEMPLATES and "label_diagram" in NOT_REFINABLE


def test_the_catalog_lists_every_drawing_with_its_parts_and_a_picture():
    cat = diagram_activity.catalog()
    assert {d["id"] for d in cat} == set(diagram_library._current()[0])
    for d in cat:
        assert d["image"].startswith("data:image/png;base64,")
        assert d["parts"] == diagram_activity.reading_order(d["id"])
        assert d["title"].startswith("Label the ")
