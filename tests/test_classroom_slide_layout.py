"""Actual editable PowerPoint and Chromebook output from the same synthetic lesson. No Drive calls."""
import io
import re
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import pytest
from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from src.lms_agents.tools import assignment_pptx as pptx, slide_answers, student_slides as student
from tests.test_print_accommodation_layout import browser as browser


QUESTION = ("Explain why a tree casts a longer shadow in the early morning than at noon. "
            "Use two measurements in your explanation.")
ANSWER = ("At 8 a.m. the shadow measured six meters. At noon it measured two meters. "
          "Sunlight reached the tree at a lower angle in the morning, so the shadow stretched farther.")
HEADING = "What changes the length of a shadow during the day?"
BULLETS = ["Measure the shadow from the base of the tree to its tip.",
           "Keep the tree and the starting point the same each time.",
           "Compare the measurements before and after noon."]
TABLE = {"type": "data_table", "headers": ["Time", "Length"], "rows": [
    ["8 a.m.", "6 m"], ["10 a.m.", "4 m"], ["Noon", "2 m"], ["2 p.m.", "3 m"]]}
NOTE = "Check for confusion between the tree and its shadow."


def lesson(deck=False, picture=False):
    visual = {"visual": TABLE} if picture else {}
    content = {"title": "Measuring shadows", "questions": [
        {"question_number": 1, "question_text": QUESTION, "answer": ANSWER, **visual},
        {"question_number": 2, "question_text": "What tool could you use to measure length?", "answer": "Meter stick"},
    ]}
    if deck:
        content["deck"] = {"teach": [{"title": HEADING, "bullets": BULLETS, "notes": NOTE, **visual}],
                           "worked_example": {"problem": "How much did the shadow shorten from 10 a.m. to noon?",
                                              "steps": ["Start at 4 m.", "Subtract the noon length of 2 m."],
                                              "answer": "The shadow shortened by 2 m."}}
    return {"title": content["title"], "output_template_id": "slide_deck" if deck else "worksheet",
            "status": "complete", "version": 1, "work_order": {"grade_level": "5", "subject": "Science"},
            "content_json": content}


def shape(slide, text):
    return next(s for s in slide.shapes if s.has_text_frame and text in s.text)


def assert_separate(deck, slide):
    boxes = [s for s in slide.shapes if s.top > 0]
    for i, a in enumerate(boxes):
        assert 0 <= a.left < a.left + a.width <= deck.slide_width
        assert a.top < a.top + a.height <= deck.slide_height
        for b in boxes[:i]:
            assert (a.left + a.width <= b.left or b.left + b.width <= a.left
                    or a.top + a.height <= b.top or b.top + b.height <= a.top), (a.name, b.name)


@pytest.mark.parametrize("teacher", [True, False])
def test_native_deck_gives_heading_its_own_row_and_respects_the_key(teacher):
    row = lesson(True, picture=True)
    data, count = pptx.build_editable_pptx_bytes(row, "teacher" if teacher else "student")
    deck = Presentation(io.BytesIO(data))
    assert count == len(deck.slides) == (6 if teacher else 5)
    teach, worked, practice = (deck.slides[i] for i in (1, 2, 3))
    for slide in (teach, worked, practice):
        assert_separate(deck, slide)
    title, body = shape(teach, HEADING), shape(teach, BULLETS[-1])
    assert title.width > body.width and title.top + title.height < body.top
    assert body.text_frame.paragraphs[0].runs[0].font.size.pt >= 18
    assert int(body.text_frame.paragraphs[0]._p.pPr.get("indent")) < 0
    assert shape(worked, "How much").top < shape(worked, "Start at").top
    response = shape(practice, ANSWER if teacher else "Your answer")
    assert response.height.inches >= (1.8 if teacher else 2.9)
    assert response.text_frame.vertical_anchor == MSO_ANCHOR.TOP
    assert response.text_frame.paragraphs[0].alignment == PP_ALIGN.LEFT
    if teacher:
        assert teach.notes_slide.notes_text_frame.text == NOTE
        assert shape(deck.slides[-1], ANSWER).width.inches > 11
    else:
        with ZipFile(io.BytesIO(data)) as archive:
            payload = b"".join(archive.read(name) for name in archive.namelist() if name.endswith(".xml"))
        assert ANSWER.encode() not in payload and NOTE.encode() not in payload
        assert all(not slide.has_notes_slide for slide in deck.slides)


