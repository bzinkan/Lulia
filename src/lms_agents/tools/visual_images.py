"""A sheet's drawings as pictures, for files that are not web pages.

The sheet's drawings are inline SVG and HTML (``visual_renderer``). A Word file
or a PowerPoint holds pictures, so each drawing is drawn once in headless
Chromium with the sheet's own stylesheet and look, then screenshotted at twice
its size. Nothing here calls a model.

Callers build every drawing's HTML first (``render_visual`` may start its own
browser for a Mermaid diagram) and then hand the list to ``draw``, which opens
one browser for the whole file. SYNC: call via ``asyncio.to_thread``.
"""
from __future__ import annotations

import hashlib
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from xml.etree import ElementTree as ET

log = logging.getLogger(__name__)

PX_PER_INCH = 96
SCALE = 2                # screenshots at twice the CSS size, so a printed picture stays sharp
DEFAULT_WIDTH_PX = 624   # 6.5 in: a Letter page's text width in Word


def _label(value) -> str:
    # Never serialize an object that could carry an answer or speaker notes.
    if not isinstance(value, (str, float, int)):
        return "blank"
    clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(value))
    return " ".join(clean.split()) or "blank"


def _line_description(v):
    """Read the actual printed ticks. A hidden tick's value is often the question."""
    from src.lms_agents.tools.visual_renderer import _render_number_line

    # This local renderer draws only numeric coordinates and numeric tick labels.
    svg = ET.fromstring(_render_number_line(v))
    ticks = [node.get("x1") for node in svg.findall("{*}line") if node.get("x1") == node.get("x2")]
    if not ticks:
        return ""
    labels = {node.get("x"): node.text for node in svg.findall("{*}text")}
    dots = {node.get("cx") for node in svg.findall("{*}circle")}
    marks = []
    for x in ticks:
        marks.append(labels.get(x, "unlabeled") + (" with dot" if x in dots else ""))
    # Off-tick marks have no printed value. Place them relative to adjacent ticks.
    for dot in sorted(dots.difference(ticks), key=float):
        position = sum(float(x) < float(dot) for x in ticks)
        after = marks[position - 1] if position else ""
        detail = "dot between ticks" if position < len(ticks) else "dot after last tick"
        if position:
            marks[position - 1] = f"{after}, {detail}"
    return "Number line. Ticks from left to right. " + ", ".join(marks) + "."


def _clock_description(v):
    """Use the student hand mask and the renderer's actual choice order, even for key visuals."""
    from src.lms_agents.tools import visual_renderer as vr

    clocks = vr._clock_items(v)
    times = [vr._clock_time(c) for c in clocks]
    names = ["" if c is v else _label(c["label"]) if c.get("label") else "" for c in clocks]
    if len(clocks) > 1 and not any(names) and v.get("letters", True) is not False:
        names = [chr(65 + i) for i in range(len(clocks))]
    lines = ["Clock faces numbered 1 to 12 with minute ticks."]
    for c, name, time in zip(clocks, names, times):
        hour, minute = time or (0, 0)
        show_hour, show_minute = vr._hands_shown(c, v)
        parts = [f"Clock {name}." if name else "Clock."]
        if time and show_hour:
            where = f"between {hour} and {hour % 12 + 1}" if minute else f"at {hour}"
            parts.append(f"Short hand {where}.")
        else:
            parts.append("No short hand.")
        if time and show_minute:
            tick = minute // 5 or 12
            extra = minute % 5
            if extra:
                parts.append(f"Long hand {extra} {'tick' if extra == 1 else 'ticks'} past {tick}.")
            else:
                parts.append(f"Long hand at {tick}.")
        else:
            parts.append("No long hand.")
        if vr._clock_opt(c, v, "minute_labels"):
            parts.append("Outer ring clockwise from the top. 00, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55.")
        if vr._clock_opt(c, v, "answer_box"):
            parts.append("Time box below.")
        lines.append(" ".join(parts))
    raw = v.get("choices") or v.get("digital_times") or v.get("match_times")
    # The renderer coerces any object to text. Never stringify nested fields in a transcript.
    choices = (vr._clock_choices(v, clocks, times) if isinstance(raw, list)
               and all(c is None or isinstance(c, (str, int, float)) for c in raw[:6]) else [])
    if choices:
        lines.append("Choices, left to right. " + ", ".join(map(_label, choices)) + ".")
    return "\n".join(lines)


def _counting_description(v):
    """Read one object at a time so a counting exercise still requires counting."""
    from src.lms_agents.tools import visual_renderer as vr

    icon = str(v.get("icon") or "circle").strip().lower()
    if icon not in {"circle", "square", "star"}:
        icon = (vr.picture_library.resolve(icon) or "circle").replace("_", " ")
    groups = vr._counting_groups(v)
    if not groups:
        count = max(0, min(20, int(v.get("count") or 0)))
        if not count and isinstance(v.get("groups"), list):
            count = min(20, sum(int(n) for n in v["groups"] if isinstance(n, (int, float)) and n > 0))
        if not count:
            return "No objects."
        groups = [count]
    gap = " Gap. " if sum(groups) <= 10 else " Gap before the next row. "
    return "Objects in reading order. " + gap.join(
        " Next row. ".join(", ".join([icon] * min(10, n - i)) + "." for i in range(0, n, 10))
        for n in groups
    )


