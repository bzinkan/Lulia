"""Standards for a calendar lesson that names none and has no textbook lesson (Phase 109).

Brian's calendars name a day in a few words ("Adding fractions · Unlike denominators"), with no codes and often no
lesson number, so nothing joined them to Ohio's standards and every sheet of the week came back with none. Here a
lesson's words are matched to the state's own clean list (`custom_units.unit_catalog`: this grade and the grades
beside it, one row a real standard, read with its lettered parts), in one call for the units the week touches, and
the answer is kept for the class by the lesson's words, so a lesson is asked about once and a Drive re-sync does not
lose it.

Create's topic matcher is not used: on these words it answered "test" with a ratio standard and "write expressions"
with a fraction one, because it searches every imported row, the alternate-assessment ladders too.

- The model only picks from the list; code drops anything else. "Nothing fits" is an answer and is kept as one.
- A day that only says review or test takes the codes of the lessons it follows, in code, never a guess.
- What the teacher picks (`source = 'teacher'`) is never replaced. What the calendar or HMH says comes before a match.
- A Drive lesson's words go to the model only with a class list to hide names (decision 10); without one, code
  matches the words it can and leaves the rest for the teacher.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import logging
import math
import os
import re
from typing import Any, Optional

from src.lms_agents.tools.class_textbook import unit_number
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.standards_match import _stem_regex, match_stems

log = logging.getLogger(__name__)

MAX_CODES_ASKED = 3        # a lesson takes one to three standards
MAX_CODES_CHOSEN = 10      # a teacher may choose more
MAX_LESSONS_ASKED = 60     # in one call
MAX_TEXT = 700             # of one standard's wording, with its lettered parts
NOTHING_FIT = "no_standard"
NO_MATCH_NOTE = "Lulia couldn't look up standards right now. You can add them yourself."

_NUMBERING = re.compile(
    r"\bm\s*\d+\s*l\s*\d+\b|\b(?:module|mod|unit|chapter|topic|lesson|les)\.?\s*\d+(?:\.\d+)?\b|\bl\d{1,2}\b|\d+", re.I)
# A day whose words are only these names no skill of its own.
_REVIEW_WORDS = {"review", "test", "tests", "quiz", "assessment", "exam", "checkpoint", "corrections", "study", "prep"}
_REVIEW_FILLER = {
    "module", "mod", "unit", "chapter", "topic", "lesson", "math", "science", "ela", "reading", "day", "days", "game",
    "games", "guide", "go", "over", "for", "of", "the", "and", "a", "an", "our", "end", "final", "practice", "page",
    "packet", "jeopardy", "kahoot", "check", "point", "correct",
}
# Words of a calendar that say how a day runs, not what it teaches (the no-model match leaves them out).
_HOW_WORDS = {
    "add", "adding", "find", "use", "using", "learn", "apply", "build", "intro", "page", "pages", "partners", "book",
    "warm", "warm-up", "spark", "start", "step", "out", "own", "from", "real", "world", "whiteboard", "put", "themselves",
    "material", "materials", "shared", "drive", "con't", "cont", "might", "not", "need", "pod", "game", "games", "powerpoint",
}


def _letters(text: Any) -> str:
    return " ".join(re.findall(r"[a-z0-9&]+", str(text or "").lower()))


def lesson_key(unit_name: Any, title: Any) -> str:
    """One lesson of a class by its words: the unit's number ("Module 6: Fractions" is unit 6) and its title."""
    number = unit_number(str(unit_name or ""))
    unit = f"unit {number}" if number is not None else _letters(unit_name)
    return f"{unit}|{_letters(title)}"[:300]


def names_no_skill(title: Any) -> bool:
    """True for "Review", "Test Mod 5", "Go over test": words that point back at the lessons before them."""
    words = re.findall(r"[a-z]+", _NUMBERING.sub(" ", str(title or "").lower()))
    return bool(words) and any(w in _REVIEW_WORDS for w in words) and all(
        w in _REVIEW_WORDS or w in _REVIEW_FILLER for w in words)


