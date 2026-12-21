import json

import pytest

from scripts import build_example_review as desk


def test_pilot_uses_balanced_classrooms_and_the_same_drafts_as_the_full_review():
    page = desk.render(pilot=True)
    rows = json.loads(page.split('id="packets">', 1)[1].split("</script>", 1)[0])
    cells = {(p["family"], p["band"]) for p in rows}
    assert cells == {("ela", "k2"), ("science", "g35"), ("math", "g68"), ("languages", "g912")}
    # Compare the delivered JSON in both files (tuples become arrays in the browser).
    full = json.loads(desk.render().split('id="packets">', 1)[1].split("</script>", 1)[0])
    original = {p["id"]: p for p in full}
    for family, band in cells:
        group = [p for p in rows if (p["family"], p["band"]) == (family, band)]
        assert any(p.get("drawing_svg") for p in group)
        assert sum(p.get("kind") == "failure" for p in group) == 3
        assert sum(p.get("kind", "exemplar") == "exemplar" for p in group) == 5
        assert all(p == original[p["id"]] for p in group)
    assert desk.validate({"schema": desk.SCHEMA, "notes": [
        {"id": item["id"], "sha256": item["content_sha256"], "rating": "Revise", "reason": "Fixture only"}
        for item in rows]})["checked"] == len(rows)


def test_all_drafts_with_their_exact_digest(monkeypatch):
    data = desk.inventory()
    assert len([p for p in data if p.get("kind") != "visual"]) == 384
    assert len({(p["band"], p["family"]) for p in data}) == 48
    assert all(p["id"] and p["content_sha256"] for p in data)
    data[0]["task"] = "</script><script>broken()</script>"
    monkeypatch.setattr(desk, "inventory", lambda: data)
    page = desk.render()
    assert "__REVIEW_DATA__" not in page
    assert data[0]["task"] not in page
    assert "default-src 'none'" in page
    raw = page.split('id="packets">', 1)[1].split("</script>", 1)[0]
    assert json.loads(raw)[0]["task"] == data[0]["task"]


def test_review_notes_cannot_change_generation_or_hide_stale_or_duplicate_decisions():
    draft = desk.inventory()[0]
    row = dict(id=draft["id"], sha256=draft["content_sha256"], rating="Recommend", reason="Fictional test only")
    doc = {"schema": desk.SCHEMA, "notes": [row]}
    before = desk.teaching_examples.coverage()
    assert desk.validate(doc)["checked"] == 1
    assert desk.teaching_examples.coverage() == before
    for notes in ([], [None], [row, row], [dict(row, sha256="outdated")], [dict(row, rating="approved")],
                  [dict(row, reason="  ")], [dict(row, id="teacher.private")]):
        with pytest.raises(ValueError):
            desk.validate(dict(doc, notes=notes))


def test_offline_desk_uses_the_exact_local_student_svgs_and_invalidates_changed_geometry(monkeypatch):
    from src.lms_agents.tools import visual_renderer

    page = desk.render()
    packets = json.loads(page.split('id="packets">', 1)[1].split("</script>", 1)[0])
    drawings = [packet for packet in packets if packet.get("drawing_svg")]
    assert {(p["family"], p["band"]) for p in drawings} == set(desk.teaching_examples.CASES)
    assert all(not p["reviewed"] for p in drawings)
    assert "img-src data:" in page and "data:image/svg+xml" in page and "figure.alt=d.drawing_description" in page
    assert 'id="drawing"' in page and 'id="mono"' in page
    draft = drawings[0]
    doc = {"schema": desk.SCHEMA, "notes": [{"id": draft["id"], "sha256": draft["content_sha256"],
                                              "rating": "Revise", "reason": "Illustrative test only."}]}
    assert desk.validate(doc)["checked"] == 1
    original = visual_renderer.render_visual
    monkeypatch.setattr(visual_renderer, "render_visual", lambda visual:
                        original(visual).replace("<svg ", '<svg data-altered="1" '))
    with pytest.raises(ValueError, match="outdated"):
        desk.validate(doc)


def test_notes_ignore_blank_or_foreign_rows_but_preserve_partial_work():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch()
        except api.Error as exc:
            pytest.skip(f"Chromium not available: {exc}")
        try:
            page = browser.new_page(offline=True, accept_downloads=False)
            page.set_content(desk.render(pilot=True))
            draft = json.loads(page.locator("#packets").text_content())[0]
            row = {"id": draft["id"], "sha256": draft["content_sha256"], "rating": "", "reason": "Draft text"}
            reason = page.locator("#reason")
            reason.fill("   ")
            assert page.evaluate("notes.size") == 0

            def resume(rows):
                page.locator("#load").set_input_files({
                    "name": "notes.json", "mimeType": "application/json",
                    "buffer": json.dumps({"schema": desk.SCHEMA, "notes": rows}).encode(),
                })

            resume([dict(row, id="foreign"), dict(row, sha256="old"), dict(row, reason=""),
                    dict(row, reason=" \t "), row])
            api.expect(page.locator("#notice")).to_contain_text("Loaded 1 of 5")
            api.expect(reason).to_have_value("Draft text")
            resume([dict(row, reason="Replacement")])
            api.expect(page.locator("#notice")).to_contain_text("Loaded 0 of 1")
            api.expect(reason).to_have_value("Draft text")
            assert page.locator("#progress").inner_text().startswith("0 of ")
        finally:
            browser.close()


def test_inspect_svg_with_keyboard_preserves_grayscale_and_resets_on_navigation():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch()
        except api.Error as exc:
            pytest.skip(f"Chromium not available: {exc}")
        try:
            page = browser.new_page(offline=True, viewport={"width": 320, "height": 680})
            page.set_content(desk.render())
            page.locator("#drawing").select_option("number_line")
            page.locator("#mono").check()
            toggle = page.get_by_role("button", name="Enlarge diagram")
            api.expect(toggle).to_be_enabled()
            image = page.locator("#image img")
            source = image.get_attribute("src")
            toggle.press("Enter")
            page.keyboard.press("Tab")
            box = page.get_by_role("region", name="Enlarged diagram")
            api.expect(box).to_be_focused()
            assert image.evaluate("e=>e.clientWidth===2*e.naturalWidth")
            assert box.evaluate("e=>e.scrollWidth>e.clientWidth && getComputedStyle(e).filter==='grayscale(1)'")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            box.press("ArrowRight")
            assert box.evaluate("""async el => {
                for (let i = 0; i < 60 && !el.scrollLeft; i++) await new Promise(requestAnimationFrame);
                return el.scrollLeft > 0;
            }""")
            page.emulate_media(media="print")
            assert image.evaluate("e=>e.clientWidth<=e.parentElement.clientWidth")
            page.emulate_media(media="screen")
            assert image.get_attribute("src") == source
            page.locator("#next").click()
            api.expect(toggle).to_have_attribute("aria-pressed", "false")
            assert page.locator("#image").evaluate("e=>!e.scrollLeft && !e.hasAttribute('tabindex')")
            page.locator("#drawing").select_option("data_table")
            api.expect(page.get_by_role("table")).to_be_visible()
            api.expect(toggle).to_have_count(0)
        finally:
            browser.close()
