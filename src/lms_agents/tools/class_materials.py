"""A class's materials as lessons, for the Materials tab of its folder (Phase 154). No model.

Brian, 2026-12-03, on the Materials tab: "i need a better way of organizing this ... I also cant tell between warm up
and worksheet". The tab listed every sheet by the day it was made, with a one-letter badge: W for a worksheet, U for a
warm-up, and a warm-up's title is the topic of the lesson before, so it read as yesterday's worksheet. The two days of
a two-day lesson were two lines with the same name, and nothing said which day a sheet was for.

Here the materials are lessons. Everything dated to one day is one card, whose title is the lesson the class's
approved plan puts on that day (the Calendar's lesson), else the topic of the day's sheets; a version, a deck or
student slides made from a sheet carry no date and are on the sheet's day (the print list's and the Calendar's rule).
A lesson that runs on days in a row is one card. What has no day is grouped by its topic, as the print list did.
Each material is shown once, at its newest version, says what it is in words (a reteach sheet is a Reteach, not a
worksheet), what has happened to it in this class, and, for a warm-up, which lesson it reviews.

A material is in the class when it, or the sheet it was made from, is filed in the class, or any version of it was
printed for the class (decision 41): a sheet filed in no class is in the Classes page's tray, never in every class.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional

from src.lms_agents.tools.print_shelf import can_print, topic_of

# Every kind, in the order a lesson uses them. A kind is what the teacher calls the thing.
KINDS = {
    "warm_up": "Warm-up",
    "teacher_guide": "Teacher guide",
    "key_terms": "Key terms",
    "slides": "Slides",
    "worksheet": "Worksheet",
    "student_slides": "Student slides",
    "reteach": "Reteach",
    "challenge": "Challenge",
    "fluency": "Fluency",
    "own_sheet": "Your own sheet",
    "task_cards": "Task cards",
    "game": "Game questions",
    "homework_packet": "Homework packet",
    "study_guide": "Study guide",
    "activity": "Online activity",
    "quiz_test": "Quiz",
    "exit_ticket": "Exit ticket",
}
ORDER = {kind: n for n, kind in enumerate(KINDS)}
# The sheets whose title names a day with no planned lesson, best first. A deck is often titled "Slides".
NAMES_A_DAY = ("worksheet", "student_slides", "own_sheet", "task_cards", "homework_packet", "study_guide", "quiz_test",
               "exit_ticket", "reteach", "challenge", "fluency", "other", "game", "activity", "teacher_guide", "key_terms",
               "slides")
JOBS = ("reteach", "challenge", "fluency")              # a worksheet with a job of its own (decision 63)
ACTIVITIES = ("label_diagram",)
FINISHED = ("complete", "ready")
MERGE_GAP_DAYS = 4                                      # Friday and the Monday after are days in a row
MAX_CHAIN = 25

_OBJECTIVE = re.compile(r"\.\s*Learning objective:.*$", re.I | re.S)
_NOTE = re.compile(r"\s*\(a (?:Chromebook slides activity|quick class game)\b.*$", re.S)   # a writer's note (Phases 85, 152)
_WARM_SUFFIX = re.compile(r"\s*[:\-–—]?\s*warm[\s-]*up\s*$", re.I)


def kind_of(template: Optional[str], delivery: Optional[str] = None, job: Optional[str] = None,
            game: bool = False) -> str:
    """The kind of one material, from its template and how it is given."""
    template = template or ""
    if delivery == "student_slides":
        return "student_slides"
    if template == "slide_deck":
        return "slides"
    if template in ACTIVITIES:
        return "activity"
    if template == "worksheet" and job in JOBS:
        return job
    if template == "task_cards" and game:
        return "game"
    if template == "quiz":
        return "quiz_test"
    return template if template in KINDS else "other"


def label_of(kind: str, template: Optional[str] = None) -> str:
    if kind in KINDS:
        return KINDS[kind]
    words = str(template or "material").replace("_", " ").strip()
    return words[:1].upper() + words[1:]


def same(text: Optional[str]) -> str:
    """Words to compare: lower case, letters and digits only."""
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower()).split())


def plain_topic(work_topic: Optional[str], title: Optional[str]) -> str:
    """What a material is about, without the writer's notes: the work order's topic before its learning objective and
    any note in brackets after it, else the title without its kind."""
    topic = _NOTE.sub("", _OBJECTIVE.sub("", str(work_topic or "").strip())).strip()
    return topic or _WARM_SUFFIX.sub("", topic_of(title)).strip() or topic_of(title)


def _when(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return None


def _gap(earlier: str, later: str) -> int:
    return (date.fromisoformat(later) - date.fromisoformat(earlier)).days


def _close(a: str, b: str) -> bool:
    """Whether two topics name the same lesson: the same words, or one inside the other when it has three or more."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short.split()) >= 3 and f" {short} " in f" {long_} "


