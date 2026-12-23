"""Writer and graphic roles exercise the actual authoring adapters without credentials."""
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import model_roles as roles


def test_educational_routes_ignore_legacy_main_pin(monkeypatch):
    for role in ("writer", "planning", "repair", "refine", "rubric", "pedagogy", "visual_planning",
                 "curriculum", "interactive", "qa", "education", "advanced"):
        monkeypatch.delenv(f"OPENAI_{role.upper()}_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_MAIN_MODEL", "gpt-6.1-terra")
    for task in ("writer", "repair", "refine", "rubric", "pedagogy", "interactive"):
        assert roles.model_for(task) == "gpt-6.2-astra", task
    for task in ("planning", "curriculum", "visual_planning"):
        assert roles.model_for(task) == "gpt-6.3-astra", task
    assert roles.model_for("qa") == "gpt-6.2-sol"
    assert roles.model_for("intent") == "gpt-6-luna"
    assert roles.model_for("ocr") == "gpt-6.1-terra"
    assert roles.IMAGE == "gpt-image-2.6-sunburst"
    for task in ("planning", "interactive", "curriculum", "visual_planning"):
        monkeypatch.setenv("OPENAI_" + task.upper() + "_MODEL", "gpt-6.2-sol-2026-12-01")
        with pytest.raises(ValueError, match="QA"):
            roles.model_for(task)


def test_planner_is_independent_of_writer_and_rejects_checker_aliases(monkeypatch):
    for role in ("PLANNING", "CURRICULUM", "ADVANCED", "QA", "VISUAL_PLANNING"):
        monkeypatch.delenv(f"OPENAI_{role}_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_WRITER_MODEL", roles.ROUTINE)
    monkeypatch.setenv("OPENAI_PLANNING_MODEL", " ")
    assert roles.model_for("planning") == roles.model_for("curriculum") == roles.ADVANCED
    monkeypatch.setenv("OPENAI_PLANNING_MODEL", roles.EDUCATION)
    assert roles.model_for("planning") == roles.model_for("curriculum") == roles.EDUCATION
    assert roles.model_for("writer") == roles.ROUTINE
    assert roles.model_for("visual_planning") == roles.ADVANCED
    monkeypatch.setenv("OPENAI_PLANNING_MODEL", roles.ADVANCED)
    monkeypatch.setenv("OPENAI_QA_MODEL", roles.ADVANCED + "-2026-12-01")
    for role in ("planning", "curriculum"):
        with pytest.raises(ValueError, match="QA"):
            roles.model_for(role)


def test_actual_adapters_select_distinct_writers_and_reviewers():
    from src.lms_agents.crews import assignment_crew, planning_crew
    from src.lms_agents.tools import (accommodation_engine, assignment_refiner, science_drawings,
                                      curriculum_generator, deck_generator, pedagogy_director, question_generator)

    assert planning_crew.SONNET == curriculum_generator.SONNET == "gpt-6.3-astra"
    assert {assignment_crew.SONNET, accommodation_engine.ADAPTATION_MODEL,
            assignment_refiner.REFINE_MODEL, assignment_refiner.ESCALATION_MODEL,
            deck_generator.DECK_MODEL, pedagogy_director.SONNET, question_generator.QUESTION_MODEL} == {"gpt-6.2-astra"}
    assert assignment_crew.QA_MODEL == assignment_refiner.KEY_CHECK_MODEL == "gpt-6.2-sol"
    assert science_drawings._models() == ("gpt-6.3-astra", "gpt-6.2-sol")


def test_presentation_forms_and_interactive_use_shared_writer(monkeypatch):
    from src.lms_agents.tools import claude_client, gemini_slides, google_forms, structured_common
    calls = []
    def create(**kwargs):
        calls.append(kwargs["model"])
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(
            type="text", text='{"approved":true}' if kwargs["model"] == roles.COMPLEX else '{"title":"A closing } brace", "questions":[]}')])
    monkeypatch.setattr(claude_client, "get_client", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.delenv("GOOGLE_GEMINI_API_KEY", raising=False)
    for generate in (gemini_slides.generate_json_with_fallback, google_forms.generate_json_with_fallback,
                     structured_common.call_gemini_json):
        assert generate("Offline fixture")["title"] == "A closing } brace"
    assert calls == [roles.EDUCATION] * 3 + [roles.COMPLEX]


def test_interactive_writer_rejects_truncated_response(monkeypatch):
    from src.lms_agents.tools import claude_client, structured_common
    response = SimpleNamespace(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text='{"ok":true}')])
    mock = SimpleNamespace(messages=SimpleNamespace(create=lambda **k: response))
    monkeypatch.setattr(claude_client, "get_client", lambda **k: mock)
    with pytest.raises(ValueError, match="incomplete"):
        structured_common.call_gemini_json("test")


