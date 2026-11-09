"""
Visual Renderer — converts structured visual data into inline SVG/HTML.

The Content Agent emits structured visual objects on questions instead of
bracketed text descriptions like "[Image: ten-frame with 5 dots]". This
module converts those objects into actual graphics that template renderers
can inline into worksheets, task cards, and other student-facing output.

A `visual` object on a question looks like:

    {
      "type": "ten_frame",
      "value": 5,
      "label": "Maya has 5 cookies"
    }

Each handler is responsible for one type. Unknown types fall through to a
labeled placeholder so the system never breaks if the LLM invents a type
we haven't implemented yet.

All output is self-contained inline SVG with no external dependencies.
Colors come from CSS custom properties set by template_renderer's theme
system (--t-primary, --t-text, --t-border) so visuals match the active
design theme automatically.

Visual types currently supported:
  K-2 math:    ten_frame, number_bond, counting_objects, base_ten_blocks
  3-5 math:    fraction_bar, fraction_circle, array, bar_model, area_model
  6-8 math:    number_line, coordinate_grid, equation_box
  9-12 math:   coordinate_grid (extended), function_table
  Science:     data_table, simple_diagram, labeled_diagram
  Diagrams:    cycle_diagram, flow_chart, timeline, concept_map (drawn by
               Mermaid in headless Chromium, see mermaid_renderer.py; the
               only types that are not hand-written SVG)
  ELA:         letter_box, word_box, handwriting_lines, picture_choice
  Generic:     placeholder
"""
import html
import logging
from typing import Any

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def render_visual(visual: Any) -> str:
    """
    Convert a structured visual dict into inline SVG/HTML.

    Returns an empty string if visual is None, empty, or malformed.
    Returns a labeled placeholder if the type is unknown.
    """
    if not visual or not isinstance(visual, dict):
        return ""

    vtype = visual.get("type", "").strip().lower()
    if not vtype:
        return ""

    handler = VISUAL_HANDLERS.get(vtype, _render_placeholder)
    try:
        body = handler(visual)
    except Exception as e:
        log.warning(f"[VisualRenderer] Failed to render {vtype}: {e}")
        body = _render_placeholder({"type": vtype, "label": f"({vtype})"})

    label = visual.get("label") or ""
    label_html = (
        f'<div class="visual-label">{html.escape(label)}</div>' if label else ""
    )
    return f'<div class="question-visual">{body}{label_html}</div>'


# ---------------------------------------------------------------------------
# CSS — appended once to template <style> via get_visual_css()
# ---------------------------------------------------------------------------

VISUAL_CSS = """
.question-visual {
  margin: 8px 0 12px 28px;
  padding: 8px 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}
.question-visual svg {
  display: block;
  max-width: 100%;
  height: auto;
}
.visual-label {
  font-size: 0.85em;
  color: var(--t-text-secondary, #78716C);
  font-style: italic;
}
.visual-placeholder {
  border: 2px dashed var(--t-border, #E7E5E4);
  background: var(--t-bg-tint, #FEF9F2);
  padding: 12px 16px;
  border-radius: 8px;
  color: var(--t-text-secondary, #78716C);
  font-size: 0.9em;
  font-style: italic;
}
.visual-placeholder strong {
  display: block;
  font-style: normal;
  color: var(--t-text, #1C1917);
  margin-bottom: 4px;
}
.hotspot-diagram img { border-radius: 8px; border: 1px solid var(--t-border, #E7E5E4); }
.mermaid-visual { width: 100%; }
.mermaid-visual svg { width: 100%; height: auto; }
.hotspot-legend {
  list-style: none; padding: 0; margin: 10px 0 0 0;
  display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 4px 12px;
}
.hotspot-legend li { font-size: 0.85em; color: var(--t-text, #1C1917); display: flex; align-items: center; gap: 6px; }
.hotspot-legend .legend-num {
  display: inline-flex; align-items: center; justify-content: center;
  width: 22px; height: 22px; border-radius: 50%;
  background: #F97316; color: white; font-weight: 700; font-size: 11px;
}
"""


def get_visual_css() -> str:
    """Return the CSS for visuals — embed inside a <style> tag."""
    return VISUAL_CSS


# ---------------------------------------------------------------------------
# Color helpers — use CSS variables so themes apply automatically
# ---------------------------------------------------------------------------

PRIMARY = "var(--t-primary, #F97316)"
PRIMARY_LIGHT = "var(--t-primary-light, #FB923C)"
PRIMARY_LIGHTER = "var(--t-primary-lighter, #FDBA74)"
PRIMARY_LIGHTEST = "var(--t-primary-lightest, #FED7AA)"
TEXT = "var(--t-text, #1C1917)"
TEXT_SECONDARY = "var(--t-text-secondary, #78716C)"
BORDER = "var(--t-border, #E7E5E4)"
BG = "var(--t-bg, #FFFFFF)"
BG_TINT = "var(--t-bg-tint, #FEF9F2)"


# ---------------------------------------------------------------------------
# K-2 Math visuals
# ---------------------------------------------------------------------------

def _render_ten_frame(v: dict) -> str:
    """
    Ten-frame: 2x5 grid with N filled cells.
    Required: value (int 0-10).
    """
    value = max(0, min(10, int(v.get("value", 0))))
    cell = 36
    margin = 6
    width = cell * 5 + margin * 2
    height = cell * 2 + margin * 2

    cells = []
    for i in range(10):
        row = i // 5
        col = i % 5
        x = margin + col * cell
        y = margin + row * cell
        filled = i < value
        fill = PRIMARY if filled else BG
        circle = ""
        if filled:
            circle = (
                f'<circle cx="{x + cell // 2}" cy="{y + cell // 2}" '
                f'r="{cell // 2 - 6}" fill="{BG}" stroke="none"/>'
            )
        cells.append(
            f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" '
            f'fill="{fill}" stroke="{TEXT}" stroke-width="2"/>{circle}'
        )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(cells)
        + "</svg>"
    )


def _render_number_bond(v: dict) -> str:
    """
    Number bond: whole circle with two part circles below, connected.
    Required: whole (int). Optional: part1, part2 (use "?" if missing).
    """
    whole = v.get("whole", "?")
    part1 = v.get("part1", "?")
    part2 = v.get("part2", "?")
    r = 28
    width = 200
    height = 130

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
  <line x1="100" y1="50" x2="55" y2="100" stroke="{TEXT}" stroke-width="2"/>
  <line x1="100" y1="50" x2="145" y2="100" stroke="{TEXT}" stroke-width="2"/>
  <circle cx="100" cy="30" r="{r}" fill="{PRIMARY_LIGHTEST}" stroke="{TEXT}" stroke-width="2"/>
  <text x="100" y="38" text-anchor="middle" font-size="22" font-weight="bold" fill="{TEXT}">{html.escape(str(whole))}</text>
  <circle cx="55" cy="100" r="{r}" fill="{BG}" stroke="{TEXT}" stroke-width="2"/>
  <text x="55" y="108" text-anchor="middle" font-size="22" font-weight="bold" fill="{TEXT}">{html.escape(str(part1))}</text>
  <circle cx="145" cy="100" r="{r}" fill="{BG}" stroke="{TEXT}" stroke-width="2"/>
  <text x="145" y="108" text-anchor="middle" font-size="22" font-weight="bold" fill="{TEXT}">{html.escape(str(part2))}</text>
