"""Exercise the public lesson previews on a local dashboard. No API or analytics requests."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

SIZES = ((320, 680), (390, 844), (430, 932), (540, 960), (541, 960),
         (1440, 960), (844, 390), (568, 320), (667, 375))
FORMATS = ("slides", "support", "exit", "ink", "student", "key", "plan")


def inspect_selector(selector, label):
    # A native select can clip its selected text without a scrollWidth overflow.
    # Measure with the page's actual font and reserve room for Chromium's arrow.
    free = selector.evaluate("""async el => {
      await document.fonts.ready;
      const style = getComputedStyle(el);
      const ctx = document.createElement('canvas').getContext('2d');
      ctx.font = style.fontWeight + ' ' + style.fontSize + ' ' + style.fontFamily;
      return el.clientWidth - 20 - ctx.measureText(el.selectedOptions[0].text).width;
    }""")
    if free < 0:
        raise ValueError(f"{label} needs {-free:.1f}px more space")


def check(page, port):
    from playwright.sync_api import expect

    origin = f"http://127.0.0.1:{port}/"

    def local_only(route):
        request = route.request
        if (request.method != "GET" or not request.url.startswith(origin)
                or request.url[len(origin):].startswith(("api/", "sample-events"))):
            return route.abort()
        return route.continue_()

    page.route("**/*", local_only)
    # The server sends the tabs before React attaches their event handlers.
    # The mount event is intercepted and aborted locally by local_only.
    with page.expect_request(origin + "sample-events", timeout=120000):
        page.goto(origin, wait_until="domcontentloaded", timeout=120000)
    sheet = page.locator("#sample-sheet")
    dialog = page.get_by_role("dialog")
    for i, (width, height) in enumerate(SIZES):
        page.set_viewport_size({"width": width, "height": height})
        band = ("phonics", "water", "rates", "cells")[i % 4]
        page.locator(f"#band-{band}").click()
        expect(sheet).to_have_attribute("data-topic", band)
        for area, name in ((sheet, "inline"), (dialog, "enlarged")):
            if name == "enlarged":
                sheet.get_by_role("button", name=re.compile("^Enlarge .+")).click()
                expect(dialog).to_be_visible()
            selector = area.get_by_role("combobox", name="Lesson format")
            for fmt in FORMATS:
                context = f"{width}×{height} {band} {name} {fmt}"
                selector.select_option(fmt)
                expect(area.locator(f'[data-format="{fmt}"]')).to_be_visible()
                inspect_selector(selector, context)
                if name == "enlarged":
                    if not dialog.evaluate("""d => {
                      const box = d.getBoundingClientRect(), zone = d.querySelector('section');
                      const form = d.querySelector('select').getBoundingClientRect();
                      return box.top >= -1 && box.bottom <= innerHeight + 1 && zone.clientHeight >= 100 &&
                        form.bottom <= innerHeight && form.right <= innerWidth && form.left >= 0;
                    }"""):
                        raise ValueError(f"{context} has controls or content outside the dialog")
                if fmt == "slides":
                    last = area.get_by_role("button", name=re.compile(r"^Slide 3\."))
                    last.click()
                    expect(last).to_have_attribute("aria-pressed", "true")
        dialog.get_by_role("button", name="Close preview").click()
        expect(dialog).to_be_hidden()


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium", type=Path, help="Optional installed Chromium path")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Use a local dashboard port from 1 to 65535.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.chromium) if args.chromium else None)
        try:
            page = browser.new_page(service_workers="block", has_touch=True, is_mobile=True, reduced_motion="reduce")
            check(page, args.port)
        finally:
            browser.close()
    print(len(SIZES) * len(FORMATS) * 2, "local lesson format checks passed")


if __name__ == "__main__":
    main()
