"""Choose dates and bind each generated day to its teacher-selected pacing lesson."""

import re
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta

from src.lms_agents.tools import textbook_sheets, week_recap

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri")


class PacingConflict(ValueError):
    """A saved map or school calendar changed while the teacher planned."""


def _dated_slots(lessons: list[dict], eligible_dates: list[date]) -> list[str]:
    """The lessons the pacing sheet dates inside this week, then the ones after them.

    A teacher's pacing sheet that says when each lesson is taught decides the week
    (Phase 74); lessons are given their remaining periods, in date order.
    """
    if not eligible_dates:
        return []
    start, end = min(eligible_dates), max(eligible_dates)
    if any(lesson.get("planned_dates") for lesson in lessons):
        # A calendar that dates every day of a lesson (Phase 83) decides each day exactly,
        # including the second day of a lesson that began before the weekend.
        by_day: dict[date, str] = {}
        for lesson in lessons:
            for value in lesson.get("planned_dates") or ([lesson["planned_date"]] if lesson.get("planned_date") else []):
                by_day.setdefault(date.fromisoformat(value), lesson["id"])
        if not any(start <= day <= end for day in by_day):
            return []
        return [by_day.get(day) for day in sorted(eligible_dates)]
    dated = [
        (date.fromisoformat(lesson["planned_date"]), index, lesson)
        for index, lesson in enumerate(lessons) if lesson.get("planned_date")
    ]
    in_week = sorted((item for item in dated if start <= item[0] <= end), key=lambda item: (item[0], item[1]))
    if not in_week:
        return []
    slots = []
    for _, _, lesson in in_week:
        slots.extend([lesson["id"]] * max(1, lesson["periods"] - lesson.get("periods_taught", 0)))
    after = max(index for _, index, _ in in_week)
    for lesson in lessons[after + 1:]:
        if len(slots) >= len(eligible_dates):
            break
        if lesson["status"] == "pending":
            slots.extend([lesson["id"]] * max(1, lesson["periods"] - lesson.get("periods_taught", 0)))
    return slots[:len(eligible_dates)]


def pacing_options(pacing_map: dict, eligible_dates: list[date]) -> dict:
    lessons = [
        {**lesson, "unit_name": unit["name"]}
        for unit in pacing_map["units"]
        for lesson in unit["lessons"]
        if not lesson.get("archived")
    ]
    pending_slots = _dated_slots(lessons, eligible_dates)
    start = 0
    if not pending_slots and eligible_dates:
        # A week the sheet dates nothing in continues after the lessons it dates earlier,
        # never back at the year's first lessons nobody marked taught (Phase 81).
        earlier = [index for index, lesson in enumerate(lessons)
                   if lesson.get("planned_date") and date.fromisoformat(lesson["planned_date"]) < min(eligible_dates)]
        start = max(earlier) + 1 if earlier else 0
    for lesson in lessons[start:] if not pending_slots else []:
        if lesson["status"] == "pending":
            remaining = max(1, lesson["periods"] - lesson["periods_taught"])
            pending_slots.extend([lesson["id"]] * min(remaining, len(eligible_dates)))
            if len(pending_slots) >= len(eligible_dates):
                break
    if eligible_dates:
        monday = _monday(min(eligible_dates))
        for lesson in lessons:
            lesson["days_before"] = week_recap.days_before(lesson, monday)
    return {
        "revision": pacing_map["revision"],
        "program": pacing_map["program"],
        "edition": pacing_map["edition"],
        "lessons": lessons,
        "days": [
            {"date": day.isoformat(), "lesson_id": pending_slots[index] if index < len(pending_slots) else None}
            for index, day in enumerate(eligible_dates)
        ],
    }


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def resolve_pacing(options: dict, revision: int, slots: list[dict]) -> dict:
    if revision != options["revision"]:
        raise PacingConflict("The pacing map changed. Review the new week before building a preview.")
    lessons = {lesson["id"]: lesson for lesson in options["lessons"]}
    eligible = {item["date"] for item in options["days"]}
    picked: dict[str, dict] = {}
    slots = sorted(slots, key=lambda item: item["date"])
    chosen, counters = Counter(slot["lesson_id"] for slot in slots), {}
    for slot in slots:
        day = slot["date"]
        lesson = lessons.get(slot["lesson_id"])
        if day not in eligible:
            raise PacingConflict("The school days changed. Review the available dates before building a preview.")
        if lesson is None:
            raise PacingConflict("A lesson is no longer available. Review your choices before building a preview.")
        if day in picked:
            raise ValueError("Choose one lesson for each school day.")
        # A day's number counts the lesson's days before this week and the ones chosen this week, never its place on
        # the calendar: a lesson picked again on Monday once came back as day 1, and one that lost its Monday to it
        # began on day 2 (Phase 131).
        before = lesson.get("days_before", lesson.get("periods_taught", 0))
        counters[lesson["id"]] = counters.get(lesson["id"], before) + 1
        period = counters[lesson["id"]]
        picked[day] = {
            "date": day, "lesson_id": lesson["id"], "program": options["program"], "edition": options["edition"],
            "period_number": period, "estimated_periods": max(lesson["periods"], before + chosen[lesson["id"]]),
            **({"carried_over": True} if period > lesson.get("base_periods", lesson["periods"]) else {}),
            **{key: deepcopy(lesson.get(key)) for key in (
                "unit_name", "title", "objective", "hmh_url", "kind", "target_standards", "review_standards",
                "i_can", "textbook", "book_pages", "hmh_pieces", "hmh_own", "standards_from",
            )},
            **({"source": "google_drive"} if lesson.get("source") == "google_drive" else {}),
        }
        _textbook_day(picked[day])
    if not picked:
        raise ValueError("Choose at least one day and lesson.")
    for day, ref in picked.items():
        if later := _coming(options["lessons"], ref["lesson_id"], day, {d: r["lesson_id"] for d, r in picked.items()}):
            ref["comes_later"] = later
    return {WEEKDAYS[date.fromisoformat(day).weekday()]: ref for day, ref in picked.items()}


