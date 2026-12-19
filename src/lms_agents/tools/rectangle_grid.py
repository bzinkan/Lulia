"""Use approved dimensions for exact unit grids. Never delegate geometry to text art."""
from __future__ import annotations

import html
import re

from src.lms_agents.tools import rectangle_plate

# Keep the existing download contract for older approved copies. Only new drafts
# can be sent back to the writer for spaced tiles, solution text and scaffolds.
_DRAWING = re.compile(r"[\u2500-\u257f]{2}|[□▢]{2}|[+|][-=]{2,}[+|]")
_SQUARE = r"[□▢■▣▪▫◻◼⬜⬛]"
_TYPED_GRID = re.compile(_DRAWING.pattern + "|" + _SQUARE + r"[\s\ufe0f]*" + _SQUARE)
_COUNT_ROWS = re.compile(
    r"\b(?:how many|number of|count(?: the)?)(?: (?:full|complete|equal|horizontal|vertical))? (?:rows|columns)\b",
    re.I)
_COUNT_INTERVALS = re.compile(
    r"\b(?:how many|number of|count(?: the)?)(?: (?:top|bottom|left|right|boundary|outside|unit|cell|"
    r"meter|metre|centimeter|centimetre|inch|foot|square)){0,3} (?:edges?|intervals?|spaces?|gaps?)\b",
    re.I)


def guidance(shared):
    if not rectangle_plate.supports(shared):
        return ""
    return (
        ' For one named rectangle set the question visual to {"type":"rectangle_grid","name":"ROW NAME"}. '
        'Use an exact existing row name. Code makes an unshaded unit grid, with the length horizontal '
        'and a starting dot at top left. Add "compare":"ANOTHER ROW NAME" for two grids at the same scale. '
        'For tracing intervals, "edge_dots":true replaces the starting dot with dots at every boundary mark. '
        'When pupils must count the rows, set "count_rows":true to give a countable description. '
        'No arrows, numbers or side labels are printed. State the unit and all other givens in words. '
        'Ask about the visible grid or explicitly ask for a sketch on paper. Do not ask pupils to draw on a typed slide. '
        'Use the visual field on the same question, never a picture in the prompt or scaffolds. '
        'For sketch tasks state the measurements and ask pupils to make their own model instead of showing it. '
        'Do not use character art, repeated squares, typed tables or Markdown in questions, keys or examples.'
    )


def _from_row(dimensions, name):
    if not dimensions or not isinstance(name, str):
        return None
    unit, rows = dimensions
    for label, length, width in rows:
        if label.casefold() == name.strip().casefold():
            return dict(type="rectangle_grid", name=label, columns=length, rows=width, unit=unit)
    return None


# Only explicit visual fields set these markings. Guessing them from text
# would change previously reviewed grids and can supply a pupil's answer.
_OPTIONS = ("edge_dots", "count_rows", "unmarked", "edge_bracket", "boundary_arrows")


def _valid_options(v):
    if any(k in v and type(v[k]) is not bool for k in _OPTIONS):
        return False
    if v.get("unmarked"):
        return not (v.get("edge_dots") or v.get("edge_bracket") or v.get("boundary_arrows"))
    # Arrows need a unique starting dot and clear space above the top side.
    return not (v.get("boundary_arrows") and (v.get("edge_dots") or v.get("edge_bracket")))


def _bound(dimensions, visual):
    if not _valid_options(visual):
        return None
    exact = _from_row(dimensions, visual.get("name"))
    if not exact:
        return None
    if "compare" in visual:
        other = _from_row(dimensions, visual["compare"])
        if not other or other["name"] == exact["name"]:
            return None
        exact.update(compare=other["name"], other_columns=other["columns"], other_rows=other["rows"])
    exact.update({k: True for k in _OPTIONS if visual.get(k)})
    return exact


GRID_TASKS = {"worksheet", "warm_up", "exit_ticket", "study_guide", "task_cards",
              "homework_packet", "student_slides", "quiz_test", "slide_deck"}
