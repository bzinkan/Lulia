"""Validate the actual selectable regions before an interactive diagram is saved."""
import re
from xml.etree import ElementTree as ET

_SHAPES = {
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "path": {"d"},
    "polygon": {"points"},
}
_PAINT = {"fill", "stroke", "stroke-width", "opacity", "fill-opacity", "stroke-opacity"}
_COLOR = r"#[0-9a-fA-F]{6}"
_ERROR = "The diagram contains an unsupported shape or color. Revise the diagram and try again."


def _markup(raw: str, *, background: bool = False) -> str:
    if not isinstance(raw, str) or len(raw) > 16000 or any(c in raw for c in ("<!", "<?", "&")):
        raise ValueError(_ERROR)
    try:
        root = ET.fromstring("<svg>" + raw + "</svg>")
    except ET.ParseError:
        raise ValueError(_ERROR) from None
    if (root.text or "").strip() or (len(root) > 40 if background else len(root) != 1):
        raise ValueError(_ERROR)
    for shape in root:
        if shape.tag not in _SHAPES or len(shape) or shape.text or (shape.tail or "").strip():
            raise ValueError(_ERROR)
        if not shape.attrib.keys() <= _SHAPES[shape.tag] | _PAINT:
            raise ValueError(_ERROR)
        for key, value in list(shape.attrib.items()):
            if key in {"fill", "stroke"}:
                pattern = r"(?:none|white|black|#[a-fA-F0-9]{3}|#[a-fA-F0-9]{6})"
            elif key == "d":
                pattern = r"[MmZzLlHhVvCcSsQqTtAa0-9 .,+-]+"
            elif key == "points":
                pattern = r"[0-9 .,+-]+"
            else:
                pattern = r"-?\d{1,4}(?:\.\d+)?"
            if not re.fullmatch(pattern, value):
                raise ValueError(_ERROR)
            # The game controls fill, stroke and feedback colors on selectable regions.
            if not background and key in _PAINT:
                del shape.attrib[key]
        shape.tail = None
    return "".join(ET.tostring(el, encoding="unicode") for el in root)


def _mask(shape: str):
    """Render at half size with a border to detect clipping, invisible targets and overlap."""
    import pymupdf
    from PIL import Image

    markup = f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="640" viewBox="-20 -20 840 640">{shape}</svg>'
    try:
        with pymupdf.open(stream=markup.encode(), filetype="svg") as doc:
            page = doc[0]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(0.5, 0.5), colorspace=pymupdf.csGRAY, alpha=True)
            mask = Image.frombytes("LA", (pix.width, pix.height), pix.samples).getchannel("A")
    except Exception as exc:
        raise ValueError("Unable to verify the diagram. Check its shapes.") from exc
    return mask.point(lambda x: 255 if x >= 128 else 0)


def validate(content: dict) -> dict:
    """Failures block the whole diagram. Never quietly discard questions, parts or keys."""
    from PIL import ImageChops

    diagram = content.get("diagram_svg")
    if not isinstance(diagram, dict) or diagram.get("viewBox") != "0 0 800 600":
        raise ValueError("A complete 800 by 600 diagram is required.")
    parts, questions = diagram.get("parts"), content.get("questions")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 12 or not isinstance(questions, list) or not questions:
        raise ValueError("The diagram needs selectable parts and questions.")
    background = _markup(diagram.get("background", ""), background=True)
    seen, labels, cleaned = set(), set(), []
    occupied = None
    for part in parts:
        if not isinstance(part, dict):
            raise ValueError(_ERROR)
        pid, label, color = part.get("id"), part.get("label"), part.get("color")
        if (not isinstance(pid, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", pid) or pid in seen
                or not isinstance(label, str) or not label.strip() or label.strip().casefold() in labels
                or not isinstance(color, str) or not re.fullmatch(_COLOR, color)):
            raise ValueError("Each diagram part needs a distinct label, an identifier and a hex color.")
        shape = _markup(part.get("shape"))
        mask = _mask(shape)
        x, y, right, bottom = mask.getbbox() or (0, 0, 0, 0)
        if (x < 10 or y < 10 or right > 410 or bottom > 310 or right - x < 12 or bottom - y < 12
                or mask.histogram()[255] < 100):
            raise ValueError("A diagram target is clipped, missing or too small to select.")
        if occupied is not None and ImageChops.multiply(mask, occupied).getbbox():
            raise ValueError("Two diagram targets overlap. Separate them and try again.")
        occupied = mask if occupied is None else ImageChops.lighter(occupied, mask)
        seen.add(pid)
        labels.add(label.strip().casefold())
        element = ET.fromstring(shape)
        cleaned.append({"id": pid, "label": label, "color": color, "shape": shape,
                        "geometry": {"tag": element.tag, "attrs": dict(element.attrib)},
                        "description": str(part.get("description") or "")})
    numbers = set()
    for q in questions:
        if (not isinstance(q, dict) or type(q.get("question_number")) is not int
                or q["question_number"] < 1 or q["question_number"] in numbers
                or not isinstance(q.get("answer_id"), str) or q["answer_id"] not in seen
                or not isinstance(q.get("question_text"), str) or not q["question_text"].strip()):
            raise ValueError("Every question must have its own number and a matching diagram target.")
        numbers.add(q["question_number"])
    return {**content, "diagram_svg": {"parts": cleaned, "background": background, "viewBox": "0 0 800 600"}}
