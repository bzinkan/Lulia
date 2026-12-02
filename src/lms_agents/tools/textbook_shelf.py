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

from src.lms_agents.tools import textbook_match, textbook_standards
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


def lesson_view(candidate: dict, use: str, taught: set[str], days: list[dict], fit: tuple = ([], None, textbook_standards.OPEN),
                sheets: int = 0) -> dict:
    """``fit`` is the lesson's standards, who said so and where it belongs for the class (Phase 132)."""
    row, page = candidate["row"], candidate["page"]
    standards, source, place_in = fit
    codes = lambda field: [{"code": c, "taught": code_key(c) in taught} for c in (row[field] if row else None) or []]  # noqa: E731
    read_at = row["standards_read_at"] if row else None
    return {"key": candidate["key"], "label": candidate["lesson_label"], "title": candidate["title"],
            "hmh_url": row["hmh_url"] if row else None, "i_can": row["i_can"] if row else None,
            "target_standards": codes("target_standards"), "review_standards": codes("review_standards"),
            "unknown_standards": list((row["unknown_standards"] if row else None) or []),
            "standards": [{**s, "taught": code_key(s["code"]) in taught} for s in standards], "standards_from": source,
            "place": place_in, "grades": list(dict.fromkeys(s["grade"] for s in standards if s["grade"])), "sheets": sheets,
            "standards_read": read_at is not None, "read_at": read_at.isoformat() if read_at else None,
            "book_only": row is None, "book_pages": page_range(page["first_page"], page["last_page"]) if page else None,
            "pieces": pieces_for((row.get("pieces") if row else None) or [], use), "days": days}


def shelve(rows: list[dict], pages: list[dict], use: str, units: list[dict], links: dict, taught: set[str],
           today: Optional[date] = None, *, kept: Optional[dict] = None, listed: Optional[list[dict]] = None, grade: Any = None,
           sheets: Optional[dict[str, int]] = None) -> dict:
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
        fit = textbook_standards.lesson_codes(candidate, kept or {}, listed or [], grade)
        made = sum((sheets or {}).get(key, 0) for key in {textbook_standards.kept_key(candidate), candidate["key"]})
        unit["lessons"].append((candidate, lesson_view(candidate, use, taught, days.get(candidate["key"], []), fit, made)))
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
            "fit": {where: sum(1 for x in every if x["place"] == where) for where in
                    (textbook_standards.OWN, textbook_standards.OTHER, textbook_standards.NONE, textbook_standards.OPEN)},
            "calendar": {"lessons": len(live), "to_check": open_days}, "plan": {"from": None, "keys": []}}


def sheets_by_lesson(cur, teacher_id: str, class_id: str, keys: Optional[list[str]] = None) -> dict[str, list[dict]]:
    """Finished sheets made for each HMH lesson of the class, newest first, by the key the sheet was made under. A newer
    version takes its older one's place, as it does in a standard's list."""
    from src.lms_agents.tools.create_orchestrator import template_label

    cur.execute(
        """SELECT a.assignment_id, a.title, a.output_template_id, a.created_at, a.source_assignment_id,
                  a.work_order->'textbook_lesson'->>'key' AS lesson_key, a.work_order->>'delivery' AS delivery
             FROM assignments a
            WHERE a.teacher_id = %s::uuid AND a.status IN ('complete', 'ready')
              AND (a.prepared_at IS NULL OR a.kept_at IS NOT NULL)
              AND (a.class_id = %s::uuid OR EXISTS (
                      SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id AND sc.class_id = %s::uuid))
              AND a.work_order->'textbook_lesson'->>'key' IS NOT NULL
              AND (%s::text[] IS NULL OR a.work_order->'textbook_lesson'->>'key' = ANY(%s::text[]))
            ORDER BY a.created_at DESC, a.assignment_id""",
        (teacher_id, class_id, class_id, keys, keys),
    )
    rows = [dict(r) for r in cur.fetchall()]
    replaced = {(str(r["source_assignment_id"]), r["output_template_id"]) for r in rows if r["source_assignment_id"]}
    out: dict[str, list[dict]] = {}
    for row in rows:
        if (str(row["assignment_id"]), row["output_template_id"]) in replaced:
            continue
        out.setdefault(row["lesson_key"], []).append({
            "assignment_id": str(row["assignment_id"]), "title": row["title"] or "Untitled sheet",
            "template_label": template_label(row["output_template_id"], row["delivery"]),
            "created_at": row["created_at"].isoformat() if row["created_at"] else None})
    return out


def _standards_list(cur, info: dict, rows: list[dict], pages: list[dict]) -> list[dict]:
    """The state's list for the grades the class's books cover."""
    names = list(dict.fromkeys([r["program_name"] for r in rows] + [p["book_title"] for p in pages]))
    return textbook_standards.catalog(info["state_code"], info["subject"], info["grade_level"], names)


