"""Student-safe descriptions for the registered artwork in Office downloads.

The subject, part names and the writer's `show` field can be answers. Describe
the visible shapes instead. Pin these observations to the same manifest digest
as the weekly picker so a changed picture or anchor needs a fresh review.
"""
from __future__ import annotations

import hashlib

from src.lms_agents.tools import diagram_library, specimen_photos, week_diagrams, week_figures
from src.lms_agents.tools.visual_images import _label, drawing_description
from src.lms_agents.tools.visual_renderer import LABEL_TASK_TYPES, _AnswerKeyVisual


_DRAWINGS = {
    "earth_layers": (
        "0df4d66f8a31f3a482f775fda2040d412952de48b82a89e94c1de6fcfd0175db",
        "Three rings around a circle. From outside in, a narrow rim, a wide dotted band, "
        "a band with wavy lines and a densely dotted center.",
        {
            "crust": "The narrow rim along the outside.",
            "mantle": "The band of widely spaced dots just inside the rim.",
            "outer core": "The band of wavy lines around the center.",
            "inner core": "The small circle of closely spaced dots at the center.",
        }),
    "water_cycle": (
        "e89a7e6c4102337e96b12a3b131dbffd58bc1660629517144f447701261555f9",
        "Wavy arrows rise from water on the left. A long arrow curves right above four rounded shapes. "
        "Slanted dashes fall over peaks on the right. A stream winds back to the water.",
        {
            "sun": "The circle with rays in the upper left.",
            "evaporation": "The wavy arrows rising above the water.",
            "condensation": "The rounded shape above the rising arrows on the left.",
            "collection": "The wide pool of water at bottom left.",
            "cloud": "The rounded shape above the slanted dashes on the right.",
            "precipitation": "Slanted dashes between the rounded shape and a peak.",
            "runoff": "The stream winding downhill toward the left.",
            "mountain": "The slope under the peak on the right.",
        }),
    "flowering_plant": (
        "2aac70eab7e79579b3b28a57d6165a171e9681114b74804b6f9679b82c7c8986",
        "A tall stalk with an open bloom at the top, a smaller closed shape on the right and "
        "two pairs of broad pointed shapes. Thin lines branch out below ground.",
        {
            "flower": "The open bloom at the top.",
            "petal": "One of five broad rounded lobes, at upper right.",
            "pistil": "The tallest central stalk inside the bloom, with a smooth tip.",
            "stamen": "One of the shorter stalks with dotted tips beside the central stalk.",
            "sepal": "A small pointed flap under the bloom.",
            "bud": "The small closed oval on the upper right branch.",
            "leaf": "The broad pointed shape with branching lines at lower left.",
            "stem": "The main upright stalk just above the ground.",
            "root": "A thin branch spreading below ground.",
            "soil": "The dotted area surrounding the underground branches.",
        }),
    "plant_cell": (
        "50ef99af6b1bd6c31229a9e010c6c7080fe7d609ab0aeca10dd16f3241602e4e",
        "A rounded rectangle with a thick border. Inside are a dotted circle on the left, "
        "a large empty sac on the right, curved bands and several smaller ovals.",
        {
            "cell wall": "The thick outer border.",
            "cell membrane": "The thin line just inside the thick border.",
            "nuclear envelope": "The broken ring around the dotted circle.",
            "nucleolus": "The small solid circle inside the dotted circle.",
            "nucleus": "The large dotted circle on the left.",
            "rough endoplasmic reticulum": "The curved bands edged with dots around the circle.",
            "cytoplasm": "The space between shapes on the left.",
            "vacuole": "The large empty sac on the right.",
            "smooth endoplasmic reticulum": "The branching tube without dots near the middle.",
            "vesicle": "A small round shape beside a stack of curved bands.",
            "golgi apparatus": "The stack of curved bands near the bottom center.",
            "mitochondrion": "The oval with a folded line inside it at lower right.",
            "ribosome": "A tiny dot between two ovals near the bottom right.",
            "chloroplast": "An oval with stacks of discs at upper left.",
        }),
}


