"""The sheets of a planned day, and what a teacher may add or drop by message (Phase 117).

Code decides a day's materials from Pack setup (``day_shape.settle_materials``). Until this, a sheet asked
for by message was taken out again by that rule while Lulia's reply said it was there. What the teacher
asks for is now kept on the day (``asked_materials``, ``asked_counts``), the rule honours it, and code says
what changed, never the model.
"""
from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Optional

from src.lms_agents.tools import sheet_counts, textbook_sheets

# In the order of a lesson. Challenge and fluency sheets are built as worksheets (Phase 127).
KINDS = ("warm_up", "teacher_guide", "worksheet", "challenge", "fluency", "student_slides", "exit_ticket",
         "quiz_test")
LABELS = {"warm_up": "warm-up", "teacher_guide": "teacher guide", "worksheet": "worksheet", "student_slides": "student slides",
          **{kind: job["label"] for kind, job in textbook_sheets.JOBS.items()},
          "exit_ticket": "exit ticket", "quiz_test": "quiz", "task_cards": "task cards",
          "study_guide": "study guide", "vocab_cards": "vocabulary cards", "homework_packet": "homework packet",
          "slide_deck": "teaching slides", "key_terms": "guided notes"}
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}
# Formats a worksheet may be written in; they stand where the worksheet stands.
WORKSHEETS = {"worksheet", "morning_work", "homework_packet"}

# "Warm-up worksheet" is a warm-up and "worksheet teacher guide" a guide, so their words are read first and taken out.
_PAGE = r"\s+(?:work\s?)?(?:sheets?|pages?)"
_WORDS = (
    ("teacher_guide", r"(?:(?:work\s?)?sheets?\s+)?(?:teacher|teaching)(?:'s|’s)?[\s-]+(?:guides?|notes?|sheets?|pages?)(?:\s+(?:work\s?)?sheets?)?"
                      r"|direct[\s-]instruction\s+(?:guides?|sheets?|pages?)|(?<!study )guides?"),
    ("warm_up", r"warm[\s-]?ups?(?:\s+(?:work\s?)?sheets?)?|bell[\s-]?ringers?|do[\s-]?nows?"),
    ("challenge", rf"(?:challenge|enrichment){_PAGE}|challenge\s+problems?"),
    ("fluency", rf"fluency{_PAGE}"),
    ("exit_ticket", r"exit\s+(?:tickets?|slips?)"),
    ("student_slides", r"(?:student|chromebook)\s+slides?|chromebook\s+activit\w+|slides?"),
    ("quiz_test", r"quiz(?:zes)?|tests?|exams?|assessments?"),
    ("worksheet", r"work\s?sheets?|practice\s+sheets?|homework(?:\s+packets?)?|morning\s+work"),
)
_DROP = re.compile(r"\b(?:remove|drop|delete|skip|cut|lose|without|no|not|don'?t|get rid of|take\b.{0,30}\b(?:off|out|away))\b", re.I)
_EVERY_DAY = re.compile(r"\b(?:every|each|all(?:\s+the)?)\s+(?:school\s+)?(?:days?|week)\b|\bdaily\b|\bthe whole week\b", re.I)
_ADD = re.compile(r"\b(?:add|include|need|want|give|make|also|another|extra|put|with)\b", re.I)


def kind_of(order: Any) -> str:
    template = str((order or {}).get("output_template_id") or "worksheet")
    if template == "homework_packet" and ((order or {}).get("config") or {}).get("collection_item"):
        return template
    return "worksheet" if template in WORKSHEETS else template


def without_retired_orders(days: list[dict]) -> list[dict]:
    """Omit retired worksheet orders when a saved preview is opened or built."""
    active_days = []
    for day in days:
        orders = day.get("work_orders") or []
        active = [order for order in orders if kind_of(order) != "reteach"]
        active_days.append({**day, "work_orders": active} if len(active) != len(orders) else day)
    return active_days


