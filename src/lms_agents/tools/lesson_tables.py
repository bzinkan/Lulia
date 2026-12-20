"""Check recognizable data_table observations against a package's approved records.

Only compare columns that identify both the source's first column and a measured
value. A chart of derived totals, a graphic organizer or a different dataset is
not necessarily a copy of the observation table.
"""
from __future__ import annotations

from decimal import Decimal
import re

from src.lms_agents.tools import lesson_collection


_DAYS = {day: day[:3] for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")}
_DAYS.update({key: key for key in _DAYS.values()})
_DAYS.update(tues="tue", thur="thu", thurs="thu")
_DAY_HEADINGS = {"day", "morning", "day of week", "weekday", "observation day"}
_SIGHTINGS = {"sightings", "sighting count", "number of sightings", "butterfly sightings",
              "number of butterfly sightings", "butterfly sighting count"}


def _text(value):
    return " ".join(str(value).casefold().split())


def _header(value):
    name = _text(value)
    if name in _DAY_HEADINGS:
        return "day"
    # A board guide can point to a column and individual cells with an arrow.
    return "sightings" if name.removeprefix("↑ ") in _SIGHTINGS else name


def _cell(value, heading):
    text = _text(value)
    if heading == "day":
        return _DAYS.get(text.rstrip("."), text)
    if heading == "sightings":
        text = re.sub(r"\s+(?:butterfly )?sightings?$", "", text.removeprefix("↑ "))
    if len(text) <= 56 and re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        return Decimal(text)
    return text


def _agrees(table, record):
    """True for a supported subset, False for a contradiction, None for insufficient overlap."""
    headers = table.get("headers")
    rows = table.get("rows")
    if (not isinstance(headers, list) or not all(isinstance(h, str) for h in headers)
            or not isinstance(rows, list) or not rows):
        return None
    target = [_header(h) for h in headers]
    source = [_header(h) for h in record[0]]
    if source[0] not in target or len(set(source)) != len(source) or len(set(target)) != len(target):
        return None
    columns = [(i, target.index(h)) for i, h in enumerate(source) if h in target]
    if len(columns) < 2:
        return None
    expected = {_cell(row[0], source[0]): row for row in record[1:]}
    if len(expected) != len(record) - 1:
        return None  # the first column does not uniquely identify a row
    matched = False
    for row in rows:
        if isinstance(row, dict):
            row = [row.get(h, "") for h in headers]
        if not isinstance(row, list) or len(row) != len(headers):
            continue
        label = _cell(row[columns[0][1]], source[0])
        if label not in expected:
            # An extra weekday on an observation table invents a reading.
            # Totals, answer blanks and other row types do not imply one.
            if source[0] == "day" and label in _DAYS and expected.keys() <= _DAYS.keys():
                return False
            continue
        for original, shown in columns[1:]:
            if row[shown] is None or re.fullmatch(r"[_?–—\s]*", str(row[shown])):
                continue
            if _cell(row[shown], source[original]) != _cell(expected[label][original], source[original]):
                return False
            matched = True
    return True if matched else None


def _tables(value):
    if isinstance(value, dict):
        if value.get("type") == "data_table":
            yield value
        else:
            for child in value.values():
                yield from _tables(child)
    elif isinstance(value, list):
        for child in value:
            yield from _tables(child)


def quiz_reference(order, content, prior=None):
    """Normalize an explicitly requested shared quiz table before grading and print.

    Use only the approved record, never a model's new rows or a private table.
    A revision cannot silently remove a verified shared reference.
    """
    if order.get("package_mode") != "unit" or order.get("output_template_id") != "quiz_test":
        return
    record = lesson_collection.table_fields(order.get("lesson_collection")).get("record")
    if not record:
        return
    visual = prior.get("reference_visual") if isinstance(prior, dict) else None
    if visual is None:
        visual = content.get("reference_visual")
    if visual is None:
        visual = content.get("shared_visual")
    if (not isinstance(visual, dict) or visual.get("type") != "data_table"
            or visual.get("teacher_only") or not isinstance(visual.get("rows"), list)):
        return
    rows = lesson_collection.table_rows([visual.get("headers"), *visual["rows"]])
    if not rows or [[str(v) for v in row] for row in rows] != [[str(v) for v in row] for row in record]:
        return
    repeat = visual.get("repeat_with_questions")
    count = len(content.get("questions") or []) if isinstance(content.get("questions"), list) else 0
    valid = sorted({n for n in repeat if type(n) is int and 1 <= n <= count}) if isinstance(repeat, list) else []
    content["reference_visual"] = dict(type="data_table", headers=record[0], rows=record[1:],
                                       repeat_with_questions=valid)
    if content.get("shared_visual") is visual:
        content.pop("shared_visual")


def repair_response_chart(order, prior, proposed, targets, blockers):
    """Permit a chart repair from another question without releasing its stem or answer."""
    if (not targets or not isinstance(prior, dict) or order.get("package_mode") != "unit"
            or order.get("output_template_id") != "worksheet"
            or order.get("delivery") or not any(d.get("kind") == "cannot_answer" and
                re.search(r"\b(?:chart|table|rows?)\b", str(d.get("fix") or ""), re.I) for d in blockers)):
        return prior
    record = lesson_collection.table_fields(order.get("lesson_collection")).get("record")
    if not record or not all(isinstance(row[0], str) for row in record):
        return prior
    old, new = prior.get("questions"), proposed.get("questions")
    if not isinstance(old, list) or not isinstance(new, list) or len(old) != len(new):
        return prior
    labels = [row[0] for row in record[1:]]
    if len(set(labels)) != len(labels):
        return prior
    changes = []
    for i, (before, after) in enumerate(zip(old, new), 1):
        if (not isinstance(before, dict) or not isinstance(after, dict)
                or before.get("question_number") != i or after.get("question_number") != i):
            return prior
        if i in targets:
            continue
        table, updated = before.get("visual"), after.get("visual")
        if (not isinstance(table, dict) or table.get("type") != "data_table" or table.get("teacher_only")
                or not isinstance(updated, dict) or updated.get("type") != "data_table" or updated.get("teacher_only")):
            continue
        headers = table.get("headers")
        if (not isinstance(headers, list) or not 2 <= len(headers) <= 5 or headers != updated.get("headers")
                or headers[0] != record[0][0]):
            continue
        complete = [[label] + [""] * (len(headers) - 1) for label in labels]
        existing = table.get("rows")
        if (updated.get("rows") != complete or not isinstance(existing, list)
                or not 0 < len(existing) < len(complete) or [row for row in complete if row in existing] != existing):
            continue
        changes.append((i - 1, {**before, "visual": {**table, "rows": complete}}))
    if len(changes) != 1:
        return prior
    questions = list(old)
    index, question = changes[0]
    questions[index] = question
    return {**prior, "questions": questions}


def authoring_issue(order, content):
    """Check new measured-unit drafts before a model is asked to judge them."""
    if not order or order.get("package_mode") != "unit" or not isinstance(content, dict):
        return None
    from src.lms_agents.tools import rectangle_grid
    shared = order.get("lesson_collection")
    kind = order.get("delivery") or order.get("output_template_id")
    return rectangle_grid.authoring_issue(shared, content, kind) or issue(order, content)


def issue(order, content):
    """A cumulative item may use any approved day, but never mix conflicting rows within a table."""
    if not order or not order.get("package_mode"):
        return None
    sources = [order.get("lesson_collection"), *(order.get("unit_sequence") or [])]
    records = []
    for source in sources:
        if not isinstance(source, dict) or "record" not in source:
            continue
        if lesson_collection.private_source(source):
            return "The lesson includes a teacher-only table. Select a student-safe source."
        rows = lesson_collection.table_rows(source["record"])
        if not rows:
            return "Review the source table in the approved lesson."
        if rows not in records:
            records.append(rows)
    if records:
        from src.lms_agents.tools import rectangle_grid
        if problem := rectangle_grid.issue(order.get("lesson_collection"), content):
            return problem
        if order.get("output_template_id") == "study_guide":
            from src.lms_agents.tools import printed_support
            guide = printed_support.study_scaffolds(content.get("scaffolds"), True)
            if (table := guide.get("record_table")) and not any(
                    [table["headers"], *table["rows"]] == [[str(v) for v in row] for row in r] for r in records):
                return "The study guide measurements do not match the approved record."
        for index, table in enumerate(_tables(content), 1):
            results = [_agrees(table, record) for record in records]
            if False in results and True not in results:
                return f"Table {index} conflicts with the lesson record. Restore the original row labels and values."
    return None


def matches_plan(order, data, day, template):
    """A stored work order must not substitute a different record for the approved one."""
    fields = lesson_collection.table_fields
    days = data.get("daily_plans") or []
    original = next((d for d in days if d["day"][:3].lower() == day), {})
    expected = fields(original.get("lesson_connections")) if original.get("package_request") else {}
    snapshot = order.get("lesson_collection") or {}
    # Visibility is part of the approval. Check it before deduplicating rows or
    # projecting unit days into the smaller work-order shape.
    sequence = order.get("unit_sequence") or []
    if (lesson_collection.private_source(snapshot) or any(map(lesson_collection.private_source, sequence))
            or any(map(lesson_collection.private_table, days))):
        return False
    if (expected != fields(snapshot) or
            (expected and (not order.get("package_mode") or _text(snapshot.get("day"))[:3] != day))):
        return False

    def series(steps):
        # The earlier work-order shape stores a repeated table only once,
        # on the current lesson. Every distinct source must still be pinned.
        return [(s.get("day"), table) for s in steps if (table := fields(s)) and table != expected]

    if not sequence and template not in ("quiz_test", "study_guide", "homework_packet"):
        return True
    return series(sequence) == series(lesson_collection.unit_sequence(data, original.get("day"), template))
