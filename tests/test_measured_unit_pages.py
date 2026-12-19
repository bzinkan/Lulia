"""Check the final letter pages and the type size of enlarged copies."""
import fitz
from playwright.sync_api import sync_playwright

from src.lms_agents.tools import sheet_looks
from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
from src.lms_agents.tools.template_renderer import render_template


RECORD = [["Site", "Length in meters", "Width in meters"], ["Birch", 8, 4], ["Elm", 7, 5],
          ["Maple", 6, 3], ["Pine", 9, 2]]
ORDER = dict(grade_level="4", subject="Math", package_mode="unit", illustrate_worksheet=True,
             lesson_collection={"record": RECORD})


def _render(order, theme="illustrated", teacher=False):
    prompts = [
        "Use Pine’s length and width from the table to sketch its rectangle on paper. Label all four sides in meters. "
        "Use one table entry to explain why two opposite sides share a label.",
        "Trace the boundary of Birch once. Write its perimeter as a sum without finding the total. "
        "Use a detail from your trace to explain how you included every side once.",
        "Mark Maple’s equal rows and write its area as a multiplication without finding the product. "
        "Explain what each factor counts in your marked grid.",
        "Each cell edge on Elm measures one meter. Name the unit for Elm’s area. Explain your choice "
        "by describing one whole cell in the diagram.",
    ]
    visuals = [dict(type="data_table", headers=RECORD[0], rows=RECORD[1:])]
    for name, w, h in RECORD[1:4]:
        visuals.append(dict(type="rectangle_grid", name=name, columns=w, rows=h, unit="m"))
    content = dict(title="Measurement Review",
                   instructions="Choose two prompts. Work on your own, then check each other’s evidence.",
                   questions=[dict(question_number=i, question_text=q, question_type="short_answer",
                                   visual=v) for i, (q, v) in enumerate(zip(prompts, visuals), 1)],
                   scaffolds={"self_check_prompt": "Check each unit."})
    return render_template("worksheet", content, teacher, theme=theme, meta=sheet_looks.meta_from(order))


def test_illustrated_unit_fits_two_letter_sheets_without_changing_grids():
    rendered = _render(ORDER)
    assert 'id="measured-unit"' in rendered
    assert rendered.count('class="visual-table"') == 1
    assert rendered.count("rows of unit squares") >= 3
    with fitz.open(stream=html_to_pdf_bytes(rendered), filetype="pdf") as doc:
        assert len(doc) == 2
        first, second = [" ".join(p.get_text().split()) for p in doc]
        assert "Use Pine" in first and "Trace the boundary" in first
        assert "Mark Maple" in second and "Each cell edge on Elm" in second and "Check each unit" in second


def test_accessible_copy_uses_the_same_template_and_honors_minimum_text_size():
    rendered = _render(dict(ORDER, week_version_profile="large_print"))
    assert 'id="measured-unit"' in rendered
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            page.emulate_media(media="print")
            page.set_content(rendered.replace(
                "</head>", "<style>:root { --accommodation-font-min: 21pt }</style></head>"), timeout=10000)
            assert page.locator(".question-text").evaluate_all(
                "els => els.map(el=>getComputedStyle(el).fontSize)") == ["28px"] * 4
        finally:
            browser.close()


def test_early_grades_other_styles_and_keys_keep_their_original_layout():
    for change in (dict(grade_level="2"), dict(illustrate_worksheet=False), dict(lesson_collection=None),
                   dict(package_mode="lesson")):
        assert 'id="measured-unit"' not in _render({**ORDER, **change})
    assert 'id="measured-unit"' not in _render(ORDER, theme="academic")
    assert 'id="measured-unit"' not in _render(ORDER, teacher=True)


def test_cover_matches_approved_geometry_in_deck_and_print_without_replacing_saved_art(monkeypatch):
    import base64
    import io
    from PIL import Image
    from src.lms_agents.tools import slide_artwork as art

    order = dict(ORDER, output_template_id="slide_deck", topic="Side lengths")
    content = dict(title="Side lengths", deck=dict(title="Side lengths",
                   meta=dict(grade="4", subject="Math", art_subject="Math")), questions=[])
    encoded, caption = art.cover_for(content, order, "Side lengths")
    assert not caption and encoded == art._measurement_cover(8, 4)
    with Image.open(io.BytesIO(base64.b64decode(encoded))) as pic:
        assert pic.size == (800, 800)
        # Count distinct vertical and horizontal lines, including both borders.
        def strokes(values):
            return sum(b and not a for a, b in zip([False] + values, values))
        assert strokes([pic.getpixel((x, 313))[0] < 140 for x in range(90, 710)]) == 9
        assert strokes([pic.getpixel((368, y))[0] < 140 for y in range(162, 520)]) == 5
    html = render_template("slide_deck", content, meta=sheet_looks.meta_from(order))
    assert encoded in html
    original = art._measurement_cover(6, 2)
    assert art.cover_for({**content, art.FIELD: original}, order, "Side lengths")[0] == original
    monkeypatch.setattr(art, "_library_cover", lambda _: "existing")
    for options in ({"slide_image_style": "photo"}, {"art_subject": "Music"}, {"package_mode": "lesson"},
                    {"lesson_collection": {}}, {"subject": "Science"}):
        assert art.cover_for(content, {**order, **options}, "Side lengths")[0] != encoded
