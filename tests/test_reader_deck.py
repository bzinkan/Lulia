"""Reader teaching decks must keep vetted citations through repairs and edits."""
import json

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import deck_check, deck_generator as decks, deck_patch, topic_deck
from src.lms_agents.tools.google_integration_sync import transaction
from tests.test_reader_sources import lab

SOURCE = {"kind": "pdf", "action": "slide_deck", "title": "Pond life", "blocks": [
    {"id": 2, "text": "Algae use sunlight to grow. Snails eat algae."},
    {"id": 5, "text": "Fish in the pond eat snails."},
]}
ORDER = {"topic": "Pond life", "subject": "Science", "grade_level": "5",
         "output_template_id": "slide_deck", "reader_source": SOURCE, "deck_from": "topic"}
TEACH = {"title": "Pond plants", "bullets": ["Algae use sunlight.", "Snails eat algae."],
         "notes": "Discuss the role of light.", "source_ref": "Page 2"}
QUESTION = {"question_text": "What do snails eat?", "answer": "Algae", "source_ref": "Page 2"}
REPLACEMENT = {"from": 1, "question_text": "Which animal eats snails?", "answer": "Fish", "source_ref": "Page 5"}


def deck(n=1):
    raw = {"title": "Pond life", "teach": [TEACH], "questions": [QUESTION] * n}
    counts = {"teach": 1, "questions": n, "goal": False, "worked": False, "closing": False}
    content, errors = topic_deck.build_content(raw, ORDER, counts)
    assert not errors
    return content


def test_teacher_edit_and_automatic_repair_use_only_the_selected_pages(monkeypatch, caplog):
    old = deck(7)
    patch = {"questions": [REPLACEMENT], "teach": [
        {"from": 1, "title": "Life in the pond", "bullets": ["Fish live in ponds.", "Fish eat snails."],
         "notes": "Explain the food chain.", "source_ref": "Page 5"}]}
    prompts = []
    caplog.set_level("INFO", logger=deck_check.__name__)

    def judge(system, user, *args, **kwargs):
        prompts.append(user)
        if len(prompts) == 1:
            return {"problems": [{"slide": 2, "kind": "false_statement",
                                   "what": "Private source excerpt", "right": "Discuss the fish."}]}
        return {"problems": [], "verified_reader_sources": {str(n): "Page 5" if n <= 3 else "Page 2"
                                                            for n in range(2, 10)}}

    def repair(client, model, system, user, **kwargs):
        prompts.append(user)
        return json.dumps(patch)

    monkeypatch.setattr(deck_check, "_ask", judge)
    monkeypatch.setattr(crew, "_call_claude", repair)
    fixed, report = deck_check.checked(ORDER, old, deck_patch.rewriter(ORDER, {}, own_questions=True, client=object()))
    assert report["checked"] and not report["check_these"]
    assert fixed["deck"]["teach"][0]["notes"].endswith("[Page 5]")
    assert fixed["deck"]["practice_notes"]["1"].endswith("[Page 5]")
    assert fixed["deck"]["practice_notes"]["7"] == "[Page 2]"
    assert old["deck"]["practice_notes"]["1"] == "[Page 2]"
    assert len(prompts) == 3 and all("Fish in the pond eat snails." in p for p in prompts)
    assert "Private source excerpt" not in caplog.text


@pytest.mark.parametrize("ref", [None, "Page 3", ["Page 5"]])
def test_invalid_repair_never_drops_or_invents_references(monkeypatch, ref):
    patch = {"questions": [{**REPLACEMENT, "source_ref": ref}]}
    monkeypatch.setattr(crew, "_call_claude", lambda *a, **kw: json.dumps(patch))
    rewrite = deck_patch.rewriter(ORDER, {}, own_questions=True, client=object())
    assert rewrite(deck(), [{"path": ("question", 1), "what": "Fix the answer."}]) is None


@pytest.mark.parametrize("response", [
    {}, {"problems": []}, {"problems": [], "verified_reader_sources": {"2": "Page 2", "3": "Page 5"}},
])
def test_missing_or_mismatched_review_cannot_be_published(response, monkeypatch):
    monkeypatch.setattr(deck_check, "_ask", lambda *a, **kw: response)
    with pytest.raises(decks.DeckFailed):
        deck_check.checked(ORDER, deck(), None)


def test_confirmation_sees_selected_source_and_unresolved_defects_block_the_deck(monkeypatch):
    prompts = []

    def model(system, user, *args, **kwargs):
        prompts.append(user)
        if len(prompts) == 1:
            return {"problems": [{"slide": 3, "kind": "wrong_answer", "what": "The key is wrong.", "right": "Fish"}],
                    "verified_reader_sources": {"2": "Page 2", "3": "Page 2"}}
        return {"verdicts": [{"n": 1, "wrong": True}]}

    monkeypatch.setattr(deck_check, "_ask", model)
    with pytest.raises(decks.DeckFailed):
        deck_check.checked(ORDER, deck(), None)
    assert len(prompts) == 2 and "Fish in the pond eat snails." in prompts[-1]


@pytest.mark.parametrize("report", [{"checked": False}, {"checked": True, "check_these": [{"slide": 3}]}])
def test_durable_store_refuses_a_failed_or_incomplete_check(monkeypatch, report):
    monkeypatch.setattr(crew, "_store_assignment", lambda *a, **kw: "stored")
    with pytest.raises(decks.DeckFailed):
        topic_deck.store(ORDER, deck(), report, "pending")


