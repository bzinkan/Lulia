"""A class's textbook lessons, read from the publisher's own pages by the teacher's bookmark (Phase 106).

Brian's 6th grade teaches from HMH Into Math and Into Science in HMH Ed, which he reaches through Clever. The
🟧 Lulia bookmark reads what HMH shows him: on a program's Discover page the module or unit and each lesson's
number, title and HMH link; on a lesson's page its I Can objective and the Ohio standards HMH aligns it to (the
bookmark presses HMH's own Show Standards to see them). Nothing here calls a model or asks HMH for anything: the
reading arrives from the teacher's browser, and only titles, numbers, links, the I Can line and standard codes are
kept. HMH's lesson text, student pages and teacher guides are never read.

A lesson in the class's pacing map (a Drive calendar or a typed map) that names the same module and lesson takes
the textbook lesson's link, standards and I Can when it has none of its own (`enrich_units`), so the week Lulia
plans, and every sheet made for that day, carry HMH's Ohio codes. A value the teacher entered is never replaced.
"""
from __future__ import annotations

import re
from typing import Any

from src.lms_agents.tools.class_fit import MisfitProblem, misfit, subject_conflict

PUBLISHER = "hmh"
_REF = re.compile(r"^[A-Fa-f0-9]{32}$")
_PROGRAM = re.compile(r"^[A-Za-z0-9_-]{2,40}$")
_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-]{1,40}$")
_UNIT = re.compile(r"\b(?:module|mod|unit|chapter|topic)\s*(\d{1,3})\b", re.I)
_LESSON = re.compile(r"^(?:lesson|les|l)\s*(\d{1,3})\b", re.I)
_LESSON_ANYWHERE = re.compile(r"\blesson\s*(\d{1,3})\b", re.I)
_DOTTED = re.compile(r"^(\d{1,3})\.(\d{1,3})\b")
MAX_LESSONS = 400
MAX_CODES = 30


class TextbookProblem(ValueError):
    """A reading Lulia cannot keep."""


def _text(value: Any, limit: int = 160) -> str:
    return " ".join(str(value or "").split())[:limit] if isinstance(value, (str, int)) else ""


def unit_number(label: str) -> int | None:
    """11 from "Module 11", "Module 11: Coordinate planes", "Unit 3: The Dynamic Earth" or "Mod 4"."""
    match = _UNIT.search(label or "")
    return int(match.group(1)) if match else None


def lesson_number(label: str) -> int | None:
    """1 from "Lesson 1", "L1 · Decimal song" or "3.1 Understand fraction division"."""
    label = (label or "").strip()
    for pattern, group in ((_LESSON, 1), (_DOTTED, 2), (_LESSON_ANYWHERE, 1)):
        match = pattern.search(label)
        if match:
            return int(match.group(group))
    return None


def hmh_lesson_url(program_id: str, ref: str) -> str:
    """The lesson's own address in HMH Ed, the shape `class_pacing.safe_hmh_url` accepts."""
    return f"https://www.hmhco.com/ui/#/allResources/{program_id}/pCID/{ref.upper()}"


def _codes(values: Any) -> list[str]:
    out: list[str] = []
    for value in values if isinstance(values, list) else []:
        code = _text(value, 41)
        if _CODE.match(code) and re.search(r"\d", code) and code not in out:
            out.append(code)
    return out[:MAX_CODES]


def _lesson(raw: Any) -> dict | None:
    if not isinstance(raw, dict) or not _REF.match(str(raw.get("ref") or "")):
        return None
    title = _text(raw.get("title"))
    if not title:
        return None
    unit_label, lesson_label = _text(raw.get("unit_label"), 40), _text(raw.get("label"), 40)
    return {
        "ref": str(raw["ref"]).upper(),
        "unit_label": unit_label,
        "unit_name": _text(raw.get("unit_name")),
        "unit_number": unit_number(unit_label),
        "label": lesson_label,
        "number": lesson_number(lesson_label),
        "title": title,
    }