</svg>"""


def _render_counting_objects(v: dict) -> str:
    """
    Row of N simple icons. K-1 counting practice.
    Required: count (int). Optional: icon (circle|square|star), label.
    """
    count = max(0, min(20, int(v.get("count", 0))))
    icon = v.get("icon", "circle")
    size = 28
    gap = 8
    margin = 6
    cols = min(10, count) if count > 0 else 1
    rows = max(1, (count + cols - 1) // cols) if count > 0 else 1
    width = margin * 2 + cols * (size + gap) - gap
    height = margin * 2 + rows * (size + gap) - gap

    objs = []
    for i in range(count):
        row = i // cols
        col = i % cols
        x = margin + col * (size + gap)
        y = margin + row * (size + gap)
        cx = x + size // 2
        cy = y + size // 2
        if icon == "square":
            objs.append(
                f'<rect x="{x}" y="{y}" width="{size}" height="{size}" '
                f'rx="4" fill="{PRIMARY_LIGHTER}" stroke="{TEXT}" stroke-width="2"/>'
            )
        elif icon == "star":
            # simple 5-pointed star centered at (cx, cy)
            r1 = size // 2
            r2 = r1 // 2
            points = []
            import math
            for k in range(10):
                angle = -math.pi / 2 + k * math.pi / 5
                rad = r1 if k % 2 == 0 else r2
                px = cx + rad * math.cos(angle)
                py = cy + rad * math.sin(angle)
                points.append(f"{px:.1f},{py:.1f}")
            objs.append(
                f'<polygon points="{" ".join(points)}" fill="{PRIMARY}" stroke="{TEXT}" stroke-width="1"/>'
            )
        else:  # circle default
            objs.append(
                f'<circle cx="{cx}" cy="{cy}" r="{size // 2 - 2}" '
                f'fill="{PRIMARY_LIGHTER}" stroke="{TEXT}" stroke-width="2"/>'
            )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(objs)
        + "</svg>"
    )


def _render_base_ten_blocks(v: dict) -> str:
    """
    Base-10 blocks: hundreds (10x10), tens (1x10), ones (1x1).
    Optional: hundreds, tens, ones (ints).
    """
    hundreds = max(0, min(9, int(v.get("hundreds", 0))))
    tens = max(0, min(20, int(v.get("tens", 0))))
    ones = max(0, min(20, int(v.get("ones", 0))))
    unit = 10
    gap_group = 16
    margin = 6

    pieces = []
    cursor_x = margin

    # Hundreds: 10x10 grid blocks
    for _ in range(hundreds):
        for r in range(10):
            for c in range(10):
                pieces.append(
                    f'<rect x="{cursor_x + c * unit}" y="{margin + r * unit}" '
                    f'width="{unit}" height="{unit}" fill="{PRIMARY_LIGHTER}" '
                    f'stroke="{TEXT}" stroke-width="0.5"/>'
                )
        # outer border
        pieces.append(
            f'<rect x="{cursor_x}" y="{margin}" width="{unit * 10}" height="{unit * 10}" '
            f'fill="none" stroke="{TEXT}" stroke-width="2"/>'
        )
        cursor_x += unit * 10 + gap_group

    # Tens: 1x10 columns
    for _ in range(tens):
        for r in range(10):
            pieces.append(
                f'<rect x="{cursor_x}" y="{margin + r * unit}" '
                f'width="{unit}" height="{unit}" fill="{PRIMARY_LIGHT}" '
                f'stroke="{TEXT}" stroke-width="0.5"/>'
            )
        pieces.append(
            f'<rect x="{cursor_x}" y="{margin}" width="{unit}" height="{unit * 10}" '
            f'fill="none" stroke="{TEXT}" stroke-width="2"/>'
        )
        cursor_x += unit + 4

    if tens:
        cursor_x += gap_group - 4

    # Ones: 1x1 squares stacked in rows of 5
    for i in range(ones):
        row = i // 5
        col = i % 5
        pieces.append(
            f'<rect x="{cursor_x + col * (unit + 2)}" y="{margin + row * (unit + 2)}" '
            f'width="{unit}" height="{unit}" fill="{PRIMARY}" stroke="{TEXT}" stroke-width="2"/>'
        )

    height = margin * 2 + unit * 10
    width = max(120, cursor_x + 5 * (unit + 2) + margin)
    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


# ---------------------------------------------------------------------------
# 3-5 Math visuals
# ---------------------------------------------------------------------------


def _render_fraction_bar(v: dict) -> str:
    """
    Fraction bar: rectangle divided into N parts with K shaded.
    Single: numerator (int), denominator (int).
    Comparison: bars (list of {numerator, denominator, label?}), stacked at
    equal length so different denominators stay proportional on one whole.
    (The old single-bar form sized the bar by its denominator, so a 1/2 bar was
    half the width of a 1/4 bar; every bar is now the same length.)
    """
    bars = v.get("bars")
    if not isinstance(bars, list) or not bars:
        bars = [v]
    bars = [b for b in bars if isinstance(b, dict)] or [v]
    width = 360
    margin = 6
    bar_h = 40
    gap = 10
    label_w = 48 if any(b.get("label") for b in bars) else 0
    height = margin * 2 + len(bars) * bar_h + (len(bars) - 1) * gap

    pieces = []
    y = margin
    for b in bars:
        denom = max(1, min(20, int(b.get("denominator", 1))))
        num = max(0, int(b.get("numerator", 0)))
        # Improper fractions / mixed numbers draw whole bars side by side
        # (19/8 -> three bars of eighths with 19 cells shaded).
        wholes = max(1, min(4, -(-num // denom)))
        num = min(num, denom * wholes)
        bar_gap = 8 if wholes > 1 else 0
        cell_w = (width - margin * 2 - label_w - bar_gap * (wholes - 1)) / (denom * wholes)
        for i in range(denom * wholes):
            x = margin + i * cell_w + bar_gap * (i // denom)
            fill = PRIMARY if i < num else BG
            pieces.append(
                f'<rect x="{x:.1f}" y="{y}" width="{cell_w:.1f}" height="{bar_h}" '
                f'fill="{fill}" stroke="{TEXT}" stroke-width="2"/>'
            )
        label = b.get("label")
        if label:
            pieces.append(
                f'<text x="{width - margin - label_w + 10}" y="{y + bar_h / 2 + 5:.1f}" '
                f'font-size="14" font-weight="600" fill="{TEXT}">{html.escape(str(label))}</text>'
            )
        y += bar_h + gap

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )




_CIRCLE_SIZE_WORDS = {"small": 0.65, "medium": 1.0, "large": 1.3}


def _circle_scale(size) -> float:
    """Per-circle whole size: a number (clamped 0.4-1.6) or small/medium/large."""
    if size is None:
        return 1.0
    if isinstance(size, str):
        word = size.strip().lower()
        if word in _CIRCLE_SIZE_WORDS:
            return _CIRCLE_SIZE_WORDS[word]
        size = word
    try:
        return max(0.4, min(1.6, float(size)))
    except (TypeError, ValueError):
        return 1.0


def _render_fraction_circle(v: dict) -> str:
    """
    Fraction circle: pie with N slices and K shaded.
    Single: numerator (int), denominator (int).
    Comparison: circles (list of {numerator, denominator, label?, size?}) side
    by side. `size` scales one circle's whole (0.4-1.6, default 1; the words
    small / medium / large also work) so "a large pizza and a small pizza" are
    drawn as wholes that visibly differ. The QA judge flagged two identical
    circles for exactly that stem.
    """
    import math

    circles = v.get("circles")
    if not isinstance(circles, list) or not circles:
        circles = [v]
    circles = [c for c in circles if isinstance(c, dict)] or [v]
    base_r = 50
    pad = 10
    gap = 12
    radii = [base_r * _circle_scale(c.get("size")) for c in circles]
    max_r = max(radii)
    has_labels = any(c.get("label") for c in circles)
    width = sum(2 * r + pad * 2 for r in radii) + gap * (len(circles) - 1)
    height = 2 * max_r + pad * 2 + (20 if has_labels else 0)
    cy = pad + max_r  # every circle sits on the same centre line

    pieces = []
    x_cursor = 0.0
    for c, r in zip(circles, radii):
        denom = max(1, min(16, int(c.get("denominator", 1))))
        num = max(0, min(denom, int(c.get("numerator", 0))))
        cx = x_cursor + pad + r
        x_cursor += 2 * r + pad * 2 + gap
        if denom == 1:
            pieces.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.0f}" '
                f'fill="{PRIMARY if num else BG}" stroke="{TEXT}" stroke-width="2"/>'
            )
        else:
            for i in range(denom):
                a1 = -math.pi / 2 + 2 * math.pi * i / denom
                a2 = -math.pi / 2 + 2 * math.pi * (i + 1) / denom
                x1 = cx + r * math.cos(a1)
                y1 = cy + r * math.sin(a1)
                x2 = cx + r * math.cos(a2)
                y2 = cy + r * math.sin(a2)
                large = 1 if (a2 - a1) > math.pi else 0
                path = (
                    f"M{cx:.1f},{cy:.1f} L{x1:.1f},{y1:.1f} "
                    f"A{r:.0f},{r:.0f} 0 {large},1 {x2:.1f},{y2:.1f} Z"
                )
                fill = PRIMARY if i < num else BG
                pieces.append(f'<path d="{path}" fill="{fill}" stroke="{TEXT}" stroke-width="2"/>')
        label = c.get("label")
        if label:
            pieces.append(
                f'<text x="{cx:.1f}" y="{2 * max_r + pad * 2 + 14:.0f}" text-anchor="middle" '
                f'font-size="14" font-weight="600" fill="{TEXT}">{html.escape(str(label))}</text>'
            )

    return (
        f'<svg width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


def _render_array(v: dict) -> str:
    """
    Array of dots for multiplication: rows × cols.
    Required: rows (int), cols (int).
    """
    rows = max(1, min(12, int(v.get("rows", 1))))
    cols = max(1, min(12, int(v.get("cols", 1))))
    spacing = 24
    r = 8
    margin = 12
    width = margin * 2 + (cols - 1) * spacing
    height = margin * 2 + (rows - 1) * spacing

    dots = []
    for i in range(rows):
        for j in range(cols):
            cx = margin + j * spacing
            cy = margin + i * spacing
            dots.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{PRIMARY}" '
                f'stroke="{TEXT}" stroke-width="1.5"/>'
            )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(dots)
        + "</svg>"
    )


def _render_bar_model(v: dict) -> str:
    """
    Tape diagram / bar model for word problems.
    Required: parts (list of {label, size?}). Optional: total (str).
    """
    parts = v.get("parts") or []
    if not parts:
        return _render_placeholder({"type": "bar_model", "label": "(no parts)"})

    total_label = v.get("total")

    def _size(p: dict) -> float:
        # Proportional lengths; decimals allowed (2 3/5 cups -> 2.6). int() used
        # to truncate them, so mixed-number bars came out mis-proportioned.
        try:
            return max(0.0, float(p.get("size", 1) or 0))
        except (TypeError, ValueError):
            return 1.0

    total_size = sum(_size(p) for p in parts) or float(len(parts))
    width = 360
    bar_height = 44
    margin = 6
    height = bar_height + margin * 2 + (24 if total_label else 0)

    segs = []
    cursor = margin
    palette = [PRIMARY, PRIMARY_LIGHT, PRIMARY_LIGHTER, PRIMARY_LIGHTEST]
    for idx, p in enumerate(parts):
        size = _size(p)
        seg_w = (width - margin * 2) * size / total_size
        label = str(p.get("label", ""))
        color = palette[idx % len(palette)]
        segs.append(
            f'<rect x="{cursor:.1f}" y="{margin}" width="{seg_w:.1f}" height="{bar_height}" '
            f'fill="{color}" stroke="{TEXT}" stroke-width="2"/>'
        )
        text_x = cursor + seg_w / 2
        text_y = margin + bar_height / 2 + 5
        segs.append(
            f'<text x="{text_x:.1f}" y="{text_y:.1f}" text-anchor="middle" '
            f'font-size="14" font-weight="600" fill="{TEXT}">{html.escape(label)}</text>'
        )
        cursor += seg_w

    total_html = ""
    if total_label:
        total_html = (
            f'<text x="{width // 2}" y="{margin + bar_height + 18}" text-anchor="middle" '
            f'font-size="13" fill="{TEXT_SECONDARY}">Total: {html.escape(str(total_label))}</text>'
        )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(segs)
        + total_html
        + "</svg>"
    )



def _render_hundredths_grid(v: dict) -> str:
    """
    10x10 grid for tenths and hundredths. `shaded` (0-100) cells in the primary
    colour, then `shaded_more` (0-100) cells in a lighter colour, so a sum such
    as 30/100 + 4/100 shows both parts. Cells fill row by row (each full row is
    one tenth) unless `fill` is "columns", for stems that say "3 of the 10
    columns are shaded" — the judge flagged a row-filled grid under that stem.
    """
    def _n(key: str) -> int:
        try:
            return max(0, min(100, int(v.get(key, 0) or 0)))
        except (TypeError, ValueError):
            return 0

    shaded = _n("shaded")
    more = min(_n("shaded_more"), 100 - shaded)
    by_columns = str(v.get("fill") or "rows").strip().lower() in ("columns", "column", "cols", "col")
    cell = 22
    margin = 6
    size = margin * 2 + cell * 10
    pieces = []
    for i in range(100):
        if by_columns:
            col, r = divmod(i, 10)
        else:
            r, col = divmod(i, 10)
        x = margin + col * cell
        y = margin + r * cell
        fill = PRIMARY if i < shaded else (PRIMARY_LIGHTER if i < shaded + more else BG)
        pieces.append(
            f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" '
            f'fill="{fill}" stroke="{TEXT}" stroke-width="1"/>'
        )
    pieces.append(
        f'<rect x="{margin}" y="{margin}" width="{cell * 10}" height="{cell * 10}" '
        f'fill="none" stroke="{TEXT}" stroke-width="2"/>'
    )
    return (
        f'<svg width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


def _render_area_model(v: dict) -> str:
    """
    Area model for multiplication. e.g. (20 + 3) × (10 + 4).
    Required: row_parts (list[int]), col_parts (list[int]).
    """
    row_parts = v.get("row_parts") or []
    col_parts = v.get("col_parts") or []
    if not row_parts or not col_parts:
        return _render_placeholder({"type": "area_model", "label": "(missing parts)"})

    cell_max = 70
    cell_min = 30
    total_rows = sum(row_parts)
    total_cols = sum(col_parts)
    label_pad = 36
    grid_w = 280
    grid_h = 200

    width = grid_w + label_pad
    height = grid_h + label_pad

    pieces = []
    # Column labels
    cursor_x = label_pad
    for cp in col_parts:
        cell_w = grid_w * cp / total_cols
        pieces.append(
            f'<text x="{cursor_x + cell_w / 2:.1f}" y="22" text-anchor="middle" '
            f'font-size="14" font-weight="600" fill="{TEXT}">{cp}</text>'
        )
        cursor_x += cell_w

    # Row labels and grid cells
    cursor_y = label_pad
    for rp in row_parts:
        cell_h = grid_h * rp / total_rows
        pieces.append(
            f'<text x="{label_pad - 8}" y="{cursor_y + cell_h / 2 + 5:.1f}" text-anchor="end" '
            f'font-size="14" font-weight="600" fill="{TEXT}">{rp}</text>'
        )
        cursor_x = label_pad
        for cp in col_parts:
            cell_w = grid_w * cp / total_cols
            product = rp * cp
            pieces.append(
                f'<rect x="{cursor_x:.1f}" y="{cursor_y:.1f}" '
                f'width="{cell_w:.1f}" height="{cell_h:.1f}" '
                f'fill="{PRIMARY_LIGHTEST}" stroke="{TEXT}" stroke-width="2"/>'
            )
            pieces.append(
                f'<text x="{cursor_x + cell_w / 2:.1f}" y="{cursor_y + cell_h / 2 + 5:.1f}" '
                f'text-anchor="middle" font-size="14" fill="{TEXT}">{product}</text>'
            )
            cursor_x += cell_w
        cursor_y += cell_h

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


# ---------------------------------------------------------------------------
# 6-12 Math visuals
# ---------------------------------------------------------------------------


def _parse_number(value, denominator=None):
    """Accept 3, "3", "2/3" or "1 1/2"; return a float or None."""
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    s = value.strip()
    try:
        return float(s)
    except ValueError:
        pass
    whole = 0.0
    if " " in s:
        w, s = s.split(" ", 1)
        try:
            whole = float(w)
        except ValueError:
            return None
    if "/" in s:
        a, b = s.split("/", 1)
        try:
            a, b = float(a), float(b)
        except ValueError:
            return None
        return (whole + a / b) if b else None
    return None


def _render_number_line(v: dict) -> str:
    """
    Number line with marks, optional highlights and arrows.
    Whole-number line: min, max, interval (numbers); highlights (numbers).
    Fraction line: denominator (int) ticks every 1/denominator and labels
    them as fractions ("1/6", "2/6", ... whole numbers plain); min/max default
    to 0..1; highlights may be fraction strings such as "2/3".
    """
    denom = v.get("denominator")
    try:
        denom = int(denom) if denom is not None else None
    except (TypeError, ValueError):
        denom = None
    if denom is not None and denom <= 0:
        denom = None

    nmin = float(v.get("min", 0))
    nmax = float(v.get("max", 1 if denom else 10))
    interval = (1.0 / denom) if denom else float(v.get("interval", 1))
    highlights = v.get("highlights") or []
    show_labels = v.get("show_labels", True)

    if nmax <= nmin or interval <= 0:
        return _render_placeholder({"type": "number_line", "label": "(invalid range)"})

    width = 460
    height = 70
    margin_x = 30
    line_y = 40
    span = nmax - nmin
    line_w = width - margin_x * 2
    tick_count = int(round(span / interval))
    if tick_count > 60:
        return _render_placeholder({"type": "number_line", "label": "(too many ticks)"})
    font_size = 12 if (denom or 1) < 10 else 10

    def x_for(n: float) -> float:
        return margin_x + (n - nmin) / span * line_w

    def label_for(n: float) -> str:
        if denom:
            k = int(round(n * denom))
            if k % denom == 0:
                return str(k // denom)
            whole, part = divmod(k, denom)
            return f"{part}/{denom}" if whole == 0 else f"{whole} {part}/{denom}"
        return str(int(round(n))) if abs(n - round(n)) < 1e-9 else f"{round(n, 4):g}"

    pieces = [
        f'<line x1="{margin_x}" y1="{line_y}" x2="{width - margin_x}" y2="{line_y}" '
        f'stroke="{TEXT}" stroke-width="2"/>',
        # Arrows
        f'<polygon points="{margin_x - 8},{line_y} {margin_x},{line_y - 6} {margin_x},{line_y + 6}" fill="{TEXT}"/>',
        f'<polygon points="{width - margin_x + 8},{line_y} {width - margin_x},{line_y - 6} {width - margin_x},{line_y + 6}" fill="{TEXT}"/>',
    ]

    # Tick marks (indexed, not accumulated, so 1/6 steps don't drift)
    for i in range(tick_count + 1):
        n = nmin + i * interval
        x = x_for(n)
        pieces.append(
            f'<line x1="{x:.1f}" y1="{line_y - 6}" x2="{x:.1f}" y2="{line_y + 6}" '
            f'stroke="{TEXT}" stroke-width="2"/>'
        )
        if show_labels:
            pieces.append(
                f'<text x="{x:.1f}" y="{line_y + 22}" text-anchor="middle" '
                f'font-size="{font_size}" fill="{TEXT}">{label_for(n)}</text>'
            )

    # Highlights
    for h in highlights:
        hv = _parse_number(h, denom)
        if hv is None or hv < nmin - 1e-9 or hv > nmax + 1e-9:
            continue
        x = x_for(hv)
        pieces.append(
            f'<circle cx="{x:.1f}" cy="{line_y}" r="7" '
            f'fill="{PRIMARY}" stroke="{TEXT}" stroke-width="2"/>'
        )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


def _render_coordinate_grid(v: dict) -> str:
    """
    Coordinate grid with optional points and lines.
    Optional: x_min, x_max, y_min, y_max (defaults -10..10),
              points (list of [x, y] or {x, y, label}),
              lines (list of {from: [x,y], to: [x,y]}).
    """
    x_min = int(v.get("x_min", -10))
    x_max = int(v.get("x_max", 10))
    y_min = int(v.get("y_min", -10))
    y_max = int(v.get("y_max", 10))
    points = v.get("points") or []
    lines = v.get("lines") or []

    if x_max <= x_min or y_max <= y_min:
        return _render_placeholder({"type": "coordinate_grid", "label": "(bad range)"})

    width = 280
    height = 280
    margin = 18
    plot_w = width - margin * 2
    plot_h = height - margin * 2

    def to_px(px: float, py: float) -> tuple[float, float]:
        sx = margin + (px - x_min) / (x_max - x_min) * plot_w
        sy = margin + (1 - (py - y_min) / (y_max - y_min)) * plot_h
        return sx, sy

    pieces = []
    # Light grid lines
    x = x_min
    while x <= x_max:
        sx, _ = to_px(x, 0)
        pieces.append(
            f'<line x1="{sx:.1f}" y1="{margin}" x2="{sx:.1f}" y2="{height - margin}" '
            f'stroke="{BORDER}" stroke-width="1"/>'
        )
        x += 1
    y = y_min
    while y <= y_max:
        _, sy = to_px(0, y)
        pieces.append(
            f'<line x1="{margin}" y1="{sy:.1f}" x2="{width - margin}" y2="{sy:.1f}" '
            f'stroke="{BORDER}" stroke-width="1"/>'
        )
        y += 1

    # Axes
    if x_min <= 0 <= x_max:
        zero_x, _ = to_px(0, 0)
        pieces.append(
            f'<line x1="{zero_x:.1f}" y1="{margin}" x2="{zero_x:.1f}" y2="{height - margin}" '
            f'stroke="{TEXT}" stroke-width="2"/>'
        )
    if y_min <= 0 <= y_max:
        _, zero_y = to_px(0, 0)
        pieces.append(
            f'<line x1="{margin}" y1="{zero_y:.1f}" x2="{width - margin}" y2="{zero_y:.1f}" '
            f'stroke="{TEXT}" stroke-width="2"/>'
        )

    # Lines
    for line in lines:
        try:
            f_pt = line.get("from")
            t_pt = line.get("to")
            x1, y1 = to_px(float(f_pt[0]), float(f_pt[1]))
            x2, y2 = to_px(float(t_pt[0]), float(t_pt[1]))
            pieces.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{PRIMARY}" stroke-width="2.5"/>'
            )
        except Exception:
            continue

    # Points
    for pt in points:
        try:
            if isinstance(pt, dict):
                px = float(pt.get("x", 0))
                py = float(pt.get("y", 0))
                label = pt.get("label", "")
            else:
                px = float(pt[0])
                py = float(pt[1])
                label = ""
            sx, sy = to_px(px, py)
            pieces.append(
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="5" '
                f'fill="{PRIMARY}" stroke="{TEXT}" stroke-width="1.5"/>'
            )
            if label:
                pieces.append(
                    f'<text x="{sx + 8:.1f}" y="{sy - 8:.1f}" font-size="12" '
                    f'fill="{TEXT}">{html.escape(str(label))}</text>'
                )
        except Exception:
            continue

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


def _render_equation_box(v: dict) -> str:
    """
    Vertically stacked equation (K-2 / 3-5 math).
    Required: top (str), bottom (str), operator ('+' or '-' or '×' or '÷').
    """
    top = str(v.get("top", ""))
    bottom = str(v.get("bottom", ""))
    op = str(v.get("operator", "+"))
    width = 130
    height = 130

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
  <text x="100" y="42" text-anchor="end" font-size="36" font-family="monospace" font-weight="600" fill="{TEXT}">{html.escape(top)}</text>
  <text x="40" y="84" text-anchor="middle" font-size="36" font-family="monospace" fill="{TEXT}">{html.escape(op)}</text>
  <text x="100" y="84" text-anchor="end" font-size="36" font-family="monospace" font-weight="600" fill="{TEXT}">{html.escape(bottom)}</text>
  <line x1="20" y1="98" x2="115" y2="98" stroke="{TEXT}" stroke-width="3"/>
</svg>"""


