"""Which of the state's standards each HMH lesson teaches, and whether it is this class's grade (Phase 132).

Brian: "I would like HMH to behave more like Ohio state standards", and the work he made from it "was too advanced for
my 5th and 6th graders". Two things were behind it. Only a lesson whose HMH page the bookmark had opened carried any
standard (3 of his 70), so the rest could not be clicked. And HMH Into Science is one book for grades 6 to 8: of the five
units on his screen Ohio teaches one in 6th grade, and Lulia offered all 70 lessons as 6th grade.

Here every HMH lesson of a class gets the standards it teaches:

- HMH's own, when the bookmark read them. Else Lulia's match: the lesson's title in its unit against the state's clean
  list for every grade the book covers, in one call a book half (about 60 lessons), kept, and asked once. "None of these"
  is an answer (engineering practices are no Ohio standard).
- A lesson is matched by what it teaches, never pulled to the class's grade. "The Water Cycle" is Ohio's grade 7, and
  the HMH tab then says so, instead of a 6th grade sheet being written on it.
- The teacher's own pick is never replaced.

What is sent is HMH's unit names and lesson titles and the state's wording: no lesson text (decision 56) and no student.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import logging
import os
import re
from typing import Any, Iterable, Optional

from src.lms_agents.tools.class_fit import class_grades, source_grades
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.curriculum_units import grade_fits, load_state_units
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.standards_match import code_key

log = logging.getLogger(__name__)

MAX_CODES = 3               # a lesson takes one to three standards
MAX_CHOSEN = 10             # a teacher may choose more
MAX_ASKED = 60              # lessons in one call
MAX_CALLS = 4               # a class's whole book, once
MAX_TEXT = 420
HMH, LULIA, TEACHER = "hmh", "lulia", "teacher"
OWN, OTHER, NONE, OPEN = "own", "other", "none", "open"
COULD_NOT = "Lulia couldn't match your HMH lessons to standards just now. Try again in a minute."
NO_LIST = "Lulia doesn't have your state's standards for this class, so HMH's lessons are listed as they are."


# ---------------------------------------------------------------------------
# What is kept
# ---------------------------------------------------------------------------
def kept_key(candidate: dict) -> str:
    """The key a lesson's standards are kept under: HMH's own lesson id, else its number in the student book."""
    return (candidate.get("row") or {}).get("lesson_ref") or candidate["key"]


def kept_for(cur, class_id: str) -> dict[str, dict]:
    """{key: {codes: [{code, grade}], source}} for the class. Empty when the table is not there yet."""
    cur.execute("SELECT to_regclass('public.class_textbook_standards') IS NOT NULL AS present")
    if not cur.fetchone()["present"]:
        return {}
    cur.execute("SELECT lesson_key, codes, source FROM class_textbook_standards WHERE class_id = %s::uuid", (class_id,))
    out = {}
    for row in cur.fetchall():
        codes = [{"code": str(c["code"]), "grade": c.get("grade")} for c in row["codes"] or []
                 if isinstance(c, dict) and c.get("code")]
        out[row["lesson_key"]] = {"codes": codes, "source": row["source"]}
    return out


def _keep(cur, class_id: str, teacher_id: str, key: str, codes: list[dict], source: str) -> None:
    from psycopg2.extras import Json
    cur.execute(
        """INSERT INTO class_textbook_standards (class_id, teacher_id, lesson_key, codes, source)
           VALUES (%s::uuid, %s::uuid, %s, %s, %s)
           ON CONFLICT (class_id, lesson_key) DO UPDATE SET codes = EXCLUDED.codes, source = EXCLUDED.source, updated_at = NOW()
           WHERE class_textbook_standards.source <> 'teacher' OR EXCLUDED.source = 'teacher'""",
        (class_id, teacher_id, key[:200], Json(codes), source),
    )


def of_lesson(candidate: dict, kept: dict[str, dict]) -> tuple[list[dict], Optional[str]]:
    """A lesson's standards as [{code, grade}] and who said so: the teacher, HMH, or Lulia's match. ([], source) is "none of
    them", and ([], None) is "not asked yet". HMH's own codes carry no grade here; `graded` fills it in."""
    row = candidate.get("row") or {}
    link = kept.get(kept_key(candidate)) or (kept.get(candidate["key"]) if candidate.get("row") else None)
    if link and link["source"] == TEACHER:
        return list(link["codes"]), TEACHER
    for field in ("target_standards", "review_standards"):      # review: HMH aligns it to other grades only
        if row.get(field):
            return [{"code": code, "grade": None} for code in row[field]], HMH
    if link:
        return list(link["codes"]), LULIA
    return [], None