def clean_reading(raw: Any) -> dict:
    """What arrived from HMH's page, checked again: the page decides nothing about what Lulia keeps."""
    if not isinstance(raw, dict) or raw.get("kind") != "lulia-hmh-reading" or raw.get("publisher") != PUBLISHER:
        raise TextbookProblem("That was not a reading of an HMH page Lulia can keep.")
    program = raw.get("program") if isinstance(raw.get("program"), dict) else {}
    program_id, program_name = str(program.get("id") or ""), _text(program.get("name"))
    if not _PROGRAM.match(program_id) or not program_name:
        raise TextbookProblem("Lulia could not tell which HMH program this is.")
    lessons = [lesson for lesson in (_lesson(item) for item in (raw.get("lessons") or [])[:MAX_LESSONS]) if lesson]
    detail = None
    if isinstance(raw.get("lesson"), dict):
        detail = _lesson(raw["lesson"])
        if detail:
            detail.update(i_can=_text(raw["lesson"].get("i_can"), 300) or None,
                          standards=_codes(raw["lesson"].get("standards")),
                          standards_shown=bool(raw["lesson"].get("standards_shown")),
                          pieces=clean_pieces(raw["lesson"].get("pieces")))
    if not lessons and not detail:
        raise TextbookProblem("Lulia found no lessons on that HMH page.")
    return {"program_id": program_id, "program_name": program_name,
            "group": _text(raw.get("group")) or None, "lessons": lessons, "lesson": detail}


def _match(unit_name: str, title: str, rows: list[dict]) -> dict | None:
    """The textbook lesson a pacing lesson names: by module and lesson number, else by title."""
    unit, number = unit_number(unit_name), lesson_number(title)
    if unit is not None and number is not None:
        same = [row for row in rows if row["unit_number"] == unit and row["lesson_number"] == number]
        if len(same) == 1:
            return same[0]
        if len(same) > 1:     # Science numbers its units within each discipline
            rows = same
    words = set(re.findall(r"[a-z0-9']+", (title or "").lower())) - {"lesson", "l", "the", "a", "an", "and", "of"}
    if len(words) < 2:
        return None
    found = []
    for row in rows:
        theirs = set(re.findall(r"[a-z0-9']+", row["title"].lower())) - {"the", "a", "an", "and", "of"}
        if len(theirs) >= 2 and (theirs <= words or words <= theirs):
            found.append(row)
    return found[0] if len(found) == 1 else None


# Phase 108: a lesson's HMH pieces, by HMH's own label. Brian prints (student book pages, PDFs); another teacher may
# have students work in HMH online. Lulia reads every piece and suggests the ones that fit how the class uses HMH
# (`hmh_use`: print, online, both, or lulia when Lulia makes its own, kept on the class). Pieces for the teacher (plans, guides, answer keys,
# small-group lessons) are never suggested as student work.
PRINT_COMPONENTS = {"Practice and Homework Journal", "Student Edition", "Exit Ticket", "Problem of the Day",
                    "Differentiation: Reteach", "Differentiation: Challenge", "Differentiation: Fluency", "Are You Ready?"}
ONLINE_COMPONENTS = {"Interactive Lesson", "Student eBook", "Quick Check"}
HMH_USES = ("print", "online", "both", "lulia")     # "lulia": Lulia makes its own sheets (Phase 127, textbook_sheets)
MAX_PIECES = 40


def piece_kind(component: str, group: str = "") -> str:
    """print, online or teacher: what a piece is by HMH's label (and the group HMH files it under)."""
    if group in ("Planning", "Answer Keys") or re.search(r"answer key|teacher|editable|lesson plan", component, re.I):
        return "teacher"
    if component in PRINT_COMPONENTS:
        return "print"
    if component in ONLINE_COMPONENTS or re.search(r"interactive|ebook|online|digital", component, re.I):
        return "online"
    return "teacher"


def clean_pieces(values: Any) -> list[dict]:
    out = []
    for value in (values if isinstance(values, list) else [])[:MAX_PIECES]:
        if not isinstance(value, dict):
            continue
        title, component, group = _text(value.get("title")), _text(value.get("component"), 60), _text(value.get("group"), 60)
        if title and component and {"title": title, "component": component, "group": group} not in out:
            out.append({"title": title, "component": component, "group": group})
    return out