@pytest.mark.parametrize("verdict", ['{"approved":false}', '{"approved":"true"}', 'No, not {"approved":true}',
                                    '{"approved":false,"approved":true}', ''])
def test_google_rejection_blocks_even_the_fallback(monkeypatch, verdict):
    from src.lms_agents.tools import claude_client, gemini_slides, google_forms
    calls = []

    def create(**kwargs):
        calls.append(kwargs["model"])
        draft = '[{"title":"Shapes", "bullets":["Find the square"], "speaker_notes":"Ask students to compare."}]'
        if "Google Form" in kwargs["messages"][0]["content"]:
            draft = '[{"question_text":"Sum of 1 and 1?", "type":"short_answer", "correct_answer":"2", "points":1}]'
        body = verdict if kwargs["model"] == roles.COMPLEX else draft
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=body)])

    monkeypatch.setattr(claude_client, "get_client", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=create)))
    assert not gemini_slides.generate_slide_content({"title":"Shapes"}, [], slide_count=1)
    assert not google_forms.generate_form_questions("Sums", [], question_count=1)
    assert calls == [roles.EDUCATION, roles.COMPLEX] * 2


def test_hotspot_diagram_and_standard_activity_authoring(monkeypatch):
    from src.lms_agents.tools import claude_client, gemini_interactive_generator as gen
    calls = []

    def create(**kwargs):
        calls.append(kwargs["model"])
        body = '{"approved":true}' if kwargs["model"] == roles.COMPLEX else '{"title":"Leaves"}'
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=body)])

    monkeypatch.setattr(claude_client, "get_client", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=create)))
    for kind in ["hotspot_labeling", "flashcards"]:
        assert gen._generate_content_json("Leaves", kind, "5", "Science", 1)["title"] == "Leaves"
    assert calls == [roles.ADVANCED, roles.COMPLEX, roles.EDUCATION, roles.COMPLEX]


def test_assistant_uses_checked_diagram_engine(monkeypatch):
    from src.lms_agents.tools import gemini_interactive_generator as gen
    monkeypatch.setattr(gen, "generate_interactive_assignment", lambda **kwargs: kwargs)
    result = gen.generate_interactive_artifact("Cells", "hotspot_labeling", "6", "Science", "t", "c")
    assert result["topic"] == "Cells" and result["teacher_id"] == "t"


def test_slide_drafts_require_saved_text_and_speaker_notes(monkeypatch):
    from googleapiclient import discovery
    from src.lms_agents.tools import gemini_slides, google_auth
    from unittest.mock import MagicMock

    service = MagicMock()
    monkeypatch.setattr(google_auth, "get_credentials", lambda teacher: "mock")
    monkeypatch.setattr(discovery, "build", lambda *args, **kwargs: service)
    pages = service.presentations.return_value
    pages.create.return_value.execute.return_value = {"presentationId": "fixture", "slides": []}

    def shape(identifier, kind, value):
        return {"objectId":identifier, "shape": {"placeholder": {"type":kind}, "text": {
            "textElements": [{"textRun": {"content": value + "\n"}}]}}}

    def deck(notes):
        return {"slides": [{"pageElements": [shape("t", "TITLE", "Ratios"), shape("b", "BODY", "• Compare")],
                            "slideProperties": {"notesPage": {
                                "notesProperties": {"speakerNotesObjectId": "n"},
                                "pageElements": [shape("n", "BODY", notes)]}}}]}

    pages.get.return_value.execute.side_effect = [deck(""), deck("Ask why."), deck(""), deck("")]
    slides = [{"title": "Ratios", "bullets": ["Compare"], "speaker_notes": "Ask why."}]
    result = gemini_slides.create_google_slides("teacher", slides, "Ratios")
    assert result["presentation_id"] == "fixture"
    assert {"insertText": {"objectId": "n", "text": "Ask why."}} in pages.batchUpdate.call_args.kwargs["body"]["requests"]
    with pytest.raises(ValueError, match="Slide 1"):
        gemini_slides.create_google_slides("teacher", slides, "Ratios")
    with pytest.raises(ValueError, match="slide titles"):
        gemini_slides.create_google_slides("teacher", [], "Missing")
    assert pages.create.call_count == 2
