"""Which textbook lesson is this calendar day? (Phase 115)

HMH lessons join a calendar by module and lesson number (`class_textbook._match`). Brian's 5th grade calendar gives a
day in a few words ("Adding fractions · Unlike denominators"), with no number and none of HMH's titles, so 0 of its 56
lessons matched and no day had its book pages. Here Lulia suggests a lesson of the class's own book for each such day,
and the teacher accepts or changes it.

- A suggestion does nothing. A wrong match would put the wrong pages on a day and stop Lulia making its sheet, so only
  what the teacher accepts (`source = 'teacher'`) reaches the calendar, the planner or a sheet.
- The choice is kept by the lesson's words (`lesson_standards.lesson_key`), so a Drive re-sync does not lose it. When a
  lesson is reworded it follows (`follow_rewording`): as it was when the words say the same thing, else as a suggestion.
- What is kept is HMH's own lesson id (`permanent`), because a number is not one lesson once a second Science discipline
  is read: "1.2" was Life Science's until Earth Science's Unit 1 arrived. Older answers kept by number are still found.
- The candidates are the class's own HMH list: the lessons the bookmark read, and every lesson of the Student eBook's
  contents pages, which carry the page numbers. The model only picks from that list; code drops anything else.
- One call for the lessons still open, at the teacher's tap or after the bookmark listed HMH's lessons. A Drive lesson's
  words go to the model only with a class list to hide names (decision 10); without one, code matches what it can.
- A lesson of several days may take several HMH lessons, one after the other (`parts_for_day`).
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import logging
import os
import re
from datetime import date, timedelta
from typing import Any, Optional

from src.lms_agents.tools import textbook_sheets
from src.lms_agents.tools.class_textbook import _match, lesson_number, page_range, pieces_for, unit_number
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.lesson_standards import lesson_key, names_no_skill
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.standards_match import _stem_regex, match_stems

log = logging.getLogger(__name__)

MAX_HMH = 3                 # HMH lessons one calendar lesson can take
MAX_ASKED = 60              # calendar lessons in one call
MAX_CANDIDATES = 260        # HMH lessons shown to the model
ASK_BACK = 3                # days back: yesterday's lesson still matters, September's does not
NO_SUGGESTIONS = "Lulia couldn't suggest HMH lessons right now. You can choose them yourself."
NO_CLASS_LIST = ("Add your class list first. Lulia hides every student's name before it reads your calendar's words, and "
                 "with no list it cannot. You can also choose the lessons yourself.")


# ---------------------------------------------------------------------------
# The class's own list of HMH lessons
# ---------------------------------------------------------------------------
def candidates(rows: list[dict], pages: list[dict]) -> list[dict]:
    """Every lesson of the class's HMH book, in its order, each with a key that stays the same whichever the bookmark read
    first: "6.1" for Module 6 Lesson 1, or HMH's own lesson number where a number is not one lesson (Science numbers its
    units within each discipline)."""
    pairs: dict[tuple, int] = {}
    for row in rows:
        pair = (row["unit_number"], row["lesson_number"])
        pairs[pair] = pairs.get(pair, 0) + 1
    by_page = {(p["unit_number"], p["lesson_number"]): p for p in pages}
    out, used = [], set()
    for row in rows:
        pair = (row["unit_number"], row["lesson_number"])
        numbered = None not in pair and pairs[pair] == 1
        page = by_page.get(pair) if numbered else None
        if numbered:
            used.add(pair)
        key = f"{pair[0]}.{pair[1]}" if numbered else row.get("lesson_ref") or f"{row.get('hmh_url')}|{row['title']}"
        out.append({"key": key, "row": row, "page": page, "unit_number": pair[0], "lesson_number": pair[1],
                    "unit_label": row.get("unit_label") or "", "unit_name": row.get("unit_name") or "",
                    "lesson_label": row.get("lesson_label") or "", "title": row["title"]})
    for pair, page in by_page.items():
        if pair not in used:
            out.append({"key": f"{pair[0]}.{pair[1]}", "row": None, "page": page, "unit_number": pair[0], "lesson_number": pair[1],
                        "unit_label": f"Module {pair[0]}", "unit_name": page.get("unit_name") or "",
                        "lesson_label": f"Lesson {pair[1]}", "title": page.get("title") or f"Lesson {pair[1]}"})
    big = 10_000
    # By number; Science's units share their numbers between disciplines, so there the unit's name keeps them together.
    out.sort(key=lambda c: (c["unit_number"] if c["unit_number"] is not None else big, "" if "." in c["key"] else c["unit_name"],
                            c["lesson_number"] if c["lesson_number"] is not None else big, c["title"]))
    return out


def permanent(keys: list[str], found: list[dict]) -> list[str]:
    """The keys as they are kept: HMH's own lesson id, or the module and lesson number of a lesson known by its pages only."""
    rows = {c["key"]: c["row"] for c in found}
    return [(rows.get(key) or {}).get("lesson_ref") or key for key in keys]