def pieces_for(pieces: list[dict], use: str) -> list[dict]:
    """The pieces Lulia suggests for a class that uses HMH this way, each with its kind. A class that has Lulia make
    its own is shown the printable ones, which is what Lulia's stand in place of."""
    wanted = {"print": {"print"}, "online": {"online"}, "both": {"print", "online"}}.get(use, {"print"})
    seen, out = set(), []
    for piece in pieces or []:
        kind = piece_kind(piece.get("component") or "", piece.get("group") or "")
        key = (piece.get("title"), piece.get("component"))
        if kind in wanted and key not in seen:
            seen.add(key)
            out.append({"title": piece["title"], "component": piece["component"], "kind": kind})
    return out


def page_range(first: int | None, last: int | None) -> str | None:
    if not first:
        return None
    return f"{first}–{last}" if last and last > first else str(first)


def _standards_of(found: list[dict], kept_codes: dict) -> tuple[list[str], str | None]:
    """The standards of a calendar lesson's HMH lessons, and where they came from: HMH's own codes, the teacher's pick on the
    HMH tab, or Lulia's match (Phase 132). ([], None) when nobody has said; ([], "lulia") when the answer is none of them."""
    from src.lms_agents.tools import textbook_standards
    codes, said = [], set()
    for candidate in found:
        theirs, source = textbook_standards.of_lesson(candidate, kept_codes)
        codes += [c["code"] for c in theirs if c["code"] not in codes]
        if source:
            said.add(source)
    if not said:
        return [], None
    # The teacher's pick on the HMH tab is changed there, so a calendar day says it came with its textbook lesson.
    return codes, "lulia" if said == {textbook_standards.LULIA} else "textbook"


def enrich_units(units: list[dict], rows: list[dict], pages: list[dict] | None = None, use: str = "print",
                 links: dict | None = None, kept_codes: dict | None = None) -> int:
    """Give each pacing lesson its textbook lesson, where it has none of its own: its HMH link, standards, I Can, the
    student book pages (Phase 108) and the HMH pieces that fit how the class uses HMH. The teacher's own match comes first
    (`links`, Phase 115), then the module and lesson the calendar names. Returns how many."""
    from src.lms_agents.tools import textbook_match
    if not rows and not pages:
        return 0
    by_key = {c["key"]: c for c in textbook_match.candidates(rows, pages or [])}
    matched = 0
    for unit in units or []:
        for lesson in unit.get("lessons") or []:
            if lesson.get("archived"):
                continue
            found, source = textbook_match.resolve(unit, lesson, links or {}, by_key, rows)
            parts = [textbook_match.part(c, use) for c in found]
            both = textbook_match.merged(parts)
            if both["book_pages"]:
                lesson["book_pages"] = both["book_pages"]
            else:
                lesson.pop("book_pages", None)
            if both["hmh_own"]:
                lesson["hmh_own"] = both["hmh_own"]
            else:
                lesson.pop("hmh_own", None)
            if not found or source == "page":      # a numbered lesson whose HMH page is not read yet has its pages only
                lesson.pop("hmh_pieces", None)
                continue
            matched += 1
            kept = [c["row"] for c in found if c["row"]]
            lesson["hmh_pieces"] = both["hmh_pieces"]
            if both["hmh_url"] and not lesson.get("hmh_url"):
                lesson["hmh_url"] = both["hmh_url"]
            target, said = _standards_of(found, kept_codes or {})
            if not lesson.get("target_standards") and target:
                lesson["target_standards"] = target
                lesson["standards_from"] = said
            elif not lesson.get("target_standards") and said:          # looked at, and no standard of the state's fits
                lesson["standards_from"] = "no_standard"
            review = list(dict.fromkeys(code for row in kept for code in row["review_standards"] or []))
            if not lesson.get("review_standards") and review:
                lesson["review_standards"] = [c for c in review if c not in (lesson.get("target_standards") or [])]
            if both["i_can"]:
                lesson["i_can"] = both["i_can"]
            lesson["textbook"] = {"publisher": PUBLISHER, "key": parts[0]["key"], "program": parts[0]["program"], "title": both["title"],
                                  "label": " + ".join(p["label"] for p in parts), "unit": parts[0]["unit"], "from": source,
                                  "standards_read": all(p["standards_read"] for p in parts)}
            if len(parts) > 1:
                lesson["textbook"]["parts"] = parts
    return matched


_COLUMNS = """lesson_ref, program_id, program_name, unit_label, unit_name, unit_number, lesson_label, lesson_number,
              title, hmh_url, i_can, target_standards, review_standards, unknown_standards, standards_read_at, pieces,
              group_name, created_at, updated_at"""