def _fraction_description(v, circles):
    """Keep distinct wholes, comparison labels and unequal circle sizes. Never simplify the model."""
    from src.lms_agents.tools.visual_renderer import _circle_scale

    raw = v.get("circles" if circles else "bars")
    models = [m for m in raw if isinstance(m, dict)] if isinstance(raw, list) else []
    models = models or [v]
    sizes = [_circle_scale(m.get("size")) for m in models] if circles else []
    ranked = sorted(set(sizes))
    lines = ["Circles from left to right. Read clockwise from the top." if circles else
             "Fraction bars from top to bottom. Read each from the left."]
    for i, m in enumerate(models):
        parts = max(1, min(16 if circles else 20, int(m.get("denominator", 1))))
        filled = max(0, int(m.get("numerator", 0)))
        wholes = 1 if circles else max(1, min(4, -(-filled // parts)))
        label = _label(m["label"]) if m is not v and m.get("label") else ""
        bits = [label + "."] if label else []
        if len(ranked) > 1:
            bits.append(f"Size {ranked.index(sizes[i]) + 1} of {len(ranked)}, smallest to largest.")
        for j in range(wholes):
            dark = min(parts, max(0, filled - j * parts))
            noun = "Circle" if circles else "Bar"
            if parts == 1:
                bits.append(f"{noun} entirely {'shaded' if dark else 'unshaded'}.")
            else:
                bits.append(f"{noun} with {parts} equal parts. First {dark} shaded." if dark
                            else f"{noun} with {parts} equal parts. None shaded.")
        lines.append(" ".join(bits))
    return "\n".join(lines)


def _area_description(v):
    """Read the exact labels and printed products, keeping empty cells in their positions."""
    from src.lms_agents.tools.visual_renderer import _render_area_model

    rows = v.get("row_parts")
    cols = v.get("col_parts")
    if (not rows or not cols or len(rows) * len(cols) > 100
            or not all(type(n) in (int, float) and n > 0 for n in (*rows, *cols))):
        return ""
    # After the column headings, centered text is the prefix of printed products in row order.
    body = ET.fromstring(_render_area_model(v)).findall("{*}text")[len(cols):]
    products = iter(t.text for t in body if t.get("text-anchor") == "middle")
    lines = ["Area model. Columns from left to right. " + ", ".join(map(_label, cols)) + "."]
    for row in rows:
        lines.append(f"Row {row}. " + ", ".join(next(products, "blank") for _ in cols) + ".")
    return "\n".join(lines)


def _diagram_description(v):
    """Read the same ordered nodes and blanks as Mermaid, without starting a browser."""
    from src.lms_agents.tools import mermaid_renderer as mr

    def plain(value):
        if isinstance(value, dict):
            value = value.get("label") or value.get("text") or value.get("name")
        if value is not None and not isinstance(value, (str, int, float)):
            raise ValueError("Invalid diagram label")
        return mr._plain(value)

    kind = mr.kind_of(v)
    if kind == "timeline":
        events = v.get("events") or v.get("nodes")
        if not isinstance(events, list):
            return ""
        rows = []
        for event in events:
            date, label = None, event
            if isinstance(event, dict):
                date = event.get("date") or event.get("year") or event.get("time")
                label = event.get("label") or event.get("event")
            if plain(label):
                when = mr._timeline_text(plain(date)) if date not in (None, "") else str(len(rows) + 1)
                rows.append((when, mr._timeline_text(plain(label))))
            if len(rows) == mr.MAX_NODES:
                break
        if len(rows) < 2:
            return ""
        blanks = mr._blanks(v, len(rows))
        lines = ["Timeline."]
        if v.get("title"):
            lines.append(_label(mr._timeline_text(plain(v["title"]))))
        for i, (date, label) in enumerate(rows):
            lines.append(f"{_label(date)}. {'blank' if i in blanks else _label(label)}.")
        return "\n".join(lines)

    raw = v.get("nodes") or (v.get("details") if kind == "concept" else v.get("stages") or v.get("steps"))
    if not isinstance(raw, list):
        return ""
    items = [(item, plain(item)) for item in raw if plain(item)][:mr.MAX_NODES]
    blanks = mr._blanks(v, len(items))
    shown = ["blank" if i in blanks else _label(label) for i, (_, label) in enumerate(items)]
    if kind == "concept":
        center = plain(v.get("center") or v.get("main_idea") or v.get("topic"))
        if not center or not items:
            return ""
        lines, count = [f"Concept map. Center, {_label(center)}."], 0
        for (item, _), branch in zip(items, shown):
            count += 1
            lines.append(f"Branch, {branch}.")
            children = item.get("children") if isinstance(item, dict) else None
            if isinstance(children, list):
                for child in children:
                    if count < mr.MAX_NODES and (label := plain(child)):
                        lines.append(f"Detail, {_label(label)}.")
                        count += 1
        return "\n".join(lines)
    if len(shown) < 2:
        return ""
    if kind == "cycle":
        return "Cycle. " + " then ".join(shown) + ". Arrow back to the first step."
    edges = []
    for edge in v.get("edges") or []:
        if isinstance(edge, dict):
            edge = [edge.get("from"), edge.get("to"), edge.get("label")]
        if not isinstance(edge, (tuple, list)) or len(edge) < 2:
            continue
        try:
            a, b = int(edge[0]), int(edge[1])
        except (TypeError, ValueError):
            continue
        if 0 <= a < len(shown) and 0 <= b < len(shown) and a != b:
            label = f", {_label(plain(edge[2]))}" if len(edge) > 2 and edge[2] else ""
            edges.append(f"Arrow from {a + 1} to {b + 1}{label}.")
    if not edges:
        return "Flow chart. " + " then ".join(shown) + "."
    return "\n".join(["Flow chart.", *(f"{i}. {step}." for i, step in enumerate(shown, 1)), *edges])


def _grid_description(v):
    """Read the public SVG. Locate marks by grid lines, never solve for point coordinates or functions."""
    from src.lms_agents.tools import visual_renderer as vr

    for point in v.get("points") or []:
        if isinstance(point, dict) and isinstance(point.get("label"), (dict, list)):
            return ""
    svg = ET.fromstring(vr._render_coordinate_grid({**v, "reveal": False}))
    lines = svg.findall("{*}line")
    thin = [e for e in lines if e.get("stroke-width") == "1" and not e.get("stroke-dasharray")]
    xs = sorted(float(e.get("x1")) for e in thin if e.get("x1") == e.get("x2"))
    ys = sorted(float(e.get("y1")) for e in thin if e.get("y1") == e.get("y2"))
    if not xs or not ys:
        return ""

    def position(value, ticks):
        value = float(value)
        for i, tick in enumerate(ticks, 1):
            if abs(tick - value) <= .11:
                return str(i)
            if tick > value:
                return f"between {i - 1} and {i}" if i > 1 else "before the first"
        return "after the last"

    def at(x, y):
        return f"column line {position(x, xs)}, row line {position(y, ys)}"

    result = [f"Coordinate grid. {len(xs)} vertical lines from left, {len(ys)} horizontal lines from top. "
              "Count the first line as 1."]
    # Tick labels can be sparse and the vertical axis omits the zero. The
    # The projected tick numbers use a larger baseline offset.
    projected = v.get("tick_size") == "large"
    for anchor, label, ticks, delta in (("middle", "x", xs, 0), ("end", "y", ys, 7 if projected else 3)):
        labels = [(e.text, position(float(e.get(label)) - delta, ticks))
                  for e in svg.findall("{*}text")
                  if e.get("font-size") == ("22" if projected else "10") and e.get("text-anchor") == anchor]
        if labels:
            if [p for _, p in labels] == [str(i + 1) for i in range(len(ticks))]:
                values = [text for text, _ in labels]
            else:
                values = [f"{text} on line {p}" for text, p in labels]
            result.append(f"Printed {label} labels, " + ", ".join(values) + ".")
    compared = any(e.get("stroke-width") == "2.5" and e.get("stroke-dasharray") for e in lines)
    for e in lines:
        if e.get("stroke-width") == "2.5":
            name = "Segment"
            if compared:
                name = "Dashed segment" if e.get("stroke-dasharray") else "Solid segment"
            result.append(f"{name} from {at(e.get('x1'), e.get('y1'))} to {at(e.get('x2'), e.get('y2'))}.")
        elif e.get("stroke-width") == "2" or e.get("stroke-dasharray"):
            name = "Dashed line" if e.get("stroke-dasharray") else "Axis"
            where = ("column line " + position(e.get("x1"), xs) if e.get("x1") == e.get("x2")
                     else "row line " + position(e.get("y1"), ys))
            result.append(f"{name} at {where}.")
    for curve in svg.findall("{*}polyline"):
        points = [pair.split(",") for pair in curve.get("points").split()]
        # Include turns even on asymmetric plots. Only sample visible strokes,
        # leaving any unmarked equation, vertex values and intercepts unspoken.
        heights = [float(y) for _, y in points]
        indices = sorted({0, len(points) // 2, len(points) - 1,
                          heights.index(min(heights)), heights.index(max(heights))})
        style = "Dashed" if curve.get("stroke-dasharray") else "Solid"
        result.append(f"{style} plot. " + ". Then ".join(at(*points[i]) for i in indices) + ".")
    for fill in svg.findall("{*}polygon"):
        points = fill.get("points").split()
        top = float(points[-1].split(",")[1]) <= vr.GRID_MARGIN + .1
        result.append("Shading above the boundary." if top else "Shading below the boundary.")
    elements = list(svg)
    for i, e in enumerate(elements):
        if not e.tag.endswith("}circle"):
            continue
        following = elements[i + 1] if i + 1 < len(elements) else None
        label = _label(following.text) if following is not None and following.tag.endswith("}text") else ""
        result.append(f"Dot {label} at {at(e.get('cx'), e.get('cy'))}." if label
                      else f"Dot at {at(e.get('cx'), e.get('cy'))}.")
    return "\n".join(result)


def _polygon_description(v):
    """Follow printed labels around the outline. Model vertices are construction data, not measurements."""
    from src.lms_agents.tools import math_figures, visual_renderer as vr

    if any(isinstance(v.get(k), dict) for k in ("side_labels", "angle_labels")):
        return ""
    svg = ET.fromstring(vr._render_polygon(v))
    polygon = svg.find("{*}polygon")
    if polygon is None:
        return ""
    n = len(polygon.get("points").split())
    names, sides, angles, _ = math_figures.polygon_labels(v, n)
    # A right-angle marker replaces a printed measure on named geometry.
    printed = [e.text for e in svg.findall("{*}text") if e.get("font-size") == "10"]
    result = ["Closed outline. Follow each corner and the side leading to the next corner."]
    for i, name in enumerate(names):
        bits = ["Corner " + (_label(name) if name else str(i + 1))]
        if i < len(angles) and angles[i]:
            if str(angles[i]).strip() in ("90°", "90") and str(angles[i]) not in printed:
                bits.append("square corner marker")
            else:
                bits.append("angle " + _label(angles[i]))
        if i < len(sides) and sides[i]:
            bits.append("side " + _label(sides[i]))
        if v.get("highlighted_side") == i + 1:
            bits.append("side highlighted")
        result.append(", ".join(bits) + ".")
    return "\n".join(result)


def _angle_description(v):
    from src.lms_agents.tools.visual_renderer import _render_angle

    svg = ET.fromstring(_render_angle(v))
    lines = svg.findall("{*}line")
    rays = []
    for line in lines:
        dx = float(line.get("x2")) - float(line.get("x1"))
        dy = float(line.get("y2")) - float(line.get("y1"))
        parts = (["up" if dy < 0 else "down"] if dy else []) + (["left" if dx < 0 else "right"] if dx else [])
        rays.append(" and ".join(parts))
    text = _label(svg.find("{*}text").text)
    mark = svg.find("{*}path")
    cue = "" if mark is None else " A curved arc." if " A " in mark.get("d") else " A small square marker."
    return "Two rays from one point. " + ", then ".join(rays) + f".{cue} Printed label, {text}."


def _geometry_description(v):
    """Validate the drawing with the same construction rules. Never expose hidden lengths or coordinates."""
    from src.lms_agents.tools.geometry_figures import render_figure

    render_figure(v)
    result = []
    kind = v["kind"]
    if kind == "circle":
        result.append(f"Circle with center {v.get('center', 'O')}. Rim points, " + ", ".join(v["points"]) + ".")
        for name in v.get("tangents", []):
            result.append(f"Line touches at {name}.")
        for arc in v.get("arcs", []):
            result.append(f"Highlighted {'long' if arc.get('major') else 'short'} arc from {arc['from']} to {arc['to']}.")
    elif kind == "lines":
        result.append("Points, " + ", ".join(v["points"]) + ".")
    for edge in v.get("segments", []) if kind != "triangles" else []:
        result.append("Segment " + "".join(edge) + ".")
    for figure in v["triangles"] if kind == "triangles" else [v]:
        if kind == "triangles":
            result.append("Triangle " + "".join(figure["vertices"]) + ".")
        for edge, ticks in figure.get("ticks", {}).items():
            result.append(f"{edge} has {ticks} tick mark" + ("." if ticks == 1 else "s."))
        for edge, label in figure.get("side_labels", {}).items():
            result.append(f"{edge} labeled {_label(label)[:32]}.")
        for angle in figure.get("angles", []):
            name = angle.get("from", "") + angle["at"] + angle.get("to", "")
            mark = "square corner" if angle.get("right") else f"arc marks, {angle.get('marks', 1)}"
            label = f", labeled {_label(angle['label'])[:32]}" if angle.get("label") else ""
            result.append(f"Angle {name}. {mark}{label}.")
    return "\n".join(result)


# These names are printed only on the key. Instead, give the student the
# features they would see. Repeat edges around regular outlines for counting.
_SHAPE_CUES = {
    "square": "Equal edges, all corners like the corner of a page",
    "rectangle": "Long, short, long, short edges with page-like corners",
    "triangle": "Straight base, equal sloping edges meeting at a point",
    "right_triangle": "A page-like corner and a sloping edge joining its ends",
    "rhombus": "Equal edges, alternating narrow and wide corners",
    "trapezoid": "Short edge, outward slope, long parallel edge, inward slope",
    "parallelogram": "Matching long parallel edges joined by matching slanted edges",
    "star": "Point, dip, point, dip, point, dip, point, dip, point, dip",
    "circle": "Round outline, equally wide and tall",
    "oval": "Smooth, stretched round outline",
    "semicircle": "One straight edge and a round arch",
    "quarter_circle": "A page-like corner with a curved edge joining its ends",
    "heart": "Two curved lobes narrowing to one point",
    "cube": "Box with all edges the same length",
    "rectangular_prism": "Box with long and short edges",
    "sphere": "Round ball with a curved line around its middle",
    "cylinder": "Two matching round ends joined by a curved surface",
    "cone": "Round base tapering to one point",
    "pyramid": "Flat sides meeting at a point above a straight-edged base",
}


def _shape_cue(item):
    from src.lms_agents.tools import visual_renderer as vr

    if item["blank"]:
        return "Dashed box with a question mark"
    name = item["name"]
    cue = _SHAPE_CUES.get(name)
    if not cue and name in vr._POLYGON_SHAPES:
        cue = "Around the outline, " + ", ".join("edge" for _ in vr._POLYGON_SHAPES[name])
    if not cue:
        raise ValueError("Unrecognized shape")
    return cue + (", turned clockwise" if item["rotation"] else "")


def _shape_description(v):
    from src.lms_agents.tools import visual_renderer as vr

    raw = v.get("shapes") or v.get("shape") or v.get("name")
    for entry in raw if isinstance(raw, list) else [raw]:
        if isinstance(entry, dict) and isinstance(entry.get("label"), (list, dict)):
            return ""
    items = vr._shape_items(v)
    if not items:
        return ""
    letters = v.get("letters") and not any(item["label"] for item in items)
    sizes = sorted({item["scale"] for item in items})
    per_row = 6 if len(items) <= 12 else 8
    result = ["Shapes from left to right."]
    for i, item in enumerate(items):
        parts = []
        if i % per_row == 0 and len(items) > per_row:
            parts.append(f"Row {i // per_row + 1}")
        if letters or item["label"]:
            parts.append(chr(65 + i) if letters else _label(item["label"]))
        parts.append(_shape_cue(item))
        if len(sizes) > 1:
            parts.append(f"size {sizes.index(item['scale']) + 1} of {len(sizes)} from smallest")
        result.append(". ".join(parts) + ".")
    return "\n".join(result)


def _map_description(v):
    """Use printed city labels and marker positions, never the summary or selected feature IDs."""
    from src.lms_agents.tools import humanities_maps

    svg = ET.fromstring(humanities_maps.render(v))
    lines = ["Map. North is up."]
    for node in svg:
        if node.tag.endswith("}circle"):
            x, y = float(node.get("cx")), float(node.get("cy"))
            horizontal = "left" if x < 221 else "right" if x > 369 else "middle"
            vertical = "upper" if y < 115 else "lower" if y > 163 else "middle"
            place = "center" if horizontal == vertical else f"{vertical} {horizontal}"
            lines.append(f"Dot in the {place}.")
        elif node.tag.endswith("}text") and node.text and node.text != "N":
            lines.append(_label(node.text))
    return "\n".join(lines)


def _picture_cue(name, previous, position):
    if name in previous:
        return f"Same picture as item {previous[name]}"
    previous[name] = position
    return "Picture"


def _picture_description(v):
    """Preserve sequence/repetition, scale and public captions without naming hidden images."""
    from src.lms_agents.tools import visual_renderer as vr

    raw = v.get("items") or v.get("pictures") or v.get("names") or v.get("picture") or v.get("name")
    for entry in raw if isinstance(raw, list) else [raw]:
        if isinstance(entry, dict) and isinstance(entry.get("label"), (dict, list)):
            return ""
    items = vr._picture_items(v)
    if not items or any(not item["name"] for item in items):
        return ""
    sizes = sorted({item["scale"] for item in items})
    lines, previous = ["Pictures from left to right."], {}
    for i, item in enumerate(items):
        letter = f"{chr(65 + i)}. " if v.get("letters") else ""
        caption = item["label"] or (item["word"] if v.get("words") else "")
        cue = _picture_cue(item["name"], previous, i + 1)
        if caption:
            cue += ", " + _label(caption)
        if len(sizes) > 1:
            cue += f", size {sizes.index(item['scale']) + 1} of {len(sizes)} from smallest"
        lines.append(f"{letter}{cue}.")
    return "\n".join(lines)


def _choice_description(v):
    """Use the public card builder: plain words change to drawings only in some rows."""
    from src.lms_agents.tools import visual_renderer as vr

    options = next((v[k] for k in ("options", "choices", "items", "pictures")
                    if isinstance(v.get(k), list) and v[k]), [])
    # Reject nested choice values before the renderer can turn them into captions with str().
    fields = ("label", "text", "word", "shape", "name", "option", "value", "picture", "image")
    for item in options[:8]:
        if isinstance(item, list) or (isinstance(item, dict) and
                                     any(isinstance(item.get(k), (dict, list)) for k in fields)):
            return ""
    cards = vr._choice_cards({**v, "reveal": False})
    lines, previous = ["Choices from left to right."], {}
    shapes = {}
    for i, card in enumerate(cards):
        if card["art"] and not (card["wide"] or card.get("tile")):
            rotation = vr._at(v.get("rotations"), i)
            size = vr._at(v.get("sizes"), i)
            shapes[i] = vr._shape_item(options[i], v.get("rotation") if rotation is None else rotation,
                                       v.get("size") if size is None else size)
    sizes = sorted({shape["scale"] for shape in shapes.values()})
    for i, card in enumerate(cards):
        item = options[i] if options else None
        bits = [chr(65 + i)] if v.get("letters") else []
        if card["wide"]:
            clock = item.get("clock")
            clock = clock if isinstance(clock, dict) else {"time": clock or item.get("time")}
            # Nested clock notes, choices and answer boxes are never printed on a card.
            details = {k: clock.get(k) for k in ("hour", "minute", "time", "clock")}
            for k in ("hands", "minute_labels"):
                details[k] = vr._clock_opt(clock, item, k)
            bits.append(_clock_description(details).rstrip("."))
        elif i in shapes:
            shape = shapes[i]
            bits.append(_shape_cue(shape))
            if len(sizes) > 1:
                bits.append(f"size {sizes.index(shape['scale']) + 1} of {len(sizes)} from smallest")
        elif card.get("tile"):
            name = item.get("picture") or item.get("image") if isinstance(item, dict) else item
            bits.append(_picture_cue(vr.picture_library.resolve(name), previous, i + 1))
        if card["word"]:
            bits.append(_label(card["word"]))
        lines.append(". ".join(bits) + ".")
    return "\n".join(lines)


def _marks(kind, v):
    """Describe only deterministic, publicly drawn marks. Ignore arbitrary captions and reveal flags."""
    from src.lms_agents.tools import visual_renderer as vr

    if kind in vr._CLOCK_TYPES:
        return _clock_description(v)
    if kind in vr._PICTURE_TYPES:
        return _picture_description(v)
    if kind in vr._CHOICE_TYPES:
        return _choice_description(v)
    if kind == "historical_map":
        return _map_description(v)
    if kind == vr.match_list.TYPE:
        if not (exercise := vr.match_list.read(v)):
            return ""
        items, choices = exercise
        lines = ["Matching exercise. Choose from " + ", ".join(map(_label, choices)) + "."]
        if vr.match_list.picture_key(v):
            lines.append("Refer to the accompanying picture.")
        lines.extend(f"{vr.match_list.label(i)}. Blank. {_label(item)}" for i, item in enumerate(items))
        return "\n".join(lines)
    if kind in vr._GRID_TYPES:
        return _grid_description(v)
    if kind == "angle":
        return _angle_description(v)
    if kind == "geometry_figure":
        return _geometry_description(v)
    if kind in ("polygon", "shape") and (v.get("sides") or v.get("vertices")):
        return _polygon_description(v)
    if kind in vr._SHAPE_TYPES or kind in ("polygon", "shape"):
        return _shape_description(v)
    if kind == "number_line":
        return _line_description(v)
    if kind == "counting_objects":
        return _counting_description(v)
    if kind == "rectangle_grid":
        from src.lms_agents.tools.rectangle_grid import describe
        return describe(v)
    if kind == "area_model":
        return _area_description(v)
    if kind in ("fraction_bar", "fraction_circle"):
        return _fraction_description(v, kind == "fraction_circle")
    if kind == "ten_frame":
        count = max(0, min(10, int(v.get("value", 0))))
        dots = ["dot"] * count + ["empty"] * (10 - count)
        return "Ten-frame. Top row. " + ", ".join(dots[:5]) + ". Bottom row. " + ", ".join(dots[5:]) + "."
    if kind == "number_bond":
        whole, a, b = (_label(v.get(k, "?")) for k in ("whole", "part1", "part2"))
        return f"Number bond. Whole above, {whole}. Lower left part, {a}. Lower right part, {b}."
    if kind == "base_ten_blocks":
        flats = max(0, min(9, int(v.get("hundreds", 0))))
        rods = max(0, min(20, int(v.get("tens", 0))))
        units = max(0, min(20, int(v.get("ones", 0))))
        return f"Base-ten blocks. Hundreds flats, {flats}. Tens rods, {rods}. Single squares, {units}."
    if kind == "array":
        rows, cols = (max(1, min(12, int(v.get(k, 1)))) for k in ("rows", "cols"))
        return f"Dot array. Rows, {rows}. Dots in each row, {cols}."
    if kind == "hundredths_grid":
        dark = max(0, min(100, int(v.get("shaded") or 0)))
        light = max(0, min(100 - dark, int(v.get("shaded_more") or 0)))
        columns = str(v.get("fill")).strip().lower() in ("columns", "column", "cols", "col")
        unit = "column" if columns else "row"
        direction = "down" if columns else "across"
        # Describe where each run ends, not the number of hundredths or the sum.
        lines = [f"10 by 10 grid. From the top left, {direction} each {unit}."]
        for tone, count, end in [("Dark", dark, dark), ("Light", light, dark + light)]:
            if count:
                lines.append(f"{tone} shading through square {(end - 1) % 10 + 1} of {unit} {(end - 1) // 10 + 1}.")
        if dark + light < 100:
            lines.append("Remaining squares unshaded." if dark or light else "All squares unshaded.")
        return " ".join(lines)
    if kind == "equation_box":
        sign = _label(v.get("operator", "+"))
        spoken = {"+": "plus", "-": "minus", "−": "minus", "×": "times", "÷": "divided by"}
        return (f"Vertical calculation. Top, {_label(v.get('top'))}. "
                f"Below, {spoken.get(sign, sign)} {_label(v.get('bottom'))}. Answer line.")
    if kind == "punnett_square":
        from src.lms_agents.tools.punnett_square import valid_parents
        if valid_parents(v):
            top, side = (", ".join(("uppercase " if a.isupper() else "lowercase ") + a for a in pair)
                         for pair in v["parents"])
            return f"Punnett square. Columns from left, {top}. Rows from top, {side}."
    if kind == "letter_box":
        letter = _label(v.get("letter", "?"))
        forms = {"upper": f"Uppercase {letter.upper()}.", "lower": f"Lowercase {letter.lower()}."}
        return forms.get(v.get("case"), " ".join(forms.values()))
    if kind in ("word_box", "sight_word_box"):
        return "Word in a box. " + _label(v.get("word", "?")) + "."
    if kind == "handwriting_lines":
        count = max(1, min(8, int(v.get("lines", 2))))
        return f"Writing rows, {count}. Each has a dashed middle line between two solid lines."
    from src.lms_agents.tools import mermaid_renderer
    if mermaid_renderer.kind_of(v):
        return _diagram_description(v)
    return ""


def drawing_description(visual: dict | None) -> str:
    """Public marks only. Omit a transcript when historical artwork cannot be safely read."""
    try:
        return _drawing_description(visual)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError, ArithmeticError, ET.ParseError):
        return ""


def _drawing_description(visual: dict | None) -> str:
    if not isinstance(visual, dict) or visual.get("hide_labels"):
        return ""

    kind = str(visual.get("type") or "").strip().lower()
    if kind == "specimen_photo":
        from src.lms_agents.tools import specimen_photos
        if entry := specimen_photos.get(visual.get("specimen")):
            return f"{entry['name']}, {entry['view']}. {specimen_photos.credit(visual['specimen'])}"
        return ""
    if kind == "input_output_table":
        kind = "function_table"
    if kind in ("data_table", "function_table"):
        headers = visual.get("headers") or []
        keys = headers
        if kind == "function_table":
            headers = [visual.get("x_label", "x"), visual.get("y_label", "y")]
            keys = ["x", "y"]
        if not headers:
            return ""
        lines = ["Table. " + " | ".join(map(_label, headers))]
        for row in visual.get("rows") or []:
            if isinstance(row, dict):
                cells = [row.get(k, "") for k in keys]
            elif isinstance(row, (list, tuple)):
                cells = list(row[:2] if kind == "function_table" else row)
                cells.extend([""] * (len(headers) - len(cells)))
            else:
                return ""
            lines.append(" | ".join(map(_label, cells)))
        return "\n".join(lines)
    if kind in ("bar_model", "tape_diagram") and visual.get("parts"):
        parts = [_label(p.get("label")) for p in visual["parts"] if isinstance(p, dict)]
        total = " Total " + _label(visual["total"]) + "." if visual.get("total") else ""
        return "Bar model, left to right. " + " | ".join(parts) + "." + total
    return _marks(kind, visual)


def has_placeholder(html: str) -> bool:
    """The visual renderer can return an error box in place of a drawing. Ignore CSS rules."""
    return bool(re.search(r"""<div\s+class=["']visual-placeholder(?:["']|\s)""", html, re.I))


def structured_drawings(row: dict) -> bool:
    """Identify cached files that predate complete graphic checks."""
    content = row.get("content_json")
    if not isinstance(content, dict):
        return False
    deck = content["deck"] if isinstance(content.get("deck"), dict) else {}
    return any(isinstance(item, dict) and item.get("visual") for group in
               (content.get("questions") or [], deck.get("teach") or [], [deck.get("worked_example")]) for item in group)


# A screenshot of a broken-image icon is also a failed drawing.
BROKEN_IMAGE = "images => images.some(image => !image.complete || !image.naturalWidth || !image.naturalHeight)"


@dataclass(frozen=True)
class Picture:
    png: bytes
    width_in: float
    height_in: float
    baseline_from_bottom_in: float | None = None


_archive_drawings = ContextVar("archive_drawings", default=None)


class _ArchiveDrawings:
    """One lazy browser on its own thread. Other renderers may start sync Playwright
    on the archive thread between captures. A sync Playwright loop cannot nest."""

    def __init__(self, worker):
        self.worker = worker
        self.cache = {}
        self.stack = ExitStack()
        self.browser = None

    def capture(self, *args):
        from playwright.sync_api import sync_playwright

        try:
            if self.browser is None:
                pw = self.stack.enter_context(sync_playwright())
                self.browser = pw.chromium.launch(args=["--no-sandbox"])
                self.stack.callback(self.browser.close)
            _capture_page(self.browser, *args, archive=True)
        except Exception:
            self.browser = None
            self.stack.close()
            raise


@contextmanager
def reuse_drawings():
    """One bounded, private cache for a single ZIP, including its paired slide variants."""
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="archive-drawings") as worker:
        archive = _ArchiveDrawings(worker)
        token = _archive_drawings.set(archive)
        try:
            yield
        finally:
            _archive_drawings.reset(token)
            if archive.browser is not None:
                worker.submit(archive.stack.close).result()


def sheet_css(meta: dict | None, theme: str | None) -> tuple[str, str, str]:
    """(the <style> blocks, body class, diagram theme) a sheet of this grade and theme renders
    its drawings with: the same look rule as ``template_renderer.render_template``."""
    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools import template_renderer as tr

    print_look = theme
    base = looks.base_theme(theme or "retro_earth")
    look = looks.look_for(meta, base)
    current = look or base
    token = looks.activate(meta, base)
    try:
        css = tr._base_css(current) + looks.css()
        body = "sheet-body" + looks.body_class()
    finally:
        looks.deactivate(token)
    return looks.apply_print_look(css, print_look), body, current


def _document(htmls: list[str], css: str, body_class: str, width_px: int, transparent: bool = False) -> str:
    holders = "".join(
        f'<div class="vx-row"><div class="vx" id="vx{i}">{html}</div></div>'
        for i, html in enumerate(htmls) if html
    )
    paper = "transparent" if transparent else "#fff"
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">' + css
        + f"<style>html,body{{margin:0;background:{paper}!important;}}"
        f".vx-row{{width:{width_px}px;padding:4px 0;}}"
        f".vx{{width:fit-content;max-width:100%;background:{paper};padding:4px;}}"
        ".vx > *{margin:0!important;}</style></head>"
        f'<body class="{body_class}">{holders}</body></html>'
    )


