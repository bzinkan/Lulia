"""One loss-checked view of an instructor quiz for the four text-only LMS pilots."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.google_exports import _named_choice, quiz_reference_lines, valid_export_points
from src.lms_agents.tools.quiz_key import _positive, ambiguous_labels, misordered_choice_letters, teacher_scored
from src.lms_agents.tools.sheet_text import lettered_choices, question_lines

_MEDIA = ("visual", "visuals", "image", "images", "image_url", "picture", "pictures", "table", "diagram",
          "figure", "figures", "reference_image", "stimulus", "passage", "sources", "worksheet_artwork",
          "question_artwork", "week_figures", "instructional_image", "word_bank", "analytic_rubric")
_POINTS = "Check the key and use positive whole-number points for every question."


class QuizUnavailable(ValueError):
    """The quiz needs a different export or the teacher's attention."""


@dataclass(frozen=True)
class Choice:
    stem: str
    options: tuple[str, ...]
    correct_index: int
    points: int


@dataclass(frozen=True)
class Quiz:
    title: str
    instructions: str
    items: tuple[Choice, ...]


def release_issue(row: dict, assessment_check) -> str | None:
    """The destination summary and the download apply the same holds, without echoing private QA text."""
    if row.get("status") not in ("complete", "completed", "ready"):
        return "Wait until the quiz is ready."
    if (row.get("work_order") or {}).get("quarantined"):
        return "This quiz is waiting for a privacy review."
    if assessment_check(row):
        return "Check the flagged questions and answer key before exporting."
    return None


def _plain(text):
    # Only literal text, never HTML, rich math, embedded assets or control characters.
    return (isinstance(text, str) and text.strip() and not re.search(r"!\[[^]]*\]\(", text) and
            not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]|</?[a-zA-Z][^>]*>|\\[([]", text))


def _choice(entry, index) -> Choice:
    q = entry["question"]
    stem = q.get("question_text")
    options = q.get("options") or q.get("choices")
    if (q.get("question_type") != "multiple_choice" or not _plain(stem)
            or teacher_scored(q) or q.get("allow_multiple") or q.get("multi_select")
            or q.get("response_mode") in ("multi_select", "multiple_answers", "open_response", "short_answer")
            or (q.get("options") and q.get("choices") and q["options"] != q["choices"])
            or any(q.get(key) for key in (*_MEDIA, "criteria", "section", "evidence_refs", "acceptable_alternatives"))
            or entry.get("acceptable_alternatives") or entry.get("review_criteria")
            or not isinstance(options, list) or not 2 <= len(options) <= 10
            or not all(_plain(option) for option in options)):
        raise QuizUnavailable(f"Question {index} needs a format outside this pilot. Use Word or PDF to keep the complete quiz.")
    labels = [text.strip() for text in options]
    answer = entry["correct_answer"].strip()
    if misordered_choice_letters(labels):
        raise QuizUnavailable(f"Check the order of the answer letters for question {index} before exporting.")
    right = _named_choice(labels, answer, str.strip)
    # Older worksheets can repeat choices in the stem. Remove only an exact, ordered repetition.
    stem = question_lines(stem, labels, form=True)
    if (not stem or lettered_choices(stem) or not right or answer.upper() in ambiguous_labels(labels)
            or len({" ".join(label.split()) for label in labels}) != len(labels)):
        raise QuizUnavailable(f"Review the choices and correct answer for question {index} before exporting.")
    return Choice(stem, tuple(options), labels.index(right), int(entry["points"]))


def checked_quiz(row: dict) -> Quiz:
    content = row.get("content_json") or {}
    questions = content.get("questions") if isinstance(content, dict) else []
    if (row.get("output_template_id") != "quiz_test" or not isinstance(questions, list)
            or not 1 <= len(questions) <= 100 or not all(isinstance(q, dict) for q in questions)):
        raise QuizUnavailable("Choose a quiz with 1 to 100 single-answer multiple-choice questions.")
    if any(content.get(field) for field in (*_MEDIA, "student_intro", "scaffolds")):
        raise QuizUnavailable("This quiz includes supporting material. Use Word or PDF to keep it with the questions.")
    title = content.get("title") or row.get("title") or "Quiz"
    instructions = content.get("instructions")
    if not _plain(title) or (instructions and not _plain(instructions)):
        raise QuizUnavailable("Use plain text for the title and directions before exporting.")
    # The grading reader supplies sensible defaults for historical sheets. Do not let those
    # defaults conceal an invalid explicit number, orphaned score or conflicting point values.
    saved = row.get("answer_key")
    rubric = saved.get("answer_key") if isinstance(saved, dict) else saved
    if rubric is not None and not isinstance(rubric, list):
        raise QuizUnavailable("Review the saved answer key before exporting.")
    for index, question in enumerate(questions, 1):
        if _positive(question.get("question_number")) != index:
            raise QuizUnavailable("Review the question numbering before exporting.")
    for item in rubric or []:
        number = _positive(item.get("question_number", item.get("n"))) if isinstance(item, dict) else None
        if not number or number > len(questions):
            raise QuizUnavailable("Review the saved answer key before exporting.")
    if any("points" in item and _positive(item["points"]) is None for item in (*questions, *(rubric or []))):
        raise QuizUnavailable(_POINTS)
    entries = grading_key({**row, "questions": questions}, source=True)
    if not valid_export_points(row, entries) or any(
        "points" in q and _positive(q["points"]) != entry["points"] for q, entry in zip(questions, entries)
    ):
        raise QuizUnavailable(_POINTS)
    expected = ((row.get("work_order") or {}).get("assessment_plan") or {}).get("total_points")
    total = sum(r["points"] for r in entries)
    if ((expected is not None and _positive(expected) != total) or
            (isinstance(saved, dict) and "total_points" in saved and _positive(saved["total_points"]) != total)):
        raise QuizUnavailable("The key and assessment plan have different point totals. Check the quiz first.")
    items = tuple(_choice(entry, i) for i, entry in enumerate(entries, 1))
    return _with_references(row, Quiz(title, instructions or "", items))


def _with_references(row: dict, quiz: Quiz) -> Quiz:
    """Preserve public givens without creating extra scored items or moving the key."""
    from src.lms_agents.tools import printed_support
    from src.lms_agents.tools.assignment_docx import DocxUnavailable

    content = row["content_json"]
    directions = quiz.instructions
    if duration := printed_support.duration_label(content):
        directions = " · ".join(filter(None, (duration, directions)))
    try:
        rows, repeat = quiz_reference_lines(row.get("work_order") or {}, content)
    except DocxUnavailable as exc:
        raise QuizUnavailable(str(exc)) from exc
    if not rows:
        return replace(quiz, instructions=directions)

    if not all(_plain(line) for line in rows):
        raise QuizUnavailable("Use plain text in the quiz reference table before exporting.")
    # Use visible separators even if an importer collapses line breaks. Teams
    # requires a single line per prompt. Each pilot checks its final field sizes.
    reference = "Reference table — " + " | ".join(rows)
    directions = "\n".join(filter(None, (directions, reference)))
    items = tuple(replace(item, stem=f"{reference} — {item.stem}") if n in repeat else item
                  for n, item in enumerate(quiz.items, 1))
    return Quiz(quiz.title, directions, items)