# Visible traits from the human observations in assets/specimens/manifest.json.
# Avoid specimen names, answers about internal parts and color-only cues. Check
# the photograph itself, never a writer's description, filename or storage key.
_PHOTOS = {
    "1d90e57115694e80786013b10ad7af1d51895bbcd1a9a173a9a090013a77cc99": (
        "cheek_cells",
        "Three flat cells, each with a thin, wrinkled outer edge and a darker oval. Part of another cell is at bottom right."),
    "ede5c82e5117351e646c0c2d75f57a04cee4ca71cf49367597c157bccdb27e72": (
        "onion_skin",
        "Long, brick-shaped cells packed side by side in rows like a wall. Each has a clear outline and a small round spot."),
    "87379c14c05edf5a89867f81255eeefff473ab0a4256867ea9654f86081260b9": (
        "elodea_leaf",
        "Rows of long, rectangular cells filled with small grains. Dark lines separate the cells."),
    "148b068314c58992607070261c3e45158676dd5f7d604284f2d830f4015cb300": (
        "paramecium",
        "A long slipper-shaped oval with many small grains inside. Parts of similar shapes appear at the edges."),
    "060d0ef3db188ec13aa57d9efe3b12b2816d6e97eccf6399b4cfe2b6dc110607": (
        "root_tip",
        "Box-shaped cells in rows. Dark spots form dense clumps in a few cells."),
    "65094629833197c4e1140c6620c1e1fe220f5c407b878149737c552bbec6d028": (
        "stratified_squamous",
        "Layers of cells stacked along a curved edge. Cells near the open space are flatter. Deeper cells are rounder and more crowded."),
    "8dda20ed5804589cfac44b2da8eb8ac212b2d89fa96fab8be8d8c832606f5f09": (
        "simple_squamous",
        "Flat cells seen from above fit together like paving stones. Each has a pale oval inside."),
    "9471f1d5e9e092a23104d7b1cff04b327d1e11fe3cd2c70750486e4c3529cbc2": (
        "simple_columnar",
        "One row of tall cells side by side, each with a long dark shape near its base."),
    "9e10a6ab46d3eaaa836773f6e1d46e43c86e1294cb9eb3e473ebbd82af9af561": (
        "skeletal_muscle",
        "Long straight fibers side by side, with fine stripes across each and small dark marks along their edges."),
    "3db638224be89750969205bb6ff92d1f9c97306d349eb6fd662fa170786970bb": (
        "cardiac_muscle",
        "Fibers run side by side and join or branch. Small round cells sit in narrow channels between the fibers."),
    "17555fc309c59bd348508d327808ea23ac11c4081786416ec756fd5ff950ee10": (
        "smooth_muscle",
        "Spindle-shaped cells packed tightly, each with a long, thin dark mark. No stripes are visible."),
    "9d3d51bfcd2b770f98a37a70098b6e37294335b77a4c571fd387dfb676493eb1": (
        "neuron",
        "A large central body with a dark spot and several long branches. Small dark dots surround it."),
    "0b50f4c60e48e4af4dd39f947dd50c308fc56aba1b0e589644a1077c4bbfce33": (
        "compact_bone",
        "Rings around small dark holes, packed together like tree rings. Tiny dark specks appear between layers."),
    "7b43a8674610461ca0bff2220c7576b15522f082e74b4a23ba67c91dbf20d86b": (
        "blood",
        "Many small round cells and a few larger cells with dark centers."),
    "035f48e453ec6a51a4d9e45bba591c05a0760bc4650e0a7f5826862da87dda92": (
        "fat",
        "Large round cells packed like bubbles in foam. The cells look empty and have thin walls."),
    "45370e0bc63d15319f01bcff7c62d514ce3e859a8592ea320c982a056207883e": (
        "cartilage",
        "Smooth, glassy material with small cells sitting in little hollows. A darker band runs along one edge."),
    "ee73a01ce66dc32d8c76b70deb6c27a088c4276141121d4713900e1acb0aff6c": (
        "leaf_section",
        "Thin top and bottom layers. Tall, tightly packed cells sit under the top. Looser cells with gaps sit below."),
    "5f0a8a61622632ad81bae3c2c91a3a2dd53b1ca98fa0ba30d7634fa1d647fc93": (
        "granite",
        "Interlocking crystals fit together with no space between them. A few are small and dark."),
    "25848cbd4cd4547b73e52aee8a4d3c03dd3fad77184c05f2c7ca94dad9340e25": (
        "basalt",
        "A dark, fine-grained rock with a rough broken surface."),
    "5b3a669955e8343e9ba33b87d67760119e849e94fe73a7147a50c85be34f6c80": (
        "vesicular_basalt",
        "A dark surface full of round and oval holes."),
    "d81c477baa55b2998a6e370aa100315f8278aff4ebc657acac23014c9611d306": (
        "obsidian",
        "A smooth, shiny surface with curved, shell-like breaks and sharp edges."),
    "fb9cbc14f0f59847d6a87ff22499639536dc9c2c32b46a1b0be3e51ee778e0d0": (
        "sandstone",
        "A pale surface made of many tiny grains stuck together."),
    "504249ece648cb2b2dd39156f2f2237169a081cf091b1f5974fea3bb7cf8122b": (
        "conglomerate",
        "Rounded pebbles of different sizes set in finer, darker material."),
    "38636229639aa5121d34bad0419c2130447ba3366f9eccd7a6694c75627c0b92": (
        "shale",
        "A flat dark piece with a smooth, fine surface and straight broken edges."),
    "4dbe476e33ba8aa5393a9b2c4847c9bba22706ee1b7aab1ede8390096a8c2270": (
        "limestone",
        "A gray surface with a white horn shape in the middle."),
    "df5168211dde7fe3ac7690f30abd02654f2c704b607c069b046af052ff3e548f": (
        "quartz",
        "A clear, six-sided column ending in a point, with smooth, flat faces and smaller crystals beside it."),
    "b7590537d8280da7e2aba35c036c487355d8d50dad3e855778a6d032ddc82588": (
        "mica",
        "Thin, flat, shiny flakes stacked like the pages of a book."),
}


