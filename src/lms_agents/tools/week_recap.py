"""How a week went, and what that does to the weeks after it (Phase 131).

A calendar dates every lesson, and school does not keep to it: a lesson runs over, a snow day takes one, one is left
out. Next Week started every week on the calendar's dates anyway, so a lesson picked again on Monday was planned as its
first day, the lesson it pushed out began on its second, and nothing after it moved.

The teacher says how each lesson went, once, when Next Week opens on a new week:

- ``done``        taught as planned (a lesson with days still to come is on track);
- ``more``        needs another day, or several;
- ``not_taught``  they did not get to it, so it moves to the next week whole;
- ``drop``        leave it out, or, for a lesson with days still to come, it finished early.

Only the answers are kept (``class_week_recaps``). The pacing map and its dates are never rewritten: the weeks after are
worked out from the calendar and the answers each time (``overlay``), so an answer can be changed, and a Drive re-sync
keeps them. A day the teacher has since added in Drive is not added a second time.

A lesson that moves pushes the ones after it one school day each. An empty school day takes up the push, days off are
passed over, and a dated event (a class party, MAP testing) stays on its day. No model call, and no student data: results
are class averages of approved papers (decision 40).
"""
from __future__ import annotations

import re
from copy import deepcopy
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Optional

OUTCOMES = ("done", "more", "not_taught", "drop")
MAX_MORE_DAYS = 5
LOOK_BACK_WEEKS = 3         # a break of two weeks still finds the week before it
MAX_PUSH_DAYS = 400         # never walk past the end of a school year

# A calendar box that names something the school does on that date. It is not a lesson that can move.
_EVENT = re.compile(
    r"\b(?:party|parties|assembly|field trip|walk[- ]?a[- ]?thon|picture day|conferences?|concert|spirit (?:day|week))\b"
    r"|\bmap[- ]?(?:math|science|reading|test(?:ing)?|growth)\b|\b(?:math|science|reading) map\b", re.I)
_EVENT_AS_WRITTEN = re.compile(r"\bMASS\b")       # "mass" is a science word; a church school writes MASS

_HOW = {"done": "finished", "more": "not finished: the class gets another day on it",
        "not_taught": "not taught: it moved to this week", "drop": "left out"}


class RecapProblem(ValueError):
    """Something the teacher can act on. The message is shown to them."""


# ---------------------------------------------------------------------------
# Dates, with no database
# ---------------------------------------------------------------------------
def lesson_dates(lesson: dict) -> list[str]:
    """Every day a pacing lesson is dated on, in order. Empty for a lesson with no date."""
    dates = lesson.get("planned_dates")
    if dates:
        return list(dates)
    return [lesson["planned_date"]] if lesson.get("planned_date") else []


def redated(text: str, was: list[str], now: list[str]) -> str:
    """A calendar lesson's own words ("2 days in your calendar. Mon, Dec 7: ...") with the days it has now, so the page
    and the planner are not told a date it no longer has."""
    from src.lms_agents.tools.calendar_grid import _day_label
    labels = {_day_label(old): _day_label(new) for old, new in zip(was, now)}
    if labels:
        text = re.sub("|".join(re.escape(label) + r"(?=:)" for label in labels), lambda match: labels[match.group(0)], text)
    return re.sub(r"\d+ days in your calendar", f"{len(now)} day{'s' if len(now) != 1 else ''}", text)


def map_kind(lessons: Iterable[dict]) -> str:
    """``daily`` when a calendar dates every day of a lesson, ``weekly`` when a sheet dates the week a lesson starts,
    ``ordered`` when nothing is dated and lessons follow each other."""
    dated = [lesson for lesson in lessons if lesson.get("planned_date") or lesson.get("planned_dates")]
    if not dated:
        return "ordered"
    if any(lesson.get("planned_dates") for lesson in dated):
        return "daily"
    days = [lesson["planned_date"] for lesson in dated]
    return "daily" if len(set(days)) == len(days) and all(lesson.get("periods", 1) == 1 for lesson in dated) else "weekly"


def days_before(lesson: dict, monday: date) -> int:
    """How many days of a lesson came before the week that starts on ``monday``."""
    start = monday.isoformat()
    if lesson.get("planned_dates"):
        return sum(day < start for day in lesson["planned_dates"])
    if lesson.get("planned_date") and lesson.get("periods", 1) == 1:
        return int(lesson["planned_date"] < start)
    return int(lesson.get("periods_taught") or 0)


