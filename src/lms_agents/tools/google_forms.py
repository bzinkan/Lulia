"""Create Google resources from independently checked OpenAI drafts."""
from src.lms_agents.tools.educational_author import review

from math import isfinite
import re
import logging

from src.lms_agents.tools.google_auth import get_credentials
from src.lms_agents.tools.gemini_client import generate_json_with_fallback

log = logging.getLogger(__name__)


def generate_form_questions(
    topic: str,
    standards: list[str],
    grade: str = "4",
    question_count: int = 10,
    question_types: list[str] | None = None,
) -> list[dict]:
    """
    Use the educational author to generate quiz questions for a Google Form.
    Returns list of question dicts.
    """
    types = question_types or ["multiple_choice", "short_answer"]
    standards_text = ", ".join(standards[:5]) if standards else "grade-appropriate"

    prompt = f"""Generate {question_count} quiz questions for a Google Form.

Topic: {topic}
Grade Level: {grade}
Standards: {standards_text}
Question Types: {', '.join(types)}

Generate a JSON array:
[
  {{
    "question_text": "the question",
    "type": "multiple_choice",
    "options": ["A option", "B option", "C option", "D option"],
    "correct_answer": "A option",
    "points": 2,
    "standard_code": "4.NF.1"
  }},
  {{
    "question_text": "short answer question",
    "type": "short_answer",
    "correct_answer": "the answer",
    "points": 1,
    "standard_code": "4.NF.2"
  }}
]

Generate exactly {question_count} questions with a mix of types.
For multiple_choice: include 4 options with one correct.
For short_answer: provide the expected answer.
All questions must be grade-appropriate for grade {grade}.
Respond with ONLY the JSON array."""

    try:
        result = generate_json_with_fallback(prompt)
        if (isinstance(result, list) and len(result) == question_count and result
                and all(isinstance(row, dict) for row in result)):
            _items(result, generated=True)
            review(prompt, result)
            log.info(f"[Forms] Generated {len(result)} questions after independent review")
            return result
    except Exception as e:
        log.warning(f"[Forms] Question generation failed: {type(e).__name__}")

    return []


_PREFIX = re.compile(r"^(?:\(([A-Za-z])\)|([A-Za-z])[.):])\s*(.*)$")
_MANUAL = {"open_response", "extended_response", "essay", "paragraph", "long_answer", "constructed_response"}
_SHORT = {"short_answer", "fill_in_blank", "fill_in_the_blank", "numeric", "number"}


def _text(value):
    if isinstance(value, str) or type(value) is int or (type(value) is float and isfinite(value)):
        return str(value).strip()
    raise ValueError("A Google quiz answer or option is missing or invalid.")


def _choice(options, answer):
    """Match a key by exact text or printed position, retaining the actual Form value."""
    if not isinstance(options, list) or not 2 <= len(options) <= 26:
        raise ValueError("Each multiple choice question needs distinct options.")
    values = [_text(o) for o in options]
    plain = []
    for index, value in enumerate(values):
        prefix = _PREFIX.fullmatch(value)
        if prefix and (prefix[1] or prefix[2]).upper() != chr(65 + index):
            raise ValueError("The printed choice letters do not match their order.")
        plain.append((prefix[3] if prefix else value).strip())
    if not all(plain) or len({o.casefold() for o in plain}) != len(plain):
        raise ValueError("Quiz choices must be distinct and nonempty.")
    matches = {i for i, option in enumerate(plain) if answer.casefold() == option.casefold()}
    label = _PREFIX.fullmatch(answer)
    if label or re.fullmatch(r"[A-Za-z]", answer):
        letter = (label[1] or label[2]) if label else answer
        i = ord(letter.upper()) - 65
        if i < len(plain) and (not label or not label[3] or plain[i].casefold() == label[3].strip().casefold()):
            matches.add(i)
        elif label:
            raise ValueError("The answer letter and choice disagree.")
    if len(matches) != 1:
        raise ValueError("The answer must identify exactly one quiz choice.")
    return values, values[matches.pop()]


