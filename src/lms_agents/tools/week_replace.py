"""Starting a built week over (Phase 111): the new week takes the old one's place when it is approved.

Until then nothing changes, so a class never has an empty week. The teacher chooses the first day
to replace; the days before it keep their lessons and sheets. From that day on the old lessons
leave the old plan, and the old sheets get status ``discarded``, which every list of finished
sheets already skips. Nothing is deleted: what left a plan is kept in its ``plan_data.replaced``.

A sheet the teacher used stays where it is, on its day and in Materials: one that was printed,
downloaded, sent, saved to Google or shared, or that has student papers or grades. No model call.
"""
from __future__ import annotations

from datetime import date, timedelta

from psycopg2.extras import Json

from src.lms_agents.routers.teacher_calendar import DAY_NAMES, _day_date

BUILT = ("approved", "generating", "complete", "partial", "failed")
RETIRED = "discarded"
# A sheet still being made would come back as finished after it was retired. A row that has been
# generating for longer than this has lost its job and never will.
BUSY_MINUTES = 60
DOWNLOADS = ("pdf", "docx", "pptx", "student_slides")


class WeekBusy(ValueError):
    """Sheets of the old week are still being made."""


class WeekReplaced(ValueError):
    """The plan being approved was itself replaced."""


def _date_of(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _weekday(value) -> str:
    return str(value or "").strip().lower()[:3]


def plan_days(plan_data: dict, week_start: date) -> list[tuple[date | None, dict]]:
    return [(_day_date(day, week_start), day) for day in (plan_data or {}).get("daily_plans") or [] if isinstance(day, dict)]


def first_day(plan_data: dict, week_start: date) -> date:
    """The first day a new plan replaces: the one the teacher chose, else the plan's own first day."""
    chosen = _date_of((plan_data or {}).get("replace_from"))
    if chosen:
        return chosen
    return min((day for day, _ in plan_days(plan_data, week_start) if day), default=week_start)


def _built_plans(cur, teacher_id: str, class_id: str, week_start: date, leave_out: str | None, lock: bool) -> list[dict]:
    cur.execute(
        """SELECT plan_id::text AS plan_id, status, plan_data FROM lesson_plans
           WHERE teacher_id = %s::uuid AND class_id = %s::uuid AND week_start_date = %s
             AND duration_type = 'week' AND status = ANY(%s)
             AND (%s::uuid IS NULL OR plan_id <> %s::uuid)
           ORDER BY COALESCE(approved_at, created_at), created_at"""
        + (" FOR UPDATE" if lock else ""),
        (teacher_id, class_id, week_start, list(BUILT), leave_out, leave_out),
    )
    return [dict(row) for row in cur.fetchall()]


def _sheets(cur, teacher_id: str, class_id: str, plan_ids: list[str]) -> list[dict]:
    """Every sheet of these plans and everything made from one in this class, with how it was used."""
    if not plan_ids:
        return []
    cur.execute(
        """WITH RECURSIVE fam AS (
               SELECT assignment_id, 0 AS depth FROM assignments
               WHERE teacher_id = %(t)s::uuid AND plan_id = ANY(%(plans)s::uuid[])
             UNION
               SELECT c.assignment_id, fam.depth + 1 FROM assignments c
               JOIN fam ON c.source_assignment_id = fam.assignment_id
               WHERE c.teacher_id = %(t)s::uuid AND c.class_id = %(c)s::uuid AND fam.depth < 25
           )
           SELECT a.assignment_id::text AS id, a.source_assignment_id::text AS source_id, a.plan_id::text AS plan_id,
                  a.title, a.output_template_id AS template, a.status, a.assigned_date, a.created_at,
                  (a.status = 'generating' AND a.created_at > NOW() - make_interval(mins => %(busy)s)) AS busy,
                  EXISTS (SELECT 1 FROM submissions s WHERE s.assignment_id = a.assignment_id) AS papers,
                  EXISTS (SELECT 1 FROM gradebook_columns g WHERE g.assignment_id = a.assignment_id) AS grades,
                  (a.google_classroom_id IS NOT NULL OR EXISTS (SELECT 1 FROM google_classroom_draft_receipts r
                       WHERE r.assignment_id = a.assignment_id)) AS classroom,
                  EXISTS (SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id) AS printed,
                  EXISTS (SELECT 1 FROM assignment_events e WHERE e.assignment_id = a.assignment_id
                       AND e.kind = ANY(%(downloads)s)) AS downloaded,
                  (EXISTS (SELECT 1 FROM google_exports x WHERE x.assignment_id = a.assignment_id)
                   OR EXISTS (SELECT 1 FROM assignment_events e WHERE e.assignment_id = a.assignment_id
                       AND e.kind IN ('drive_save', 'google_form'))) AS google,
                  EXISTS (SELECT 1 FROM assignment_events e WHERE e.assignment_id = a.assignment_id
                       AND e.kind = 'send') AS sent,
                  (COALESCE(a.visibility, 'private') = 'public' OR EXISTS (SELECT 1 FROM share_links l
                       WHERE l.assignment_id = a.assignment_id)) AS shared,
                  EXISTS (SELECT 1 FROM interactive_activities i WHERE i.assignment_id = a.assignment_id) AS online
           FROM assignments a WHERE a.assignment_id IN (SELECT assignment_id FROM fam) AND a.status <> %(retired)s
           ORDER BY a.created_at""",
        {"t": teacher_id, "c": class_id, "plans": plan_ids, "busy": BUSY_MINUTES, "downloads": list(DOWNLOADS),
         "retired": RETIRED},
    )
    return [dict(row) for row in cur.fetchall()]


def why_kept(sheet: dict) -> str | None:
    """How the teacher used a sheet, in words for the teacher; None when nobody has used it."""
    for key, words in (("papers", "it has student papers"), ("grades", "it has grades"),
                       ("classroom", "you sent it to Google Classroom"), ("printed", "you printed it"),
                       ("downloaded", "you downloaded it"), ("google", "you saved it to Google"),
                       ("sent", "you sent it to a class"), ("shared", "you shared it"),
                       ("online", "it is an online activity")):
        if sheet.get(key):
            return words
    return None


def _days_by_sheet(plans: list[dict], sheets: list[dict], week_start: date) -> dict[str, date]:
    """The day each sheet belongs to: the day its plan made it for, else the date on it, else the
    day of the sheet it was made from, else its plan's first day."""
    planned: dict[str, date] = {}
    plan_first: dict[str, date] = {}
    for plan in plans:
        data = plan["plan_data"] or {}
        plan_first[plan["plan_id"]] = min((d for d, _ in plan_days(data, week_start) if d), default=week_start)
        progress = data.get("generation_progress") or {}
        for entry in [*(progress.get("materials") or []), *(progress.get("assignments") or [])]:
            day = _weekday((entry or {}).get("day"))
            if day in DAY_NAMES and (entry or {}).get("assignment_id"):
                planned[str(entry["assignment_id"])] = week_start + timedelta(days=DAY_NAMES.index(day))
    by_id = {sheet["id"]: sheet for sheet in sheets}

    def of(sheet: dict) -> date:
        seen: set[str] = set()
        while True:
            if sheet["id"] in planned:
                return planned[sheet["id"]]
            if sheet.get("assigned_date"):
                return sheet["assigned_date"]
            seen.add(sheet["id"])
            parent = by_id.get(sheet.get("source_id") or "")
            if parent is None or parent["id"] in seen:
                return plan_first.get(sheet.get("plan_id") or "", week_start)
            sheet = parent

    return {sheet["id"]: of(sheet) for sheet in sheets}


def built_week(cur, teacher_id: str, class_id: str, week_start: date, leave_out: str | None = None, *, lock: bool = False) -> dict:
    """The week already built for a class, day by day: its lesson, the sheets that would go and the
    ones that would stay. ``leave_out`` is the plan about to take its place."""
    plans = _built_plans(cur, teacher_id, class_id, week_start, leave_out, lock)
    sheets = _sheets(cur, teacher_id, class_id, [plan["plan_id"] for plan in plans])
    on_day = _days_by_sheet(plans, sheets, week_start)
    days: dict[date, dict] = {}

    def slot(day: date) -> dict:
        return days.setdefault(day, {"date": day.isoformat(), "lesson": None, "remove": [], "keep": []})

    for plan in plans:
        for day, lesson in plan_days(plan["plan_data"] or {}, week_start):
            if day:
                slot(day)["lesson"] = str(lesson.get("title") or "Lesson")
    for sheet in sheets:
        if sheet["status"] == "failed":
            continue                        # nobody sees a sheet that could not be made; it goes with its day
        entry = {"assignment_id": sheet["id"], "title": sheet["title"]}
        why = why_kept(sheet)
        slot(on_day[sheet["id"]])["keep" if why else "remove"].append({**entry, "why": why} if why else entry)
    return {
        "built": bool(plans),
        "busy": any(sheet["busy"] for sheet in sheets),
        "days": [days[day] for day in sorted(days)],
        "_plans": plans, "_sheets": sheets, "_on_day": on_day,
    }


def shown(week: dict) -> dict:
    """``built_week`` without what only the server needs."""
    return {key: value for key, value in week.items() if not key.startswith("_")}


def replaces(week: dict, start: date) -> bool:
    """Does a plan that begins on ``start`` take the place of anything already built?"""
    return any(date.fromisoformat(day["date"]) >= start for day in week["days"])


def trimmed(plan_data: dict, week_start: date, start: date, by: str) -> dict:
    """A plan's data without the days from ``start`` on, which move into ``replaced``."""
    data = dict(plan_data or {})
    gone = [day for when, day in plan_days(data, week_start) if when and when >= start]
    names = {_weekday(day.get("day")) for day in gone}

    def leaves(entry) -> bool:
        day = _weekday((entry or {}).get("day"))
        return day in names or (day in DAY_NAMES and week_start + timedelta(days=DAY_NAMES.index(day)) >= start)

    record = {"by": by, "from": start.isoformat(), "daily_plans": gone,
              "practice": [line for line in data.get("practice") or [] if leaves(line)]}
    data["daily_plans"] = [day for day in data.get("daily_plans") or [] if not any(day is other for other in gone)]
    data["practice"] = [line for line in data.get("practice") or [] if not leaves(line)]
    progress = dict(data.get("generation_progress") or {})
    if progress:
        record["materials"] = [entry for entry in progress.get("materials") or [] if leaves(entry)]
        for key in ("assignments", "materials"):
            if isinstance(progress.get(key), list):
                progress[key] = [entry for entry in progress[key] if not leaves(entry)]
        left = progress.get("assignments") or []
        progress["total"] = len(left)
        progress["completed"] = sum(1 for entry in left if (entry or {}).get("status") in ("complete", "failed"))
        data["generation_progress"] = progress
    data["replaced"] = [*(data.get("replaced") or []), record]
    return data


def replace_week(cur, teacher_id: str, class_id: str, week_start: date, start: date, new_plan_id: str) -> dict:
    """Take the days from ``start`` on out of every plan built for this week. Runs in the caller's
    transaction, with the old plans locked, and changes nothing else of the class."""
    week = built_week(cur, teacher_id, class_id, week_start, new_plan_id, lock=True)
    plans, sheets, on_day = week["_plans"], week["_sheets"], week["_on_day"]
    leaving = [sheet for sheet in sheets if on_day[sheet["id"]] >= start]
    if any(sheet["busy"] for sheet in leaving):
        raise WeekBusy("Lulia is still making sheets for the week you built. Approve this one when they are done.")
    retire = [sheet["id"] for sheet in leaving if not why_kept(sheet)]
    if retire:
        cur.execute("UPDATE assignments SET status = %s, stage = NULL WHERE teacher_id = %s::uuid "
                    "AND assignment_id = ANY(%s::uuid[])", (RETIRED, teacher_id, retire))
    for sheet in leaving:
        # A used copy that took its day from a sheet that just left keeps the day itself.
        if sheet["id"] not in retire and not sheet["assigned_date"]:
            cur.execute("UPDATE assignments SET assigned_date = %s WHERE teacher_id = %s::uuid "
                        "AND assignment_id = %s::uuid", (on_day[sheet["id"]], teacher_id, sheet["id"]))
    retired_status = {sheet["id"]: sheet["status"] for sheet in sheets if sheet["id"] in set(retire)}
    lessons = 0
    for plan in plans:
        data = trimmed(plan["plan_data"] or {}, week_start, start, new_plan_id)
        record = data["replaced"][-1]
        if not record["daily_plans"] and not any(
                on_day[sheet["id"]] >= start for sheet in sheets if sheet["plan_id"] == plan["plan_id"]):
            continue
        lessons += len(record["daily_plans"])
        record["sheets"] = {sheet["id"]: retired_status[sheet["id"]] for sheet in sheets
                            if sheet["plan_id"] == plan["plan_id"] and sheet["id"] in retired_status}
        status = plan["status"] if data["daily_plans"] else RETIRED
        cur.execute("UPDATE lesson_plans SET status = %s, plan_data = %s WHERE plan_id = %s::uuid AND teacher_id = %s::uuid",
                    (status, Json(data), plan["plan_id"], teacher_id))
    return {"lessons": lessons, "sheets": len(retire), "kept": len(leaving) - len(retire)}


def drop_previews(cur, teacher_id: str, class_id: str, week_start: date) -> int:
    """Back to the week the teacher built: the previews nobody approved go, so the built one is the
    newest again. Does nothing for a week that was never built."""
    if not _built_plans(cur, teacher_id, class_id, week_start, None, False):
        return 0
    cur.execute("UPDATE lesson_plans SET status = %s WHERE teacher_id = %s::uuid AND class_id = %s::uuid "
                "AND week_start_date = %s AND duration_type = 'week' AND status = 'suggested'",
                (RETIRED, teacher_id, class_id, week_start))
    return cur.rowcount
