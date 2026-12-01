"""A class's HMH lessons in order, for the HMH tab of Curriculum (Phase 124).

The bookmark saves a class's HMH lessons (`class_textbook`), but Curriculum showed none of them, and Add from HMH listed
only the ones read on HMH's own pages, never those known from the student book's contents. This is the one list of both:
program, discipline, unit, lesson, each with what Lulia has for it, the days of the class's calendar it is taught on, and
which of its standards the teacher has marked as taught. It reads what is stored and changes nothing. No model call, no
request to HMH, no student data.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from src.lms_agents.tools import textbook_match
from src.lms_agents.tools.class_textbook import _book_summary, _dates, page_range, pieces_for, textbook_for
from src.lms_agents.tools.standards_match import code_key

_LAST = 10_000


def _programs(rows: list[dict]) -> list[str]:
    return list(dict.fromkeys(row["program_name"] for row in rows))


def place(candidate: dict, rows: list[dict]) -> dict:
    """Where a lesson belongs: its program, discipline and unit. A lesson known only from the student book is filed with
    the one program read for the class, under the unit that has its number there; with none or several, under its book."""
    row = candidate["row"]
    if row:
        return {"program": row["program_name"], "group": row.get("group_name") or "", "label": candidate["unit_label"],
                "name": candidate["unit_name"], "number": candidate["unit_number"]}
    page, programs = candidate["page"] or {}, _programs(rows)
    home = {"program": programs[0] if len(programs) == 1 else page.get("book_title") or "Student book", "group": "",
            "label": candidate["unit_label"], "name": candidate["unit_name"], "number": candidate["unit_number"]}
    same = {(r.get("group_name") or "", r["unit_label"], r["unit_name"]) for r in rows
            if len(programs) == 1 and r["unit_number"] == candidate["unit_number"]}
    if len(same) == 1:
        home["group"], home["label"], home["name"] = next(iter(same))
    return home


def order(candidate: dict, home: dict) -> tuple:
    """Where a lesson comes: by program, discipline, unit and lesson, the order the tab lists them in."""
    number = lambda n: n if n is not None else _LAST      # noqa: E731
    return (home["program"], home["group"], number(home["number"]), home["label"], home["name"], number(candidate["lesson_number"]), candidate["title"])


def days_of(units: list[dict], links: dict, by_key: dict[str, dict], rows: list[dict]) -> dict[str, list[dict]]:
    """The plan's days each HMH lesson is taught on, by its key: [{date, title, done}], `date` None where the plan gives
    none. Only the teacher's own match or what the calendar names counts, never a suggestion (`textbook_match.resolve`)."""
    out: dict[str, list[dict]] = {}
    for unit in units or []:
        for lesson in unit.get("lessons") or []:
            if lesson.get("archived"):
                continue
            found, source = textbook_match.resolve(unit, lesson, links, by_key, rows)
            if not source or not found:
                continue
            dates, title = _dates(lesson), lesson.get("title") or ""
            done = lesson.get("status") in ("completed", "skipped")
            periods = max(len(dates), int(lesson.get("periods") or 1))
            placed: set[str] = set()
            for index, day in enumerate(dates):
                for candidate in textbook_match.parts_for_day(found, index + 1, periods):
                    placed.add(candidate["key"])
                    out.setdefault(candidate["key"], []).append({"date": day, "title": title, "done": done})
            for candidate in found:
                if candidate["key"] not in placed:
                    out.setdefault(candidate["key"], []).append({"date": None, "title": title, "done": done})
    for days in out.values():
        days.sort(key=lambda d: d["date"] or "9999")
    return out


