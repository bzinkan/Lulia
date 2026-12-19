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
  K-2 math:    ten_frame, number_bond, counting_objects, base_ten_blocks,
               clock (analog face; hands the student must draw show only on
               the key), shapes (2D shapes and solids as line art)
  3-5 math:    fraction_bar, fraction_circle, array, bar_model, area_model
  6-8 math:    number_line, coordinate_grid, equation_box
  9-12 math:   coordinate_grid (extended), function_table
  Science:     data_table, simple_diagram, labeled_diagram, science_drawing (painted by Sunburst, Phase 173)
  Diagrams:    cycle_diagram, flow_chart, timeline, concept_map (drawn by
               Mermaid in headless Chromium, see mermaid_renderer.py; the
               only types that are not hand-written SVG)
  ELA:         letter_box, word_box, handwriting_lines, picture_choice
  Generic:     placeholder
"""
import html
import logging
import math
import re
from typing import Any

from src.lms_agents.tools import function_graphs, match_list, math_figures, picture_library
from src.lms_agents.tools.geometry_figures import render_figure
from src.lms_agents.tools.punnett_square import render_punnett_square

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

class _AnswerKeyVisual(dict):
    """A key view created by the renderer. Serialized author input is always a student view."""


def render_visual(visual: Any) -> str:
    """
    Convert a structured visual dict into inline SVG/HTML.

    Returns an empty string if visual is None, empty, or malformed.
    Returns a labeled placeholder if the type is unknown.
    """
    if not visual or not isinstance(visual, dict):
        return ""

    vtype = str(visual.get("type") or "").strip().lower()
    if not vtype:
        return ""

    if vtype in KEY_REVEAL_TYPES and visual.get("reveal") and not isinstance(visual, _AnswerKeyVisual):
        visual = {**visual, "reveal": False}
    handler = VISUAL_HANDLERS.get(vtype, _render_placeholder)
    try:
        body = _sized(handler(visual), visual)
    except Exception as e:
        log.warning(f"[VisualRenderer] Failed to render {vtype}: {e}")
        body = _render_placeholder({"type": vtype, "label": f"({vtype})"})

    label = _caption(visual, vtype)
    label_html = (
        f'<div class="visual-label">{html.escape(label)}</div>' if label else ""
    )
    return f'<div class="question-visual">{body}{label_html}</div>'


def _caption(visual: dict, vtype: str) -> str:
    """The visual's caption for this copy. A caption that would hand the student
    the answer is dropped (the key still shows it): a clock with both hands
    drawn whose caption names its time and no other time ("Clock showing 3:00";
    a list of times to choose from stays), or a single drawn shape whose caption
    names the shape."""
    label = str(visual.get("label") or "").strip()
    if not label or visual.get("reveal"):
        return label
    low = label.lower()
    if vtype in _CLOCK_TYPES:
        if len(set(re.findall(r"\d{1,2}:\d{2}", low))) > 1:
            return label
        for c in _clock_items(visual):
            t = _clock_time(c)
            if not t or _hands_shown(c, visual) != (True, True):
                continue
            if re.search(rf"(?<!\d){t[0]}:{t[1]:02d}(?!\d)", low) or (
                t[1] == 0 and re.search(rf"(?<!\d){t[0]}\s*o.?clock", low)
            ):
                return ""
    elif vtype in _SHAPE_TYPES:
        items = _shape_items(visual)
        words = re.findall(r"[a-z]+", low)
        named = {shape_name(w) for w in words + [f"{a}_{b}" for a, b in zip(words, words[1:])]} - {None}
        # One shape, and the caption names it and nothing else: that is the
        # answer. Several names ("triangle  circle  square") are choices.
        name = items[0]["name"] if len(items) == 1 else None
        if name and name in named and not {n for n in named if n not in name}:
            return ""
    elif vtype == "science_drawing":
        # "Nerve cell" under a picture asking which cell it is: a caption naming the subject or a part is the answer.
        named = [str(visual.get("subject") or "")] + [str(l) for l in visual.get("labels") or []]
        if any(n.strip() and n.strip().lower() in low for n in named):
            return ""
    elif vtype in _PICTURE_TYPES and not visual.get("words"):
        # One picture whose caption says what it is ("A cat"): that is the answer.
        items = _picture_items(visual)
        if len(items) == 1 and items[0]["name"]:
            said = {picture_library.resolve(w) for w in re.findall(r"[a-z]+", low)}
            if items[0]["name"] in said:
                return ""
    return label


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
  white-space: pre-wrap;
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
.pc-row {
  display: flex; flex-wrap: wrap; gap: 10px; align-items: stretch; max-width: 100%;
  --pc-n: 3; --pc-min: 92px; --pc-max: 104px;
}
/* Cards flex, never a fixed pixel width: a row shrinks to fit a narrow column
   (two questions across a page) before it wraps. No card is wider than its
   share of the row, so every card of a question is the same size wherever it
   lands, and drawn sizes ("the small triangle") stay comparable. */
.pc-card {
  position: relative; box-sizing: border-box; flex: 1 1 0; min-width: var(--pc-min);
  max-width: min(var(--pc-max), calc((100% - (var(--pc-n) - 1) * 10px) / var(--pc-n)));
  min-height: 58px; padding: 8px 6px;
  border: 2px solid var(--t-text, #1C1917); border-radius: 10px; background: var(--t-bg, #FFFFFF);
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  text-align: center; break-inside: avoid; page-break-inside: avoid;
}
.sheet .vis-zoom { zoom: var(--vis-zoom, 1); }  /* picture cards a teacher asked to be bigger (`_sized`); sheets only */
.pc-row.pc-wide { --pc-min: 116px; --pc-max: 138px; }
.pc-row.pc-wider { --pc-min: 150px; --pc-max: 184px; }
.pc-row.pc-drawn { --pc-min: 58px; }          /* drawings only: nothing to keep readable but the picture */
.pc-row.pc-drawn.pc-wide { --pc-min: 80px; }  /* clocks */
.pc-card.pc-lettered { padding-top: 16px; }
.pc-art { max-width: 100%; }
/* Look hooks, all off by default (see LOOK HOOKS in this module). */
.pc-tile { background: var(--pic-tile, transparent); border-radius: var(--pic-tile-radius, 0); padding: var(--pic-tile-pad, 0); }
.pic-tile { rx: var(--pic-tile-radius, 0); }
.pc-art svg { display: block; max-width: 100%; height: auto; }
.pc-word {
  max-width: 100%; font-size: 14px; font-weight: 700; line-height: 1.2; font-style: normal;
  color: var(--t-text, #1C1917); overflow-wrap: anywhere;
}
.pc-letter {
  position: absolute; top: 2px; left: 7px; font-size: 11px; font-weight: 800;
  color: var(--t-text-secondary, #78716C);
}
.pc-key { font-size: 11px; font-weight: 700; font-style: italic; color: var(--t-primary-dark, #B5512F); }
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
PRIMARY_DARK = "var(--t-primary-dark, #B5512F)"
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


def _counting_groups(v: dict) -> list[int] | None:
    """`groups` of a counting_objects visual as positive ints, 20 things at most
    in all; None when there are not at least two groups to keep apart."""
    raw = v.get("groups")
    if not isinstance(raw, list):
        return None
    groups, room = [], 20
    for g in raw:
        try:
            n = int(g)
        except (TypeError, ValueError):
            continue
        n = max(0, min(n, room))
        if n:
            groups.append(n)
            room -= n
    return groups if len(groups) >= 2 else None


def _render_counting_objects(v: dict) -> str:
    """
    Row of N simple icons. K-1 counting practice.
    Required: count (int), or groups (a list of ints) to draw separate groups
    with a gap between them: [4, 3] is 4 things, a gap, 3 things, which is how
    an addition story shows its two amounts instead of their sum.
    Optional: icon (circle | square | star, or the name of any picture in the
    bundled library, such as "apple"), label.
    """
    icon = str(v.get("icon") or "circle").strip().lower()
    # Any picture in the library can be the thing counted ("6 apples").
    picture = None if icon in ("circle", "square", "star") else picture_library.resolve(icon)
    size = 40 if picture else 28
    gap = 8
    margin = 6
    groups = _counting_groups(v)
    cells = []
    if groups:
        between = size                      # the space that keeps two groups apart
        if sum(groups) <= 10:               # one row: group, gap, group
            x = margin
            for n in groups:
                for _ in range(n):
                    cells.append((x, margin))
                    x += size + gap
                x += between
            width = x - gap - between + margin
            height = margin * 2 + size
        else:                               # a row (or two) for each group
            y = margin
            widest = 1
            for n in groups:
                for i in range(n):
                    cells.append((margin + (i % 10) * (size + gap), y + (i // 10) * (size + gap)))
                widest = max(widest, min(n, 10))
                y += ((n + 9) // 10) * (size + gap) - gap + between
            width = margin * 2 + widest * (size + gap) - gap
            height = y - between + margin
    else:
        count = max(0, min(20, int(v.get("count", 0) or 0)))
        if not count and isinstance(v.get("groups"), list):
            # groups that leave nothing to keep apart ([30, 5], one group): one run of that many
            count = min(20, sum(int(g) for g in v["groups"] if isinstance(g, (int, float)) and g > 0))
        cols = min(10, count) if count > 0 else 1
        rows = max(1, (count + cols - 1) // cols) if count > 0 else 1
        width = margin * 2 + cols * (size + gap) - gap
        height = margin * 2 + rows * (size + gap) - gap
        cells = [(margin + (i % cols) * (size + gap), margin + (i // cols) * (size + gap)) for i in range(count)]

    objs = []
    for x, y in cells:
        cx = x + size // 2
        cy = y + size // 2
        if picture:
            objs.append(picture_library.picture_svg(picture, size, x=x, y=y) or "")
        elif icon == "square":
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
    # Only the bars of a comparison are labelled beside the bar. A single bar's
    # `label` is the visual's caption, which render_visual prints under it.
    labels = [""] if len(bars) == 1 and bars[0] is v else [str(b.get("label") or "").strip() for b in bars]
    margin = 6
    bar_h = 40
    gap = 10
    # The label column is as wide as its longest label ("Priya 5/6" was cut off
    # in a fixed 48 px); the bars keep their length and the drawing grows.
    label_w = max(48, min(190, round(max(len(t) for t in labels) * 8.4) + 16)) if any(labels) else 0
    width = 360 + max(0, label_w - 48)
    height = margin * 2 + len(bars) * bar_h + (len(bars) - 1) * gap

    pieces = []
    y = margin
    for b, label in zip(bars, labels):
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
        if label:
            pieces.append(
                f'<text x="{width - margin - label_w + 10}" y="{y + bar_h / 2 + 5:.1f}" '
                f'font-size="14" font-weight="600" fill="{TEXT}">{html.escape(label)}</text>'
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
    Optional: products (int) prints only that many of the products, in reading order.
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
    products = v.get("products")
    left = products if isinstance(products, int) and not isinstance(products, bool) and products >= 0 else len(row_parts) * len(col_parts)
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
            if left > 0:
                pieces.append(
                    f'<text x="{cursor_x + cell_w / 2:.1f}" y="{cursor_y + cell_h / 2 + 5:.1f}" '
                    f'text-anchor="middle" font-size="14" fill="{TEXT}">{product}</text>'
                )
            left -= 1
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
        if show_labels and (v.get("end_labels_only") is not True or i in (0, tick_count)):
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


# A drawing a teacher asked to be bigger (Phase 161). Any drawing takes "size": "large" or "full"; with none it is
# drawn as it always was. Both sizes come from the printed page, measured on a Letter sheet in the workbook look (a
# question's column is 685 px wide and a page 970 px tall). A coordinate grid is drawn afresh at its size, so its
# lines stay hairlines: "large" is the biggest that still prints two questions to a page, and "full" spans the column
# while its question, with the stem and the answer line, still fits under the header on page one. Every other drawing
# is the same drawing scaled by the same steps, and never wider than the grid's full size.
GRID_SIDES = {"large": 380, "full": 640}
GRID_MIN_BOX = 17       # px, a little over a sixth of an inch: about the 5 mm of squared paper
GRID_MARGIN = 18        # px round a grid's boxes, for its letters and numbers
SIZE_SCALE ={"large": 380 / 280, "full": 640 / 280}
WIDEST_PX = 640
_SIZE_WORDS = {
    "large": "large", "big": "large", "bigger": "large", "larger": "large", "l": "large",
    "full": "full", "full_width": "full", "full width": "full", "fullwidth": "full", "wide": "full",
    "page": "full", "xl": "full", "extra_large": "full", "extra large": "full",
}
_GRID_TYPES = {"coordinate_grid", "coordinate_plane"}


def drawing_size(v) -> str | None:
    """"large", "full", or None for the usual size. Anything unknown is the usual size."""
    if not isinstance(v, dict):
        return None
    return _SIZE_WORDS.get(str(v.get("size") or "").strip().lower())


def layout_keys(visual) -> set[str]:
    """The keys that change how a drawing sits on the page and never what it shows: its `size`, and a grid's range
    (the window, not the points). A refine that changes only these has not changed any answer."""
    vtype = str(visual.get("type") or "").strip().lower() if isinstance(visual, dict) else ""
    return {"size", "x_min", "x_max", "y_min", "y_max"} if vtype in _GRID_TYPES else {"size"}


_ROOT_SVG_RE = re.compile(r"\s*<svg\b[^>]*>")


def _sized(body: str, visual: dict) -> str:
    """A drawing at the size its visual asks for. A grid draws itself at its size; any other drawing that is one
    <svg> with a width, a height and a viewBox is scaled through those (a bigger picture of the same drawing, never
    wider than the column); a row of picture cards is zoomed on a sheet. Tables and Mermaid diagrams flow as text and
    keep their size (`can_resize` says so)."""
    size = drawing_size(visual)
    if not size or str(visual.get("type") or "").strip().lower() in _GRID_TYPES:
        return body
    root = _ROOT_SVG_RE.match(body)
    if root:
        tag = root.group(0)
        w = re.search(r'\swidth="([\d.]+)"', tag)
        h = re.search(r'\sheight="([\d.]+)"', tag)
        if not (w and h and "viewBox" in tag) or float(w.group(1)) <= 0:
            return body
        scale = min(SIZE_SCALE[size], WIDEST_PX / float(w.group(1)))
        if scale < 1.05:
            return body
        tag = tag.replace(w.group(0), f' width="{float(w.group(1)) * scale:.0f}"', 1)
        tag = tag.replace(h.group(0), f' height="{float(h.group(1)) * scale:.0f}"', 1)
        if " style=" not in tag:       # scales down, square, inside a narrow box; a slide strips it (`_fit_svg`)
            tag = tag[:-1].rstrip("/").rstrip() + ' style="max-width:100%;height:auto">'
        return tag + body[root.end():]
    if 'class="pc-row' in body:
        cards = _choice_cards(visual)
        longest = max((len(c["word"]) for c in cards), default=0)
        each = 184 if longest > 26 else (138 if longest > 12 or any(c["wide"] for c in cards) else 104)
        row = max(len(cards) * each + (len(cards) - 1) * 10, 1)
        scale = min(SIZE_SCALE[size], WIDEST_PX / row)
        if scale < 1.05:
            return body
        # Only a sheet zooms the row (`.sheet .vis-zoom`): a slide already enlarges picture cards its own way.
        return f'<div class="vis-zoom" style="--vis-zoom:{scale:.2f}">{body}</div>'
    return body


def can_resize(visual) -> bool:
    """Whether `size` would change how this drawing prints. False for a table, a Mermaid diagram, a labeling task
    with no drawing and anything already as wide as the column, so nobody is told a drawing grew when it did not."""
    if not isinstance(visual, dict):
        return False
    vtype = str(visual.get("type") or "").strip().lower()
    if vtype in _GRID_TYPES:
        return True
    handler = VISUAL_HANDLERS.get(vtype)
    if handler is None or handler is _render_mermaid_visual:
        return False
    try:
        body = handler({k: v for k, v in visual.items() if k != "size"})
        return _sized(body, {**visual, "size": "full"}) != body
    except Exception:  # noqa: BLE001 - a drawing that cannot be drawn cannot be made bigger
        return False


def _grid_xy(pt) -> tuple[float, float] | None:
    try:
        return function_graphs.grid_point(pt)
    except Exception:  # noqa: BLE001 - a point the renderer would skip
        return None


def off_grid(visual) -> list[str]:
    """Points and line ends a coordinate grid would draw outside its own range, as "(7, 3)". Empty for any other
    visual, a bad range (the renderer says so itself) and a grid that holds everything. Never raises."""
    if not isinstance(visual, dict) or str(visual.get("type") or "").strip().lower() not in _GRID_TYPES:
        return []
    try:
        x_min, x_max = int(visual.get("x_min", -10)), int(visual.get("x_max", 10))
        y_min, y_max = int(visual.get("y_min", -10)), int(visual.get("y_max", 10))
    except Exception:  # noqa: BLE001
        return []
    if x_max <= x_min or y_max <= y_min:
        return []
    points, lines = visual.get("points"), visual.get("lines")
    spots = list(points[:64]) if isinstance(points, list) else []
    for line in lines[:32] if isinstance(lines, list) else []:
        if isinstance(line, dict):
            spots += [line.get("from"), line.get("to")]
    out: list[str] = []
    for spot in spots:
        xy = _grid_xy(spot)
        if xy and not (x_min <= xy[0] <= x_max and y_min <= xy[1] <= y_max):
            text = f"({xy[0]:g}, {xy[1]:g})"
            if text not in out:
                out.append(text)
    return out


def _render_coordinate_grid(v: dict) -> str:
    """
    Coordinate grid with optional points and lines.
    Optional: x_min, x_max, y_min, y_max (defaults -10..10),
              points (list of [x, y] or {x, y, label}),
              lines (list of {from: [x,y], to: [x,y], style?: "solid" or "dashed"}),
              size ("large" or "full": a bigger drawing; see GRID_SIDES),
              tick_size ("large": projection labels spaced for a classroom screen).
    """
    try:
        x_min, x_max, y_min, y_max = function_graphs.bounds(v)
    except ValueError:
        return _render_placeholder({"type": "coordinate_grid", "label": "(bad range)"})
    points = list(function_graphs.sequence(v.get("points") or [], 64))
    lines = list(function_graphs.sequence(v.get("lines") or [], 32))
    functions = list(function_graphs.sequence(v.get("functions") or [], 8))
    if v.get("reveal"):
        points.extend(function_graphs.sequence(v.get("answer_points") or [], 64))
        lines.extend(function_graphs.sequence(v.get("answer_lines") or [], 32))
        functions.extend(function_graphs.sequence(v.get("answer_functions") or [], 8))

    size = drawing_size(v)
    margin = GRID_MARGIN
    # A box a student counts is never smaller than GRID_MIN_BOX: a grid with many boxes (-10 to 10 is twenty across)
    # grows from the usual 280 px to fit them, up to the "large" size, which still prints two questions to a page.
    most = max(x_max - x_min, y_max - y_min)
    side = min(max(280, most * GRID_MIN_BOX + margin * 2), GRID_SIDES["large"])
    if size == "full":
        side = GRID_SIDES["full"]
    elif size == "large":       # always a real step up, also for a grid that had already grown to fit its boxes
        side = max(GRID_SIDES["large"], min(round(side * SIZE_SCALE["large"]), GRID_SIDES["full"]))
    # Boxes are square, because students count them: the longer axis takes the whole side and the other is as long
    # as its own boxes need. (Until Phase 161 a grid was always a 280 px square, so 6 across and 5 up drew boxes
    # taller than wide, and three units across looked shorter than three up.)
    box = (side - margin * 2) / max(x_max - x_min, y_max - y_min)
    width = round(box * (x_max - x_min)) + margin * 2
    height = round(box * (y_max - y_min)) + margin * 2
    # A bigger grid keeps hairline grid lines (the boxes are what grew) and gets dots and letters a size up.
    dot, letter, nudge = (6.5, 15, 10) if size else (5, 12, 8)
    plot_w = width - margin * 2
    plot_h = height - margin * 2

    def to_px(px: float, py: float) -> tuple[float, float]:
        sx = margin + (px - x_min) / (x_max - x_min) * plot_w
        sy = margin + (1 - (py - y_min) / (y_max - y_min)) * plot_h
        return sx, sy

    pieces = []
    # Light grid lines
    for x in function_graphs.ticks(x_min, x_max, 40):
        sx, _ = to_px(x, 0)
        pieces.append(
            f'<line x1="{sx:.1f}" y1="{margin}" x2="{sx:.1f}" y2="{height - margin}" '
            f'stroke="{BORDER}" stroke-width="1"/>'
        )
    for y in function_graphs.ticks(y_min, y_max, 40):
        _, sy = to_px(0, y)
        pieces.append(
            f'<line x1="{margin}" y1="{sy:.1f}" x2="{width - margin}" y2="{sy:.1f}" '
            f'stroke="{BORDER}" stroke-width="1"/>'
        )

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

    left_gutter = bottom_gutter = 0
    if v.get("show_axis_labels", any(k in v for k in ("functions", "answer_functions", "answer_points", "answer_lines"))):
        axis_x, axis_y = to_px(min(x_max, max(x_min, 0)), min(y_max, max(y_min, 0)))
        projected = v.get("tick_size") == "large"
        font = 22 if projected else 10
        bottom_gutter = 12 if projected else 0
        label_y = min(height + bottom_gutter - 3, axis_y + font + 3)
        label_x = max(3, axis_x - 4)
        # A point at a y-intercept can obscure the tick value. Keep the grid
        # and square sizes identical on both copies, including a blank student
        # graph with endpoints only on the key. Never inspect hidden coordinates.
        if projected or v.get("points") or v.get("answer_points"):
            label_x = axis_x - dot - 3
            digits = max(len(str(y_min)), len(str(y_max)))
            left_gutter = max(0, math.ceil(.62 * font * digits + 1 - label_x))
        x_spacing = max(40, 15 * max(len(str(x_min)), len(str(x_max)))) if projected else 32
        for x in function_graphs.ticks(x_min, x_max, max(1, plot_w // x_spacing)):
            sx, _ = to_px(x, 0)
            pieces.append(f'<text x="{sx:.1f}" y="{label_y:.1f}" text-anchor="middle" font-size="{font}" fill="{TEXT}">{x}</text>')
        for y in function_graphs.ticks(y_min, y_max, max(1, plot_h // (36 if projected else 25))):
            if y != 0:
                _, sy = to_px(0, y)
                pieces.append(f'<text x="{label_x:.1f}" y="{sy + (7 if projected else 3):.1f}" text-anchor="end" font-size="{font}" fill="{TEXT}">{y}</text>')
        pieces.append(f'<text x="{width-4}" y="{max(12,axis_y-3):.1f}" text-anchor="end" font-size="12" fill="{TEXT}">x</text>')
        pieces.append(f'<text x="{min(width-12,axis_x+4):.1f}" y="12" font-size="12" fill="{TEXT}">y</text>')
    for spec in functions:
        pieces.append(function_graphs.draw_function(spec, (x_min, x_max, y_min, y_max), to_px))

    # Lines
    for line in lines:
        try:
            f_pt = line.get("from")
            t_pt = line.get("to")
            x1, y1 = to_px(*function_graphs.point(f_pt))
            x2, y2 = to_px(*function_graphs.point(t_pt))
            # Two data series must remain distinct after photocopying. Only
            # explicit finite segments use this option. Function boundaries
            # keep the solid/strict inequality semantics of draw_function.
            dashed = line.get("style") == "dashed"
            pen = TEXT if dashed else PRIMARY
            pattern = ' stroke-dasharray="8 5"' if dashed else ""
            pieces.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{pen}" stroke-width="2.5"{pattern}/>'
            )
        except Exception:
            continue

    # Points
    for pt in points:
        try:
            px, py = function_graphs.grid_point(pt)
            label = pt.get("label", "") if isinstance(pt, dict) else ""
            sx, sy = to_px(px, py)
            pieces.append(
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{dot:g}" '
                f'fill="{PRIMARY}" stroke="{TEXT}" stroke-width="1.5"/>'
            )
            if label:
                pieces.append(
                    f'<text x="{sx + nudge:.1f}" y="{sy - nudge:.1f}" font-size="{letter}" '
                    f'fill="{TEXT}">{html.escape(str(label))}</text>'
                )
        except Exception:
            continue

    # A bigger grid never pushes past the box it sits in (a packet cell, a task card): it scales down, square.
    # The style opens with max-width so a slide strips it the way it strips Mermaid's (`slide_html_builder._fit_svg`).
    fit = ' style="max-width:100%;height:auto"' if size else ""
    width += left_gutter
    height += bottom_gutter
    return (
        f'<svg width="{width}" height="{height}"{fit} '
        f'viewBox="{-left_gutter} 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">'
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

def table_quantities(v):
    """One small column of whole counts. Read visible cells only, never proposed counts or answers."""
    if not isinstance(v, dict) or v.get("type") != "data_table" or v.get("hide_labels"):
        return None
    headers, rows = v.get("headers"), v.get("rows")
    if (not isinstance(headers, list) or not 2 <= len(headers) <= 3
            or not all(isinstance(h, str) and (0 < len(h) <= 18 or h.lower() == "butterfly sightings")
                       for h in headers)
            or len(set(headers)) != len(headers) or not isinstance(rows, list) or not 2 <= len(rows) <= 4):
        return None
    # Closed plural nouns with a single object per bundled picture. A rate, unit, score or date
    # must never be read as a quantity. Two different pictured columns would imply a comparison.
    objects = {"pencils", "pens", "notebooks", "apples", "oranges", "cookies", "bananas",
               "carrots", "strawberries", "cats", "dogs", "rabbits", "birds", "butterflies"}
    # Retain the observation unit. A second sighting can be the same individual.
    sightings = {"butterfly sightings": "butterfly", "bird sightings": "bird"}
    columns = [i for i, h in enumerate(headers) if h.strip().lower() in objects | sightings.keys()]
    if len(columns) != 1:
        return None
    index = columns[0]
    counts = []
    for row in rows:
        if isinstance(row, dict):
            row = [row.get(h) for h in headers]
        if (not isinstance(row, list) or len(row) != len(headers)
                or any(type(c) not in (str, int, float) or len(str(c)) > 14 for c in row)
                or not re.fullmatch(r"(?:[1-9]|10)", str(row[index]))):
            return None
        counts.append(int(row[index]))
    word = headers[index].strip().lower()
    singular = {"strawberries": "strawberry", "butterflies": "butterfly", **sightings}
    icon = picture_library.picture_svg(singular.get(word, word), 22)
    if icon and sum(counts) <= 24:
        return index, counts, icon
    return None


def _render_data_table(v: dict) -> str:
    """
    Generic data table for science worksheets.
    Required: headers (list of str), rows (list of lists or list of dicts).
    """
    headers = v.get("headers") or []
    rows = v.get("rows") or []
    if not headers:
        return _render_placeholder({"type": "data_table", "label": "(no headers)"})

    art = table_quantities(v) if v.get("picture_counts") is True else None
    table = ('<table class="visual-table" data-counts style="border-collapse:separate;border-spacing:0;font-size:15px;">'
             if art else '<table class="visual-table" style="border-collapse:collapse;font-size:14px;">')
    parts = [table,
             "<thead><tr>"]
    for h in headers:
        parts.append(f'<th>{html.escape(str(h))}</th>')
    parts.append("</tr></thead><tbody>")

    for n, r in enumerate(rows):
        parts.append("<tr>")
        cells = [r.get(h, "") for h in headers] if isinstance(r, dict) else r
        for i, cell in enumerate(cells):
            value = html.escape(str(cell))
            if art and i == art[0]:
                # The number stays in the table and the Office picture description. Icons
                # are redundant for screen readers. Ink saver switches to the outline layer.
                icons = art[2] * art[1][n]
                columns = max(art[1]) if max(art[1]) <= 6 else 5
                value = (f'<div style="display:flex;align-items:center;gap:12px"><strong>{value}</strong>'
                         f'<span class="table-count" aria-hidden="true" style="display:grid;gap:3px;'
                         f'grid-template-columns:repeat({columns},22px)">{icons}</span></div>')
            parts.append(f'<td>{value}</td>')
        for _ in range(len(headers) - len(cells)):
            parts.append("<td></td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")

    return (
        "".join(parts)
        + ("<style>.table-count .pic-ink{display:none}.table-count .pic-flat{display:inline}"
           ".table-count>svg{width:22px;height:22px}"
           ".visual-table[data-counts]{border:1.5px solid currentColor;border-radius:8px;overflow:hidden}"
           ".visual-table[data-counts] :is(td,th){border:0;padding:9px 15px}"
           ".visual-table[data-counts] td{border-top:1px solid #94a3ad;font-variant-numeric:tabular-nums}"
           ".visual-table[data-counts] td:first-child{font-weight:700}"
           ".visual-table[data-counts] td+td,.visual-table[data-counts] th+th{border-left:1px solid #94a3ad}"
           "</style>" if art else "")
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

    When the subject names a drawing in the diagram library (a plant cell, the
    parts of a flowering plant, the water cycle, the layers of the Earth) and
    every label names a part of it, the drawing itself is printed with numbered
    callouts drawn by code (`_render_library_diagram`). Anything else prints
    the task below, as before the library existed.
    """
    subject = v.get("subject", "diagram")
    labels = [str(l) for l in (v.get("labels") or []) if str(l or "").strip()]
    hide = bool(v.get("hide_labels"))
    plan = _library_plan(subject, labels)
    if plan:
        return _render_library_diagram(plan, hide, options=v)
    painted = _painted(v, hide)            # one Sunburst painted for this sheet (Phase 173)
    if painted:
        return painted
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


