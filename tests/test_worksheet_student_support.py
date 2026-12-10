import json

import pytest

from src.lms_agents.tools import template_renderer


@pytest.mark.parametrize("mode", ["questions_only", "tutorial", "reading"])
def test_fraction_practice_respects_the_selected_intro(mode):
    content = {
        "title": "Adding fractions",
        "questions": [{"question_number": 1, "question_text": "Find 1/2 + 1/3.", "answer": "5/6"}],
        "student_support": mode,
        "student_intro": "Use the same denominator.",
    }
    for key in (False, True):
        html = template_renderer.render_template("worksheet", content, answer_key=key)
        assert html.count("Use the same denominator.") == int(mode != "questions_only")
        assert 'class="fraction-example"' not in html
        assert 'aria-label="1 over 2"' in html


@pytest.mark.parametrize("template", ["worksheet", "task_cards", "homework_packet", "warm_up", "exit_ticket", "quiz_test"])
def test_explicit_reading_prints_once_above_the_questions_with_sources(template):
    content = {
        "title": "Reading evidence",
        "instructions": "Read the document and answer the question.",
        "questions": [{"question_number": 1, "question_text": "Which character speaks first?", "answer": "Maya"}],
        "student_support": "reading",
        "student_intro": "Writers use dialogue to show character.",
        "passage": {"title": "First words", "text": "Maya said hello."},
    }
    html = template_renderer.render_template(template, content)
    assert html.count("Writers use dialogue to show character.") == 1
    assert html.index(content["student_intro"]) < html.index("Which character speaks first?")
    assert "Maya said hello." in html


def test_writer_filters_only_optional_support_and_keeps_task_inputs():
    from src.lms_agents.tools import student_support

    order = {"student_support": "questions_only"}
    content = {"passage": {"text": "Source for the evidence question."}, "word_bank": ["water"],
               "scaffolds": {"worked_example": {"steps": ["Do this"]}, "cer_frame": {"question": "Explain."}},
               "student_intro": "Unrequested tutorial"}
    student_support.apply(content, order)
    assert "student_intro" not in content
    assert content["passage"]["text"] == "Source for the evidence question."
    assert content["word_bank"] == ["water"]
    assert content["scaffolds"] == {"cer_frame": {"question": "Explain."}}
    assert content["student_support"] == "questions_only"


def test_new_reading_and_tutorial_require_real_worksheet_text():
    from src.lms_agents.tools import student_support

    for mode in ("tutorial", "reading"):
        order = {"student_support": mode}
        with pytest.raises(ValueError, match="intro"):
            student_support.apply({"student_intro": "  "}, order)
        student_support.apply({}, {**order, "delivery": "student_slides"})


@pytest.mark.parametrize(("mode", "expected_phrase"), [
    ("questions_only", "Write only the tasks"),
    ("tutorial", "one short worked example"),
    ("reading", "background reading"),
])
def test_content_agent_honors_practice_choice_through_qa_input(monkeypatch, mode, expected_phrase):
    from src.lms_agents.crews import assignment_crew as crew

    question = {"question_number": 1, "question_text": "What changed when the stream rose?", "answer": "The bank eroded."}
    model_content = {"title": "Erosion", "questions": [question], "student_intro": "Water carries away soil.",
                     "scaffolds": {"worked_example": {"problem": "Another example"}}}

    def generate(client, model, system, user, **kwargs):
        assert expected_phrase in user
        return json.dumps(model_content)

    monkeypatch.setattr(crew, "_call_claude", generate)
    order = {"student_support": mode, "subject": "Science", "grade_level": "5", "question_count": 1,
             "output_template_id": "worksheet"}
    content = crew.run_content_agent(None, order, {"standards": []})
    page = crew.printed_view(content, {}, "worksheet")
    assert ("student_intro" in page) == (mode != "questions_only")
    assert page["questions"][0]["question_text"] == question["question_text"]
    assert "boxes_on_the_page" not in page


def test_retry_only_the_missing_or_oversize_intro_without_rewriting_questions(monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew

    calls = []
    question = {"question_number": 1, "question_text": "How does erosion change a riverbank?", "answer": "Soil moves."}
    def write(client, model, system, user, **kwargs):
        calls.append(user)
        if len(calls) == 1:
            return json.dumps({"questions": [question], "student_intro": "Too much. " * 160})
        assert question["question_text"] in user
        assert question["answer"] not in user
        return json.dumps({"student_intro": "Moving water carries loose soil downstream."})

    monkeypatch.setattr(crew, "_call_claude", write)
    output = crew.run_content_agent(None, {"student_support": "reading", "subject": "Science", "grade_level": "5",
                                          "question_count": 1}, {"standards": []})
    assert len(calls) == 2
    assert output["student_intro"] == "Moving water carries loose soil downstream."
    assert output["questions"] == [question]


def test_questions_only_keeps_an_organizer_task_and_omits_an_extra_strategy():
    from src.lms_agents.tools import student_support

    for steps, kept in [(["Choose a denominator.", "Add the numerators."], False),
                        (["What changes?", "Where does it move?"], True)]:
        content = {"scaffolds": {"graphic_organizer": {"steps": steps}}}
        student_support.apply(content, {"student_support": "questions_only"})
        assert ("graphic_organizer" in content["scaffolds"]) == kept


def test_accessibility_edits_keep_teacher_support_choice_and_relevant_language_help(monkeypatch):
    from types import SimpleNamespace
    from src.lms_agents.tools import accommodation_engine

    questions = [{"question_number": 1, "question_text": "Where does the water go?", "answer": "Downstream."}]
    original = {"student_support": "questions_only", "questions": questions, "passage": {"text": "A river flowed."}}
    response = {"student_support": "tutorial", "student_intro": "A new lesson.", "questions": questions,
                "vocabulary_glossary": [{"term": "river", "definition": "moving water"}],
                "scaffolds": {"worked_example": {"problem": "Extra example"}}}
    messages = SimpleNamespace(create=lambda **_: SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(response))]))
    monkeypatch.setattr(accommodation_engine, "get_client", lambda **_: SimpleNamespace(messages=messages))
    monkeypatch.setattr(accommodation_engine, "llm_api_key", lambda: "stub")
    adapted = accommodation_engine.apply_modifications(original, {"modifications": {"vocabulary_glossary": True}})
    assert adapted["student_support"] == "questions_only"
    assert "student_intro" not in adapted
    assert not adapted["scaffolds"]
    assert adapted["passage"] == original["passage"]
    assert adapted["vocabulary_glossary"] == response["vocabulary_glossary"]


def test_directions_on_a_questions_only_reading_sheet_are_not_a_source():
    content = {"student_support": "questions_only", "title": "Vocabulary",
               "instructions": "Answer each question.", "questions": []}
    html = template_renderer.render_template("reading_comprehension", content)
    assert '<div class="instructions">Answer each question.</div>' in html
    assert 'data-source-layout="2"' not in html