# A request to sketch is not a reference to an existing picture. Only infer
# geometry from an explicit reference, never from the lesson title or answer.
_DRAW_OWN = re.compile(r"\b(?:draw|sketch|make|create|construct) (?:[\w’'-]+ ){0,4}grids?\b", re.I)
_READ_GRID = re.compile(
    r"\b(?:(?:this|the|these|both|shown|given|printed|unit|square) grids?|"
    r"grids? (?:for|of|below|above|shown)|[\w.-]+['’]s grids?)\b", re.I)
_EDGE_MARKS = re.compile(
    r"\b(?:neighboring|consecutive|adjacent) (?:dots|marks)|\b(?:dots|marks) (?:at|along) (?:each|every)\b", re.I)


def _mentions(dimensions, stem):
    # Keep mention order. Do not silently disambiguate overlapping row names.
    found = []
    for name, _, _ in dimensions[1]:
        if match := re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", stem, re.I):
            found.append((match.start(), name))
    return [name for _, name in sorted(found)]


def _named_grid(text, name):
    label = re.escape(name)
    return re.search(rf"\b(?:{label}(?:['’]s)? (?:unit )?grids?|grids? (?:for|of) {label})\b", text, re.I)


def _needs_grid(text, names):
    if _DRAW_OWN.search(text) and not re.search(r"\b(?:on|in|using) (?:the |\w+['’]s )?grid\b", text, re.I):
        return False
    return _READ_GRID.search(text) or any(_named_grid(text, name) for name in names)


def _implied(dimensions, text):
    names = _mentions(dimensions, text)
    if (not names or not _needs_grid(text, names) or re.search(r"\b(?:or|either)\b", text, re.I)
            or not _named_grid(text, names[0])):
        return None
    if len(names) == 1 and re.search(r"\bgrid\b", text, re.I):
        return {"type": "rectangle_grid", "name": names[0]}
    if len(names) == 2 and re.search(rf"\bgrids (?:for|of) {re.escape(names[0])} and {re.escape(names[1])}\b",
                                     text, re.I):
        return {"type": "rectangle_grid", "name": names[0], "compare": names[1]}


def _slots(content, kind):
    for n, q in enumerate(content.get("questions") or [], 1):
        if isinstance(q, dict):
            yield f"Question {n}", q, str(q.get("question_text") or "")
    sc = content.get("scaffolds")
    if kind == "study_guide" and isinstance(sc, dict) and isinstance(sc.get("worked_examples"), list):
        for n, item in enumerate(sc["worked_examples"], 1):
            if isinstance(item, dict):
                yield f"The worked example {n}", item, str(item.get("problem") or "")


def bind(shared, content, *, order=None):
    """Build exact diagrams before review. Leave questions, answers and external art intact."""
    dimensions = rectangle_plate.dimensions(shared)
    kind = (order or {}).get("delivery") or (order or {}).get("output_template_id")
    infer = dimensions and kind in GRID_TASKS and order.get("package_mode") == "unit"
    for _, item, text in _slots(content, kind):
        visual = item.get("visual")
        if infer and visual is None:
            visual = _implied(dimensions, text)
        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
            exact = _bound(dimensions, visual)
            # Teaching slides also pass their worked explanation and private
            # notes here. Counting in a demonstration is not a scored prompt.
            if exact and (_COUNT_ROWS.search(text) or (kind != "slide_deck" and _COUNT_INTERVALS.search(text))):
                exact["count_rows"] = True
            if (exact and infer and not (exact.get("unmarked") or exact.get("boundary_arrows"))
                    and _EDGE_MARKS.search(text)):
                exact["edge_dots"] = True
            item["visual"] = exact or {"type": "rectangle_grid"}


def _typed(value):
    if isinstance(value, str):
        return bool(_TYPED_GRID.search(value))
    if isinstance(value, dict):
        return any(_typed(v) for v in value.values())
    return isinstance(value, list) and any(_typed(v) for v in value)