# Library diagrams. The drawing is a bundled PNG (ink on transparent, made
# offline, see tools/diagram_library.py); everything written on it is drawn
# here: a dot on each part, a leader line, a numbered circle beside the
# drawing and either a write-on line (student copy) or the label as the
# content JSON spells it (answer key). Both copies have the same geometry.
_LABELED_DIAGRAM_TYPES = {"labeled_diagram", "diagram"}
_DIAGRAM_BOX = (340.0, 300.0)    # the drawing fits inside this, CSS px
_CALLOUT_R = 10.0                # radius of a number circle
_CALLOUT_GAP = 26.0              # least distance between two callouts on one side
_CALLOUT_LINE = (112.0, 150.0)   # the student's write-on line: shortest, longest
_CALLOUT_CHAR = 7.4              # rough width of one bold 13 px character
_CALLOUT_WRAP = 18               # a key label longer than this goes on two lines


def _label_lines(label: str) -> list[str]:
    """A key label as it is printed: one line, or two split at the space
    nearest its middle when it is long ("rough endoplasmic / reticulum")."""
    if len(label) <= _CALLOUT_WRAP or " " not in label:
        return [label]
    mid = len(label) / 2
    cut = min((i for i, ch in enumerate(label) if ch == " "), key=lambda i: abs(i - mid))
    return [label[:cut], label[cut + 1:]]


