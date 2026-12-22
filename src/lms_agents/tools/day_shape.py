"""The shape of a planned school day, held by code (Phase 84).

Brian teaches 90-minute math blocks and 40-minute science: he opens every lesson
with a warm-up of about 10 minutes and changes what the class is doing every 20 to
30 minutes, or he loses them. Admin wants the learning objective on the board. So
every planned day has:

- a warm-up first (10 minutes, 5 in a class under 50 minutes),
- no activity longer than 30 minutes after it (asked of the planner),
- one or two learning objectives written as "I can ..." for the board,
- partner work, group work or stations on some days when the teacher asks for them,
- and, for Next Week, materials decided by code from the teacher's choices: a
  warm-up sheet every day that reviews the lesson before it (Phase 117), a
  worksheet once per lesson (a pacing lesson over two days shares one, which the
  teacher can assign due over those days; a day of an unpaced week is its own
  lesson), an exit ticket every lesson day, a quiz instead on a test day. What the
  teacher adds or drops by message stays added or dropped (``week_materials``). A teacher
  guide (Phase 119) for every day the teacher teaches, which no student sees. In a
  class that has Lulia make its own sheets in place of the textbook's, a sheet for
  each piece the textbook has for the lesson (Phase 127, ``textbook_sheets``).
  Slides are made after approval from a finished sheet.
"""
from __future__ import annotations

import re
from copy import deepcopy

from src.lms_agents.tools import sheet_counts, textbook_sheets, week_materials
from src.lms_agents.tools.teacher_guide import needs_guide

GROUPINGS = {"partner": "partner work", "group": "small-group work", "stations": "stations"}
WARM_UP = re.compile(r"warm|bell ?ringer|do ?now|starter|entry|opener", re.I)
MAX_ACTIVITY = 30
WORKSHEETS = {"worksheet", "morning_work", "homework_packet"}
CHECKS = {"exit_ticket", "quiz_test"}


def warm_up_minutes(period: int) -> int:
    return 10 if period >= 50 else 5


def prompt_section(period: int, grouping: list[str] | None = None, *, by_lesson: bool = False,
                   single_day: bool = False, counts: dict | None = None, warm_up: bool = False, lesson_before: str = "", guide: bool = False) -> str:
    """The day's shape, for the planner. With ``warm_up``, every day has a warm-up sheet; with ``guide``, the teacher
    gets a guide to each day's direct instruction."""
    warm = warm_up_minutes(period)
    blocks = max(1, round((period - warm) / 25))
    lines = [
        "",
        "SHAPE OF EVERY DAY (the teacher's rule):",
        f"- WARM-UP: the first phase is named \"Warm-up\" and lasts {warm} minutes: a short review of the last lesson's "
        "skill or a preview of today's.",
        f"- ACTIVITIES: after the warm-up, change what students are doing at least every {MAX_ACTIVITY} minutes; no phase "
        f"is longer than {MAX_ACTIVITY} minutes. A {period}-minute class has about {blocks} activities after the warm-up "
        "(for example teach and model, guided or partner practice, independent practice, a closing check).",
        "- LEARNING OBJECTIVES: every day has \"learning_objectives\": 1 or 2 student-facing statements that start with "
        "\"I can\" (\"Puedo\" for objectives written in Spanish), tied to that day's lesson and standards, "
        "short enough to post on the board.",
    ]
    chosen = [GROUPINGS[g] for g in grouping or [] if g in GROUPINGS]
    if chosen:
        when = "in this lesson" if single_day else "on some days (about half the week)"
        instruction = f"- GROUPING: {when} use {', '.join(chosen)}. "
        instruction += "Follow any more specific grouping request from the teacher for this plan. "
        if "stations" in (grouping or []):
            # A short period cannot fit three fixed 15-minute rotations plus a warm-up.
            options = "2" if period < 50 else "3" if period < 75 else "3 or 4"
            instruction += (
                f"Plan {options} named stations with a distinct task at each. "
                "Include transitions and all rotations in the available practice time. "
                "Give the minutes per rotation and leave time for instruction and a closing check. "
            )
        lines.append(instruction + "Describe how students are grouped and what each group does.")
    if by_lesson:
        lines.append(
            f"- QUESTION COUNTS: the teacher set how long each sheet is: {sheet_counts.words(counts)}. A question_count you "
            "write is replaced by these. Give the phase that uses a sheet enough minutes for it, and never describe a "
            "worksheet as having no question set."
        )
        if warm_up:
            lines.append(
                f"- WARM-UP SHEET: every day has its own printed warm-up sheet of "
                f"{sheet_counts.count_for('warm_up', counts)} questions that reviews the lesson before that day, never the "
                "day's new skill. Write the Warm-up phase around it: what those questions review and how the class goes "
                "over them. Do not give the Warm-up phase other papers or cut-outs."
                + (f" The first day's warm-up reviews: {lesson_before}." if lesson_before else "")
            )
        if guide:
            lines.append(
                "- TEACHER GUIDE: the teacher gets a printed guide and board pictures for the part of the day they teach. Name "
                "that phase \"Direct Instruction\" and say in it the one example to model and the numbers or text it uses."
            )
        lines.append(
            "- MATERIALS: give a worksheet on a lesson's first day this week (its other days this week share it), an "
            "exit ticket to close every lesson day, and a quiz instead of the exit ticket on a test day. When "
            "student_slides is available, that same day also gets one: a separate Chromebook activity "
            "students type answers into, with questions of its own. Do not plan teaching slides."
        )
    return "\n".join(lines) + "\n"


