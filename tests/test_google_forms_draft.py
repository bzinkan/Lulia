"""The lightweight Forms path must not create a quiz with invented or unverifiable grades."""
from copy import deepcopy
from unittest.mock import MagicMock

import pytest

from src.lms_agents.tools import google_forms as forms


@pytest.fixture
def remote(monkeypatch):
    from googleapiclient import discovery

    client = MagicMock()
    monkeypatch.setattr(discovery, "build", lambda *args, **kwargs: client)
    monkeypatch.setattr(forms, "get_credentials", lambda owner: object())
    service = client.forms.return_value
    service.create.return_value.execute.return_value = {"formId": "draft"}

    def read():
        body = service.batchUpdate.call_args.kwargs["body"]
        items = [deepcopy(request["createItem"]["item"]) for request in body["requests"]]
        return {"formId": "draft", "responderUri": "https://docs.google.com/forms/d/e/draft/viewform",
                "settings": {"quizSettings": {"isQuiz": True}}, "items": items}

    service.get.return_value.execute.side_effect = read
    return service


def _choice(**kw):
    return {**dict(question_text="Pick zero.", question_type="multiple_choice", options=["A. -1", "B. 0"],
                   answer="B"), **kw}


def _short(**kw):
    return {**dict(question_text="Sum of 1 and 2?", type="short_answer", correct_answer=3), **kw}


def test_assignment_uses_printed_values_external_numbered_key_and_manual_grading(remote):
    rows = [_choice(), _short(acceptable_alternatives=["three"]),
            {"question_text": "Explain your strategy.", "question_type": "open_response", "answer": "private model"}]
    key = {"answer_key": [{"question_number": 3, "points": 4, "correct_answer": "private model"},
                          {"question_number": "1", "points": "2", "correct_answer": 0},
                          {"question_number": 2, "points": 1, "correct_answer": "3"}], "total_points": 7}
    before = deepcopy((rows, key))
    result = forms.create_quiz_form("owner", "Addition", rows, key)
    assert (rows, key) == before
    assert result["responder_url"].endswith("/e/draft/viewform")
    assert result["question_count"] == 3 and result["manual"] == 1
    remote.get.assert_called_once_with(formId="draft")
    items = remote.get.return_value.execute.side_effect()["items"]
    assert "private model" not in str(items)
    grading = [item["questionItem"]["question"]["grading"] for item in items]
    assert grading == [{"pointValue": 2, "correctAnswers": {"answers": [{"value": "B. 0"}]}},
                       {"pointValue": 1, "correctAnswers": {"answers": [{"value": "3"}, {"value": "three"}]}},
                       {"pointValue": 4}]


@pytest.mark.parametrize("bad", [
    _choice(answer="C"), _choice(answer="A. 0"), _choice(options=["A. one", "B. one"]),
    _choice(options=["A. one", "C. two"]), _choice(options=["B", "A"]), _choice(options=["one"]),
    _choice(options=["one", " "]), _choice(options=["one", {"image": "x"}]),
    _short(correct_answer=None), _short(correct_answer=True), _short(question_text=" "),
    _short(points=0), _short(points=-1), _short(points=True), _short(points=1.5),
    _short(type="matching"), _short(visual={"type": "number_line"}), _short(question_number=1),
])
def test_invalid_assignment_never_starts_google_write(remote, bad):
    with pytest.raises(ValueError):
        forms.create_quiz_form("owner", "Addition", [_short(), bad])
    remote.create.assert_not_called()


@pytest.mark.parametrize("key", [
    {"answer_key": []}, {"answer_key": [{"question_number": 1, "correct_answer": "C"}]},
    {"answer_key": [{"question_number": 1, "points": 2}]},
    {"answer_key": [{"question_number": 1, "correct_answer": "B", "points": 0}]},
    {"answer_key": [{"question_number": 2, "correct_answer": "B"}]},
    {"answer_key": [{"question_number": 1, "correct_answer": "B"}] * 2},
    {"answer_key": [{"question_number": 1, "correct_answer": "B"}], "total_points": 3},
])
def test_invalid_external_keys_do_not_yield_a_form(remote, key):
    with pytest.raises(ValueError):
        forms.create_quiz_form("owner", "Addition", [_choice()], key)
    remote.create.assert_not_called()


@pytest.mark.parametrize("field", ["key", "score", "count", "settings", "option", "title"])
def test_readback_cannot_claim_success_with_changed_grading(remote, field):
    read = remote.get.return_value.execute.side_effect

    def changed():
        saved = read()
        question = saved["items"][0]["questionItem"]["question"]
        if field == "key":
            question["grading"]["correctAnswers"]["answers"][0]["value"] = "A. -1"
        elif field == "score":
            question["grading"]["pointValue"] = 8
        elif field == "option":
            question["choiceQuestion"]["options"].reverse()
        elif field == "count":
            saved["items"].clear()
        elif field == "settings":
            saved["settings"] = {}
        else:
            saved["items"][0]["title"] = "Other question"
        return saved

    remote.get.return_value.execute.side_effect = changed
    with pytest.raises(ValueError, match="verify"):
        forms.create_quiz_form("owner", "Addition", [_choice()])


def test_generated_questions_still_require_review_and_valid_keys(monkeypatch, remote):
    review = MagicMock()
    monkeypatch.setattr(forms, "review", review)
    draft = [_choice(options=["-1", "0", "1", "2"], answer="B. 0", points=1)]
    monkeypatch.setattr(forms, "generate_json_with_fallback", lambda prompt: draft)
    rows = forms.generate_form_questions("Counting", [], question_count=1)
    review.assert_called_once()
    assert forms.create_quiz_form("owner", "Addition", rows)["question_count"] == 1
    draft[0]["answer"] = "A. 0"
    assert forms.generate_form_questions("Counting", [], question_count=1) == []
    remote.create.assert_called_once()


def test_typed_scoring_rules_and_criteria_never_auto_mark(remote):
    result = forms.create_quiz_form("owner", "Units", [
        _short(scoring_rules={"require_units": True}),
        _short(criteria=[{"description": "Gives an example", "points": 1}]),
        _short(type="true_false", correct_answer=False),
    ])
    assert (result["manual"], result["graded"]) == (2, 1)


def test_read_failure_does_not_repeat_creation_or_disclose_remote_data(remote):
    remote.get.return_value.execute.side_effect = RuntimeError("private response")
    with pytest.raises(ValueError, match="verify") as error:
        forms.create_quiz_form("owner", "Addition", [_short()])
    assert "private response" not in str(error.value)
    remote.create.assert_called_once()