def is_event(title: Any) -> bool:
    text = str(title or "")
    return bool(_EVENT.search(text) or _EVENT_AS_WRITTEN.search(text))


def push(by_day: dict[str, str], carried: list[str], start: date, school_day: Callable[[date], bool],
         stays: set[str] = frozenset()) -> dict[str, str]:
    """Put the carried lessons (one id a day) on the first school days from ``start`` and move what was there one
    school day on, until an empty school day takes up the move."""
    waiting, out, day = list(carried), dict(by_day), start
    for _ in range(MAX_PUSH_DAYS):
        if not waiting:
            break
        key = day.isoformat()
        own = by_day.get(key)
        if own is None or own not in stays:
            if day.weekday() < 5 and school_day(day):
                if own is not None:
                    waiting.append(own)
                out[key] = waiting.pop(0)
            elif own is not None:
                waiting.append(own)         # its day is a day off now, so it moves with the rest
                out.pop(key, None)
        day += timedelta(days=1)
    return out


def _lesson_key(unit_name: Any, title: Any) -> str:
    from src.lms_agents.tools.lesson_standards import lesson_key
    return lesson_key(unit_name, title)


def _active(units: list[dict]) -> list[tuple[dict, dict]]:
    return [(unit, lesson) for unit in units for lesson in unit.get("lessons") or [] if not lesson.get("archived")]


def overlay(units: list[dict], recaps: list[dict], school_day: Callable[[date], bool],
            lengths: Optional[list[dict]] = None, own: Iterable[str] = ()) -> list[dict]:
    """The map's units as the teacher's answers leave them, then off the days the class keeps for the teacher's own plans
    (Phase 169, ``own``: iso dates, which ``school_day`` already counts as off), then with the lengths the teacher gave
    lessons when planning ahead (Phase 145, ``plan_ahead.apply_lengths``). The units given are not changed."""
    units = deepcopy(units)
    pairs = _active(units)
    lessons = {lesson["id"]: lesson for _, lesson in pairs}
    by_words = {_lesson_key(unit.get("name"), lesson.get("title")): lesson for unit, lesson in pairs} if recaps else {}
    for lesson in lessons.values():
        lesson["base_periods"] = lesson.get("periods", 1)
    kind = map_kind(lessons.values())
    recaps = sorted(recaps, key=lambda recap: recap["week_start"])

    def lesson_of(answer: dict) -> Optional[dict]:
        # By its id, else by its words: a Drive re-sync gives a lesson it had to re-read a new id.
        return lessons.get(answer.get("lesson_id")) or by_words.get(_lesson_key(answer.get("unit"), answer.get("title")))

    if kind == "daily":
        _overlay_daily(lessons, recaps, lesson_of, school_day)
        if own:
            _off_own_days(lessons, own, school_day)
    else:
        _overlay_ordered(recaps, lesson_of, school_day, weekly=kind == "weekly")
    if lengths:
        from src.lms_agents.tools.plan_ahead import apply_lengths
        apply_lengths(units, lengths, school_day)
    return units


def _overlay_daily(lessons: dict[str, dict], recaps: list[dict], lesson_of, school_day) -> None:
    calendar = {key: lesson_dates(lesson) for key, lesson in lessons.items()}
    dates = {key: list(days) for key, days in calendar.items()}
    stays = {key for key, lesson in lessons.items() if is_event(lesson.get("title"))}
    for recap in recaps:
        monday, after = recap["week_start"].isoformat(), (recap["week_start"] + timedelta(days=7)).isoformat()
        carried: list[str] = []
        for answer in recap.get("answers") or []:
            lesson = lesson_of(answer)
            if lesson is None:
                continue
            key = lesson["id"]
            earlier = [day for day in dates[key] if day < monday]
            later = [day for day in dates[key] if day >= after]
            taught, need = list(answer.get("taught") or []), 0
            if answer["outcome"] == "not_taught":
                taught, need = [], max(1, len(answer.get("planned") or []))
            elif answer["outcome"] == "more":
                need = int(answer.get("days") or 1)
            elif answer["outcome"] == "drop":
                if not answer.get("later"):
                    taught = []             # left out; a lesson with days to come finished early instead
                    lesson["left_out"] = not earlier
                later = []
            # Days the teacher has put on the calendar themselves since they answered.
            need -= max(0, sum(day >= after for day in calendar[key]) - int(answer.get("after") or 0))
            dates[key] = sorted({*earlier, *taught, *later})
            if recap.get("move_later", True):
                carried += [key] * max(0, need)
        if carried:
            by_day: dict[str, str] = {}
            for key, days in dates.items():
                for day in days:
                    if day >= after:
                        by_day.setdefault(day, key)
            moved = push(by_day, carried, date.fromisoformat(after), school_day, stays)
            for key in dates:
                dates[key] = sorted({*(day for day in dates[key] if day < after),
                                     *(day for day, owner in moved.items() if owner == key)})
    _redate(lessons, calendar, dates)


