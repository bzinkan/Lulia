"""A clean Word import copy and a private scoring checklist for Forms and Teams for Education."""
from __future__ import annotations

from io import BytesIO
import os
import re
from zipfile import ZIP_DEFLATED, ZipFile

from src.lms_agents.tools.quiz_transfer import QuizUnavailable, checked_quiz

IMPORT_FILE = "Import into Forms.docx"
KEY_FILE = "Private - scoring checklist.txt"
_LABEL = re.compile(r"^\(?([A-Ja-j])[.)]\s+")


def enabled(teacher_id):
    return bool(teacher_id) and str(teacher_id) in {
        value.strip() for value in os.getenv("LULIA_TEAMS_PILOT_TEACHERS", "").split(",")
    }


def _label(option, index):
    expected = chr(65 + index)
    text = option.strip()
    if label := _LABEL.match(text):
        if label[1].upper() != expected:
            raise QuizUnavailable("Check the order of the answer letters before importing into Microsoft Forms.")
        return text
    return f"{expected}. {text}"


def _plan(row):
    quiz = checked_quiz(row)
    # Keep each question or option on its own line in a plain vertical Word document.
    if (len(quiz.title) > 90 or len(quiz.instructions) > 500
            or any(char in quiz.title for char in "\t\r\n")):
        raise QuizUnavailable("Shorten the title or directions for the Microsoft Forms import copy.")
    for item in quiz.items:
        if (len(item.stem) > 1000 or any(len(option) > 300 for option in item.options)
                or any(re.search(r"[\t\r\n]|[∫∑∏∇√∂∞]", s) for s in (item.stem, *item.options))):
            raise QuizUnavailable("Use short, single-line questions and choices without complex equations for Forms.")
        for i, option in enumerate(item.options):
            _label(option, i)
    return quiz


def review(row):
    quiz = _plan(row)
    return {"questions": len(quiz.items), "points": sum(item.points for item in quiz.items),
            "directions": bool(quiz.instructions)}


def _word(quiz):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.core_properties.author = "Lulia Lesson Lab"
    doc.core_properties.title = quiz.title
    doc.add_heading(quiz.title, level=0)
    if quiz.instructions:
        doc.add_paragraph(quiz.instructions)
    for n, item in enumerate(quiz.items, 1):
        prompt = doc.add_paragraph(f"{n}. {item.stem}")
        prompt.paragraph_format.keep_with_next = True
        prompt.paragraph_format.space_before = Pt(12)
        for i, option in enumerate(item.options):
            line = doc.add_paragraph(_label(option, i))
            line.paragraph_format.keep_with_next = i < len(item.options) - 1
            line.paragraph_format.space_after = Pt(3)
    data = BytesIO()
    doc.save(data)
    if data.tell() > 10_000_000:
        raise QuizUnavailable("The document is too large for Microsoft Forms Quick Import.")
    return data.getvalue()


def _key(quiz):
    lines = ["Private teacher checklist", quiz.title, "", "Never upload this file or the ZIP.",
             f"1. In Microsoft Forms, use Quick Import and select only {IMPORT_FILE}. Choose Quiz.",
             "2. Start review. Compare the directions, questions and choices. Resolve every import warning.",
             "3. Set each correct choice and point value manually. Check the total and test the preview.",
             "4. In your class in Teams, open Assignments, then Create, then New Quiz. Select the reviewed quiz.",
             "   Check the class and settings. Leave the assignment in draft until you are ready.", "",
             f"Questions  {len(quiz.items)}     Total points  {sum(item.points for item in quiz.items)}", ""]
    for n, item in enumerate(quiz.items, 1):
        label = _label(item.options[item.correct_index], item.correct_index)
        lines.extend([f"{n}. {item.stem}", f"    Correct choice  {label}", f"    Points  {item.points}", ""])
    return "\r\n".join(lines).encode("utf-8-sig")


def package(row):
    quiz = _plan(row)
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr(IMPORT_FILE, _word(quiz))
        bundle.writestr(KEY_FILE, _key(quiz))
    return out.getvalue()