def lessons(rows: list[dict], *, class_id: str, printed: dict[str, Any], papers: dict[str, tuple[int, int]],
            printed_here: Optional[set[str]] = None, calendar: Optional[dict[str, str]] = None) -> list[dict]:
    """Lesson cards from a teacher's assignment rows. Pure.

    ``rows``: the teacher's assignments with ``assignment_id``, ``source_assignment_id``, ``title``,
    ``output_template_id``, ``status``, ``class_id``, ``assigned_date``, ``version``, ``created_at``, ``delivery``,
    ``job``, ``game`` and ``topic`` (the last four from the work order). ``printed``: ``{assignment_id: first
    printed}`` for this class or for no class (an old master); ``printed_here``: the ids printed for this class, which
    put a sheet in the folder (all of ``printed`` when not given); ``papers``: ``{assignment_id: (papers, approved)}``
    in this class; ``calendar``: ``{iso day: the lesson the class's plan puts on it}``.

    A card is ``{title, days, day, made, from_calendar, materials}``; ``day`` is its first day, None when it has none.
    """
    calendar = calendar or {}
    printed_here = set(printed) if printed_here is None else printed_here
    by_id = {str(r["assignment_id"]): r for r in rows}

    def chain(row: dict):
        seen = 0
        while row is not None and seen < MAX_CHAIN:
            yield row
            parent = row.get("source_assignment_id")
            row, seen = (by_id.get(str(parent)) if parent else None), seen + 1

    def root(row: dict) -> dict:
        last = row
        for last in chain(row):
            pass
        return last

    def inherited(row: dict, field: str) -> Any:
        """A version made before its work order carried a field takes it from the sheet it came from, while that sheet
        is the same kind of thing (student slides stay student slides through every version of them)."""
        for step in chain(row):
            if step.get("output_template_id") != row.get("output_template_id"):
                return None
            if step.get(field):
                return step[field]
        return None

    def day(row: dict) -> Optional[str]:
        for step in chain(row):
            if step.get("assigned_date"):
                return _when(step["assigned_date"])
        return None

    def filed(row: dict) -> Optional[str]:
        for step in chain(row):
            if step.get("class_id"):
                return str(step["class_id"])
        return None

    families: dict[tuple, list[dict]] = {}
    for row in rows:
        if row.get("status") not in FINISHED:
            continue
        delivery = inherited(row, "delivery")
        kind = kind_of(row.get("output_template_id"), delivery, inherited(row, "job"), bool(inherited(row, "game")))
        reused = bool(row.get("reused_here"))
        root_id = str(row["assignment_id"] if reused else root(row)["assignment_id"])
        key = (root_id, row.get("output_template_id") or "", delivery == "student_slides", reused)
        families.setdefault(key, []).append({**row, "_kind": kind, "_delivery": delivery})

    materials: list[dict] = []
    for (root_id, _template, _slides, reused), members in families.items():
        ids = [str(m["assignment_id"]) for m in members]
        if not reused and not any(filed(m) == class_id for m in members) and not any(i in printed_here for i in ids):
            continue
        newest = max(members, key=lambda m: (int(m.get("version") or 1), m.get("created_at") or datetime.min))
        marks = [printed[i] for i in ids if i in printed and printed[i] is not None]
        count = sum(papers.get(i, (0, 0))[0] for i in ids)
        approved = sum(papers.get(i, (0, 0))[1] for i in ids)
        template = newest.get("output_template_id")
        kind = newest["_kind"]
        topic = plain_topic(newest.get("topic"), newest.get("title"))
        materials.append({
            "assignment_id": str(newest["assignment_id"]),
            "kind": kind, "label": label_of(kind, template),
            "output_template_id": template, "delivery": newest["_delivery"],
            "title": newest.get("title") or topic, "topic": topic,
            "day": _when(newest.get("reuse_date")) if reused else day(newest),
            "class_id": class_id if reused else filed(newest),
            "version": int(newest.get("version") or 1), "versions": len(members),
            "made": _when(newest.get("created_at")),
            "edited": _when(newest.get("created_at")) if len(members) > 1 else None,
            "printable": can_print(template, newest["_delivery"]),
            "printed_at": _when(min(marks)) if marks else None,
            "papers": count, "approved": approved,
            "_group": same(topic_of(by_id[root_id].get("title"))),
        })

    # Dated materials: a card a day, titled by the class's plan for that day, else by the day's own sheets.
    by_day: dict[str, list[dict]] = {}
    undated: dict[str, list[dict]] = {}
    for m in materials:
        if m["day"]:
            by_day.setdefault(m["day"], []).append(m)
        else:
            undated.setdefault(m["_group"], []).append(m)

    cards: list[dict] = []
    for when in sorted(by_day):
        found = by_day[when]
        planned = (calendar.get(when) or "").strip()
        title = planned if planned and planned != "Lesson" else _title_from(found)
        last = cards[-1] if cards else None
        if (last and last["days"] and title and last["title"] and same(title) == same(last["title"])
                and _gap(last["days"][-1], when) <= MERGE_GAP_DAYS):
            last["days"].append(when)
            last["materials"].extend(found)
            last["from_calendar"] = last["from_calendar"] or bool(planned)
            continue
        cards.append({"title": title, "days": [when], "from_calendar": bool(planned), "materials": list(found)})
    for group in undated.values():
        main = min(group, key=lambda m: ORDER.get(m["kind"], 99))
        cards.append({"title": topic_of(main["title"]) if main["kind"] != "warm_up" else main["title"],
                      "days": [], "from_calendar": False, "materials": list(group)})

    _reviews(cards)
    for card in cards:
        card["day"] = card["days"][0] if card["days"] else None
        card["made"] = max((m["made"] for m in card["materials"] if m["made"]), default=None)
        several = len(card["days"]) > 1
        for m in card["materials"]:
            m.pop("_group", None)
            m["day_number"] = card["days"].index(m["day"]) + 1 if several and m["day"] in card["days"] else None
        card["materials"].sort(key=lambda m: (m["day"] or "", ORDER.get(m["kind"], 99), m["title"]))
    cards.sort(key=lambda c: (c["day"] or "", c["made"] or ""), reverse=True)
    return cards