def test_student_typing_uses_extra_space_and_survives_readback():
    row = lesson()
    data, _ = student.build_student_slides_bytes(row, pictures=False)
    deck = Presentation(io.BytesIO(data))
    answer = shape(deck.slides[1], slide_answers.ANSWER_PROMPT)
    assert answer.height.inches >= 3.5 and answer.text_frame.vertical_anchor == MSO_ANCHOR.TOP
    assert answer.height > shape(deck.slides[2], slide_answers.ANSWER_PROMPT).height
    assert answer.text_frame.paragraphs[0].alignment == PP_ALIGN.LEFT
    answer.text = "Six meters in the morning.\nTwo meters at noon."
    out = io.BytesIO()
    deck.save(out)
    result = slide_answers.read_answers(out.getvalue(), slide_answers.questions_for(row, data))
    assert "Six meters" in result.answers[1] and "Two meters" in result.answers[1]
    assert not result.notes.get(1)


def test_browser_preview_matches_native_response_and_does_not_clip(browser):
    row = lesson(picture=True)
    row["content_json"]["questions"][1]["question_text"] = (
        "Which tool can measure length?\nA. Thermometer\nB. Meter stick\nC. Balance\nD. Stopwatch")
    # The image renderer launches its own synchronous Playwright process. Keep it off the fixture loop.
    with ThreadPoolExecutor(max_workers=1) as pool:
        data, _ = pool.submit(student.build_student_slides_bytes, row).result()
    deck = Presentation(io.BytesIO(data))
    html, _ = student.student_slides_html(row, texts={})
    assert ANSWER not in html and 'data-lulia-edit="q:1"' in html
    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.abort())
        page.set_content(html)
        for n in (1, 2):
            slide = deck.slides[n]
            assert_separate(deck, slide)
            box = shape(slide, slide_answers.ANSWER_PROMPT)
            if n == 1:
                assert box.width.inches < 8 and box.height.inches >= 2.9
            for width in (1024, 640):
                page.set_viewport_size({"width": width, "height": 900})
                x, y, w, h, fits = page.locator(".ss-slide").nth(n).evaluate("""slide => {
                    const a = slide.getBoundingClientRect()
                    const b = slide.querySelector(".ss-answer").getBoundingClientRect()
                    const fits = [...slide.querySelectorAll(".ss-box")].every(el =>
                        el.scrollHeight <= el.clientHeight + 2 && el.scrollWidth <= el.clientWidth + 2)
                    return [(b.left-a.left)/a.width,(b.top-a.top)/a.height,b.width/a.width,b.height/a.height,fits]
                }""")
                assert fits
                assert (x, y, w, h) == pytest.approx((
                    box.left/deck.slide_width, box.top/deck.slide_height,
                    box.width/deck.slide_width, box.height/deck.slide_height), abs=0.002)
    finally:
        page.close()


def test_old_exports_are_not_reused_for_changed_layouts():
    row = lesson()
    variant = student.drive_variant(row)
    assert variant != "chromebook" and re.fullmatch(student.DRIVE_VARIANTS, variant) and len(variant) <= 16
    deck = lesson(True, picture=True)
    for kind in ("teacher", "student", "classroom-deck"):
        edition = pptx.slides_export_variant(deck, kind)
        assert edition != kind and (kind != "classroom-deck" or len(edition) <= 16)
    assert pptx.EDITABLE_LAYOUT > 1


def test_unreadable_slides_fail_before_upload_without_echoing_the_answer():
    row = lesson()
    row["content_json"]["questions"][0]["question_text"] = "Compare these measurements.\n" * 50
    with pytest.raises(student.StudentSlidesUnavailable, match="Question 1"):
        student.build_student_slides_bytes(row, pictures=False)
    with pytest.raises(student.StudentSlidesUnavailable, match="Question 1"):
        student.student_slides_html(row)
    deck = lesson(True)
    deck["content_json"]["questions"][0]["answer"] = "Do not expose this private key.\n" * 50
    with pytest.raises(pptx.PptxUnavailable, match="(?i)slide 4") as failure:
        pptx.build_editable_pptx_bytes(deck, "teacher", pictures=False)
    assert "private key" not in str(failure.value)
    pptx.build_editable_pptx_bytes(deck, "student", pictures=False)