def _render_function_table(v: dict) -> str:
    """
    Function input/output table for 6-12 math.
    Required: rows (list of {x, y} or [x, y]).
    Optional: x_label, y_label.
    """
    rows = v.get("rows") or []
    if not rows:
        return _render_placeholder({"type": "function_table", "label": "(no rows)"})
    x_label = v.get("x_label", "x")
    y_label = v.get("y_label", "y")

    cells = ['<thead><tr>',
             f'<th>{html.escape(x_label)}</th>',
             f'<th>{html.escape(y_label)}</th>',
             '</tr></thead><tbody>']
    for r in rows:
        if isinstance(r, dict):
            x = r.get("x", "")
            y = r.get("y", "")
        else:
            x = r[0] if len(r) > 0 else ""
            y = r[1] if len(r) > 1 else ""
        cells.append(
            f'<tr><td>{html.escape(str(x))}</td><td>{html.escape(str(y))}</td></tr>'
        )
    cells.append("</tbody>")

    return (
        f'<table class="visual-table" style="border-collapse:collapse;font-size:14px;">'
        + "".join(cells)
        + "</table>"
        + "<style>.visual-table th,.visual-table td{border:2px solid "
        + TEXT
        + ";padding:6px 14px;text-align:center;}"
        + ".visual-table th{background:"
        + PRIMARY_LIGHTEST
        + ";}</style>"
    )


