"""Full colour for a colour printer, chosen per class on Next Week or per sheet on Create (Phase 86)."""
import uuid

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import sheet_looks as looks
from src.lms_agents.tools import create_orchestrator as orch

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import _content, _rubric
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase1 import _content, _rubric

WO4 = {"grade_level": "4", "subject": "Mathematics", "topic": "comparing fractions"}


def _render(theme, template="worksheet"):
    content = _content()
    return crew.render_python_view(template, content, _rubric(content), theme, False, work_order=WO4)


def test_full_colour_is_the_grade_look_with_colour_drawings():
    standard, colour = _render("retro_earth"), _render("full_colour")
    assert 'id="full-colour"' in colour and 'id="full-colour"' not in standard
    assert "look-workbook" in colour                        # the grade 4 page, not the classic sheet
    assert ".library-diagram .diagram-colour { display: inline !important; }" in colour
    assert 'id="ink-saver"' not in colour


def test_the_print_look_stylesheet_goes_on_once_and_decks_never_wear_it():
    once = looks.apply_full_colour("<html><head></head><body>x</body></html>")
    assert looks.apply_full_colour(once) == once and once.count('id="full-colour"') == 1
    assert 'id="full-colour"' in looks.apply_print_look("<p>no head</p>", "full_colour")
    assert looks.apply_print_look("<p>x</p>", "retro_earth") == "<p>x</p>"
    assert looks.base_theme("full_colour") == "retro_earth"
    assert looks.look_label("full_colour") == "Full colour"


def test_a_teacher_can_ask_for_colour_in_their_own_words():
    for text in ("full colour version please", "I have a color printer", "can you print it in colour"):
        assert orch.look_from_text(text) == "full_colour", text
    assert orch.look_from_text("back to colour") == "retro_earth"
    assert orch.look_from_text("black and white") == "ink_saver"


def test_a_planned_sheet_takes_the_weeks_print_look_and_never_the_classic_theme():
    from src.lms_agents.crews import planning_crew
    day = {"day": "mon", "date": "2026-11-30", "topic": "Ratios", "work_orders": [{"output_template_id": "worksheet"}]}
    plain = planning_crew._build_plan_work_orders(str(uuid.uuid4()), {"daily_plans": [day]}, str(uuid.uuid4()),
                                                  str(uuid.uuid4()), "Mathematics", "6")
    assert plain[0]["work_order"]["design_theme"] == "retro_earth"      # was modern_clean: no grade look
    coloured = planning_crew._build_plan_work_orders(
        str(uuid.uuid4()), {"daily_plans": [day], "day_shape": {"print_look": "full_colour"}}, str(uuid.uuid4()),
        str(uuid.uuid4()), "Mathematics", "6")
    assert coloured[0]["work_order"]["design_theme"] == "full_colour"


def test_the_class_keeps_its_printing_and_the_week_uses_it(monkeypatch):
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("full-colour")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    saved = client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "print_look": "full_colour"})
    assert saved.status_code == 200 and saved.json()["print_look"] == "full_colour"
    assert client.put("/api/v1/next-week/class-settings",
                      json={"class_id": class_id, "print_look": "neon"}).status_code == 422
    seen = {}
    monkeypatch.setattr(next_week, "run_planner", lambda **kwargs: seen.update(kwargs) or {"daily_plans": []})
    made = client.post("/api/v1/next-week/preview", json={
        "class_id": class_id, "week_start": "2026-11-30", "days": 3, "note": "Ratios"})
    assert made.status_code == 200, made.text
    assert seen["print_look"] == "full_colour" and seen["design_theme"] == "retro_earth"
