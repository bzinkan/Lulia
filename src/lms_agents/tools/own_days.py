"""A class's own days (Phase 169; Brian, 2026-12-06: "I want two days out of the week just me creating a project for
the students", then "i dont need Lulias help with creating the project").

A day the teacher keeps for their own plans in one class: Lulia plans no lesson and no sheet on it, and the class's
lessons go round it the way they go round a day off. It belongs to the class, never to the teacher's whole Calendar,
because a project in 6th grade science is no reason to stop 5th grade math. The days are kept in
``classes.template_prefs.own_days`` as ``[{"date", "label"}]``: no lesson, no sheet and no student, and the label is
the teacher's own words, shown on the Calendar and never sent to a model.

Every reader of a class's teaching days leaves them out through two doors: ``week_recap.school_day_check`` (the year,
Plan ahead, the Calendar's month, a dated calendar's lessons in ``week_recap.overlay``) and
``school_calendar.get_school_days(class_id=)`` (Next Week's dates and preview, Create's Today card). A day a week built
with Lulia holds is refused, and so is a day already past, so a lesson never moves under the teacher's feet.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Iterable, Optional

from psycopg2.extras import Json

log = logging.getLogger(__name__)

KEY = "own_days"
LABEL = "Your own plans"
MAX_LABEL = 60
MAX_AHEAD_DAYS = 400
MAX_KEPT = 200
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class OwnDaysProblem(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def clean_label(text: Any) -> str:
    """The teacher's words for the days, one line and short. Empty when they gave none."""
    return " ".join(str(text or "").split())[:MAX_LABEL].strip()


def shown(label: Any) -> str:
    return clean_label(label) or LABEL


def stored(prefs: Any) -> dict[str, str]:
    """{iso date: label} from a class's ``template_prefs``. Weekends and anything that is not a date are left out."""
    raw = prefs.get(KEY) if isinstance(prefs, dict) else None
    out: dict[str, str] = {}
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            day = date.fromisoformat(str(item.get("date") or "")[:10])
        except ValueError:
            continue
        if day.weekday() < 5:
            out[day.isoformat()] = clean_label(item.get("label"))
    return out


def days_for(cur, class_id: str) -> dict[str, str]:
    """The class's own days, every one of them. ``cur`` reads rows as dicts."""
    cur.execute("SELECT template_prefs FROM classes WHERE class_id = %s::uuid", (str(class_id),))
    row = cur.fetchone()
    return stored(row["template_prefs"] if row else None)


