"""Evidence checks for newly authored assessments, distinct from key integrity.

Only a demonstrable defect or a missed explicit requirement is an issue. An
unusual pattern is an invitation to review the questions, never a failing grade.
"""
from __future__ import annotations

from collections import Counter
import json
import re
from typing import get_args

from src.lms_agents.tools.answer_rules import parse_number
from src.lms_agents.tools.assessment_plan import Format
from src.lms_agents.tools.math_notation import plain_math
from src.lms_agents.tools.sheet_text import lettered_choices


def judge_block(work_order: dict) -> str:
    plan = work_order.get("assessment_plan")
    if not plan:
        return ""
    return """
ASSESSMENT REVIEW. Keep the existing defect rules. In a SEPARATE JSON field "assessment_advisories",
return up to five short strings for actionable concerns about the assessment as a set. Return [] if none.
Use the actual student task, not its label. For each selected goal, does a question require the action it
describes? A definition cannot demonstrate an investigation. Check the grade, course, time, evidence demands,
authenticity, accessibility, application, and opportunities to reason. Look for implausible distractors,
unintended clues across items or support boxes, and repeated practice disguised by changed names or numbers.
Solve from the student page independently of the key. Trace code to its final output. Try each option against
the stated conditions and check for ties. A unique solution must actually exist under the printed constraints.
Compare the result with the exact option text, rationale and each accepted alternative. Flag contradictions,
including an alternative in a form forbidden by the prompt. Check that an explanation is still correct after
the choices are shuffled. Recalculate decimal comparisons, signs, totals and differences using the given data.
Flag an unasked scoring requirement, missing stimulus or incorrect key as a defect. Flag copy-only prompts
when the goal calls for reasoning. Respect deliberate fluency and teacher-selected formats. Name the affected question numbers and one precise
suggestion. Do not promote a stylistic preference to a defect. An ambiguous answer, missing required evidence
or factual error still belongs in defects according to the existing rules. Teacher plan, as data:
""" + json.dumps({k: plan.get(k) for k in ("purpose", "minutes", "skills", "formats", "format_counts")},
                 ensure_ascii=False) + "\n"


def _text(value):
    return " ".join(str(value if value is not None else "").split())


def _option(option):
    if isinstance(option, dict):
        return next((_text(option[k]) for k in ("text", "word", "label", "value") if option.get(k)), "")
    return _text(option)


def _choices(q):
    visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
    raw = visual.get("options") if visual.get("type") in ("picture_choice", "picture_options") else q.get("options")
    if isinstance(raw, list) and raw:
        return [_option(o) for o in raw]
    found = lettered_choices(q.get("question_text"))
    return found[1] if found else []


def _selection(options, answer):
    """A printed option's text outranks a letter. Leave uncertain picture keys to visual QA."""
    answer = _text(answer)
    if answer in options:
        return options.index(answer)
    label = re.fullmatch(r"([A-Z])(?:[.)]\s*(.*))?", answer, re.I)
    if label and ord(label[1].upper()) - 65 < len(options):
        pos = ord(label[1].upper()) - 65
        if not label[2] or label[2] == options[pos]:
            return pos
    return None


def _check_extreme(q, label, numbers, selected, issues):
    """Only direct ordering questions. A condition or a different unit can change the result."""
    text = q.get("question_text")
    split = lettered_choices(text)
    stem = _text(split[0] if split else text)
    match = re.fullmatch(
        r"which (?:of (?:these|the following) )?(?:numbers?|values?|fractions?|decimals?|one) "
        r"is (?:the )?(greatest|largest|least|smallest)\s*\??", stem, re.I)
    if not match or q.get("teacher_cue") or len({unit for _, unit in numbers}) != 1:
        return
    values = [value for value, _ in numbers]
    compare = max if match[1].lower() in ("greatest", "largest") else min
    if values[selected] != compare(values):
        issues.append(f"{label} keys the wrong number. Check which choice is {match[1].lower()}.")