# ---------------------------------------------------------------------------
# The state's list for every grade the book covers
# ---------------------------------------------------------------------------
def grades_of(grade: Any, programs: Iterable[Any]) -> list[str]:
    """The grades to read: the class's, the one on each side, and every grade a book's own name says it is for."""
    own = class_grades(grade)
    grades = set(own)
    for number in own:
        grades |= {number - 1, number + 1}
    for name in programs:
        grades |= source_grades(name)
    return ["K" if g == 0 else str(g) for g in sorted(g for g in grades if 0 <= g <= 12)]


def catalog(state: Optional[str], subject: Optional[str], grade: Any, programs: Iterable[Any] = ()) -> list[dict]:
    """[{code, description, grade, domain, own}] across those grades, the class's own first. Empty when Lulia does not have
    the state's list. A code is listed once, at the lowest grade that has it, the class's own before any other."""
    if not (state and subject and grade not in (None, "")):
        return []
    wanted = grades_of(grade, programs)
    own = {"K" if g == 0 else str(g) for g in class_grades(grade)}
    out: dict[str, dict] = {}
    for at in sorted(wanted, key=lambda g: g not in own):       # stable: grades stay in order within each half
        loaded = load_state_units(state, at, subject)
        if loaded.get("is_fallback"):
            continue
        for unit in loaded["units"]:
            for standard in unit["standards"]:
                label = str(standard.get("grade_level") or at)
                out.setdefault(standard["code"], {
                    "code": standard["code"], "description": re.sub(r"\s+", " ", standard["description"] or "").strip(), "grade": label,
                    "domain": standard.get("topic") or standard.get("strand") or "", "own": at in own or grade_fits(label, str(grade))})
    return list(out.values())


def by_code(listed: list[dict]) -> dict[str, dict]:
    return {code_key(s["code"]): s for s in listed}


def graded(codes: list[dict], listed: dict[str, dict], class_grade: Any, target: Iterable[str] = ()) -> list[dict]:
    """[{code, description, grade, own}]: each code with its wording and grade. ``target`` are HMH's codes of the class's own
    grade, which stay its own when the list does not hold them."""
    target_keys = {code_key(code) for code in target}
    out = []
    for item in codes:
        found = listed.get(code_key(item["code"])) or {}
        grade = found.get("grade") or item.get("grade")
        own = found.get("own")
        if own is None:
            own = code_key(item["code"]) in target_keys or (grade is not None and grade_fits(str(grade), str(class_grade)))
        out.append({"code": item["code"], "description": found.get("description"), "grade": grade, "own": bool(own)})
    return out


def place(standards: list[dict], source: Optional[str]) -> str:
    """Where a lesson belongs for the class: its own grade, other grades, no standard at all, or not matched yet."""
    if source is None:
        return OPEN
    if not standards:
        return NONE
    return OWN if any(s["own"] for s in standards) else OTHER


