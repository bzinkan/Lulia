"""An automatic correction must respect the count and sequence the teacher approved."""
import json

import pytest

from src.lms_agents.crews import assignment_crew
from src.lms_agents.tools import deck_patch, topic_deck


@pytest.mark.parametrize("mode", ["unit", "lesson"])
def test_package_checker_may_only_replace_a_flagged_slide(monkeypatch, mode):
    order = {"grade_level": "3", "subject": "Science", "topic": "Garden visits",
             "package_mode": mode, "output_template_id": "slide_deck", "deck_from": "topic"}
    raw = {"title": "Garden visits", "teach": [
        {"title": "Read", "bullets": ["Read the day.", "Trace the row."], "notes": "Trace with a finger."},
        {"title": "Count", "bullets": ["Record sightings.", "Compare the counts."], "notes": "Model a comparison."}],
        "questions": [{"question_text": f"How many more sightings is {n} than 1?", "answer": str(n - 1)}
                      for n in (3, 5, 4)]}
    counts = {"teach": 2, "questions": 3, "worked": False, "closing": False, "goal": False}
    old, errors = topic_deck.build_content(raw, order, counts)
    assert not errors
    change = {"from": 2, "question_text": "How many more sightings is 5 than 3?", "answer": "2"}
    patch = {**raw, "title": "Other topic", "questions": [
        {"keep": 3}, change, *raw["questions"], {**change, "from": 1}]}
    monkeypatch.setattr(assignment_crew, "_call_claude", lambda *a, **kw: json.dumps(patch))
    rewrite = deck_patch.rewriter(order, {}, own_questions=True, client=object())
    flags = [{"path": ("question", 2), "what": "Correct the second comparison."}]
    fixed = rewrite(old, flags)
    assert fixed["deck"]["title"] == old["deck"]["title"]
    assert fixed["deck"]["teach"] == old["deck"]["teach"]
    assert [q["question_text"] for q in fixed["questions"]] == [
        raw["questions"][0]["question_text"], change["question_text"], raw["questions"][2]["question_text"]]
    assert fixed["questions"][1]["answer"] == "2"
    patch["questions"].append({**change, "answer": "99"})
    assert rewrite(old, flags) is None
    # A whole-deck response without replacement indices must not duplicate any slides.
    patch.update(raw)
    assert rewrite(old, flags) is None