# ---------------------------------------------------------------------------
# Science visuals
# ---------------------------------------------------------------------------

def _render_data_table(v: dict) -> str:
    """
    Generic data table for science worksheets.
    Required: headers (list of str), rows (list of lists or list of dicts).
    """
    headers = v.get("headers") or []
    rows = v.get("rows") or []
    if not headers:
        return _render_placeholder({"type": "data_table", "label": "(no headers)"})

    parts = ['<table class="visual-table" style="border-collapse:collapse;font-size:14px;">',
             "<thead><tr>"]
    for h in headers:
        parts.append(f'<th>{html.escape(str(h))}</th>')
    parts.append("</tr></thead><tbody>")

    for r in rows:
        parts.append("<tr>")
        if isinstance(r, dict):
            for h in headers:
                parts.append(f'<td>{html.escape(str(r.get(h, "")))}</td>')
        else:
            for cell in r:
                parts.append(f'<td>{html.escape(str(cell))}</td>')
            # pad if short
            for _ in range(len(headers) - len(r)):
                parts.append("<td></td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")

    return (
        "".join(parts)
        + "<style>.visual-table th,.visual-table td{border:2px solid "
        + TEXT
        + ";padding:6px 12px;text-align:center;}"
        + ".visual-table th{background:"
        + PRIMARY_LIGHTEST
        + ";}</style>"
    )