def _photo_cue(digest: str, expected_id: str | None = None) -> str:
    if reviewed := _PHOTOS.get(digest):
        pid, cue = reviewed
        if expected_id is not None and expected_id != pid:
            return ""
        if (entry := specimen_photos.get(pid)) and entry.get("sha256") == digest:
            return cue
    return ""


def _specimen(pid) -> str:
    entry = specimen_photos.get(pid)
    return _photo_cue(entry.get("sha256"), pid) if entry else ""


def art_description(data: bytes) -> str:
    """Freeform teaching art has no reviewed transcript unless it matches a library photograph."""
    return _photo_cue(hashlib.sha256(data).hexdigest()) or "Illustration for this lesson"


def decorative_cover(shape) -> None:
    """Only title art is decorative. The separate title and any printed credit remain readable."""
    from lxml.etree import SubElement
    from pptx.oxml.ns import qn

    props = shape._element.xpath("./p:nvPicPr/p:cNvPr")[0]
    # Remove the generated filename while keeping a string for readers
    # that enumerate picture descriptions, including math answer keys.
    props.set("descr", "")
    extensions = SubElement(props, qn("a:extLst"))
    extension = SubElement(extensions, qn("a:ext"), uri="{C183D7F6-B498-43B3-948B-1728B52AA6E4}")
    ns = "http://schemas.microsoft.com/office/drawing/2017/decorative"
    SubElement(extension, f"{{{ns}}}decorative", nsmap={"adec": ns}, val="1")


def _visual_types(content: dict):
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    for group in (content.get("questions"), deck.get("teach"), [deck.get("worked_example")]):
        if isinstance(group, list):
            for item in group:
                if isinstance(item, dict) and isinstance(visual := item.get("visual"), dict):
                    yield str(visual.get("type")).strip().lower()


