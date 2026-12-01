"""Lulia's own sheets in place of a textbook's pieces (Phase 127).

Brian's plan said "Students complete the HMH print Problem of the Day", and the sheets were still in HMH for him to
find and print. A class may now have Lulia make its own (`hmh_use` = "lulia", beside Print, Online and Both). For a
lesson matched to an HMH lesson, code reads which pieces HMH lists (its own labels, kept by the bookmark since Phase
108) and plans a Lulia sheet for each: a warm-up for the Problem of the Day, a worksheet for the practice pages, a
reteach, a challenge and a fluency sheet for the differentiation pieces, an exit ticket.

What these sheets are made from is facts: the lesson's title, its I Can, its standards, and which kinds of piece it
has. HMH's problems, pages and wording are never read, stored or sent (decision 56), and the writer is told to write
every problem itself (`writer_block`).

Three kinds of sheet exist only for this and for a teacher who asks by message: `reteach`, `challenge` and `fluency`.
Each is planned under its own name and built as a worksheet, so it prints, scans, grades, edits and refines like one.
"""
from __future__ import annotations

from typing import Any

USE = "lulia"

# HMH's own label for a piece -> the kind of sheet that stands in its place. "Are You Ready?" belongs to a module,
# not to a lesson's day, so no sheet stands for it.
COMPONENTS = {
    "Problem of the Day": "warm_up",
    "Practice and Homework Journal": "worksheet",
    "Student Edition": "worksheet",
    "Differentiation: Reteach": "reteach",
    "Differentiation: Challenge": "challenge",
    "Differentiation: Fluency": "fluency",
    "Exit Ticket": "exit_ticket",
    "Quick Check": "exit_ticket",
}
ORDER = ("warm_up", "worksheet", "reteach", "challenge", "fluency", "exit_ticket")
EVERY_DAY = ("warm_up", "exit_ticket")       # the others are once per lesson

# The kinds that are built as a worksheet with a job of their own.
JOBS: dict[str, dict[str, str]] = {
    "reteach": {
        "label": "reteach sheet", "title": "Step by Step",
        "brief": (
            "THIS SHEET'S JOB: a second way into the TOPIC for students who did not get it the first time. Same skill, "
            "same grade, smaller steps. Supply scaffolds.worked_example: one problem solved in short numbered steps, with "
            "numbers no practice question uses. Start with questions that ask for one step of the method, then whole "
            "problems with friendly numbers. Use a drawing wherever one carries the idea. Never call the student behind, "
            "and never print the word Reteach."
        ),
    },
    "challenge": {
        "label": "challenge sheet", "title": "Challenge",
        "brief": (
            "THIS SHEET'S JOB: deeper thinking about the TOPIC for students who are ready for more. Harder reasoning on the "
            "same grade-level content, never the next grade's skill: several steps, working backwards, finding and fixing a "
            "mistake, explaining which method fits, or making a problem that has a given answer. Every question still has an "
            "answer a key can state. No worked example."
        ),
    },
    "fluency": {
        "label": "fluency sheet", "title": "Quick Practice",
        "brief": (
            "THIS SHEET'S JOB: quick practice of the facts and earlier steps the TOPIC leans on, so they come easily. Many "
            "short questions of one kind at a time, each done in well under a minute, easiest first. No word problems, no "
            "explaining and no scaffold boxes."
        ),
    },
}
JOB_DEFAULTS = {"reteach": (5, 6), "challenge": (3, 4), "fluency": (8, 12)}       # (K-2, 3rd grade and up)
JOB_BOUNDS = {"reteach": (3, 12), "challenge": (2, 8), "fluency": (6, 24)}
JOB_CHOICES = {"reteach": (3, 4, 5, 6, 8, 10, 12), "challenge": (2, 3, 4, 5, 6, 8), "fluency": (6, 8, 10, 12, 16, 20, 24)}

ORIGINAL = (
    "\nWRITE IT ALL YOURSELF: this class uses a published textbook, and this sheet stands where the textbook has one of its "
    "own. Write every problem, number, name, scene and direction new. Never copy, rebuild from memory or lightly reword a "
    "textbook's or any published program's problems, and never name a textbook, a page or a publisher's piece."
)


def kinds_for(pieces: Any, book_pages: Any = None) -> list[str]:
    """The kinds of sheet a lesson's pieces call for, in the order of a lesson. The teacher's own pieces (a plan, a guide,
    an answer key) call for none. Student book pages call for a worksheet."""
    from src.lms_agents.tools.class_textbook import piece_kind
    found = {"worksheet"} if book_pages else set()
    for piece in pieces if isinstance(pieces, list) else []:
        if not isinstance(piece, dict):
            continue
        component, group = str(piece.get("component") or ""), str(piece.get("group") or "")
        if component in COMPONENTS and piece_kind(component, group) != "teacher":
            found.add(COMPONENTS[component])
    return [kind for kind in ORDER if kind in found]


def union(lists: Any) -> list[str]:
    """Several lessons' kinds as one, in the order of a lesson."""
    found = {kind for kinds in lists for kind in kinds or []}
    return [kind for kind in ORDER if kind in found]


def of_lesson(paced: Any) -> list[str]:
    """What Lulia makes for a planned day's lesson in place of the textbook's. Empty for any other class."""
    kinds = (paced or {}).get("hmh_own") if isinstance(paced, dict) else None
    return [kind for kind in ORDER if kind in (kinds or [])]


def label(kind: str) -> str:
    from src.lms_agents.tools import week_materials
    return week_materials.LABELS.get(kind, kind.replace("_", " "))


def planner_lines(ref: Any) -> list[str]:
    """A lesson's Lulia sheets as the planner is told them."""
    used_by = {"warm_up": "every student, in the Warm-up", "worksheet": "every student, in independent practice",
               "reteach": "students who need another way in, during guided or independent practice",
               "challenge": "students who are ready for more", "fluency": "every student, a few minutes of quick practice",
               "exit_ticket": "every student, at the close"}
    return [f"{label(kind)} ({used_by[kind]})" for kind in of_lesson(ref)]


PLANNER_RULE = (
    "When a day lists lulia_sheets, the teacher has Lulia print those sheets for that lesson in place of the textbook's "
    "own: build the day around them, name each one in the phase where students use it, and plan no other paper. Once-per-"
    "lesson sheets (worksheet, reteach sheet, challenge sheet, fluency sheet) are used across all the days of their lesson. "
    "On such a day never name a textbook, its pages or a publisher's piece."
)


def split(kind: str, count: int) -> dict[str, int]:
    """How hard a job's questions are, adding up to its count."""
    count = max(0, int(count or 0))
    if kind == "challenge":
        medium = count // 3
        return {"easy": 0, "medium": medium, "hard": count - medium}
    medium = count // 3
    return {"easy": count - medium, "medium": medium, "hard": 0}


def mark(work_order: dict, kind: str, paced: Any) -> dict:
    """A work order with its job, and with the rule that nothing of the textbook's is copied."""
    if kind in JOBS:
        work_order["sheet_job"] = kind
        work_order["difficulty_distribution"] = split(kind, work_order.get("question_count") or 0)
    if kind in of_lesson(paced):
        work_order["own_of_textbook"] = True
    return work_order


def writer_block(work_order: dict) -> str:
    """What the writer is told about a sheet with a job, or one that stands in a textbook piece's place."""
    job = JOBS.get(str(work_order.get("sheet_job") or ""))
    block = ""
    if job:
        block += f"\n{job['brief']} Title: the TOPIC in a few words, then \": {job['title']}\"."
    if work_order.get("own_of_textbook"):
        block += ORIGINAL
    return block