def _render_science_drawing(v: dict) -> str:
    """A science picture for this sheet (Phase 173): the diagram library's drawing when it has the subject and every
    label (decision 48), else the one Sunburst painted when the sheet was made (`science_drawings`), with numbers and
    their lines drawn here, never in the picture. Labels are hidden unless the copy reveals them (the key), so a
    student copy never prints the names. A picture that was never made prints a plain note, never another picture."""
    labels = [str(l) for l in (v.get("labels") or []) if str(l or "").strip()]
    hide = bool(v.get("hide_labels", not v.get("reveal")))
    plan = _library_plan(v.get("subject") or "", labels)
    if plan:
        return _render_library_diagram(plan, hide, options=v)
    painted = _painted(v, hide)
    if painted:
        return painted
    return (
        '<div class="visual-placeholder science-drawing-missing">'
        '<strong>Picture not drawn</strong>'
        '<div>Lulia could not draw this picture. Ask to remake this question to try again.</div>'
        '</div>'
    )


def _painted(v: dict, hide: bool) -> str:
    """The Sunburst drawing a visual carries, drawn with code's numbers, or "" when it has none (never raises)."""
    try:
        from src.lms_agents.tools import science_drawings
        plan = science_drawings.plan(v, hide=hide)
    except Exception as exc:  # noqa: BLE001 - the caller prints what it printed before
        log.warning(f"[VisualRenderer] science drawing could not be read: {exc}")
        return ""
    if not plan:
        return ""
    body = _render_library_diagram(plan, hide)
    if plan["mode"] != "lines":
        return body
    # The numbers could not all be proved to sit on their parts, so the student draws the lines instead.
    words = sorted(plan["labels"], key=str.lower)
    chips = "".join(
        f'<span style="display:inline-block;padding:2px 10px;margin:2px 4px 2px 0;border:1px solid {BORDER};'
        f'border-radius:8px;background:{BG};font-weight:700;">{html.escape(w)}</span>' for w in words)
    lead = ("Draw a line from each word to its part of the picture." if hide
            else "Students draw a line from each word to its part of the picture.")
    return (body + f'<div class="diagram-word-bank"><div style="font-size:0.85em;color:{TEXT_SECONDARY};">'
            f'{html.escape(lead)}</div>{chips}</div>')


def _library_plan(subject, labels) -> dict | None:
    """The diagram library's plan for this visual, or None (never raises)."""
    try:
        from src.lms_agents.tools import diagram_library
        return diagram_library.plan(subject, labels)
    except Exception as exc:  # noqa: BLE001 - the word-bank task is always there to fall back on
        log.warning(f"[VisualRenderer] diagram library lookup failed: {exc}")
        return None


def _spread_callouts(wanted: list[float], lo: float, hi: float, gap: float) -> list[float]:
    """Callout heights as close to `wanted` (ascending) as they can be while at
    least `gap` apart: pushed down from `lo`, then pulled back up from `hi`
    when that runs past it. When they cannot all fit they run past `hi` and the
    canvas grows to hold them."""
    out: list[float] = []
    for y in wanted:
        y = max(lo, y)
        if out and y < out[-1] + gap:
            y = out[-1] + gap
        out.append(y)
    if out and out[-1] > hi:
        out[-1] = max(hi, lo + gap * (len(out) - 1))
        for i in range(len(out) - 2, -1, -1):
            out[i] = min(out[i], out[i + 1] - gap)
    return out


def render_diagram_numbers(plan: dict) -> str:
    """A library drawing with its numbered callouts and nothing else: no
    write-on lines, no labels, no word bank. The online Label the Diagram
    activity puts a dropdown beside each number instead. Every callout's
    leader and mark carry `data-n`, so the page can light up the one a student
    is choosing for (`.diagram-callout`, `.diagram-leader`, `.callout-num`)."""
    return _render_library_diagram(plan, hide=True, numbers_only=True)


def _render_library_diagram(plan: dict, hide: bool, numbers_only: bool = False, *, options=None) -> str:
    w, h = plan["width"], plan["height"]
    box = plan.get("box") or _DIAGRAM_BOX
    if (options or {}).get("line_art") is True:
        # More white space between callouts even on a page that already prints in ink.
        box = (min(385, box[0] * 1.15), min(345, box[1] * 1.15))
    s = min(box[0] / w, box[1] / h)
    dw, dh = round(w * s, 1), round(h * s, 1)
    calls = plan["callouts"]
    lines = {c["n"]: _label_lines(c["label"]) for c in calls}
    longest = max((len(c["label"]) for c in calls), default=0)
    line_len = min(_CALLOUT_LINE[1], max(_CALLOUT_LINE[0], longest * 6.8))
    words = max([line_len] + [len(t) * _CALLOUT_CHAR for ls in lines.values() for t in ls])
    gap = _CALLOUT_GAP if all(len(ls) == 1 for ls in lines.values()) else _CALLOUT_GAP + 8
    if numbers_only:
        words, gap = 0.0, _CALLOUT_GAP
    col = 2 * _CALLOUT_R + 8 + words           # a number circle and its line or label
    sides = {side: sorted((c for c in calls if c["side"] == side), key=lambda c: (c["y"], c["n"]))
             for side in ("left", "right")}
    pad = 6.0
    left = col + 14 if sides["left"] else pad
    right = col + 14 if sides["right"] else pad
    top = pad + 4
    total_w = round(left + dw + right, 1)
    bottom = top + dh

    placed = []
    for side, items in sides.items():
        ys = _spread_callouts([top + c["y"] * s for c in items], _CALLOUT_R + 2, bottom - _CALLOUT_R, gap)
        for c, cy in zip(items, ys):
            cx = left - 6 - _CALLOUT_R if side == "left" else left + dw + 6 + _CALLOUT_R
            placed.append((c, side, cx, cy, left + c["x"] * s, top + c["y"] * s))
    total_h = round(max(bottom + pad, max((p[3] + _CALLOUT_R + 4 for p in placed), default=0)), 1)

    title = html.escape(f"Diagram: {plan['title']}")
    frame = f'x="{left}" y="{top}" width="{dw}" height="{dh}" preserveAspectRatio="xMidYMid meet"'
    # Two layers, as with library pictures: the ink drawing prints; the colour
    # copy (same lines) is hidden by an SVG attribute until a stylesheet shows
    # it (see LOOK HOOKS: `.diagram-colour`, `.diagram-ink`).
    colour = (f'<image class="diagram-colour" display="none" href="{plan["colour_uri"]}" {frame}/>'
              if plan.get("colour_uri") else "")
    # Both treatments use exactly the same registered anchors and part numbers.
    ink = ""
    if (options or {}).get("line_art") is True:
        colour = ""
        ink = ' style="display:inline!important"'
    parts = [
        f'<svg class="library-diagram" width="{total_w}" height="{total_h}" viewBox="0 0 {total_w} {total_h}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">',
        f'<image class="diagram-ink"{ink} href="{plan["uri"]}" {frame}/>{colour}',
    ]
    # Leaders first (a white halo under each so it reads over the line art),
    # then dots and circles on top.
    for c, side, cx, cy, ax, ay in placed:
        sx = cx + _CALLOUT_R if side == "left" else cx - _CALLOUT_R
        leader = (
            f'<line x1="{sx:.1f}" y1="{cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/>'
            f'<line x1="{sx:.1f}" y1="{cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="{TEXT}" stroke-width="1.2" stroke-linecap="round"/>'
        )
        parts.append(f'<g class="diagram-leader" data-n="{c["n"]}">{leader}</g>' if numbers_only else leader)
    for c, side, cx, cy, ax, ay in placed:
        num_cls = ' class="callout-num"' if numbers_only else ""
        mark = (
            f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="2.8" fill="{TEXT}" stroke="#fff" stroke-width="1.2"/>'
            f'<circle{num_cls} cx="{cx:.1f}" cy="{cy:.1f}" r="{_CALLOUT_R}" fill="{BG}" stroke="{TEXT}" stroke-width="1.5"/>'
            f'<text x="{cx:.1f}" y="{cy + 4.3:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="{TEXT}">{c["n"]}</text>'
        )
        if numbers_only:
            parts.append(f'<g class="diagram-callout" data-n="{c["n"]}">{mark}</g>')
            continue
        parts.append(mark)
        tx = cx - _CALLOUT_R - 5 if side == "left" else cx + _CALLOUT_R + 5
        if hide:
            x1, x2 = (tx - line_len, tx) if side == "left" else (tx, tx + line_len)
            parts.append(f'<line x1="{x1:.1f}" y1="{cy + 6:.1f}" x2="{x2:.1f}" y2="{cy + 6:.1f}" stroke="{TEXT}" stroke-width="1.2"/>')
        else:
            anchor = "end" if side == "left" else "start"
            ls = lines[c["n"]]
            y0 = cy + 4.5 - 7.5 * (len(ls) - 1)
            spans = "".join(
                f'<tspan x="{tx:.1f}" y="{y0 + 15 * i:.1f}">{html.escape(t)}</tspan>' for i, t in enumerate(ls)
            )
            parts.append(
                f'<text class="diagram-key-label" text-anchor="{anchor}" font-size="13" '
                f'font-weight="700" fill="{PRIMARY_DARK}">{spans}</text>'
            )
    parts.append("</svg>")

    bank = ""
    if hide and calls and not numbers_only and (options or {}).get("student_word_bank") is not False:
        chips = "".join(
            f'<span style="display:inline-block;padding:2px 10px;margin:2px 4px 2px 0;border:1px solid {BORDER};'
            f'border-radius:8px;background:{BG};font-weight:700;">{html.escape(c["label"])}</span>'
            for c in sorted(calls, key=lambda c: c["label"].lower())
        )
        bank = (
            f'<div class="diagram-word-bank"><span style="font-size:0.8em;font-weight:700;letter-spacing:.08em;'
            f'text-transform:uppercase;color:{TEXT_SECONDARY};">Word bank</span><br>{chips}</div>'
        )
    return "".join(parts) + bank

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


