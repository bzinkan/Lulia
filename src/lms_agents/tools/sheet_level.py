"""How hard a class's work is: easier, on grade or a challenge (Phase 132).

Brian, after making sheets from HMH lessons: "the work was too advanced for my 5th and 6th graders." Every sheet was
written 3 easy, 4 medium and 3 hard, and the only way to change that was a message after it was made. A class now keeps
a level (`template_prefs.level`), chosen in the Make window, on Create or in Next Week's Pack setup.

A level says how hard the work is, never what it is about: the Topic is still the boundary, and no level brings in a
later grade's content or drops to an earlier one's. On grade is the split every sheet had before, so a class that never
chose is made as it always was. A sheet with a job of its own (challenge, fluency) keeps that job's split.
"""
from __future__ import annotations

from typing import Any, Optional

EASIER, ON_GRADE, CHALLENGE = "easier", "on_grade", "challenge"
DEFAULT = ON_GRADE
LEVELS: dict[str, dict[str, Any]] = {
    EASIER: {"label": "Easier", "hint": "Same standard, smaller steps and simpler reading", "split": (6, 4, 0)},
    ON_GRADE: {"label": "On grade", "hint": "What most of the class can do", "split": (3, 4, 3)},
    CHALLENGE: {"label": "Challenge", "hint": "Same standard, harder thinking", "split": (1, 4, 5)},
}

_WRITER = {
    EASIER: (
        "THIS CLASS'S LEVEL: EASIER. Write for students who find this grade's work hard. It is the same grade and the same "
        "TOPIC, made easier to reach: one step to a question, friendly numbers, short plain sentences with everyday words, "
        "each new word explained where it is first used, choices or a word bank where students would otherwise write from "
        "memory, and the first questions ones nearly everyone gets. Supply scaffolds.worked_example when the TOPIC has a "
        "method or a worked case. No question needs two ideas at once. Never print the word Easier."
    ),
    CHALLENGE: (
        "THIS CLASS'S LEVEL: CHALLENGE. Write for students who are ready for more on this same TOPIC and grade: several "
        "steps, explaining why, comparing methods, finding and fixing a mistake. Harder thinking about this grade's content, "
        "never the next grade's content. Every question still has an answer a key can state. Never print the word Challenge."
    ),
}
_TEACH = {
    EASIER: ("THIS CLASS'S LEVEL: EASIER. The same grade and the same TOPIC, in smaller steps: one idea at a time, plain everyday "
             "words, each new word explained where it is first used, a worked case before students try one, and friendly numbers."),
    CHALLENGE: ("THIS CLASS'S LEVEL: CHALLENGE. The same grade and the same TOPIC, with deeper thinking about it: explaining why, "
                "comparing, finding a mistake. Never the next grade's content."),
}
_PLANNER = {
    EASIER: ("THE CLASS'S LEVEL is easier: keep this grade's standards, teach in smaller steps, model more before students work "
             "alone, and use plain words and friendly numbers."),
    CHALLENGE: ("THE CLASS'S LEVEL is challenge: keep this grade's standards, and plan for deeper reasoning on them (explaining, "
                "comparing, finding mistakes), never the next grade's content."),
}
# In place of the planner's own rule that every procedure asks for analysis and evaluation.
PLANNER_RIGOR = {
    EASIER: ("""- STEPS THAT FIT: this grade's standards, reached in small steps. Students first name, find and describe with the
  teacher, then do one thing at a time in pairs, then explain why in a sentence. Analysis is the last step of a
  lesson, with a sentence starter, never the first. Stay with the standard's own wording."""),
}
_JUDGE = {
    EASIER: ("LEVEL: the teacher asked for easier work for this class. Friendly numbers, short steps and plain words are what "
             "was asked for, never a defect. A question that needs several steps or hard vocabulary is worth a note."),
    CHALLENGE: ("LEVEL: the teacher asked for challenging work on this grade's content. Several steps and explaining are what was "
                "asked for, never above_grade; content from a later grade still is."),
}


def clean(value: Any) -> Optional[str]:
    """One of the levels, or None."""
    return value if isinstance(value, str) and value in LEVELS else None


def of_prefs(prefs: Any) -> str:
    """A class's level, from its stored preferences."""
    return clean(prefs.get("level") if isinstance(prefs, dict) else None) or DEFAULT


def choices() -> list[dict[str, str]]:
    return [{"id": key, "label": value["label"], "hint": value["hint"]} for key, value in LEVELS.items()]


def split(level: Optional[str], count: Any) -> dict[str, int]:
    """How many easy, medium and hard questions a sheet of ``count`` has at a level. Adds up to ``count``."""
    count = max(0, int(count or 0))
    easy, medium, hard = LEVELS[clean(level) or DEFAULT]["split"]
    n_hard = round(count * hard / 10)
    n_easy = min(count - n_hard, max(round(count * easy / 10), 1 if count and easy else 0))
    return {"easy": n_easy, "medium": count - n_hard - n_easy, "hard": n_hard}


def apply(work_order: dict, level: Any) -> dict:
    """Put a class's level on a work order. A sheet with a job of its own keeps its own split and is not marked."""
    level = clean(level)
    if not level or work_order.get("sheet_job"):
        return work_order
    work_order["level"] = level
    if level != ON_GRADE:
        work_order["difficulty_distribution"] = split(level, work_order.get("question_count"))
    return work_order


def writer_block(work_order: Optional[dict]) -> str:
    """What whoever writes a sheet is told about the level. Nothing for a class that is on grade."""
    order = work_order or {}
    level = str(order.get("level") or "")
    # Practice scaffolds can change a test from recall to recognition, or show
    # the very method being scored. Keep the teacher's chosen assessment format.
    if level == EASIER and order.get("output_template_id") == "quiz_test" and order.get("assessment_plan"):
        return (
            "\nTHIS CLASS'S LEVEL: EASIER. Keep the same grade, assessed skill and response formats. "
            "Use short directions, familiar contexts and manageable numbers. Separate incidental steps. "
            "Keep the reasoning students need to demonstrate. Only use authorized supports and keep them "
            "free of answers and methods students must supply independently. Never print the word Easier."
        )
    text = _WRITER.get(level)
    return f"\n{text}" if text else ""


def teach_block(work_order: Optional[dict]) -> str:
    """The same for slides to teach from and a teacher guide, which have no help boxes."""
    text = _TEACH.get(str((work_order or {}).get("level") or ""))
    return f"\n{text}" if text else ""


def planner_line(level: Any) -> str:
    return _PLANNER.get(clean(level) or "", "")


def judge_line(work_order: Optional[dict]) -> str:
    text = _JUDGE.get(str((work_order or {}).get("level") or ""))
    return f"\n{text}\n" if text else ""
