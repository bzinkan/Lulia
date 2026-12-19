"""Student-safe descriptions for the registered artwork in Office downloads.

The subject, part names and the writer's `show` field can be answers. Describe
the visible shapes instead. Pin these observations to the same manifest digest
as the weekly picker so a changed picture or anchor needs a fresh review.
"""
from __future__ import annotations

from src.lms_agents.tools import diagram_library, week_diagrams, week_figures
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


def uses_picture_descriptions(row: dict) -> bool:
    """Refresh affected downloads, preserving the edition of unrelated worksheets."""
    content = row.get("content_json") or {}
    if not isinstance(content, dict):
        return False
    if content.get(week_figures.FIELD) or content.get("instructional_image"):
        return True
    deck = content.get("deck") if isinstance(content.get("deck"), dict) else {}
    return any(isinstance(item, dict) and isinstance(v := item.get("visual"), dict)
               and str(v.get("type")).lower().strip() in LABEL_TASK_TYPES
               for group in (content.get("questions"), deck.get("teach"), [deck.get("worked_example")])
               for item in group or [])


def _reviewed(name):
    drawing = _DRAWINGS.get(name)
    if drawing and (art := week_diagrams._art(name)) and art["digest"] == drawing[0]:
        return drawing
    return None


def describe(visual: dict | None) -> str:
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
    diagrams = {item["letter"]: item.get("diagram") for item in shown}
    lines = []
    for letter, caption, credit in printed:
        # A freeform painting has no verified description. Use only the exact
        # public caption (possibly truncated) and credit printed on the image.
        lines.append(f"Figure {letter}.")
        if drawing := _reviewed(diagrams[letter]):
            lines.append(drawing[1])
        elif caption:
            lines.append(_label(caption))
        if credit:
            lines.append(_label(credit))
    return art, " ".join(lines)