def lesson_view(candidate: dict, use: str, taught: set[str], days: list[dict]) -> dict:
    row, page = candidate["row"], candidate["page"]
    codes = lambda field: [{"code": c, "taught": code_key(c) in taught} for c in (row[field] if row else None) or []]  # noqa: E731
    read_at = row["standards_read_at"] if row else None
    return {"key": candidate["key"], "label": candidate["lesson_label"], "title": candidate["title"],
            "hmh_url": row["hmh_url"] if row else None, "i_can": row["i_can"] if row else None,
            "target_standards": codes("target_standards"), "review_standards": codes("review_standards"),
            "unknown_standards": list((row["unknown_standards"] if row else None) or []),
            "standards_read": read_at is not None, "read_at": read_at.isoformat() if read_at else None,
            "book_only": row is None, "book_pages": page_range(page["first_page"], page["last_page"]) if page else None,
            "pieces": pieces_for((row.get("pieces") if row else None) or [], use), "days": days}


def shelve(rows: list[dict], pages: list[dict], use: str, units: list[dict], links: dict, taught: set[str],
           today: Optional[date] = None) -> dict:
    """The class's HMH list from what is stored. Plain data in, plain data out."""
    found = textbook_match.candidates(rows, pages)
    by_key = {c["key"]: c for c in found}
    days = days_of(units, links, by_key, rows)
    taught = {code_key(code) for code in taught}
    shelf: dict[tuple, dict] = {}
    for candidate in found:
        home = place(candidate, rows)
        key = (home["program"], home["group"], home["label"], home["name"])
        unit = shelf.setdefault(key, {**home, "lessons": []})
        unit["lessons"].append((candidate, lesson_view(candidate, use, taught, days.get(candidate["key"], []))))
    out = []
    for unit in shelf.values():
        unit["lessons"].sort(key=lambda pair: (pair[0]["lesson_number"] if pair[0]["lesson_number"] is not None else _LAST, pair[1]["title"]))
        lessons = [view for _, view in unit["lessons"]]
        out.append({**unit, "key": "|".join((unit["program"], unit["group"], unit["label"], unit["name"])), "lessons": lessons})
    out.sort(key=lambda u: (u["program"], u["group"], u["number"] if u["number"] is not None else _LAST, u["label"], u["name"]))

    live = [lesson for unit in units or [] for lesson in unit.get("lessons") or [] if not lesson.get("archived")]
    open_days = sum(1 for unit, lesson in textbook_match.upcoming(units, today or date.today())
                    if textbook_match.resolve(unit, lesson, links, by_key, rows)[1] is None)
    every = [lesson for unit in out for lesson in unit["lessons"]]
    read = [stamp for stamp in [r.get("updated_at") for r in rows] + [r.get("standards_read_at") for r in rows]
            + [p.get("updated_at") for p in pages] if stamp]
    return {"units": out, "hmh_use": use, "book": _book_summary(pages), "last_read": max(read).isoformat() if read else None,
            "totals": {"lessons": len(every), "standards_read": sum(1 for x in every if x["standards_read"]),
                       "with_pages": sum(1 for x in every if x["book_pages"]), "on_calendar": sum(1 for x in every if x["days"])},
            "calendar": {"lessons": len(live), "to_check": open_days}, "plan": {"from": None, "keys": []}}


def shelf(class_id: str, teacher_id: str, *, today: Optional[date] = None) -> dict[str, Any]:
    """The class's HMH list, for its teacher."""
    from src.lms_agents.tools.class_intelligence import _taught_codes
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load
    from src.lms_agents.tools.textbook_plan import plan_state, planned_keys

    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        rows, pages, use = textbook_for(cur, class_id)
        loaded = _load(cur, class_id)
        if not rows and not pages:
            return shelve([], [], use, loaded.get("units") or [], {}, set(), today)
        got = shelve(rows, pages, use, loaded.get("units") or [], textbook_match.links_for(cur, class_id),
                     _taught_codes(cur, class_id), today)
        made_from = plan_state(loaded)
        keys = planned_keys(class_id, textbook_match.candidates(rows, pages), loaded) if made_from == "hmh" else []
        return {**got, "plan": {"from": made_from, "keys": keys}}
