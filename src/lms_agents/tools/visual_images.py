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
from contextlib import contextmanager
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


def _marks(kind, v):
    """Describe only deterministic, publicly drawn marks. Ignore arbitrary captions and reveal flags."""
    from src.lms_agents.tools import visual_renderer as vr

    if kind in vr._CLOCK_TYPES:
        return _clock_description(v)
    if kind == "number_line":
        return _line_description(v)
    if kind == "counting_objects":
        return _counting_description(v)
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


@contextmanager
def reuse_drawings():
    """One bounded, private cache for a single ZIP, including its paired slide variants."""
    token = _archive_drawings.set({})
    try:
        yield
    finally:
        _archive_drawings.reset(token)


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
    cache = _archive_drawings.get()
    if cache is not None:
        # Include the entire styled document. Identical questions with different
        # labels, ink settings, widths or adjacent drawings must render separately.
        key = (hashlib.sha256(doc.encode()).digest(), len(htmls), measure_baseline, transparent, SCALE)
        if key in cache:
            return list(cache[key])
    pictures = _capture(doc, htmls, width_px, timeout_ms, measure_baseline, transparent, cache is not None)
    if cache is not None and all(pictures):
        used = sum(len(p.png) for group in cache.values() for p in group)
        if used + sum(len(p.png) for p in pictures) <= 16 * 1024 * 1024:
            cache[key] = tuple(pictures)
    return pictures


def _capture(doc, htmls, width_px, timeout_ms, measure_baseline, transparent, archive):
    from playwright.sync_api import sync_playwright

    out = [None] * len(htmls)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            try:
                options = dict(offline=True, java_script_enabled=False, service_workers="block") if archive else {}
                page = browser.new_page(viewport={"width": width_px + 40, "height": 900}, device_scale_factor=SCALE,
                                        **options)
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
                browser.close()
    except Exception as exc:  # noqa: BLE001 - callers see missing pictures
        log.warning(f"[visual_images] browser unavailable: {exc}")
    return out