def authoring_issue(shared, content, kind):
    """One problem permits a targeted repair. Report multiple problems together
    so the writer's repair of a second broken question is never overwritten."""
    dimensions = rectangle_plate.dimensions(shared)
    if not dimensions:
        return None

    def problem(where, item, text):
        if _typed(item):
            fix = ("Place the named grid in the question visual or describe the measurements."
                   if kind in GRID_TASKS else "Describe the measurements in words.")
            return f"{where} uses typed drawing characters. {fix}"
        visual = item.get("visual")
        is_grid = isinstance(visual, dict) and visual.get("type") == "rectangle_grid"
        if kind == "vocab_cards":
            text += " " + str(item.get("explanation") or "")
        names = _mentions(dimensions, text)
        if is_grid:
            if kind not in GRID_TASKS:
                return f"{where} has no printable grid slot. State the measurements in words."
            if visual != _bound(dimensions, visual) or not _valid(visual):
                return f"{where} needs exactly matching dimensions from the approved table."
            if re.search(r"\bgrids\b", text, re.I) and "compare" not in visual:
                return f"{where} asks for two grids. Name both approved rows in the visual."
            shown = {g[0] for g in _grids(visual)}
            requested = {name for name in names if _named_grid(text, name)}
            if re.search(r"\bgrids\b", text, re.I) and len(names) == 2:
                requested = set(names)
            if names and _needs_grid(text, names) and (requested - shown or not shown.intersection(names)):
                return f"{where} names a different grid. Match the visual to the task."
        elif _needs_grid(text, names):
            if kind in GRID_TASKS:
                return f"{where} needs a named grid with the task or a self-contained description in words."
            if kind in {"vocab_cards", "key_terms"}:
                return f"{where} has no printable grid slot. State the measurements in words."
    issues = [message for slot in _slots(content, kind) if (message := problem(*slot))]
    if _typed(content.get("scaffolds")) or _typed(content.get("instructions")):
        issues.append("The lesson support uses typed drawing characters. Give measurements in words or use a supported grid.")
    if len(issues) > 1:
        return "The following items need visual repairs. " + " ".join(issues)
    return issues[0] if issues else None


def issue(shared, content):
    dimensions = rectangle_plate.dimensions(shared)
    for n, q in enumerate(content.get("questions") or [], 1):
        if not isinstance(q, dict):
            continue
        visual = q.get("visual")
        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
            if visual != _bound(dimensions, visual) or not _valid(visual):
                return f"Question {n} needs a rectangle from the selected table with exactly matching dimensions."
        if dimensions and _DRAWING.search(str(q.get("question_text") or "")):
            return (f"Question {n} uses typed drawing characters that can shift or miscount units. "
                    "Replace the drawing with a rectangle_grid visual named for one row, or state all givens in words.")


def _valid(v):
    if not _valid_options(v):
        return False
    keys = ("rows", "columns")
    labels = ("name",)
    if any(k in v for k in ("compare", "other_columns", "other_rows")):
        keys += ("other_rows", "other_columns")
        labels += ("compare",)
    return (all(type(v.get(k)) is int and 1 <= v[k] <= 20 for k in keys)
            and all(isinstance(v.get(k), str) and 0 < len(v[k]) <= 28 for k in labels)
            and v["name"].casefold() != v.get("compare", "").casefold())


def _grids(v):
    yield v["name"], v["columns"], v["rows"]
    if "compare" in v:
        yield v["compare"], v["other_columns"], v["other_rows"]


