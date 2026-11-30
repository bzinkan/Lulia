from src.lms_agents.tools import template_renderer as templates


def _worksheet():
    return {
        "title": "Adding Fractions with Unlike Denominators",
        "instructions": "Add each pair of fractions. Simplify your answers.",
        "questions": [
            {"question_number": 1, "question_text": "Find 1/2 + 1/3.", "answer": "5/6"},
            {"question_number": 2, "question_text": "Find 1/3 + 1/4.", "answer": "7/12"},
        ],
    }


def test_fraction_worksheet_has_stacked_fractions_example_and_work_space():
    html = templates.render_template("worksheet", _worksheet(), meta={"grade": "6", "subject": "Math"})
    assert 'aria-label="1 over 2"' in html
    assert '>Worked example<' in html
    assert 'name="lulia-worksheet-layout" content="fractions-v1"' in html
    assert html.count('class="fraction-work"') == 2
    assert html.index('class="fraction-example"') < html.index('class="fraction-work"')
    assert 'aria-label="5 over 6"' not in html


def test_fraction_key_stacks_answers_and_keeps_workspace_off_the_key():
    html = templates.render_template("worksheet", _worksheet(), answer_key=True)
    assert 'aria-label="5 over 6"' in html
    assert 'class="fraction-work"' not in html


def test_fraction_formatter_preserves_dates_and_escapes_text():
    from src.lms_agents.tools.fraction_worksheet import fraction_text

    html = fraction_text("Due 12/1/2026. Is -1/3 < 1 1/4?")
    assert "12/1/2026" in html and "&lt;" in html
    assert 'aria-label="minus 1 over 3"' in html
    assert '1 <span class="math-fraction" role="math" aria-label="1 over 4"' in html
    assert 'aria-label="1 over 4"' in html


def test_existing_visuals_preclude_a_paid_illustration():
    from src.lms_agents.tools.slide_artwork import worksheet_image_request

    content = _worksheet()
    content["instructional_image"] = {"question_number": 1, "description": "A pie on a counter"}
    assert worksheet_image_request(content) is None

    content = {
        "title": "Looking for signs of erosion",
        "questions": [{"question_number": 1, "question_text": "A stream cuts a narrow path through soil. Describe what changed."}],
        "instructional_image": {"question_number": 1, "description": "A shallow stream cutting a path through soil"},
    }
    assert worksheet_image_request(content) == content["instructional_image"]
    content["questions"][0]["visual"] = {"type": "labeled_diagram"}
    assert worksheet_image_request(content) is None


def test_refresh_uses_stored_content_and_preserves_the_print_look(monkeypatch):
    from src.lms_agents.tools import assignment_refiner
    from src.lms_agents.tools.fraction_worksheet import LAYOUT_MARKER, REFRESH_LOOK, can_refresh

    stored = {}

    def save(order, content, rubric, qa, views, **kwargs):
        stored.update(order=order, content=content, rubric=rubric, views=views, **kwargs)
        return "updated"

    monkeypatch.setattr(assignment_refiner.crew, "_store_assignment", save)
    source = {
        "assignment_id": "older-material", "status": "complete", "output_template_id": "worksheet",
        "design_theme": "ink_saver", "version": 2, "content_json": _worksheet(),
        "file_paths": {"student_html": "<p>Earlier printable page</p>"},
        "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "5/6"}]},
        "key_corrections": {"1": "11/13"},
        "assigned_date": "2026-12-01",
    }
    result = assignment_refiner.change_look(source, "teacher", REFRESH_LOOK)
    assert result["applied"] and result["version"] == 3 and result["assignment_id"] == "updated"
    assert stored["order"]["design_theme"] == "ink_saver"
    assert stored["content"] == source["content_json"] and stored["rubric"] == source["answer_key"]
    assert stored["key_corrections"] == source["key_corrections"]
    assert stored["order"]["_assigned_date"] == "2026-12-01"
    assert 'aria-label="11 over 13"' in stored["views"]["answer_key_html"]
    assert 'aria-label="5 over 6"' not in stored["views"]["answer_key_html"]
    assert LAYOUT_MARKER in stored["views"]["student_html"]
    assert not can_refresh({**source, "file_paths": stored["views"]})