def _redate(lessons: dict[str, dict], calendar: dict[str, list[str]], dates: dict[str, list[str]]) -> None:
    """Write the dates each lesson ends up with, where they changed from ``calendar``."""
    for key, lesson in lessons.items():
        if dates[key] == calendar[key]:
            continue
        lesson.pop("planned_date", None)
        lesson.pop("planned_dates", None)
        if dates[key]:
            lesson.update(planned_date=dates[key][0], planned_dates=dates[key], periods=len(dates[key]))
            if lesson.get("objective"):
                lesson["objective"] = redated(lesson["objective"], calendar[key], dates[key])


def _off_own_days(lessons: dict[str, dict], own: Iterable[str], school_day: Callable[[date], bool]) -> None:
    """A dated calendar's lesson on a day the class keeps for the teacher's own plans moves to the next school day, and
    the lessons after it move with it until a free school day takes up the move, the way a lesson given another day
    moves them (Phase 169). A dated event keeps its day. Changes ``lessons`` in place."""
    calendar = {key: lesson_dates(lesson) for key, lesson in lessons.items()}
    stays = {key for key, lesson in lessons.items() if is_event(lesson.get("title"))}
    by_day: dict[str, str] = {}
    for key, days in calendar.items():
        for day in days:
            by_day.setdefault(day, key)
    for _ in range(MAX_PUSH_DAYS):
        first = next((day for day in sorted(own) if by_day.get(day) is not None and by_day[day] not in stays), None)
        if first is None:
            break
        carried = [by_day.pop(first)]
        by_day = push(by_day, carried, date.fromisoformat(first), school_day, stays)
    dates = {key: [] for key in lessons}
    for day, key in sorted(by_day.items()):
        dates[key].append(day)
    _redate(lessons, calendar, dates)


def _overlay_ordered(recaps: list[dict], lesson_of, school_day, *, weekly: bool) -> None:
    latest: dict[str, tuple[dict, dict, dict]] = {}
    for recap in recaps:
        for answer in recap.get("answers") or []:
            if lesson := lesson_of(answer):
                latest[lesson["id"]] = (lesson, answer, recap)
    for lesson, answer, recap in latest.values():
        if answer["outcome"] not in ("more", "not_taught") or not recap.get("move_later", True):
            if answer["outcome"] == "drop" and not answer.get("later"):
                lesson["left_out"] = not lesson.get("periods_taught")
            continue
        taught = int(lesson.get("periods_taught") or 0)
        if answer["outcome"] == "more":
            lesson["periods"] = taught + int(answer.get("days") or 1)
        lesson["status"] = "pending"
        if weekly:
            day = recap["week_start"] + timedelta(days=7)
            for _ in range(MAX_PUSH_DAYS):
                if day.weekday() < 5 and school_day(day):
                    break
                day += timedelta(days=1)
            lesson["planned_date"] = day.isoformat()


def moves(before: list[dict], after: list[dict], start: date) -> list[dict]:
    """The lessons whose days from ``start`` on differ, in the order they now come."""
    was = {lesson["id"]: [day for day in lesson_dates(lesson) if day >= start.isoformat()] for _, lesson in _active(before)}
    out = []
    for unit, lesson in _active(after):
        now = [day for day in lesson_dates(lesson) if day >= start.isoformat()]
        if now != was.get(lesson["id"], []):
            out.append({"lesson_id": lesson["id"], "title": lesson.get("title") or "", "unit_name": unit.get("name") or "",
                        "kind": lesson.get("kind") or "lesson", "from": was.get(lesson["id"], []), "to": now})
    return sorted(out, key=lambda move: (move["to"] or move["from"] or [""])[0])