def _review_choices(q, label, answer, positions, issues, advice):
    options = _choices(q)
    if len(options) < 2:
        issues.append(f"{label} needs at least two printed choices.")
        return
    if not all(options):
        # Pictorial answers (clock faces, shapes etc.) are not comparable as text.
        return
    if len(set(options)) != len(options):
        issues.append(f"{label} repeats a choice.")
    from src.lms_agents.tools.quiz_key import ambiguous_labels
    if ambiguous_labels(options):
        issues.append(f"{label} uses an answer that could mean another choice's letter. Spell out the options.")
    rules = q.get("scoring_rules") if isinstance(q.get("scoring_rules"), dict) else {}
    numbers = []
    for option in options:
        # Bound numeric parsing even for a malformed writer response, and don't erase a variable.
        if len(option) > 90 or "=" in option:
            continue
        n = parse_number(plain_math(option))
        if n:
            numbers.append((n.value, n.unit))
    if len(numbers) != len(set(numbers)) and len(set(options)) == len(options):
        # Form, precision and visual representations may themselves be what is tested.
        specific = rules.get("required_form") or re.search(
            r"\b(?:simpl\w+|equivalent|percent|fraction|decimal|precision|round\w*|form|significant)\b",
            str(q.get("question_text") or ""), re.I)
        target = advice if specific or q.get("question_type") == "multi_select" else issues
        target.append(f"{label} has numerically equivalent choices. Check the requested form.")
    single = q.get("question_type") == "multiple_choice"
    answers = [answer] if single else re.split(r"\s*;\s*|\n", str(answer))
    picked = [_selection(options, value) for value in answers]
    if None in picked or len(set(picked)) != len(picked):
        issues.append(f"{label} needs an unambiguous key matching the printed choices. Separate multiple answers with semicolons.")
    elif single:
        positions.append((label, picked[0]))
        if len(numbers) == len(options) and not rules.get("required_form"):
            _check_extreme(q, label, numbers, picked[0], issues)
    reasons = q.get("misconceptions")
    if not isinstance(reasons, list) or len(reasons) != len(options):
        advice.append(f"{label} needs an explanation of what each wrong choice might mean.")
    else:
        wrong = [_text(reason).casefold() for reason in reasons if _text(reason)]
        if (len(set(wrong)) != len(wrong) or not wrong or
                any(bool(_text(reason)) == (i in picked) for i, reason in enumerate(reasons))):
            advice.append(f"{label} should connect each wrong choice to a distinct likely mistake.")
    if any(re.fullmatch(r"(?:all|none) of (?:the )?(?:above|these)[.!]?", o, re.I) for o in options):
        advice.append(f"{label} could use a specific wrong answer in place of all or none of the above.")


def repeated_prompts(content, source):
    """Request a fresh context for reused standalone problems on a parallel form."""
    if content.get("sources") or content.get("passage") or content.get("figures"):
        return []
    previous = {_text(q.get("question_text")) for q in source if isinstance(q, dict)}
    return [f"Question {q.get('question_number')} repeats the original assessment. Use a new problem for this skill."
            for q in content.get("questions") or [] if isinstance(q, dict) and not q.get("visual")
            and q.get("question_text") and _text(q.get("question_text")) in previous]


_TIME_LIMIT = re.compile(
    r"(?:^|(?<=[.!?\n]))\s*"
    r"(?:(?:time(?: allowed| limit)?\s*:\s*|you have\s+)?"
    r"(\d{1,3})\s+(?:min(?:ute)?s?)"
    r"(?:\s+to\s+(?:complete|finish|take)\s+(?:the|this)\s+(?:quiz|assessment|test|exam))?"
    r"|(\d{1,3})[-‐‑]minute\s+(?:quiz|assessment|test|exam))"
    r"(?=\s*(?:[.!?\n]|$))", re.I)