def day_name(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{DAY_NAMES[day.weekday()]}, {day.strftime('%b')} {day.day}"


def names(isos: Iterable[str]) -> str:
    said = [day_name(iso) for iso in sorted(isos)]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def _built_dates(cur, teacher_id: str, class_id: str, days: list[date]) -> set[str]:
    """The days among ``days`` that a week built with Lulia holds a lesson on. A preview holds none."""
    from src.lms_agents.routers.teacher_calendar import _day_date
    from src.lms_agents.tools.week_replace import BUILT
    mondays = sorted({day - timedelta(days=day.weekday()) for day in days})
    cur.execute(
        """SELECT week_start_date, plan_data -> 'daily_plans' AS days FROM lesson_plans
            WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND duration_type = 'week'
              AND week_start_date = ANY(%s) AND status = ANY(%s)""",
        (teacher_id, class_id, mondays, list(BUILT)),
    )
    out: set[str] = set()
    for row in cur.fetchall():
        for plan_day in row["days"] if isinstance(row["days"], list) else []:
            if isinstance(plan_day, dict) and (on := _day_date(plan_day, row["week_start_date"])):
                out.add(on.isoformat())
    return out


def planned_on(cur, class_id: str, week_start: date, plan_data: dict) -> list[str]:
    """The class's own days that a plan still has a lesson on, in order."""
    from src.lms_agents.routers.teacher_calendar import _day_date
    kept = days_for(cur, class_id)
    if not kept:
        return []
    found = set()
    for plan_day in plan_data.get("daily_plans") or []:
        if isinstance(plan_day, dict) and (on := _day_date(plan_day, week_start)) and on.isoformat() in kept:
            found.add(on.isoformat())
    return sorted(found)


def _checked(dates: Iterable[Any], today: date) -> list[date]:
    days: set[date] = set()
    for value in dates:
        try:
            day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
        except ValueError as exc:
            raise OwnDaysProblem("One of those days isn't a date.") from exc
        days.add(day)
    if not days:
        raise OwnDaysProblem("Choose the days to keep for your own plans.")
    for day in sorted(days):
        if day.weekday() >= 5:
            raise OwnDaysProblem(f"{DAY_NAMES[day.weekday()]} isn't a school day.")
        if day < today:
            raise OwnDaysProblem(f"{day_name(day.isoformat())} has passed, so it stays as it was.")
        if day > today + timedelta(days=MAX_AHEAD_DAYS):
            raise OwnDaysProblem("That's more than a year away.")
    return sorted(days)


def _class_prefs(cur, class_id: str, teacher_id: str) -> dict:
    cur.execute("SELECT template_prefs FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid FOR UPDATE",
                (class_id, teacher_id))
    row = cur.fetchone()
    if not row:
        raise OwnDaysProblem("Class not found", 404)
    return row["template_prefs"] if isinstance(row["template_prefs"], dict) else {}


def _write(cur, class_id: str, teacher_id: str, kept: dict[str, str]) -> None:
    value = [{"date": day, "label": label} for day, label in sorted(kept.items())]
    cur.execute(
        """UPDATE classes SET template_prefs = COALESCE(template_prefs, '{}'::jsonb) || jsonb_build_object(%s, %s::jsonb),
                  updated_at = NOW() WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
        (KEY, Json(value), class_id, teacher_id),
    )


def listing(kept: dict[str, str], today: date) -> dict:
    """The class's own days from today on, as the pages show them."""
    return {"days": [{"date": day, "label": shown(label), "name": day_name(day)}
                     for day, label in sorted(kept.items()) if day >= today.isoformat()]}


def on(class_id: str, teacher_id: str, today: Optional[date] = None) -> dict:
    from src.lms_agents.tools.class_pacing import _cursor
    with _cursor() as cur:
        cur.execute("SELECT template_prefs FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid",
                    (class_id, teacher_id))
        row = cur.fetchone()
        if not row:
            raise OwnDaysProblem("Class not found", 404)
        return listing(stored(row["template_prefs"]), today or date.today())


def keep(class_id: str, teacher_id: str, dates: Iterable[Any], label: Any = "", today: Optional[date] = None) -> dict:
    """Keep ``dates`` for the teacher's own plans in this class. Nothing changes when one of them cannot be kept."""
    from src.lms_agents.tools.class_pacing import _cursor
    today = today or date.today()
    days = _checked(dates, today)
    with _cursor() as cur:
        kept = stored(_class_prefs(cur, class_id, teacher_id))
        if built := sorted(_built_dates(cur, teacher_id, class_id, days)):
            raise OwnDaysProblem(f"{names(built)} {'is' if len(built) == 1 else 'are'} in a week you built. "
                                 "Start that week over on Next Week first.", 409)
        for day in days:
            kept[day.isoformat()] = clean_label(label)
        if len(kept) > MAX_KEPT:
            raise OwnDaysProblem("That's more days than Lulia can keep for one class.")
        _write(cur, class_id, teacher_id, kept)
    log.info(f"[OwnDays] Class {class_id} keeps {len(days)} day(s) for the teacher's own plans")
    return {**listing(kept, today), "kept": [day.isoformat() for day in days]}


def give_back(class_id: str, teacher_id: str, dates: Iterable[Any], today: Optional[date] = None) -> dict:
    """Give ``dates`` back to Lulia's plan. A day already past stays as it was, so no lesson moves behind the teacher."""
    from src.lms_agents.tools.class_pacing import _cursor
    today = today or date.today()
    days = _checked(dates, today)
    with _cursor() as cur:
        kept = stored(_class_prefs(cur, class_id, teacher_id))
        for day in days:
            kept.pop(day.isoformat(), None)
        _write(cur, class_id, teacher_id, kept)
    return {**listing(kept, today), "given_back": [day.isoformat() for day in days]}
