"""Printable scale drawings from a verified table. Only its public row labels and dimensions are used."""
from __future__ import annotations

import html
import re

from src.lms_agents.tools import lesson_collection
from src.lms_agents.tools.assessment_plan import subject_family

# One fully spelled-out legend per sheet. Compact labels leave room to write.
_UNITS = {
    "mm": ("millimeter", "millimetre"), "cm": ("centimeter", "centimetre"),
    "m": ("meter", "metre"), "km": ("kilometer", "kilometre"),
    "in": ("inch", "inches"), "ft": ("foot", "feet"), "yd": ("yard",), "mi": ("mile",),
    "unit": ("unit",),
}
_AXIS = re.compile(r"(length|width)(?:\s+in\s+([a-z]+)|\s*\(([a-z]+)\)|\s*\[([a-z]+)\]|\s+([a-z]+))", re.I)


def _unit(word):
    for symbol, names in _UNITS.items():
        if word == symbol or word in names or (symbol not in ("in", "ft") and word in [s + "s" for s in names]):
            return symbol
    return None


def _dimension(value):
    # A minimum of ten CSS pixels per cell keeps every line readable on a copier.
    if type(value) in (int, float) and 1 <= value <= 20 and int(value) == value:
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"(?:[1-9]|1[0-9]|20)(?:\.0+)?", value):
        return int(value.split(".")[0])
    return None


def dimensions(shared) -> tuple[str, list[tuple[str, int, int]]] | None:
    """Resolve a shared unit and (label, length, width) tuples, without dropping any row."""
    record = lesson_collection.table_fields(shared).get("record")
    if not record or len(record[0]) != 3:
        return None
    axes = {}
    for column, title in enumerate(record[0]):
        if match := _AXIS.fullmatch(title.casefold()):
            axis, *tokens = match.groups()
            unit = _unit(next(t for t in tokens if t))
            if not unit or axis in axes:
                return None
            axes[axis] = column, unit
    if set(axes) != {"length", "width"} or axes["length"][1] != axes["width"][1]:
        return None
    x, unit = axes["length"]
    y, _ = axes["width"]
    label = next(i for i in range(3) if i not in (x, y))
    if re.search(r"\b(area|perimeter|length|width|total|answer)\b", record[0][label], re.I):
        return None
    names, rectangles = set(), []
    for row in record[1:]:
        name, length, width = row[label], _dimension(row[x]), _dimension(row[y])
        if (not length or not width or not isinstance(name, str)
                or not re.fullmatch(r"[^\W_][\w .’'&-]{0,27}", name)
                or re.search(r"\b(area|perimeter|answers?)\b", name, re.I)
                or not any(c.isalpha() for c in name) or name.casefold() in names):
            return None
        names.add(name.casefold())
        rectangles.append((name, length, width))
    return unit, rectangles


def supports(shared) -> bool:
    """The same recognition rules for archive enumeration and the actual PDF."""
    return dimensions(shared) is not None


def preview_days(days: list, subject: str | None) -> list:
    """Derive the teacher's grid preview on response copies only, including after undo."""
    math = subject_family(subject) == "math"
    shown = []
    for source in days:
        if not isinstance(source, dict):
            shown.append(source)
            continue
        day = dict(source)
        day.pop("measurement_preview", None)
        shown.append(day)
        package = day.get("package_request")
        orders = day.get("work_orders")
        shared = day.get("lesson_connections")
        if (not math or not isinstance(package, dict) or package.get("mode") != "unit"
                or not isinstance(shared, dict) or shared.get("teacher_only")
                or not isinstance(orders, list) or not any(
                    isinstance(o, dict) and o.get("output_template_id") == "worksheet" for o in orders)):
            continue
        if measured := dimensions(shared):
            unit, rows = measured
            day["measurement_preview"] = {
                "unit": unit,
                "rectangles": [{"name": name, "columns": length, "rows": width} for name, length, width in rows],
            }
    return shown


_CSS = """
@page { size: Letter; margin:0 }
* { box-sizing:border-box }
body { margin:0; color:#123c36; font:18px/1.35 Arial,sans-serif; print-color-adjust:exact }
.sheet { width:816px; height:1054px; padding:44px 44px 38px; display:flex; flex-direction:column }
.sheet + .sheet { break-before:page }
header, .key, .fields, footer, .field { display:flex; align-items:center }
header, footer { justify-content:space-between }
header { border-bottom:2px solid #18473e; padding-bottom:13px }
h1, h2, p { margin:0 }
h1 { font:700 38px/1.15 Georgia,serif; letter-spacing:-1px }
.brand { font:700 25px/1 Georgia,serif }
.directions { margin:16px 0 12px }
.key { gap:12px; font-weight:bold; font-size:17px }
.key rect { fill:#f8e5af; stroke:#143831; stroke-width:2 }
.panels { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px; margin:19px 0 }
article { border:1.4px solid #8b9d98; border-radius:12px; display:grid;
          grid-template-rows:55px 216px 65px; padding:0 15px; break-inside:avoid }
article:nth-child(odd):last-child { grid-column:1 / -1 }
article:only-child { grid-template-rows:65px 478px 75px }
h2 { font-size:23px; line-height:1.15; letter-spacing:-.4px; align-self:center; overflow-wrap:anywhere }
h2.long { font-size:17px }
.grid { align-self:center; justify-self:center }
.fields { position:relative; border-top:1px solid #9cacaa; gap:17px; font-size:16px; font-weight:bold }
.field { flex:1; gap:6px }
.blank { flex:1; height:24px; min-width:45px; border-bottom:1.5px solid #203a34 }
footer { margin-top:auto; border-top:1.5px solid #788f88; gap:28px; padding-top:13px; font-size:16px }
footer span { white-space:nowrap; font-weight:bold }
"""