def find(key: str, by_key: dict[str, dict], kept_at: Any = None) -> Optional[dict]:
    """The lesson a kept key means now. A key kept as a number that has since become two lessons means the one the class
    had when it was kept; when that is not plain it means nothing, and the teacher is asked again."""
    if key in by_key:
        return by_key[key]
    for candidate in by_key.values():
        if candidate["row"] and candidate["row"].get("lesson_ref") == key:
            return candidate
    pair = re.fullmatch(r"(\d+)\.(\d+)", key)
    if not pair or kept_at is None:
        return None
    number = (int(pair.group(1)), int(pair.group(2)))
    had = [c for c in by_key.values() if c["row"] and (c["unit_number"], c["lesson_number"]) == number
           and c["row"].get("created_at") and c["row"]["created_at"] <= kept_at]
    return had[0] if len(had) == 1 else None


def _find_all(link: dict, by_key: dict[str, dict]) -> list[dict]:
    found = [find(key, by_key, link.get("kept_at")) for key in link["keys"]]
    return list({c["key"]: c for c in found if c}.values())


def public_candidate(candidate: dict) -> dict:
    page, row = candidate["page"], candidate["row"]
    return {**{k: candidate[k] for k in ("key", "unit_label", "unit_name", "lesson_label", "title")},
            "book_pages": page_range(page["first_page"], page["last_page"]) if page else None,
            "standards": list(row["target_standards"] or []) if row else []}


# ---------------------------------------------------------------------------
# What is kept
# ---------------------------------------------------------------------------
def links_for(cur, class_id: str) -> dict[str, dict]:
    """What is kept for the class's lessons, by lesson key: {keys, source, listed, kept_at}. Empty when the table is not
    there yet."""
    cur.execute("SELECT to_regclass('public.class_lesson_textbook') IS NOT NULL AS present")
    if not cur.fetchone()["present"]:
        return {}
    cur.execute("SELECT lesson_key, hmh_keys, source, listed, updated_at FROM class_lesson_textbook WHERE class_id = %s::uuid", (class_id,))
    return {row["lesson_key"]: {"keys": list(row["hmh_keys"] or []), "source": row["source"], "listed": row["listed"],
                                "kept_at": row["updated_at"]}
            for row in cur.fetchall()}


def found_none(links: dict[str, dict], unit_name: Any, title: Any) -> bool:
    """Lulia looked and the book has no lesson for it: nothing to ask HMH, and not the teacher's answer."""
    link = (links or {}).get(lesson_key(unit_name, title))
    return bool(link and link["source"] == "suggested" and not link["keys"])


def chosen_for(links: dict[str, dict], unit_name: Any, title: Any) -> Optional[list[str]]:
    """The teacher's own answer for a lesson: HMH keys, an empty list for "none of them", or None when there is none."""
    link = (links or {}).get(lesson_key(unit_name, title))
    return list(link["keys"]) if link and link["source"] == "teacher" else None


def resolve(unit: dict, lesson: dict, links: dict, by_key: dict[str, dict], rows: list[dict]) -> tuple[list[dict], Optional[str]]:
    """The HMH lessons of a calendar lesson and who said so: "teacher" (their choice, which may be none), "number" (the
    calendar names the module and lesson, or HMH's title), or nothing. A choice whose lesson is no longer in the list is
    open again: it is never read as "none of HMH's"."""
    keys = chosen_for(links, unit.get("name"), lesson.get("title"))
    if keys is not None:
        found = _find_all(links[lesson_key(unit.get("name"), lesson.get("title"))], by_key)
        return (found, "teacher") if found or not keys else ([], None)
    named, source = by_number(unit, lesson, by_key, rows)
    if named is None or doubtful(lesson.get("title") or "", named, by_key.values()):
        return [], None
    return [named], source