def _render_labeled_diagram(v: dict) -> str:
    """
    Labeled-diagram task. The diagram itself is printed or projected by the
    teacher (no drawing here); the labels become the work: numbered label lines
    with a label bank for the student (`hide_labels` true, chat-first Phase 4) or
    the numbered labels in place for the key.
    Required: subject (str). Optional: labels (list of str), hide_labels (bool).
    """
    subject = v.get("subject", "diagram")
    labels = [str(l) for l in (v.get("labels") or []) if str(l or "").strip()]
    hide = bool(v.get("hide_labels"))
    if not labels:
        return (
            f'<div class="visual-placeholder">'
            f'<strong>Diagram: {html.escape(str(subject))}</strong>'
            f'<div>Teacher: insert printed or projected diagram here.</div>'
            f'</div>'
        )
    if hide:
        bank = "".join(
            f'<span style="display:inline-block;padding:2px 10px;margin:2px 4px 2px 0;border:1px solid {BORDER};'
            f'border-radius:8px;background:{BG};font-weight:700;">{html.escape(l)}</span>'
            for l in sorted(labels, key=str.lower)
        )
        rows = "".join(
            f'<li style="margin:6px 0;"><span style="display:inline-block;min-width:1.4em;font-weight:700;color:{PRIMARY};">{i}.</span>'
            f'<span style="display:inline-block;width:55%;border-bottom:1.5px solid {TEXT};height:1.1em;vertical-align:bottom;"></span></li>'
            for i in range(1, len(labels) + 1)
        )
        return (
            f'<div class="visual-placeholder" style="text-align:left;">'
            f'<strong>Label the {html.escape(str(subject))}</strong>'
            f'<div style="font-size:0.85em;color:{TEXT_SECONDARY};">Teacher: print or project the diagram with the numbers 1-{len(labels)} on it.</div>'
            f'<div style="margin:8px 0 4px;"><span style="font-size:0.8em;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:{TEXT_SECONDARY};">Word bank</span><br>{bank}</div>'
            f'<ol style="list-style:none;margin:6px 0 0;padding:0;">{rows}</ol>'
            f'</div>'
        )
    label_html = "".join(
        f'<li style="margin:2px 0;"><span style="font-weight:700;color:{PRIMARY};">{i}.</span> {html.escape(l)}</li>'
        for i, l in enumerate(labels, 1)
    )
    return (
        f'<div class="visual-placeholder" style="text-align:left;">'
        f'<strong>Diagram: {html.escape(str(subject))}</strong>'
        f'<div style="font-size:0.85em;color:{TEXT_SECONDARY};">Teacher: print or project the diagram with the numbers 1-{len(labels)} on it.</div>'
        f'<ol style="list-style:none;margin:6px 0 0;padding:0;font-size:0.95em;">{label_html}</ol>'
        f'</div>'
    )