def week_lessons(units: list[dict], monday: date, plan_days: Optional[dict[str, str]], school_day: Callable[[date], bool],
                 ) -> list[dict]:
    """The lessons a week held: the ones it was built with, else the ones the calendar dates in it, and the calendar's
    lessons a built week left out. ``plan_days`` is {date: lesson id} for a built week, None for one never built."""
    pairs = _active(units)
    lessons = {lesson["id"]: {**lesson, "unit_name": unit.get("name") or ""} for unit, lesson in pairs}
    kind = map_kind(lessons.values())
    week = [(monday + timedelta(days=i)).isoformat() for i in range(5)]
    after = (monday + timedelta(days=7)).isoformat()
    calendar: dict[str, str] = {}
    if kind == "daily":
        for key, lesson in lessons.items():
            for day in lesson_dates(lesson):
                if day in week:
                    calendar.setdefault(day, key)
    found: dict[str, dict] = {}

    def add(key: str, day: str, in_week: bool) -> None:
        if key in lessons:
            found.setdefault(key, {"in_week": in_week, "days": []})["days"].append(day)

    for day in week:
        if plan_days is not None:
            if day in plan_days:
                add(plan_days[day], day, True)
        elif day in calendar:
            add(calendar[day], day, True)
    if plan_days is not None and found:
        built = set(found)
        for day in week:
            if day in calendar and calendar[day] not in built:
                add(calendar[day], day, False)

    out = []
    for key, entry in found.items():
        lesson = lessons[key]
        taught = [day for day in entry["days"] if school_day(date.fromisoformat(day))] if entry["in_week"] else []
        off = [day for day in entry["days"] if entry["in_week"] and day not in taught]
        if kind == "daily":
            later = sum(day >= after for day in lesson_dates(lesson))
            short = sum(owner == key for owner in calendar.values()) - len(entry["days"]) if entry["in_week"] else 0
        else:
            later = max(0, int(lesson.get("periods") or 1) - int(lesson.get("periods_taught") or 0) - len(taught))
            short = 0
        if not taught:
            suggested, more = "not_taught", 1
        elif off or short > 0:
            suggested, more = "more", min(MAX_MORE_DAYS, len(off) + max(0, short))
        else:
            suggested, more = "done", 1
        if is_event(lesson.get("title")) and suggested == "not_taught":
            suggested = "drop"          # the party is over, whether or not the class had it
        out.append({
            "lesson_id": key, "title": lesson.get("title") or "", "unit_name": lesson["unit_name"],
            "kind": lesson.get("kind") or "lesson", "days": entry["days"], "taught": taught, "off": off,
            "in_week": entry["in_week"], "later": later, "suggested": suggested, "more_days": more,
        })
    return sorted(out, key=lambda item: item["days"][0])


def clean_answers(raw: list[dict], lessons: list[dict], units: list[dict], monday: date) -> list[dict]:
    """The teacher's answers, held to the lessons the week had. A lesson not answered went as planned."""
    said = {str(item.get("lesson_id")): item for item in raw or []}
    if set(said) - {lesson["lesson_id"] for lesson in lessons}:
        raise RecapProblem("That week's lessons changed. Reload the page and answer again.")
    after = (monday + timedelta(days=7)).isoformat()
    stored = {lesson["id"]: lesson for _, lesson in _active(units)}
    out = []
    for lesson in lessons:
        item = said.get(lesson["lesson_id"]) or {}
        outcome = item.get("outcome") if item.get("outcome") in OUTCOMES else "done"
        days = min(MAX_MORE_DAYS, max(1, int(item.get("days") or 1))) if outcome == "more" else None
        taught = lesson["days"] if outcome in ("done", "more") and not lesson["taught"] else lesson["taught"]
        out.append({
            "lesson_id": lesson["lesson_id"], "unit": lesson["unit_name"], "title": lesson["title"], "outcome": outcome,
            **({"days": days} if days else {}),
            "planned": lesson["days"], "taught": [] if outcome == "not_taught" else list(taught), "later": lesson["later"],
            # The calendar's own days after this week, to see a day the teacher adds there themselves.
            "after": sum(day >= after for day in lesson_dates(stored.get(lesson["lesson_id"]) or {})),
        })
    return out


