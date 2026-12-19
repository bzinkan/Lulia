"""Use approved dimensions for exact unit grids. Never delegate geometry to text art."""
from __future__ import annotations

import html
import re

from src.lms_agents.tools import rectangle_plate

_DRAWING = re.compile(r"[\u2500-\u257f]{2}|[□▢]{2}|[+|][-=]{2,}[+|]")
_COUNT_ROWS = re.compile(
    r"\b(?:how many|number of|count(?: the)?)(?: (?:full|complete|equal|horizontal))? rows\b", re.I)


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
        'Do not use character art, repeated squares, typed tables or Markdown even if the plan asks for a diagram.'
    )


def _from_row(dimensions, name):
    if not dimensions or not isinstance(name, str):
        return None
    unit, rows = dimensions
    for label, length, width in rows:
        if label.casefold() == name.strip().casefold():
            return dict(type="rectangle_grid", name=label, columns=length, rows=width, unit=unit)
    return None


def _bound(dimensions, visual):
    exact = _from_row(dimensions, visual.get("name"))
    if not exact:
        return None
    if "compare" in visual:
        other = _from_row(dimensions, visual["compare"])
        if not other or other["name"] == exact["name"]:
            return None
        exact.update(compare=other["name"], other_columns=other["columns"], other_rows=other["rows"])
    if visual.get("edge_dots") is True:
        exact["edge_dots"] = True
    if visual.get("count_rows") is True:
        exact["count_rows"] = True
    return exact


def bind(shared, content):
    """Derive named measurements before independent review, ignoring authored geometry and labels."""
    for question in content.get("questions") or []:
        visual = question.get("visual") if isinstance(question, dict) else None
        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
            exact = _bound(rectangle_plate.dimensions(shared), visual)
            if exact and _COUNT_ROWS.search(str(question.get("question_text") or "")):
                exact["count_rows"] = True
            question["visual"] = exact or {"type": "rectangle_grid"}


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
    if any(k in v and type(v[k]) is not bool for k in ("edge_dots", "count_rows")):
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
    if v.get("edge_dots"):
        return details + " Dots mark unit intervals along the outside edges."
    return details + (" A dot marks each top left corner." if "compare" in v else " A dot marks the top left corner.")


def _panel(name, cols, rows, cell, left, box, edge_dots):
    width, height = cols * cell, rows * cell
    rules = "".join(f"M{x*cell} 0V{height}" for x in range(1, cols))
    rules += "".join(f"M0 {y*cell}H{width}" for y in range(1, rows))
    marks = '<circle r="4" fill="#102e2a"/>'
    if edge_dots:
        # Count endpoints once, including all four corners.
        points = [(x * cell, y) for x in range(cols + 1) for y in (0, height)]
        points.extend((x, y * cell) for y in range(1, rows) for x in (0, width))
        marks = "".join(f'<circle cx="{x}" cy="{y}" r="3.5" fill="#102e2a"/>' for x, y in points)
    size = 12 if len(name) > 18 else 15
    fit = f' textLength="{box-16}" lengthAdjust="spacingAndGlyphs"' if len(name) * size > box - 16 else ""
    return (
        f'<text x="{left+box/2}" y="16" text-anchor="middle" font-size="{size}"{fit} '
        f'font-weight="bold" fill="#143b32">{html.escape(name)}</text>'
        f'<g transform="translate({left+(box-width)/2},32)">'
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
    box = max(cols * cell + 20, 232)
    width, height = box * len(grids), rows * cell + 42
    panels = "".join(_panel(*g, cell, i * box, box, v.get("edge_dots")) for i, g in enumerate(grids))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(describe(v))}">{panels}</svg>'
    )