# ---------------------------------------------------------------------------
# ELA visuals
# ---------------------------------------------------------------------------

def _render_letter_box(v: dict) -> str:
    """
    Large letter box for K-2 phonics.
    Required: letter (str). Optional: case ('upper' | 'lower' | 'both').
    """
    letter = str(v.get("letter", "?"))
    case = v.get("case", "both")
    if case == "upper":
        display = letter.upper()
    elif case == "lower":
        display = letter.lower()
    else:
        display = f"{letter.upper()} {letter.lower()}"
    return (
        f'<svg width="120" height="80" viewBox="0 0 120 80" xmlns="http://www.w3.org/2000/svg">'
        f'<rect x="2" y="2" width="116" height="76" rx="8" fill="{PRIMARY_LIGHTEST}" '
        f'stroke="{TEXT}" stroke-width="2"/>'
        f'<text x="60" y="58" text-anchor="middle" font-size="48" font-weight="bold" '
        f'fill="{TEXT}" font-family="serif">{html.escape(display)}</text>'
        f'</svg>'
    )


def _render_word_box(v: dict) -> str:
    """
    Word box for sight word practice or vocabulary.
    Required: word (str).
    """
    word = str(v.get("word", "?"))
    width = max(80, len(word) * 18 + 20)
    return (
        f'<svg width="{width}" height="50" viewBox="0 0 {width} 50" xmlns="http://www.w3.org/2000/svg">'
        f'<rect x="2" y="2" width="{width - 4}" height="46" rx="6" fill="{BG}" '
        f'stroke="{TEXT}" stroke-width="2"/>'
        f'<text x="{width // 2}" y="33" text-anchor="middle" font-size="22" '
        f'font-weight="600" fill="{TEXT}">{html.escape(word)}</text>'
        f'</svg>'
    )


def _render_handwriting_lines(v: dict) -> str:
    """
    3-line handwriting paper (K-2 writing).
    Required: lines (int, default 2).
    """
    lines = max(1, min(8, int(v.get("lines", 2))))
    line_h = 38
    margin = 6
    width = 460
    height = margin * 2 + lines * (line_h + 8)

    pieces = []
    cursor_y = margin
    for _ in range(lines):
        # top solid
        pieces.append(
            f'<line x1="{margin}" y1="{cursor_y}" x2="{width - margin}" y2="{cursor_y}" '
            f'stroke="{TEXT}" stroke-width="1.5"/>'
        )
        # mid dashed
        pieces.append(
            f'<line x1="{margin}" y1="{cursor_y + line_h // 2}" x2="{width - margin}" '
            f'y2="{cursor_y + line_h // 2}" stroke="{TEXT_SECONDARY}" '
            f'stroke-width="1" stroke-dasharray="4,4"/>'
        )
        # baseline solid
        pieces.append(
            f'<line x1="{margin}" y1="{cursor_y + line_h}" x2="{width - margin}" '
            f'y2="{cursor_y + line_h}" stroke="{TEXT}" stroke-width="1.5"/>'
        )
        cursor_y += line_h + 8

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


def _render_picture_choice(v: dict) -> str:
    """
    Row of placeholder picture boxes for circle-the-picture activities.
    Required: count (int) OR options (list of str labels).
    """
    options = v.get("options")
    if options:
        labels = [str(o) for o in options]
    else:
        count = max(1, min(6, int(v.get("count", 3))))
        labels = [f"({chr(65 + i)})" for i in range(count)]

    box_w = 80
    gap = 12
    margin = 6
    width = margin * 2 + len(labels) * (box_w + gap) - gap
    height = 100

    pieces = []
    for i, lbl in enumerate(labels):
        x = margin + i * (box_w + gap)
        pieces.append(
            f'<rect x="{x}" y="{margin}" width="{box_w}" height="80" rx="8" '
            f'fill="{BG}" stroke="{TEXT}" stroke-width="2"/>'
        )
        pieces.append(
            f'<text x="{x + box_w // 2}" y="50" text-anchor="middle" '
            f'font-size="14" fill="{TEXT_SECONDARY}">picture</text>'
        )
        pieces.append(
            f'<text x="{x + box_w // 2}" y="74" text-anchor="middle" '
            f'font-size="14" font-weight="600" fill="{TEXT}">{html.escape(lbl)}</text>'
        )

    return (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(pieces)
        + "</svg>"
    )


# ---------------------------------------------------------------------------
# Geometry — polygons, angles, triangles
# ---------------------------------------------------------------------------