def _i_can(text: str) -> str:
    text = " ".join(str(text or "").split()).rstrip(".")
    text = re.sub(r"^(students will( be able to)?|swbat|we will|learners will)\s+", "", text, flags=re.I)
    if not text:
        return ""
    # Revisions may contain the English prefix previously added to a Spanish objective.
    text = re.sub(r"^i can (?=(?:yo )?puedo )", "", text, flags=re.I)
    if re.match(r"(?:i can|(?:yo )?puedo)\b", text, re.I):
        return text[0].upper() + text[1:] + "."
    return f"I can {text[0].lower() + text[1:]}."


def learning_objectives(day: dict) -> list[str]:
    """One or two "I can" statements for the day: the planner's, else from its objective."""
    found = []
    # The textbook's own I Can line for the lesson comes first when the teacher's bookmark read it (Phase 106).
    book = (day.get("pacing_lesson") or {}).get("i_can")
    if isinstance(book, str) and (statement := _i_can(book)) and len(statement) <= 200:
        found.append(statement)
    for item in day.get("learning_objectives") or []:
        statement = _i_can(item) if isinstance(item, str) else ""
        if statement and len(statement) <= 200 and statement not in found:
            found.append(statement)
    if not found:
        source = day.get("objective") or day.get("learning_objective") or (day.get("pacing_lesson") or {}).get("objective")
        if source:
            found.append(_i_can(str(source).split(". ")[0])[:200])
    return found[:2]


def _with_warm_up(procedures: list, period: int) -> list:
    """A warm-up first, of the right length, keeping the day's total minutes."""
    phases = [dict(p) for p in procedures if isinstance(p, dict)]
    warm = warm_up_minutes(period)
    if phases and WARM_UP.search(str(phases[0].get("phase") or "")):
        phases[0]["phase"] = "Warm-up"
        have = phases[0].get("duration_minutes")
        if isinstance(have, (int, float)) and have != warm and len(phases) > 1:
            longest = max(range(1, len(phases)), key=lambda i: phases[i].get("duration_minutes") or 0)
            room = (phases[longest].get("duration_minutes") or 0) - (warm - have)
            if room >= 5:
                phases[longest]["duration_minutes"] = room
                phases[0]["duration_minutes"] = warm
        return phases
    codes = (phases[0].get("standards_addressed") if phases else None) or []
    warm_up = {"phase": "Warm-up", "duration_minutes": warm,
               "description": "Warm-up: a short review of the last lesson's skill.", "standards_addressed": codes}
    if phases:
        longest = max(range(len(phases)), key=lambda i: phases[i].get("duration_minutes") or 0)
        minutes = phases[longest].get("duration_minutes") or 0
        if minutes - warm < 5:
            return phases          # no room to take a warm-up from: leave the planner's day as it is
        phases[longest]["duration_minutes"] = minutes - warm
    return [warm_up] + phases


_order = week_materials.order


def _template(order: dict) -> str:
    return str(order.get("output_template_id") or "worksheet")