def test_projected_table_keeps_short_row_names_together_beside_wrapped_units(browser):
    from src.lms_agents.tools import slide_html_builder, slide_image_renderer

    row = lesson(True, picture=True)
    row["work_order"].update(grade_level="4", subject="Math")
    row["content_json"]["deck"]["teach"][0] = {
        "title": "Read One Court Row", "bullets": ["Find the court name.", "Read its length and width."],
        "visual": {"type": "data_table", "headers": ["Court", "Length in meters", "Width in meters"],
                   "rows": [["Willow", 8, 4], ["Cedar", 7, 5], ["Maple", 6, 3], ["Pine", 9, 2]]}}
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    try:
        page.route("**/*", lambda route: route.abort())
        docs = slide_html_builder.deck_documents(row["content_json"], row["work_order"])
        page.set_content(next(d["html"] for d in docs if d["kind"] == "teach"))
        slide_image_renderer.check_slide_fit(page, 2)
        labels = page.locator(".visual-table td:first-child")
        assert labels.all_text_contents() == ["Willow", "Cedar", "Maple", "Pine"]
        assert labels.evaluate_all("""cells => cells.every(cell => {
            const range = document.createRange();
            range.selectNodeContents(cell);
            return range.getClientRects().length === 1 && cell.scrollWidth <= cell.clientWidth;
        })""")
    finally:
        page.close()


def test_math_practice_row_is_projectable_above_the_work_space(browser):
    from src.lms_agents.tools import slide_html_builder

    row = lesson(True)
    row["work_order"].update(grade_level="4", subject="Math")
    row["content_json"]["questions"] = [{
        "question_number": 1, "question_text": "Use this row to label the four sides of the court.",
        "answer": "The lengths are 7 m and the widths are 5 m.",
        "visual": {"type": "data_table", "headers": ["Court", "Length in meters", "Width in meters"],
                   "rows": [["Cedar", 7, 5]]}}]
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    try:
        page.route("**/*", lambda route: route.abort())
        docs = slide_html_builder.deck_documents(row["content_json"], row["work_order"])
        page.set_content(next(d["html"] for d in docs if d["kind"] == "practice"))
        cell = page.locator(".math-question .visual-table td").first
        assert cell.inner_text() == "Cedar"
        assert cell.evaluate("c => parseFloat(getComputedStyle(c).fontSize)") >= 40
        table = page.locator(".math-question .visual-table").bounding_box()
        assert table["x"] + table["width"] <= 1920
        assert table["y"] + table["height"] <= page.locator(".math-work-title").first.bounding_box()["y"]
    finally:
        page.close()


@pytest.mark.parametrize("grade", ["1", "4", "7", "11"])
def test_picture_slides_retain_the_grade_theme_and_clear_the_projector_frame(browser, grade):
    from src.lms_agents.tools import slide_html_builder, slide_image_renderer, slide_layout

    row = lesson(True, picture=True)
    row["work_order"]["grade_level"] = grade
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    try:
        page.route("**/*", lambda route: route.abort())
        for teacher in (False, True):
            docs = slide_html_builder.deck_documents(row["content_json"], row["work_order"], teacher=teacher)
            for index, doc in enumerate(docs, 1):
                if doc["kind"] not in {"teach", "worked", "practice", "answer_key"}:
                    continue
                assert slide_html_builder.FIT_MARKER in doc["html"]
                page.set_content(doc["html"])
                slide_image_renderer.check_slide_fit(page, index)
                if doc["kind"] == "teach":
                    assert page.locator(".teach-title").bounding_box()["width"] > 1500
                    assert page.locator(".visual-table td").first.evaluate(
                        "cell => parseFloat(getComputedStyle(cell).fontSize)") >= 40
                if doc["kind"] == "practice" and index == 4:
                    assert (ANSWER in page.locator(".answerbox").inner_text()) is teacher
                    if not teacher:
                        assert page.locator(".answerbox").bounding_box()["height"] >= 300
        page.locator(".key-row").first.evaluate("el => el.style.transform = 'translateY(1100px)'")
        with pytest.raises(slide_layout.SlideTooFull, match="Slide 6"):
            slide_image_renderer.check_slide_fit(page, 6)
    finally:
        page.close()


def test_older_projector_preview_refreshes_without_rewriting_saved_content():
    from src.lms_agents.tools.slide_html_builder import FIT_MARKER, current_student_deck_preview
    row = lesson(True)
    old = '<div class="wrap"><div class="prompt full">Previous</div></div>'
    refreshed = current_student_deck_preview(row, old)
    assert FIT_MARKER in refreshed and ANSWER not in refreshed
    assert current_student_deck_preview(row, refreshed) == refreshed
    assert row == lesson(True)