def _render_polygon(v: dict) -> str:
    """
    Polygon renderer. Required: sides (int, 3-12) or vertices (list of [x,y]).
    Optional:
      - regular (bool, default True for 3-12 sides without vertices)
      - side_labels (list of strings aligned to each side)
      - angle_labels (list of strings aligned to each vertex, e.g. "90°")
      - label (caption below the shape)
      - highlighted_side (1-based index of a side to emphasize)
    """
    import math as _math
    size = 160
    cx, cy = size / 2, size / 2
    radius = size * 0.42

    sides = int(v.get("sides") or 0)
    vertices = v.get("vertices")
    if vertices and isinstance(vertices, list) and len(vertices) >= 3:
        # Normalize user-provided vertices to the view box
        xs = [float(p[0]) for p in vertices]
        ys = [float(p[1]) for p in vertices]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span = max(max_x - min_x, max_y - min_y) or 1
        pts = []
        for x, y in zip(xs, ys):
            nx = ((x - min_x) / span) * (size * 0.82) + size * 0.09
            ny = ((y - min_y) / span) * (size * 0.82) + size * 0.09
            pts.append((nx, ny))
    elif 3 <= sides <= 12:
        # Regular polygon inscribed in a circle. Start at top (angle -pi/2).
        pts = []
        for i in range(sides):
            theta = -_math.pi / 2 + (2 * _math.pi * i / sides)
            pts.append((cx + radius * _math.cos(theta), cy + radius * _math.sin(theta)))
    else:
        return _render_placeholder({"type": "polygon", "label": "(invalid polygon spec)"})

    side_labels = v.get("side_labels") or []
    angle_labels = v.get("angle_labels") or []
    highlighted = v.get("highlighted_side")
    n = len(pts)

    points_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    pieces = [
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg">',
        f'<polygon points="{points_attr}" fill="var(--t-secondary-tint, #FEF3E7)" '
        f'stroke="var(--t-text, #1C1917)" stroke-width="2"/>',
    ]

    # Highlighted side
    if highlighted and 1 <= highlighted <= n:
        a = pts[highlighted - 1]
        b = pts[highlighted % n]
        pieces.append(
            f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
            f'stroke="var(--t-primary, #F97316)" stroke-width="4"/>'
        )

    # Side labels — place at each edge midpoint, offset outward
    for i, label in enumerate(side_labels[:n]):
        if not label:
            continue
        a = pts[i]
        b = pts[(i + 1) % n]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        # Offset outward from the polygon center
        dx, dy = mx - cx, my - cy
        norm = (dx * dx + dy * dy) ** 0.5 or 1
        tx = mx + dx / norm * 12
        ty = my + dy / norm * 12 + 4
        pieces.append(
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" '
            f'font-size="11" fill="var(--t-text, #1C1917)">{html.escape(str(label))}</text>'
        )

    # Angle labels at each vertex, offset slightly inward
    for i, label in enumerate(angle_labels[:n]):
        if not label:
            continue
        a = pts[i]
        dx, dy = cx - a[0], cy - a[1]
        norm = (dx * dx + dy * dy) ** 0.5 or 1
        tx = a[0] + dx / norm * 16
        ty = a[1] + dy / norm * 16 + 3
        pieces.append(
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" '
            f'font-size="10" fill="var(--t-primary, #F97316)" font-weight="600">{html.escape(str(label))}</text>'
        )

    pieces.append('</svg>')
    return "".join(pieces)


