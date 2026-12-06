"""The line between this grade and the next, from the state's own standards (Phase 132). No model call.

HMH's Into Science is one book for grades 6 to 8, so a 6th grade class was given lessons Ohio teaches in 7th and 8th
grade. Nothing told the writer or the checker where 6th grade ends: the middle school science pack is one list for
three grades, and the checker's above_grade named only the reading and the mathematics.

- Science and social studies, grades 3 to 8, where Lulia has the state's own list: what this grade teaches and what the
  next two grades teach, read by the brief, the writer and the checker. Math and language arts are already split by
  grade in their packs, and a high school list is courses, not grades.
- Any subject: a Topic whose standard is a later grade's is said to be, so it is introduced at this grade's level and
  not taught as that grade would.

The Topic is still the boundary (decision 29). What the Topic itself names is never fenced off.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Iterable, Optional

from src.lms_agents.tools.grade_levels import grade_to_int

log = logging.getLogger(__name__)

SUBJECTS = ("Science", "Social Studies")
FIRST, LAST = 3, 8
LATER_GRADES = 2
MOST_ITEMS, MOST_CHARS = 18, 130


def _short(text: Any) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    if len(text) > MOST_CHARS:
        text = text[:MOST_CHARS].rsplit(" ", 1)[0]
    return text.rstrip(" .,;:")


def _is_later(label: Any, grade: int) -> bool:
    """True for a standard whose grade starts after the class's ("7" or "7-8" for a grade 6 class)."""
    found = grade_to_int(label) if label not in (None, "") else None
    return found is not None and found > grade


def build(*, grade: Any, subject: Any, state: Optional[str], standards: Iterable[dict], load=None) -> Optional[dict]:
    """{grade, own, later, borrowed} for a request, or None when there is nothing to say. ``standards`` are the request's
    own, each with its code and grade_level; ``load`` reads a state's units for a grade (`load_state_units`)."""
    from src.lms_agents.tools.standards_match import standards_subject

    number = grade_to_int(grade) if grade not in (None, "") else None
    if number is None or re.search(r"\d\s*[-–]\s*\d", str(grade)):
        return None                         # a class of several grades has no one line
    rows = [s for s in standards or [] if isinstance(s, dict)]
    borrowed = [{"code": str(s.get("code")), "grade": str(s.get("grade_level"))} for s in rows
                if s.get("code") and _is_later(s.get("grade_level"), number)]
    out: dict[str, Any] = {"grade": str(number) if number else "K", "own": [], "later": [], "borrowed": borrowed}
    if state and FIRST <= number <= LAST and standards_subject(str(subject or "")) in SUBJECTS:
        if load is None:
            from src.lms_agents.tools.curriculum_units import load_state_units as load
        asked = {str(s.get("code")) for s in rows}
        for at in range(number, min(LAST, number + LATER_GRADES) + 1):
            loaded = load(state, str(at), str(subject))
            if loaded.get("is_fallback"):
                break                       # Common Core in the state's place says nothing about the state's grades
            items = []
            for standard in loaded.get("standards") or []:
                later = _is_later(standard.get("grade_level"), number)
                if at > number and (not later or standard["code"] in asked):
                    continue                # a band that includes this grade, or the Topic's own standard
                text = _short(standard.get("description"))
                if text and text not in items:
                    items.append(text)
            if at == number:
                out["own"] = items[:MOST_ITEMS]
                if not items:
                    break
            elif items:
                out["later"].append({"grade": str(at), "items": items[:MOST_ITEMS]})
    return out if out["borrowed"] or out["later"] else None


def safe_build(**kwargs) -> Optional[dict]:
    """The same, and nothing rather than a failure: a sheet is still made."""
    try:
        return build(**kwargs)
    except Exception as exc:  # noqa: BLE001
        log.warning("[grade_line] not read (%s)", type(exc).__name__)
        return None


def of_work_order(work_order: dict, meanings: Optional[dict] = None) -> Optional[dict]:
    """The line for a material that has no curriculum step of its own (slides, a guide)."""
    if rows := work_order.get("catalog_standards"):
        grade = rows[0]["grade_level"] if work_order.get("standards_origin") == "catalog" else work_order.get("grade_level")
        return safe_build(grade=grade, subject=work_order.get("subject"), state=rows[0]["state_code"], standards=rows)
    codes = [str(c) for c in work_order.get("standards_ids") or []]
    grade, subject, teacher = work_order.get("grade_level"), work_order.get("subject"), work_order.get("teacher_id")
    try:
        from src.lms_agents.tools.curriculum_units import standard_details
        from src.lms_agents.tools.google_integration_sync import transaction

        with transaction() as cur:
            cur.execute("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", (teacher,))
            state = (cur.fetchone() or {}).get("state_code")
        found = standard_details(codes, state, grade, subject, teacher) if codes else {}
    except Exception as exc:  # noqa: BLE001
        log.warning("[grade_line] not read (%s)", type(exc).__name__)
        return None
    rows = [{"code": code, "grade_level": value.get("grade_level")} for code, value in found.items()]
    return safe_build(grade=grade, subject=subject, state=state, standards=rows)


def _lists(line: dict) -> str:
    parts = [f"- Grade {line['grade']} (this class) teaches: {'; '.join(line['own'])}"] if line.get("own") else []
    parts += [f"- Only in grade {later['grade']}: {'; '.join(later['items'])}" for later in line.get("later") or []]
    return "\n".join(parts)


def writer_block(line: Optional[dict]) -> str:
    """For the brief and for whoever writes the material."""
    if not line:
        return ""
    text = ""
    if line.get("later"):
        text += ("\nTHE GRADE LINE, from the state's own standards:\n" + _lists(line)
                 + "\nNothing on the page (a question, its answer, a passage, a help box, a word to know) may need what only a later "
                   "grade teaches, unless the TOPIC itself names it. Where the TOPIC touches a later grade's idea, keep to the part "
                   f"grade {line['grade']} teaches.")
    if line.get("borrowed"):
        said = ", ".join(f"{b['code']} (grade {b['grade']})" for b in line["borrowed"])
        text += (f"\nTHE TOPIC IS A LATER GRADE'S: {said}, and this class is grade {line['grade']}. The teacher chose it. Introduce "
                 f"it: its first ideas only, with grade {line['grade']} words, numbers and reading, building on what grade "
                 f"{line['grade']} already knows. Do not teach it to the depth the later grade does.")
    return text


def judge_block(line: Optional[dict]) -> str:
    """For the checker: what counts as above_grade here."""
    if not line:
        return ""
    text = ""
    if line.get("later"):
        text += ("\nTHE GRADE LINE, from the state's own standards:\n" + _lists(line)
                 + "\nA question that cannot be answered without something only a later grade teaches, and that the Topic does not "
                   f"name, is above_grade and blocking. What grade {line['grade']} teaches, and what the Topic names, is never "
                   "above_grade for its content.\n")
    if line.get("borrowed"):
        said = ", ".join(f"{b['code']} (grade {b['grade']})" for b in line["borrowed"])
        text += (f"\nThe Topic is a later grade's ({said}), chosen by the teacher for grade {line['grade']}: being on it is not a "
                 f"defect. A question that needs the later grade's depth, words or numbers is above_grade.\n")
    return text
