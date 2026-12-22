"""Actual raster tests for the clickable instructional SVG diagram."""
import pytest

from src.lms_agents.tools import diagram_targets as targets, interactive_generator as games


def sample():
    return {
        "title": "Compare shapes",
        "questions": [
            {"question_number": 1, "question_text": "Find the circle.", "answer_id": "a"},
            {"question_number": 2, "question_text": "Find the square.", "answer_id": "b"},
        ],
        "diagram_svg": {
            "viewBox": "0 0 800 600", "background": "<rect x='0' y='0' width='800' height='600' fill='#fff'/>",
            "parts": [
                {"id": "a", "label": "Circle", "color": "#467B72", "shape": "<circle cx='225' cy='150' r='56'/>"},
                {"id": "b", "label": "Square", "color": "#924228",
                 "shape": "<rect x='450' y='100' height='120' width='120'/>"},
            ],
        },
    }


def test_existing_interactive_targets_render_without_model_request(monkeypatch):
    monkeypatch.setattr(games.educational_author, "activity", lambda *a, **k: pytest.fail("extra model request"))
    content = games._prepare_targets(sample())
    page = games._build_activity_html("hotspot_labeling", content, "fixture", "http://localhost")
    assert "Compare shapes" in page and "onKeyDown" in page and 'role="button"' in page
    assert targets.validate(content) == content


@pytest.mark.parametrize("shape", [
    "<circle cx='40' cy='10' r='43'/>", "<circle cx='80' cy='80' r='5'/>",
    "<rect x='190' y='120' height='180' width='70'/>", "<path d='M 0 0'/>",
    "<circle cx='900' cy='300' r='30'/>", "<text>part</text>",
])
def test_missing_clipped_small_or_overlapping_regions_block_activity(shape):
    draft = sample()
    draft["diagram_svg"]["parts"][1]["shape"] = shape
    with pytest.raises(ValueError):
        targets.validate(draft)


def test_bad_key_or_missing_question_never_silently_removed():
    draft = sample()
    draft["questions"][1]["answer_id"] = "missing"
    with pytest.raises(ValueError):
        targets.validate(draft)
    assert len(draft["questions"]) == 2


def test_missing_raster_replaced_by_checked_svg_for_the_same_requested_parts(monkeypatch):
    def author(prompt, *, diagram):
        assert diagram and "Square" in prompt
        return sample()

    monkeypatch.setattr(games.educational_author, "activity", author)
    src = {"title": "My lesson", "diagram_visual": {"subject": "shapes", "parts": ["Square", "Circle"]}}
    assert games._prepare_targets(src)["title"] == "My lesson"
    src["diagram_visual"]["parts"][1] = "Triangle"
    with pytest.raises(ValueError, match="requested part"):
        games._prepare_targets(src)


def test_interactive_submission_uses_the_selected_part_instead_of_a_claimed_verdict(monkeypatch):
    from unittest.mock import MagicMock
    db = MagicMock()
    db.cursor.return_value.fetchone.return_value = {
        "content_json": targets.validate(sample()), "interactive_template_id": "hotspot_labeling"}
    monkeypatch.setattr(games, "get_connection", lambda: db)
    for choices, expected in [({"1": "a", "2": "b"}, 2), ({"1": "b", "2": "b"}, 1),
                              ({"1": "correct", "2": "correct"}, 0), ({}, 0)]:
        score = games.submit_interactive_response("offline", "Fictional", choices)
        assert score["score"] == expected
        assert score["percentage"] == expected * 50


def test_click_targets_are_stable_across_focus_and_pointer_updates():
    content = games._prepare_targets(sample())
    page = games._build_activity_html("hotspot_labeling", content, "fixture", "http://localhost")
    assert "p.shape.replace" not in page
    assert "React.createElement(p.geometry.tag" in page
    assert "firstChoices.current" in page
    assert "responses: firstChoices.current" in page
    assert "correct on the first try" in page