_SPANISH_TIME_LIMIT = re.compile(
    r"(?:^|(?<=[.!?\n]))\s*"
    r"(?:(?:tiempo(?: l[ií]mite| permitido)?|duraci[oó]n (?:del (?:examen|cuestionario)|de la (?:prueba|evaluaci[oó]n)))\s*:\s*"
    r"|(?:tienes|dispones de|(?:prueba|evaluaci[oó]n|examen|cuestionario) de)\s+)?"
    r"(\d{1,3})\s+min(?:utos?)?"
    r"(?:\s+para\s+(?:completar|terminar|hacer)\s+(?:(?:el|este) (?:examen|cuestionario)|"
    r"(?:la|esta) (?:prueba|evaluaci[oó]n)))?(?=\s*(?:[.!?\n]|$))", re.I)


def duration_issue(content, plan):
    """Only explicit whole-assessment directions count. Never infer a limit from an item or section."""
    expected = (plan or {}).get("minutes")
    line = content.get("instructions")
    if type(expected) is int and expected > 0 and isinstance(line, str):
        for match in (m for pattern in (_TIME_LIMIT, _SPANISH_TIME_LIMIT) for m in pattern.finditer(line)):
            printed = int(next(value for value in match.groups() if value))
            if printed != expected:
                return (f"The instructions give {printed} minutes. The assessment plan allows {expected}. "
                        "Correct the time in the instructions and keep the questions and key.")
    return ""