def progress(answer: dict, lesson: dict, shown: dict, kind: str, monday: date, move_later: bool) -> tuple[int, str]:
    """Periods taught and status for a lesson, as Curriculum shows them. A set, never an increase, so answering
    again does not count a day twice."""
    outcome, after = answer["outcome"], (monday + timedelta(days=7)).isoformat()
    if kind == "daily":
        taught = sum(day < after for day in lesson_dates(shown))
        ahead = any(day >= after for day in lesson_dates(shown))
    else:
        taught = int(answer.get("before") or 0) + len(answer.get("taught") or [])
        ahead = taught < int(lesson.get("periods") or 1)
        if outcome == "drop" and not answer.get("later"):
            taught = int(answer.get("before") or 0)
    if outcome == "drop":
        status = "completed" if answer.get("later") or taught else "skipped"
    elif outcome == "done" or (outcome == "more" and not move_later):
        status = "pending" if ahead else "completed"
    else:
        status = "pending"
    return min(365, taught), status


# ---------------------------------------------------------------------------
# Stored answers
# ---------------------------------------------------------------------------
def recaps_for(cur, class_id: str, before: Optional[date] = None) -> list[dict]:
    """A class's answered weeks that start before a date, oldest first."""
    cur.execute(
        """SELECT week_start, answers, move_later FROM class_week_recaps
            WHERE class_id = %s::uuid AND (%s::date IS NULL OR week_start < %s::date) ORDER BY week_start""",
        (class_id, before, before),
    )
    return [dict(row) for row in cur.fetchall()]


def school_day_check(cur, teacher_id: str, class_id: str) -> Callable[[date], bool]:
    """Whether a date is a school day: the teacher's Calendar first, then the days off in the class's Drive calendar."""
    off: set[str] = set()
    cur.execute(
        """SELECT data -> 'calendar' -> 'entries' AS entries FROM google_integration_sources
            WHERE teacher_id = %s AND class_id = %s AND provider = 'drive'""", (teacher_id, class_id))
    for row in cur.fetchall():
        for entry in row["entries"] if isinstance(row["entries"], list) else []:
            if isinstance(entry, dict) and entry.get("day_type") not in ("school_day", "half_day"):
                off.add(str(entry.get("date") or ""))
    cur.execute("SELECT date, day_type FROM school_calendar WHERE teacher_id = %s::uuid", (teacher_id,))
    for row in cur.fetchall():
        key = row["date"].isoformat()
        if row["day_type"] in ("school_day", "half_day"):
            off.discard(key)
        else:
            off.add(key)
    from src.lms_agents.tools.own_days import days_for
    off.update(days_for(cur, class_id))          # the days the class keeps for the teacher's own plans (Phase 169)
    return lambda day: day.weekday() < 5 and day.isoformat() not in off


def with_answers(pacing_map: dict, teacher_id: str, class_id: str, week_start: date) -> dict:
    """The class's map as the weeks answered before ``week_start`` leave it."""
    from src.lms_agents.tools.class_pacing import _cursor
    from src.lms_agents.tools.plan_ahead import lengths_for
    with _cursor() as cur:
        from src.lms_agents.tools.own_days import days_for
        recaps = recaps_for(cur, class_id, week_start)
        lengths = lengths_for(cur, class_id)
        own = sorted(days_for(cur, class_id))
        school_day = school_day_check(cur, teacher_id, class_id) if recaps or lengths or own else (lambda day: True)
    return {**pacing_map, "units": overlay(pacing_map["units"], recaps, school_day, lengths, own)}