def _item(row, entry, generated):
    from src.lms_agents.tools import google_exports as exports, quiz_key
    from src.lms_agents.tools.answer_rules import has_key

    number = row["question_number"]
    stem = row.get("question_text", row.get("text"))
    if not isinstance(stem, str) or not stem.strip() or len(stem) + len(str(number)) + 2 > exports.TITLE_LIMIT:
        raise ValueError("Each quiz item needs a readable question.")
    if (any(row.get(k) for k in ("visual", "visuals", "image", "image_url", "illustration", "figures",
                                  "diagram", "instructional_image"))
            or re.search(r"\b(?:figure [A-Z0-9]\b|(?:diagram|picture|graph|chart|image) (?:above|below))", stem, re.I)):
        raise ValueError("Use the assignment export for questions with visuals.")
    points = quiz_key._positive(entry.get("points", row.get("points", 1)))
    if not points or ("points" in row and quiz_key._positive(row["points"]) != points):
        raise ValueError("Use matching positive whole points for each quiz question and key.")
    options = row.get("options", row.get("choices"))
    kind = row.get("question_type") or row.get("type") or ("multiple_choice" if options else "short_answer")
    if not isinstance(kind, str) or quiz_key.teacher_scored(row):
        raise ValueError("This question format needs the assignment export.")
    kind = kind.strip().lower().replace(" ", "_").replace("-", "_")
    manual = (kind in _MANUAL or row.get("manual_grading") or entry.get("manual_grading")
              or row.get("criteria") or entry.get("criteria"))
    grading = {"pointValue": points}
    question = {"required": True, "grading": grading}
    source = entry or row
    answer = source.get("correct_answer", source.get("answer"))
    rights = []
    if kind in ("multiple_choice", "true_false"):
        if kind == "true_false" and not options:
            options = ["True", "False"]
        if kind == "true_false" and isinstance(answer, bool):
            answer = str(answer)
        if generated and kind == "multiple_choice" and (not isinstance(options, list) or len(options) != 4):
            raise ValueError("Generated multiple choice questions need four options.")
        values, right = _choice(options, _text(answer))
        question["choiceQuestion"] = {"type": "RADIO", "options": [{"value": opt} for opt in values]}
        if not manual:
            rights = [right]
    elif kind in _SHORT | _MANUAL and not options:
        if not manual:
            key = _text(answer)
            alternatives = entry.get("acceptable_alternatives", row.get("acceptable_alternatives", []))
            if not isinstance(alternatives, list):
                raise ValueError("Provide a list of accepted short answers.")
            accepted = list(dict.fromkeys([key, *(_text(a) for a in alternatives)]))
            if any(not has_key(a) or a.lower() in exports.NO_ANSWER for a in accepted):
                raise ValueError("Provide a short answer key or choose manual grading.")
            manual = (entry.get("symbolic_answer") or row.get("symbolic_answer")
                      or any(quiz_key.scoring_rules({**row, **entry}).values())
                      or exports.LONG_ANSWER_WORDS.search(stem)
                      or any(len(a) > exports.SHORT_ANSWER or len(a.split()) > exports.SHORT_WORDS
                             or "\n" in a for a in accepted))
            if not manual:
                rights = accepted
        question["textQuestion"] = {"paragraph": bool(manual)}
    else:
        raise ValueError("Use the assignment export for this question format.")
    if rights:
        grading["correctAnswers"] = {"answers": [{"value": value} for value in rights]}
    return {"title": f"{number}. {stem.strip()}", "questionItem": {"question": question}}