MAX_COMING = 5
_NO_NEW_SKILL = re.compile(r"\b(?:review|test|quiz|games?|project|catch[- ]?up)\b", re.I)


def _letters(text) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def _coming(lessons: list[dict], lesson_id: str, day: str, chosen: dict[str, str]) -> list[dict]:
    """The next lessons a class has not reached on a day (Phase 131): the ones chosen later in the week, then the ones
    dated after it, or the ones that follow in a map with no dates. Review and test days name no skill of their own."""
    reached = {owner for when, owner in chosen.items() if when <= day}
    by_id = {lesson["id"]: lesson for lesson in lessons}
    after = [by_id[owner] for when, owner in sorted(chosen.items()) if when > day]
    dated = sorted((dates[0], index) for index, lesson in enumerate(lessons) if (dates := week_recap.lesson_dates(lesson)))
    if dated:
        after += [lessons[index] for when, index in dated if when > day]
    else:
        at = next((index for index, lesson in enumerate(lessons) if lesson["id"] == lesson_id), len(lessons))
        after += [lesson for lesson in lessons[at + 1:] if lesson.get("status") == "pending"]
    out, seen = [], set()
    today = _letters((by_id.get(lesson_id) or {}).get("title"))
    for lesson in after:
        title = str(lesson.get("title") or "")
        if lesson["id"] in reached or lesson["id"] in seen or _letters(title) == today or lesson.get("left_out") or lesson.get("kind") == "assessment" \
                or _NO_NEW_SKILL.search(title) or week_recap.is_event(title):
            continue
        seen.add(lesson["id"])
        out.append({"title": title, "textbook": (lesson.get("textbook") or {}).get("title"), "source": lesson.get("source")})
        if len(out) == MAX_COMING:
            break
    return out


def _textbook_day(ref: dict) -> None:
    """The day's own HMH lessons of a calendar lesson matched to several (Phase 115): its pages, pieces and I Can."""
    from src.lms_agents.tools.textbook_match import merged, parts_for_day
    book = ref.get("textbook") or {}
    parts = book.pop("parts", None)
    if not parts or len(parts) < 2:
        return
    today = parts_for_day(parts, ref["period_number"], ref["estimated_periods"])
    if not today or len(today) == len(parts):
        return
    both = merged(today)
    if ref.get("hmh_url") in {p["hmh_url"] for p in parts}:       # the teacher's own link stays
        ref["hmh_url"] = both["hmh_url"]
    ref["book_pages"], ref["hmh_pieces"], ref["hmh_own"] = both["book_pages"], both["hmh_pieces"], both["hmh_own"]
    if both["i_can"]:
        ref["i_can"] = both["i_can"]
    book.update(key=today[0].get("key"), title=both["title"], label=" + ".join(p["label"] for p in today), unit=today[0]["unit"])


