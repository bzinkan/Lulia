"""The lesson a class has on a day, for Create's Today card and "Use today's lesson" (Phase 140). No model call.

An approved Next Week plan decides a day first, as the Calendar shows it (`teacher_calendar.lessons_by_date`), and so
does the week a teacher has open on Next Week when a day of it is named, approved or not (Phase 160). Else the
class's pacing map picks the day's lesson the way Next Week does: `pacing_week.pacing_options` over the week's school
days, with the weeks before as the teacher answered them (`week_recap.with_answers`), then `resolve_pacing`.

The card (`next_lesson`) shows the teacher their own words. What leaves here for a model (`for_create`) follows decision
10: a textbook lesson's publisher title, a plan's own words, a Drive lesson's words only when a class list can hide
names, and never words a name was found in; else the lesson's standards say what it is.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from src.lms_agents.tools import pacing_week, week_recap

LOOK_AHEAD_DAYS = 14      # how far the card looks for the next day with a lesson
LOOK_BACK_DAYS = 10       # how far a warm-up looks for the lesson before
MAX_CODES = 4
EARLIER = "Earlier skills students need before: {}"      # as Next Week's warm-up says it (week_materials.review_for)


def first_day(start: Optional[date], server: date) -> date:
    """The day the card starts from: the teacher's own first day to plan (`planningDay` in lib/schoolWeek.mjs, which is
    the Monday after from Friday afternoon on), when it is near the server's day; else the server's."""
    return start if start and -1 <= (start - server).days <= 4 else server


def _plan_lessons(cur, teacher_id: str, class_id: str, first: date, last: date, plan_id: Optional[str] = None) -> dict[str, dict]:
    """{iso date: lesson} from the class's approved plans, the newest plan of a day deciding. ``plan_id`` is the week the
    teacher has open on Next Week (Phase 160): it decides its own days, even while it is still a preview, so what is
    made is the lesson on screen. A plan of another teacher or class is never read, nor a week the teacher started over
    or turned down (`discarded`), which an old tab may still name."""
    from src.lms_agents.routers.teacher_calendar import PLAN_STATUSES, lessons_by_date
    cur.execute(
        """SELECT plan_id, status, week_start_date, plan_data
             FROM lesson_plans
            WHERE class_id = %s::uuid AND teacher_id = %s::uuid
              AND (status = ANY(%s) OR (plan_id = %s::uuid AND status <> 'discarded'))
              AND week_start_date IS NOT NULL AND week_start_date <= %s AND week_start_date >= %s
            ORDER BY COALESCE(approved_at, created_at) ASC, created_at ASC""",
        (class_id, teacher_id, list(PLAN_STATUSES), plan_id, last, first - timedelta(days=366)),
    )
    return lessons_by_date(named_last([dict(row) for row in cur.fetchall()], plan_id), first, last)


def named_last(plans: list[dict], plan_id: Optional[str]) -> list[dict]:
    """The plans in their order, the named one last: `lessons_by_date` lets a later plan decide a day."""
    named = [plan for plan in plans if plan_id and str(plan.get("plan_id")) == str(plan_id)]
    return [plan for plan in plans if plan not in named] + named


def _pacing_map(teacher_id: str, class_id: str) -> Optional[dict]:
    """The class's pacing map when Next Week would plan from it."""
    from src.lms_agents.tools.class_pacing import load_pacing
    from src.lms_agents.tools.feature_flags import is_feature_enabled
    pacing_map = load_pacing(class_id)
    if not pacing_map or not pacing_map.get("revision"):
        return None
    if not (pacing_map.get("drive_source") or pacing_map.get("textbook_source") or pacing_map.get("lulia_source")) \
            and not is_feature_enabled(teacher_id, "class_pacing"):
        return None
    return pacing_map


def _map_source(pacing_map: dict) -> str:
    return "hmh" if pacing_map.get("textbook_source") else "calendar" if pacing_map.get("drive_source") else "pacing"


def _pacing_week(pacing_map: dict, teacher_id: str, class_id: str, monday: date) -> Optional[tuple[dict, dict[str, dict]]]:
    """(options, {iso date: day ref}) for one week, as Next Week would offer it. None when the map places nothing."""
    from src.lms_agents.tools.school_calendar import filter_school_days_for_planner
    eligible, _ = filter_school_days_for_planner(teacher_id, monday, list(pacing_week.WEEKDAYS), class_id=class_id)
    dates = [monday + timedelta(days=pacing_week.WEEKDAYS.index(day)) for day in eligible]
    if not dates:
        return None
    options = pacing_week.pacing_options(week_recap.with_answers(pacing_map, teacher_id, class_id, monday), dates)
    slots = [day for day in options["days"] if day["lesson_id"]]
    if not slots:
        return None
    try:
        refs = pacing_week.resolve_pacing(options, options["revision"], slots)
    except ValueError:
        return None
    return options, {ref["date"]: ref for ref in refs.values()}


