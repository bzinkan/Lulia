"""Create checks the actual questions against the sections of a selected video."""
import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner, browser_video_slides as slides


VIDEO = {"title": "A pond food web", "grade_level": "5", "create_video": True,
         "url": "https://www.youtube.com/watch?v=v0000000001"}
SOURCES = [
    {"id": "v1", "text": "Algae use sunlight to grow.", "section": "beginning", "seconds": 25},
    {"id": "v2", "text": "Snails eat algae.", "section": "middle", "seconds": 910},
    {"id": "v3", "text": "A fish eats the snails.", "section": "end", "seconds": 2440},
]
QUESTIONS = [
    {"question": "What gives algae energy?", "answer_quote": "sunlight", "source_ref": "v1"},
    {"question": "What do the snails eat?", "answer_quote": "algae", "source_ref": "v2"},
    {"question": "What eats the snails?", "answer_quote": "fish", "source_ref": "v3"},
]


def worksheet():
    content = {"title": VIDEO["title"], "questions": [
        {"question_number": i, "question_text": q["question"], "answer": q["answer_quote"],
         "difficulty": "easy", "source_ref": q["source_ref"]}
        for i, q in enumerate(QUESTIONS, 1)
    ]}
    key = {"answer_key": [
        {"question_number": i, "correct_answer": q["answer_quote"], "source_ref": q["source_ref"]}
        for i, q in enumerate(QUESTIONS, 1)
    ]}
    order = {"grade_level": "5", "subject": "Science", "output_template_id": "worksheet",
             "browser_material": {"video": VIDEO, "reference": {"sources": SOURCES}}}
    return content, key, order


def test_worksheet_uses_printed_order_and_checked_key_and_refuses_incomplete_storage(monkeypatch):
    content, key, order = worksheet()
    key["answer_key"].reverse()
    assert not crew._video_key_issue(content, key, SOURCES)
    key["answer_key"][0]["source_ref"] = "v2"
    assert crew._video_key_issue(content, key, SOURCES)
    # The best failed attempt still cannot be saved, even with a prior evidence check.
    monkeypatch.setattr(crew, "get_connection", Mock(side_effect=AssertionError("must fail before storage")))
    with pytest.raises(ValueError, match="Spread the questions"):
        crew._store_assignment(order, content, key, {"checks": {"video_evidence": {"pass": True}}}, {})
    pilot = [{"id": source["id"], "text": source["text"]} for source in SOURCES]
    assert not crew._video_key_issue(content, key, pilot)


def test_worksheet_checks_question_order_and_can_use_explicitly_selected_parts():
    content, key, _ = worksheet()
    content["questions"].reverse()
    assert crew._video_key_issue(content, key, SOURCES)
    content["questions"].reverse()
    content["questions"].pop(1)
    key["answer_key"].pop(1)
    assert not crew._video_key_issue(content, key, [SOURCES[0], SOURCES[2]])


def test_worksheet_checks_order_within_each_section_and_short_best_attempts(monkeypatch):
    content, key, order = worksheet()
    sources = [dict(SOURCES[0], id="earlier", seconds=5), *SOURCES]
    key["answer_key"][1]["source_ref"] = "earlier"
    assert "order" in crew._video_key_issue(content, key, [sources[0], sources[1], sources[3]])
    content, key, order = worksheet()
    order["question_count"] = 6
    monkeypatch.setattr(crew, "get_connection", Mock(side_effect=AssertionError("must fail before storage")))
    with pytest.raises(ValueError, match="requested number"):
        crew._store_assignment(order, content, key, {"checks": {"video_evidence": {"pass": True}}}, {}, generated=True)


def test_refine_cannot_move_the_last_question_to_the_beginning(monkeypatch):
    content, key, order = worksheet()
    source = {"assignment_id": "original", "teacher_id": "teacher", "content_json": content,
              "answer_key": key, "work_order": order, "output_template_id": "worksheet", "status": "complete"}
    before = deepcopy(source)
    changed = deepcopy(content)
    changed["questions"][2].update(question_text="What uses sunlight?", answer="Algae")
    checked = {"results": [{"question_number": 3, "correct": True, "source_ref": "v1"}]}
    writer = Mock(side_effect=[json.dumps(changed), json.dumps(checked)] * refiner.MAX_ATTEMPTS)
    monkeypatch.setattr(refiner, "_call_claude", writer)
    save = Mock()
    monkeypatch.setattr(crew, "_store_assignment", save)
    result = refiner.refine_assignment(source, "teacher", "Reword question 3", client=object())
    assert not result["applied"] and result["assignment_id"] == "original" and source == before
    assert "Spread the questions" in result["note"]
    assert crew.CREATE_VIDEO_COVERAGE in writer.call_args_list[0].args[3]
    save.assert_not_called()


def make_deck(monkeypatch, questions, video=VIDEO):
    draft = {"title": VIDEO["title"], "objective": "I can describe a pond food web.",
             "teaching_points": [{"heading": "The pond", "explanation_quote": SOURCES[0]["text"], "source_ref": "v1"}],
             "questions": questions}
    block = SimpleNamespace(type="tool_use", name="video_slides", input=draft)
    client = Mock()
    client.messages.create.return_value = SimpleNamespace(content=[block])
    monkeypatch.setattr(slides, "get_client", lambda **kwargs: client)
    monkeypatch.setattr(slides, "render_python_view", lambda *args: "html")
    content, key, _ = slides.make_video_slides(video, SOURCES, "", "Science")
    return content, key, client.messages.create.call_args.kwargs["system"]


def test_slides_cover_late_moments_and_honor_the_teachers_exact_count(monkeypatch):
    content, key, prompt = make_deck(monkeypatch, QUESTIONS, dict(VIDEO, question_count=3))
    assert "exactly 3 questions" in prompt and crew.CREATE_VIDEO_COVERAGE in prompt
    assert [entry["source_ref"] for entry in key["answer_key"]] == ["v1", "v2", "v3"]
    assert content["deck"]["practice_notes"]["3"] == "Pause at 40:40."
    with pytest.raises(slides.InvalidSlideEvidence, match="requested number"):
        make_deck(monkeypatch, QUESTIONS, dict(VIDEO, question_count=4))
    _, _, pilot_prompt = make_deck(monkeypatch, QUESTIONS[:2], dict(VIDEO, create_video=False, question_count=4))
    assert crew.CREATE_VIDEO_COVERAGE not in pilot_prompt


@pytest.mark.parametrize("questions", [
    QUESTIONS[:2],
    QUESTIONS[::-1],
    [*QUESTIONS[:2], {"question": "What uses sunlight?", "answer_quote": "Algae", "source_ref": "v1"}],
])
def test_slides_refuse_missing_or_out_of_order_sections(monkeypatch, questions):
    with pytest.raises(slides.InvalidSlideEvidence, match="available parts"):
        make_deck(monkeypatch, questions)


def test_quiz_brief_preserves_format_and_requires_complete_ordered_evidence(monkeypatch):
    content, key, order = worksheet()
    order["output_template_id"] = "quiz_test"
    brief = crew.video_comprehension_brief(order)
    assert brief["template_recommendation"]["primary"] == "quiz_test"
    assert "quiz" in brief["pedagogy_notes"]
    assert not crew._video_key_issue(content, key, SOURCES)
    key["answer_key"][-1]["source_ref"] = "v2"
    monkeypatch.setattr(crew, "get_connection", Mock(side_effect=AssertionError("must fail before storage")))
    with pytest.raises(ValueError, match="Spread the questions"):
        crew._store_assignment(order, content, key, {"checks": {"video_evidence": {"pass": True}}}, {}, generated=True)