def by_number(unit: dict, lesson: dict, by_key: dict[str, dict], rows: list[dict]) -> tuple[Optional[dict], Optional[str]]:
    """The HMH lesson the calendar itself names, and "number", or "page" when only its pages are known."""
    row = _match(unit.get("name") or "", lesson.get("title") or "", rows) if rows else None
    if row:
        return next(c for c in by_key.values() if c["row"] is row), "number"
    # A numbered lesson of a book the bookmark read only the contents of still has its pages.
    pair = (unit_number(unit.get("name") or ""), lesson_number(lesson.get("title") or ""))
    page_only = by_key.get(f"{pair[0]}.{pair[1]}") if None not in pair else None
    return (page_only, "page") if page_only and page_only["page"] else (None, None)


def _skill_stems(title: str) -> list[str]:
    """The words of a calendar day that name a skill: not its numbers, pages or how the day runs."""
    from src.lms_agents.tools.lesson_standards import _HOW_WORDS, _NUMBERING
    text = re.sub(r"pg?\.?\s*\d+(?:\s*-\s*\d+)?", " ", (title or "").lower())
    text = re.sub(r"[^a-z\s'-]", " ", _NUMBERING.sub(" ", text))
    return [stem for stem in match_stems(text) if stem not in _HOW_WORDS] if text.strip() else []


def doubtful(title: str, named: dict, found) -> bool:
    """True when the number points at one HMH lesson and the day's own words at another. A calendar often stays under an
    old heading: Brian's "L1 write expressions" sits under Module 2, whose Lesson 1 is division, and Write Numerical
    Expressions is 4.1. Then neither is put on the day; the teacher is asked."""
    stems = _skill_stems(title)
    if not stems:
        return False
    patterns = [_stem_regex(stem) for stem in stems]

    def hits(candidate: dict) -> int:
        return sum(1 for pattern in patterns if re.search(pattern, candidate["title"].lower()))
    return hits(named) == 0 and any(hits(c) > 0 for c in found if c["key"] != named["key"])


def _keep(cur, class_id: str, teacher_id: str, unit_name: str, title: str, keys: list[str], source: str, listed: int) -> None:
    from psycopg2.extras import Json
    cur.execute(
        """INSERT INTO class_lesson_textbook (class_id, teacher_id, lesson_key, unit_name, title, hmh_keys, source, listed)
           VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (class_id, lesson_key) DO UPDATE SET
               unit_name = EXCLUDED.unit_name, title = EXCLUDED.title, hmh_keys = EXCLUDED.hmh_keys,
               source = EXCLUDED.source, listed = EXCLUDED.listed, updated_at = NOW()
           WHERE class_lesson_textbook.source <> 'teacher' OR EXCLUDED.source = 'teacher'""",
        (class_id, teacher_id, lesson_key(unit_name, title), (unit_name or "")[:160], (title or "")[:160], Json(keys), source, listed),
    )


# ---------------------------------------------------------------------------
# A lesson the teacher reworded
# ---------------------------------------------------------------------------
_FILLER = {"the", "a", "an", "and", "of", "to", "with", "for", "in", "on", "us", "our", "by"}


def same_words(old: str, new: str) -> bool:
    """True when two titles say the same thing: the same words and numbers, whatever their order, small words or marks.
    Nothing looser: "Adding fractions" and "Subtracting fractions" are one word apart."""
    def words(title: str) -> set[str]:
        found = [w for w in re.findall(r"[a-z0-9&]+", (title or "").lower()) if w not in _FILLER]
        return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in found}
    return bool(words(old)) and words(old) == words(new)