# ---------------------------------------------------------------------------
# The match
# ---------------------------------------------------------------------------
def _prompt(lessons: list[tuple[int, dict]], listed: list[dict], grade: str, subject: str) -> str:
    lines, heading = [], None
    for number, candidate in lessons:
        program = (candidate.get("row") or {}).get("program_name") or (candidate.get("page") or {}).get("book_title") or ""
        unit = " · ".join(x for x in (program, (candidate.get("row") or {}).get("group_name") or "",
                                      ": ".join(x for x in (candidate["unit_label"], candidate["unit_name"]) if x)) if x)
        if unit != heading:
            lines.append(f"UNIT {unit}")
            heading = unit
        said = (candidate.get("row") or {}).get("i_can") or ""
        lines.append(f"  {number}. {candidate['title']}{f' ({said[:160]})' if said else ''}")
    listing = "\n".join(f"[grade {s['grade']}] {s['code']}: {s['description'][:MAX_TEXT]}" for s in listed)
    return f"""A grade {grade} {subject} teacher uses a published textbook. These are its lessons, unit by unit. Some books cover several
grades in one. For each numbered lesson, choose the state's standards it teaches, from this list only.

LESSONS:
{chr(10).join(lines)}

STANDARDS:
{listing}

RULES:
- Go by what the lesson teaches, never by the class's grade. A lesson on something the state teaches in another grade takes that
  grade's standard, even though the class is grade {grade}. Do not stretch a grade {grade} standard to cover it.
- When two grades' standards both name the lesson's own content, choose the one whose wording is closest to it.
- Read a lesson with its unit: "Lesson 2: Types of Waves" in a unit on information transfer is about waves that carry information.
- 1 standard is usual, 2 when the lesson plainly teaches both, never more than {MAX_CODES}.
- A lesson none of these standards teaches (engineering design, science practices, a unit project, a review) gets an empty list.
  Fewer is better than a loose fit; sharing a word is not enough.

Return a JSON object: {{"lessons": [{{"index": 0, "codes": ["CODE"]}}]}} with one entry for every numbered lesson.
Respond with ONLY the JSON object."""


def _ask(lessons: list[dict], listed: list[dict], grade: str, subject: str, teacher_id: str, client=None) -> Optional[dict[int, list[str]]]:
    """One call. The codes per lesson, by its place in ``lessons``, or None when the model could not answer."""
    from src.lms_agents.tools.curriculum_generator import _extract_json

    numbered = list(enumerate(lessons))
    try:
        model = client or get_client(provider="openai", api_key=llm_api_key("openai"))
        model_id = os.getenv("OPENAI_LESSON_STANDARDS_MODEL") or model_for("routine")
        with usage_context(agent="textbook_standards", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=4096,
                system="You match a textbook's lessons to a state's standards. You only use codes from the list.",
                messages=[{"role": "user", "content": _prompt(numbered, listed, grade, subject)}],
            )
        reply = _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001 - the list still shows, and the teacher can ask again
        log.warning("[TextbookStandards] match failed (%s)", type(exc).__name__)
        return None
    if not isinstance(reply, dict) or not isinstance(reply.get("lessons"), list):
        return None
    known = {code_key(s["code"]): s["code"] for s in listed}
    picks: dict[int, list[str]] = {}
    for item in reply["lessons"]:
        if not (isinstance(item, dict) and isinstance(item.get("index"), int) and isinstance(item.get("codes"), list)):
            continue
        codes = [known[key] for key in (code_key(str(code)) for code in item["codes"]) if key in known]
        if item["codes"] and not codes:
            continue                # only codes that do not exist: not an answer
        if 0 <= item["index"] < len(lessons):
            picks[item["index"]] = list(dict.fromkeys(codes))[:MAX_CODES]
    return picks


def open_lessons(found: list[dict], kept: dict[str, dict]) -> list[dict]:
    """The lessons nobody has said the standards of."""
    return [c for c in found if of_lesson(c, kept)[1] is None]


def _programs(found: list[dict]) -> list[str]:
    return list(dict.fromkeys(name for c in found for name in (
        (c.get("row") or {}).get("program_name"), (c.get("page") or {}).get("book_title")) if name))