def rows_for(cur, class_id: str) -> dict[str, dict]:
    """What is kept for the class's lessons, by lesson key. Empty when the table is not there yet."""
    cur.execute("SELECT to_regclass('public.class_lesson_standards') IS NOT NULL AS present")
    if not cur.fetchone()["present"]:
        return {}
    cur.execute("""SELECT ls.lesson_key, ls.codes, ls.source, c.teacher_id, c.course_id
                   FROM class_lesson_standards ls JOIN classes c ON c.class_id = ls.class_id
                   WHERE ls.class_id = %s::uuid""", (class_id,))
    rows = cur.fetchall()
    if rows and rows[0]["course_id"] and any(row["source"] == "lulia" and row["codes"] for row in rows):
        from src.lms_agents.tools.course_standards import course_catalog

        course = course_catalog(cur, rows[0]["teacher_id"], class_id)
        if course is not None:
            allowed = {s["code"] for s in course["standards"]}
            # A class can be linked or its scope edited after a match. A stale suggestion
            # needs another match. Explicit teacher picks and imported codes stay intact.
            rows = [row for row in rows if row["source"] != "lulia" or allowed.issuperset(row["codes"] or ())]
    return {row["lesson_key"]: {"codes": list(row["codes"] or []), "source": row["source"]} for row in rows}


def enrich_units(units: list[dict], rows: dict[str, dict]) -> None:
    """Give each pacing lesson its standards where it has none of its own, and say where they came from.

    Run on every load after the textbook (`class_textbook.enrich_units`). The order: the teacher's own pick, the
    calendar's or HMH's codes, Lulia's match. A review or test day with none of those takes the codes of the lessons
    since the last test in its unit (the day after a test looks back at what was tested).
    """
    for unit in units or []:
        since_test: list[str] = []
        tested: list[str] = []
        for lesson in unit.get("lessons") or []:
            if lesson.get("archived"):
                continue
            row = rows.get(lesson_key(unit.get("name"), lesson.get("title")))
            if row and row["source"] == "teacher":
                lesson["target_standards"] = list(row["codes"])
                lesson["standards_from"] = "teacher"
            elif not lesson.get("target_standards"):
                if row and row["codes"]:
                    lesson["target_standards"] = list(row["codes"])
                    lesson["standards_from"] = "lulia"
                elif names_no_skill(lesson.get("title")):
                    if covered := (since_test or tested):
                        lesson["target_standards"] = list(covered)
                        lesson["standards_from"] = "unit"
                elif row:
                    lesson["standards_from"] = NOTHING_FIT
            if lesson.get("standards_from") == "unit" or names_no_skill(lesson.get("title")):
                pass        # it repeats the lessons before it
            else:
                since_test += [code for code in lesson.get("target_standards") or [] if code not in since_test]
            if lesson.get("kind") == "assessment" and since_test:
                tested, since_test = since_test, []


def needs_match(lesson: dict) -> bool:
    """A lesson that names something and has no standards and no answer yet."""
    return (not lesson.get("archived") and not lesson.get("target_standards")
            and lesson.get("standards_from") not in ("teacher", NOTHING_FIT)
            and not names_no_skill(lesson.get("title")) and bool(_letters(lesson.get("title"))))


def keyword_codes(title: str, standards: list[dict]) -> list[str]:
    """The no-model match, over the class's own grade only: one or two standards that clearly carry the words, else none."""
    text = re.sub(r"[^a-z\s'-]", " ", re.sub(r"\bpg?\.?\s*\d+(?:\s*-\s*\d+)?", " ", _NUMBERING.sub(" ", title.lower())))
    stems = [stem for stem in match_stems(text) if stem not in _HOW_WORDS] if text.strip() else []
    if not stems:
        return []
    patterns = [_stem_regex(stem) for stem in stems]
    scored = []
    for standard in standards:
        if standard.get("other_grade"):
            continue
        hay = re.sub(r"\s+", " ", f"{standard.get('description') or ''} {standard.get('domain') or ''}".lower())
        scored.append((sum(1 for pattern in patterns if re.search(pattern, hay)), standard["code"]))
    best = max((hits for hits, _ in scored), default=0)
    if best < (len(stems) if len(stems) <= 2 else max(2, math.ceil(len(stems) * 2 / 3))):
        return []
    top = [code for hits, code in scored if hits == best]
    return top if len(top) <= (1 if len(stems) == 1 else 2) else []


