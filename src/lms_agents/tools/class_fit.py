"""Does what a teacher's own site showed belong in this class? (Phase 114)

The 🟧 Lulia bookmark brings in HMH's lessons and student book pages and IXL's skills. Brian: 5th grade math must never
land in 5th grade science. The browser decides where a page goes, but the server has the last word: code reads the
subject and the grade from the program's own name (or IXL's own menu) and from the class, and refuses what does not fit
with a message a teacher can act on. Nothing is saved when it refuses.

A different subject is never allowed, whatever was chosen. A different grade, a program that names no grade ("Into
Math: Accelerated 7") and a class that is neither subject (Morning Work) need the teacher's own choice (`chosen`).
`dashboard/src/lib/classFit.mjs` says the same before anything is sent; tests/fixtures/class_fit_cases.json keeps the
two in step.
"""
from __future__ import annotations

import re
from typing import Any, NamedTuple

KINDS = {"math": "math", "science": "science", "ela": "language arts", "social": "social studies"}
_KIND = (
    ("math", re.compile(r"\b(?:math\w*|pre-?algebra|algebra|geometry|calculus)\b", re.I)),
    ("science", re.compile(r"\b(?:sciences?|biology|chemistry|physics)\b", re.I)),
    ("social", re.compile(r"\b(?:social|history|civics|geography|government)\b", re.I)),
    ("ela", re.compile(r"\b(?:english|language arts|ela|reading|writing|literacy|literature)\b", re.I)),
)
_RANGE = re.compile(r"\b(K|\d{1,2})(?:st|nd|rd|th)?\s*[-–]\s*(\d{1,2})(?:st|nd|rd|th)?\b", re.I)
_ONE = re.compile(r"\b(K|kindergarten|\d{1,2})(?:st|nd|rd|th)?\b", re.I)


class Misfit(NamedTuple):
    reason: str        # subject, other, grade or level
    message: str


class MisfitProblem(ValueError):
    """What was read does not belong in this class. Its text is for the teacher."""


def subject_kind(text: Any) -> str | None:
    """math, science, ela or social: the first one a name says. "Social sciences" is social studies."""
    value = str(text or "")
    if re.search(r"\bsocial (?:science|studies)", value, re.I):
        return "social"
    return next((kind for kind, pattern in _KIND if pattern.search(value)), None)


def _number(text: str) -> int:
    return 0 if text[:1].lower() == "k" else int(text)


def class_grades(value: Any) -> set[int]:
    """The grades a class is for: {5} from "5" or "5th", {6, 7, 8} from "6-8", {0} from "K"."""
    text = str(value or "")
    span = _RANGE.search(text)
    if span:
        return set(range(_number(span.group(1)), int(span.group(2)) + 1))
    one = _ONE.search(text)
    return {_number(one.group(1))} if one else set()


def source_grades(name: Any) -> set[int]:
    """The grades a program's name says it is for: {6} from "Into Math: Grade 6", {6, 7, 8} from "Grades 6-8". Empty when it
    names none, as "Into Math: Accelerated 7" and "Into Algebra 1" do: a level is not a grade."""
    found = re.search(r"\bGrades?\s*(K\b|\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?", str(name or ""), re.I)
    if not found:
        return set()
    first = _number(found.group(1))
    return set(range(first, int(found.group(2)) + 1)) if found.group(2) else {first}


def _a(kind: str) -> str:
    return f"a {KINDS[kind]} class"


def _grade(grades: set[int]) -> str:
    said = ["K" if g == 0 else str(g) for g in sorted(grades)]
    return f"grade {said[0]}" if len(said) == 1 else f"grades {said[0]} to {said[-1]}"


def class_kind(cls: dict) -> str | None:
    """The class's subject, by its name when the subject says nothing ("Other", "5th Grade Science")."""
    return subject_kind(cls.get("subject")) or subject_kind(cls.get("name"))


def misfit(source: str, cls: dict, *, chosen: bool = False) -> Misfit | None:
    """Why a program or a book does not belong in a class, or None when it does. `cls` has name, subject, grade_level."""
    name = cls.get("name") or "this class"
    kind, theirs = subject_kind(source), class_kind(cls)
    if kind and theirs and kind != theirs:
        return Misfit("subject", f"Nothing was saved. That is {source}, which is {KINDS[kind]}, and {name} is {_a(theirs)}.")
    if chosen:
        return None
    if kind and not theirs:
        return Misfit("other", f"Nothing was saved. That is {source}, and {name} is not {_a(kind)}.")
    grades, class_is = source_grades(source), class_grades(cls.get("grade_level"))
    if grades and class_is and not grades & class_is:
        return Misfit("grade", f"Nothing was saved. That is {source}, and {name} is {_grade(class_is)}.")
    if not kind or not grades:
        return Misfit("level", f"Nothing was saved. The name {source} does not say it is for {name}.")
    return None


def skills_misfit(subject: str | None, grade: str | None, cls: dict, *, chosen: bool = False) -> Misfit | None:
    """The same for IXL skills, whose subject and grade come from IXL's own menus. None when IXL said neither."""
    name = cls.get("name") or "this class"
    kind, theirs = subject_kind(subject), class_kind(cls)
    if kind and theirs and kind != theirs:
        return Misfit("subject", f"Nothing was added. These are {KINDS[kind]} skills in IXL, and {name} is {_a(theirs)}.")
    if chosen:
        return None
    if kind and not theirs:
        return Misfit("other", f"Nothing was added. These are {KINDS[kind]} skills in IXL, and {name} is not {_a(kind)}.")
    grades, class_is = class_grades(grade), class_grades(cls.get("grade_level"))
    if grades and class_is and not grades & class_is:
        return Misfit("grade", f"Nothing was added. These are {_grade(grades)} skills in IXL, and {name} is {_grade(class_is)}.")
    return None


def subject_conflict(source: Any, cls: dict) -> bool:
    """A stored row whose program is plainly another subject's: never shown or used (`class_textbook.rows_for`)."""
    kind, theirs = subject_kind(source), class_kind(cls)
    return bool(kind and theirs and kind != theirs)