def reworded(before: list[dict], after: list[dict]) -> list[tuple[str, str, str, str]]:
    """The lessons whose unit or title changed between two versions of a class's map: (old unit, old title, new unit, new
    title). One is the same lesson by its id, or (a Drive calendar gives a reworded lesson a new id) by its own days."""
    from src.lms_agents.tools.class_textbook import _dates

    def live(units: list[dict]) -> dict[str, tuple[dict, dict]]:
        return {lesson["id"]: (unit, lesson) for unit in units or [] for lesson in unit.get("lessons") or []
                if not lesson.get("archived")}

    old, new = live(before), live(after)
    pairs = [(old[key], new[key]) for key in old if key in new]
    gone, fresh = {}, {}
    for items, other, kept in ((old, new, gone), (new, old, fresh)):
        for key, pair in items.items():
            days = tuple(_dates(pair[1]))
            if key not in other and days:
                kept.setdefault(days, []).append(pair)
    pairs += [(gone[days][0], fresh[days][0]) for days in gone if len(gone[days]) == 1 and len(fresh.get(days, [])) == 1]
    out = [(a.get("name") or "", b.get("title") or "", c.get("name") or "", d.get("title") or "") for (a, b), (c, d) in pairs]
    return [change for change in out if lesson_key(change[0], change[1]) != lesson_key(change[2], change[3])]


def follow_rewording(cur, class_id: str, changes: list[tuple[str, str, str, str]]) -> None:
    """Keep the teacher's HMH lesson for a lesson they reworded. The same words said another way keep the answer; words
    that only share a skill make it a suggestion, which puts nothing on a day until the teacher accepts it."""
    links = links_for(cur, class_id) if changes else {}
    for old_unit, old_title, new_unit, new_title in changes:
        link = links.get(lesson_key(old_unit, old_title))
        if not link or link["source"] != "teacher":
            continue
        if same_words(old_title, new_title):
            source = "teacher"
        elif link["keys"] and set(_skill_stems(old_title)) & set(_skill_stems(new_title)):
            source = "suggested"
        else:
            continue
        # `updated_at` is copied: it says which lessons the class had when the answer was given (`find`).
        cur.execute(
            """INSERT INTO class_lesson_textbook (class_id, teacher_id, lesson_key, unit_name, title, hmh_keys, source, listed, updated_at)
               SELECT class_id, teacher_id, %s, %s, %s, hmh_keys, %s, listed, updated_at
                 FROM class_lesson_textbook WHERE class_id = %s::uuid AND lesson_key = %s
               ON CONFLICT (class_id, lesson_key) DO NOTHING""",
            (lesson_key(new_unit, new_title), new_unit[:160], new_title[:160], source, class_id, lesson_key(old_unit, old_title)),
        )


# ---------------------------------------------------------------------------
# What a matched lesson gives its days
# ---------------------------------------------------------------------------
def part(candidate: dict, use: str) -> dict:
    """One HMH lesson as a day uses it."""
    row, page = candidate["row"], candidate["page"]
    pieces = (row.get("pieces") if row else None) or []
    own = textbook_sheets.kinds_for(pieces, page) if use == textbook_sheets.USE else []
    return {"title": candidate["title"], "label": candidate["lesson_label"], "unit": candidate["unit_name"],
            "key": (row or {}).get("lesson_ref") or candidate["key"],          # as a sheet made for it is kept (Phase 132)
            "unit_label": candidate["unit_label"], "program": row["program_name"] if row else (page or {}).get("book_title"),
            "hmh_url": row["hmh_url"] if row else None, "i_can": row["i_can"] if row else None,
            "book_pages": page_range(page["first_page"], page["last_page"]) if page else None,
            "hmh_pieces": [] if own else pieces_for(pieces, use), "hmh_own": own,
            "standards_read": bool(row and row["standards_read_at"] is not None)}


def merged(parts: list[dict]) -> dict:
    """The HMH lessons of one calendar lesson as one: their pages, pieces, titles and I Can lines in order."""
    pieces, seen = [], set()
    for item in parts:
        for piece in item["hmh_pieces"]:
            mark = (piece["title"], piece["component"])
            if mark not in seen:
                seen.add(mark)
                pieces.append(piece)
    return {"book_pages": ", ".join(p["book_pages"] for p in parts if p["book_pages"]) or None, "hmh_pieces": pieces,
            "hmh_own": textbook_sheets.union(p.get("hmh_own") for p in parts),
            "hmh_url": next((p["hmh_url"] for p in parts if p["hmh_url"]), None),
            "i_can": " ".join(dict.fromkeys(p["i_can"] for p in parts if p["i_can"])) or None,
            "title": "; ".join(p["title"] for p in parts)}


