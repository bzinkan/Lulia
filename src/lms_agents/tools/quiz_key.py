"""The contract for a newly generated quiz. Historical and uploaded keys use grading_key."""
from __future__ import annotations

import re
from copy import deepcopy
from math import isfinite


FORMS = {"decimal", "fraction", "simplest", "percent", "mixed", "improper"}
ANSWER_DETAILS = ("criteria", "acceptable_alternatives", "scoring_notes", "misconception", "misconceptions",
                  "solution_work", "explanation")
_CASE = re.compile(
    r"\b(?:capitali[sz](?:e|ed|ation|ing)|upper[ -]?case|lower[ -]?case|capital letters?|"
    r"proper nouns?|case[ -]sensitive|chemical (?:symbols?|formulas?|formulae)|element symbols?|"
    r"symbol for (?:the element )?[a-z]+|molecular formulas?|gene symbols?)\b", re.I)
_PUNCTUATION = re.compile(
    r"\b(?:punctuat(?:e|ed|ion|ing)|end marks?|contractions?|apostrophes?|possessives?|"
    r"commas?|question marks?|exclamation (?:points?|marks?)|quotation marks?|semicolons?|"
    r"colons?|hyphens?|period at the end|ending punctuation)\b", re.I)
_UNITS = re.compile(r"\b(?:include|with|label|write|show|give|use)\b[^.?!]*\bunits?\b", re.I)


def scoring_rules(question: dict) -> dict:
    """Teacher or author choices override inference for older material, including explicit False."""
    text = str(question.get("question_text") or question.get("text") or "")
    rules = {
        "case_sensitive": bool(_CASE.search(text)),
        "punctuation_sensitive": bool(_PUNCTUATION.search(text)),
        "require_units": bool(_UNITS.search(text)),
    }
    raw = question.get("scoring_rules")
    if isinstance(raw, dict):
        for key in rules:
            if isinstance(raw.get(key), bool):
                rules[key] = raw[key]
        form = raw.get("required_form")
        if isinstance(form, str) and form in FORMS:
            rules["required_form"] = form
    return rules


def teacher_scored(question: dict) -> bool:
    """A typed response alone cannot prove a demonstration, model or oral performance."""
    return any(str(question.get(field) or "").lower() in {"performance", "model", "draw", "oral"}
               for field in ("question_type", "response_mode"))


def printed_choice_letter(option: str, count: int) -> str | None:
    """Recognize a leading option label without treating a standalone letter as a label."""
    match = re.match(r"^\s*\(?([A-Ja-j])[.):]\s+", option)
    if match:
        letter = match[1].upper()
        # Out-of-range initials (e.g. C. S. Lewis vs J. R. R. Tolkien) cannot
        # refer to positions in this list. Keep them as part of the text.
        if ord(letter) - 65 < count:
            return letter
    return None


def misordered_choice_letters(options: list[str]) -> bool:
    """A positional key must not refer to a different printed choice."""
    for i, option in enumerate(options):
        letter = printed_choice_letter(option, len(options))
        if letter and letter != chr(65 + i):
            return True
    return False


def ambiguous_labels(options: list[str]) -> set[str]:
    """A single letter can denote the printed option or a different option's position."""
    return {text.upper() for i, text in enumerate(options)
            if re.fullmatch(r"[a-zA-Z]", text)
            and (position := ord(text.upper()) - 65) < len(options) and position != i}


def ambiguous_selection(question: dict, response) -> bool:
    from src.lms_agents.tools.assessment_quality import _choices, _selection

    if question.get("question_type") not in ("multiple_choice", "multi_select"):
        return False
    options = _choices(question)
    labels = ambiguous_labels(options)
    text = " ".join(str(response).split())
    if text in options:
        return text.upper() in labels
    parts = re.split(r"[;,\n]|\s+and\s+", str(response), flags=re.I)
    if labels and any(part.strip().upper() in labels for part in parts):
        return True
    if question.get("question_type") == "multiple_choice":
        # "B. blue" is contradictory when blue is A. A letter followed by
        # unrelated working still marks the circled letter as before.
        labelled = re.fullmatch(r"\(?([A-Za-z])\)?[.):;,]\s*(.+)", text)
        if labelled:
            index = ord(labelled[1].upper()) - 65
            named = _selection(options, labelled[2])
            if named is None:
                words = [option.casefold().rstrip(".!?") for option in options]
                said = labelled[2].casefold().rstrip(".!?")
                if said and words.count(said) == 1:
                    named = words.index(said)
            if named is not None and named != index:
                return True
        if len(parts) > 1:
            picks = {_selection(options, part) for part in parts}
            if None not in picks and len(picks) > 1:
                return True
    return False


def selected_positions(question: dict, response) -> set[int] | None:
    """Map printed letters or option text to the same positions used in assessment QA.
    A partial reading of a multi-select answer is never a complete selection.
    """
    from src.lms_agents.tools.assessment_quality import _choices, _selection

    options = _choices(question)
    if len(options) < 2 or not all(options) or len(set(options)) != len(options):
        return None
    text = str(response).strip()
    single = _selection(options, text)
    if single is not None:
        return {single}
    if question.get("question_type") == "multi_select":
        for sep in (r"\s*;\s*|\r?\n", r"\s*,\s*|\s+and\s+"):
            parts = re.split(sep, text, flags=re.I)
            if len(parts) > 1:
                picks = [_selection(options, part) for part in parts]
                if None not in picks and len(set(picks)) == len(parts):
                    return set(picks)
    return None


