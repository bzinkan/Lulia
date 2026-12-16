"""File saved work against the active class's curriculum without changing the originals."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from src.lms_agents.tools.class_materials import MAX_CHAIN, plain_topic
from src.lms_agents.tools.standards_match import code_key


def class_units(cur: Any, teacher_id: str, class_id: str) -> list[dict]:
    """After ownership is checked, read the same plans as Curriculum, in teaching order."""
    from src.lms_agents.tools import class_pacing, year_plan

    stored = class_pacing._load(cur, class_id)
    kind = year_plan._kind(stored, teacher_id)
    units: dict[str, dict] = {}
    current = None
    if kind != "none":
        for unit in stored["units"]:
            lessons = [lesson for lesson in unit["lessons"] if not lesson.get("archived")]
            if not lessons:
                continue
            key = unit["id"]
            units[key] = {"id": key, "name": unit["name"], "lessons": lessons}
            if not current and any(lesson.get("status") not in ("skipped", "completed") for lesson in lessons):
                current = key

    # A teacher's unit can have three IDs: the curriculum entry, its place in the
    # year, and (once lessons are written) its pacing map entry. Keep one folder.
    calendar_ids = {}
    if kind in ("none", "lulia"):
        for entry in year_plan._units(year_plan._row(cur, class_id)):
            if entry.get("removed"):
                continue
            key = entry.get("map_unit_id") or entry.get("calendar_id") or entry["key"]
            if key not in units and not entry.get("written"):
                units[key] = {"id": key, "name": entry["name"], "lessons": entry.get("lessons") or []}
            if key in units:
                units[key]["codes"] = list(entry.get("codes") or [])
                if entry.get("calendar_id"):
                    calendar_ids[entry["calendar_id"]] = key

    cur.execute(
        """SELECT cc.calendar_id::text AS id, cc.unit_name, cc.standards_scheduled,
                  cc.calendar_id = ci.current_calendar_id AS current_unit, ci.position_source
             FROM curriculum_calendar cc LEFT JOIN class_intelligence ci ON ci.class_id = cc.class_id
            WHERE cc.class_id = %s::uuid
            ORDER BY COALESCE(cc.sort_order, cc.week_number), cc.calendar_id""", (class_id,))
    # Several weeks can name one unit. Only merge by name when the name identifies one folder.
    names = defaultdict(set)
    for key, unit in units.items():
        names[unit["name"].strip().casefold()].add(key)
    for row in cur.fetchall():
        name = (row["unit_name"] or "").strip()
        if not name:
            continue
        same = names[name.casefold()]
        key = calendar_ids.get(row["id"]) or _unique(same) or row["id"]
        same.add(key)
        unit = units.setdefault(key, {"id": key, "name": name, "lessons": []})
        unit.setdefault("calendar_ids", []).append(row["id"])
        unit.setdefault("codes", []).extend(row["standards_scheduled"] or [])
        if row["current_unit"] and (not current or row["position_source"] == "manual_override"):
            current = key
    for key, unit in units.items():
        unit["current"] = key == current
    return list(units.values())


def _unique(ids: set) -> str | None:
    return next(iter(ids)) if len(ids) == 1 else None


def _code(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("code")
    return code_key(value) if isinstance(value, str) else ""


_NUMBER = re.compile(r"\b(module|mod|unit|chapter|topic)\s*#?\s*(\d{1,3})\b", re.I)
_LESSON = re.compile(r"^\s*(?:lesson|les|l)\s*\d+\b", re.I)
_GENERIC = re.compile(
    r"\b(?:the|a|an|lesson|unit|module|week|day|review|practice|assessment|quiz|test|worksheet|slides?|"
    r"study guide|teacher guide|key terms|exit ticket|warm up|game|plan)\b")


def _phrase(text: str) -> str:
    # "Module 11: The Coordinate Plane" and "Coordinate Planes Quiz" share a phrase.
    words = " ".join(re.findall(r"\w+", _LESSON.sub("", _NUMBER.sub("", text)).casefold()))
    words = " ".join(_GENERIC.sub("", words).split())
    return re.sub(r"\b(\w{3,}[^siu\W\d])s\b", r"\1", words)


def _numbers(text: str) -> set[tuple[str, int]]:
    return {("module" if label == "mod" else label, int(number))
            for label, number in _NUMBER.findall(text.casefold())}


class UnitIndex:
    """Resolve only references in this class. Ambiguous text never picks the first unit."""

    def __init__(self, units: list[dict]):
        self.units = [{"id": u["id"], "title": u["name"], "current": u["current"]} for u in units]
        self.by_id = {}
        self.lessons = {}
        self.books = defaultdict(set)
        self.numbers = defaultdict(set)
        self.phrases = defaultdict(lambda: defaultdict(set))
        self.codes = defaultdict(set)
        for unit in units:
            key = unit["id"]
            for ref in [key, *unit.get("calendar_ids", [])]:
                self.by_id[ref] = key
            for number in _numbers(unit["name"]):
                self.numbers[number].add(key)
            self._remember(key, unit["name"], unit_name=True)
            codes = list(unit.get("codes") or [])
            for lesson in unit["lessons"]:
                if lesson.get("id"):
                    self.lessons[lesson["id"]] = key
                book = lesson.get("textbook") or {}
                if book.get("key"):
                    self.books[book["key"]].add(key)
                self._remember(key, lesson.get("title") or "")
                self._remember(key, book.get("title") or "")
                codes.extend(lesson.get("target_standards") or [])
            for value in codes:
                if code := _code(value):
                    self.codes[code].add(key)

    def _remember(self, key: str, text: str, *, unit_name: bool = False) -> None:
        phrase = _phrase(text)
        if any(c.isalpha() for c in phrase) and (unit_name or " " in phrase):
            self.phrases[phrase.split()[0]][phrase].add(key)

    def match(self, *texts: str | None, codes: list | None = None) -> str | None:
        matches = []
        labels = {}
        for text in {t for t in texts if isinstance(t, str) and t}:
            for number in _numbers(text):
                # A review can name another module that isn't in the saved plan yet.
                label, n = number
                if labels.setdefault(label, n) != n:
                    return None
                if number in self.numbers:
                    matches.append(self.numbers[number])
            phrase = _phrase(text)
            for word in set(phrase.split()):
                for alias, ids in self.phrases.get(word, {}).items():
                    if alias == phrase or (" " in alias and f" {alias} " in f" {phrase} "):
                        matches.append(ids)
        # A shared lesson ("Find distance") still fits when a unit name narrows
        # it to one folder. Conflicting or ambiguous words never fall through.
        if matches:
            return _unique(set.intersection(*matches))
        # Only use standards when every code independently names the same single unit.
        if isinstance(codes, list):
            return _unique({_unique(self.codes.get(_code(value), set())) for value in codes})
        return None

    def file_work(self, assignments: list[dict], plans: list[dict], games: list[dict]) -> dict:
        """Day-specific links work even across unit boundaries. A mixed plan or game stays unfiled."""
        filed, days = {}, {}
        for plan in plans:
            plan_id = plan["id"]
            references = [ref for ref in plan["lessons"] or [] if isinstance(ref, dict)]
            if references:
                choices = set()
                for ref in references:
                    key = self.lessons.get(str(ref.get("lesson_id"))) or self.match(ref.get("unit_name"))
                    choices.add(key)
                    if isinstance(ref.get("date"), str):
                        days[plan_id, ref["date"]] = key
                filed[plan_id] = _unique(choices)
            else:
                filed[plan_id] = (self.by_id.get(plan["focus_id"]) or self.match(plan["focus_name"])
                                  or self.match(plan["title"]))

        sheets = {str(row["id"]): row for row in assignments}
        for row in assignments:
            key = _unique(self.books.get(row["book_key"], set()))
            # A warm-up reviews another lesson. Its own topic is more specific than its scheduled day.
            if row["template"] != "warm_up":
                key = key or days.get((row["plan_id"], str(row["assigned_date"]))) or filed.get(row["plan_id"])
            filed[row["id"]] = key

        def sheet(row: dict, depth: int = 0) -> str | None:
            if filed[row["id"]] or depth >= MAX_CHAIN:
                return filed[row["id"]]
            parent = sheets.get(str(row["source_assignment_id"]))
            key = sheet(parent, depth + 1) if parent else None
            if not key:
                key = self.match(row["title"], plain_topic(row["topic"], row["title"]),
                                 row["book_title"], row["terms"], codes=row.get("standards_ids"))
            filed[row["id"]] = key
            return key

        for row in assignments:
            sheet(row)
        for game in games:
            sources = game["sheets"] if isinstance(game["sheets"], list) else []
            choices = {filed[sheets[sid]["id"]] for sid in [*sources, game["assignment_id"]]
                       if isinstance(sid, str) and sid in sheets}
            filed[game["id"]] = _unique(choices) if choices else self.match(game["title"], game["topic"])
        return filed
