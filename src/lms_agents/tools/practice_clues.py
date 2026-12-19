"""Compare help students can read with the work they are asked to do.

Keep the teacher's data and model responses intact. Only unambiguous matches
become fixed defects. The independent judge checks paraphrases and context.
"""
from __future__ import annotations

from copy import deepcopy
import re


def writer_block(template):
    if template == "task_cards":
        return ("- Each task card stands alone. Do not put another card's solution on a card. "
                "The card template prints no help boxes. Omit scaffolds for this template.\n")
    if template not in ("worksheet", "study_guide", "homework_packet", "quiz_test"):
        return ""
    return ("- Plan the independent questions first. Check each direction, worked step, answer in an example, "
            "organizer and sentence starter against EVERY practice answer. Teach the method with a different "
            "problem. Reversing a sum or asking for fewer instead of more still gives the same result. "
            "For a fixed record use a different pair of rows or model one unassessed step such as locating "
            "a heading. Keep the approved data unchanged. Leave both compared labels blank when students "
            "choose which is larger. Put completed response frames only in cer_frame.exemplar on the key.\n")


def student_view(view: dict, order: dict, content: dict) -> dict:
    """Match the actual print template before asking either checker about visible help."""
    template = order.get("output_template_id") or "worksheet"
    boxes = view.get("boxes_on_the_page")
    if not boxes:
        return view
    page = dict(view)
    shown = dict(boxes)
    if template == "task_cards":
        # render_task_cards prints only directions, passage, stems and visuals.
        page.pop("boxes_on_the_page")
        return page
    if template == "study_guide":
        shown.pop("cer_frame", None)
    elif template in ("worksheet", "homework_packet", "quiz_test"):
        shown.pop("worked_examples", None)
        if template == "worksheet":
            from src.lms_agents.tools import sheet_looks as looks
            from src.lms_agents.tools.template_renderer import organizer_wants_lines
            organizer = shown.get("graphic_organizer") or {}
            token = looks.activate(looks.meta_from(order), looks.base_theme(order.get("design_theme", "retro_earth")))
            try:
                asks = isinstance(organizer, dict) and organizer_wants_lines(organizer.get("steps"))
                shown = looks.student_view({"scaffolds": shown, "student_sees": content.get("student_sees")},
                                           asks)["scaffolds"]
                teacher_only = {k: v for k, v in boxes.items() if k not in shown and k != "worked_examples"}
                if teacher_only:
                    page["boxes_on_the_key_only"] = teacher_only
            finally:
                looks.deactivate(token)
    else:
        return view
    if shown:
        page["boxes_on_the_page"] = shown
    else:
        page.pop("boxes_on_the_page")
    return page


def _help(view):
    # Do not search a visual's underlying data, key exemplar or a vocabulary definition.
    for field in ("instructions", "student_intro"):
        value = view.get(field)
        if isinstance(value, dict):
            value = value.get("text")
        if isinstance(value, str) and value:
            yield field, value
    visible = {
        "worked_example": ("problem", "steps", "answer"),
        "worked_examples": ("problem", "steps", "answer"),
        "graphic_organizer": ("title", "steps"),
        "cer_frame": ("question", "claim_starter", "evidence_starter", "reasoning_starter"),
    }
    for field, value in (view.get("boxes_on_the_page") or {}).items():
        for item in value if isinstance(value, list) else [value]:
            if field == "self_check_prompt" and isinstance(item, str):
                yield field, item
            if not isinstance(item, dict):
                continue
            if field in ("worked_example", "worked_examples") and not (item.get("problem") or item.get("steps")):
                continue
            if field == "graphic_organizer" and not item.get("steps"):
                continue
            if field == "cer_frame" and not (item.get("question") or item.get("claim_starter")):
                continue
            if field in ("worked_example", "worked_examples"):
                if worked := _numeric_solution(item.get("problem"), item.get("answer")):
                    yield field, worked
            for name in visible.get(field, ()):
                part = item.get(name)
                for text in part if isinstance(part, list) else [part]:
                    if isinstance(text, str) and text:
                        yield field, text


# Compare both operands AND the result. Equal answers alone say nothing about the task.
_EXPRESSION = r"\d{1,8}(?:\s*[+×*−÷-]\s*\d{1,8}){1,7}"
_EQUATION = re.compile(rf"(?<![\w./−-])({_EXPRESSION})\s*=\s*(\d{{1,8}})\b(?![./]\d)")


def _numeric_solution(stem, key):
    """Some templates split the expression and numeric response across two fields."""
    problem = re.fullmatch(rf"\s*(?:(?:compute|calculate|solve|what is|find)\s*:?\s+)?"
                           rf"({_EXPRESSION})\s*(?:=\s*)?[_?.]*\s*", str(stem), re.I)
    result = re.fullmatch(r"\s*(\d{1,8})[.]?\s*", str(key))
    return f"{problem[1]} = {result[1]}" if problem and result else ""


def _equations(text):
    for left, result in _EQUATION.findall(text):
        operators = set(re.findall(r"[+*÷-]", left.replace("×", "*").replace("−", "-")))
        if len(operators) == 1:
            operator = operators.pop()
            terms = re.findall(r"\d+", left)
            if operator in ("+", "*"):
                terms.sort()
            yield operator, tuple(terms), result