def _positive(value) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,9}", value.strip()):
        value = int(value)
    if isinstance(value, float) and isfinite(value) and value.is_integer():
        value = int(value)
    return value if type(value) is int and 0 < value <= 2_147_483_647 else None


def criteria_for(question: dict) -> list[dict]:
    """Each criterion earns one point unless its author specifies another weight. Never drop a part."""
    raw = question.get("criteria")
    if not isinstance(raw, list):
        return []
    out, labels = [], set()
    for item in raw:
        label = item.get("criterion") if isinstance(item, dict) else item
        weight = _positive(item.get("points", 1)) if isinstance(item, dict) else 1
        if not isinstance(label, str) or not label.strip() or not weight:
            return []
        label = " ".join(label.split())
        if label.casefold() in labels:
            return []
        labels.add(label.casefold())
        out.append({"criterion": label, "points": weight})
    return out


def _index(rows, label: str, issues: list[str]) -> dict[int, dict]:
    out = {}
    if not isinstance(rows, list) or not rows:
        issues.append(f"The {label} list is missing or empty.")
        return out
    for index, row in enumerate(rows, 1):
        number = _positive(row.get("question_number")) if isinstance(row, dict) else None
        if not number:
            issues.append(f"The {label} at position {index} needs a positive whole question number.")
        elif number in out:
            issues.append(f"Question {number} appears twice in the {label} list.")
        else:
            out[number] = row
    return out


def _checked(content: dict, rubric: dict) -> tuple[dict, list[str]]:
    from src.lms_agents.tools.answer_rules import accepted_alternatives, has_key

    issues: list[str] = []
    rubric = rubric if isinstance(rubric, dict) else {}
    questions = _index(content.get("questions") if isinstance(content, dict) else None, "question", issues)
    entries = _index(rubric.get("answer_key"), "key entry", issues)
    ordered = []
    for number, question in questions.items():
        if number not in entries:
            issues.append(f"Question {number} has no key entry.")
            continue
        item = entries[number]
        answer = item.get("correct_answer")
        valid_answer = (isinstance(answer, str) and has_key(answer)) or type(answer) is int or (
            type(answer) is float and isfinite(answer))
        if not valid_answer:
            issues.append(f"Question {number} needs an answer or a model response in the key.")
        points = _positive(item.get("points"))
        if not points:
            issues.append(f"Question {number} needs a positive whole point value.")
        if question.get("points") is not None and _positive(question["points"]) != points:
            issues.append(f"Question {number} and its key disagree on points.")
        if question.get("criteria"):
            criteria = criteria_for(question)
            if not criteria or sum(part["points"] for part in criteria) != points:
                issues.append(f"Question {number} needs distinct scoring criteria adding up to its points.")
        rules = question.get("scoring_rules")
        if rules is not None and (not isinstance(rules, dict) or any(
                not isinstance(rules[k], bool) for k in ("case_sensitive", "punctuation_sensitive", "require_units")
                if k in rules) or ("required_form" in rules and "required_form" not in scoring_rules(question))):
            issues.append(f"Question {number} has invalid scoring rules.")
        entry = {**item, "question_number": number, "points": points, "correct_answer": str(answer).strip()}
        if "acceptable_alternatives" in entry:
            values = entry["acceptable_alternatives"]
            if not isinstance(values, list):
                issues.append(f"Question {number} needs a list of acceptable alternatives.")
            else:
                entry["acceptable_alternatives"] = accepted_alternatives(question, entry["correct_answer"], values)
        ordered.append(entry)
    for number in sorted(entries.keys() - questions.keys()):
        issues.append(f"The key has an entry for question {number} that is not on the quiz.")
    return {**rubric, "answer_key": ordered, "total_points": sum(row["points"] or 0 for row in ordered)}, issues


def key_issues(content: dict, rubric: dict) -> list[str]:
    """Check the saved total as well as the question-to-key mapping."""
    key, issues = _checked(content, rubric)
    if isinstance(rubric, dict) and "total_points" in rubric and _positive(rubric["total_points"]) != key["total_points"]:
        issues.append("The quiz total does not equal the sum of the points on its questions.")
    return issues


def canonical_key(content: dict, rubric: dict) -> dict:
    """Order the key by the printed questions and recalculate its total. Never guess an answer."""
    key, issues = _checked(content, rubric)
    if issues:
        raise ValueError(" ".join(issues))
    return key


