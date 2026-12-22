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


def check_keyboard(page, sheet, dialog):
    from playwright.sync_api import expect

    press = page.keyboard.press
    tabs = page.get_by_role("tablist", name="Grade band")
    expect(page.get_by_role("heading", level=2, name="Explore a sample lesson")).to_have_count(1)
    for _ in range(15):
        if tabs.evaluate("el => el.contains(document.activeElement)"):
            break
        press("Tab")
    else:
        raise ValueError("Cannot reach the sample lesson tabs by keyboard")

    def check_ring(selector):
        expect(selector).to_be_focused()
        if not selector.evaluate("""el => {
          const css = getComputedStyle(el);
          return el.matches(':focus-visible') && parseFloat(css.outlineWidth) >= 3 &&
            css.outlineStyle !== 'none' && parseFloat(css.outlineOffset) <= 0;
        }"""):
            raise ValueError("Missing or clipped keyboard focus ring")

    # A native dialog may briefly give focus to browser chrome at a Tab boundary.
    def cross_edge(key, target):
        press(key)
        if page.evaluate("document.activeElement === document.body"):
            press(key)
        expect(target).to_be_focused()

    for index, band in enumerate(("phonics", "water", "rates", "cells")):
        press("Home" if index == 0 else "ArrowRight")
        expect(tabs.get_by_role("tab", selected=True)).to_have_id(f"band-{band}")
        expect(sheet).to_have_attribute("data-topic", band)
        openers = sheet.get_by_role("button", name=re.compile(r"^Enlarge .+ for .+"))
        expect(openers).to_have_count(2)
        press("Tab")
        expect(openers.first).to_be_focused()
        press("Enter")
        expect(dialog.get_by_role("heading", level=2)).to_have_count(1)
        layouts = dialog.get_by_role("group", name="Preview layout")
        read = layouts.get_by_role("button", name="Read", exact=True)
        full_page = layouts.get_by_role("button", name="Page", exact=True)
        zoom = layouts.get_by_role("button", name="Zoom in", exact=True)
        initial = read if page.evaluate("matchMedia('(max-width: 680px)').matches") else full_page
        expect(initial).to_have_attribute("aria-pressed", "true")
        for mode in (read, full_page, zoom):
            expect(mode).to_be_focused()
            press("Enter")
            expect(mode).to_have_attribute("aria-pressed", "true")
            expect(layouts.locator('[aria-pressed="true"]')).to_have_count(1)
            expect(mode).to_be_focused()
            if mode is read:
                expect(dialog.locator('[data-reading="true"]')).to_be_visible()
            else:
                expect(dialog.locator('[data-reading="true"]')).to_have_count(0)
            press("Tab")
        expect(dialog.get_by_role("button", name="Close preview")).to_be_focused()
        press("Tab")
        check_ring(dialog.get_by_role("region"))
        press("Tab")
        expect(dialog.get_by_role("button", name="Previous format")).to_be_focused()
        press("Tab")
        selector = dialog.get_by_role("combobox", name="Lesson format")
        check_ring(selector)
        seen = set()
        for step in range(len(FORMATS)):
            press("Home" if step == 0 else "ArrowDown")
            fmt = selector.input_value()
            seen.add(fmt)
            expect(dialog.locator(f'[data-format="{fmt}"]')).to_be_visible()
            expect(selector).to_be_focused()
        if seen != set(FORMATS):
            raise ValueError(f"Keyboard missed formats for {band}: {set(FORMATS) - seen}")
        press("Home")  # End with an overview, whose last control is Next format.
        press("Escape")
        expect(openers.first).to_be_focused()
        press("Tab")
        press("Tab")
        check_ring(sheet.get_by_role("combobox", name="Lesson format"))
        press("Tab")
        press("Tab")
        expect(openers.last).to_be_focused()
        press("Enter")
        expect(read).to_be_focused()
        expect(initial).to_have_attribute("aria-pressed", "true")
        cross_edge("Shift+Tab", dialog.get_by_role("button", name="Next format"))
        cross_edge("Tab", read)
        press("Escape")
        expect(openers.last).to_be_focused()
        for _ in range(5):
            press("Shift+Tab")
        expect(tabs.get_by_role("tab", selected=True)).to_be_focused()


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
    for width, height in ((1440, 960), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        check_keyboard(page, sheet, dialog)
    for i, (width, height) in enumerate(SIZES):
        page.set_viewport_size({"width": width, "height": height})
        band = ("phonics", "water", "rates", "cells")[i % 4]
        page.locator(f"#band-{band}").click()
        expect(sheet).to_have_attribute("data-topic", band)
        for area, name in ((sheet, "inline"), (dialog, "enlarged")):
            if name == "enlarged":
                sheet.get_by_role("button", name=re.compile("^Enlarge .+")).first.click()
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
    print("Keyboard checks passed for four lessons at desktop and phone widths")
    print(len(SIZES) * len(FORMATS) * 2, "local lesson format checks passed")


if __name__ == "__main__":
    main()