def _ask(units: list[dict], numbers: dict[str, int], catalog: dict, teacher_id: str, hide, client=None) -> Optional[dict[int, list[str]]]:
    """One call for every lesson numbered here. The codes per number, or None when the model could not answer."""
    from src.lms_agents.tools.curriculum_generator import _extract_json

    if client is None and not llm_api_key("openai"):
        return None
    lines = []
    for unit in units:
        lines.append(f"UNIT {hide(unit.get('name') or '')}")
        for lesson in unit.get("lessons") or []:
            if lesson.get("archived"):
                continue
            number = numbers.get(lesson["id"])
            lines.append(f"  {f'{number}.' if number is not None else '-'} {hide(lesson.get('title') or '')}")
    grade, subject = catalog["class_grade"], catalog["subject"]
    listing = "\n".join(
        f"[grade {s['grade']}] {s['code']}: {(s.get('full') or s['description'])[:MAX_TEXT]}" for s in catalog["standards"])
    user = f"""A grade {grade} {subject} teacher's calendar names each lesson in a few words, in teaching order.
Choose the standards each numbered lesson directly teaches, from this list only.

LESSONS:
{chr(10).join(lines)}

STANDARDS:
{listing}

RULES:
- Read a lesson with its unit and the lessons around it: "L3 find distance" in a unit on coordinate planes is distance on the coordinate plane.
- Use the class's own grade ({grade}) whenever a standard there names the lesson's skill. A skill that is an earlier or later grade's own (a warm-up into the unit) takes that grade's standard, not a class-grade standard about a harder version of it.
- 1 standard is usual, 2 when the lesson teaches both, never more than {MAX_CODES_ASKED}.
- Choose only what the lesson's own words say it teaches. Fewer is better than a loose fit.
- A lesson whose words name no skill (games, a party, a school event) gets an empty list. A number alone ("L1") takes its unit's skill only when the words around it make that skill plain.

Return a JSON object: {{"lessons": [{{"index": 0, "codes": ["CODE"]}}]}} with one entry for every numbered lesson.
Respond with ONLY the JSON object."""
    try:
        model = client or get_client(provider="openai", api_key=llm_api_key("openai"))
        # The main tier, not the fast one: one call a unit ($0.004), kept. On 32 lessons of Brian's two calendars asked
        # three times, 93 of 96 answers were right and the three others were blank; the fast tier's 94 had a wrong code.
        model_id = os.getenv("OPENAI_LESSON_STANDARDS_MODEL") or model_for("routine")
        with usage_context(agent="lesson_standards", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=4096,
                system="You match a teacher's lessons to education standards. You only use codes from the list.",
                messages=[{"role": "user", "content": user}],
            )
        reply = _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001 - the teacher can add standards; the week still builds
        log.warning(f"[LessonStandards] Match failed: {exc}")
        return None
    if not isinstance(reply, dict) or not isinstance(reply.get("lessons"), list):
        return None
    known = {s["code"] for s in catalog["standards"]}
    picks: dict[int, list[str]] = {}
    for item in reply["lessons"]:
        if isinstance(item, dict) and isinstance(item.get("index"), int) and isinstance(item.get("codes"), list):
            codes = [code for code in item["codes"] if isinstance(code, str) and code in known]
            if item["codes"] and not codes:
                continue        # only codes that do not exist: not an answer
            picks[item["index"]] = list(dict.fromkeys(codes))[:MAX_CODES_ASKED]
    return picks


def _with_parts(cur, catalog: dict) -> dict:
    """Expand only the selected public record. Reused codes alone cannot identify a parent."""
    from uuid import UUID

    from src.lms_agents.tools.standards_match import standards_subject

    subject = standards_subject(catalog.get("subject"))
    standards = [{**s, "full": s["description"]} for s in catalog["standards"]]
    chosen = {}
    for s in standards:
        if (s.get("tier") not in {"state", "national"} or not subject or s.get("subject") != subject
                or not s.get("framework_id") or not s.get("grade") or not s.get("code") or not s["description"]):
            continue
        try:
            identity = str(UUID(str(s.get("standard_id"))))
        except ValueError:
            continue
        chosen[identity] = s
    if not chosen:
        return {**catalog, "standards": standards}

    from src.lms_agents.tools.standards_switch import CURRENT_SQL
    cur.execute(
        f"""SELECT p.standard_id::text AS parent_id, p.framework_id::text AS framework_id, f.tier,
                  p.code, p.grade_level, p.description, c.code AS part, c.description AS detail
             FROM standards p JOIN standards_frameworks f ON f.framework_id = p.framework_id
             JOIN standards c ON c.parent_id = p.standard_id AND c.framework_id = p.framework_id
                             AND c.subject = p.subject AND c.grade_level = p.grade_level
            WHERE p.standard_id = ANY(%s::uuid[]) AND p.subject = %s
              AND {CURRENT_SQL} AND f.uploaded_by IS NULL
              AND ((f.tier = 'state' AND f.state_code = %s) OR f.tier = 'national')
              AND c.code ~ '[.][a-z]$' AND left(c.code, -2) = p.code
            ORDER BY p.standard_id, c.code""",
        (list(chosen), subject, catalog.get("state_code")),
    )
    parts = {}
    for row in cur.fetchall():
        parent = chosen[row["parent_id"]]
        if (str(parent["framework_id"]) != row["framework_id"] or parent["tier"] != row["tier"]
                or parent["code"] != row["code"] or parent["grade"] != row["grade_level"]
                or parent["description"] != " ".join((row["description"] or "").split())):
            continue
        text = " ".join((row["detail"] or "").split())
        if text:
            parts.setdefault((row["parent_id"], row["part"]), set()).add(text)
    for (identity, _), variants in parts.items():
        if len(variants) == 1:
            text = next(iter(variants))
            if text not in chosen[identity]["full"]:
                chosen[identity]["full"] += " " + text
    return {**catalog, "standards": standards}