def corrected_copy(row: dict) -> dict:
    """Bake the effective quiz key into a working copy before an edit can move question numbers."""
    if (row.get("output_template_id") != "quiz_test" or not row.get("key_corrections")
            or not isinstance(row.get("content_json"), dict) or not isinstance(row.get("answer_key"), dict)):
        return row
    from src.lms_agents.tools.answer_rules import grading_key

    content = row["content_json"]
    rubric = row["answer_key"]
    items = grading_key({**row, "questions": content.get("questions")}, source=True)
    answers = {str(item["question_number"]): item["correct_answer"] for item in items}
    entries = []
    for item in rubric.get("answer_key") or []:
        number = str(item.get("question_number"))
        if number in row["key_corrections"] and number in answers:
            item = {k: v for k, v in item.items() if k not in (*ANSWER_DETAILS, "question", "source_ref")}
            item.update(correct_answer=answers[number], acceptable_alternatives=[], scoring_notes="")
        entries.append(item)
    questions = [item["question"] for item in items]
    return {**row, "questions": questions, "content_json": {**content, "questions": questions},
            "answer_key": {**rubric, "answer_key": entries}, "key_corrections": {}}


def review_revision(order: dict, content: dict, rubric: dict, qa: dict, *, changed: bool) -> None:
    """Recompute coverage for this version. A past full review cannot certify new work."""
    plan = order.get("assessment_plan")
    if order.get("output_template_id") != "quiz_test" or not plan or qa.get("from_file"):
        return
    from src.lms_agents.tools.assessment_quality import assess

    report = qa["assessment"] = assess(content, plan, rubric)
    checks = qa["checks"] = dict(qa.get("checks") or {})
    for name, issues in (("assessment_plan", report["issues"]), ("assessment_key", key_issues(content, rubric))):
        checks[name] = {"pass": not issues, "notes": issues[0] if issues else ""}
        if issues:
            qa["approved"] = False
    if changed:
        qa.pop("score", None)
        qa.pop("key_check", None)
        qa["approved"] = False
        checks["assessment_revision"] = {"pass": False, "notes": "Check this edited assessment before sharing it."}


def review_edit(order: dict, content: dict, rubric: dict, qa: dict, *, changed: bool, resize: bool) -> None:
    """An intentional change in length gets new targets for the skills actually retained."""
    plan = order.get("assessment_plan")
    if (not resize or not plan or order.get("output_template_id") != "quiz_test" or qa.get("from_file")
            or len(content["questions"]) == plan.get("question_count")):
        review_revision(order, content, rubric, qa, changed=changed)
        return
    from src.lms_agents.tools.assessment_flow import adaptation

    revised, checked = adaptation(order, qa, content, rubric, changed=True)
    old_skills = {skill["name"] for skill in plan["skills"]}
    current = revised["assessment_plan"]
    lost = old_skills - {skill["name"] for skill in current["skills"]}
    if lost:
        current["notes"].append("This version no longer assesses " + ", ".join(sorted(lost)) + ".")
    order.update(revised)
    qa.pop("score", None)
    qa.pop("key_check", None)
    checked["checks"] = {**(qa.get("checks") or {}), **checked["checks"]}
    qa.update(checked)


def adapted_key(modified: dict, original_rubric: dict) -> dict:
    """Align an adapted quiz with the retained items and their weights. Never key a changed item
    with the old answer. Restore dropped response metadata on the *new* content before rendering.
    """
    issues: list[str] = []
    original = _index(original_rubric.get("answer_key"), "original key entry", issues)
    questions = _index(modified.get("questions"), "adapted question", issues)
    if issues:
        raise ValueError(" ".join(issues))
    entries = []
    adapted = []
    for number, current in questions.items():
        old = original.get(number)
        q = {**current, "question_number": number}
        old_question = (old or {}).get("question") or {}
        if old:
            points = _positive(old.get("points"))
            # A simplified stem can still be scored with the original criteria. A different answer
            # must come with fresh criteria when the original response had them.
            for field in ("question_type", "response_mode", "scoring_rules", "standard_code", "skill", "reasoning"):
                if field in old_question:
                    q[field] = deepcopy(old_question[field])
            unchanged = bool(old_question) and all(q.get(k) == old_question.get(k)
                                                    for k in ("question_text", "visual", "options"))
            if unchanged:
                q["answer"] = old["correct_answer"]
                if "misconceptions" in old_question:
                    q["misconceptions"] = deepcopy(old_question["misconceptions"])
            if old_question.get("criteria"):
                if unchanged or q.get("answer") == old.get("correct_answer"):
                    q["criteria"] = deepcopy(old_question["criteria"])
                elif not q.get("criteria"):
                    raise ValueError(f"Question {number} needs updated criteria for its new answer.")
        else:
            # Gifted profiles may add explicitly numbered extension questions.
            if number <= max(original):
                raise ValueError(f"Question {number} does not match a question in the original quiz.")
            points = _positive(q.get("points")) if "points" in q else (
                sum(c["points"] for c in criteria_for(q)) or 1)
            unchanged = False
        q["points"] = points
        item = {"question_number": number, "points": points, "correct_answer": q.get("answer"),
                "acceptable_alternatives": old.get("acceptable_alternatives", []) if unchanged else [],
                "scoring_notes": old.get("scoring_notes", "") if unchanged else ""}
        entries.append(item)
        adapted.append(q)
    key = canonical_key({"questions": adapted}, {"answer_key": entries})
    modified["questions"] = adapted
    return key