def parts_for_day(parts: list[dict], period: int, periods: int) -> list[dict]:
    """The HMH lessons of one day of a lesson that takes several days: two HMH lessons over two days are one each, three
    over two are one and then two, and one over three days is the same one every day."""
    count, periods = len(parts), max(1, int(periods or 1))
    day = min(max(1, int(period or 1)), periods) - 1
    if count <= 1 or periods == 1:
        return list(parts)
    if count <= periods:
        return [parts[day * count // periods]]
    return parts[day * count // periods:(day + 1) * count // periods]


# ---------------------------------------------------------------------------
# Suggesting
# ---------------------------------------------------------------------------
def upcoming(units: list[dict], today: date) -> list[tuple[dict, dict]]:
    """The calendar's lessons from a few days ago on, or the units still open when the calendar has no dates. Tests, review
    days and archived lessons name no HMH lesson."""
    from src.lms_agents.tools.class_textbook import _dates
    start = (today - timedelta(days=ASK_BACK)).isoformat()
    live = [(unit, lesson) for unit in units or [] for lesson in unit.get("lessons") or []
            if not lesson.get("archived") and lesson.get("kind") != "assessment"
            and not names_no_skill(lesson.get("title")) and re.search(r"[A-Za-z]", lesson.get("title") or "")]
    if any(_dates(lesson) for _, lesson in live):
        return [(unit, lesson) for unit, lesson in live if any(day >= start for day in _dates(lesson))]
    return [(unit, lesson) for unit, lesson in live if lesson.get("status") not in ("completed", "skipped")]


def word_match(unit_name: str, title: str, found: list[dict]) -> list[str]:
    """The no-model match: the one or two HMH lessons whose title carries every word of the calendar's that names a skill,
    in the module the calendar names when it names one."""
    stems = _skill_stems(title)
    if len(stems) < 2:
        return []
    patterns = [_stem_regex(stem) for stem in stems]
    module = unit_number(unit_name or "")
    hits = [c for c in found if all(re.search(p, c["title"].lower()) for p in patterns)]
    hits = [c for c in hits if c["unit_number"] == module] or hits
    return [c["key"] for c in hits] if len(hits) <= 2 else []


def _ask(asked: list[tuple[dict, dict]], found: list[dict], info: dict, teacher_id: str, hide, client=None) -> Optional[dict[int, list[str]]]:
    """One call for every lesson. The HMH keys per lesson, or None when the model could not answer."""
    from src.lms_agents.tools.class_textbook import _dates
    from src.lms_agents.tools.curriculum_generator import _extract_json

    if client is None and not llm_api_key():
        return None
    ids = {c["key"]: (c["key"] if "." in c["key"] else f"h{i}") for i, c in enumerate(found)}
    back = {short: key for key, short in ids.items()}
    book, unit = [], None
    for candidate in found:
        if (candidate["unit_label"], candidate["unit_name"]) != unit:
            unit = (candidate["unit_label"], candidate["unit_name"])
            book.append(" ".join(x for x in (f"{unit[0]}:" if unit[0] else "", unit[1]) if x))
        codes = ", ".join((candidate["row"] or {}).get("target_standards") or [])
        page = candidate["page"]
        at = f", pp. {page_range(page['first_page'], page['last_page'])}" if page else ""
        book.append(f"  [{ids[candidate['key']]}] {candidate['title']}{at}{f' ({codes})' if codes else ''}")
    lines, shown = [], None
    for index, (u, lesson) in enumerate(asked):
        if u.get("name") != shown:
            shown = u.get("name")
            lines.append(f"CALENDAR UNIT {hide(shown or '')}")
        days = max(1, int(lesson.get("periods") or 1))
        when = _dates(lesson)
        lines.append(f"  {index}. {hide(lesson.get('title') or '')} ({days} day{'s' if days > 1 else ''}{f', {when[0]}' if when else ''})")
    user = f"""A grade {info['grade_level']} {info['subject']} teacher's calendar names each lesson in a few words, in teaching order.
Say which lessons of their textbook each one is, from this list only.

CALENDAR:
{chr(10).join(lines)}

TEXTBOOK LESSONS:
{chr(10).join(book)}

RULES:
- A match works on the skill the calendar's words name: the same operation, on the same kind of number. A lesson on fractions is not a lesson on mixed numbers or decimals.
- Textbook titles are often indirect (represent, estimate, assess, practice): read a title with its unit's name and its standards. When no title names the skill plainly, the lesson of that unit where the skill is worked on is the match.
- The calendar's unit is a hint, not a limit: a teacher often stays under one unit's heading after moving on, so a lesson in another module that names the skill is right. Keep the order: a later day is not an earlier lesson of the book.
- A page in the calendar ("Pg. 82") is the textbook's: the lesson whose pages hold it.
- One textbook lesson is usual. Give two or three, in the book's order, only when the calendar's words cover them all and it has that many days.
- Several days in a row with the same words share the book's lessons on that skill, in order.
- Give the lesson whenever the book works on the skill, even when the titles differ: the teacher checks every answer before it is used. Leave the list empty only when the book has no lesson on it (an earlier grade's skill, games, a project, a school event).

Return a JSON object: {{"lessons": [{{"index": 0, "textbook": ["6.1"]}}]}} with one entry for every calendar lesson.
Respond with ONLY the JSON object."""
    try:
        model = client or get_client(api_key=llm_api_key())
        model_id = os.getenv("OPENAI_TEXTBOOK_MATCH_MODEL") or model_for("routine")
        with usage_context(agent="textbook_match", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=4096,
                system="You match a teacher's calendar to the lessons of their textbook. You only use lessons from the list.",
                messages=[{"role": "user", "content": user}],
            )
        reply = _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001 - the teacher can choose; nothing else depends on it
        log.warning(f"[TextbookMatch] Match failed: {exc}")
        return None
    if not isinstance(reply, dict) or not isinstance(reply.get("lessons"), list):
        return None
    picks: dict[int, list[str]] = {}
    for item in reply["lessons"]:
        if isinstance(item, dict) and isinstance(item.get("index"), int) and isinstance(item.get("textbook"), list):
            keys = [back[str(value)] for value in item["textbook"] if str(value) in back]
            if item["textbook"] and not keys:
                continue        # only lessons that do not exist: not an answer
            picks[item["index"]] = list(dict.fromkeys(keys))[:MAX_HMH]
    return picks


def _state(cur, class_id: str, teacher_id: str) -> dict:
    from src.lms_agents.tools.class_pacing import _class_info, _load
    from src.lms_agents.tools.class_textbook import textbook_for

    info = dict(_class_info(cur, class_id, teacher_id))
    rows, pages, use = textbook_for(cur, class_id)
    return {"info": info, "rows": rows, "pages": pages, "use": use, "found": candidates(rows, pages),
            "units": _load(cur, class_id).get("units") or [], "links": links_for(cur, class_id)}


def _open(state: dict, today: date) -> list[tuple[dict, dict]]:
    """The lessons with no HMH lesson and no answer yet. A suggestion made from a shorter list is asked again."""
    by_key = {c["key"]: c for c in state["found"]}
    out = []
    for unit, lesson in upcoming(state["units"], today):
        hmh, source = resolve(unit, lesson, state["links"], by_key, state["rows"])
        if source:
            continue
        link = state["links"].get(lesson_key(unit.get("name"), lesson.get("title")))
        if link and link["source"] == "teacher":
            continue            # the teacher's answer is theirs to give again; a suggestion would never replace it
        if link and link["source"] == "suggested" and (link["listed"] or 0) >= len(state["found"]) \
                and all(find(k, by_key, link.get("kept_at")) for k in link["keys"]):
            continue
        out.append((unit, lesson))
    return out


def suggest(class_id: str, teacher_id: str, *, again: bool = False, today: Optional[date] = None, client=None) -> dict:
    """Suggest an HMH lesson for each calendar lesson that has none. At most one model call; nothing is put on a day."""
    from src.lms_agents.tools.class_pacing import _cursor
    from src.lms_agents.tools.roster_privacy import load_roster

    today = today or date.today()
    with _cursor() as cur:
        state = _state(cur, class_id, teacher_id)
        if again:
            cur.execute("DELETE FROM class_lesson_textbook WHERE class_id = %s::uuid AND source = 'suggested'", (class_id,))
            state["links"] = {key: link for key, link in state["links"].items() if link["source"] == "teacher"}
        roster = load_roster(cur, teacher_id)
    found = state["found"][:MAX_CANDIDATES]
    pending = _open(state, today)[:MAX_ASKED] if found else []
    note = None
    if pending:
        asked = [(u, lesson) for u, lesson in pending if lesson.get("source") != "google_drive" or bool(roster.students)]
        picks = _ask(asked, found, state["info"], teacher_id, roster.hide, client=client) if asked else None
        if asked and picks is None:
            note = NO_SUGGESTIONS
        elif not asked:
            note = NO_CLASS_LIST
        numbers = {id(lesson): index for index, (_, lesson) in enumerate(asked)}
        with _cursor() as cur:
            for unit, lesson in pending:
                index = numbers.get(id(lesson))
                keys = picks.get(index) if picks is not None and index is not None else None
                if keys is None:
                    keys = word_match(unit.get("name") or "", lesson.get("title") or "", found)
                    if not keys:
                        continue        # no answer: it can be asked again
                _keep(cur, class_id, teacher_id, unit.get("name") or "", lesson.get("title") or "", permanent(keys, found),
                      "suggested", len(state["found"]))
    return {**listing(class_id, teacher_id, today=today), "note": note}


def listing(class_id: str, teacher_id: str, *, today: Optional[date] = None) -> dict:
    """The calendar's coming lessons, each with its HMH lessons and where they came from, and the class's HMH list."""
    from src.lms_agents.tools.class_pacing import _cursor
    from src.lms_agents.tools.class_textbook import _dates

    today = today or date.today()
    with _cursor() as cur:
        state = _state(cur, class_id, teacher_id)
    by_key = {c["key"]: c for c in state["found"]}
    lessons = []
    for unit, lesson in upcoming(state["units"], today):
        hmh, source = resolve(unit, lesson, state["links"], by_key, state["rows"])
        link = state["links"].get(lesson_key(unit.get("name"), lesson.get("title")))
        if not source and link and link["source"] == "suggested":
            hmh, source = _find_all(link, by_key), "suggested"
        named = by_number(unit, lesson, by_key, state["rows"])[0] if source in (None, "suggested") else None
        lessons.append({"lesson_id": lesson["id"], "calendar_says": named["key"] if named else None, "unit": unit.get("name") or "", "title": lesson.get("title") or "",
                        "dates": _dates(lesson), "days": max(1, int(lesson.get("periods") or 1)),
                        "keys": [c["key"] for c in hmh], "source": source})
    return {"lessons": lessons, "hmh": [public_candidate(c) for c in state["found"]],
            "waiting": sum(1 for item in lessons if item["source"] == "suggested" and item["keys"]),
            "open": sum(1 for item in lessons if item["source"] is None)}


def save_choices(class_id: str, teacher_id: str, choices: list[dict]) -> dict:
    """The teacher's own HMH lessons for calendar lessons: keys, an empty list for "none of HMH's", or None to forget the
    choice. All of them or none, in one transaction."""
    from src.lms_agents.tools.class_pacing import PacingProblem, _cursor

    with _cursor() as cur:
        state = _state(cur, class_id, teacher_id)
        known = {c["key"] for c in state["found"]}
        lessons = {lesson["id"]: (unit, lesson) for unit in state["units"] for lesson in unit.get("lessons") or [] if not lesson.get("archived")}
        for choice in choices:
            pair = lessons.get(str(choice.get("lesson_id")))
            if pair is None:
                raise PacingProblem("One of those lessons is no longer in this class's calendar. Reload this page.", 404)
            unit, lesson = pair
            keys = choice.get("keys")
            if keys is None:
                cur.execute("DELETE FROM class_lesson_textbook WHERE class_id = %s::uuid AND lesson_key = %s",
                            (class_id, lesson_key(unit.get("name"), lesson.get("title"))))
                continue
            keys = list(dict.fromkeys(str(key) for key in keys))
            if len(keys) > MAX_HMH:
                raise PacingProblem(f"A calendar lesson can take up to {MAX_HMH} HMH lessons.")
            if set(keys) - known:
                raise PacingProblem("One of those HMH lessons is no longer in this class's list. Reload this page.")
            order = [c["key"] for c in state["found"]]
            _keep(cur, class_id, teacher_id, unit.get("name") or "", lesson.get("title") or "",
                  permanent(sorted(keys, key=order.index), state["found"]), "teacher", len(order))
    return listing(class_id, teacher_id)