def textbook_lines(ref: dict) -> list[str]:
    """What the textbook gives this lesson, in the class's way of using HMH (Phase 108): the student book's pages and
    the HMH pieces by their own names. The publisher's words, so they need no class list to be sent. None for a class
    that has Lulia make its own (Phase 127)."""
    if textbook_sheets.of_lesson(ref):
        return []
    lines = [f"Student book pp. {ref['book_pages']}"] if ref.get("book_pages") else []
    for piece in ref.get("hmh_pieces") or []:
        if isinstance(piece, dict) and piece.get("title"):
            where = "HMH online" if piece.get("kind") == "online" else "HMH print"
            lines.append(f"{piece['title']} ({piece.get('component') or where}, {where})"[:200])
    return lines[:10]


def pacing_model_days(refs: dict, hide, *, drive_text: bool = False) -> dict:
    """Allow only instructional fields into model prompts.

    A lesson read from Google Drive keeps its own words only when ``drive_text`` is
    set, which the planner does when the teacher has a class list for ``hide`` to
    turn into tokens (Phase 80). Otherwise its words stay out and the fixed text
    stands in, because nothing could catch a name in them.
    """
    def words(ref, key, fixed):
        if ref.get("source") == "google_drive" and not drive_text:
            return fixed
        return hide(ref.get(key) or "")

    def book(ref, key, fallback):
        """A textbook lesson's own title and I Can (Phase 106): the publisher's words, not the teacher's, so
        they need no class list to be sent, and they name the lesson more plainly than a calendar cell."""
        value = (ref.get("textbook") or {}).get("title") if key == "title" else ref.get("i_can")
        return hide(" ".join(str(value).split())[:300]) if value else fallback

    def coming(ref):
        """The names of lessons still to come. A Drive lesson's own words only when names can be hidden."""
        titles = [hide(" ".join(str(item["textbook"]).split())[:160]) if item.get("textbook")
                  else "" if item.get("source") == "google_drive" and not drive_text else hide(item.get("title") or "")
                  for item in ref.get("comes_later") or []]
        return list(dict.fromkeys(title for title in titles if title))

    return {
        day: {
            "date": ref["date"],
            "unit": words(ref, "unit_name", ""),
            "title": book(ref, "title", words(ref, "title", "Scheduled standards practice")),
            "objective": book(ref, "i_can", words(
                ref, "objective", "Use the verified standards and the teacher's planning note for the instructional objective.")),
            "kind": ref.get("kind") or "lesson",
            "period_number": ref["period_number"],
            "estimated_periods": ref["estimated_periods"],
            "target_standards": ref.get("target_standards") or [],
            "review_standards": ref.get("review_standards") or [],
            **({"carried_over": True} if ref.get("carried_over") else {}),
            **({"comes_later": later} if (later := coming(ref)) else {}),
            **({"from_textbook": textbook_lines(ref)} if textbook_lines(ref) else {}),
            **({"lulia_sheets": textbook_sheets.planner_lines(ref)} if textbook_sheets.of_lesson(ref) else {}),
        }
        for day, ref in refs.items()
    }


def lesson_before(options: dict, refs: dict) -> dict | None:
    """The lesson taught just before a week's first day, as a ref: the same lesson when that day continues one,
    else the lesson before it in the pacing map. None when there is none."""
    if not refs:
        return None
    first = min(refs.values(), key=lambda ref: ref["date"])
    lessons = options.get("lessons") or []
    at = next((i for i, lesson in enumerate(lessons) if lesson["id"] == first["lesson_id"]), None)
    if at is None:
        return None
    if int(first.get("period_number") or 1) <= 1:
        at -= 1
    if at < 0:
        return None
    while at > 0 and lessons[at].get("left_out"):       # nobody was taught it, so no warm-up reviews it
        at -= 1
    lesson = lessons[at]
    return {"date": first["date"], "period_number": 1, "estimated_periods": lesson.get("periods") or 1,
            **{key: deepcopy(lesson.get(key)) for key in (
                "unit_name", "title", "objective", "kind", "target_standards", "i_can", "textbook")},
            **({"source": "google_drive"} if lesson.get("source") == "google_drive" else {})}


def lesson_before_words(ref: dict | None, hide, *, drive_text: bool = False) -> dict | None:
    """That lesson as a warm-up may be told about it, under the same rule as a day of the week: a Drive lesson's own
    words only when a class list can hide names."""
    if not ref:
        return None
    shown = pacing_model_days({"before": ref}, hide, drive_text=drive_text)["before"]
    standards = [str(code) for code in shown["target_standards"]]
    if ref.get("source") == "google_drive" and not drive_text and not (ref.get("textbook") or {}).get("title"):
        # Its words stay out; its standards still say what to review.
        return {"topic": "The last lesson's skill", "standards": standards} if standards else None
    return {"topic": shown["title"], "standards": standards}


