"""Private Moodle question bank XML. No course access, publication or student data.

https://docs.moodle.org/en/Moodle_XML_format
https://docs.moodle.org/en/Description_question_type
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

from src.lms_agents.tools.quiz_key import printed_choice_letter
from src.lms_agents.tools.quiz_transfer import Quiz, QuizUnavailable, checked_quiz


def enabled(teacher_id):
    return bool(teacher_id) and str(teacher_id) in {
        s.strip() for s in os.environ.get("LULIA_MOODLE_PILOT_TEACHERS", "").split(",") if s.strip()
    }


def _plan(row: dict) -> Quiz:
    quiz = checked_quiz(row)
    if len(quiz.title) > 200:
        raise QuizUnavailable("Shorten the quiz title before exporting the Moodle question names.")
    return quiz


def review(row: dict) -> dict:
    plan = _plan(row)
    return {"questions": len(plan.items), "points": sum(item.points for item in plan.items),
            "directions": bool(plan.instructions)}


def _question(root, kind, name, text, points):
    question = ET.SubElement(root, "question", type=kind)
    ET.SubElement(ET.SubElement(question, "name"), "text").text = name
    ET.SubElement(ET.SubElement(question, "questiontext", format="plain_text"), "text").text = text
    ET.SubElement(question, "defaultgrade").text = str(points)
    return question


def package(row: dict) -> bytes:
    plan = _plan(row)
    root = ET.Element("quiz")
    if plan.instructions:
        _question(root, "description", f"{plan.title} — Directions", plan.instructions, 0)
    for index, item in enumerate(plan.items, 1):
        question = _question(root, "multichoice", f"{plan.title} — Question {index:02d}", item.stem, item.points)
        ET.SubElement(question, "single").text = "true"
        ET.SubElement(question, "shuffleanswers").text = "0"
        # Keep existing labels exactly once. Unlabelled choices receive Moodle's positional A, B, C.
        labelled = any(printed_choice_letter(option, len(item.options)) for option in item.options)
        ET.SubElement(question, "answernumbering").text = "none" if labelled else "ABCD"
        for position, text in enumerate(item.options):
            credit = "100" if position == item.correct_index else "0"
            answer = ET.SubElement(question, "answer", fraction=credit, format="plain_text")
            ET.SubElement(answer, "text").text = text
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