def pages_for(cur, class_id: str) -> list[dict]:
    """The student book's page numbers the class has, by module and lesson (Phase 108)."""
    cur.execute("SELECT to_regclass('public.class_textbook_pages') IS NOT NULL AS present")
    if not cur.fetchone()["present"]:
        return []
    cur.execute("""SELECT book_id, book_title, unit_number, unit_name, lesson_number, title, first_page, last_page, updated_at
                     FROM class_textbook_pages WHERE class_id = %s::uuid ORDER BY unit_number, lesson_number""", (class_id,))
    rows = [dict(row) for row in cur.fetchall()]
    return _of_this_subject(cur, class_id, rows, "book_title")


def _of_this_subject(cur, class_id: str, rows: list[dict], source: str) -> list[dict]:
    """Without a row of plainly another subject (Phase 114): math kept in a science class is never shown or used."""
    if not rows:
        return rows
    cur.execute("SELECT name, subject FROM classes WHERE class_id = %s::uuid", (class_id,))
    cls = dict(cur.fetchone() or {})
    return [row for row in rows if not subject_conflict(row[source], cls)]


def hmh_use_for(cur, class_id: str) -> str:
    """How the class uses HMH: print (student book pages and PDFs, the default), online or both."""
    cur.execute("SELECT template_prefs->>'hmh_use' AS use FROM classes WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    use = row["use"] if row else None
    return use if use in HMH_USES else "print"


def textbook_for(cur, class_id: str) -> tuple[list[dict], list[dict], str]:
    return rows_for(cur, class_id), pages_for(cur, class_id), hmh_use_for(cur, class_id)


def rows_for(cur, class_id: str) -> list[dict]:
    """The class's textbook lessons, in the book's order. Empty when the table is not there yet."""
    cur.execute("SELECT to_regclass('public.class_textbook_lessons') IS NOT NULL AS present")
    if not cur.fetchone()["present"]:
        return []
    cur.execute(
        f"""SELECT {_COLUMNS} FROM class_textbook_lessons WHERE class_id = %s::uuid
             ORDER BY program_name, group_name, unit_number NULLS LAST, unit_label, lesson_number NULLS LAST, title""",
        (class_id,),
    )
    return _of_this_subject(cur, class_id, [dict(row) for row in cur.fetchall()], "program_name")


def _public(row: dict, pages: list[dict] | None = None, use: str = "print") -> dict:
    read = row["standards_read_at"]
    page = next((p for p in pages or [] if (p["unit_number"], p["lesson_number"]) == (row["unit_number"], row["lesson_number"])), None)
    return {**{k: row[k] for k in ("lesson_ref", "program_id", "program_name", "group_name", "unit_label", "unit_name", "unit_number",
                                     "lesson_label", "lesson_number", "title", "hmh_url", "i_can",
                                     "target_standards", "review_standards", "unknown_standards")},
            "standards_read": read is not None, "standards_read_at": read.isoformat() if read else None,
            "book_pages": page_range(page["first_page"], page["last_page"]) if page else None,
            "pieces": pieces_for(row.get("pieces") or [], use)}


def pacing_summary(cur, class_id: str, rows: list[dict]) -> dict:
    """How many of the class's pacing lessons name a textbook lesson Lulia has."""
    from src.lms_agents.tools.class_pacing import _load
    units = _load(cur, class_id).get("units") or []
    total = sum(1 for unit in units for lesson in unit.get("lessons") or [] if not lesson.get("archived"))
    matched = sum(1 for unit in units for lesson in unit.get("lessons") or []
                  if not lesson.get("archived") and lesson.get("textbook"))
    with_pages = sum(1 for unit in units for lesson in unit.get("lessons") or []
                     if not lesson.get("archived") and lesson.get("book_pages"))
    return {"lessons": total, "matched": matched, "with_pages": with_pages}


def list_lessons(class_id: str, teacher_id: str) -> dict:
    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        rows, pages, use = textbook_for(cur, class_id)
        return {"lessons": [_public(row, pages, use) for row in rows], "pacing": pacing_summary(cur, class_id, rows),
                "book": _book_summary(pages), "hmh_use": use}


def _book_summary(pages: list[dict]) -> dict | None:
    if not pages:
        return None
    return {"title": pages[0]["book_title"], "lessons": len(pages),
            "modules": sorted({p["unit_number"] for p in pages})}


MAX_BOOK_LESSONS = 400


def _refuse(found) -> None:
    if found:
        raise MisfitProblem(found.message)


def save_book(class_id: str, teacher_id: str, raw: Any, chosen: bool = False) -> dict:
    """Keep the student book's page numbers the bookmark read from the Student eBook's contents pages (Phase 108).
    A book that is not for this class is refused (`class_fit`); `chosen` is the teacher saying it is."""
    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    if not isinstance(raw, dict):
        raise TextbookProblem("That was not a student book Lulia can keep.")
    book_id = _text(raw.get("id"), 80)
    title = _text(raw.get("title"), 160)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,80}", book_id or "") or not title:
        raise TextbookProblem("Lulia could not tell which student book this is.")
    kept = []
    for item in (raw.get("lessons") if isinstance(raw.get("lessons"), list) else [])[:MAX_BOOK_LESSONS]:
        if not isinstance(item, dict):
            continue
        try:
            unit, number, first = int(item.get("unit_number")), int(item.get("lesson_number")), int(item.get("first_page"))
            last = int(item["last_page"]) if item.get("last_page") not in (None, "") else None
        except (TypeError, ValueError):
            continue
        name, lesson_title = _text(item.get("unit_name")), _text(item.get("title"))
        if not (0 < unit < 100 and 0 < number < 60 and 0 < first < 5000) or not lesson_title or (last is not None and not first <= last < first + 60):
            continue
        kept.append((unit, name, number, lesson_title, first, last))
    if not kept:
        raise TextbookProblem("Lulia found no lessons with page numbers in that book's contents.")
    with _cursor() as cur:
        _refuse(misfit(title, dict(_class_info(cur, class_id, teacher_id)), chosen=chosen))
        for unit, name, number, lesson_title, first, last in kept:
            cur.execute(
                """INSERT INTO class_textbook_pages (class_id, teacher_id, book_id, book_title, unit_number, unit_name,
                                                     lesson_number, title, first_page, last_page)
                   VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (class_id, book_id, unit_number, lesson_number) DO UPDATE SET
                       book_title = EXCLUDED.book_title, unit_name = EXCLUDED.unit_name, title = EXCLUDED.title,
                       first_page = EXCLUDED.first_page, last_page = EXCLUDED.last_page, updated_at = NOW()""",
                (class_id, teacher_id, book_id, title, unit, name, number, lesson_title, first, last),
            )
        rows, pages, use = textbook_for(cur, class_id)
        return {"saved": len(kept), "book": _book_summary(pages), "lessons": [_public(row, pages, use) for row in rows],
                "pacing": pacing_summary(cur, class_id, rows), "hmh_use": use}


