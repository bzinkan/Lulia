"""The two diagram tasks keep their full grids and the writing space belongs next to each one."""
from copy import deepcopy

import pymupdf
import pytest
from playwright.sync_api import sync_playwright

from src.lms_agents.crews.assignment_crew import render_python_view


def _content():
    questions = [
        "Trace the boundary of the rectangle starting at the marked corner. Follow all four arrows. "
        "Use the grid to write an addition equation for the perimeter. Include the unit in the answer.",
        "Follow the arrows again and point to one square in the middle of the rectangle. "
        "Explain how the opposite sides help you find the perimeter without counting any inside squares. "
        "Write a reason and give one detail that you can see on this grid to support it.",
    ]
    return dict(title="The Garden Fence", instructions="One grid edge represents one meter. Use the grid at each step.",
                questions=[dict(question_number=n, question_type="short_answer", question_text=text,
                                answer="Private answer", visual=dict(type="rectangle_grid", name="Garden", unit="m",
                                                                    columns=7, rows=5, boundary_arrows=True))
                           for n, text in enumerate(questions, 1)])


def _render(content, key=False, kind="warm_up"):
    return render_python_view(kind, content, {}, "illustrated", key, {"grade_level": "4", "subject": "Math"})


def test_short_illustrated_warm_up_has_two_full_grids_and_eight_ruled_lines_on_one_page():
    content = _content()
    content["questions"][0]["question_text"] = (
        "Garden record\nFern: Length in meters: 7. Width in meters: 5.\n"
        "Rose: Length in meters: 8. Width in meters: 4.\n\n" + content["questions"][0]["question_text"])
    saved = deepcopy(content)
    html = _render(content)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, viewport={"width": 720, "height": 1056})
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            page.set_content(html)
            page.evaluate("document.fonts.ready")
            stem = page.locator(".question-text").first.inner_text()
            assert "Garden record\nFern:" in stem and "\nRose:" in stem
            assert page.locator(".question-visual svg").count() == 2
            assert page.locator(".answer-lines-multi .line").count() == 8
            assert page.locator(".question").evaluate_all("""cards => cards.every(card => {
                const rect = s => card.querySelector(s).getBoundingClientRect();
                const picture = rect(".question-visual svg"), work = rect(".answer-lines-multi");
                const size = parseFloat(getComputedStyle(card.querySelector(".question-text")).fontSize);
                return picture.width === 292 && picture.height === 244 && size >= 17 &&
                       picture.right < work.left && work.right <= card.getBoundingClientRect().right &&
                       work.width >= 335 && work.height >= 136;
            })""")
            pdf = page.pdf(format="Letter", print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        assert len(doc) == 1
        text = " ".join(doc[0].get_text().split())
        assert all(" ".join(q["question_text"].split()) in text for q in content["questions"])
        assert "Private answer" not in text
        assert all(doc[0].rect.contains(pymupdf.Rect(box[:4])) for box in doc[0].get_text("blocks"))
    assert content == saved
    key = _render(content, key=True)
    assert key.count("Private answer") == 2 and 'class="grid-responses"' not in key
    assert 'class="grid-responses"' not in _render(content, kind="exit_ticket")


@pytest.mark.parametrize("layout", [dict(_font_size_min=18), dict(_extra_answer_space=True),
                                    dict(layout={"text_size": "large"}), dict(layout={"work_space": "large"})])
def test_teacher_room_and_large_print_keep_full_width(layout):
    html = _render({**_content(), **layout})
    assert 'class="grid-responses"' not in html and html.count('class="answer-line"') == 2


def test_comparisons_and_resized_diagrams_get_the_full_width():
    for option in [dict(compare="Yard", other_columns=7, other_rows=5), dict(size="large")]:
        content = _content()
        content["questions"][1]["visual"].update(option)
        assert 'class="grid-responses"' not in _render(content)
