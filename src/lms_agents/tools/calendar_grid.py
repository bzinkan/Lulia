"""A teacher's month-grid planner, read by code (Phase 80). No model, no network.

Teachers keep their year as a Google Doc of month tables: a row of dates, then
rows of what happens on each date ("Mod 4 L1", "Add & subtract decimals", "No
School", "Thanksgiving Day"). Drive exports it as markdown: a bold month label
("**November 2026**") and a table whose date rows are bold numbers. This module
turns that into date -> the words in that day's box, then into days off for the
Calendar and dated lessons for the class's pacing map. Tables that are not month
grids come back as plain rows, for a pacing table inside a Doc.
"""
from __future__ import annotations

import re
from datetime import date

MONTHS = {name: index for index, name in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"), start=1)}
MONTH_LABEL = re.compile(r"^[#*\s]*(" + "|".join(MONTHS) + r")\s+(20\d{2})[*\s]*$", re.I)
WEEKDAY = re.compile(r"^(sun|mon|tue|wed|thu|fri|sat)", re.I)
DAY_NUMBER = re.compile(r"^\**\s*(\d{1,2})\s*\**$")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
ESCAPE = re.compile(r"\\([#*_\[\]()|&\-.!])")

DAY_OFF = (
    ("professional_development", re.compile(
        r"\b(pd|p\.d\.|professional development|in-?service|teacher (work|planning) ?day|records day)\b", re.I)),
    ("half_day", re.compile(r"\b(half day|early (release|dismissal))\b", re.I)),
    ("break", re.compile(r"\b(break|vacation|recess)\b", re.I)),
    ("holiday", re.compile(
        r"\b(holiday|labor day|thanksgiving|christmas|new year'?s|m\.? ?l\.? ?k|martin luther king|m l king|"
        r"presidents'? day|memorial day|good friday|easter|veterans'? day|columbus day|juneteenth|independence day)\b",
        re.I)),
    ("no_school", re.compile(r"\b(no school|no classes|school closed|closed|calamity|snow day)\b", re.I)),
)
# A line that is a test, not one that mentions one: "test", "Test Mod 3", "Unit 2 quiz";
# never "Quiz quiz trade", "Go over math test" or "Test corrections".
_UNIT_REF = r"(?:mod(?:ule)?|unit|ch(?:apter)?)\.?\s*\d+"
ASSESSMENT = re.compile(
    rf"^(?:{_UNIT_REF}\s+)?(?:test|quiz|exam|assessment|check ?point)(?:\s+(?:on\s+)?{_UNIT_REF})?$", re.I)
MODULE = re.compile(r"\b(?:mod(?:ule)?\.?\s*(\d{1,2})|m(\d{1,2})\s*l\d)", re.I)


def clean_cell(text: str) -> str:
    text = LINK.sub(r"\1", text)
    text = ESCAPE.sub(r"\1", text)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = text.replace("**", "").replace("__", "")
    return " ".join(text.split()).strip(" *")


def _cells(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", inner)]


def markdown_tables(text: str) -> list[dict]:
    """Each table with the month label just above it (or None) and its rows of cells.
    A cell broken across two lines by the export is joined back to its row."""
    tables, label, current, pending = [], None, None, ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if current is not None and pending:
            pending += " " + line.strip()
            if pending.count("|") >= current["width"] + 1:
                current["rows"].append(_cells(pending))
                pending = ""
            continue
        stripped = line.strip()
        if stripped.startswith("|"):
            if current is None:
                current = {"label": label, "rows": [], "width": max(1, stripped.count("|") - 1)}
                tables.append(current)
            if re.fullmatch(r"\|?(\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*\|?", stripped):
                continue
            if stripped.count("|") < current["width"] + 1:
                pending = stripped
                continue
            current["rows"].append(_cells(stripped))
            continue
        if current is not None and not stripped:
            continue
        current = None
        if match := MONTH_LABEL.match(stripped):
            label = (MONTHS[match.group(1).lower()], int(match.group(2)))
    return tables


def _shift(year: int, month: int, by: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + by
    return index // 12, index % 12 + 1


def is_month_grid(table: dict) -> bool:
    """A table under a month label whose first row names at least five weekdays."""
    if not table["label"] or not table["rows"]:
        return False
    header = [clean_cell(cell) for cell in table["rows"][0]]
    return sum(bool(WEEKDAY.match(cell)) for cell in header) >= 5


def plain_tables(text: str) -> list[dict]:
    """The tables that are not month grids, such as a pacing table inside a Doc."""
    return [table for table in markdown_tables(text) if not is_month_grid(table) and len(table["rows"]) >= 2]


def calendar_days(text: str) -> dict[date, list[str]]:
    """date -> the words written in that day's box, from every month-grid table.

    A date row is all day numbers; the rows under it hold that week's words. Numbers
    before the month's 1 belong to the month before, numbers after its last day to the
    month after.
    """
    days: dict[date, list[str]] = {}
    for table in markdown_tables(text):
        if not is_month_grid(table):
            continue
        month, year = table["label"]
        offset, previous, columns = None, None, []
        for row in table["rows"][1:]:
            numbers = [DAY_NUMBER.match(cell) for cell in row]
            filled = [cell for cell in row if cell.strip()]
            if filled and all(DAY_NUMBER.match(cell) for cell in filled):
                columns = []
                for match in numbers:
                    if not match:
                        columns.append(None)
                        continue
                    day = int(match.group(1))
                    if offset is None:
                        offset = -1 if day > 7 else 0
                    elif previous is not None and day < previous:
                        offset += 1
                    previous = day
                    y, m = _shift(year, month, offset)
                    try:
                        columns.append(date(y, m, day))
                    except ValueError:
                        columns.append(None)
                continue
            for index, cell in enumerate(row):
                words = clean_cell(cell)
                if words and index < len(columns) and columns[index]:
                    box = days.setdefault(columns[index], [])
                    if words not in box:
                        box.append(words)
    return days


def off_line(line: str) -> str | None:
    """The day type when a line of a day's box says school is out ("No School",
    "Winter Break", "Thanksgiving Day", "PD"), else None. A line that says much more
    ("Brain break then L2 practice") is a lesson, not a day off."""
    found = next((day_type for day_type, pattern in DAY_OFF if pattern.search(line)), None)
    if not found:
        return None
    rest = line
    for _, pattern in DAY_OFF:
        rest = pattern.sub(" ", rest)
    return found if len(re.findall(r"[A-Za-z0-9]+", rest)) <= 2 else None


def day_off(words: list[str]) -> tuple[str, str] | None:
    """(day_type, label) when a day's box says school is out, else None."""
    for line in words:
        if day_type := off_line(line):
            return day_type, line[:120]
    return None


def days_off(days: dict[date, list[str]]) -> list[dict]:
    out = []
    for day in sorted(days):
        if day.weekday() >= 5:
            continue
        found = day_off(days[day])
        if found:
            out.append({"date": day.isoformat(), "day_type": found[0], "label": found[1]})
    return out


def dated_pacing(days: dict[date, list[str]]) -> dict | None:
    """The lessons a planner dates, as a pacing draft: one lesson a school day, in the
    module it names (a "Mod 4" / "Module 11" / "M2L1" carries on until the next)."""
    units: list[dict] = []
    module = None
    for day in sorted(days):
        words = days[day]
        for word in words:   # a "Mod 1" written on a Sunday starts the week's module
            if match := MODULE.search(word):
                module = f"Module {match.group(1) or match.group(2)}"
                break
        off = day_off(words)
        if day.weekday() >= 5 or (off and off[0] != "half_day"):
            continue
        words = [word for word in words if not off_line(word)]   # a half day keeps its lesson
        if not words:
            continue
        text = " · ".join(words)
        unit_name = module or f"{day.strftime('%B')} {day.year}"
        if not units or units[-1]["name"] != unit_name:
            units.append({"name": unit_name, "lessons": []})
        units[-1]["lessons"].append({
            "title": text[:160], "objective": text[:600], "periods": 1,
            "target_standards": [], "review_standards": [], "hmh_url": None,
            "kind": "assessment" if any(ASSESSMENT.match(word) for word in words) else "lesson",
            "archived": False, "planned_date": day.isoformat(),
        })
    lessons = sum(len(unit["lessons"]) for unit in units)
    return {"units": units, "errors": []} if lessons >= 3 else None


LESSON_NO = re.compile(r"(?<![A-Za-z])L(\d{1,2})\b|\blesson\s*(\d{1,2})\b", re.I)


def _lesson_no(lines: list[str]) -> str | None:
    for line in lines:
        if match := LESSON_NO.search(line):
            return match.group(1) or match.group(2)
    return None


def _letters(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9&]+", text.lower()))


def _day_label(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.strftime('%a')}, {day.strftime('%b')} {day.day}"


def join_lesson_days(units: list[dict]) -> list[dict]:
    """One lesson over every day a calendar gives it (Phase 83). Brian's calendar writes
    "L2 graph polygons" on Wednesday and Thursday: that is one lesson of two days, not
    two lessons. Days join when they are next to each other in the unit and name the
    same lesson number, or when a day without a number repeats the words of the day
    before ("Multiply decimals" after "L2 multiply decimals"). A test or quiz day never
    joins. Each joined lesson keeps all its dates (`planned_dates`) and one period a day.
    """
    out = []
    for unit in units:
        lessons: list[dict] = []
        for lesson in unit.get("lessons", []):
            lines = [part.strip() for part in (lesson.get("title") or "").split(" · ") if part.strip()]
            number = _lesson_no(lines)
            last = lessons[-1] if lessons else None
            joins = (
                last is not None and lesson.get("planned_date") and last["_days"]
                and lesson.get("kind") != "assessment" and last.get("kind") != "assessment"
                and (
                    (number is not None and number == last["_number"])
                    or (number is None and len(_letters(" ".join(lines))) >= 6
                        and _letters(" ".join(lines)) in _letters(" ".join(last["_lines"])))
                )
            )
            if joins:
                last["_days"].append((lesson["planned_date"], lines))
                last["_lines"] += lines
                continue
            lessons.append({**lesson, "_number": number, "_lines": list(lines),
                            "_days": [(lesson["planned_date"], lines)] if lesson.get("planned_date") else []})
        finished = []
        for lesson in lessons:
            days, number = lesson.pop("_days"), lesson.pop("_number")
            lines = lesson.pop("_lines")
            if len(days) > 1:
                code = f"L{number}" if number else None
                named = next((line for line in lines if code and line.upper().startswith(code)
                              and len(line.split()) > 1), None)
                title = named or lesson["title"]
                story = "; ".join(f"{_day_label(day)}: {' · '.join(day_lines)}" for day, day_lines in days)
                lesson.update(
                    title=title[:160], periods=len(days), planned_date=days[0][0],
                    planned_dates=[day for day, _ in days],
                    objective=f"{title}, {len(days)} days in your calendar. {story}"[:600],
                )
            finished.append(lesson)
        out.append({**unit, "lessons": finished})
    return out


MIN_PLANNER_DAYS = 10


def read_planner(text: str) -> dict | None:
    """A month-grid planner's days off and dated lessons, or None when the text holds
    fewer than ``MIN_PLANNER_DAYS`` filled day boxes (then it is not a planner)."""
    days = calendar_days(text)
    if len(days) < MIN_PLANNER_DAYS:
        return None
    return {"days": len(days), "days_off": days_off(days), "pacing": dated_pacing(days)}


def table_csv(table: dict) -> str:
    """A plain (non-calendar) table as CSV text, for the pacing reader."""
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out)
    for row in table["rows"]:
        writer.writerow([clean_cell(cell) for cell in row])
    return out.getvalue()