def _panel(name, length, width, cell, unit):
    # No per-item zoom. Center a common unit grid in each viewport. Interior
    # rulings are lighter than the continuous outline even when photocopied.
    w, h = length * cell, width * cell
    vertical = [f"M{x * cell} 0V{h}" for x in range(1, length)]
    horizontal = [f"M0 {y * cell}H{w}" for y in range(1, width)]
    path = "".join(vertical + horizontal)
    rules = f'<path d="{path}" stroke="#657e79" stroke-width="1.5"/>' if path else ""
    description = f"{name}. Grid with {length} {'column' if length == 1 else 'columns'} and {width} {'row' if width == 1 else 'rows'}."
    fields = "".join(f'<div class="field">{axis}<span class="blank" aria-label="blank"></span>{unit}</div>'
                     for axis in ("Length", "Width"))
    return f"""
    <article>
      <h2 class="{'long' if len(name) > 13 else ''}">{html.escape(name)}</h2>
      <svg xmlns="http://www.w3.org/2000/svg" class="grid" role="img" aria-label="{html.escape(description)}"
           width="{w+6}" height="{h+6}" viewBox="-3 -3 {w+6} {h+6}">
        {rules}<rect width="{w}" height="{h}" stroke="#113a33" stroke-width="3" fill="none"/>
      </svg>
      <div class="fields">{fields}</div>
    </article>"""


def _document(unit, rectangles):
    max_across = 676 if len(rectangles) <= 2 else 310
    max_down = 460 if len(rectangles) == 1 else 204
    cell = min(60, max_across // max(r[1] for r in rectangles), max_down // max(r[2] for r in rectangles))
    # Use a single column for two rows. Split longer tables across the pages
    # as evenly as possible, keeping the exact same unit length throughout.
    size = len(rectangles) if len(rectangles) <= 4 else (len(rectangles) + 1) // 2
    groups = [rectangles[i:i+size] for i in range(0, len(rectangles), size)]
    legend = "unit" if unit == "unit" else f"{_UNITS[unit][0]} ({unit})"
    pages = []
    for n, group in enumerate(groups, 1):
        panels = "".join(_panel(*r, cell, unit) for r in group)
        columns = "1fr" if len(group) <= 2 else "1fr 1fr"
        pages.append(f"""
        <section class="sheet">
        <header><h1>Compare rectangles</h1><span class="brand">Lulia</span></header>
        <p class="directions">Count across for length and down for width. Label both sides below each grid.</p>
        <div class="key">
          <svg width="25" height="25" aria-hidden="true"><rect x="2" y="2" width="21" height="21"/></svg>
          Each side of a small square represents 1 {legend}.
        </div>
        <div class="panels" style="grid-template-columns:{columns}">{panels}</div>
        <footer><p>Trace a side with your finger. Count the spaces between the lines.</p>
        <span>Page {n} of {len(groups)}</span></footer>
        </section>""")
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Compare rectangles</title>'
            f'<style>{_CSS}</style><body>{"".join(pages)}</body></html>'), len(groups)


def _pdf(page, unit, rectangles):
    import pymupdf

    source, count = _document(unit, rectangles)
    page.set_content(source, wait_until="load")
    if page.locator(".sheet, .panels, article, h2, .fields, .field").evaluate_all(
        "els => els.some(el => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)"
    ):
        raise ValueError("The rectangle grid labels do not fit the page.")
    data = page.pdf(format="Letter", print_background=True, prefer_css_page_size=True, tagged=True)
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if len(pdf) != count:
            raise ValueError("The rectangle grid pages did not print at the expected size.")
        # Drop the browser timestamp so retries with identical inputs produce the same plate.
        pdf.set_metadata({})
        pdf.set_metadata({"title": "Compare rectangles"})
        return pdf.tobytes(garbage=3, deflate=True, no_new_id=True)


def render(shared, *, page=None) -> bytes | None:
    """Render only supported tables. Reuse the archive's offline print page when available."""
    parsed = dimensions(shared)
    if not parsed:
        return None
    if page is not None:
        return _pdf(page, *parsed)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"], timeout=8000)
        try:
            tab = browser.new_page(java_script_enabled=False, offline=True, service_workers="block")
            tab.emulate_media(media="print")
            return _pdf(tab, *parsed)
        finally:
            browser.close()