def _school_days(teacher_id: str, first: date, last: date, class_id: Optional[str] = None) -> list[date]:
    from src.lms_agents.tools.school_calendar import get_school_days
    return [date.fromisoformat(str(day["date"])[:10])
            for day in get_school_days(teacher_id, first, last, class_id=class_id) if day.get("is_school_day")]


class _Lessons:
    """One class's lessons, read once: its plans over a range and its pacing map week by week."""

    def __init__(self, cur, teacher_id: str, class_id: str, first: date, last: date, plan_id: Optional[str] = None):
        self.teacher_id, self.class_id = str(teacher_id), str(class_id)
        self.plans = _plan_lessons(cur, self.teacher_id, self.class_id, first, last, plan_id)
        self.pacing_map = _pacing_map(self.teacher_id, self.class_id)
        self._weeks: dict[date, Any] = {}

    @property
    def empty(self) -> bool:
        return not self.plans and not self.pacing_map

    def on(self, day: date) -> Optional[dict]:
        """{source, date, plan | ref and options} for one day, or None."""
        key = day.isoformat()
        if key in self.plans:
            return {"source": "plan", "date": key, "plan": self.plans[key]}
        if not self.pacing_map:
            return None
        monday = day - timedelta(days=day.weekday())
        if monday not in self._weeks:
            self._weeks[monday] = _pacing_week(self.pacing_map, self.teacher_id, self.class_id, monday)
        week = self._weeks[monday]
        if week and key in week[1]:
            return {"source": _map_source(self.pacing_map), "date": key, "ref": week[1][key], "options": week[0]}
        return None


def _words(value: Any) -> str:
    return " ".join(str(value or "").split())


def _book(found: dict) -> dict:
    lesson = found.get("plan") or {}
    return ((lesson.get("pacing_lesson") or {}) if lesson else found.get("ref") or {}).get("textbook") or {}


def shown(found: dict) -> dict:
    """A day's lesson as the card shows it to its teacher."""
    book = _book(found)
    if found.get("plan"):
        lesson = found["plan"]
        title, codes = lesson.get("title"), lesson.get("standards") or []
        i_can = next(iter(lesson.get("learning_objectives") or []), "") or lesson.get("objective")
        kind = (lesson.get("pacing_lesson") or {}).get("kind")
    else:
        ref = found["ref"]
        title, codes = ref.get("title") or book.get("title"), ref.get("target_standards") or []
        i_can, kind = ref.get("i_can") or ref.get("objective"), ref.get("kind")
    return {
        "date": found["date"],
        "title": _words(title)[:200] or "Lesson",
        "standards": [str(code) for code in codes if code][:MAX_CODES],
        "i_can": _words(i_can)[:300] or None,
        "source": found["source"],
        "lesson_key": book.get("key") or None,
        "kind": kind or "lesson",
    }


def next_lesson(cur, teacher_id: str, class_id: str, start: date) -> Optional[dict]:
    """The first school day from ``start`` that has a lesson, as the card shows it. None when there is none."""
    last = start + timedelta(days=LOOK_AHEAD_DAYS)
    lessons = _Lessons(cur, teacher_id, class_id, start, last)
    if lessons.empty:
        return None
    for day in _school_days(str(teacher_id), start, last, str(class_id)):
        found = lessons.on(day)
        if found:
            return shown(found)
    return None


def _safe(text: Any, roster, *, drive: bool = False) -> str:
    """Words a model may be given: none of a Drive lesson's without a class list, none that a name was found in."""
    text = _words(text)[:300]
    if not text or (drive and not roster.students):
        return ""
    return text if roster.hide(text) == text else ""


