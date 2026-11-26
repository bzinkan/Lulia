"""A pacing guide with one row a unit, read by code (Phase 81). No model, no network.

Many teachers' pacing guides list units, not lessons: a unit number, its name, how
many lessons it has, how many days it takes and the month it is taught, with a
note here and there ("Review fraction operations before starting mod 3"). Such a
sheet has no lesson column, so it is not a pacing map. It still says what each of
the teacher's numbered units is called and how big it is: Lulia uses it to name
the "Module 11" a calendar names, and to tell the planner about the unit.
"""
from __future__ import annotations

import csv
import io
import math
import re
from copy import deepcopy

NUMBER_HEADERS = {"unit #", "unit number", "unit no", "unit no.", "unit", "module #", "module", "module number",
                  "mod", "mod #", "chapter", "chapter #", "chapter number", "#"}
NAME_HEADERS = {"unit name", "unit title", "name", "title", "topic", "module name", "module title", "chapter name",
                "chapter title", "unit topic", "module topic"}
LESSON_HEADERS = {"# of lessons", "lessons", "number of lessons", "# lessons", "lesson count", "no. of lessons",
                  "num lessons", "total lessons"}
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")
MONTH_WORD = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\b", re.I)
SCHOOL_YEAR = re.compile(r"^(?:20)?\d{2}\s*[-–/]\s*(?:20)?\d{2}$")
UNIT_NAME = re.compile(r"^(module|mod|unit|chapter)\.?\s*(\d{1,3})$", re.I)
MAX_UNITS = 100


def _key(value: str) -> str:
    return " ".join(str(value or "").strip().strip(":").lower().replace("_", " ").split())


def _first(keys: list[str], names: set[str], skip: set[int] = frozenset()) -> int | None:
    return next((index for index, key in enumerate(keys) if key in names and index not in skip), None)


def _int(text: str) -> int | None:
    match = re.search(r"\d+", text or "")
    return int(match.group()) if match else None


def _clean(text: str) -> str:
    """One line, without a leading '*' or a note's wrapping brackets: "(MAP)" -> "MAP"."""
    text = " ".join(str(text or "").split()).lstrip("* ").strip()
    if text.startswith("(") and text.endswith(")") and text.count("(") == 1:
        text = text[1:-1].strip()
    return text


def read_unit_guide(csv_text: str) -> dict | None:
    """{"label": "Unit", "units": [{number, name, lessons, days, months, notes}]} from a
    sheet whose header names a unit name and a unit number or lesson count, or None.
    Rows keep the sheet's order, which is the teacher's teaching order."""
    rows = list(csv.reader(io.StringIO(csv_text.removeprefix("﻿"))))
    for start, header in enumerate(rows[:10]):
        keys = [_key(cell) for cell in header]
        name_col = _first(keys, NAME_HEADERS)
        if name_col is None:
            continue
        number_col = _first(keys, NUMBER_HEADERS, {name_col})
        lessons_col = _first(keys, LESSON_HEADERS)
        if number_col is not None or lessons_col is not None:
            break
    else:
        return None
    word = keys[number_col] if number_col is not None else keys[name_col]
    label = "Module" if word.startswith("mod") else "Chapter" if word.startswith("chapter") else "Unit"
    used = {name_col, number_col, lessons_col}
    day_cols = sorted((index for index, key in enumerate(keys) if "day" in key and index not in used),
                      key=lambda index: "actual" not in keys[index])
    month_cols = [index for index, key in enumerate(keys)
                  if index not in used and (any(word in key for word in ("date", "month", "when")) or SCHOOL_YEAR.match(key))]
    note_cols = [index for index, key in enumerate(keys) if not key and index not in used]

    units = []
    for row in rows[start + 1:]:
        def cell(index):
            return row[index].strip() if index is not None and index < len(row) else ""
        name = _clean(cell(name_col))[:120]
        if not name or not re.search(r"[A-Za-z]", name):
            continue
        days, notes = None, []
        for index in day_cols:
            text = cell(index)
            if days is None and (value := _int(text)) is not None:
                days = value
            elif text and not re.search(r"\d", text):
                notes.append(_clean(text))
        months = []
        for index in month_cols:
            for match in MONTH_WORD.finditer(cell(index)):
                month = next(m for m in MONTHS if m.startswith(match.group(1).lower()[:3]))
                if month.title() not in months:
                    months.append(month.title())
        notes += [_clean(cell(index)) for index in note_cols if _clean(cell(index))]
        units.append({
            "number": _int(cell(number_col)), "name": name[:1].upper() + name[1:],
            "lessons": _int(cell(lessons_col)), "days": days, "months": months,
            "notes": list(dict.fromkeys(note[:200] for note in notes if note))[:3],
        })
        if len(units) == MAX_UNITS:
            break
    return {"label": label, "units": units} if len(units) >= 3 else None