def preview_without_retired_orders(data: dict) -> dict:
    """Read a suggested plan and its Undo snapshots without retired sheet orders."""
    preview = dict(data)
    days = preview.get("daily_plans")
    if isinstance(days, list):
        preview["daily_plans"] = without_retired_orders(days)
    snapshots = preview.get("undo")
    if isinstance(snapshots, list):
        # Some older plans kept individual day records here.
        preview["undo"] = [without_retired_orders(week) if isinstance(week, list) else week for week in snapshots]
    return preview


def named(message: Any) -> set[str]:
    """The kinds of sheet a message names. Empty when it names none."""
    text, found = str(message or ""), set()
    for kind, pattern in _WORDS:
        text, hits = re.subn(rf"(?<![a-z])(?:{pattern})(?![a-z])", " ", text, flags=re.I)
        if hits:
            found.add(kind)
    return found


def days_meant(message: Any, named_days: set[str]) -> set[str]:
    """The days a message about sheets is held to: the ones it names, unless it also says every day ("a warm-up every
    day and no exit ticket on Wednesday"). Empty means any day."""
    return set() if _EVERY_DAY.search(str(message or "")) else set(named_days)


def asks_to_drop(message: Any) -> bool:
    return bool(_DROP.search(str(message or "")))


def about_sheets(message: Any) -> bool:
    """Whether a message asks for a sheet to be added or dropped."""
    return bool(named(message)) and bool(_ADD.search(str(message or "")) or asks_to_drop(message))