def lesson_detail(class_id: str, teacher_id: str, key: str) -> Optional[dict[str, Any]]:
    """One HMH lesson, for the window the HMH tab opens: its standards with their wording, and the sheets made for it."""
    from src.lms_agents.tools.class_intelligence import _taught_codes
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        rows, pages, use = textbook_for(cur, class_id)
        found = textbook_match.candidates(rows, pages)
        by_key = {c["key"]: c for c in found}
        candidate = textbook_match.find(key, by_key)
        if candidate is None:
            return None
        kept = textbook_standards.kept_for(cur, class_id)
        units, links = _load(cur, class_id).get("units") or [], textbook_match.links_for(cur, class_id)
        taught = {code_key(code) for code in _taught_codes(cur, class_id)}
        sheets = sheets_by_lesson(cur, teacher_id, class_id, list({textbook_standards.kept_key(candidate), candidate["key"]}))
        listed = _standards_list(cur, info, rows, pages)
    made = [sheet for each in sheets.values() for sheet in each]
    view = lesson_view(candidate, use, taught, days_of(units, links, by_key, rows).get(candidate["key"], []),
                       textbook_standards.lesson_codes(candidate, kept, listed, info["grade_level"]), len(made))
    home = place(candidate, rows)
    return {**view, "kept_key": textbook_standards.kept_key(candidate), "program": home["program"], "unit": ": ".join(x for x in (home["label"], home["name"]) if x),
            "class_grade": str(info["grade_level"] or ""), "state_code": info["state_code"], "sheet_list": made[:5]}


def for_create(class_id: str, teacher_id: str, key: str) -> Optional[dict[str, Any]]:
    """One HMH lesson as Create makes something for it: {lesson, codes, note}. Its standards of the class's own grade, or
    another grade's with a note that says so. ``codes`` is None for a lesson nobody has matched, so Create matches its
    title; [] for one no standard of the state's covers. None when the class has no such lesson."""
    from src.lms_agents.tools.class_pacing import PacingProblem
    from src.lms_agents.tools.standards_match import STATE_NAMES, grade_phrase
    from src.lms_agents.tools.worksheet_library import normalize_standard_code

    try:
        found = lesson_detail(class_id, teacher_id, key)
    except PacingProblem:
        return None
    if found is None:
        return None
    state = STATE_NAMES.get((found["state_code"] or "").upper(), found["state_code"] or "The state")
    note, codes = None, None
    if found["place"] == textbook_standards.OWN:
        codes = [s for s in found["standards"] if s["own"]]
    elif found["place"] == textbook_standards.OTHER:
        codes = found["standards"]
        grades = [g for g in found["grades"] if g]
        if grades:
            note = f"{state} teaches this in {grade_phrase(grades[0])}, so I kept it at a {grade_phrase(found['class_grade'])} level."
    elif found["place"] == textbook_standards.NONE:
        codes, note = [], f"No {state} standard covers this lesson, so it carries no code."
    return {
        "lesson": {"key": found["kept_key"], "title": found["title"], "i_can": found["i_can"]},
        "codes": None if codes is None else [
            {"code": s["code"], "short": normalize_standard_code(s["code"]) or s["code"], "description": s["description"],
             "standard_id": None} for s in codes[:4]],
        "note": note,
    }


def shelf(class_id: str, teacher_id: str, *, today: Optional[date] = None) -> dict[str, Any]:
    """The class's HMH list, for its teacher."""
    from src.lms_agents.tools.class_intelligence import _taught_codes
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load
    from src.lms_agents.tools.textbook_plan import plan_state, planned_keys

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        rows, pages, use = textbook_for(cur, class_id)
        loaded = _load(cur, class_id)
        about = {"class_grade": str(info["grade_level"] or ""), "state_code": info["state_code"]}
        if not rows and not pages:
            return {**shelve([], [], use, loaded.get("units") or [], {}, set(), today), **about, "can_match": False}
        listed = _standards_list(cur, info, rows, pages)
        got = shelve(rows, pages, use, loaded.get("units") or [], textbook_match.links_for(cur, class_id),
                     _taught_codes(cur, class_id), today, kept=textbook_standards.kept_for(cur, class_id), listed=listed,
                     grade=info["grade_level"],
                     sheets={key: len(made) for key, made in sheets_by_lesson(cur, teacher_id, class_id).items()})
        got.update(about, can_match=bool(listed))
        made_from = plan_state(loaded)
        keys = planned_keys(class_id, textbook_match.candidates(rows, pages), loaded) if made_from == "hmh" else []
        return {**got, "plan": {"from": made_from, "keys": keys}}