def schedule_assessment(days: list[dict], teaching_days: list[str]) -> list[dict]:
    """On initial unpaced previews only, supply a missing teacher-requested assessment.

    A later revision may move or drop it. Never reinsert one when settling revisions.
    """
    planned = {str(day.get("day") or "").strip().lower()[:3]: day for day in days if isinstance(day, dict)}
    if not teaching_days or teaching_days[-1] not in planned:
        raise ValueError("The preview missed a teaching day. Build the preview again to schedule this assessment.")
    if any(_template(order) == "quiz_test" for key in teaching_days
           for order in planned.get(key, {}).get("work_orders") or [] if isinstance(order, dict)):
        return days
    last = planned[teaching_days[-1]]
    orders = [o for o in last.get("work_orders") or [] if isinstance(o, dict) and _template(o) != "exit_ticket"]
    orders.append(_order("quiz_test", last.get("standards") or [], 10))
    return [{**day, "work_orders": orders} if day is last else day for day in days]


def apply_assessment(days: list[dict], settings: dict) -> None:
    """Attach the teacher's choices to settled quiz orders, including day-specific changes."""
    from src.lms_agents.tools.assessment_plan import week_settings
    for day in days:
        for order in day.get("work_orders") or []:
            if _template(order) != "quiz_test":
                continue
            config = order.get("config") or {}
            count = order.get("question_count")
            selected = settings
            if config.get("count_from") == "teacher" and count != settings["question_count"]:
                selected = week_settings(settings, revised_count=count)
            # A cumulative test can cite earlier lessons. Use the teacher's validated codes
            # for its own material, keeping the day's lesson and calendar references intact.
            codes = list(dict.fromkeys(s["code"] for s in selected.get("skills") or [] if s.get("code")))
            if codes:
                order["standards_ids"] = codes
            order.update(variant="quiz_test", assessment_plan=selected, question_count=selected["question_count"],
                         config={**config, "question_count": selected["question_count"]})


PRACTICE_PIECES = {"Practice and Homework Journal", "Student Edition"}


def hmh_covers(paced: dict) -> set[str]:
    """What the textbook gives a lesson in the way the class uses HMH (Phase 108; Brian: "use HMH's" rather than a
    second sheet): student book pages or a practice piece cover the worksheet, an HMH Exit Ticket covers the exit
    ticket. Lulia makes no sheet for a covered part; it still makes slides and quizzes when asked. Nothing is covered
    in a class that has Lulia make its own (Phase 127)."""
    if textbook_sheets.of_lesson(paced):
        return set()
    pieces = [p for p in (paced or {}).get("hmh_pieces") or [] if isinstance(p, dict)]
    components = {p.get("component") for p in pieces}
    covered = set()
    if (paced or {}).get("book_pages") or components & PRACTICE_PIECES or any(
            p.get("kind") == "online" and re.search(r"on your own|more practice", p.get("title") or "", re.I) for p in pieces):
        covered.add("worksheet")
    if "Exit Ticket" in components:
        covered.add("exit_ticket")
    return covered


