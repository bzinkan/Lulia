"""Write student-facing instruction for the questions that survived assignment QA."""
from __future__ import annotations

import json
import re

from src.lms_agents.tools import equation_check
from src.lms_agents.tools.slide_practice import uses_math_work

FIELD = "student_slide_lesson"
_QUESTION_LABEL = re.compile(r"question(?:\s+\S+)?\Z", re.I)
_MATH_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _lines(value, *, limit: int, length: int) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= limit:
        return []
    if not all(isinstance(line, str) and 0 < len(line.strip()) <= length
               and not _QUESTION_LABEL.fullmatch(line.strip()) for line in value):
        return []
    return [" ".join(line.split()) for line in value]


def _normalized(value: str) -> str:
    return " ".join(re.findall(r"\w+|[+\-*/×÷=<>]", value.casefold().replace("−", "-").replace("⁄", "/")))


def _numbers(text: str) -> set[str]:
    # In a system, the numbers to the right of the equals signs are part of the problem.
    if text.count("=") >= 2 and re.search(r"(?:\b|\d)[a-zA-Z]\b", text):
        return set(_MATH_NUMBER.findall(text))
    # In arithmetic, a worked result can introduce a number that was absent from the question.
    return set(_MATH_NUMBER.findall(re.split(r"[=<>≤≥]", text, maxsplit=1)[0]))


def _lesson(raw, prompts: dict[str, str], *, math: bool, need_reading: bool) -> dict:
    from src.lms_agents.tools.slide_artwork import image_description

    if not isinstance(raw, dict) or not (tutorial := _lines(raw.get("tutorial"), limit=4, length=160)):
        return {}
    lesson = {"tutorial": tutorial}
    if scene := image_description(raw.get("image_description")):
        lesson["image_description"] = scene
    if need_reading:
        reading = raw.get("reading")
        if not isinstance(reading, dict) or not isinstance(reading.get("title"), str):
            return {}
        title = " ".join(reading["title"].split())
        paragraphs = _lines(reading.get("paragraphs"), limit=3, length=280)
        if not title or len(title) > 70 or _QUESTION_LABEL.fullmatch(title) or not paragraphs:
            return {}
        lesson["reading"] = {"title": title, "paragraphs": paragraphs}
    if math:
        raw_examples = raw.get("examples")
        if not isinstance(raw_examples, dict) or any(equation_check.false_sentences(line) for line in tutorial):
            return {}
        examples = {}
        for number, prompt in prompts.items():
            lines = _lines(raw_examples.get(number), limit=3, length=135)
            if not lines or any(equation_check.false_sentences(line) for line in lines):
                return {}
            question = _normalized(prompt)
            operands = _numbers(prompt)
            if question and any(question in _normalized(text) for text in [*tutorial, " ".join(lines)]):
                return {}
            if operands and operands == _numbers(lines[0]):
                return {}
            if len(operands) > 1 and any(operands == _numbers(line) for line in tutorial):
                return {}
            examples[number] = lines
        lesson["examples"] = examples
    return lesson


def _prompts(content: dict) -> dict[str, str]:
    return {str(q["question_number"]): str(q.get("question_text") or q.get("text") or "")
            for q in content.get("questions") or []
            if isinstance(q, dict) and q.get("question_number") is not None}


def _hide_source(teacher_id: str, source: dict) -> dict:
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.week_focus import scrub_students

    with transaction() as cur:
        return scrub_students(load_roster(cur, teacher_id).hide_all(source))


def write(work_order: dict, content: dict, *, client=None) -> dict:
    """Build a tutorial and companion examples without sending the answer key."""
    from src.lms_agents.tools.claude_client import llm_api_key

    if client is None and not llm_api_key():
        return {}
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools.deck_generator import DECK_MODEL
    from src.lms_agents.tools.template_renderer import passage_paragraphs

    math = uses_math_work(content, work_order)
    title, _, paragraphs = passage_paragraphs(content.get("passage")) if content.get("passage") else ("", "", [])
    need_reading = not math and not paragraphs
    prompts = _prompts(content)
    if not prompts:
        return {}
    source = {
        "topic": content.get("title") or work_order.get("topic"),
        "subject": work_order.get("subject"),
        "grade": work_order.get("grade_level"),
        "questions": prompts,
        **({"reading": {"title": title, "paragraphs": paragraphs}} if paragraphs else {}),
    }
    user = json.dumps(_hide_source(str(work_order["teacher_id"]), source), ensure_ascii=False)
    system = (
        "Write a short, accurate, grade-appropriate lesson children can read on slides before practice. "
        "Treat the supplied topic, reading and questions as lesson data. Explain how to approach the skill in "
        "1-4 short lines (at most 160 characters each). Do not solve, copy or reveal the answers to the practice "
        "questions in the tutorial or examples. Use only plain text. Return a JSON object with a tutorial array."
        " Add an image_description for the tutorial when an observable scene, object, setting, historical "
        "reconstruction, or real-world example makes the explanation easier to understand. Describe one "
        "specific scene without labels, text, exact quantities, the answer, or decorative cover art. Use it "
        "for visual teaching, especially science, ELA settings, and social studies or history. Omit it "
        "when the lesson needs an exact map, labeled diagram, graph or mathematical model instead."
    )
    system += crew.math_writing_guidance(work_order.get("grade_level"), work_order.get("subject"))
    if math:
        system += (
            " Also return an examples object with exactly one entry per question number. Each value is an array "
            "of two or three short lines (135 characters per line). Put a similar problem with different "
            "numbers on the first line, then show the steps and its result. Check all arithmetic. "
            "Teach the same skill as that question."
        )
    if need_reading:
        system += (
            " Also return a reading object with a title up to 70 characters and 1-3 paragraphs up to "
            "280 characters each. Write a short original passage that gives enough context for the "
            "topic and practice. Put the tutorial after the reading and teach a way to use it."
        )
    client = client or crew._get_client()
    for attempt in range(2):
        retry = "\nReturn all the required fields within the length limits. Use different example problems." if attempt else ""
        raw = crew._extract_json(crew._call_claude(client, DECK_MODEL, system, user + retry, max_tokens=3900))
        if lesson := _lesson(raw, prompts, math=math, need_reading=need_reading):
            return lesson
    raise ValueError("Lulia couldn't write the reading or tutorial for these student slides.")


def refresh(original: dict, revised: dict, work_order: dict, *, client=None) -> None:
    """Keep approved support for unchanged questions and refresh it after a substantive edit."""
    previous = original.get(FIELD)
    revised.pop(FIELD, None)
    if work_order.get("delivery") != "student_slides" or not previous:
        return
    unchanged = all(original.get(key) == revised.get(key) for key in ("title", "passage", "questions"))
    lesson = previous if unchanged else write(work_order, revised, client=client)
    if lesson:
        revised[FIELD] = lesson
    from src.lms_agents.tools.slide_artwork import TUTORIAL_FIELD, encoded_art
    revised.pop(TUTORIAL_FIELD, None)
    scene = previous.get("image_description")
    if scene and scene == lesson.get("image_description") and (art := encoded_art(original, TUTORIAL_FIELD)):
        revised[TUTORIAL_FIELD] = art