def _built_days(cur, teacher_id: str, class_id: str, monday: date) -> Optional[dict[str, str]]:
    """{date: lesson id} of the week as it was built, None when it never was. The newest plan of a day decides."""
    from src.lms_agents.routers.teacher_calendar import _day_date
    from src.lms_agents.tools.week_replace import BUILT
    cur.execute(
        """SELECT plan_data -> 'daily_plans' AS days FROM lesson_plans
            WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND week_start_date = %s AND duration_type = 'week'
              AND status = ANY(%s) ORDER BY COALESCE(approved_at, created_at), created_at""",
        (teacher_id, class_id, monday, list(BUILT)),
    )
    rows = cur.fetchall()
    if not rows:
        return None
    out: dict[str, str] = {}
    for row in rows:
        for day in row["days"] if isinstance(row["days"], list) else []:
            if not isinstance(day, dict):
                continue
            when, lesson = _day_date(day, monday), (day.get("pacing_lesson") or {}).get("lesson_id")
            if when and lesson:
                out[when.isoformat()] = str(lesson)
    return out


SHEET_LABELS = {"exit_ticket": "Exit ticket", "quiz_test": "Quiz", "warm_up": "Warm-up"}


def results(cur, teacher_id: str, class_id: str, monday: date) -> dict[str, list[dict]]:
    """Each day's graded sheets as class numbers: how many papers, their average, and how many still wait. Only
    approved papers count (decision 40)."""
    cur.execute(
        """WITH RECURSIVE fam AS (
               SELECT a.assignment_id, a.assigned_date AS day, 0 AS depth FROM assignments a
                WHERE a.class_id = %(c)s::uuid AND a.teacher_id = %(t)s::uuid AND a.assigned_date BETWEEN %(m)s AND %(f)s
               UNION ALL
               SELECT c.assignment_id, fam.day, fam.depth + 1 FROM assignments c
               JOIN fam ON c.source_assignment_id = fam.assignment_id
                WHERE c.teacher_id = %(t)s::uuid AND c.assigned_date IS NULL AND fam.depth < 25
           ), papers AS (
               SELECT fam.day, a.output_template_id AS template, a.work_order ->> 'delivery' AS delivery, s.submission_id,
                      s.approved_at, SUM(g.points_earned) AS earned, SUM(g.points_possible) AS possible
                 FROM fam JOIN assignments a ON a.assignment_id = fam.assignment_id
                 JOIN submissions s ON s.assignment_id = a.assignment_id
                 LEFT JOIN grades g ON g.submission_id = s.submission_id
                WHERE COALESCE(s.class_id, a.class_id) = %(c)s::uuid AND s.status IN ('graded', 'needs_review')
                GROUP BY fam.day, a.output_template_id, a.work_order ->> 'delivery', s.submission_id, s.approved_at
           )
           SELECT day, template, delivery, COUNT(*) FILTER (WHERE approved_at IS NOT NULL) AS papers,
                  COUNT(*) FILTER (WHERE approved_at IS NULL) AS waiting,
                  ROUND(100 * AVG(earned / possible) FILTER (WHERE approved_at IS NOT NULL AND possible > 0)) AS average
             FROM papers GROUP BY day, template, delivery ORDER BY day""",
        {"c": class_id, "t": teacher_id, "m": monday, "f": monday + timedelta(days=4)},
    )
    out: dict[str, list[dict]] = {}
    for row in cur.fetchall():
        label = "Student slides" if row["delivery"] == "student_slides" else SHEET_LABELS.get(row["template"], "Worksheet")
        out.setdefault(row["day"].isoformat(), []).append({
            "date": row["day"].isoformat(), "label": label, "papers": row["papers"], "waiting": row["waiting"],
            "average": int(row["average"]) if row["average"] is not None else None,
        })
    return out


def _week(cur, teacher_id: str, class_id: str, monday: date, stored: dict) -> dict:
    """A week's lessons and what is kept about them. ``stored`` is the class's pacing map."""
    school_day = school_day_check(cur, teacher_id, class_id)
    earlier = recaps_for(cur, class_id, monday)
    cur.execute("SELECT answers, move_later FROM class_week_recaps WHERE class_id = %s::uuid AND week_start = %s",
                (class_id, monday))
    saved = cur.fetchone()
    # Answering wrote the week's days into each lesson's progress; looked at again, the week starts where it did.
    before = {answer["lesson_id"]: answer.get("before", 0) for answer in (saved or {}).get("answers") or []}
    units = deepcopy(stored.get("units") or [])
    for _, lesson in _active(units):
        lesson["periods_taught"] = before.get(lesson["id"], lesson.get("periods_taught", 0))
    from src.lms_agents.tools.plan_ahead import lengths_for
    lengths = lengths_for(cur, class_id)
    from src.lms_agents.tools.own_days import days_for
    units = overlay(units, earlier, school_day, lengths, sorted(days_for(cur, class_id)))
    lessons = week_lessons(units, monday, _built_days(cur, teacher_id, class_id, monday), school_day)
    return {"monday": monday, "lessons": lessons, "units": units, "earlier": earlier, "saved": saved,
            "school_day": school_day, "lengths": lengths}