def describe(v):
    if not _valid(v):
        return ""
    if v.get("count_rows"):
        # Describe the visible lines so students can reason about the intervals.
        details = " ".join(f"{label}. Unit grid with {rows + 1} horizontal and {cols + 1} vertical lines "
                           "including the outside edges." for label, cols, rows in _grids(v))
    else:
        details = " ".join(f"{label}. Rectangle with {cols} columns and {rows} rows of unit squares."
                           for label, cols, rows in _grids(v))
    if "compare" in v:
        details += " The two grids use the same scale."
    if v.get("unmarked"):
        return details + (" Both grids are unmarked." if "compare" in v else " The grid is unmarked.")
    if v.get("edge_dots"):
        details += " Dots mark the endpoints of unit intervals along the outside edges."
    else:
        details += " A dot marks each top left corner." if "compare" in v else " A dot marks the top left corner."
    if v.get("edge_bracket"):
        details += " A bracket spans the first top interval from the left" + (" on each grid." if "compare" in v else ".")
    if v.get("boundary_arrows"):
        details += " Arrows point right across the top, down the right side, left along the bottom and up the left side."
    return details


def _arrows(width, height):
    # Draw outside the border so each tick remains countable. Even a single
    # cell in a tall grid has room for an arrowhead. No shared SVG marker IDs.
    pieces = []
    for x, y, angle, side in ((width/2, -10, 0, width), (width+10, height/2, 90, height),
                              (width/2, height+10, 180, width), (-10, height/2, 270, height)):
        half = max(6, min(20, side // 2 - 5))
        pieces.append(
            f'<path transform="translate({x},{y}) rotate({angle})" '
            f'd="M{-half} 0H{half} M{half-5} -4L{half} 0L{half-5} 4" '
            'stroke="#143b32" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>')
    return "".join(pieces)


def _panel(name, cols, rows, cell, left, box, top, v):
    width, height = cols * cell, rows * cell
    rules = "".join(f"M{x*cell} 0V{height}" for x in range(1, cols))
    rules += "".join(f"M0 {y*cell}H{width}" for y in range(1, rows))
    marks = '<circle r="4" fill="#102e2a"/>'
    if v.get("unmarked"):
        marks = ""
    elif v.get("edge_dots"):
        # Count endpoints once, including all four corners.
        points = [(x * cell, y) for x in range(cols + 1) for y in (0, height)]
        points.extend((x, y * cell) for y in range(1, rows) for x in (0, width))
        marks = "".join(f'<circle cx="{x}" cy="{y}" r="3.5" fill="#102e2a"/>' for x, y in points)
    if v.get("edge_bracket"):
        marks += (f'<path d="M0 -7V-14H{cell}V-7" fill="none" stroke="#143b32" '
                  'stroke-width="2.5" stroke-linejoin="round"/>')
    if v.get("boundary_arrows"):
        marks += _arrows(width, height)
    size = 12 if len(name) > 18 else 15
    fit = f' textLength="{box-16}" lengthAdjust="spacingAndGlyphs"' if len(name) * size > box - 16 else ""
    return (
        f'<text x="{left+box/2}" y="16" text-anchor="middle" font-size="{size}"{fit} '
        f'font-weight="bold" fill="#143b32">{html.escape(name)}</text>'
        f'<g transform="translate({left+(box-width)/2},{top})">'
        f'<path d="{rules}" stroke="#617773" stroke-width="1.3" fill="none"/>'
        f'<rect width="{width}" height="{height}" fill="none" stroke="#102e2a" stroke-width="2.5"/>'
        f'{marks}</g>'
    )


def svg(v):
    """One uniform scale for every cell and both drawings in a comparison."""
    if not _valid(v):
        raise ValueError("Invalid rectangle dimensions")
    grids = list(_grids(v))
    cols = max(g[1] for g in grids)
    rows = max(g[2] for g in grids)
    cell = min(38, (220 if len(grids) == 2 else 292) // cols, 184 // rows)
    margin = 20 if v.get("boundary_arrows") else 10
    top = 44 if v.get("edge_bracket") or v.get("boundary_arrows") else 32
    box = max(cols * cell + 2 * margin, 232)
    width, height = box * len(grids), rows * cell + top + margin
    panels = "".join(_panel(*g, cell, i * box, box, top, v) for i, g in enumerate(grids))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(describe(v))}">{panels}</svg>'
    )
