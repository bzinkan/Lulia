"""Shared student and teacher visibility for printed materials, Office files and QA."""
from __future__ import annotations

import re


def scaffolds(value, teacher: bool) -> dict:
    """Omit marked boxes and nested entries before any template selects examples."""
    if not isinstance(value, dict):
        return {}
    if teacher:
        return value

    def visible(item):
        return not (isinstance(item, dict) and item.get("teacher_only"))

    def copy_public(item):
        if isinstance(item, dict):
            # A missing or edited privacy flag must never turn a guided key into a student box.
            return {k: copy_public(v) for k, v in item.items() if k != "guided_key" and visible(v)}
        if isinstance(item, list):
            return [copy_public(v) for v in item if visible(v)]
        return item

    return copy_public(value) if visible(value) else {}


def quiz_table(content: dict, teacher: bool) -> tuple[list, set[int]]:
    """Keep every cell intact. A reference can also appear beside selected questions."""
    from src.lms_agents.tools.lesson_collection import table_rows

    visual = content.get("reference_visual")
    if (not isinstance(visual, dict) or visual.get("type") != "data_table"
            or (visual.get("teacher_only") and not teacher) or not isinstance(visual.get("rows"), list)):
        return [], set()
    record = table_rows([visual.get("headers"), *visual["rows"]])
    if not record:
        return [], set()
    repeat = visual.get("repeat_with_questions")
    numbers = {n for n in repeat if type(n) is int and n > 0} if isinstance(repeat, list) else set()
    return record, numbers


def minutes(content: dict) -> int | None:
    value = content.get("minutes")
    return value if type(value) is int and 1 <= value <= 240 else None


def duration_label(content: dict) -> str:
    value = minutes(content)
    if not value or re.search(rf"\b{value}[\s-]*min(?:ute)?s?\b", str(content.get("instructions")), re.I):
        return ""
    return f"{value} minute" if value == 1 else f"{value} minutes"


def _measurement_table(sc):
    """Recognize a complete, aligned length/width record in a legacy guide."""
    from src.lms_agents.tools import lesson_collection, rectangle_plate

    for key, text in sc.items():
        if not key.endswith(("_record", "_table")) or not isinstance(text, str):
            continue
        rows = [re.split(r"(?:\s*\|\s*| {2,}|\t+)", line.strip().strip("|").strip())
                for line in text.splitlines() if line.strip()]
        if rows and len(rows[0]) == 1:
            rows = rows[1:]
        record = lesson_collection.table_rows(rows)
        if record and rectangle_plate.dimensions({"record": record}):
            return record
    return []


def _text_example(text, record):
    """Replace a typed border only when its explicit givens match an entire named record."""
    from src.lms_agents.tools import rectangle_grid

    example = {"problem": text, "steps": []}
    lines = text.splitlines()
    border = [i for i, line in enumerate(lines) if re.search(r"[\u2500-\u257f]", line)]
    if not record or len(border) < 2:
        return example
    start, end = border[0], border[-1]
    if start and re.fullmatch(r"\s*\d+\s*m\s*", lines[start - 1]):
        start -= 1
    if not all(re.fullmatch(r"[\s\d.m●\u2500-\u257f]+", line) for line in lines[start:end + 1]):
        return example
    for name, first, second in record[1:]:
        if lines[0].strip().rstrip(".") != f"{name}: {record[0][1]}: {first}; {record[0][2]}: {second}":
            continue
        question = {"visual": {"type": "rectangle_grid", "name": name}}
        rectangle_grid.bind({"record": record}, {"questions": [question]})
        if rectangle_grid.describe(question["visual"]):
            return {"problem": " ".join(lines[:start]), "visual": question["visual"],
                    "steps": [s for s in lines[end + 1:] if s.strip()]}
    return example


def guided_answers(value) -> list[str]:
    """Validate the entire private key against the exact visible organizer or reject it as stale."""
    if not isinstance(value, dict) or value.get("teacher_only"):
        return []
    key = value.get("guided_key")
    organizer = value.get("graphic_organizer")
    if (not isinstance(key, dict) or key.get("teacher_only") is not True
            or not isinstance(organizer, dict) or organizer.get("teacher_only")):
        return []
    steps, answers = organizer.get("steps"), key.get("answers")
    if (not isinstance(steps, list) or not steps or key.get("prompts") != steps
            or not isinstance(answers, list) or len(answers) != len(steps)):
        return []
    for step, answer in zip(steps, answers):
        if (not isinstance(step, str) or not re.fullmatch(r"[^_]*____[^_]*", step)
                or not isinstance(answer, str) or not 1 <= len(answer) <= 80 or not answer.isprintable()
                or not any(c.isalnum() for c in answer) or re.search(r"[<>\\{}\[\]_|`]", answer)):
            return []
    return [answer.strip() for answer in answers]


def study_scaffolds(value, teacher: bool) -> dict:
    """Normalize older single-text study boxes without iterating a sentence as a list."""
    sc = dict(scaffolds(value, teacher is True))
    sc.pop("guided_key", None)
    if teacher is True and (answers := guided_answers(value)):
        organizer = sc["graphic_organizer"]
        # Replace both containers. A key preview must not change a later student render or the saved prompts.
        steps = [prompt.replace("____", answer) for prompt, answer in zip(organizer["steps"], answers)]
        sc["graphic_organizer"] = {**organizer, "steps": steps}
    sc.pop("record_table", None)
    record = _measurement_table(sc)
    if record:
        sc["record_table"] = {"type": "data_table", "headers": record[0], "rows": record[1:]}
    for key in ("vocabulary_box", "worked_examples"):
        if isinstance(sc.get(key), str):
            sc[key] = [sc[key]] if key == "vocabulary_box" else [_text_example(sc[key], record)]
        elif not isinstance(sc.get(key), list):
            sc[key] = []
    if isinstance(sc.get("worked_example"), str) and sc["worked_example"].strip():
        sc["worked_examples"] = [_text_example(sc.pop("worked_example"), record), *sc["worked_examples"]]
    if isinstance(sc.get("graphic_organizer"), str):
        sc["graphic_organizer"] = {"title": "Guided notes", "steps": sc["graphic_organizer"].splitlines()}
    return sc