def match(class_id: str, teacher_id: str, client=None) -> dict:
    """Match every HMH lesson of a class that has no standards yet, and keep the answers. {matched, left, note}."""
    from src.lms_agents.tools import textbook_match
    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    from src.lms_agents.tools.class_textbook import textbook_for

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        rows, pages, _ = textbook_for(cur, class_id)
        found = textbook_match.candidates(rows, pages)
        waiting = open_lessons(found, kept_for(cur, class_id))
    if not waiting:
        return {"matched": 0, "left": 0, "note": None}
    listed = catalog(info["state_code"], info["subject"], info["grade_level"], _programs(found))
    if not listed:
        return {"matched": 0, "left": len(waiting), "note": NO_LIST}
    if client is None and not llm_api_key("openai"):
        return {"matched": 0, "left": len(waiting), "note": COULD_NOT}
    names = {s["code"]: s["grade"] for s in listed}
    done, failed = 0, False
    for start in range(0, min(len(waiting), MAX_ASKED * MAX_CALLS), MAX_ASKED):
        chunk = waiting[start:start + MAX_ASKED]
        picks = _ask(chunk, listed, str(info["grade_level"]), str(info["subject"]), teacher_id, client=client)
        if picks is None:
            failed = True
            break
        with _cursor() as cur:
            for index, codes in picks.items():
                _keep(cur, class_id, teacher_id, kept_key(chunk[index]), [{"code": c, "grade": names[c]} for c in codes], LULIA)
                done += 1
    left = len(waiting) - done
    return {"matched": done, "left": left, "note": COULD_NOT if failed or (left and not done) else None}


# ---------------------------------------------------------------------------
# The teacher's own answer
# ---------------------------------------------------------------------------
def options(class_id: str, teacher_id: str) -> dict:
    """The standards a teacher may choose for a lesson."""
    from src.lms_agents.tools import textbook_match
    from src.lms_agents.tools.class_pacing import _class_info, _cursor
    from src.lms_agents.tools.class_textbook import textbook_for

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        rows, pages, _ = textbook_for(cur, class_id)
    listed = catalog(info["state_code"], info["subject"], info["grade_level"], _programs(textbook_match.candidates(rows, pages)))
    return {"standards": listed, "class_grade": str(info["grade_level"] or ""), "state_code": info["state_code"]}


def save_choice(class_id: str, teacher_id: str, key: str, codes: Optional[list[str]]) -> dict:
    """The teacher's standards for one HMH lesson: some, none of them ([]), or None to go back to HMH's or Lulia's."""
    from src.lms_agents.tools import textbook_match
    from src.lms_agents.tools.class_pacing import PacingProblem, _class_info, _cursor
    from src.lms_agents.tools.class_textbook import textbook_for

    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        rows, pages, _ = textbook_for(cur, class_id)
        found = textbook_match.candidates(rows, pages)
        candidate = textbook_match.find(key, {c["key"]: c for c in found})
        if candidate is None:
            raise PacingProblem("That HMH lesson is no longer in this class's list. Reload this page.", 404)
        kept = kept_for(cur, class_id)
    if codes is None:
        with _cursor() as cur:
            cur.execute("DELETE FROM class_textbook_standards WHERE class_id = %s::uuid AND lesson_key = ANY(%s) AND source = 'teacher'",
                        (class_id, list({kept_key(candidate), candidate["key"]})))
        return {"key": candidate["key"]}
    chosen = list(dict.fromkeys(str(code).strip() for code in codes if str(code).strip()))
    if len(chosen) > MAX_CHOSEN:
        raise PacingProblem(f"A lesson can have up to {MAX_CHOSEN} standards.")
    listed = by_code(catalog(info["state_code"], info["subject"], info["grade_level"], _programs(found)))
    already = {code_key(c["code"]): c for c in of_lesson(candidate, kept)[0]}      # HMH's own code may not be in the list
    picked = []
    for code in chosen:
        key_of = code_key(code)
        if key_of in listed:
            picked.append({"code": listed[key_of]["code"], "grade": listed[key_of]["grade"]})
        elif key_of in already:
            picked.append(already[key_of])
        else:
            raise PacingProblem("One of those standards isn't available for this class.")
    with _cursor() as cur:
        _keep(cur, class_id, teacher_id, kept_key(candidate), picked, TEACHER)
    return {"key": candidate["key"]}


def lesson_codes(candidate: dict, kept: dict[str, dict], listed: list[dict], class_grade: Any) -> tuple[list[dict], Optional[str], str]:
    """(a lesson's graded standards, who said so, where it belongs)."""
    codes, source = of_lesson(candidate, kept)
    standards = graded(codes, by_code(listed), class_grade, (candidate.get("row") or {}).get("target_standards") or [])
    return standards, source, place(standards, source)