def draw(htmls: list[str], *, css: str = "", body_class: str = "", width_px: int = DEFAULT_WIDTH_PX,
         timeout_ms: int = 60_000, measure_baseline: bool = False, transparent: bool = False) -> list[Picture | None]:
    """One picture per drawing, in order; None where the HTML is empty or the
    drawing could not be captured. The caller decides whether an omitted drawing blocks delivery. ``transparent`` leaves the paper out of the picture,
    for an equation set in a line of text: a white box would hide whatever the
    line puts under it (Word's own PDF export draws text a little right of where
    it laid it out)."""
    out: list[Picture | None] = [None] * len(htmls)
    if not any(h and h.strip() for h in htmls):
        return out
    fragments = [h if h and h.strip() else "" for h in htmls]
    if measure_baseline:
        # An empty inline-block's bottom is on the surrounding text baseline. It adds no ink or width.
        marker = '<span data-vx-baseline style="display:inline-block;width:0;height:0;vertical-align:baseline"></span>'
        fragments = [h + marker if h else "" for h in fragments]
    doc = _document(fragments, css, body_class, width_px, transparent)
    archive = _archive_drawings.get()
    cache = archive.cache if archive is not None else None
    if cache is not None:
        # Include the entire styled document. Identical questions with different
        # labels, ink settings, widths or adjacent drawings must render separately.
        key = (hashlib.sha256(doc.encode()).digest(), len(htmls), measure_baseline, transparent, SCALE)
        if key in cache:
            return list(cache[key])
    pictures = _capture(doc, htmls, width_px, timeout_ms, measure_baseline, transparent, archive)
    if cache is not None and all(pictures):
        used = sum(len(p.png) for group in cache.values() for p in group)
        if used + sum(len(p.png) for p in pictures) <= 16 * 1024 * 1024:
            cache[key] = tuple(pictures)
    return pictures


