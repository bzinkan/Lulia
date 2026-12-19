"""Use approved dimensions for exact unit grids. Never delegate geometry to text art."""
from __future__ import annotations

import html
import re

from src.lms_agents.tools import rectangle_plate

_DRAWING = re.compile(r"[\u2500-\u257f]{2}|[□▢]{2}|[+|][-=]{2,}[+|]")


def guidance(shared):
    if not rectangle_plate.supports(shared):
        return ""
    return (
        ' For one named rectangle set the question visual to {"type":"rectangle_grid","name":"ROW NAME"}. '
        'Use an exact existing row name. Code makes an unshaded unit grid, with the length horizontal '
        'and a starting dot at top left. No numbers or side labels are printed. State the unit in words. '
        'Ask about the visible grid or explicitly ask for a sketch on paper. Never claim arrows or other '
        'markers are present. Include any other givens in words. Do not ask pupils to draw on a typed slide. '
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


def bind(shared, content):
    """Derive named measurements before independent review, ignoring authored geometry and labels."""
    for question in content.get("questions") or []:
        visual = question.get("visual") if isinstance(question, dict) else None
        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
            exact = _from_row(rectangle_plate.dimensions(shared), visual.get("name"))
            question["visual"] = exact or {"type": "rectangle_grid"}


def issue(shared, content):
    dimensions = rectangle_plate.dimensions(shared)
    for n, q in enumerate(content.get("questions") or [], 1):
        if not isinstance(q, dict):
            continue
        visual = q.get("visual")
        if isinstance(visual, dict) and visual.get("type") == "rectangle_grid":
            if (visual != _from_row(dimensions, visual.get("name")) or not _valid(visual)):
                return f"Question {n} needs a rectangle from the selected table with exactly matching dimensions."
        if dimensions and _DRAWING.search(str(q.get("question_text") or "")):
            return (f"Question {n} uses typed drawing characters that can shift or miscount units. "
                    "Replace the drawing with a rectangle_grid visual named for one row, or state all givens in words.")


def _valid(v):
    return (all(type(v.get(k)) is int and 1 <= v[k] <= 20 for k in ("rows", "columns"))
            and isinstance(v.get("name"), str) and 0 < len(v["name"]) <= 28)


def describe(v):
    if not _valid(v):
        return ""
    return (f'{v["name"]}. Rectangle with {v["columns"]} columns and {v["rows"]} rows of unit squares. '
            'A dot marks the top left corner.')


def svg(v):
    """One scale on both axes, no answer overlay and a visible start for tracing."""
    if not _valid(v):
        raise ValueError("Invalid rectangle dimensions")
    cols, rows = v["columns"], v["rows"]
    cell = min(38, 292 // cols, 184 // rows)
    width, height = cols * cell, rows * cell
    rules = "".join(f"M{x*cell} 0V{height}" for x in range(1, cols))
    rules += "".join(f"M0 {y*cell}H{width}" for y in range(1, rows))
    title = html.escape(v["name"])
    box = max(width + 20, 232)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{box}" height="{height+42}" '
        f'viewBox="0 0 {box} {height+42}" role="img" aria-label="{html.escape(describe(v))}">'
        f'<text x="{box/2}" y="16" text-anchor="middle" font-size="{12 if len(v["name"]) > 18 else 15}" '
        f'font-weight="bold" fill="#143b32">{title}</text>'
        f'<g transform="translate({(box-width)/2},32)">'
        f'<path d="{rules}" stroke="#617773" stroke-width="1.3" fill="none"/>'
        f'<rect width="{width}" height="{height}" fill="none" stroke="#102e2a" stroke-width="2.5"/>'
        '<circle r="4" fill="#102e2a"/></g></svg>'
    )