def find_week(cur, teacher_id: str, class_id: str, week_start: date, today: date, stored: dict) -> Optional[dict]:
    """The week to ask about before planning ``week_start``: the nearest one before it that had lessons and has begun."""
    for back in range(1, LOOK_BACK_WEEKS + 1):
        monday = week_start - timedelta(days=7 * back)
        if monday > today:
            return None
        week = _week(cur, teacher_id, class_id, monday, stored)
        if week["lessons"]:
            return week
    return None


def _effect(stored: dict, week: dict, answers: list[dict], move_later: bool) -> list[dict]:
    recap = {"week_start": week["monday"], "answers": answers, "move_later": move_later}
    units = stored.get("units") or []
    lengths = week.get("lengths")
    return moves(overlay(units, week["earlier"], week["school_day"], lengths),
                 overlay(units, [*week["earlier"], recap], week["school_day"], lengths), week["monday"] + timedelta(days=7))


def _payload(cur, teacher_id: str, class_id: str, week: dict, stored: dict, answers: list[dict], move_later: bool,
             answered: bool) -> dict:
    said = {item["lesson_id"]: item for item in answers}
    by_day = results(cur, teacher_id, class_id, week["monday"])
    lessons = []
    for lesson in week["lessons"]:
        answer = said.get(lesson["lesson_id"]) or {}
        lessons.append({
            **{key: lesson[key] for key in ("lesson_id", "title", "unit_name", "kind", "days", "off", "in_week", "later")},
            "outcome": answer.get("outcome") or lesson["suggested"], "more_days": answer.get("days") or lesson["more_days"],
            "results": [row for day in lesson["days"] for row in by_day.get(day, [])] if lesson["in_week"] else [],
        })
    return {"week_start": week["monday"].isoformat(), "answered": answered, "move_later": move_later, "lessons": lessons,
            "moves": _effect(stored, week, answers, move_later),
            "dated": map_kind(lesson for _, lesson in _active(week["units"])) == "daily"}


def _suggested(week: dict) -> list[dict]:
    return [{"lesson_id": lesson["lesson_id"], "outcome": lesson["suggested"], "days": lesson["more_days"]}
            for lesson in week["lessons"]]


def get(class_id: str, teacher_id: str, week_start: date, today: date) -> Optional[dict]:
    """The week before ``week_start`` for the teacher to look back on, None when there is nothing to ask."""
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load_stored
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        stored = _load_stored(cur, class_id)
        week = find_week(cur, teacher_id, class_id, week_start, today, stored) if stored["revision"] else None
        if week is None:
            return None
        saved = week["saved"]
        answers = saved["answers"] if saved else clean_answers(
            _suggested(week), week["lessons"], stored["units"], week["monday"])
        return _payload(cur, teacher_id, class_id, week, stored, answers, saved["move_later"] if saved else True, bool(saved))


