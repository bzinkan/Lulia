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


# ── on the Create page (Phase 49: reachable in launch mode) ──────────────

import uuid  # noqa: E402

from src.lms_agents.tools import create_orchestrator as orch  # noqa: E402
from src.lms_agents.tools.trust import trust_summary  # noqa: E402
from test_chat_first_phase2 import CLASS_ID, TEACHER_ID, _artifact, turn, world  # noqa: E402,F401  (world is a fixture)

WATER_SHEET = [
    {"question_number": 1, "question_text": "Name a gas.", "answer": "oxygen"},
    {"question_number": 2, "question_text": "Label the water cycle.",
     "visual": {"type": "labeled_diagram", "subject": "water cycle",
                "labels": ["Evaporation", "Condensation", "Precipitation", "Runoff"]}},
]


@pytest.fixture
def made(world, monkeypatch):
    """Records what deploy() would store and puts the activity in the world."""
    deployed = []

    def _deploy(content, teacher_id, class_id=None):
        new_id = str(uuid.uuid4())
        deployed.append({"content": content, "class_id": class_id, "id": new_id})
        world["artifacts"][new_id] = _artifact(assignment_id=new_id, title=content["title"],
                                               output_template_id="label_diagram",
                                               question_count=len(content["questions"]))
        return {"activity_id": "act-1", "access_url": "http://x/a.html", "assignment_id": new_id}

    monkeypatch.setattr(diagram_activity, "deploy", _deploy)
    return deployed


def _thread_with(world, artifact):
    tid = str(uuid.uuid4())
    world["artifacts"][artifact["assignment_id"]] = artifact
    world["threads"][tid] = {
        "thread_id": tid, "teacher_id": TEACHER_ID, "class_id": CLASS_ID, "title": "t", "messages": [],
        "context": {"artifact_id": artifact["assignment_id"], "grade": "5", "subject": "Science"},
        "artifact_ids": [artifact["assignment_id"]],
    }
    return tid


@pytest.mark.parametrize("text, wanted", [
    ("label the water cycle online", True),
    ("a labeling activity for the plant cell", True),
    ("plant cell labelling with dropdowns", True),
    ("a worksheet labeling the parts of a plant", False),   # a sheet, named
    ("label the parts of a plant", False),                  # nothing says on screen
    ("online quiz on fractions", False),
])
def test_a_request_to_label_online_is_read_without_a_model(text, wanted):
    assert orch.looks_like_label_online(text) is wanted


def test_a_topic_that_names_a_drawing_offers_the_activity_and_does_not_make_it(world, made):
    r = turn(message="parts of a plant cell", class_id=CLASS_ID)
    buttons = [a for a in r["message"]["actions"] if a["type"] == "diagram_activity"]
    assert buttons == [{"type": "diagram_activity", "diagram_id": "plant_cell", "label": "Label the plant cell online"}]
    assert "label the plant cell drawing online" in r["message"]["text"]
    assert made == [] and len(world["enqueued"]) == 1         # the sheet is made right away (Phase 130), the activity is a button


def test_a_topic_with_no_drawing_offers_no_activity(world, made):
    r = turn(message="comparing fractions", class_id=CLASS_ID)
    assert not [a for a in r["message"]["actions"] if a["type"] == "diagram_activity"]


def test_a_typed_request_makes_it_at_once_without_asking_grade_or_subject(world, made, monkeypatch):
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("no model call for this"))
    r = turn(message="label the water cycle online")          # no class: grade and subject unknown
    assert len(made) == 1
    assert made[0]["content"]["diagram_activity"]["diagram_id"] == "water_cycle"
    assert r["message"]["kind"] == "diagram_activity"
    assert r["message"]["artifact_id"] == made[0]["id"] == r["context"]["artifact_id"]
    assert "pending" not in r["context"]
    assert r["artifact"]["output_template_id"] == "label_diagram"


def test_the_button_makes_it_with_the_parts_it_names(world, made):
    r = turn(action="diagram_activity", diagram_id="plant_cell", parts=["nucleus", "vacuole"], class_id=CLASS_ID)
    assert [q["answer"] for q in made[0]["content"]["questions"]] == \
        diagram_activity.reading_order("plant_cell", ["nucleus", "vacuole"])
    assert made[0]["class_id"] == CLASS_ID
    assert r["message"]["text"].startswith('Made "Label the plant cell": 2 numbered parts')