WINDOW_BEFORE, WINDOW_AFTER = 3, 28      # days around today whose calendar lessons Lulia reads HMH for
MAX_STANDARDS_READS = 40                  # lesson pages the bookmark opens in one click


def _dates(lesson: dict) -> list[str]:
    dates = [d for d in lesson.get("planned_dates") or [] if isinstance(d, str)]
    return dates or ([lesson["planned_date"]] if isinstance(lesson.get("planned_date"), str) else [])


def window_lessons(units: list[dict], today) -> list[tuple[dict, dict]]:
    """The calendar lessons HMH is read for: those dated from a few days ago to four weeks ahead, else the
    lessons of the first two units with a lesson not taught yet (a calendar with no dates)."""
    from datetime import timedelta
    start, end = (today - timedelta(days=WINDOW_BEFORE)).isoformat(), (today + timedelta(days=WINDOW_AFTER)).isoformat()
    live = [(unit, lesson) for unit in units or [] for lesson in unit.get("lessons") or []
            if not lesson.get("archived") and lesson.get("kind") != "assessment"]
    dated = [(unit, lesson) for unit, lesson in live if any(start <= day <= end for day in _dates(lesson))]
    if dated or any(_dates(lesson) for _, lesson in live):
        return dated
    open_units = [unit for unit in units or [] if any(
        not lesson.get("archived") and lesson.get("status") not in ("completed", "skipped") for lesson in unit.get("lessons") or [])][:2]
    return [(unit, lesson) for unit, lesson in live if any(unit is chosen for chosen in open_units)]