# ---------------------------------------------------------------------------
# K-2 drawings: analog clocks, 2D shapes and solids, picture choices
#
# Dark line art on white, so a sheet survives a school copier. Everything is
# drawn from the structured visual alone (no network, no image files), so a
# stored sheet re-renders the same. A visual carrying `reveal` is the answer
# key's view (see for_answer_key): the hands a student had to draw, a clock's
# time and a shape's name appear there and nowhere else.
# ---------------------------------------------------------------------------

_CLOCK_TYPES = {"clock", "analog_clock", "clock_face", "clocks"}
_SHAPE_TYPES = {"shapes", "shape_row", "shapes_2d", "shape_2d", "flat_shapes", "solid_shapes"}
_CHOICE_TYPES = {"picture_choice", "picture_options"}
_CLOCK_TIME_RE = re.compile(r"(\d{1,2})(?:\s*[:.]\s*(\d{2}))?")


def _clock_time(item) -> tuple[int, int] | None:
    """(hour 1-12, minute 0-59) from "7:20", {"time": "7:20"} or {"hour": 7,
    "minute": 20}; None when there is no usable time (a blank face is drawn)."""
    if isinstance(item, bool):
        return None
    if isinstance(item, (str, int)):
        item = {"time": str(item)}
    if not isinstance(item, dict):
        return None
    raw = item.get("time") if item.get("time") is not None else item.get("clock")
    if isinstance(raw, dict):
        return _clock_time(raw)
    try:
        if raw is not None and str(raw).strip():
            m = _CLOCK_TIME_RE.match(str(raw).strip())
            if not m:
                return None
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
        elif item.get("hour") is not None:
            hour, minute = int(item.get("hour")), int(item.get("minute") or 0)
        else:
            return None
    except (TypeError, ValueError):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return (hour % 12 or 12, minute)


def _clock_opt(c: dict, v: dict, key: str):
    """A per-clock setting, falling back to the visual's own."""
    return c.get(key) if c.get(key) is not None else v.get(key)


def _hands_shown(c: dict, v: dict) -> tuple[bool, bool]:
    """(hour hand, minute hand) drawn on the student copy. `hands` is "both"
    (default), "hour", "minute" or "none"; the hands left off are the student's
    to draw."""
    value = _clock_opt(c, v, "hands")
    if value is False:
        return (False, False)
    word = re.sub(r"[^a-z]+", "_", str(value if value is not None else "both").lower()).strip("_")
    if word in ("none", "no", "no_hands", "blank", "false", "hidden", "neither"):
        return (False, False)
    if word in ("hour", "hour_only", "hour_hand", "hour_hand_only", "short"):
        return (True, False)
    if word in ("minute", "minute_only", "minute_hand", "minute_hand_only", "long"):
        return (False, True)
    return (True, True)


def _clock_items(v: dict) -> list[dict]:
    """The clocks of one visual: `clocks` (times or dicts, at most six) or the
    visual itself."""
    raw = v.get("clocks")
    if not isinstance(raw, list) or not raw:
        return [v]
    items = []
    for c in raw[:6]:
        if isinstance(c, (str, int)) and not isinstance(c, bool):
            c = {"time": str(c)}
        if isinstance(c, dict):
            items.append(c)
    return items or [v]


def _clock_choices(v: dict, items: list[dict], times: list) -> list[str]:
    """`choices` of a clock visual: up to six short texts printed in boxes under
    the clocks (times to circle, a.m. / p.m., or the digital times to match).
    Two things are settled here rather than trusted to the model: a lone choice
    that is the time of a clock with both hands drawn is the answer, so it is
    dropped; and when there is one choice per clock, the list is rotated until
    as few times as possible sit under their own clock."""
    raw = v.get("choices") or v.get("digital_times") or v.get("match_times")
    if not isinstance(raw, list):
        return []
    out = []
    for c in raw[:6]:
        text = str(c if c is not None else "").strip()[:16]
        m = re.fullmatch(r"(\d{1,2})\s*[:.]\s*(\d{2})", text)
        if m:
            text = f"{int(m.group(1))}:{m.group(2)}"
        if text:
            out.append(text)
    own = [f"{t[0]}:{t[1]:02d}" if t else None for t in times]
    if len(out) == 1 and len(items) == 1 and out[0] == own[0] and _hands_shown(items[0], v) == (True, True):
        return []
    if len(items) > 1 and len(out) == len(items):
        def under_own(order: list[str]) -> int:
            return sum(1 for a, b in zip(order, own) if a == b)
        rotations = [out[k:] + out[:k] for k in range(len(out))]
        out = min(rotations, key=under_own)             # the first rotation with the fewest
    return out


def _clock_face(cx: float, cy: float, r: float, time, shown=(True, True),
                reveal: bool = False, minute_labels: bool = False) -> str:
    """One clock face centred on (cx, cy). Hands not `shown` are drawn only
    with `reveal`, in the accent colour, so the key marks what was the
    student's to draw. The hour hand is short and thick, the minute hand long
    and thin: length and weight tell them apart without colour."""
    out = [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{BG}" stroke="{TEXT}" '
        f'stroke-width="{max(2.0, r * 0.05):.1f}"/>'
    ]
    ticks = {True: [], False: []}   # hour ticks, minute ticks: one path each
    for i in range(60):
        a = math.radians(i * 6)
        inner = r * (0.88 if i % 5 == 0 else 0.93)
        outer = r * 0.98
        ticks[i % 5 == 0].append(
            f'M{cx + inner * math.sin(a):.1f},{cy - inner * math.cos(a):.1f}'
            f'L{cx + outer * math.sin(a):.1f},{cy - outer * math.cos(a):.1f}'
        )
    out.append(f'<path d="{"".join(ticks[False])}" stroke="{TEXT}" stroke-width="1" fill="none"/>')
    out.append(f'<path d="{"".join(ticks[True])}" stroke="{TEXT}" stroke-width="2" fill="none"/>')
    for n in range(1, 13):
        a = math.radians(n * 30)
        out.append(
            f'<text x="{cx + r * 0.72 * math.sin(a):.1f}" y="{cy - r * 0.72 * math.cos(a):.1f}" dy="0.35em" '
            f'text-anchor="middle" font-size="{r * 0.21:.1f}" font-weight="700" fill="{TEXT}">{n}</text>'
        )
    if minute_labels:
        for k in range(12):
            a = math.radians(k * 30)
            out.append(
                f'<text x="{cx + r * 1.17 * math.sin(a):.1f}" y="{cy - r * 1.17 * math.cos(a):.1f}" dy="0.35em" '
                f'text-anchor="middle" font-size="{r * 0.17:.1f}" font-weight="700" fill="{PRIMARY_DARK}">'
                f'{"00" if k == 0 else k * 5}</text>'
            )

    def hand(angle: float, length: float, width: float, color: str) -> str:
        a = math.radians(angle)
        dx, dy = math.sin(a), -math.cos(a)
        head = max(5.0, width * 1.9)
        bx, by = cx + dx * (length - head), cy + dy * (length - head)
        tx, ty = cx + dx * length, cy + dy * length
        hw = max(2.6, width * 1.05)
        return (
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{color}" '
            f'stroke-width="{width:.1f}" stroke-linecap="round"/>'
            f'<polygon points="{tx:.1f},{ty:.1f} {bx - dy * hw:.1f},{by + dx * hw:.1f} '
            f'{bx + dy * hw:.1f},{by - dx * hw:.1f}" fill="{color}"/>'
        )

    if time:
        hour, minute = time
        if shown[1] or reveal:
            out.append(hand(minute * 6, r * 0.64, max(2.0, r * 0.035), TEXT if shown[1] else PRIMARY))
        if shown[0] or reveal:
            out.append(hand((hour % 12 + minute / 60) * 30, r * 0.42, max(3.2, r * 0.07), TEXT if shown[0] else PRIMARY))
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(2.5, r * 0.05):.1f}" fill="{TEXT}"/>')
    return "".join(out)