def _capture(doc, htmls, width_px, timeout_ms, measure_baseline, transparent, archive):
    from playwright.sync_api import sync_playwright

    out = [None] * len(htmls)
    args = (out, doc, htmls, width_px, timeout_ms, measure_baseline, transparent)
    try:
        if archive is not None:
            archive.worker.submit(archive.capture, *args).result()
        else:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(args=["--no-sandbox"])
                try:
                    _capture_page(browser, *args, archive=False)
                finally:
                    browser.close()
    except Exception as exc:  # noqa: BLE001 - callers see missing pictures
        log.warning(f"[visual_images] browser unavailable: {type(exc).__name__}")
    return out


def _capture_page(browser, out, doc, htmls, width_px, timeout_ms, measure_baseline, transparent, *, archive):
    options = dict(offline=True, java_script_enabled=False, service_workers="block") if archive else {}
    context = browser.new_context(viewport={"width": width_px + 40, "height": 900}, device_scale_factor=SCALE,
                                  **options)
    try:
        page = context.new_page()
        page.set_default_timeout(timeout_ms)
        page.set_content(doc, wait_until="load")
        if archive:
            # No remote resources. Wait for actual font layout instead of a fixed idle delay per deck.
            page.evaluate("() => document.fonts.ready.then(() => true)")
        else:
            try:
                page.wait_for_load_state("networkidle", timeout=6_000)
            except Exception:  # noqa: BLE001 - a slow font must not hold the file
                pass
        for i, html in enumerate(htmls):
            if not html or not html.strip():
                continue
            try:
                node = page.locator(f"#vx{i}")
                if node.locator("img").evaluate_all(BROKEN_IMAGE):
                    continue
                box = node.bounding_box()
                if not box or box["width"] < 2 or box["height"] < 2:
                    continue
                png = node.screenshot(type="png", omit_background=transparent)
                below = None
                if measure_baseline:
                    depth_px = node.evaluate("""el => el.getBoundingClientRect().bottom -
                        el.querySelector('[data-vx-baseline]').getBoundingClientRect().bottom""")
                    below = max(0, min(depth_px, box["height"])) / PX_PER_INCH
                out[i] = Picture(png, box["width"] / PX_PER_INCH, box["height"] / PX_PER_INCH, below)
            except Exception as exc:  # noqa: BLE001 - one bad drawing is left out
                log.warning(f"[visual_images] drawing {i} not captured: {exc}")
    finally:
        context.close()