def needs_for(units: list[dict], rows: list[dict], today, pages: list[dict] | None = None, links: dict | None = None) -> dict:
    """What the class's calendar needs from HMH next: modules whose lessons Lulia has not read (by the number in
    the calendar's unit name, or in the HMH lesson the teacher matched), and textbook lessons the calendar uses whose
    standards are not read yet. A review day, a test and a lesson the teacher said HMH does not have need nothing."""
    from src.lms_agents.tools import textbook_match
    from src.lms_agents.tools.lesson_standards import names_no_skill
    window = window_lessons(units, today)
    known_units = {row["unit_number"] for row in rows if row["unit_number"] is not None}
    by_key = {c["key"]: c for c in textbook_match.candidates(rows, pages or [])}
    modules: set[int] = set()
    refs: list[dict] = []
    unnamed = unmatched = matched = 0
    for unit, lesson in window:
        found, source = textbook_match.resolve(unit, lesson, links or {}, by_key, rows)
        if source in ("teacher", "number"):
            matched += 1
            for candidate in found:
                row = candidate["row"]
                if row is None:                 # its pages are known, its HMH page is not
                    modules.add(candidate["unit_number"])
                elif row["standards_read_at"] is None and all(r["ref"] != row["lesson_ref"] for r in refs):
                    refs.append({"ref": row["lesson_ref"], "program_id": row["program_id"]})
            continue
        if names_no_skill(lesson.get("title")) or textbook_match.found_none(links or {}, unit.get("name"), lesson.get("title")):
            matched += 1                        # "Review", "Go over test", or Lulia looked and the book has none
            continue
        number = unit_number(unit.get("name") or "")
        if number is None:
            unnamed += 1
        elif number in known_units:
            unmatched += 1          # the module is read, but this lesson names none of its lessons
        else:
            modules.add(number)
    return {"modules": sorted(modules), "refs": refs[:MAX_STANDARDS_READS], "window": len(window),
            "matched": matched, "unnamed": unnamed, "unmatched": unmatched}


def teacher_needs(teacher_id: str, today=None) -> dict:
    """For each of the teacher's classes with a calendar: its HMH program so far and what its calendar needs."""
    from datetime import date

    from src.lms_agents.tools.class_pacing import _cursor, _load
    from src.lms_agents.tools.textbook_match import links_for
    today = today or date.today()
    out = []
    with _cursor() as cur:
        cur.execute("""SELECT c.class_id, c.name, c.grade_level, c.subject FROM classes c
                         JOIN class_pacing_maps m ON m.class_id = c.class_id
                        WHERE c.teacher_id = %s::uuid ORDER BY c.name""", (teacher_id,))
        for cls in cur.fetchall():
            class_id = str(cls["class_id"])
            rows = rows_for(cur, class_id)
            need = needs_for(_load(cur, class_id).get("units") or [], rows, today, pages_for(cur, class_id),
                             links_for(cur, class_id))
            if not need["window"]:
                continue
            programs = {}
            for row in rows:
                programs[(row["program_id"], row["program_name"])] = programs.get((row["program_id"], row["program_name"]), 0) + 1
            program = max(programs, key=programs.get) if programs else None
            out.append({"class_id": class_id, "name": cls["name"], "grade_level": cls["grade_level"], "subject": cls["subject"],
                        "program": {"id": program[0], "name": program[1]} if program else None, **need})
    return {"classes": out, "window_days": WINDOW_AFTER}


def _split_codes(cur, info: dict, codes: list[str]) -> tuple[list[str], list[str], list[str]]:
    """HMH's codes as the class's catalog writes them: the class's grade, others to review, unknown left out."""
    from src.lms_agents.tools.class_pacing import _standards
    target = _standards(cur, info, codes, target=True)
    rest = [code for code in codes if code not in target]
    review = _standards(cur, info, rest, target=False)
    unknown = [code for code in rest if code not in review]
    as_written = lambda found: list(dict.fromkeys(found[code]["code"] for code in codes if code in found))  # noqa: E731
    return as_written(target), as_written(review), unknown