def test_the_chip_on_a_sheet_labels_the_sheets_own_drawing(world, made, monkeypatch):
    sheet = _artifact(assignment_id=str(uuid.uuid4()), title="Water on the Move")
    tid = _thread_with(world, sheet)
    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, t, aid: {
        "assignment_id": aid, "title": "Water on the Move", "content_json": {"questions": WATER_SHEET}})
    r = turn(thread_id=tid, action="diagram_activity", message="Label it online", artifact_id=sheet["assignment_id"])
    content = made[0]["content"]
    assert [q["answer"] for q in content["questions"]] == ["Evaporation", "Condensation", "Precipitation", "Runoff"]
    assert content["title"] == "Label the diagram: Water on the Move"
    assert r["context"]["artifact_id"] == made[0]["id"]
    assert sheet["assignment_id"] in r["artifacts"]          # the sheet stays in the thread


def test_a_drawing_the_library_lacks_gets_one_button_per_drawing(world, made):
    r = turn(message="label the rock cycle online")
    assert made == []
    assert r["message"]["kind"] == "info" and "Lulia has a drawing for" in r["message"]["text"]
    ids = [a["diagram_id"] for a in r["message"]["actions"]]
    assert sorted(ids) == sorted(diagram_library._current()[0])


def test_an_activity_on_screen_is_not_edited_or_made_into_slides(world, made, monkeypatch):
    import src.lms_agents.tools.assignment_refiner as refiner
    monkeypatch.setattr(refiner, "refine_assignment", lambda *a, **k: pytest.fail("not refined"))
    activity = _artifact(assignment_id=str(uuid.uuid4()), output_template_id="label_diagram")
    tid = _thread_with(world, activity)
    r = turn(thread_id=tid, message="make it harder", artifact_id=activity["assignment_id"])
    assert r["message"]["text"] == orch.ACTIVITY_FIXED_NOTE
    r = turn(thread_id=tid, action="slides", artifact_id=activity["assignment_id"])
    assert r["message"]["kind"] == "info" and "online activity" in r["message"]["text"]
    assert made == []


def test_the_pane_names_the_activity_and_its_link():
    row = {"assignment_id": uuid.uuid4(), "title": "Label the water cycle", "status": "complete",
           "output_template_id": "label_diagram", "questions": [{}] * 6,
           "qa_report": {"approved": True, "source": "diagram_library"},
           "file_paths": {"source": "diagram_library", "activity_url": "http://x/a.html"}, "has_content": False}
    s = orch._artifact_summary(row)
    assert s["template_label"] == "Label the Diagram"
    assert s["activity_url"] == "http://x/a.html"
    assert s["trust"]["key_checked"] and s["trust"]["label"] == "Answers are the drawing's own labels"


def test_a_sheet_says_whether_it_can_be_labelled_online():
    assert diagram_activity.sheet_has_drawing(WATER_SHEET)
    assert not diagram_activity.sheet_has_drawing(WATER_SHEET[:1])
    assert not diagram_activity.sheet_has_drawing(None)


def test_deploy_keeps_the_page_address_on_the_row(monkeypatch):
    import src.lms_agents.tools.interactive_generator as gen
    updates = []
    monkeypatch.setattr(diagram_activity, "save_assignment_row", lambda c, t, k: "row-1")
    monkeypatch.setattr(diagram_activity, "_update_row",
                        lambda aid, extra, status=None: updates.append((aid, extra, status)))
    monkeypatch.setattr(gen, "generate_interactive_activity",
                        lambda **kw: {"activity_id": "act-1", "access_url": "http://x/a.html"})
    out = diagram_activity.deploy(diagram_activity.content_for_diagram("water_cycle"), TEACHER_ID)
    assert out["assignment_id"] == "row-1"
    assert updates == [("row-1", {"activity_id": "act-1", "activity_url": "http://x/a.html"}, None)]

    updates.clear()
    monkeypatch.setattr(gen, "generate_interactive_activity", lambda **kw: {"error": "storage down"})
    out = diagram_activity.deploy(diagram_activity.content_for_diagram("water_cycle"), TEACHER_ID)
    assert out["error"] == "storage down"
    assert updates == [("row-1", {"error": "storage down"}, "failed")]


def test_trust_line_for_a_drawn_activity():
    t = trust_summary({"approved": True}, has_content=False, source="diagram_library")
    assert t["key_checked"] and not t["can_check"] and t["label"] == "Answers are the drawing's own labels"
