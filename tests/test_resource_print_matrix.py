"""Print real HTML through Chromium for each grade band and family. No model calls."""

from contextlib import contextmanager
import re
from unicodedata import normalize

import pymupdf
import pytest
from playwright.sync_api import sync_playwright

from src.lms_agents.config.teaching_cases import CASES
from src.lms_agents.crews.assignment_crew import render_python_view
from src.lms_agents.tools.assignment_pdf import BROKEN_IMAGE

_GRADES = {"k2": "K", "g35": "4", "g68": "7", "g912": "11"}
_SUBJECTS = {
    "math": "Mathematics", "ela": "Language arts", "science": "Science",
    "social": "Social studies", "computing": "Computer science", "languages": "Spanish",
    "music": "Music", "arts": "Visual arts", "drama": "Drama", "pe": "Physical education",
    "health": "Health", "business": "Business and careers",
}


def _words(value):
    return re.sub(r"[\W_]+", "", normalize("NFKD", value).lower())


@pytest.fixture(scope="module")
def paper():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(viewport={"width": 816, "height": 1056}, offline=True)
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            yield page
        finally:
            browser.close()


@contextmanager
def _print(paper, html):
    paper.set_content(html)
    paper.evaluate("document.fonts.ready")
    assert not paper.locator(".question-visual img").evaluate_all(BROKEN_IMAGE)
    assert not paper.locator(".page,.question-text,.q-text,.terms,article").evaluate_all(
        "nodes => nodes.some(el => el.clientWidth && el.scrollWidth > el.clientWidth + 2)")
    raw = paper.pdf(format="Letter", print_background=True, prefer_css_page_size=True)
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        for page in pdf:
            assert all(page.rect.contains(pymupdf.Rect(b[:4])) for b in page.get_text("blocks"))
        yield pdf


@pytest.mark.parametrize("family,band", sorted(CASES))
def test_color_ink_and_teacher_prints(paper, family, band):
    case = CASES[family, band]
    order = dict(grade_level=_GRADES[band], subject=_SUBJECTS[family], output_template_id="worksheet")
    content = dict(title=case.topics[0].capitalize(), instructions="Draft for teacher review",
                   questions=[dict(question_number=1, question_text=case.task, type="short_answer",
                                   points=1, answer=case.criteria)])
    key = dict(answer_key=[dict(question_number=1, correct_answer=case.criteria, points=1)], total_points=1)
    for theme, teacher in [("retro_earth", False), ("ink_saver", False), ("retro_earth", True)]:
        html = render_python_view("worksheet", content, key, theme, teacher, order)
        with _print(paper, html) as pdf:
            assert len(pdf) == 1
            text = _words(pdf[0].get_text())
            assert _words(case.task) in text
            assert (_words(case.criteria) in text) == teacher
            if family == "math" and band == "k2":
                assert paper.locator(".lk-title h1").evaluate(
                    "el => el.offsetHeight < parseFloat(getComputedStyle(el).lineHeight) * 1.5")
                if not teacher:
                    assert paper.locator(".lk-name i").first.bounding_box()["width"] > 100
            if theme == "ink_saver":
                # Sample the actual raster. All three RGB channels must agree on a monochrome sheet.
                pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(.45, .45), colorspace=pymupdf.csRGB)
                data = pix.samples
                assert data[::3] == data[1::3] == data[2::3]


@pytest.mark.parametrize("family,band", sorted(CASES))
def test_large_print_unit_keeps_space_and_criteria_on_the_right_copy(paper, family, band):
    from src.lms_agents.tools.worksheet_layout import apply_answer_space

    case = CASES[family, band]
    order = dict(grade_level=_GRADES[band], subject=_SUBJECTS[family], output_template_id="worksheet",
                 worksheet_columns="single", worksheet_print_size="extra_large", answer_space="box")
    question = dict(question_number=1, question_text=case.task, question_type="short_answer",
                    points=1, answer=case.criteria)
    sheet = apply_answer_space(order, dict(title=case.topics[0].capitalize(),
                                           instructions="Draft for teacher review", questions=[question]))
    key = dict(answer_key=[dict(question_number=1, correct_answer=case.criteria, points=1)], total_points=1)
    for teacher in (False, True):
        html = render_python_view("worksheet", sheet, key, "retro_earth", teacher, order)
        with _print(paper, html) as pdf:
            assert len(pdf) == 1
            text = _words(pdf[0].get_text())
            assert _words(case.task) in text
            assert (_words(case.criteria) in text) == teacher
            space = paper.locator('[data-extra-space="box"]')
            if teacher:
                assert not space.count()
            else:
                bounds = space.bounding_box()
                assert bounds and bounds["width"] > 100 and bounds["height"] > 40


@pytest.mark.parametrize("grade,per_page", [("K", 4), ("5", 6), ("8", 6), ("11", 6)])
def test_cut_apart_cards_retain_the_examples(paper, grade, per_page):
    items = [dict(question_number=i, question_text=f"Word {i}", answer=f"Meaning {i}",
                  explanation=f"Example sentence {i}.") for i in range(1, 9)]
    html = render_python_view("vocab_cards", dict(title="Words in use", questions=items),
                              {}, "ink_saver", False, dict(subject="ELA", grade_level=grade))
    with _print(paper, html) as pdf:
        assert len(pdf) == 2
        for n in range(1, 9):
            text = pdf[(n - 1) // per_page].get_text()
            assert "Answer Key" not in text
            assert all(f"{part} {n}" in text for part in ("Word", "Meaning", "Example sentence"))