def save_reading(class_id: str, teacher_id: str, raw: Any, chosen: bool = False) -> dict:
    """Keep what the bookmark read: every lesson on a module page, or one lesson with its I Can and standards. A program
    that is not for this class is refused (`class_fit`); `chosen` is the teacher saying it is."""
    from psycopg2.extras import Json

    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    reading = clean_reading(raw)
    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        _refuse(misfit(reading["program_name"], dict(info), chosen=chosen))
        listed = {lesson["ref"]: lesson for lesson in reading["lessons"]}
        detail = reading["lesson"]
        if detail:
            listed[detail["ref"]] = {**listed.get(detail["ref"], {}), **{k: v for k, v in detail.items() if v not in (None, "")}}
        for lesson in listed.values():
            cur.execute(
                """INSERT INTO class_textbook_lessons
                       (class_id, teacher_id, publisher, program_id, program_name, lesson_ref, unit_label, unit_name,
                        unit_number, lesson_label, lesson_number, title, hmh_url, group_name)
                   VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (class_id, publisher, lesson_ref) DO UPDATE SET
                       program_id = EXCLUDED.program_id, program_name = EXCLUDED.program_name,
                       unit_label = COALESCE(NULLIF(EXCLUDED.unit_label, ''), class_textbook_lessons.unit_label),
                       unit_name = COALESCE(NULLIF(EXCLUDED.unit_name, ''), class_textbook_lessons.unit_name),
                       unit_number = COALESCE(EXCLUDED.unit_number, class_textbook_lessons.unit_number),
                       lesson_label = COALESCE(NULLIF(EXCLUDED.lesson_label, ''), class_textbook_lessons.lesson_label),
                       lesson_number = COALESCE(EXCLUDED.lesson_number, class_textbook_lessons.lesson_number),
                       group_name = COALESCE(NULLIF(EXCLUDED.group_name, ''), class_textbook_lessons.group_name),
                       title = EXCLUDED.title, hmh_url = EXCLUDED.hmh_url, updated_at = NOW()""",
                (class_id, teacher_id, PUBLISHER, reading["program_id"], reading["program_name"], lesson["ref"],
                 lesson.get("unit_label") or "", lesson.get("unit_name") or "", lesson.get("unit_number"),
                 lesson.get("label") or "", lesson.get("number"), lesson["title"],
                 hmh_lesson_url(reading["program_id"], lesson["ref"]), reading["group"] or ""),
            )
        kept = None
        if detail:
            target = review = unknown = []
            if detail["standards"]:
                target, review, unknown = _split_codes(cur, info, detail["standards"])
            cur.execute(
                """UPDATE class_textbook_lessons SET i_can = COALESCE(%s, i_can),
                          target_standards = CASE WHEN %s THEN %s ELSE target_standards END,
                          review_standards = CASE WHEN %s THEN %s ELSE review_standards END,
                          unknown_standards = CASE WHEN %s THEN %s ELSE unknown_standards END,
                          standards_read_at = CASE WHEN %s THEN NOW() ELSE standards_read_at END
                    WHERE class_id = %s::uuid AND publisher = %s AND lesson_ref = %s""",
                (detail["i_can"], bool(detail["standards"]), Json(target), bool(detail["standards"]), Json(review),
                 bool(detail["standards"]), Json(unknown), bool(detail["standards"]),
                 class_id, PUBLISHER, detail["ref"]),
            )
            if detail.get("pieces"):
                cur.execute("UPDATE class_textbook_lessons SET pieces = %s WHERE class_id = %s::uuid AND publisher = %s "
                            "AND lesson_ref = %s", (Json(detail["pieces"]), class_id, PUBLISHER, detail["ref"]))
            kept = {"ref": detail["ref"], "title": detail["title"], "i_can": detail["i_can"],
                    "target_standards": target, "review_standards": review, "unknown_standards": unknown,
                    "standards_shown": detail["standards_shown"], "pieces": len(detail.get("pieces") or [])}
        rows, pages, use = textbook_for(cur, class_id)
        return {"program": {"id": reading["program_id"], "name": reading["program_name"]},
                "saved": len(listed), "lesson": kept, "lessons": [_public(row, pages, use) for row in rows],
                "pacing": pacing_summary(cur, class_id, rows), "book": _book_summary(pages), "hmh_use": use}