def _keep(cur, class_id: str, teacher_id: str, unit_name: str, title: str, codes: list[str], source: str) -> None:
    from psycopg2.extras import Json
    cur.execute(
        """INSERT INTO class_lesson_standards (class_id, teacher_id, lesson_key, unit_name, title, codes, source)
           VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s)
           ON CONFLICT (class_id, lesson_key) DO UPDATE SET
               unit_name = EXCLUDED.unit_name, title = EXCLUDED.title, codes = EXCLUDED.codes,
               source = EXCLUDED.source, updated_at = NOW()
           WHERE class_lesson_standards.source <> 'teacher' OR EXCLUDED.source = 'teacher'""",
        (class_id, teacher_id, lesson_key(unit_name, title), (unit_name or "")[:160], (title or "")[:160], Json(codes), source),
    )


def match_lessons(class_id: str, teacher_id: str, lesson_ids: list[str], client=None) -> dict:
    """Find standards for these lessons and the rest of their units, and keep them. At most one model call."""
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load
    from src.lms_agents.tools.custom_units import unit_catalog
    from src.lms_agents.tools.roster_privacy import load_roster

    wanted = {str(value) for value in lesson_ids}
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        loaded = _load(cur, class_id)
        roster = load_roster(cur, teacher_id)
    units = loaded.get("units") or []
    # Only when a lesson of this week still needs an answer; then its whole unit, so next week asks nothing.
    open_units = [unit for unit in units if any(lesson["id"] in wanted and needs_match(lesson) for lesson in unit.get("lessons") or [])]
    pending = [(unit, lesson) for unit in open_units for lesson in unit.get("lessons") or [] if needs_match(lesson)]
    pending.sort(key=lambda pair: pair[1]["id"] not in wanted)          # stable: this week's lessons come first
    pending = pending[:MAX_LESSONS_ASKED]
    note = None
    if pending:
        catalog = unit_catalog(class_id, suggestions=True)
        if not catalog["standards"]:
            return {**public(class_id, teacher_id), "note": catalog.get("note") or NO_MATCH_NOTE}

        def may_send(lesson: dict) -> bool:
            return lesson.get("source") != "google_drive" or bool(roster.students)

        asked = [(unit, lesson) for unit, lesson in pending if may_send(lesson)]
        numbers = {lesson["id"]: index for index, (_, lesson) in enumerate(asked)}
        picks = None
        if asked:
            shown = [{**unit, "lessons": [l for l in unit.get("lessons") or [] if may_send(l)]} for unit in open_units]
            if not catalog.get("course_id"):
                with _cursor() as cur:
                    catalog = _with_parts(cur, catalog)
            picks = _ask(shown, numbers, catalog, teacher_id, roster.hide, client=client)
        answers: list[tuple[dict, dict, list[str]]] = []
        for unit, lesson in pending:
            index = numbers.get(lesson["id"])
            if picks is not None and index in picks:
                answers.append((unit, lesson, picks[index]))
            elif codes := keyword_codes(lesson.get("title") or "", catalog["standards"]):
                answers.append((unit, lesson, codes))
        if asked and picks is None:
            note = NO_MATCH_NOTE
        with _cursor() as cur:
            for unit, lesson, codes in answers:
                _keep(cur, class_id, teacher_id, unit.get("name") or "", lesson.get("title") or "", codes, "lulia")
    return {**public(class_id, teacher_id), "note": note}