def _comparison(stem, visual, hint):
    """Only compare two rows the question actually asks the learner to order."""
    if not isinstance(visual, dict) or visual.get("type") != "data_table":
        return False
    if not re.search(r"\b(?:more|fewer|less|greater|higher|lower|larger|smaller)\b", stem, re.I):
        return False
    rows = visual.get("rows")
    headers = visual.get("headers")
    if not isinstance(rows, list) or not isinstance(headers, list) or len(headers) != 2:
        return False
    labels = []
    for row in rows:
        if isinstance(row, list) and row and isinstance(row[0], str) and 2 <= len(row[0]) <= 40:
            label = re.escape(row[0])
            if re.search(rf"\b{label}\b", stem, re.I):
                labels.append(label)
    if len(labels) != 2:
        return False
    seeks_order = re.search(r"\b(?:which|who)\b|_{2,}\s+(?:had|has|is|was)\b", stem, re.I)
    for a, b in (labels, labels[::-1]):
        # A question or hypothetical can name either order. Only treat an
        # assertion or filled starter as conclusive without the judge.
        match = re.search(
            rf"(?:^|[.?!\n])\s*(?:(?:so|therefore),?\s+)?{a}\s+(?:had|has|is|was|were|have)\s+(?:(\d+|_+)\s+)?"
            rf"(?:more|fewer|less|greater|higher|lower|larger|smaller)\b[^?.!\n]{{0,48}}\bthan\s+{b}\b"
            rf"(?=[^?.!\n]*(?:[.!\n]|$))", hint, re.I)
        if match and (seeks_order or (match[1] or "").isdigit() and re.search(r"\bhow (?:many|much)\b", stem, re.I)):
            return True
    return False


def _same_example(view, stem, key):
    """A repeated non-numeric question and its completed answer, excluding generic short prompts."""
    def words(text):
        return re.findall(r"[\w'-]+", str(text).casefold())

    if not key or len(words(stem)) < 5:
        return
    boxes = view.get("boxes_on_the_page") or {}
    for field in ("worked_example", "worked_examples"):
        value = boxes.get(field)
        for example in value if isinstance(value, list) else [value]:
            if (isinstance(example, dict) and example.get("answer") and not example.get("visual")
                    and words(example.get("problem")) == words(stem) and words(example["answer"]) == words(key)):
                yield field


def defects(view: dict, template: str) -> list[dict]:
    """Report the location and repair target without copying a student's answer into UI messages."""
    if template not in ("worksheet", "study_guide", "homework_packet", "quiz_test", "task_cards"):
        return []
    help_text = list(_help(view))
    found = []
    for question in view.get("questions") or []:
        stem = str(question.get("question_text") or "")
        answer = str(question.get("key_answer") or "")
        equations = set(_equations(_numeric_solution(stem, answer) or answer)) - set(_equations(stem))
        fields = set() if question.get("visual") else set(_same_example(view, stem, answer))
        for field, text in help_text:
            if equations.intersection(_equations(text)) or _comparison(stem, question.get("visual"), text):
                fields.add(field)
        if fields:
            names = ", ".join(sorted(fields))
            found.append({"question": question.get("question_number"), "kind": "answer_given_away",
                          "severity": "blocking", "repair_fields": sorted(fields),
                          "what": f"The {names.replace('_', ' ')} gives away a practice answer.",
                          "fix": f"Revise {names} only. Demonstrate a different step and leave the result open. "
                                 "Keep the practice questions, key and approved data."})
    return found


def combine(judged, fixed, view):
    """Keep each judge finding. Attach only confirmed, visible fields to a help-only retry."""
    visible = {name for name, _ in _help(view)}
    for d in judged:
        field = d.pop("help_field", None)
        if isinstance(field, str) and field in visible:
            d["repair_fields"] = [field]
    for item in fixed:
        existing = next((d for d in judged if d.get("kind") == "answer_given_away"
                         and d["severity"] == "blocking" and d["question"] == item["question"]), None)
        if existing is None:
            judged.append(item)
        else:
            existing["repair_fields"] = sorted(set(existing.get("repair_fields", []) + item["repair_fields"]))
            existing["fix"] = (existing["fix"] + " " + item["fix"]).strip()
    return judged


def adapted_report(qa: dict, view: dict, template: str) -> dict:
    """A rewritten hint can reveal a result even when all questions stayed the same."""
    found = defects(view, template)
    if not found:
        return qa
    report = deepcopy(qa)
    report["approved"] = False
    report.setdefault("checks", {})["practice_clues"] = {
        "pass": False, "notes": "Review the examples and hints on this support copy before sharing."}
    report["defects"] = list(report.get("defects") or [])
    report["defects"].extend(d for d in found if d not in report["defects"])
    return report


def repair(prior: dict, new: dict, defects: list[dict]) -> dict:
    """On a clue-only retry keep every unaffected item, including requested supports."""
    result = deepcopy(prior)
    for field in {f for d in defects for f in d["repair_fields"]}:
        if field in ("instructions", "student_intro"):
            if new.get(field):
                result[field] = new[field]
        elif isinstance(new.get("scaffolds"), dict) and new["scaffolds"].get(field):
            result.setdefault("scaffolds", {})[field] = new["scaffolds"][field]
    return result