def assess(content: dict, plan: dict, rubric: dict | None = None) -> dict:
    """Check the whole assessment against its snapshot. This does not modify questions or teacher edits."""
    issues, advice = [], []
    skills = {s["name"]: dict(name=s["name"], code=s.get("code"), question_count=0, points=0, questions=[])
              for s in (plan or {}).get("skills") or []}
    from src.lms_agents.tools.quiz_key import teacher_scored
    report = {"issues": issues, "advisories": advice, "coverage": list(skills.values()), "teacher_scored": []}
    if not plan:
        return report
    if conflict := duration_issue(content, plan):
        issues.append(conflict)
    from src.lms_agents.tools.template_renderer import is_reading
    selected_reading = is_reading([s["code"] for s in skills.values() if s["code"]])
    passage = content.get("passage")
    if isinstance(passage, dict):
        passage = passage.get("text")
    if selected_reading and not (_text(passage) or content.get("sources")):
        issues.append("The selected reading goal needs a passage or source students can read.")
    boxes = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
    frame = boxes.get("cer_frame") or {}
    if not isinstance(frame, dict) or not (frame.get("question") or frame.get("claim_starter")):
        frame = None
    by_code = {s["code"]: s for s in skills.values() if s["code"]
               and sum(row["code"] == s["code"] for row in skills.values()) == 1}
    entries = (rubric or {}).get("answer_key") or []
    key = {str(item.get("question_number")): item for item in entries if isinstance(item, dict)}
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    if len(questions) != plan.get("question_count"):
        issues.append(f"The plan calls for {plan.get('question_count')} questions. This draft has {len(questions)}.")
    positions, demand, types, patterns, stems, answers = [], Counter(), Counter(), {}, {}, []
    total = 0
    for index, q in enumerate(questions, 1):
        number = q.get("question_number", index)
        label = f"Question {number}"
        if teacher_scored(q):
            report["teacher_scored"].append(number)
        item = key.get(str(number), {})
        points = item.get("points", q.get("points", 1))
        if type(points) not in (int, float) or not 1 <= points <= 500 or int(points) != points:
            issues.append(f"{label} needs positive whole points.")
            points = 0
        total += points
        skill = skills.get(_text(q.get("skill")))
        if not skill and not q.get("skill"):
            skill = by_code.get(_text(q.get("standard_code")))
            if not skill and len(skills) == 1:
                skill = next(iter(skills.values()))
        if skill:
            skill["questions"].append(number)
            skill["question_count"] += 1
            skill["points"] += points
            if skill["code"] and skill["code"] != q.get("standard_code"):
                issues.append(f"{label} needs the selected standard {skill['code']}.")
        else:
            issues.append(f"{label} must name its primary skill from the plan.")
        kind = _text(q.get("question_type"))
        types[kind] += 1
        if kind not in get_args(Format):
            issues.append(f"{label} needs a valid response format.")
        elif plan.get("formats") and kind not in plan["formats"]:
            issues.append(f"{label} uses a format outside the teacher's selection.")
        if kind in ("performance", "open_response") and not q.get("criteria"):
            issues.append(f"{label} needs observable scoring criteria for its {int(points)} points.")
        answer = item.get("correct_answer", q.get("answer"))
        if kind in ("multiple_choice", "multi_select"):
            _review_choices(q, label, answer, positions, issues, advice)
        demand[_text(q.get("reasoning"))] += 1
        stem = _text(q.get("question_text")).casefold()
        if not frame and re.search(r"\b(?:use|complete|fill in)\s+(?:the |this )?(?:cer |writing |response |"
                                   r"claim[, /-]+evidence[, /-]+(?:and )?reasoning )?frame (?:below|above)\b", stem):
            issues.append(f"{label} refers to a missing response frame.")
        if q.get("question_type") in ("multiple_choice", "multi_select") and re.search(
                r"\b(?:explain (?:your|why you)|show your (?:work|reasoning)|justify your)\b", stem):
            advice.append(f"{label} asks for a written reason as well as a choice. Check how both will be scored.")
        visual = q.get("visual")
        # Text options are stored as a visual too. Include number swaps in
        # standalone stems, while allowing distinct pictures or listening cues
        # to reuse a direction. One reminder per repeated pattern is enough.
        text_choices = (isinstance(visual, dict) and visual.get("type") in ("picture_choice", "picture_options")
                        and visual.get("words") and not (passage or content.get("sources") or content.get("figures"))
                        and re.search(r"\b\d+\b", stem))
        if (not visual or text_choices) and not q.get("teacher_cue") and len(stem.split()) >= 5:
            signature = re.sub(r"\b\d+(?:[./]\d+)?\b", "#", stem)
            if patterns.get(signature):
                advice.append(f"{label} closely repeats {patterns[signature]}. Check that repeated practice is intended.")
            patterns[signature] = None if signature in patterns else label
        stems[label] = stem
        phrase = _text(answer).casefold().strip(".")
        if len(phrase) >= 15 and len(phrase.split()) >= 3:
            answers.append((label, phrase))

    if total != plan.get("total_points"):
        issues.append(f"The questions add to {total} points. The plan calls for {plan.get('total_points')}.")
    for wanted in plan.get("skills") or []:
        actual = skills[wanted["name"]]
        if actual["question_count"] != wanted["question_count"] or actual["points"] != wanted["points"]:
            issues.append(f"{wanted['name']} needs {wanted['question_count']} questions worth {wanted['points']} points. "
                          f"Found {actual['question_count']} worth {actual['points']}.")
    for fmt, wanted in (plan.get("format_counts") or {}).items():
        if types[fmt] != wanted:
            issues.append(f"The plan needs {wanted} {fmt.replace('_', ' ')} questions. Found {types[fmt]}.")
    if len(positions) >= 3 and len({position for _, position in positions}) == 1:
        advice.append("Every single-choice answer is in the same position. Check for an unintended pattern.")
    if len(types) == 1 and len(questions) >= 5 and not (plan.get("formats") or plan.get("format_counts")):
        advice.append("Every question uses one format. Consider a different way to demonstrate the skill.")
    if len(questions) >= 3 and not (demand["apply"] or demand["reason"]):
        advice.append("Check whether a student has to apply the skill beyond recalling facts.")
    elif plan.get("purpose") in ("unit_test", "exam") and not demand["reason"]:
        advice.append("Consider asking students to justify a decision or explain an unfamiliar example.")
    for label, phrase in answers:
        clue = next((other for other, stem in stems.items() if other != label and phrase in stem), None)
        if clue:
            advice.append(f"{clue} repeats the answer to {label}. Check for an unintended clue.")
    return report