def settle_materials(days: list[dict], include: list[str], counts: dict | None = None) -> list[dict]:
    """Each day's work orders, decided by code from the teacher's choices (see module doc).
    Student slides (Phase 85) are a separate Chromebook activity, once per lesson like
    the worksheet, with questions of their own. How many questions a sheet has is code's
    too (Phase 109): the planner once wrote 2 for a worksheet, and it was made with 2."""
    want_sheet, want_check = "worksheet" in include, "quiz_test" in include
    want_slides, want_warm_up = "student_slides" in include, "warm_up" in include
    want_guide = "teacher_guide" in include
    seen_lessons: set[str] = set()
    seen_own: set[tuple] = set()
    out: list[dict] = []
    before = None
    for day in days:
        day = dict(day)
        review = week_materials.review_for(day, before)
        before = day
        orders = [dict(o) for o in day.get("work_orders") or [] if isinstance(o, dict)
                  and not (o.get("config") or {}).get("collection_item")]
        codes = [str(c) for c in day.get("standards") or [] if c]
        paced = day.get("pacing_lesson") or {}
        test_day = paced.get("kind") == "assessment" or (not paced and any(_template(o) == "quiz_test" for o in orders))
        settled = []
        lesson = str(paced.get("lesson_id") or "")
        # A lesson that began in a week built before has its worksheet there (Phase 145: one worksheet a lesson).
        first_day = not lesson or (lesson not in seen_lessons and not paced.get("sheet_made"))
        if lesson:
            seen_lessons.add(lesson)
        covered = hmh_covers(paced)
        day.pop("hmh_covers", None)
        if covered:
            day["hmh_covers"] = sorted(covered)
        # What the textbook has for this lesson, made by Lulia, whether or not Pack setup asks for it (Phase 127).
        own = set() if test_day else set(textbook_sheets.of_lesson(paced))
        # A calendar lesson of several HMH lessons has each one's sheets, on its first day.
        own_lesson = (lesson, str((paced.get("textbook") or {}).get("label") or ""))
        own_first = own_lesson not in seen_own
        if own:
            seen_own.add(own_lesson)
        if want_warm_up or "warm_up" in own:        # a test day opens with its warm-up too
            warm = [o for o in orders if _template(o) == "warm_up"]
            settled.append(warm[0] if warm else _order("warm_up", review["standards"], 4))
        if want_guide and not test_day and needs_guide(day):
            settled.append(_order("teacher_guide", codes, 0))
        if not test_day and "worksheet" not in covered and ((want_sheet and first_day) or ("worksheet" in own and own_first)):
            sheets = [o for o in orders if _template(o) in WORKSHEETS]
            settled.append(sheets[0] if sheets else _order("worksheet", codes, 10))
        for job in textbook_sheets.JOBS:
            if job in own and own_first:
                same = [o for o in orders if _template(o) == job]
                settled.append(same[0] if same else _order(job, codes, sheet_counts.count_for(job, counts)))
        if want_slides and first_day and not test_day:
            slides = [o for o in orders if _template(o) == "student_slides"]
            settled.append(slides[0] if slides else _order("student_slides", codes, 8))
        if (want_check or "exit_ticket" in own) and not (not test_day and "exit_ticket" in covered):
            kind = "quiz_test" if test_day else "exit_ticket"
            same = [o for o in orders if _template(o) == kind]
            settled.append(same[0] if same else _order(kind, codes, 10 if test_day else 4))
        day["work_orders"] = week_materials.with_asked(day, settled, codes, counts, review)
        if any(_template(o) == "warm_up" for o in day["work_orders"]):
            day["warm_up_review"] = review
        out.append(day)
    if want_sheet and days and not any(_template(o) in WORKSHEETS for d in out for o in d["work_orders"]) \
            and not any((d.get("pacing_lesson") or {}).get("sheet_made") for d in out) \
            and not any("worksheet" in ((d.get("asked_materials") or {}).get("drop") or []) for d in out) \
            and not any("worksheet" in (d.get("hmh_covers") or []) for d in out):
        first = out[0]
        sheet = _order("worksheet", [str(c) for c in first.get("standards") or [] if c], 10)
        before_it = [o for o in first["work_orders"] if _template(o) in ("warm_up", "teacher_guide")]
        rest = [o for o in first["work_orders"] if _template(o) not in ("warm_up", "teacher_guide")]
        first["work_orders"] = before_it + [sheet_counts.settle(sheet, counts)] + rest
    from src.lms_agents.tools import lesson_collection
    for day, original_day in zip(out, days):
        if day.get("collection_additions"):
            day["work_orders"].extend(o for o in original_day.get("work_orders") or [] if isinstance(o, dict)
                                      and (o.get("config") or {}).get("collection_item"))
            lesson_collection.apply_additions(day, day["collection_additions"])
    return out


def settle_days(days: list[dict], period: int, include: list[str] | None = None, *, by_lesson: bool = False,
                counts: dict | None = None) -> list[dict]:
    """Warm-up first and learning objectives on every day; with ``by_lesson``, materials by code."""
    shaped = []
    for day in days or []:
        if not isinstance(day, dict):
            continue
        day = deepcopy(day)
        day["procedures"] = _with_warm_up(day.get("procedures") or [], period)
        day["learning_objectives"] = learning_objectives(day)
        shaped.append(day)
    if by_lesson and include:
        shaped = settle_materials(shaped, include, counts)
    return shaped