def save(class_id: str, teacher_id: str, monday: date, raw: list[dict], move_later: bool, *, dry_run: bool = False) -> dict:
    """Keep the teacher's answers for a week, or only show what they would do (``dry_run``)."""
    from psycopg2.extras import Json

    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load_stored, _write
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id, lock=not dry_run)
        stored = _load_stored(cur, class_id)
        week = _week(cur, teacher_id, class_id, monday, stored) if stored["revision"] else {"lessons": []}
        if not week["lessons"]:
            raise RecapProblem("There are no lessons to look back on for that week.")
        answers = clean_answers(raw, week["lessons"], stored["units"], monday)
        if not dry_run:
            was = {item["lesson_id"]: item for item in (week["saved"] or {}).get("answers") or []}
            lessons = {lesson["id"]: lesson for _, lesson in _active(stored["units"])}
            for answer in answers:
                answer["before"] = was.get(answer["lesson_id"], {}).get(
                    "before", int(lessons[answer["lesson_id"]].get("periods_taught") or 0))
            saved = week["saved"]
            had = _effect(stored, week, saved["answers"], saved["move_later"]) if saved else []
            moved = _effect(stored, week, answers, move_later) != had      # a preview built before this is out of date
            cur.execute(
                """INSERT INTO class_week_recaps (class_id, teacher_id, week_start, answers, move_later, moved_at)
                   VALUES (%s::uuid, %s::uuid, %s, %s, %s, CASE WHEN %s THEN NOW() END)
                   ON CONFLICT (class_id, week_start) DO UPDATE
                      SET answers = EXCLUDED.answers, move_later = EXCLUDED.move_later, updated_at = NOW(),
                          moved_at = COALESCE(EXCLUDED.moved_at, class_week_recaps.moved_at)""",
                (class_id, teacher_id, monday, Json(answers), move_later, moved),
            )
            recap = {"week_start": monday, "answers": answers, "move_later": move_later}
            shown = {lesson["id"]: lesson for _, lesson in _active(
                overlay(stored["units"], [*week["earlier"], recap], week["school_day"], week.get("lengths")))}
            kind = map_kind(lessons.values())
            for answer in answers:
                key = answer["lesson_id"]
                lessons[key]["periods_taught"], lessons[key]["status"] = progress(
                    answer, lessons[key], shown[key], kind, monday, move_later)
            _write(cur, class_id, stored["revision"], {k: v for k, v in stored.items() if k != "revision"})
        return _payload(cur, teacher_id, class_id, week, stored, answers, move_later, not dry_run)


def _built_titles(cur, teacher_id: str, class_id: str, monday: date) -> list[str]:
    """What Lulia called the days of a built week, so the next one uses other situations."""
    from src.lms_agents.tools.week_replace import BUILT
    cur.execute(
        """SELECT plan_data -> 'daily_plans' AS days FROM lesson_plans
            WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND week_start_date = %s AND duration_type = 'week'
              AND status = ANY(%s) ORDER BY COALESCE(approved_at, created_at), created_at""",
        (teacher_id, class_id, monday, list(BUILT)),
    )
    titles = [str(day.get("title") or "").strip()[:120] for row in cur.fetchall()
              for day in (row["days"] if isinstance(row["days"], list) else []) if isinstance(day, dict)]
    return list(dict.fromkeys(title for title in titles if title))[:10]


def for_planner(class_id: str, teacher_id: str, week_start: date) -> dict:
    """The week before, for the planner: each lesson with what the teacher said and the class's results (``lessons``,
    once answered), and what its days were called (``titles``)."""
    from src.lms_agents.tools.class_pacing import _cursor, _load_stored
    with _cursor() as cur:
        stored = _load_stored(cur, class_id)
        week = find_week(cur, teacher_id, class_id, week_start, week_start, stored) if stored["revision"] else None
        if week is None:
            return {"lessons": [], "titles": []}
        titles = _built_titles(cur, teacher_id, class_id, week["monday"])
        if not week["saved"]:
            return {"lessons": [], "titles": titles}
        by_day = results(cur, teacher_id, class_id, week["monday"])
        lessons = {lesson["id"]: {**lesson, "unit_name": unit.get("name") or ""} for unit, lesson in _active(week["units"])}
        out = []
        for answer in week["saved"]["answers"]:
            lesson = lessons.get(answer["lesson_id"])
            if lesson is None or is_event(lesson.get("title")):
                continue
            how = _HOW[answer["outcome"]]
            if answer["outcome"] == "done" and answer.get("later"):
                how = "on track, and continues this week"
            elif answer["outcome"] == "drop" and answer.get("later"):
                how = "finished early"
            elif answer["outcome"] in ("more", "not_taught") and not week["saved"]["move_later"]:
                how = ("not finished" if answer["outcome"] == "more" else "not taught") + \
                    "; the teacher fits it in, so give it time in this week's first warm-ups"
            rows = [row for day in answer.get("taught") or [] for row in by_day.get(day, []) if row["average"] is not None]
            out.append({
                "title": lesson.get("title") or "", "source": lesson.get("source"), "textbook": lesson.get("textbook"),
                "how": how, "results": "; ".join(
                    f"{row['label']} class average {row['average']}% on {row['papers']} papers" for row in rows[:4]),
            })
        return {"lessons": out, "titles": titles}
