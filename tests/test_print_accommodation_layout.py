"""Printed layout contracts for accommodation profiles."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import accommodation_engine
from src.lms_agents.tools.template_renderer import render_template


def _sheet(count):
    return {
        "title": "Addition practice",
        "instructions": "Add each pair of numbers and show your thinking.",
        "questions": [
            {
                "question_number": n,
                "question_text": f"Example {n}: Explain how you found the sum of the two numbers.",
                "answer": str(n + 7),
            }
            for n in range(1, count + 1)
        ],
    }


def test_format_only_profile_keeps_questions_and_sets_layout_without_a_model(monkeypatch):
    model_client = Mock()
    monkeypatch.setattr(accommodation_engine, "get_client", model_client)
    original = _sheet(2)

    adapted = accommodation_engine.apply_modifications(original, {
        "modifications": {"larger_font": True, "font_size_min": 18, "extra_answer_space": True},
    })

    assert adapted == {**original, "_font_size_min": 18, "_extra_answer_space": True}
    assert "_font_size_min" not in original
    model_client.assert_not_called()


def test_step_boxes_preserve_order_and_stay_out_of_keys(browser):
    sheet = _sheet(2)
    sheet["questions"][1]["question_text"] = "Compare.\n1. ☐ Find each sum.\n2. ☐ Explain."
    sheet["_checklist_format"] = True
    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.abort())
        page.emulate_media(media="print")
        page.set_content(render_template("worksheet", sheet))
        boxes = page.locator(".question-text .step-box")
        assert boxes.count() == 3
        assert boxes.first.bounding_box()["width"] >= 10
        assert boxes.nth(2).bounding_box()["y"] > boxes.nth(1).bounding_box()["y"]
        assert "☐" in sheet["questions"][1]["question_text"]
        page.set_content(render_template("worksheet", sheet, answer_key=True))
        assert not page.locator(".step-box").count()
    finally:
        page.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch(args=["--no-sandbox"])
        except sync_api.Error as exc:
            pytest.skip(f"Chromium not available: {exc}")
        try:
            yield chromium
        finally:
            chromium.close()


@pytest.mark.parametrize(("template", "count", "minimum_pages"), [
    ("worksheet", 2, 1), ("exit_ticket", 3, 1), ("quiz_test", 18, 2),
])
def test_accommodated_sheet_enlarges_text_and_existing_writing_space(browser, template, count, minimum_pages):
    original = _sheet(count)
    if template == "worksheet":
        original["passage"] = {"title": "The wetland", "text": "A class planted trees by the river."}
    adapted = {**original, "_font_size_min": 18, "_extra_answer_space": True}
    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.abort())
        page.emulate_media(media="print")
        page.set_content(render_template(template, original))
        writing_area = page.locator(".answer-line, .answer-lines-multi .line").first
        old_height = writing_area.evaluate("(el) => el.getBoundingClientRect().height")

        page.set_content(render_template(template, adapted))
        assert writing_area.evaluate("(el) => el.getBoundingClientRect().height") > old_height
        selectors = [".instructions", ".question-text"]
        if "passage" in original:
            selectors.append(".passage.reading p")
        for selector in selectors:
            sizes = page.locator(selector).evaluate_all("(els) => els.map(el => parseFloat(getComputedStyle(el).fontSize))")
            assert sizes and min(sizes) >= 24  # 18 pt equals 24 CSS px.
        assert page.locator(".question-text").count() == count
        printable = page.pdf(format="Letter", prefer_css_page_size=True)
        fitz = pytest.importorskip("fitz")
        with fitz.open(stream=printable, filetype="pdf") as document:
            assert document.page_count >= minimum_pages
            assert all(sheet.get_text().strip() for sheet in document)
            assert f"Example {count}:" in "".join(sheet.get_text() for sheet in document)
    finally:
        page.close()


def test_font_floor_does_not_reduce_a_larger_grade_band(browser, monkeypatch):
    from src.lms_agents.tools import sheet_looks

    monkeypatch.setattr(sheet_looks, "enabled", lambda: True)
    original = _sheet(1)
    page = browser.new_page()
    try:
        page.route("**/*", lambda route: route.abort())
        page.set_content(render_template("worksheet", original, meta={"grade": "1"}))
        stem = page.locator(".question-text").first
        original_size = stem.evaluate("(el) => getComputedStyle(el).fontSize")
        page.set_content(render_template("worksheet", {**original, "_font_size_min": 14}, meta={"grade": "1"}))
        assert stem.evaluate("(el) => getComputedStyle(el).fontSize") == original_size
    finally:
        page.close()


def test_work_order_accommodation_formats_the_sheet_and_preserves_its_graded_key(monkeypatch):
    from src.lms_agents.crews import assignment_crew

    original = _sheet(1)
    work_order = {
        "work_order_id": "base", "teacher_id": "teacher", "prepared": True, "output_template_id": "worksheet",
        "accommodation_versions": ["large"], "design_theme": "modern_clean",
    }
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": "eight", "points": 3}]}
    save = Mock(side_effect=["base-id", "adapted-id"])
    model_client = Mock()
    monkeypatch.setattr(assignment_crew, "_store_assignment", save)
    monkeypatch.setattr(accommodation_engine, "get_client", model_client)
    monkeypatch.setattr(accommodation_engine, "get_profile", lambda *_: {
        "name": "Large", "modifications": {"larger_font": True, "extra_answer_space": True},
    })

    result = assignment_crew.finalize_assignment(work_order, {}, original, rubric, {}, {})

    model_client.assert_not_called()
    version = result["accommodation_versions"][0]
    assert version["assignment_id"] == "adapted-id"
    stored_work_order, stored_content, stored_rubric, _, stored_render = save.call_args.args
    assert stored_work_order["output_template_id"] == "worksheet"
    assert stored_work_order["design_theme"] == "modern_clean"
    assert stored_content == {**original, "_font_size_min": 14, "_extra_answer_space": True}
    assert stored_rubric == rubric
    assert 'id="accommodation-layout"' in stored_render["student_html"]
    assert ">eight<" in stored_render["answer_key_html"] and ">eight<" not in stored_render["student_html"]


def test_work_order_grades_rewritten_questions_against_the_adapted_key(monkeypatch):
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.tools.answer_rules import grading_key

    original = _sheet(2)
    modified = {**original, "questions": [
        {**original["questions"][1], "question_number": 1},
    ]}
    work_order = {
        "work_order_id": "base", "teacher_id": "teacher", "prepared": True, "output_template_id": "worksheet",
        "accommodation_versions": ["reduced"],
    }
    original_rubric = {"answer_key": [{"question_number": 1, "correct_answer": "8", "points": 2}]}
    save = Mock(side_effect=["base-id", "adapted-id"])
    monkeypatch.setattr(assignment_crew, "_store_assignment", save)
    monkeypatch.setattr(accommodation_engine, "get_profile", lambda *_: {"name": "Reduced"})
    monkeypatch.setattr(accommodation_engine, "apply_modifications", lambda *_: modified)

    assignment_crew.finalize_assignment(work_order, {}, original, original_rubric, {}, {})

    _, stored_content, stored_rubric, _, stored_render = save.call_args.args
    actual_key = grading_key({"content_json": stored_content, "answer_key": stored_rubric})
    assert [item["correct_answer"] for item in actual_key] == ["9"]
    assert ">9<" in stored_render["answer_key_html"]


@pytest.mark.parametrize("model_questions", [
    [{"question_number": 1, "question_text": "Find the total in the story.", "answer": "8"}],
    None,
])
def test_mixed_accommodation_keeps_source_reading_context(monkeypatch, model_questions):
    import json
    from types import SimpleNamespace

    content = {**_sheet(1), "passage": {"title": "A field trip", "text": "Eight students planted trees."}}
    responses = iter([{"title": content["title"], "questions": model_questions},
                      {"supports_ok": True, "verified_numbers": [1]}])
    messages = SimpleNamespace(create=lambda **_: SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(next(responses)))],
    ))
    monkeypatch.setattr(accommodation_engine, "get_client", lambda **_: SimpleNamespace(messages=messages))
    monkeypatch.setattr(accommodation_engine, "llm_api_key", lambda: "stub")

    profile = {"modifications": {"simplify_language": True, "larger_font": True}}
    if model_questions is None:
        with pytest.raises(ValueError, match="could not be read"):
            accommodation_engine.apply_modifications(content, profile)
        return
    adapted = accommodation_engine.apply_modifications(content, profile)

    assert adapted["passage"] == content["passage"]
    assert adapted["questions"] == model_questions
    assert adapted["_font_size_min"] == 14