def test_teacher_edit_persists_a_checked_reference_only_on_the_key(lab, monkeypatch):
    made = lab.post(SOURCE, question_count=1).json()
    aid = made["artifact"]["assignment_id"]
    order = lab.send.call_args.args[0].data["work_order"]
    old = deck()
    monkeypatch.setattr(deck_check, "_ask", lambda *a, **kw: {
        "problems": [], "verified_reader_sources": {"2": "Page 2", "3": "Page 2"}})
    checked, report = topic_deck.check(order, old, client=object())
    topic_deck.store(order, checked, report, aid)
    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s", (aid,))
        original = dict(cur.fetchone())
    monkeypatch.setattr(decks, "_call_claude", lambda *a, **kw: json.dumps({"questions": [REPLACEMENT]}))
    monkeypatch.setattr(deck_check, "_ask", lambda *a, **kw: {
        "problems": [], "verified_reader_sources": {"2": "Page 2", "3": "Page 5"}})
    result = decks.change_deck(original, lab.teacher, "Replace the practice question.", client=object())
    assert result["applied"]
    with transaction() as cur:
        cur.execute("SELECT content_json, file_paths FROM assignments WHERE assignment_id=%s", (result["assignment_id"],))
        saved = cur.fetchone()
    assert saved["content_json"]["deck"]["practice_notes"].get("1") == "[Page 5]"
    assert "Page 5" in saved["file_paths"]["answer_key_html"]
    assert "Page 5" not in saved["file_paths"]["student_html"]


def test_converted_sheet_keeps_the_checked_answer_and_citation(lab, monkeypatch):
    made = lab.post({**SOURCE, "action": "worksheet"}, question_count=1).json()
    aid = made["artifact"]["assignment_id"]
    order = lab.send.call_args.args[0].data["work_order"]
    content = {"title": "Pond life", "questions": [
        {"question_number": 1, "question_text": "Which animal eats snails?", "answer": "Algae", "difficulty": "easy"}]}
    key = {"answer_key": [{"question_number": 1, "correct_answer": "Fish", "source_ref": "Page 5", "points": 1}]}
    crew._store_assignment(order, content, key, {"checks": {"reader_evidence": {"pass": True}}}, {},
                           assignment_id=aid, generated=True)
    with transaction() as cur:
        cur.execute("SELECT * FROM assignments WHERE assignment_id=%s", (aid,))
        original = dict(cur.fetchone())
    raw = {"title": "Life in a pond", "objective": "I can explain a food chain.", "teach": [TEACH] * 3,
           "worked_example": {"problem": "What helps algae grow?", "steps": ["Read the passage."], "answer": "Sunlight"}}
    prompts = []
    monkeypatch.setattr(decks, "_call_claude", lambda c, m, s, user, **kw: prompts.append(user) or json.dumps(raw))
    monkeypatch.setattr(deck_check, "_ask", lambda *a, **kw: {"problems": [], "verified_reader_sources": {
        "3": "Page 2", "4": "Page 2", "5": "Page 2", "7": "Page 5"}})
    result = decks.make_deck(original, lab.teacher, client=object())
    assert result["applied"], result.get("note")
    with transaction() as cur:
        cur.execute("SELECT content_json FROM assignments WHERE assignment_id=%s", (result["assignment_id"],))
        saved = cur.fetchone()["content_json"]
    assert saved["questions"][0]["answer"] == "Fish"
    assert saved["deck"]["practice_notes"].get("1") == "[Page 5]"
    assert "Fish in the pond eat snails." in prompts[0]



def test_direct_edit_requires_current_class_grade_and_hides_provider_text(lab, monkeypatch):
    source = {"assignment_id": "draft", "teacher_id": lab.teacher, "class_id": lab.classroom,
              "output_template_id": "slide_deck", "content_json": deck(), "work_order": ORDER}
    calls = []

    def failure(*a, **kw):
        calls.append(1)
        raise RuntimeError("Source text in error")

    monkeypatch.setattr(decks, "_call_claude", failure)
    with pytest.raises(decks.DeckFailed) as error:
        decks.change_deck(source, lab.teacher, "Reword the question.", client=object())
    assert "Source text in error" not in str(error.value)
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='6' WHERE class_id=%s", (lab.classroom,))
    with pytest.raises(decks.DeckUnavailable):
        decks.change_deck(source, lab.teacher, "Reword the question.", client=object())
    assert len(calls) == 1


def test_changed_grade_stops_the_background_writer_and_publish(lab, monkeypatch):
    order = {**ORDER, "teacher_id": lab.teacher, "class_id": lab.classroom}
    calls = []
    monkeypatch.setattr(crew, "_call_claude", lambda *a, **kw: calls.append(1) or "{}")
    monkeypatch.setattr(crew, "_store_assignment", lambda *a, **kw: calls.append(2))
    with transaction() as cur:
        cur.execute("UPDATE classes SET grade_level='6' WHERE class_id=%s", (lab.classroom,))
    with pytest.raises(decks.DeckUnavailable):
        topic_deck.write(order, client=object())
    report = {"checked": True, "reader_sources": {"2": "Page 2", "3": "Page 2"}}
    with pytest.raises(decks.DeckUnavailable):
        topic_deck.store(order, deck(), report, "pending")
    assert not calls