def uses_specimens(row: dict) -> bool:
    content = row.get("content_json")
    if not isinstance(content, dict):
        return False
    art = content.get("teaching_artwork")
    for pictures in (content.get("tutorial_pictures"), art.get("pictures") if isinstance(art, dict) else None):
        if isinstance(pictures, dict) and any(week_figures.is_photo(p) for p in pictures.values()):
            return True
    figures = content.get(week_figures.FIELD)
    if isinstance(figures, list) and any(week_figures.is_photo(item) for item in figures):
        return True
    return "specimen_photo" in _visual_types(content)


def uses_picture_descriptions(row: dict) -> bool:
    """Refresh affected downloads, preserving the edition of unrelated worksheets."""
    content = row.get("content_json") or {}
    if not isinstance(content, dict):
        return False
    if content.get(week_figures.FIELD) or content.get("instructional_image"):
        return True
    return any(kind in LABEL_TASK_TYPES for kind in _visual_types(content))


def _reviewed(name):
    drawing = _DRAWINGS.get(name)
    if drawing and (art := week_diagrams._art(name)) and art["digest"] == drawing[0]:
        return drawing
    return None


def describe(visual: dict | None) -> str:
    if isinstance(visual, dict) and str(visual.get("type")).strip().lower() == "specimen_photo":
        pid = visual.get("specimen")
        return " ".join(filter(None, (_specimen(pid), specimen_photos.credit(pid))))
    if not isinstance(visual, dict) or str(visual.get("type")).strip().lower() not in LABEL_TASK_TYPES:
        return drawing_description(visual)
    labels = visual.get("labels") or []
    if not isinstance(labels, list) or not all(isinstance(label, str) and label.strip() for label in labels):
        return ""
    plan = diagram_library.plan(visual.get("subject"), labels)
    if not plan or not (drawing := _reviewed(plan["id"])):
        return ""
    _, overview, cues = drawing
    lines = [overview]
    # Word and both editable slide paths pass the visual as rendered. Only
    # include labels on a copy explicitly showing them or in its printed bank.
    science = str(visual.get("type")).strip().lower() == "science_drawing"
    reveal = isinstance(visual, _AnswerKeyVisual) and visual.get("reveal")
    hide = visual.get("hide_labels", science and not reveal)
    for call in plan["callouts"]:
        label = "Blank" if hide else _label(call["label"])
        lines.append(f"{call['n']}. {label}. {cues[call['part']]}")
    if hide and labels and visual.get("student_word_bank") is not False:
        lines.append("Word bank. " + ", ".join(map(_label, sorted(labels, key=str.lower))) + ".")
    return " ".join(lines)


class MissingFigure(ValueError):
    """A required picture did not make it into the composed JPEG."""


def shared(content: dict, prompt: str | None = None) -> tuple[str, str]:
    """A Word sheet shows the day's figures. A question shows them in the order named."""
    if not content.get(week_figures.FIELD):
        return "", ""
    prompts = [prompt] if prompt is not None else [
        q.get("question_text") or q.get("text") for q in content.get("questions") or [] if isinstance(q, dict)]
    needed = {n for text in prompts for n in week_figures.letters_in(text) if n in week_figures.LETTERS}
    shown = (week_figures.of_content(content) if prompt is None else week_figures.named(content, prompt))
    shown = shown[:week_figures.MAX_PER_DAY]
    art, printed = week_figures.compose_figures(shown, ink=prompt is None)
    missing = needed.difference(letter for letter, _, _ in printed)
    if missing:
        names = ", ".join(f"Figure {letter}" for letter in sorted(missing))
        raise MissingFigure(f"Missing {names}. Check the shared pictures before exporting.")
    figures = {item["letter"]: item for item in shown}
    lines = []
    for letter, caption, credit in printed:
        # A freeform painting has no verified description. Use only the exact
        # public caption (possibly truncated) and credit printed on the image.
        lines.append(f"Figure {letter}.")
        if drawing := _reviewed(figures[letter].get("diagram")):
            lines.append(drawing[1])
        else:
            if caption:
                lines.append(_label(caption))
            if credit and (cue := _specimen(figures[letter].get("photo"))):
                lines.append(cue)
        if credit:
            lines.append(_label(credit))
    return art, " ".join(lines)
