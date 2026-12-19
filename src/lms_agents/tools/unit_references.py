"""Public dimension tables for a unit's grid tasks. Never derive givens from solutions."""
from __future__ import annotations

import re

from src.lms_agents.tools import lesson_collection, rectangle_grid, rectangle_plate


def approved(order: dict) -> list:
    """Only a unit's reviewed length/width rows, with a unique first-column label."""
    shared = order.get("lesson_collection")
    if (order.get("package_mode") != "unit" or order.get("output_template_id") not in ("worksheet", "homework_packet")
            or not isinstance(shared, dict) or shared.get("teacher_only")):
        return []
    dimensions = rectangle_plate.dimensions(shared)
    if not dimensions:
        return []
    record = lesson_collection.table_fields(shared)["record"]
    if [r[0] for r in record[1:]] != [name for name, _, _ in dimensions[1]]:
        return []
    if order.get("output_template_id") == "homework_packet":
        # Never carry another day's givens across independent lessons.
        sequence = order.get("unit_sequence") or []
        if not isinstance(sequence, (list, tuple)):
            return []
        for day in sequence:
            if not isinstance(day, dict) or day.get("teacher_only") or (
                    day.get("record") and lesson_collection.table_fields(day).get("record") != record):
                return []
    return record


def _matches(value, header, record):
    if not isinstance(value, dict) or value.get("teacher_only") or not isinstance(value.get("rows"), list):
        return False
    supplied = lesson_collection.table_rows([value.get(header), *value["rows"]])
    return [[str(c) for c in r] for r in supplied] == [[str(c) for c in r] for r in record]


def _requests_row(q):
    """Repeat the source when a later task explicitly requires a named lookup."""
    visual = q.get("visual")
    if not isinstance(visual, dict) or visual.get("type") != "rectangle_grid":
        return False
    text = str(q.get("question_text") or "")
    return any(isinstance(name, str) and re.search(rf"(?<!\w){re.escape(name)}['’]s row\b", text, re.I)
               for name in (visual.get("name"), visual.get("compare")))


def _table(order, content, *, enable):
    if not isinstance(order, dict) or not isinstance(content, dict):
        return []
    record = approved(order)
    questions = content.get("questions")
    if not record or not isinstance(questions, list) or not questions or any(not isinstance(q, dict) for q in questions):
        return []
    worksheet = order["output_template_id"] == "worksheet"
    targets = questions
    if worksheet:
        numbers = [q.get("question_number") for q in questions]
        if (numbers[0] != 1 or any(type(n) is not int or n < 1 for n in numbers)
                or len(set(numbers)) != len(numbers)):
            return []
        value = content.get("reference_visual")
        if value is None and enable:
            repeat = [1, *(q["question_number"] for q in questions[1:] if _requests_row(q))]
        elif _matches(value, "headers", record) and value.get("type") == "data_table":
            # Revising the wording of a row lookup must not remove a selected source.
            repeat = value.get("repeat_with_questions")
            if (not isinstance(repeat, list) or not repeat or repeat[0] != 1
                    or any(type(n) is not int or n not in numbers for n in repeat) or len(set(repeat)) != len(repeat)):
                return []
        else:
            return []
        targets = [q for q in questions if q["question_number"] in repeat]
    if any(not isinstance(q, dict) or q.get("teacher_only") or not isinstance(q.get("visual"), dict)
           or q["visual"].get("type") != "rectangle_grid" for q in targets):
        return []
    if rectangle_grid.issue({"record": record}, {"questions": targets}):
        return []
    if worksheet:
        if value is None:
            content["reference_visual"] = dict(type="data_table", headers=record[0], rows=record[1:],
                                               repeat_with_questions=repeat)
        return record
    else:
        sc = content.get("scaffolds", {})
        if not isinstance(sc, dict) or sc.get("teacher_only"):
            return []
        keys = [k for k in sc if isinstance(k, str) and k.endswith(("_record", "_table"))]
        if len(keys) > 1:
            return []
        key = keys[0] if keys else "measurement_record"
        value = sc.get(key)
        if not keys and enable:
            value = {"columns": record[0], "rows": record[1:]}
        if not _matches(value, "columns", record):
            return []
        if enable and "repeat_each_night" not in value:
            value = {**value, "repeat_each_night": True}
            content["scaffolds"] = {**sc, key: value}
        if value.get("repeat_each_night") is not True:
            return []
    return record


def ensure_table(order: dict, content: dict) -> bool:
    """Opt in after validating existing grids. Preserve private, conflicting or explicitly disabled tables."""
    return bool(_table(order, content, enable=True))


def public_table(order: dict, content: dict) -> list:
    """Complete approved rows, if the saved content explicitly requests them."""
    return _table(order, content, enable=False)


def night_rows(record: list, questions: list) -> list:
    """Keep the source order and all named comparison partners on this night's sheet."""
    if not record:
        return []
    names = {q["visual"].get(k) for q in questions for k in ("name", "compare")}
    rows = [r for r in record[1:] if r[0] in names]
    return [record[0], *rows] if rows else []


def packet_scaffolds(content, teacher):
    """A daily vocabulary mapping is a set of explanations, not a list of weekday abbreviations."""
    from src.lms_agents.tools import printed_support
    from src.lms_agents.tools.template_renderer import DAY_LABELS, PACKET_WEEK, packet_night_codes

    sc = printed_support.scaffolds(content.get("scaffolds"), teacher)
    words = sc.get("vocabulary_box")
    if not isinstance(words, dict):
        return sc
    nights = packet_night_codes(content.get("packet_nights"))
    items = [dict(term=DAY_LABELS[PACKET_WEEK.index(day)], definition=words[day].strip())
             for day in nights if isinstance(words.get(day), str) and words[day].strip()]
    return {**sc, "vocabulary_box": items}