def _title_from(found: list[dict]) -> Optional[str]:
    """A day with no planned lesson is named by its main sheet, the one a student works the lesson on. A warm-up is
    about the lesson before, so a day that has only a warm-up has no name of its own."""
    lesson = [m for m in found if m["kind"] in NAMES_A_DAY]
    if not lesson:
        return None
    main = min(lesson, key=lambda m: (NAMES_A_DAY.index(m["kind"]), m["made"] or ""))
    return topic_of(main["title"])


def _reviews(cards: list[dict]) -> None:
    """For each warm-up, what it reviews and, when the folder has that lesson, the lesson's day. A warm-up's topic is
    the lesson before's (week_materials.review_for), or the earlier skills its own lesson builds on."""
    dated = [c for c in cards if c["days"]]
    for card in cards:
        for m in card["materials"]:
            if m["kind"] != "warm_up":
                continue
            topic = m["topic"]
            m["reviews"] = topic
            m["reviews_day"] = None
            if not m["day"] or topic.lower().startswith("earlier skills"):
                continue
            wanted = same(topic)
            for earlier in reversed(dated):
                before = [d for d in earlier["days"] if d < m["day"]]
                if not before:
                    continue
                names = {same(earlier["title"])} | {same(x["topic"]) for x in earlier["materials"]
                                                     if x["kind"] != "warm_up" and (x["day"] or "") < m["day"]}
                if any(_close(wanted, name) for name in names):
                    m["reviews_day"] = before[-1]
                    break


def calendar_titles(cur, teacher_id: str, class_id: str, days: list[str]) -> dict[str, str]:
    """{iso day: lesson title} from the class's approved plans for the days given (the Calendar's lessons)."""
    if not days:
        return {}
    from src.lms_agents.tools.today_lesson import _plan_lessons
    first, last = date.fromisoformat(min(days)), date.fromisoformat(max(days))
    return {when: str(lesson.get("title") or "") for when, lesson in _plan_lessons(cur, teacher_id, class_id, first, last).items()}


def for_class(cur, teacher_id: str, class_id: str) -> dict:
    """``{"lessons": [...], "roster": n}`` for one class of this teacher. ``cur`` returns dict rows."""
    from src.lms_agents.tools.assignment_reuse import material_rows
    rows = material_rows(cur, teacher_id, class_id)
    cur.execute(
        """SELECT assignment_id::text, class_id::text, MIN(created_at) AS first FROM sheet_codes
           WHERE teacher_id = %s::uuid AND (class_id = %s::uuid OR class_id IS NULL)
           GROUP BY assignment_id, class_id""",
        (teacher_id, class_id),
    )
    printed: dict[str, Any] = {}
    printed_here: set[str] = set()
    reused_ids = {row["assignment_id"] for row in rows if row["reused_here"]}
    for r in cur.fetchall():
        if r["class_id"] is None and r["assignment_id"] in reused_ids:
            continue
        old = printed.get(r["assignment_id"])
        printed[r["assignment_id"]] = r["first"] if old is None or r["first"] < old else old
        if r["class_id"] == class_id:
            printed_here.add(r["assignment_id"])
    cur.execute(
        """SELECT s.assignment_id::text, COUNT(*) AS n, COUNT(*) FILTER (WHERE s.approved_at IS NOT NULL) AS approved
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
           GROUP BY s.assignment_id""",
        (teacher_id, class_id),
    )
    papers = {r["assignment_id"]: (int(r["n"]), int(r["approved"])) for r in cur.fetchall()}
    days = sorted({_when(r["assigned_date"]) for r in rows
                   if r.get("assigned_date") and str(r.get("class_id") or class_id) == class_id})
    days.extend(_when(r["reuse_date"]) for r in rows if r.get("reuse_date"))
    calendar = calendar_titles(cur, teacher_id, class_id, days)
    cur.execute("SELECT COUNT(*) AS n FROM students WHERE class_id = %s::uuid AND active", (class_id,))
    roster = int(cur.fetchone()["n"])
    return {"lessons": lessons(rows, class_id=class_id, printed=printed, printed_here=printed_here, papers=papers,
                               calendar=calendar),
            "roster": roster}
