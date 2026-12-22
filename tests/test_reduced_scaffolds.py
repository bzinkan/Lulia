"""Removed questions must not leave conflicting directions on a shorter worksheet."""
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from src.lms_agents.tools import accommodation_engine as engine


def worksheet():
    return {
        "title": "Watch records",
        "questions": [
            {"question_number": n, "question_type": "short_answer", "question_text": text, "answer": f"private-{n}"}
            for n, text in enumerate(("Trace the Wed row.", "Compare Tue and Wed.", "Explain why this was fair."), 1)
        ],
        "scaffolds": {
            "graphic_organizer": {"title": "Check the claim in question 4", "steps": ["Use two rows."]},
            "cer_frame": {"question": "Was it fair to compare Mon and Wed?", "claim_starter": "I think...",
                          "evidence_starter": "I saw...", "reasoning_starter": "Because..."},
            "worked_example": {"problem": "Trace Mon beside question 1.", "steps": ["Trace across."], "answer": "8"},
            "vocabulary_box": [{"term": "total", "definition": "Sum of counts."}],
            "self_check_prompt": "Can I trace each row? Did I explain what the total counts?",
        },
    }


def test_shortening_drops_unrelated_tasks_without_changing_the_original(monkeypatch):
    base = worksheet()
    base["questions"].append({"question_number": 4, "question_type": "short_answer",
                              "question_text": "Check the total for Mon and Wed.", "answer": "8"})
    original = deepcopy(base)
    replies = iter([{"questions": base["questions"][:3]}, {"supports_ok": True, "verified_numbers": [1, 2, 3]}])

    def respond(**_):
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(next(replies)))])

    monkeypatch.setattr(engine, "llm_api_key", lambda: "stub")
    monkeypatch.setattr(engine, "get_client", lambda **_: SimpleNamespace(messages=SimpleNamespace(create=respond)))
    result = engine.apply_modifications(base, {"modifications": {"reduce_questions_pct": 25}}, grade="4")
    assert result["scaffolds"] == {
        "worked_example": base["scaffolds"]["worked_example"],
        "vocabulary_box": base["scaffolds"]["vocabulary_box"],
        "self_check_prompt": "Can I trace each row?",
    }
    assert base == original
    assert result["questions"] == base["questions"][:3]


def test_retained_numbers_are_not_sequential_and_supported_prompts_survive():
    content = worksheet()
    content["questions"][1].update(question_number=4, question_text="Add Monday and Wednesday counts.")
    content["scaffolds"]["self_check_prompt"] = ["See problem #2.", "Check the total in Q4."]
    result = engine.reduced_scaffolds(content)
    assert result["scaffolds"] == {**content["scaffolds"], "self_check_prompt": ["Check the total in Q4."]}


@pytest.mark.parametrize("profile", ["504_extended_time", "iep_reading_reduced"])
@pytest.mark.parametrize("key", [True, False])
def test_archived_reduced_worksheet_is_clean_on_both_views(profile, key):
    from src.lms_agents.crews.assignment_crew import render_python_view

    content = worksheet()
    saved = deepcopy(content)
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": "teacher-override", "points": 2}]}

    def view(order):
        return render_python_view("worksheet", content, rubric, "retro_earth", key, order)

    clean = view({"week_version_profile": profile})
    assert "claim in question 4" not in clean and "what the total counts" not in clean
    assert ("teacher-override" in clean) == key
    base = view({})
    assert "claim in question 4" in base or "what the total counts" in base
    assert view({"week_version_profile": "ell_beginner"}) == base
    assert content == saved
