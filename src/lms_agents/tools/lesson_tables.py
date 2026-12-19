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
    if (expected != fields(snapshot) or
            (expected and (not order.get("package_mode") or _text(snapshot.get("day"))[:3] != day))):
        return False

    def series(steps):
        # The earlier work-order shape stores a repeated table only once,
        # on the current lesson. Every distinct source must still be pinned.
        return [(s.get("day"), table) for s in steps if (table := fields(s)) and table != expected]

    sequence = order.get("unit_sequence") or []
    if not sequence and template not in ("quiz_test", "study_guide", "homework_packet"):
        return True
    return series(sequence) == series(lesson_collection.unit_sequence(data, original.get("day"), template))