def full_name(word: str, unit: dict) -> str:
    return f"{word} {unit['number']}: {unit['name']}" if unit.get("number") is not None else unit["name"]


def per_lesson(lessons: int | None, days: int | None) -> str | None:
    """'about 3–4 days a lesson' from a whole unit's lessons and days, or None."""
    if not lessons or not days:
        return None
    low, high = max(1, math.floor(days / lessons)), max(1, math.ceil(days / lessons))
    if low == high:
        return f"about {low} day{'s' if low > 1 else ''} a lesson"
    return f"about {low}–{high} days a lesson"


def describe(unit: dict) -> str:
    """What the guide says about the whole unit, never as one lesson's length (Phase 83):
    'the pacing guide plans 4 lessons in about 14 days for the whole unit, about 3–4 days
    a lesson', plus the guide's notes, for the planner and the teacher."""
    lessons, days = unit.get("lessons"), unit.get("days")
    if lessons and days:
        text = (f"the pacing guide plans {lessons} lessons in about {days} days for the whole unit, "
                f"{per_lesson(lessons, days)}")
    elif lessons:
        text = f"the pacing guide plans {lessons} lessons for the whole unit"
    elif days:
        text = f"the pacing guide plans about {days} days for the whole unit"
    else:
        text = ""
    if unit.get("notes"):
        text = f"{text}. Guide note: {'; '.join(unit['notes'])}" if text else f"Guide note: {'; '.join(unit['notes'])}"
    return text


def tidy_title(title: str, number: int, unit_name: str | None) -> str:
    """A lesson title without what its unit already says: "Module 11 · Coordinate planes
    · L1" under "Module 11: Coordinate planes" is "L1" (Phase 82). A title that is only
    the unit's own words is kept as it is."""
    module = re.compile(rf"^(?:module|mod|unit|chapter)\.?\s*{number}\b\s*[:·\-–]?\s*", re.I)
    kept = []
    for part in (piece.strip() for piece in title.split(" · ")):
        part = module.sub("", part).strip()
        if part and not (unit_name and part.casefold() == unit_name.casefold()):
            kept.append(part)
    return " · ".join(kept)[:160] if kept else title


def name_units(units: list[dict], guide: dict | None) -> list[dict]:
    """Pacing units named only "Module 11" get the guide's name for unit 11, and each of
    their lessons gets the unit's size and notes in its objective; their lesson titles
    lose the words the unit's name already says. Returns a copy."""
    units = deepcopy(units)
    by_number = {unit["number"]: unit for unit in (guide or {}).get("units", []) if unit.get("number") is not None}
    for unit in units:
        match = UNIT_NAME.match(unit.get("name") or "")
        if not match:
            continue
        number = int(match.group(2))
        found = by_number.get(number)
        for lesson in unit.get("lessons", []):
            lesson["title"] = tidy_title(lesson.get("title") or "", number, found and found["name"])
        if not found:
            continue
        word = "Module" if match.group(1).lower().startswith("mod") else match.group(1).title()
        unit["name"] = full_name(word, found)[:160]
        about = describe(found)
        for lesson in unit.get("lessons", []):
            objective = (lesson.get("objective") or lesson.get("title") or "").rstrip(". ")
            if lesson.get("periods", 1) == 1 and lesson.get("planned_date"):
                objective += ", planned for 1 day"
            lesson["objective"] = (f"{objective}. In {unit['name']}, {about}." if about
                                   else f"{objective}. {unit['name']}.")[:600]
    return units