def save_choice(class_id: str, teacher_id: str, lesson_id: str, codes: Optional[list[str]]) -> dict:
    """The teacher's own standards for a lesson, or None to go back to what Lulia found."""
    from src.lms_agents.tools.class_pacing import PacingProblem, _class_info, _cursor, _load
    from src.lms_agents.tools.custom_units import unit_catalog

    chosen = None
    if codes is not None:
        chosen = list(dict.fromkeys(code.strip() for code in codes if isinstance(code, str) and code.strip()))
        if len(chosen) > MAX_CODES_CHOSEN:
            raise PacingProblem(f"A lesson can have up to {MAX_CODES_CHOSEN} standards.")
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        loaded = _load(cur, class_id)
        found = next(((unit, lesson) for unit in loaded.get("units") or [] for lesson in unit.get("lessons") or []
                      if lesson["id"] == str(lesson_id) and not lesson.get("archived")), None)
    if found is None:
        raise PacingProblem("That lesson is no longer in this class's pacing map.", 404)
    unit, lesson = found
    if chosen:
        # A code the lesson already carries stays allowed: the calendar or HMH gave it.
        allowed = {s["code"] for s in unit_catalog(class_id)["standards"]} | set(lesson.get("target_standards") or [])
        if set(chosen) - allowed:
            raise PacingProblem("One of those standards isn't available for this class.")
    with _cursor() as cur:
        if chosen is None:
            cur.execute("DELETE FROM class_lesson_standards WHERE class_id = %s::uuid AND lesson_key = %s AND source = 'teacher'",
                        (class_id, lesson_key(unit.get("name"), lesson.get("title"))))
        else:
            _keep(cur, class_id, teacher_id, unit.get("name") or "", lesson.get("title") or "", chosen, "teacher")
    return public(class_id, teacher_id)


def typed_on_curriculum(cur, class_id: str, teacher_id: str, unit_name: Any, title: Any, *, emptied: bool) -> None:
    """The teacher changed a lesson's codes on Curriculum. Codes they typed are kept on the map and speak for
    themselves; taking every code out is a choice too, so a match does not put them back."""
    if emptied:
        _keep(cur, class_id, teacher_id, str(unit_name or ""), str(title or ""), [], "teacher")
    else:
        cur.execute("DELETE FROM class_lesson_standards WHERE class_id = %s::uuid AND source = 'teacher' AND lesson_key = %s",
                    (class_id, lesson_key(unit_name, title)))


def follow_rewording(cur, class_id: str, changes: list[tuple[str, str, str, str]]) -> None:
    """Keep the teacher's own standards for a lesson whose words say the same thing another way. Any other rewording is a
    lesson Lulia matches again."""
    from src.lms_agents.tools.textbook_match import same_words
    for old_unit, old_title, new_unit, new_title in changes:
        if not same_words(old_title, new_title):
            continue
        cur.execute(
            """INSERT INTO class_lesson_standards (class_id, teacher_id, lesson_key, unit_name, title, codes, source)
               SELECT class_id, teacher_id, %s, %s, %s, codes, source
                 FROM class_lesson_standards WHERE class_id = %s::uuid AND lesson_key = %s AND source = 'teacher'
               ON CONFLICT (class_id, lesson_key) DO NOTHING""",
            (lesson_key(new_unit, new_title), new_unit[:160], new_title[:160], class_id, lesson_key(old_unit, old_title)),
        )


def wordings(cur, info: dict, codes: list[str]) -> dict[str, dict]:
    """{code: {description, grade, other_grade}} for the codes of a class's lessons, the class's grade first."""
    from src.lms_agents.tools.class_pacing import _standards
    from src.lms_agents.tools.curriculum_units import grade_fits

    codes = list(dict.fromkeys(codes))
    found = _standards(cur, info, codes, target=True)
    rest = [code for code in codes if code not in found]
    found = {**found, **_standards(cur, info, rest, target=False)}
    return {
        code: {
            "description": re.sub(r"\s+", " ", row["description"] or "").strip(), "grade": row["grade_level"],
            "other_grade": not grade_fits(row["grade_level"], info["grade_level"]),
        }
        for code, row in found.items()
    }


def lesson_fields(lesson: dict) -> dict:
    return {"target_standards": list(lesson.get("target_standards") or []), "standards_from": lesson.get("standards_from"),
            "needs_standards": needs_match(lesson)}


def public(class_id: str, teacher_id: str) -> dict:
    """Every live lesson's standards and the wording of each code, for Next Week."""
    from src.lms_agents.tools.class_pacing import _class_info, _cursor, _load

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        lessons = [lesson for unit in _load(cur, class_id).get("units") or [] for lesson in unit.get("lessons") or []
                   if not lesson.get("archived")]
        return {
            "lessons": {lesson["id"]: lesson_fields(lesson) for lesson in lessons},
            "standards": wordings(cur, info, [code for lesson in lessons for code in lesson.get("target_standards") or []]),
        }