def _render_clock(v: dict) -> str:
    """
    Analog clock face(s): numbers 1-12, minute ticks, a short hour hand and a
    long minute hand.
    One clock: time ("7:20") or hour + minute. Optional: minute_labels (bool;
    00, 5, ... 55 printed around the face), hands ("both" | "hour" | "minute" |
    "none"; the hands left off are the student's to draw), answer_box (bool; a
    box under the clock for writing the time).
    Several: clocks (list of times or {time, label, hands, ...}), lettered
    A, B, C unless they carry labels.
    choices (list of short texts): boxes under the clocks, to circle (one
    clock) or to match by drawing lines (several); see _clock_choices.
    The time is never printed on the student copy. With `reveal` (the answer
    key) the missing hands are drawn and the time is shown.
    """
    items = _clock_items(v)
    reveal = bool(v.get("reveal"))
    multi = len(items) > 1
    r = 58.0 if multi else 76.0
    minutes = [bool(_clock_opt(c, v, "minute_labels")) for c in items]
    ring = r * 0.32 if any(minutes) else 0.0
    cell = 2 * (r + ring + 5.0)
    gap = 14.0
    labels = ["" if c is v else str(c.get("label") or "").strip() for c in items]
    if multi and not any(labels) and v.get("letters", True) is not False:
        labels = [chr(65 + i) for i in range(len(items))]
    boxes = [bool(_clock_opt(c, v, "answer_box")) for c in items]
    times = [_clock_time(c) for c in items]
    label_h = 20.0 if any(labels) else 0.0
    box_h = 36.0 if any(boxes) else 0.0
    time_h = 18.0 if reveal and any(t and not b for t, b in zip(times, boxes)) else 0.0
    per_row = 4
    cols = min(len(items), per_row)
    rows = -(-len(items) // per_row)
    row_h = cell + label_h + box_h + time_h
    width = cols * cell + (cols - 1) * gap
    height = rows * row_h

    out = []
    for i, c in enumerate(items):
        cx = (i % per_row) * (cell + gap) + cell / 2
        y0 = (i // per_row) * row_h
        out.append(_clock_face(cx, y0 + cell / 2, r, times[i], _hands_shown(c, v), reveal, minutes[i]))
        y = y0 + cell
        if labels[i]:
            out.append(
                f'<text x="{cx:.1f}" y="{y + 14:.1f}" text-anchor="middle" font-size="14" '
                f'font-weight="700" fill="{TEXT}">{html.escape(labels[i])}</text>'
            )
        y += label_h
        digital = f"{times[i][0]}:{times[i][1]:02d}" if times[i] else ""
        if boxes[i]:
            out.append(
                f'<rect x="{cx - 38:.1f}" y="{y + 3:.1f}" width="76" height="28" rx="6" '
                f'fill="{BG}" stroke="{TEXT}" stroke-width="2"/>'
                f'<text x="{cx:.1f}" y="{y + 23:.1f}" text-anchor="middle" font-size="17" font-weight="700" '
                f'fill="{PRIMARY_DARK if reveal and digital else TEXT}">{digital if reveal and digital else ":"}</text>'
            )
        elif reveal and digital:
            out.append(
                f'<text x="{cx:.1f}" y="{y + box_h + 13:.1f}" text-anchor="middle" font-size="13" '
                f'font-weight="700" fill="{PRIMARY_DARK}">{digital}</text>'
            )

    # Choice boxes under the clocks: times to circle (one clock) or to match by
    # drawing lines (several). On the key the right box is outlined, or carries
    # its clock's label.
    choices = _clock_choices(v, items, times)
    if choices:
        box_w = max(70.0, 11.0 * max(len(c) for c in choices) + 26.0)
        box_gap = 14.0
        span = len(choices) * box_w + (len(choices) - 1) * box_gap
        if multi and rows == 1 and len(choices) == cols and box_w <= cell:
            centres = [i * (cell + gap) + cell / 2 for i in range(cols)]
        else:
            width = max(width, span)
            centres = [i * (box_w + box_gap) + box_w / 2 for i in range(len(choices))]
        y = height + (40.0 if multi else 12.0)          # room to draw the matching lines
        for bx, text in zip(centres, choices):
            hit = [i for i, t in enumerate(times) if t and text == f"{t[0]}:{t[1]:02d}"] if reveal else []
            out.append(
                f'<rect x="{bx - box_w / 2:.1f}" y="{y:.1f}" width="{box_w:.1f}" height="30" rx="6" fill="{BG}" '
                f'stroke="{PRIMARY if hit and not multi else TEXT}" stroke-width="{3 if hit and not multi else 2}"/>'
                f'<text x="{bx:.1f}" y="{y + 21:.1f}" text-anchor="middle" font-size="16" font-weight="700" '
                f'fill="{TEXT}">{html.escape(text)}</text>'
            )
            if hit and multi and labels[hit[0]]:
                out.append(
                    f'<text x="{bx:.1f}" y="{y + 45:.1f}" text-anchor="middle" font-size="13" font-weight="700" '
                    f'fill="{PRIMARY_DARK}">{html.escape(labels[hit[0]])}</text>'
                )
        height = y + 30 + (20 if reveal and multi else 4)
    return (
        f'<svg width="{width:.0f}" height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'xmlns="http://www.w3.org/2000/svg">' + "".join(out) + "</svg>"
    )


# -- Shapes -----------------------------------------------------------------

def _regular(n: int, r: float = 0.95, flat: bool = False) -> list[tuple[float, float]]:
    """Unit points of a regular polygon; `flat` rests it on a side."""
    start = -math.pi / 2 + (math.pi / n if flat else 0.0)
    return [(r * math.cos(start + 2 * math.pi * i / n), r * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]


def _centered(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Shift points so their bounding box is centred on the origin."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    dx, dy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [(x - dx, y - dy) for x, y in points]


# Polygons as points in a unit box (-1..1, y down); _shape_parts scales them.
# No "kite": to a K-2 child a kite is the toy, which the picture library draws.
_POLYGON_SHAPES: dict[str, list[tuple[float, float]]] = {
    "square": [(-0.82, -0.82), (0.82, -0.82), (0.82, 0.82), (-0.82, 0.82)],
    "rectangle": [(-1.0, -0.58), (1.0, -0.58), (1.0, 0.58), (-1.0, 0.58)],
    "triangle": [(0.0, -0.83), (0.96, 0.83), (-0.96, 0.83)],
    "right_triangle": [(-0.85, -0.85), (-0.85, 0.85), (0.85, 0.85)],
    "rhombus": [(0.0, -1.0), (0.62, 0.0), (0.0, 1.0), (-0.62, 0.0)],
    "trapezoid": [(-0.5, -0.58), (0.5, -0.58), (1.0, 0.58), (-1.0, 0.58)],
    "parallelogram": [(-0.5, -0.58), (1.0, -0.58), (0.5, 0.58), (-1.0, 0.58)],
    "pentagon": _centered(_regular(5)),
    "hexagon": _regular(6, flat=True),
    "heptagon": _centered(_regular(7)),
    "octagon": _regular(8, flat=True),
    "nonagon": _centered(_regular(9)),
    "decagon": _regular(10, flat=True),
    "star": _centered([
        ((1.0 if k % 2 == 0 else 0.42) * math.cos(-math.pi / 2 + k * math.pi / 5),
         (1.0 if k % 2 == 0 else 0.42) * math.sin(-math.pi / 2 + k * math.pi / 5))
        for k in range(10)
    ]),
}
_CURVED_SHAPES = ("circle", "oval", "semicircle", "quarter_circle", "heart")
_SOLID_SHAPES = ("cube", "rectangular_prism", "sphere", "cylinder", "cone", "pyramid")
_SHAPE_ALIASES = {
    "ellipse": "oval", "diamond": "rhombus", "trapezium": "trapezoid",
    "equilateral_triangle": "triangle", "right_angle_triangle": "right_triangle",
    "right_angled_triangle": "right_triangle",
    "half_circle": "semicircle", "semi_circle": "semicircle",
    "quarter_circle": "quarter_circle", "quadrant": "quarter_circle",
    "prism": "rectangular_prism", "cuboid": "rectangular_prism", "right_rectangular_prism": "rectangular_prism",
    "square_pyramid": "pyramid",
}


def supported_shapes() -> list[str]:
    """Every shape name the `shapes` visual can draw (2D first, then solids)."""
    return list(_POLYGON_SHAPES) + list(_CURVED_SHAPES) + list(_SOLID_SHAPES)


def shape_name(word) -> str | None:
    """The canonical shape for a word ("Hexagon", "half circle", "triangles"),
    or None when the word is not a shape this module draws."""
    key = re.sub(r"[^a-z0-9]+", "_", str(word or "").lower()).strip("_")
    for prefix in ("a_", "an_", "the_", "regular_"):
        if key.startswith(prefix):
            key = key[len(prefix):]
    known = set(supported_shapes())
    for k in (key, key[:-1] if key.endswith("s") else key):
        if k in known:
            return k
        if k in _SHAPE_ALIASES:
            return _SHAPE_ALIASES[k]
    return None


def _shape_parts(name: str, cx: float, cy: float, h: float, sw: float = 2.5) -> str | None:
    """SVG for one named shape centred on (cx, cy) inside a square of half-side
    h. White fill and a dark outline; a solid's far faces get a light tint and
    its hidden edges are dashed. None for a name this module does not draw.
    The fill reads `--shape-fill` first (a look hook), then the page's `--t-bg`."""
    def p(x: float, y: float) -> str:
        return f"{cx + x * h:.1f},{cy + y * h:.1f}"

    BG = SHAPE_FILL_VAR      # shadows the module's BG inside this function only

    ink = f'stroke="{TEXT}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"'
    thin = f'fill="none" stroke="{TEXT}" stroke-width="{max(1.0, sw * 0.55):.1f}" stroke-linecap="round"'
    dashed = thin + ' stroke-dasharray="4 3"'
    tint = PRIMARY_LIGHTEST

    def poly(points, fill: str = BG) -> str:
        return f'<polygon points="{" ".join(p(x, y) for x, y in points)}" fill="{fill}" {ink}/>'

    if name in _POLYGON_SHAPES:
        return poly(_POLYGON_SHAPES[name])
    if name == "circle":
        return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{0.9 * h:.1f}" fill="{BG}" {ink}/>'
    if name == "oval":
        return f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{h:.1f}" ry="{0.62 * h:.1f}" fill="{BG}" {ink}/>'
    if name == "semicircle":
        r = 0.95 * h
        return f'<path d="M{p(-0.95, 0.48)} A{r:.1f},{r:.1f} 0 0 1 {p(0.95, 0.48)} Z" fill="{BG}" {ink}/>'
    if name == "quarter_circle":
        r = 1.5 * h
        return f'<path d="M{p(-0.75, 0.75)} L{p(-0.75, -0.75)} A{r:.1f},{r:.1f} 0 0 1 {p(0.75, 0.75)} Z" fill="{BG}" {ink}/>'
    if name == "heart":
        return (
            f'<path d="M{p(0, 0.9)} C{p(-1.35, -0.05)} {p(-0.7, -1.15)} {p(0, -0.42)} '
            f'C{p(0.7, -1.15)} {p(1.35, -0.05)} {p(0, 0.9)} Z" fill="{BG}" {ink}/>'
        )
    if name == "cube":
        return (
            poly([(-0.9, -0.4), (-0.45, -0.85), (0.85, -0.85), (0.4, -0.4)], tint)
            + poly([(0.4, -0.4), (0.85, -0.85), (0.85, 0.45), (0.4, 0.9)], tint)
            + poly([(-0.9, -0.4), (0.4, -0.4), (0.4, 0.9), (-0.9, 0.9)])
        )
    if name == "rectangular_prism":
        return (
            poly([(-0.98, -0.2), (-0.56, -0.62), (0.97, -0.62), (0.55, -0.2)], tint)
            + poly([(0.55, -0.2), (0.97, -0.62), (0.97, 0.3), (0.55, 0.72)], tint)
            + poly([(-0.98, -0.2), (0.55, -0.2), (0.55, 0.72), (-0.98, 0.72)])
        )
    if name == "sphere":
        rx, ry = 0.9 * h, 0.27 * h
        return (
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{0.9 * h:.1f}" fill="{BG}" {ink}/>'
            f'<path d="M{p(-0.9, 0)} A{rx:.1f},{ry:.1f} 0 0 1 {p(0.9, 0)}" {dashed}/>'
            f'<path d="M{p(-0.9, 0)} A{rx:.1f},{ry:.1f} 0 0 0 {p(0.9, 0)}" {thin}/>'
        )
    if name == "cylinder":
        rx, ry = 0.68 * h, 0.24 * h
        return (
            f'<path d="M{p(-0.68, -0.66)} L{p(-0.68, 0.66)} A{rx:.1f},{ry:.1f} 0 0 0 {p(0.68, 0.66)} '
            f'L{p(0.68, -0.66)} Z" fill="{BG}" {ink}/>'
            f'<path d="M{p(-0.68, 0.66)} A{rx:.1f},{ry:.1f} 0 0 1 {p(0.68, 0.66)}" {dashed}/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy - 0.66 * h:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{tint}" {ink}/>'
        )
    if name == "cone":
        rx, ry = 0.7 * h, 0.22 * h
        return (
            f'<path d="M{p(0, -0.92)} L{p(-0.7, 0.66)} A{rx:.1f},{ry:.1f} 0 0 0 {p(0.7, 0.66)} Z" fill="{BG}" {ink}/>'
            f'<path d="M{p(-0.7, 0.66)} A{rx:.1f},{ry:.1f} 0 0 1 {p(0.7, 0.66)}" {dashed}/>'
        )
    if name == "pyramid":
        apex, a, b, c, d = (0.0, -0.9), (-0.9, 0.5), (0.3, 0.85), (0.9, 0.4), (-0.3, 0.05)
        return (
            poly([apex, b, c], tint) + poly([apex, a, b])
            + f'<path d="M{p(*a)} L{p(*d)} L{p(*c)} M{p(*apex)} L{p(*d)}" {dashed}/>'
        )
    return None


# ---------------------------------------------------------------------------
# LOOK HOOKS. A page look (sheet_looks.py: cut paper for K-2, workbook for 3-5)
# is a theme plus a body class; it restyles drawings from its stylesheet and
# never passes anything into render_visual. Beyond the --t-* theme variables,
# these are the handles it gets. Every one is off by default, so the classic
# sheet and a look that ignores them draw exactly as before.
#
#   --shape-fill     fill of a flat shape and of a solid's front face
#                    (default: the page's --t-bg)
#   .shape-item      <g> around each drawn shape; .shape-c0 .. .shape-c3 is its
#                    position in the row or among the choices, modulo 4, so a
#                    look can give neighbours different paper colours
#   .shape-face      <g> holding a small face (eyes, smile, cheeks) inside every
#                    flat shape. Emitted with display="none"; a look shows it
#                    with `.shape-face { display: inline }`. Solids have none.
#                    Keep it an SVG attribute: a stylesheet rule outranks an
#                    attribute but not an inline style, so style="display:none"
#                    would leave the faces hidden in every look.
#   --pic-tile       background of the tile behind a library picture
#                    (default: transparent); --pic-tile-radius, --pic-tile-pad
#   .pc-tile         the tile in a picture_choice card (an HTML div)
#   .pic-tile        the tile in a `pictures` row (an SVG rect; its corners
#                    follow --pic-tile-radius through the CSS `rx` property);
#                    .pic-c0 .. .pic-c3 is its position modulo 4 on both
#   .pic-ink         <g> holding a library picture as the one-colour drawing in
#                    the sheet's ink: what shows by default
#   .pic-flat        <g> holding the same picture in flat colour. Emitted with
#                    display="none" (an SVG attribute, for the same reason as
#                    the face). A look switches a page to colour pictures with
#                    `.pic-flat { display: inline } .pic-ink { display: none }`.
#                    Both layers come from picture_library.picture_svg, so they
#                    are there wherever a picture is drawn: picture_choice
#                    cards, `pictures` rows and counting_objects icons.
#   .diagram-ink     <image> holding a diagram-library drawing in black ink
#                    (a labeled_diagram whose subject is in the library): what
#                    shows by default and what a sheet prints
#   .diagram-colour  <image> holding the same drawing coloured in, same lines,
#                    when the library has a colour copy. Emitted with
#                    display="none"; slide decks show it with
#                    `.diagram-colour { display: inline } .diagram-ink { display: none }`.
# ---------------------------------------------------------------------------
SHAPE_FILL_VAR = f"var(--shape-fill, {BG})"
PIC_TILE_VAR = "var(--pic-tile, transparent)"


def _incircle(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """(x, y, r) of a circle that fits inside a convex-ish polygon: its area
    centroid and the distance from there to the nearest edge."""
    area = cx = cy = 0.0
    n = len(points)
    for i in range(n):
        (x1, y1), (x2, y2) = points[i], points[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    cx, cy = cx / (3 * area), cy / (3 * area)
    r = min(
        abs((x2 - x1) * (y1 - cy) - (x1 - cx) * (y2 - y1)) / math.hypot(x2 - x1, y2 - y1)
        for (x1, y1), (x2, y2) in ((points[i], points[(i + 1) % n]) for i in range(n))
    )
    return cx, cy, r


# Where a face sits in each flat shape: (x, y, radius of the room it has), in
# the shape's own unit box. Solids get no face.
_FACE_ROOM: dict[str, tuple[float, float, float]] = {name: _incircle(pts) for name, pts in _POLYGON_SHAPES.items()}
_FACE_ROOM.update({
    "circle": (0.0, 0.0, 0.9), "oval": (0.0, 0.0, 0.62), "semicircle": (0.0, 0.005, 0.475),
    "quarter_circle": (-0.129, 0.129, 0.621), "heart": (0.0, -0.02, 0.5),
})


def _shape_face(name: str, cx: float, cy: float, h: float) -> str:
    """The hidden face of a flat shape (two eyes, a smile, two cheeks), sized to
    the room inside it. display="none" unless a look's stylesheet shows it."""
    room = _FACE_ROOM.get(name)
    if not room:
        return ""
    fx, fy, s = cx + room[0] * h, cy + room[1] * h, 1.36 * room[2] * h / 60.0   # 60: the face is drawn on a 120 box
    eyes = "".join(
        f'<circle cx="{fx + side * 13 * s:.1f}" cy="{fy - 6 * s:.1f}" r="{5.2 * s:.1f}" fill="{TEXT}"/>'
        f'<circle cx="{fx + side * 13 * s + 1.6 * s:.1f}" cy="{fy - 7.8 * s:.1f}" r="{1.7 * s:.1f}" fill="#fff"/>'
        f'<circle cx="{fx + side * 25 * s:.1f}" cy="{fy + 7 * s:.1f}" r="{6 * s:.1f}" fill="#fff" opacity=".45"/>'
        for side in (-1, 1)
    )
    smile = (
        f'<path d="M{fx - 11 * s:.1f} {fy + 8 * s:.1f} Q{fx:.1f} {fy + 20 * s:.1f} {fx + 11 * s:.1f} {fy + 8 * s:.1f}" '
        f'fill="none" stroke="{TEXT}" stroke-width="{max(1.0, 3.2 * s):.1f}" stroke-linecap="round"/>'
    )
    return f'<g class="shape-face" display="none">{eyes}{smile}</g>'


# Half-side of a shape as a share of its cell. The farthest corner of any shape
# is 1.27 half-sides from its centre (a triangle's), so at 0.37 a shape turned
# to any angle still sits inside the cell and is never clipped.
_SHAPE_FILL = 0.37


def _shape_item(raw, rotation=None, size=None) -> dict | None:
    """One entry of a shapes list as {word, name, blank, rotation, scale, label}.
    `raw` is a name or {"shape": name, "rotation": degrees clockwise, "size":
    small|medium|large or 0.4-1.6, "label": text}."""
    if isinstance(raw, str):
        raw = {"shape": raw}
    if not isinstance(raw, dict):
        return None
    word = str(raw.get("shape") or raw.get("name") or "").strip()
    rot = raw.get("rotation") if raw.get("rotation") is not None else rotation
    try:
        rot = float(rot or 0) % 360
    except (TypeError, ValueError):
        rot = 0.0
    return {
        "word": word,
        "name": shape_name(word),
        "blank": word.lower() in ("", "?", "blank", "_", "empty"),
        "rotation": rot,
        "scale": _circle_scale(raw.get("size") if raw.get("size") is not None else size),
        "label": str(raw.get("label") or "").strip(),
    }


def _at(values, i: int):
    return values[i] if isinstance(values, list) and i < len(values) else None


def _shape_items(v: dict) -> list[dict]:
    """The shapes of one visual (at most 24). `shapes` is a list of names or
    dicts; a lone `shape` works too. Visual-level `rotation` / `size`, or
    `rotations` / `sizes` lists by position, fill in what an entry leaves out."""
    raw = v.get("shapes")
    if isinstance(raw, (str, dict)):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        one = v.get("shape") or v.get("name")
        raw = [one] if one else []
    scalar_rot = v.get("rotation") if not isinstance(v.get("rotation"), list) else None
    scalar_size = v.get("size") if not isinstance(v.get("size"), list) else None
    items = []
    for i, s in enumerate(raw[:24]):
        rot = _at(v.get("rotations"), i)
        size = _at(v.get("sizes"), i)
        item = _shape_item(s, rot if rot is not None else scalar_rot, size if size is not None else scalar_size)
        if item:
            items.append(item)
    return items


def _shape_at(item: dict, cx: float, cy: float, half: float, sw: float = 2.5, slot: int = 0) -> str:
    """One shapes entry drawn at (cx, cy): the shape (rotated), an empty
    dashed box holding "?" for a blank, or the word in a dashed box when it
    names nothing this module draws. `slot` is its position in the row or
    among the choices (a look hook, see LOOK HOOKS)."""
    parts = None if item["blank"] else (_shape_parts(item["name"], cx, cy, half, sw) if item["name"] else None)
    if parts:
        parts += _shape_face(item["name"], cx, cy, half)
        turn = f' transform="rotate({item["rotation"]:.0f} {cx:.1f} {cy:.1f})"' if item["rotation"] else ""
        return f'<g class="shape-item shape-c{slot % 4}"{turn}>{parts}</g>'
    box = (
        f'<rect x="{cx - half * 0.9:.1f}" y="{cy - half * 0.9:.1f}" width="{half * 1.8:.1f}" height="{half * 1.8:.1f}" '
        f'rx="6" fill="{BG}" stroke="{TEXT}" stroke-width="{max(1.2, sw * 0.6):.1f}" stroke-dasharray="5 4"/>'
    )
    if item["blank"]:
        return box + (
            f'<text x="{cx:.1f}" y="{cy:.1f}" dy="0.35em" text-anchor="middle" font-size="{half * 0.9:.0f}" '
            f'font-weight="700" fill="{TEXT}">?</text>'
        )
    word = item["word"]
    size = max(8.0, min(13.0, half * 3.1 / max(4, len(word))))
    return box + (
        f'<text x="{cx:.1f}" y="{cy:.1f}" dy="0.35em" text-anchor="middle" font-size="{size:.0f}" '
        f'fill="{TEXT}">{html.escape(word)}</text>'
    )


def _render_shapes(v: dict) -> str:
    """
    A row of real shape drawings (K-2 geometry): naming, sorting, counting,
    comparing, patterns.
    Required: shapes (list of names or {shape, rotation, size, label}); see
    supported_shapes(). "?" draws an empty box (the next shape in a pattern).
    Optional: letters (bool) letters them A, B, C.
    A shape's name is printed only with `reveal` (the answer key).
    """
    items = _shape_items(v)
    if not items:
        return _render_placeholder({"type": "shapes", "label": "(no shapes)"})
    reveal = bool(v.get("reveal"))
    n = len(items)
    if n == 1:
        base, per_row = 128.0, 1
    elif n <= 6:
        base, per_row = 96.0, n
    elif n <= 12:
        base, per_row = 76.0, 6
    else:
        base, per_row = 62.0, 8
    top = max(1.0, max(it["scale"] for it in items))
    cell = base * top
    gap = 10.0
    labels = [it["label"] for it in items]
    if v.get("letters") and not any(labels):
        labels = [chr(65 + i) if i < 26 else "" for i in range(n)]
    captions = []
    for it, lab in zip(items, labels):
        bits = [lab] if lab else []
        if reveal and it["name"] and not it["blank"]:
            bits.append(it["name"].replace("_", " "))
        captions.append(" · ".join(bits))
    cap_h = 20.0 if any(captions) else 0.0
    if cap_h:   # a cell is at least as wide as its caption ("rectangular prism" on the key)
        cell = max(cell, 6.6 * max(len(c) for c in captions) + 8.0)
    cols = min(n, per_row)
    rows = -(-n // per_row)
    width = cols * cell + (cols - 1) * gap
    height = rows * (cell + cap_h)
    sw = 2.5 if base >= 96 else 2.0

    out = []
    for i, it in enumerate(items):
        cx = (i % per_row) * (cell + gap) + cell / 2
        y0 = (i // per_row) * (cell + cap_h)
        out.append(_shape_at(it, cx, y0 + cell / 2, base * it["scale"] * _SHAPE_FILL, sw, slot=i))
        if captions[i]:
            out.append(
                f'<text x="{cx:.1f}" y="{y0 + cell + 14:.1f}" text-anchor="middle" font-size="{12 if reveal else 14}" '
                f'font-weight="700" fill="{PRIMARY_DARK if reveal else TEXT}">{html.escape(captions[i])}</text>'
            )
    return (
        f'<svg width="{width:.0f}" height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'xmlns="http://www.w3.org/2000/svg">' + "".join(out) + "</svg>"
    )


# -- Pictures of things -----------------------------------------------------

_PICTURE_TYPES = {"pictures", "picture", "picture_row", "images"}


def _picture_items(v: dict) -> list[dict]:
    """The pictures of one visual (at most 24) as {word, name, label, scale}.
    `items` is a list of names or {"picture": name, "label": text, "size": ...};
    a lone `picture` / `name` works too. `name` is None when the library has no
    picture for the word."""
    raw = v.get("items") or v.get("pictures") or v.get("names")
    if isinstance(raw, (str, dict)):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        one = v.get("picture") or v.get("name")
        raw = [one] if one else []
    items = []
    for s in raw[:24]:
        if isinstance(s, str):
            s = {"picture": s}
        if not isinstance(s, dict):
            continue
        word = str(s.get("picture") or s.get("name") or "").strip()
        if word:
            items.append({"word": word, "name": picture_library.resolve(word),
                          "label": str(s.get("label") or "").strip(), "scale": _circle_scale(s.get("size"))})
    return items


def _render_specimen(v: dict) -> str:
    """One bundled, verified photograph. Keep the attribution in the drawing on export."""
    from src.lms_agents.tools import specimen_photos
    pid = v.get("specimen")
    entry = specimen_photos.get(pid)
    credit = specimen_photos.credit(pid)
    uri = specimen_photos.uri(pid)
    if not entry or not credit or not uri:
        return _render_placeholder({"type": "specimen_photo", "label": "(photo missing)"})
    alt = html.escape(f"{entry['name']}, {entry['view']}")
    return (f'<figure style="margin:0;max-width:100%;width:260px;break-inside:avoid">'
            f'<img alt="{alt}" style="display:block;width:100%;height:auto" src="{uri}">'
            f'<figcaption style="font-size:12px">{html.escape(credit)}</figcaption></figure>')


def _render_pictures(v: dict) -> str:
    """
    One picture, or a row of them, from the bundled picture library: "what is
    this?", beginning sounds, sorting, counting mixed things.
    Required: items (list of picture names or {picture, label, size}).
    Optional: words (bool) prints each picture's word under it. By default a
    picture is not named on the student copy (its name is usually the answer);
    the answer key names every one. letters (bool) letters them A, B, C.
    A word the library has no picture for is printed in a dashed box.
    """
    items = _picture_items(v)
    if not items:
        return _render_placeholder({"type": "pictures", "label": "(no pictures)"})
    reveal = bool(v.get("reveal"))
    show_words = bool(v.get("words")) or reveal
    n = len(items)
    if n == 1:
        base, per_row = 128.0, 1
    elif n <= 6:
        base, per_row = 96.0, n
    elif n <= 12:
        base, per_row = 76.0, 6
    else:
        base, per_row = 62.0, 8
    cell = base * max(1.0, max(it["scale"] for it in items))
    gap = 10.0
    letters = [chr(65 + i) if v.get("letters") and i < 26 else "" for i in range(n)]
    captions = []
    for it, letter in zip(items, letters):
        bits = [b for b in (letter, it["label"] or (it["word"] if show_words and it["name"] else "")) if b]
        captions.append(" · ".join(bits))
    cap_h = 20.0 if any(captions) else 0.0
    if cap_h:
        cell = max(cell, 6.6 * max(len(c) for c in captions) + 8.0)
    cols = min(n, per_row)
    rows = -(-n // per_row)
    width = cols * cell + (cols - 1) * gap
    height = rows * (cell + cap_h)

    out = []
    for i, it in enumerate(items):
        cx = (i % per_row) * (cell + gap) + cell / 2
        y0 = (i // per_row) * (cell + cap_h)
        side = base * it["scale"] * 0.84
        drawing = picture_library.picture_svg(it["word"], side, x=cx - side / 2, y=y0 + (cell - side) / 2) if it["name"] else None
        if drawing:   # the tile behind it: invisible unless a look sets --pic-tile
            pad = side * 0.07
            drawing = (
                f'<rect class="pic-tile pic-c{i % 4}" x="{cx - side / 2 - pad:.1f}" y="{y0 + (cell - side) / 2 - pad:.1f}" '
                f'width="{side + 2 * pad:.1f}" height="{side + 2 * pad:.1f}" fill="{PIC_TILE_VAR}"/>'
            ) + drawing
        out.append(drawing or _shape_at({"blank": False, "name": None, "word": it["word"], "rotation": 0.0},
                                        cx, y0 + cell / 2, base * 0.4))
        if captions[i]:
            named = reveal and not it["label"] and not v.get("words")
            out.append(
                f'<text x="{cx:.1f}" y="{y0 + cell + 14:.1f}" text-anchor="middle" font-size="{12 if named else 14}" '
                f'font-weight="700" fill="{PRIMARY_DARK if named else TEXT}">{html.escape(captions[i])}</text>'
            )
    return (
        f'<svg width="{width:.0f}" height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'xmlns="http://www.w3.org/2000/svg">' + "".join(out) + "</svg>"
    )


def _render_polygon_or_shapes(v: dict) -> str:
    """`polygon` and its old alias `shape`: a measured polygon when it has
    sides or vertices, a named shape drawing when it only names one."""
    if not v.get("sides") and not v.get("vertices") and (v.get("shape") or v.get("shapes") or v.get("name")):
        return _render_shapes(v)
    return _render_polygon(v)


# -- Picture choices --------------------------------------------------------

_CHOICE_ART = 80.0


def _choice_cards(v: dict) -> list[dict]:
    """One card per option as {art, word, key, wide}. An option is a word, a
    picture from the bundled library ("cat", or {"picture": "cat"}), a drawn
    shape ({"shape": "circle", ...}, or a plain word that IS a shape name) or a
    clock ({"clock": "3:30"}). `key` is what the answer key prints under a
    drawing that carries no word.

    Plain words are all or nothing: they are drawn only when EVERY plain word
    of the row has a drawing. A row where "cat" had a picture and "big" did not
    would tell the student which words are things.

    A shape or a clock never carries its name (that is usually the answer). A
    picture carries its word under it unless the visual says `"words": false`
    or the row also holds shapes or clocks."""
    options = None
    for k in ("options", "choices", "items", "pictures"):
        if isinstance(v.get(k), list) and v.get(k):
            options = v[k]
            break
    if not options:
        try:
            count = max(1, min(6, int(v.get("count", 3))))
        except (TypeError, ValueError):
            count = 3
        return [{"art": "", "word": chr(65 + i), "key": "", "wide": False} for i in range(count)]

    reveal = bool(v.get("reveal"))
    scalar_rot = v.get("rotation") if not isinstance(v.get("rotation"), list) else None
    scalar_size = v.get("size") if not isinstance(v.get("size"), list) else None
    parsed: list[tuple[str, Any]] = []
    for i, o in enumerate(options[:8]):
        rot = _at(v.get("rotations"), i)
        size = _at(v.get("sizes"), i)
        rot = rot if rot is not None else scalar_rot
        size = size if size is not None else scalar_size
        if isinstance(o, dict) and (o.get("clock") is not None or o.get("time") is not None):
            clock = dict(o["clock"]) if isinstance(o.get("clock"), dict) else {"time": o.get("clock") or o.get("time")}
            for key in ("hands", "minute_labels"):
                if o.get(key) is not None and clock.get(key) is None:
                    clock[key] = o[key]
            parsed.append(("clock", (clock, str(o.get("label") or "").strip())))
        elif isinstance(o, dict) and (o.get("shape") or o.get("name")) and shape_name(o.get("shape") or o.get("name")):
            parsed.append(("shape", _shape_item(o, rot, size)))
        elif isinstance(o, dict) and (o.get("picture") or o.get("image")):
            name = str(o.get("picture") or o.get("image")).strip()
            label = str(o.get("label") or "").strip()
            if picture_library.has_picture(name):
                parsed.append(("picture", {"name": name, "label": label}))
            else:
                parsed.append(("word", label or name))
        elif isinstance(o, dict):
            word = next((str(o[k]) for k in ("label", "text", "word", "shape", "name", "option", "value") if o.get(k)), "")
            parsed.append(("word", word.strip()))
        elif isinstance(o, str) and shape_name(o):
            item = _shape_item(o, rot, size)
            parsed.append(("shape", {**item, "word_key": o.strip(), "plain": o.strip()}))
        elif isinstance(o, str) and picture_library.has_picture(o):
            parsed.append(("picture", {"name": o.strip(), "label": "", "plain": o.strip()}))
        else:
            parsed.append(("plain_word", str(o).strip()))

    # Plain words: drawn only when every one of them can be.
    if any(kind == "plain_word" for kind, _ in parsed):
        parsed = [("plain_word", p["plain"]) if kind in ("shape", "picture") and p.get("plain") else (kind, p)
                  for kind, p in parsed]
    parsed = [("word", p) if kind == "plain_word" else (kind, p) for kind, p in parsed]
    words_flag = v.get("words")
    show_words = (words_flag is not False) and (
        words_flag is True or not any(kind in ("shape", "clock") for kind, _ in parsed))

    top = max([1.0] + [p["scale"] for kind, p in parsed if kind == "shape"])
    art = _CHOICE_ART
    cards = []
    for i, (kind, p) in enumerate(parsed):
        if kind == "shape":
            svg = (
                f'<svg width="{art:.0f}" height="{art:.0f}" viewBox="0 0 {art:.0f} {art:.0f}" '
                f'xmlns="http://www.w3.org/2000/svg">'
                + _shape_at(p, art / 2, art / 2, art * _SHAPE_FILL * p["scale"] / top, slot=i)
                + "</svg>"
            )
            key = (p.get("word_key") or p["name"].replace("_", " ")) if reveal else ""
            cards.append({"art": svg, "word": p["label"], "key": key, "wide": False})
        elif kind == "clock":
            clock, label = p
            minutes = bool(clock.get("minute_labels"))
            r = 42.0 if minutes else 50.0
            side = 2 * (r * (1.32 if minutes else 1.0) + 4)
            time = _clock_time(clock)
            svg = (
                f'<svg width="{side:.0f}" height="{side:.0f}" viewBox="0 0 {side:.0f} {side:.0f}" '
                f'xmlns="http://www.w3.org/2000/svg">'
                + _clock_face(side / 2, side / 2, r, time, _hands_shown(clock, clock), reveal, minutes)
                + "</svg>"
            )
            key = f"{time[0]}:{time[1]:02d}" if reveal and time else ""
            cards.append({"art": svg, "word": label, "key": key, "wide": True})
        elif kind == "picture":
            word = p["label"] or (p["name"] if show_words else "")
            cards.append({"art": picture_library.picture_svg(p["name"], art) or "", "word": word,
                          "key": p["name"] if reveal and not word else "", "wide": False, "tile": True})
        else:
            cards.append({"art": "", "word": p or chr(65 + i), "key": "", "wide": False})
    return cards


def choices_are_drawn(v) -> bool:
    """Whether a picture_choice shows any drawing (a picture, a shape or a
    clock) rather than words alone. Slide builders use it to pick a layout."""
    return isinstance(v, dict) and any(c["art"] for c in _choice_cards(v))


_SOUND_QUESTION_RE = re.compile(
    r"/[a-z]{1,3}/|\bsounds?\b|\b(?:starts?|begins?|ends?) with\b|\brhym|\bsyllables?\b", re.IGNORECASE)
_LETTER_TAG_RE = re.compile(r"(?<![A-Za-z'’])[A-F](?![A-Za-z'’])")


def tidy_picture_choices(content: dict) -> list[str]:
    """Settle two things about picture choices in freshly written content,
    in place, instead of trusting the model with them (the first live sheet
    got both wrong on all eight questions). Returns what was changed.

    - A question that asks which PICTURE has a sound ("Which picture starts
      with /s/?", rhymes, syllables) hides the words under its pictures unless
      the model set `words` itself: the printed word hands a reader the answer.
    - `letters` (A, B, C tags) are dropped unless the answer names a choice by
      its letter. A stray letter beside a picture misleads on exactly the
      sheets that teach letters and sounds.

    Run once when a sheet is written. Renderers never call it, so a stored
    sheet re-renders the same."""
    changed: list[str] = []
    for q in (content.get("questions") or []) if isinstance(content, dict) else []:
        v = q.get("visual") if isinstance(q, dict) else None
        if not isinstance(v, dict) or str(v.get("type") or "").strip().lower() not in _CHOICE_TYPES:
            continue
        n = q.get("question_number", "?")
        text = str(q.get("question_text") or "")
        if v.get("letters") and not _LETTER_TAG_RE.search(str(q.get("answer") or "")):
            v.pop("letters")
            changed.append(f"question {n}: letter tags removed (the answer does not use them)")
        if v.get("words") is None and "picture" in text.lower() and _SOUND_QUESTION_RE.search(text) and choices_are_drawn(v):
            v["words"] = False
            changed.append(f"question {n}: words under the pictures hidden (a sound question)")
    return changed


def unlisted_picture_options(content: dict) -> list[str]:
    """Questions that ask the student to look at pictures but whose row prints
    as words because an option has no drawing. One line per question, for the
    checker's revision notes: "Question 8: no picture for 'mop'"."""
    found: list[str] = []
    for q in (content.get("questions") or []) if isinstance(content, dict) else []:
        v = q.get("visual") if isinstance(q, dict) else None
        if not isinstance(v, dict) or str(v.get("type") or "").strip().lower() not in _CHOICE_TYPES:
            continue
        if "picture" not in str(q.get("question_text") or "").lower():
            continue
        options = next((v[k] for k in ("options", "choices", "items", "pictures") if isinstance(v.get(k), list) and v.get(k)), [])
        missing = [str(o).strip() for o in options
                   if isinstance(o, str) and o.strip() and not shape_name(o) and not picture_library.has_picture(o)]
        if missing:
            found.append(f"Question {q.get('question_number', '?')}: no picture for " + ", ".join(f"'{m}'" for m in missing[:4]))
    return found


def _render_picture_choice(v: dict) -> str:
    """
    A row of choices the student circles.
    Required: options (list) OR count (int, lettered empty choices).
    An option is a word (printed as the word in a box: a clean label-only
    choice, wrapped, never overflowing), a picture from the bundled library
    ("cat", {"picture": "cat"}; see picture_library), a drawn shape
    ({"shape": "circle", "rotation": 30, "size": "small"}; a plain word that
    is a shape name is drawn too) or a clock ({"clock": "3:30"}).
    Optional: letters (bool) tags the choices A, B, C; words (bool) prints or
    hides the word under each picture (see _choice_cards for the default).
    A drawn shape's name and a clock's time print only with `reveal` (the key).
    HTML cards, not one SVG: words wrap inside their card at any length, and
    the cards flex (never a fixed pixel width), so a row of drawings shrinks to
    fit a narrow column before it wraps.
    """
    cards = _choice_cards(v)
    longest = max((len(c["word"]) for c in cards), default=0)
    width = " pc-wider" if longest > 26 else (" pc-wide" if longest > 12 or any(c["wide"] for c in cards) else "")
    lettered = bool(v.get("letters"))
    out = []
    for i, c in enumerate(cards):
        out.append(
            f'<div class="pc-card{width}{" pc-lettered" if lettered else ""}">'
            + (f'<span class="pc-letter">{chr(65 + i)}</span>' if lettered else "")
            + (f'<div class="pc-art{f" pc-tile pic-c{i % 4}" if c.get("tile") else ""}">{c["art"]}</div>' if c["art"] else "")
            + (f'<div class="pc-word">{html.escape(c["word"])}</div>' if c["word"] else "")
            + (f'<div class="pc-key">{html.escape(c["key"])}</div>' if c["key"] else "")
            + "</div>"
        )
    drawn = " pc-drawn" if all(c["art"] and not c["word"] for c in cards) else ""
    return f'<div class="pc-row{width}{drawn}" style="--pc-n:{len(cards)}">{"".join(out)}</div>'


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
        # Older elementary measurement figures used page coordinates. Named
        # geometry and its angle-marked predecessors use Cartesian coordinates.
        up = bool(v.get("cartesian") or v.get("vertex_labels") or any(
            isinstance(label, str) and re.fullmatch("[A-Z]", label) for label in v.get("angle_labels") or ()
        ))
        coords = math_figures.polygon_points(vertices)
        xs, ys = zip(*coords)
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span = max(max_x - min_x, max_y - min_y) or 1
        pts = []
        for x, y in zip(xs, ys):
            nx = ((x - min_x) / span) * (size * 0.82) + size * 0.09
            ny = ((max_y - y if up else y - min_y) / span) * (size * 0.82) + size * 0.09
            pts.append((nx, ny))
    elif 3 <= sides <= 12:
        # Regular polygon inscribed in a circle. Start at top (angle -pi/2).
        pts = []
        for i in range(sides):
            theta = -_math.pi / 2 + (2 * _math.pi * i / sides)
            pts.append((cx + radius * _math.cos(theta), cy + radius * _math.sin(theta)))
    else:
        return _render_placeholder({"type": "polygon", "label": "(invalid polygon spec)"})

    n = len(pts)
    vertex_labels, side_labels, angle_labels, _ = math_figures.polygon_labels(v, n)
    highlighted = v.get("highlighted_side")
    # Labels go outward from the shape's own centre, not the canvas's: a wide
    # rectangle sits in the top of the canvas, and measured from the canvas
    # centre its bottom label landed inside it.
    gx, gy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    # The drawing is as large as the shape and its labels, so no label is cut
    # off at the canvas edge ("3 units" beside a rectangle) and a flat shape
    # leaves no empty band under it.
    box = [min(p[0] for p in pts) - 2, min(p[1] for p in pts) - 2, max(p[0] for p in pts) + 2, max(p[1] for p in pts) + 2]

    def text(x: float, y: float, anchor: str, font: int, label, attrs: str) -> str:
        label = str(label)
        w = len(label) * font * 0.62
        x0 = x - w if anchor == "end" else (x - w / 2 if anchor == "middle" else x)
        box[0], box[2] = min(box[0], x0), max(box[2], x0 + w)
        box[1], box[3] = min(box[1], y - font), max(box[3], y + font * 0.3)
        return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{font}" {attrs}>'
                f'{html.escape(label)}</text>')

    points_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    pieces = [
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
        dx, dy = mx - gx, my - gy
        norm = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / norm, dy / norm
        if abs(ux) > 0.7:
            # A side that faces left or right: the label reads away from it.
            pieces.append(text(mx + ux * 7, my + 4, "start" if ux > 0 else "end", 11, label, 'fill="var(--t-text, #1C1917)"'))
        else:
            pieces.append(text(mx + ux * 12, my + uy * 12 + 4, "middle", 11, label, 'fill="var(--t-text, #1C1917)"'))

    for i, label in enumerate(vertex_labels):
        if label:
            x, y = pts[i]
            dx, dy = x - gx, y - gy
            norm = math.hypot(dx, dy) or 1
            pieces.append(text(x + 12*dx/norm, y + 12*dy/norm + 3, "middle", 11, label,
                               'fill="var(--t-text, #1C1917)" font-weight="600"'))

    # Angle labels at each vertex, offset slightly inward
    for i, label in enumerate(angle_labels[:n]):
        if not label:
            continue
        a = pts[i]
        if (v.get("cartesian") or any(vertex_labels)) and str(label).strip() in {"90°", "90"}:
            prev, nxt = pts[i-1], pts[(i+1) % n]
            lengths = math.dist(a, prev), math.dist(a, nxt)
            if min(lengths) > 0:
                u, w = [(p[0]-a[0], p[1]-a[1]) for p in (prev,nxt)]
                ux, uy = u[0]/lengths[0], u[1]/lengths[0]
                wx, wy = w[0]/lengths[1], w[1]/lengths[1]
                if abs(ux*wx + uy*wy) < .015:
                    mark = " ".join(f"{a[0]+8*x:.1f},{a[1]+8*y:.1f}" for x,y in ((ux,uy),(ux+wx,uy+wy),(wx,wy)))
                    pieces.append(f'<polyline points="{mark}" fill="none" stroke="{TEXT}" stroke-width="1.2"/>')
                    continue
        dx, dy = gx - a[0], gy - a[1]
        norm = (dx * dx + dy * dy) ** 0.5 or 1
        pieces.append(text(a[0] + dx / norm * 16, a[1] + dy / norm * 16 + 3, "middle", 10, label,
                           'fill="var(--t-primary, #F97316)" font-weight="600"'))

    pad = 3
    x0, y0 = box[0] - pad, box[1] - pad
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    return (
        f'<svg width="{w:.0f}" height="{h:.0f}" viewBox="{x0:.1f} {y0:.1f} {w:.1f} {h:.1f}" '
        f'xmlns="http://www.w3.org/2000/svg">' + "".join(pieces) + "</svg>"
    )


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


def _render_file_picture(v: dict) -> str:
    """A picture from the teacher's own file (Phase 162): a quiz read from a PDF or a Word file keeps the
    picture a question needs. The picture is stored once, privately, and drawn here from its key; a key
    that is not one of those pictures draws a plain note, never another file."""
    from src.lms_agents.tools.file_quiz import picture_uri

    uri = picture_uri(v.get("key"))
    if not uri:
        return _render_placeholder({"type": "picture", "label": "(the picture from your file is missing)"})
    alt = html.escape(str(v.get("alt") or "A picture from the teacher's file"))
    return (f'<img class="file-picture" src="{uri}" alt="{alt}" '
            'style="display:block; max-width:100%; max-height:3.6in; height:auto; margin:4px 0;" />')


from src.lms_agents.tools.humanities_maps import render as _render_historical_map

def _render_rectangle_grid(v):
    from src.lms_agents.tools.rectangle_grid import svg
    return svg(v)


VISUAL_HANDLERS = {
    "rectangle_grid": _render_rectangle_grid,
    "historical_map": _render_historical_map,
    # K-2 math
    "ten_frame": _render_ten_frame,
    "number_bond": _render_number_bond,
    "counting_objects": _render_counting_objects,
    "base_ten_blocks": _render_base_ten_blocks,
    "clock": _render_clock,
    "analog_clock": _render_clock,               # alias
    "clock_face": _render_clock,                 # alias
    "clocks": _render_clock,                     # alias
    "shapes": _render_shapes,
    "shape_row": _render_shapes,                 # alias
    "shapes_2d": _render_shapes,                 # alias
    "shape_2d": _render_shapes,                  # alias
    "flat_shapes": _render_shapes,               # alias
    "solid_shapes": _render_shapes,              # alias
    "specimen_photo": _render_specimen,
    "pictures": _render_pictures,
    "picture": _render_pictures,                 # alias
    "picture_row": _render_pictures,             # alias
    "images": _render_pictures,                  # alias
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
    "polygon": _render_polygon_or_shapes,
    "shape": _render_polygon_or_shapes,           # alias (a named shape draws through `shapes`)
    "angle": _render_angle,
    "geometry_figure": render_figure,
    # Science
    "data_table": _render_data_table,
    "punnett_square": render_punnett_square,
    "labeled_diagram": _render_labeled_diagram,
    "diagram": _render_labeled_diagram,           # alias
    "science_drawing": _render_science_drawing,   # painted by Sunburst for the sheet (Phase 173)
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
    "file_picture": _render_file_picture,         # a picture from the teacher's own file (Phase 162)
    match_list.TYPE: match_list.render,           # a matching exercise from the teacher's file, kept whole (Phase 201)
}


# Types whose answer-key view differs from the student copy: the key draws a
# clock's missing hands and prints its time, and names each drawn shape.
KEY_REVEAL_TYPES = {"punnett_square"} | _GRID_TYPES | _CLOCK_TYPES | _SHAPE_TYPES | _CHOICE_TYPES | _PICTURE_TYPES | {"shape", "polygon", "science_drawing"}
# Drawings whose `labels` are the student's task: numbered lines and a word bank on the student copy, the names on the
# key. Every renderer that shows a student copy hides their labels.
LABEL_TASK_TYPES = frozenset({"labeled_diagram", "diagram", "science_drawing"})


def for_answer_key(visual):
    """The visual as the answer key (and the teacher deck) shows it. Returns a
    copy carrying `reveal` for the types in KEY_REVEAL_TYPES and the visual
    itself otherwise; the stored content is never mutated."""
    if isinstance(visual, dict):
        vtype = str(visual.get("type") or "").strip().lower()
        if vtype in KEY_REVEAL_TYPES or (visual.get("blanks") and VISUAL_HANDLERS.get(vtype) is _render_mermaid_visual):
            return _AnswerKeyVisual(visual, reveal=True)
    return visual


def answered_on_drawing(visual) -> bool:
    """Whether the student answers on the drawing itself, so a sheet adds no
    write-on line under it: a picture choice (circle one), or a clock that
    carries its own answer box, choices to circle or match, or a hand left off
    for the student to draw. Never raises."""
    if not isinstance(visual, dict):
        return False
    vtype = str(visual.get("type") or "").strip().lower()
    if vtype in _CHOICE_TYPES:
        return True
    if vtype == match_list.TYPE:
        return match_list.read(visual) is not None      # a blank beside every item
    if vtype in _LABELED_DIAGRAM_TYPES:
        # A library drawing carries a write-on line at every callout.
        plan = _library_plan(visual.get("subject"), [l for l in (visual.get("labels") or []) if str(l or "").strip()])
        return bool(plan and plan["callouts"])
    if vtype == "science_drawing":
        # Labels are written on the picture's lines, or joined to it by lines the student draws.
        return any(str(l or "").strip() for l in visual.get("labels") or [])
    if vtype not in _CLOCK_TYPES:
        return False
    try:
        items = _clock_items(visual)
        if any(_clock_opt(c, visual, "answer_box") or _hands_shown(c, visual) != (True, True) for c in items):
            return True
        return bool(_clock_choices(visual, items, [_clock_time(c) for c in items]))
    except Exception:  # noqa: BLE001 - a layout hint must never break a render
        return False


def natural_width(visual) -> float | None:
    """The width in CSS px a visual takes before anything shrinks it, for layout
    decisions (two questions across a page, a packet work box). Read from the
    drawing itself, so it always agrees with what is rendered: one clock is 162
    (211 with minute labels), three clocks 406 (517), three shapes 308, six 626.
    A picture-choice row reports its cards at full size (they flex and wrap
    below that). None for visuals that flow as HTML or that cannot be drawn.
    Sheet layout looks this function up by name to decide whether a clock or a
    row of shapes fits half a page, so keep it at module level, taking the
    visual dict, returning px or None, and never raising."""
    if not isinstance(visual, dict):
        return None
    vtype = str(visual.get("type") or "").strip().lower()
    try:
        if vtype in _CHOICE_TYPES:
            cards = _choice_cards(visual)
            longest = max((len(c["word"]) for c in cards), default=0)
            each = 184 if longest > 26 else (138 if longest > 12 or any(c["wide"] for c in cards) else 104)
            row = float(len(cards) * each + (len(cards) - 1) * 10)
            zoom = re.search(r'--vis-zoom:([\d.]+)', _sized('<div class="pc-row', visual))
            return row * float(zoom.group(1)) if zoom else row
        size = natural_size(visual)
        return size[0] if size else None
    except Exception:  # noqa: BLE001 - a layout hint must never break a render
        return None


def natural_size(visual) -> tuple[float, float] | None:
    """(width, height) in CSS px of a drawing that is one <svg>, at the size its visual asks for. None for picture
    cards, tables, Mermaid diagrams and anything that cannot be drawn. Never raises."""
    if not isinstance(visual, dict):
        return None
    vtype = str(visual.get("type") or "").strip().lower()
    try:
        handler = VISUAL_HANDLERS.get(vtype)
        if handler is None or handler is _render_mermaid_visual or vtype in _CHOICE_TYPES:
            return None
        root = _ROOT_SVG_RE.match(_sized(handler(visual), visual))
        w = re.search(r'\swidth="([\d.]+)"', root.group(0)) if root else None
        h = re.search(r'\sheight="([\d.]+)"', root.group(0)) if root else None
        return (float(w.group(1)), float(h.group(1))) if w and h else None
    except Exception:  # noqa: BLE001 - a layout hint must never break a render
        return None


def is_grid(visual) -> bool:
    return isinstance(visual, dict) and str(visual.get("type") or "").strip().lower() in _GRID_TYPES


def grid_floor(visual) -> float | None:
    """The smallest height in px a coordinate grid may print at (Phase 183): the height at which its boxes are
    GRID_MIN_BOX, because students plot and count on them. A page may draw a grid smaller than it is drawn (a
    worksheet's graphs two across), never smaller than this. Its own height when its boxes are no bigger than that
    already (twenty boxes or more across), and None for any other drawing or a grid that cannot be drawn."""
    if not is_grid(visual):
        return None
    size = natural_size(visual)
    try:
        x_min, x_max, y_min, y_max = function_graphs.bounds(visual)
    except (TypeError, ValueError):
        return None
    span = max(x_max - x_min, y_max - y_min)
    if size is None or span <= 0:
        return None
    box = (max(size) - GRID_MARGIN * 2) / span
    return round(size[1] * min(1.0, GRID_MIN_BOX / box), 1) if box > 0 else None


def supported_visual_types() -> list[str]:
    """Return the canonical (non-alias) list for use in agent prompts."""
    return [
        "ten_frame", "number_bond", "counting_objects", "base_ten_blocks", "clock", "shapes", "pictures",
        "fraction_bar", "fraction_circle", "array", "bar_model", "area_model", "rectangle_grid",
        "number_line", "hundredths_grid", "coordinate_grid", "equation_box", "function_table",
        "geometry_figure", "punnett_square", "data_table", "labeled_diagram", "science_drawing",
        "letter_box", "word_box", "handwriting_lines", "picture_choice",
        "cycle_diagram", "flow_chart", "timeline", "concept_map",
    ]