COMING_RULE = (
    "comes_later names lessons this class has not reached on that day. Do not teach, preview, model or ask for those "
    "skills on that day, in the lesson, its sheets or its exit ticket. The later days of a lesson that takes several go "
    "deeper into its own skill with new numbers, models or situations, never on to a lesson listed in comes_later. ")
CARRIED_RULE = (
    "A day marked carried_over is an extra day the teacher asked for because the class did not finish that lesson. Do "
    "not start the lesson again: find what students still miss, model it another way with new numbers, and give more "
    "practice on the same skill. Its sheets are new ones made for that day: never send students back to a sheet from "
    "the week before. ")


def last_week_section(week: dict | None) -> str:
    text = ""
    if lines := (week or {}).get("lines"):
        text += ("\nHOW LAST WEEK WENT (the teacher's answers, and class averages of graded work):\n"
                 + "\n".join(f"- {line}" for line in lines)
                 + "\nUse it to choose what the warm-ups review and what to model again. Keep to the lessons above.")
    if titles := (week or {}).get("titles"):
        text += ("\nLAST WEEK'S LESSONS WERE CALLED: " + "; ".join(titles)
                 + ". Use other situations and settings this week.")
    return text


def last_week_words(week: dict | None, hide, *, drive_text: bool = False) -> dict:
    """The week before, for the planner (Phase 131): a line a lesson with what the teacher answered and the class's
    averages, and what its days were called. Under the same rule for a Drive lesson's words. Never a student."""
    lines = []
    for row in (week or {}).get("lessons") or []:
        title = (row.get("textbook") or {}).get("title") or row.get("title") or ""
        if row.get("source") == "google_drive" and not drive_text and not (row.get("textbook") or {}).get("title"):
            title = "A lesson"
        lines.append(f"{hide(title)}: {row['how']}." + (f" {row['results']}." if row.get("results") else ""))
    return {"lines": lines, "titles": [hide(title) for title in (week or {}).get("titles") or []]}


def bind_pacing_day(day: dict, ref: dict, instructional: dict) -> dict:
    """Fix the model's day, citations, and material scope to the saved lesson."""
    day = deepcopy(day)
    codes = ref.get("target_standards") or []
    day.update({
        "date": ref["date"],
        "topic": instructional["title"],
        "objective": instructional["objective"],
        "standards": list(codes),
        "pacing_lesson": {key: deepcopy(value) for key, value in ref.items() if key != "comes_later"},
    })
    # Skills the class has not reached yet, for the day's sheets to keep off (Phase 131).
    day.pop("comes_later", None)
    if instructional.get("comes_later"):
        day["comes_later"] = list(instructional["comes_later"])
    for phase in day.get("procedures") or []:
        proposed = phase.get("standards_addressed") or []
        phase["standards_addressed"] = [code for code in codes if code in proposed] or list(codes)
    for order in day.get("work_orders") or []:
        order["standards_ids"] = list(codes)
        if ref.get("kind") != "assessment":
            for key in ("output_template_id", "variant"):
                if order.get(key) == "quiz_test":
                    order[key] = "exit_ticket"
    return day


def order_pacing_days(days: list[dict], refs: dict, period_minutes: int) -> list[dict]:
    """Return exactly the requested dates in order, or reject an incomplete preview."""
    by_key = {}
    for day in days:
        if not isinstance(day, dict):
            raise ValueError("Lulia returned an incomplete pacing preview. Build the preview again.")
        key = str(day.get("day") or "").strip().lower()[:3]
        if key not in refs or key in by_key:
            raise ValueError("Lulia missed a scheduled lesson. Build the preview again.")
        phases = day.get("procedures")
        if not isinstance(phases, list) or not phases or any(
            not isinstance(phase, dict) or type(phase.get("duration_minutes")) is not int
            or phase["duration_minutes"] < 1 for phase in phases
        ) or sum(phase["duration_minutes"] for phase in phases) != period_minutes:
            raise ValueError("Lulia returned a lesson whose minutes did not fit. Build the preview again.")
        orders = day.get("work_orders")
        if not isinstance(orders, list) or not orders or any(
            not isinstance(order, dict) or not isinstance(order.get("config", {}), dict)
            or not isinstance(order.get("accommodations", []), list) for order in orders
        ):
            raise ValueError("Lulia returned a lesson without materials. Build the preview again.")
        by_key[key] = {**day, "day": key}
    if by_key.keys() != refs.keys():
        raise ValueError("Lulia missed a scheduled lesson. Build the preview again.")
    return [by_key[key] for key in refs]
