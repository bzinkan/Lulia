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

import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)

PX_PER_INCH = 96
SCALE = 2                # screenshots at twice the CSS size, so a printed picture stays sharp
DEFAULT_WIDTH_PX = 624   # 6.5 in: a Letter page's text width in Word


def drawing_description(visual: dict | None) -> str:
    """Transcribe only fields shown by the drawing. Never include prompts, keys or hidden labels."""
    if not isinstance(visual, dict) or visual.get("hide_labels"):
        return ""

    def label(value) -> str:
        if not isinstance(value, (str, float, int)):
            return "blank"
        return " ".join(str(value).split()) or "blank"

    kind = visual.get("type")
    if kind == "specimen_photo":
        from src.lms_agents.tools import specimen_photos
        if entry := specimen_photos.get(visual.get("specimen")):
            return f"{entry['name']}, {entry['view']}. {specimen_photos.credit(visual['specimen'])}"
        return ""
    if kind in ("data_table", "function_table"):
        headers = visual.get("headers") or []
        keys = headers
        if kind == "function_table":
            headers = [visual.get("x_label", "x"), visual.get("y_label", "y")]
            keys = ["x", "y"]
        if not headers:
            return ""
        lines = ["Table. " + " | ".join(map(label, headers))]
        for row in visual.get("rows") or []:
            if isinstance(row, dict):
                cells = [row.get(k, "") for k in keys]
            elif isinstance(row, (list, tuple)):
                cells = list(row[:2] if kind == "function_table" else row)
                cells.extend([""] * (len(headers) - len(cells)))
            else:
                return ""
            lines.append(" | ".join(map(label, cells)))
        return "\n".join(lines)
    if kind == "bar_model" and visual.get("parts"):
        parts = [label(p.get("label")) for p in visual["parts"] if isinstance(p, dict)]
        total = " Total " + label(visual["total"]) + "." if visual.get("total") else ""
        return "Bar model, left to right. " + " | ".join(parts) + "." + total
    return ""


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
    from playwright.sync_api import sync_playwright

    fragments = [h if h and h.strip() else "" for h in htmls]
    if measure_baseline:
        # An empty inline-block's bottom is on the surrounding text baseline. It adds no ink or width.
        marker = '<span data-vx-baseline style="display:inline-block;width:0;height:0;vertical-align:baseline"></span>'
        fragments = [h + marker if h else "" for h in fragments]
    doc = _document(fragments, css, body_class, width_px, transparent)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            try:
                page = browser.new_page(viewport={"width": width_px + 40, "height": 900}, device_scale_factor=SCALE)
                page.set_default_timeout(timeout_ms)
                page.set_content(doc, wait_until="load")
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