def _for_model(found: dict, roster) -> dict:
    """{topic, objective, codes, textbook, step} of a found day, in words a model may be given."""
    from src.lms_agents.tools.topic_standards import topic_without
    book = _book(found)
    publisher = _words(book.get("title"))[:300]
    if found.get("plan"):
        lesson = found["plan"]
        # The day's plain topic, as the week's own sheets are written from (decision 47); its title when it has none.
        topic = publisher or _safe(lesson.get("topic"), roster) or _safe(lesson.get("title"), roster)
        objective = _safe(next(iter(lesson.get("learning_objectives") or []), "") or lesson.get("objective"), roster)
        codes = lesson.get("standards") or []
        step = next((p.get("description") for p in lesson.get("procedures") or []
                     if str(p.get("phase") or "").lower().startswith("warm")), "")
        step = _safe(step, roster)
    else:
        ref = found["ref"]
        drive = ref.get("source") == "google_drive"
        topic = publisher or _safe(ref.get("title"), roster, drive=drive)
        # An I Can read from HMH is the publisher's (Phase 106); a calendar's own objective is the teacher's words.
        objective = _words(ref.get("i_can"))[:300] if ref.get("i_can") else _safe(ref.get("objective"), roster, drive=drive)
        codes, step = ref.get("target_standards") or [], ""
    return {
        "topic": topic_without(topic, []),
        "objective": objective,
        "codes": [str(code) for code in codes if code][:MAX_CODES],
        "textbook": {"key": book["key"], "title": publisher} if book.get("key") else None,
        "step": step[:600],
    }


def _before(lessons: _Lessons, found: dict, roster) -> Optional[dict]:
    """The lesson taught before the found day, in words a model may be given: the plan's day before, else the pacing
    map's lesson before (the same lesson when the day continues one, `pacing_week.lesson_before`)."""
    if found.get("plan"):
        earlier = [key for key in lessons.plans if key < found["date"]]
        if earlier:
            return _for_model({"source": "plan", "date": max(earlier), "plan": lessons.plans[max(earlier)]}, roster)
        return None
    ref = pacing_week.lesson_before(found["options"], {"day": found["ref"]})
    return _for_model({"source": found["source"], "date": found["date"], "ref": ref}, roster) if ref else None


def day_figures(cur, teacher_id: str, found: dict, day: date) -> list[dict]:
    """The week's figures a planned day's sheets print (Phase 175), so a sheet made for that day on Create shows the
    same ones. [] for a day the plan's first week does not hold, or a day from a pacing map."""
    from src.lms_agents.tools import week_figures
    plan_id = (found.get("plan") or {}).get("plan_id") if found.get("source") == "plan" else None
    if not plan_id or day.weekday() > 4:
        return []
    cur.execute("SELECT week_start_date, plan_data->'figures' AS figures FROM lesson_plans "
                "WHERE plan_id = %s::uuid AND teacher_id = %s::uuid", (str(plan_id), str(teacher_id)))
    row = cur.fetchone()
    row = dict(row) if row and not isinstance(row, dict) and hasattr(row, "keys") else row
    if not row or not isinstance(row.get("figures"), dict) or not row.get("week_start_date"):
        return []
    if not 0 <= (day - row["week_start_date"]).days < 7:
        return []
    return week_figures.for_day({week_figures.FIELD: row["figures"]}, ("mon", "tue", "wed", "thu", "fri")[day.weekday()])


def for_create(cur, teacher_id: str, class_id: str, day: date, *, warm_up: bool = False,
               plan_id: Optional[str] = None) -> Optional[dict]:
    """A day's lesson as Create makes something for it: {date, shown, topic, objective, codes, textbook, step}, or None
    when the day has none. ``topic`` is "" when no words may be sent; the codes then say what it is. A warm-up reviews
    the lesson before (decision 60), else the earlier skills this one builds on, and is never the HMH lesson itself.
    ``plan_id`` is the week open on Next Week, whose day this is even before the week is approved (Phase 160)."""
    from src.lms_agents.tools.roster_privacy import load_roster
    lessons = _Lessons(cur, teacher_id, class_id, day - timedelta(days=LOOK_BACK_DAYS), day, plan_id)
    found = lessons.on(day)
    if not found:
        return None
    roster = load_roster(cur, str(teacher_id))
    lesson = {"date": found["date"], "shown": shown(found), **_for_model(found, roster)}
    if figures := day_figures(cur, teacher_id, found, day):
        lesson["figures"] = figures
    from src.lms_agents.tools import week_story
    if found.get("source") == "plan" and day.weekday() < 5 and (story := week_story.of_day(found.get("plan") or {})):
        # The day's question of the week's story: a sheet made for the day is titled with it, as the day's own (Phase 176).
        lesson["story"] = {**story, "day": ("mon", "tue", "wed", "thu", "fri")[day.weekday()]}
    if not warm_up:
        return lesson
    before = _before(lessons, found, roster)
    if before and (before["topic"] or before["codes"]):
        return {**lesson, "topic": before["topic"], "objective": "", "codes": before["codes"], "textbook": None}
    return {**lesson, "topic": EARLIER.format(lesson["topic"]) if lesson["topic"] else "", "objective": "", "textbook": None}