def _items(questions, answer_key=None, *, generated=False):
    from src.lms_agents.tools import quiz_key

    if not isinstance(questions, list) or not questions or not all(isinstance(row, dict) for row in questions):
        raise ValueError("Provide a nonempty list of quiz questions.")
    rows = [{"question_number": i, **row} for i, row in enumerate(questions, 1)]
    issues = []
    numbered = quiz_key._index(rows, "question", issues)
    keys = {}
    if answer_key is not None:
        if not isinstance(answer_key, dict):
            raise ValueError("Invalid quiz key.")
        keys = quiz_key._index(answer_key.get("answer_key"), "key entry", issues)
        if keys.keys() != numbered.keys():
            raise ValueError("The quiz key must match all question numbers.")
    if issues:
        raise ValueError("Check for invalid or duplicate quiz numbers.")
    items = [_item({**row, "question_number": n}, keys.get(n, {}), generated) for n, row in numbered.items()]
    if answer_key and "total_points" in answer_key:
        total = sum(i["questionItem"]["question"]["grading"]["pointValue"] for i in items)
        if total != quiz_key._positive(answer_key["total_points"]):
            raise ValueError("The quiz points do not match the answer key total.")
    return items


def _verify(saved, form_id, items):
    """Ignore Google-assigned IDs. Verify what students answer and how every question is scored."""
    def signature(item):
        question = item["questionItem"]["question"]
        grading = question["grading"]
        points = grading["pointValue"]
        if type(points) is not int:
            raise ValueError
        answers = sorted(a["value"] for a in grading.get("correctAnswers", {}).get("answers", []))
        choice = question.get("choiceQuestion", {})
        return (item["title"], points, answers, choice.get("type"),
                [o["value"] for o in choice.get("options", [])],
                "textQuestion" in question, question.get("textQuestion", {}).get("paragraph", False))

    try:
        if (saved["formId"] == form_id and saved["settings"]["quizSettings"]["isQuiz"] is True
                and [signature(item) for item in saved["items"]] == [signature(item) for item in items]):
            return
    except (KeyError, TypeError, AttributeError, ValueError):
        pass
    raise ValueError("Could not verify the saved Google quiz. Review the draft in Drive before sharing it.")


def create_quiz_form(
    teacher_id: str,
    title: str,
    questions: list[dict],
    answer_key: dict | None = None,
) -> dict:
    """
    Create a Google Form with quiz settings enabled.
    Questions can come from generate_form_questions() or from an existing assignment.
    Returns {form_id, form_url, responder_url}.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Give the Google quiz a title.")
    items = _items(questions, answer_key)
    credentials = get_credentials(teacher_id)
    if not credentials:
        raise ValueError("Teacher not connected to Google")

    from googleapiclient.discovery import build

    forms_service = build("forms", "v1", credentials=credentials)

    form = forms_service.forms().create(body={"info": {"title": title}}).execute()
    form_id = form["formId"]

    # Enable quiz mode
    forms_service.forms().batchUpdate(
        formId=form_id,
        body={"requests": [
            {"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}}, "updateMask": "quizSettings.isQuiz"}}
        ]},
    ).execute()

    from src.lms_agents.tools.google_exports import _creates

    forms_service.forms().batchUpdate(formId=form_id, body={"requests": _creates(items)}).execute()
    try:
        saved = forms_service.forms().get(formId=form_id).execute()
    except Exception:
        raise ValueError("Could not verify the saved Google quiz. Review the draft in Drive before sharing it.") from None
    _verify(saved, form_id, items)
    manual = sum("correctAnswers" not in item["questionItem"]["question"]["grading"] for item in items)
    form_url = f"https://docs.google.com/forms/d/{form_id}/edit"
    responder_url = saved.get("responderUri") or form.get("responderUri") or f"https://docs.google.com/forms/d/{form_id}/viewform"
    log.info("[Forms] Verified quiz with %d questions (%d manual)", len(items), manual)
    return {"form_id": form_id, "form_url": form_url, "responder_url": responder_url,
            "question_count": len(items), "manual": manual, "graded": len(items) - manual}