def order(template: str, codes: list[str], count: int) -> dict:
    if template == "teacher_guide":         # for the teacher: no questions, nothing to answer (Phase 119)
        return {"output_template_id": template, "variant": template, "question_count": 0, "standards_ids": list(codes),
                "difficulty_distribution": {}, "config": {"question_count": 0}, "accommodations": [], "confirmed": False}
    if template in textbook_sheets.JOBS:
        split = textbook_sheets.split(template, count)
    elif template == "warm_up":       # review a student does alone in a few minutes
        split = {"easy": (count + 1) // 2, "medium": count // 2, "hard": 0}
    else:
        split = {"easy": 3, "medium": 4, "hard": 3} if count >= 8 else {"easy": 1, "medium": 2, "hard": 1}
    return {
        "output_template_id": template, "variant": template, "question_count": count, "standards_ids": list(codes),
        "difficulty_distribution": split,
        "config": {"question_count": count, "include_answer_key": True}, "accommodations": [], "confirmed": False,
    }


def review_for(day: dict, before: Optional[dict]) -> dict:
    """What a day's warm-up reviews: the day before it in the week, else the lesson before the week, else the
    earlier skills today's own lesson builds on, never that lesson's new skill."""
    for source in (before, day.get("lesson_before")):
        source = source if isinstance(source, dict) else {}
        topic = str(source.get("topic") or source.get("title") or "").strip()
        if topic:
            return {"topic": topic, "standards": [str(c) for c in source.get("standards") or [] if c]}
    own = str(day.get("topic") or day.get("title") or "").strip()
    return {"topic": f"Earlier skills students need before: {own}" if own else "", "standards": []}


def with_asked(day: dict, orders: list[dict], codes: list[str], counts: dict | None, review: dict) -> list[dict]:
    """A day's settled orders with what the teacher asked for by message, in the order of a lesson, and with
    code's question counts. A warm-up always takes the standards it reviews."""
    asked = day.get("asked_materials") if isinstance(day.get("asked_materials"), dict) else {}
    drop, add = set(asked.get("drop") or []), [k for k in asked.get("add") or [] if k in KINDS]
    own = [dict(o) for o in day.get("work_orders") or [] if isinstance(o, dict)]
    out = [o for o in orders if kind_of(o) not in drop]
    for kind in add:
        if any(kind_of(o) == kind for o in out):
            continue
        kept = next((o for o in own if kind_of(o) == kind), None)
        out.append(kept or order(kind, codes, sheet_counts.count_for(kind, counts)))
    asked_counts = day.get("asked_counts") if isinstance(day.get("asked_counts"), dict) else {}
    settled = []
    for item in out:
        kind = kind_of(item)
        if kind == "warm_up":
            item = {**item, "standards_ids": list(review.get("standards") or codes)}
        if count := sheet_counts.whole(asked_counts.get(kind)):
            item = {**item, "config": {**(item.get("config") or {}), "question_count": count, "count_from": "teacher"}}
        settled.append(sheet_counts.settle(item, counts))
    return sorted(settled, key=lambda o: KINDS.index(kind_of(o)) if kind_of(o) in KINDS else len(KINDS))


def clean_changes(raw: Any, message: str, days: list[dict], allowed_days: set[str]) -> list[dict]:
    """The material changes a model read out of a message, held to the message itself: only days it names, only
    kinds of sheet it names, a sheet dropped only when it asks for that, a count only when it is about one. Adding a
    sheet the day has, or dropping one it does not, is no change."""
    kinds, out = named(message), []
    have = {str(d.get("day") or "").strip().lower()[:3]: _have(d) for d in days}
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        day, kind, do = str(item.get("day") or "").strip().lower()[:3], item.get("kind"), item.get("do")
        if day not in have or (allowed_days and day not in allowed_days) or kind not in KINDS or kind not in kinds:
            continue
        if do not in ("add", "drop", "count", "format") or (do == "drop" and not asks_to_drop(message)):
            continue
        change = {"day": day, "kind": kind, "do": do}
        count = sheet_counts.whole(item.get("questions"))
        if count and kind in sheet_counts.BOUNDS and sheet_counts.asks_about_count(message):
            low, high = sheet_counts.requested_bounds(kind)
            change["questions"] = min(max(count, low), high)
        if do == "add" and kind in have[day]:
            change["do"] = do = "count"
        if do == "count" and ("questions" not in change or kind not in have[day] or have[day][kind][1] == change["questions"]):
            continue
        if do == "drop" and kind not in have[day]:
            continue
        if do == "format":
            if kind != "worksheet" or item.get("format") not in WORKSHEETS:
                continue
            change["format"] = item["format"]
        out.append(change)
    return out


def apply(days: list[dict], changes: list[dict]) -> list[dict]:
    """The days with what was asked noted on them. ``day_shape.settle_materials`` puts it into effect."""
    by_key = {str(d.get("day") or "").strip().lower()[:3]: i for i, d in enumerate(days)}
    out = list(days)
    for change in changes:
        index = by_key.get(change["day"])
        if index is None:
            continue
        day = deepcopy(out[index])
        asked = {"add": list((day.get("asked_materials") or {}).get("add") or []),
                 "drop": list((day.get("asked_materials") or {}).get("drop") or [])}
        kind = change["kind"]
        if change["do"] in ("add", "drop"):
            other = "drop" if change["do"] == "add" else "add"
            asked[other] = [k for k in asked[other] if k != kind]
            if kind not in asked[change["do"]]:
                asked[change["do"]].append(kind)
            day["asked_materials"] = asked
        if change.get("questions") and change["do"] != "drop":
            day["asked_counts"] = {**(day.get("asked_counts") or {}), kind: change["questions"]}
        if change["do"] == "format":
            for item in day.get("work_orders") or []:
                if isinstance(item, dict) and kind_of(item) == "worksheet":
                    item["output_template_id"] = item["variant"] = change["format"]
        out[index] = day
    return out


def _have(day: dict) -> dict[str, tuple[str, int]]:
    return {kind_of(o): (str(o.get("output_template_id") or "worksheet"), int(o.get("question_count") or 0))
            for o in day.get("work_orders") or [] if isinstance(o, dict)}


def phrase(kind: str, count: int = 0, *, article: bool = True) -> str:
    """"a warm-up with 4 questions", "student slides with 8 questions"."""
    label = LABELS.get(kind, kind.replace("_", " "))
    lead = "" if kind == "student_slides" or not article else ("an " if label[0] in "aeiou" else "a ")
    return f"{lead}{label}" + (f" with {count} question{'s' if count != 1 else ''}" if count else "")


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def described(before: list[dict], after: list[dict]) -> str:
    """What really changed about the sheets, in plain words. Empty when nothing did."""
    old = {str(d.get("day") or "")[:3].lower(): _have(d) for d in before}
    added: dict[tuple[str, int], list[str]] = {}
    dropped: dict[str, list[str]] = {}
    recounted: dict[tuple[str, int], list[str]] = {}
    reformatted: list[str] = []
    for day in after:
        key = str(day.get("day") or "")[:3].lower()
        name, now, was = DAY_NAMES.get(key, key), _have(day), old.get(key, {})
        for kind, (template, count) in now.items():
            if kind not in was:
                added.setdefault((kind, count), []).append(name)
            elif was[kind][1] != count:
                recounted.setdefault((kind, count), []).append(name)
            elif was[kind][0] != template:
                reformatted.append(f"{name}'s worksheet is now {template.replace('_', ' ')}.")
        for kind in was:
            if kind not in now:
                dropped.setdefault(kind, []).append(name)
    said = [f"Added {phrase(kind, count)} on {_list(names)}." for (kind, count), names in added.items()]
    said += [f"Took the {LABELS.get(kind, kind)} off {_list(names)}." for kind, names in dropped.items()]
    said += [f"{_list(names)}: {phrase(kind, count, article=False)} now." for (kind, count), names in recounted.items()]
    return " ".join(said + reformatted)


# ---------------------------------------------------------------------------
# A picture the teacher pasted to show what a sheet should be like (Phase 144)
# ---------------------------------------------------------------------------
def picture_for(raw: Any, message: str, days: list[dict], allowed_days: set[str], *, fallback: bool = False) -> list[tuple[str, str]]:
    """The sheets a pasted picture is for, as (day, kind), held to the message: the days it names, the kinds of sheet
    it names, and only sheets those days have. ``raw`` is the model's list. With no list and ``fallback``, a message
    that names its sheets decides by itself."""
    kinds = named(message)
    have = {str(d.get("day") or "").strip().lower()[:3]: _have(d) for d in days if isinstance(d, dict)}
    listed = raw if isinstance(raw, list) else (
        [{"day": day, "kind": kind} for day in have for kind in KINDS if kind in kinds] if fallback else [])
    out: list[tuple[str, str]] = []
    for item in listed:
        if not isinstance(item, dict):
            continue
        day, kind = str(item.get("day") or "").strip().lower()[:3], item.get("kind")
        if day not in have or (allowed_days and day not in allowed_days) or kind not in have[day] or (kinds and kind not in kinds):
            continue
        if (day, kind) not in out:
            out.append((day, kind))
    return out


def with_pictures(days: list[dict], pairs: list[tuple[str, str]], picture_notes: dict) -> list[dict]:
    """The days with the picture noted on the sheets it is for. The work order built from a day carries it to the
    sheet's writer (``planning_crew._build_plan_work_orders``)."""
    out = []
    for day in days:
        key = str(day.get("day") or "").strip().lower()[:3] if isinstance(day, dict) else ""
        mine = [kind for d, kind in pairs if d == key]
        if mine:
            day = deepcopy(day)
            day["asked_pictures"] = {**(day.get("asked_pictures") or {}), **{kind: picture_notes for kind in mine}}
        out.append(day)
    return out


def described_pictures(pairs: list[tuple[str, str]]) -> str:
    """"Wednesday: the worksheet will be built like your picture.\""""
    by_kind: dict[str, list[str]] = {}
    for day, kind in pairs:
        by_kind.setdefault(kind, []).append(DAY_NAMES.get(day, day))
    return " ".join(f"{_list(names)}: the {LABELS.get(kind, kind.replace('_', ' '))} will be built like your picture."
                    for kind, names in by_kind.items())
