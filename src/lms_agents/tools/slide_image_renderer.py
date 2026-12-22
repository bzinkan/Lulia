"""Rasterize slide HTML (with inline SVG visuals) to full-bleed PNG via headless Chromium.

The catalog slide-deck pipeline builds one 16:9 HTML document per slide — grade-styled
by the pedagogy brief's layout_directives and carrying visual_renderer SVG — and this
module screenshots each at 1920x1080. Pillow/video_slide_renderer is the fallback if
Chromium is unavailable, so the pipeline never hard-fails.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

SLIDE_W = 1920
SLIDE_H = 1080


def html_to_png(html: str, out_path: str, width: int = SLIDE_W, height: int = SLIDE_H) -> str:
    """Render a self-contained HTML string to a width×height PNG. Returns out_path."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--force-color-profile=srgb"])
        try:
            page = browser.new_page(viewport={"width": width, "height": height},
                                    device_scale_factor=1)
            page.set_content(html, wait_until="networkidle")
            # Clip to exactly the slide box so content never overflows the frame.
            page.screenshot(path=out_path, clip={"x": 0, "y": 0, "width": width, "height": height})
        finally:
            browser.close()
    return out_path


def check_slide_fit(page, number: int):
    """Check rendered text and diagrams before baking them into an uneditable picture. No text leaves the page."""
    from src.lms_agents.tools.slide_layout import SlideTooFull

    fits = page.evaluate("""async () => {
        await document.fonts.ready;
        const frame = document.querySelector('.slide').getBoundingClientRect();
        const root = document.querySelector('[data-slide-fit]');
        const chip = root.querySelector('.chip').getBoundingClientRect();
        const items = root.querySelectorAll(
            '.teach-title,.problem,.steps li,.bullets li,.result,.prompt,.answerbox,.key-row,.vcol svg,.vcol img,.vcol table');
        return [...items].every(el => {
            const r = el.getBoundingClientRect();
            if (!r.width && !r.height) return true; // Hidden print-only variant
            return r.top >= chip.bottom - 1 && r.bottom <= frame.bottom + 1 &&
                   r.left >= frame.left - 1 && r.right <= frame.right + 1 &&
                   (el.tagName === 'svg' || el.scrollHeight <= el.clientHeight + 2);
        });
    }""")
    if not fits:
        raise SlideTooFull(f"Slide {number} is crowded. Shorten the text or split the slide before sharing.")


def slides_html_to_pngs(htmls: list[str], out_dir: str, prefix: str = "slide") -> list[str]:
    """Render a list of slide HTML strings to PNGs in out_dir. One browser, many pages."""
    from playwright.sync_api import sync_playwright

    os.makedirs(out_dir, exist_ok=True)
    paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--force-color-profile=srgb"])
        try:
            for i, html in enumerate(htmls):
                page = browser.new_page(viewport={"width": SLIDE_W, "height": SLIDE_H},
                                        device_scale_factor=1)
                page.set_content(html, wait_until="networkidle")
                if 'data-slide-fit="' in html:
                    check_slide_fit(page, i + 1)
                out = os.path.join(out_dir, f"{prefix}_{i:03d}.png")
                page.screenshot(path=out, clip={"x": 0, "y": 0, "width": SLIDE_W, "height": SLIDE_H})
                page.close()
                paths.append(out)
        finally:
            browser.close()
    return paths


# Bare 16:9 wrapper. The real pipeline injects the theme :root CSS vars +
# visual_renderer.get_visual_css(); grade look comes from the brief's layout_directives.
def wrap_slide(body_html: str, css: str = "") -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{{margin:0;padding:0;width:{SLIDE_W}px;height:{SLIDE_H}px;overflow:hidden;
      font-family:'Segoe UI',system-ui,sans-serif;box-sizing:border-box;}}
    *{{box-sizing:border-box;}}
    {css}
    </style></head><body>{body_html}</body></html>"""


if __name__ == "__main__":
    # Visual self-test: a K-2 (big/playful + ten-frame) slide vs an HS (dense/clean +
    # coordinate grid) slide — proving grade-appropriate styling + SVG both rasterize.
    home = os.path.expanduser("~")

    ten_frame = """<svg width="640" height="280" viewBox="0 0 640 280">
      <g fill="none" stroke="#D86C52" stroke-width="4">
      {cells}</g></svg>""".format(cells="".join(
        f'<rect x="{20+ (i%5)*120}" y="{20+(i//5)*120}" width="110" height="110" rx="12" '
        f'fill="{"#FBBF77" if i < 7 else "white"}"/>' for i in range(10)))

    k2 = wrap_slide(f"""
      <div style="background:#FFF7EC;height:100%;padding:80px;display:flex;flex-direction:column;">
        <div style="font-size:34px;color:#D86C52;font-weight:800;">Grade 1 · Math 🐝</div>
        <div style="font-size:86px;font-weight:800;color:#3C2A1E;line-height:1.15;margin:30px 0;">
          How many are filled?</div>
        <div style="display:flex;justify-content:center;margin:10px 0;">{ten_frame}</div>
        <div style="font-size:64px;color:#3C2A1E;margin-top:auto;">Write the number: ____</div>
      </div>""")

    grid = """<svg width="520" height="520" viewBox="0 0 520 520">
      <rect width="520" height="520" fill="white" stroke="#E7E5E4"/>
      {lines}
      <line x1="260" y1="0" x2="260" y2="520" stroke="#3C2A1E" stroke-width="2"/>
      <line x1="0" y1="260" x2="520" y2="260" stroke="#3C2A1E" stroke-width="2"/>
      <line x1="40" y1="480" x2="480" y2="40" stroke="#D86C52" stroke-width="4"/>
    </svg>""".format(lines="".join(
        f'<line x1="{i*52}" y1="0" x2="{i*52}" y2="520" stroke="#F0EEEA"/>'
        f'<line x1="0" y1="{i*52}" x2="520" y2="{i*52}" stroke="#F0EEEA"/>' for i in range(11)))

    hs = wrap_slide(f"""
      <div style="height:100%;padding:60px 70px;display:flex;flex-direction:column;">
        <div style="font-size:20px;color:#78716C;font-weight:600;border-bottom:2px solid #E7E5E4;padding-bottom:10px;">
          Algebra 1 · A-REI.10 · Linear Functions</div>
        <div style="display:flex;gap:50px;margin-top:30px;align-items:center;">
          <div style="flex:1;">
            <div style="font-size:32px;font-weight:700;color:#1C1917;">
              Graph the line y = -2x + 6 and identify its slope and y-intercept.</div>
            <ol style="font-size:24px;color:#1C1917;line-height:1.7;margin-top:24px;">
              <li>Slope (m): __________</li>
              <li>y-intercept (b): __________</li>
              <li>x-intercept: __________</li>
              <li>Is the function increasing or decreasing?</li>
            </ol></div>
          <div>{grid}</div>
        </div>
      </div>""")

    pk = html_to_png(k2, os.path.join(home, "slide_test_k2.png"))
    ph = html_to_png(hs, os.path.join(home, "slide_test_hs.png"))
    print("K2 slide:", pk, os.path.getsize(pk), "bytes")
    print("HS slide:", ph, os.path.getsize(ph), "bytes")