def _render_angle(v: dict) -> str:
    """
    Two rays meeting at a vertex, optionally with an arc + measurement label.
    Fields:
      - degrees (number, 0-360): the angle measure between the two rays
      - measure_label (str): what to show at the arc (defaults to "{degrees}°")
      - arm_length (number, default 70): pixel length of each arm
      - orientation (number, default 0): degrees to rotate the whole figure
      - show_arc (bool, default True)
      - label (caption)
    """
    import math as _math
    size = 180
    cx, cy = size / 2, size * 0.7  # vertex near bottom-center

    try:
        degrees = float(v.get("degrees", 45))
    except (TypeError, ValueError):
        degrees = 45.0
    degrees = max(0.1, min(359.9, degrees))
    arm = float(v.get("arm_length", 70))
    orientation = float(v.get("orientation", 0))
    show_arc = v.get("show_arc", True)

    # Arm 1 extends rightward by default (orientation == 0)
    angle1 = orientation  # in degrees, 0 = east
    angle2 = orientation + degrees

    def ray_endpoint(deg, length):
        rad = _math.radians(deg)
        return (cx + length * _math.cos(rad), cy - length * _math.sin(rad))

    x1, y1 = ray_endpoint(angle1, arm)
    x2, y2 = ray_endpoint(angle2, arm)

    pieces = [
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" xmlns="http://www.w3.org/2000/svg">',
        # Arm 1
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
        f'stroke="var(--t-text, #1C1917)" stroke-width="2" stroke-linecap="round"/>',
        # Arm 2
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="var(--t-text, #1C1917)" stroke-width="2" stroke-linecap="round"/>',
        # Vertex dot
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.5" fill="var(--t-text, #1C1917)"/>',
    ]

    if show_arc:
        # Right angles get a small square marker; other angles get an arc
        if abs(degrees - 90) < 0.5:
            mid_rad = _math.radians(angle1 + degrees / 2)
            dx = 14 * _math.cos(mid_rad)
            dy = -14 * _math.sin(mid_rad)
            perp_rad = mid_rad - _math.pi / 2
            sx = 10 * _math.cos(perp_rad)
            sy = -10 * _math.sin(perp_rad)
            sq_points = [
                (cx + dx - sx / 2, cy + dy - sy / 2),
                (cx + dx + sx / 2, cy + dy + sy / 2),
            ]
            # Simpler: just draw a small square rotated at the bisector
            arc_r = 14
            p1 = (cx + arc_r * _math.cos(_math.radians(angle1)), cy - arc_r * _math.sin(_math.radians(angle1)))
            p2 = (cx + arc_r * _math.cos(_math.radians(angle2)), cy - arc_r * _math.sin(_math.radians(angle2)))
            pc = (cx + arc_r * 1.414 * _math.cos(mid_rad), cy - arc_r * 1.414 * _math.sin(mid_rad))
            pieces.append(
                f'<path d="M {p1[0]:.1f} {p1[1]:.1f} L {pc[0]:.1f} {pc[1]:.1f} L {p2[0]:.1f} {p2[1]:.1f}" '
                f'fill="none" stroke="var(--t-primary, #F97316)" stroke-width="1.5"/>'
            )
        else:
            arc_r = 22
            large = 1 if degrees > 180 else 0
            p1 = (cx + arc_r * _math.cos(_math.radians(angle1)), cy - arc_r * _math.sin(_math.radians(angle1)))
            p2 = (cx + arc_r * _math.cos(_math.radians(angle2)), cy - arc_r * _math.sin(_math.radians(angle2)))
            pieces.append(
                f'<path d="M {p1[0]:.1f} {p1[1]:.1f} A {arc_r} {arc_r} 0 {large} 0 {p2[0]:.1f} {p2[1]:.1f}" '
                f'fill="none" stroke="var(--t-primary, #F97316)" stroke-width="1.5"/>'
            )

    # Measure label at the arc midpoint
    measure_text = v.get("measure_label") or f"{int(degrees)}°"
    mid_rad = _math.radians(angle1 + degrees / 2)
    lx = cx + 38 * _math.cos(mid_rad)
    ly = cy - 38 * _math.sin(mid_rad) + 4
    pieces.append(
        f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
        f'font-size="12" fill="var(--t-primary, #F97316)" font-weight="600">{html.escape(measure_text)}</text>'
    )

    pieces.append('</svg>')
    return "".join(pieces)


# ---------------------------------------------------------------------------
# Generic placeholder
# ---------------------------------------------------------------------------

def _render_placeholder(v: dict) -> str:
    """
    Fallback for unknown visual types. Renders a styled box with the
    type name and any description so the teacher knows what was intended.
    """
    vtype = v.get("type", "image")
    label = v.get("label") or v.get("description") or v.get("subject") or ""
    label_safe = html.escape(str(label)) if label else ""
    return (
        f'<div class="visual-placeholder">'
        f'<strong>{html.escape(str(vtype))}</strong>'
        + (f'<div>{label_safe}</div>' if label_safe else "")
        + "</div>"
    )


# ---------------------------------------------------------------------------
# Type registry
# ---------------------------------------------------------------------------

def _render_hotspot_diagram(v: dict) -> str:
    """
    AI-generated labeled diagram with optional hotspot coordinates.
    Input shape (populated by hotspot_diagram_generator):
      { "type": "hotspot_diagram",
        "image_url": "https://...",
        "image_width": 1024, "image_height": 1024,
        "hotspots": [{"label": "nucleus", "x": 234, "y": 156, "w": 80, "h": 80}, ...],
        "parts": ["nucleus", ...],      # fallback if image not yet generated
        "subject": "plant cell" }

    For worksheets this renders the image with numbered circles overlaid
    on each hotspot so students can identify parts for paper-based
    answering. For interactive activities the PlayHotspotLabeling React
    component reads image_url + hotspots directly and handles clicks —
    this renderer output is ignored in that path.
    """
    image_url = v.get("image_url")
    if not image_url:
        # Diagram not yet generated — show a titled placeholder
        subject = v.get("subject") or "diagram"
        parts = v.get("parts") or []
        parts_str = ", ".join(parts[:6]) + ("..." if len(parts) > 6 else "")
        return (
            f'<div class="visual-placeholder">'
            f'<strong>Labeled diagram: {html.escape(subject)}</strong>'
            f'{html.escape(parts_str)}'
            f'</div>'
        )

    hotspots = v.get("hotspots") or []
    w = int(v.get("image_width", 1024))
    h = int(v.get("image_height", 1024))

    pieces = [
        f'<div class="hotspot-diagram" style="position:relative; display:inline-block; max-width:100%;">',
        f'<img src="{html.escape(image_url)}" alt="{html.escape(v.get("subject", "diagram"))}" '
        f'style="display:block; max-width:100%; height:auto;" />',
    ]
    # Numbered overlays for print / worksheet use
    for i, hs in enumerate(hotspots, start=1):
        cx_pct = (hs["x"] / w) * 100
        cy_pct = (hs["y"] / h) * 100
        pieces.append(
            f'<span class="hotspot-pin" style="'
            f'position:absolute; left:{cx_pct:.2f}%; top:{cy_pct:.2f}%; '
            f'transform:translate(-50%,-50%); width:26px; height:26px; '
            f'border-radius:50%; background:#F97316; color:white; '
            f'display:flex; align-items:center; justify-content:center; '
            f'font-weight:700; font-size:13px; border:2px solid white; '
            f'box-shadow:0 1px 3px rgba(0,0,0,0.3);">{i}</span>'
        )
    pieces.append('</div>')

    # Legend below the image
    if hotspots:
        legend_rows = "".join(
            f'<li><span class="legend-num">{i}</span> {html.escape(hs["label"])}</li>'
            for i, hs in enumerate(hotspots, start=1)
        )
        pieces.append(f'<ol class="hotspot-legend">{legend_rows}</ol>')

    return "".join(pieces)


def _render_mermaid_visual(v: dict) -> str:
    """Cycle diagrams, flow charts, timelines and concept maps: Mermaid text
    built from the structured visual, drawn to SVG once and cached; plain HTML
    with the same content when no browser can draw it. Blanks stay blank
    unless the visual carries `reveal` (the answer key sets it)."""
    from src.lms_agents.tools import mermaid_renderer as mr

    code = mr.code_for(v)
    if not code:
        return _render_placeholder({"type": v.get("type"), "label": "(diagram with nothing to draw)"})
    svg = mr.svg_for(code)
    if svg:
        return f'<div class="mermaid-visual">{svg}</div>'
    return mr.fallback_html(v)


VISUAL_HANDLERS = {
    # K-2 math
    "ten_frame": _render_ten_frame,
    "number_bond": _render_number_bond,
    "counting_objects": _render_counting_objects,
    "base_ten_blocks": _render_base_ten_blocks,
    # 3-5 math
    "fraction_bar": _render_fraction_bar,
    "fraction_circle": _render_fraction_circle,
    "array": _render_array,
    "bar_model": _render_bar_model,
    "tape_diagram": _render_bar_model,           # alias
    "area_model": _render_area_model,
    # 6-12 math
    "number_line": _render_number_line,
    "hundredths_grid": _render_hundredths_grid,
    "coordinate_grid": _render_coordinate_grid,
    "coordinate_plane": _render_coordinate_grid,  # alias
    "equation_box": _render_equation_box,
    "function_table": _render_function_table,
    "input_output_table": _render_function_table, # alias
    # Geometry (3-12)
    "polygon": _render_polygon,
    "shape": _render_polygon,                     # alias
    "angle": _render_angle,
    # Science
    "data_table": _render_data_table,
    "labeled_diagram": _render_labeled_diagram,
    "diagram": _render_labeled_diagram,           # alias
    "hotspot_diagram": _render_hotspot_diagram,   # AI-generated image + coords
    # Diagrams drawn by Mermaid (any subject)
    "cycle_diagram": _render_mermaid_visual,
    "cycle": _render_mermaid_visual,              # alias
    "flow_chart": _render_mermaid_visual,
    "flowchart": _render_mermaid_visual,          # alias
    "sequence_chart": _render_mermaid_visual,     # alias
    "timeline": _render_mermaid_visual,
    "concept_map": _render_mermaid_visual,
    "mind_map": _render_mermaid_visual,           # alias
    "web_diagram": _render_mermaid_visual,        # alias
    # ELA
    "letter_box": _render_letter_box,
    "word_box": _render_word_box,
    "sight_word_box": _render_word_box,           # alias
    "handwriting_lines": _render_handwriting_lines,
    "picture_choice": _render_picture_choice,
    "picture_options": _render_picture_choice,    # alias
}


def supported_visual_types() -> list[str]:
    """Return the canonical (non-alias) list for use in agent prompts."""
    return [
        "ten_frame", "number_bond", "counting_objects", "base_ten_blocks",
        "fraction_bar", "fraction_circle", "array", "bar_model", "area_model",
        "number_line", "hundredths_grid", "coordinate_grid", "equation_box", "function_table",
        "data_table", "labeled_diagram",
        "letter_box", "word_box", "handwriting_lines", "picture_choice",
        "cycle_diagram", "flow_chart", "timeline", "concept_map",
    ]
