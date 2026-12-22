"""Editing a sheet by hand (Phase 112): the teacher clicks the sheet, changes a question or its answer,
removes questions, puts them in another order, writes new ones, or asks Lulia for more.

Like a refine (decision 28) an edit never regenerates: it changes the stored content, draws the page
again through the same templates and stores a NEW row (``version`` + 1), so the sheet the teacher had
is kept. Nothing here calls a model except Lulia's own new questions, which go through the refine with
its checks. What the teacher types is plain text: it can never become markup on the page.
"""
from __future__ import annotations

import logging
import re
from copy import deepcopy
from typing import get_args
from uuid import uuid4

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import quiz_key
from src.lms_agents.tools.answer_rules import grading_key, rubric_applies
from src.lms_agents.tools.assignment_refiner import (
    SWITCHABLE_TEMPLATES, RefineUnavailable, _work_order_from_row, refine_assignment, render_views,
)

log = logging.getLogger(__name__)

EDITABLE = tuple(SWITCHABLE_TEMPLATES)
MAX_QUESTIONS = 40
MAX_LULIA_ADDS = 12
MAX_CHOICES = 8
LIMITS = {"question": 2000, "answer": 1000, "title": 160, "instructions": 1000, "choice": 200}

# The little markup a written sheet may carry. Anything else that looks like a tag gets a space after
# its "<", which prints the same and is not a tag.
_TAG = re.compile(r"<(?!/?(?:b|i|u|em|strong|sub|sup|br)\s*/?>)(?=[A-Za-z/!?])")


class EditProblem(ValueError):
    """What the teacher sent cannot be saved. The message is written for the teacher."""


def most_questions(template: str) -> int:
    """How many questions the page can print: a half-page ticket or warm-up leaves out the ones past its limit."""
    from src.lms_agents.tools.template_renderer import get_template_config
    return int((get_template_config(template) or {}).get("max_questions") or (50 if template == "quiz_test" else MAX_QUESTIONS))


def squash(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def clean_text(value, limit: int) -> str:
    return _TAG.sub("< ", squash(value))[:limit].strip()


def plain_choices(question: dict) -> list[str] | None:
    """A question's printed choices when they are plain words; None when it has none or they are drawings."""
    visual = question.get("visual")
    if not isinstance(visual, dict) or visual.get("type") != "picture_choice":
        return None
    options = visual.get("options")
    if not isinstance(options, list) or not options or not all(isinstance(o, (str, int, float)) for o in options):
        return None
    return [str(o) for o in options]


def why_not(row: dict) -> str | None:
    """Why a sheet cannot be edited by hand, or None when it can."""
    if str(row.get("status") or "complete") != "complete":
        return "Wait until this sheet is finished."
    template = row.get("output_template_id") or "worksheet"
    if template == "slide_deck":
        return "This is a slide deck. Edit the sheet it came from, then make slides again."
    if template == "teacher_guide":
        return "This is a teacher guide. Say what to change and Lulia changes it."
    if template == "key_terms":
        return "These are key terms. Say what to change on Create and Lulia changes only those words."
    if template not in EDITABLE:
        return "This kind of material can't be edited here."
    content = row.get("content_json")
    questions = content.get("questions") if isinstance(content, dict) else None
    if not isinstance(questions, list) or not questions or not all(isinstance(q, dict) for q in questions):
        return "This sheet is a fixed copy with no stored questions."
    return None


def _numbered(content: dict) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for index, question in enumerate(content.get("questions") or [], start=1):
        try:
            number = int(question.get("question_number") or index)
        except (TypeError, ValueError):
            number = index
        out[number] = question
    return out


def _key(row: dict, content: dict) -> dict[int, dict]:
    """The key as the grader reads it, a teacher's own corrections included."""
    return {item["question_number"]: item for item in grading_key({**row, "questions": content.get("questions")}, source=True)}


def editor_view(row: dict) -> dict:
    """What the editor opens with: every question as the teacher may change it."""
    reason = why_not(row)
    if reason:
        return {"can_edit": False, "reason": reason}
    from src.lms_agents.tools.humanities_sources import read_sources
    content = row["content_json"]
    key = _key(row, content)
    plan = (row.get("work_order") or {}).get("assessment_plan") if row.get("output_template_id") == "quiz_test" else None
    questions = []
    for number, question in _numbered(content).items():
        visual = question.get("visual") if isinstance(question.get("visual"), dict) else None
        scoring = {}
        if row.get("output_template_id") == "quiz_test" and (question.get("criteria")
                or plan and question.get("question_type") in ("open_response", "performance")):
            item = key.get(number) or {}
            scoring = {"criteria": quiz_key.criteria_for(item.get("question") or {}),
                       "points": item.get("points", 1)}
        questions.append({
            "from": number,
            "question_text": str(question.get("question_text") or ""),
            "answer": (key.get(number) or {}).get("correct_answer") or "",
            "choices": plain_choices(question),
            **({"evidence_refs": question.get("evidence_refs", [])} if content.get("sources") else {}),
            "drawing": str(visual.get("type") or "") if visual else None,
            **scoring,
        })
    quiz = {}
    if plan:
        from src.lms_agents.tools.assessment_plan import Format
        quiz = {"quiz": {"skills": [s["name"] for s in plan["skills"]],
                         "formats": plan.get("formats") or list(get_args(Format))}}
    return {
        **quiz,
        "can_edit": True, "title": str(content.get("title") or ""), "instructions": str(content.get("instructions") or ""),
        "questions": questions, "max_lulia_adds": MAX_LULIA_ADDS,
        **({"sources": [{**{k: s[k] for k in ("id", "label", "title", "unit")}, "unit_count": len(s["units"])}
                        for s in read_sources(content)]} if content.get("sources") else {}),
        **({"analytic_rubric": content["analytic_rubric"]} if content.get("analytic_rubric") else {}),
        "max_questions": most_questions(row.get("output_template_id") or "worksheet"),
    }


def _clean_choices(value, where: str) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise EditProblem(f"{where}: write one choice on each line.")
    out = [text for text in (clean_text(v, LIMITS["choice"]) for v in value) if text]
    if len(out) == 1:
        raise EditProblem(f"{where} needs at least two choices, or none.")
    if len(out) > MAX_CHOICES:
        raise EditProblem(f"{where} can have up to {MAX_CHOICES} choices.")
    return out


def _edited_question(original: dict, shown_answer: str, entry: dict, where: str) -> tuple[dict, bool, bool]:
    """The question after the teacher's changes, and whether its wording and its answer changed. A
    question nobody touched comes back exactly as it was stored."""
    question = deepcopy(original)
    wording = answered = False
    if squash(entry.get("question_text")) != squash(original.get("question_text")):
        text = clean_text(entry.get("question_text"), LIMITS["question"])
        if not text:
            raise EditProblem(f"{where} has no words. Write it, or remove it.")
        question["question_text"], wording = text, True
    if squash(entry.get("answer")) != squash(shown_answer):
        answer = clean_text(entry.get("answer"), LIMITS["answer"])
        if not answer:
            raise EditProblem(f"{where} needs an answer, so it can be marked. For an open question, write what to look for.")
        question["answer"], answered = answer, True
    choices = _clean_choices(entry.get("choices"), where)
    before = plain_choices(original)
    if choices is not None and [squash(c) for c in choices] != [squash(c) for c in before or []]:
        if original.get("visual") and before is None and not entry.get("drop_drawing"):
            raise EditProblem(f"{where} already has a drawing. Remove it before adding choices.")
        if choices:
            kept = original["visual"] if before is not None else {}
            question["visual"] = {**kept, "type": "picture_choice", "options": choices}
        else:
            question.pop("visual", None)
        if "options" in question:
            question["options"] = choices
        wording = True
    elif entry.get("drop_drawing") and question.pop("visual", None) is not None:
        wording = True
    if wording or answered:
        for stale in ("solution_work", "explanation"):     # they worked the question as it was
            question.pop(stale, None)
    return question, wording, answered


_STALE = "These slides changed since you opened them. Reload the page and try again."


def _slide_words(content: dict, new_content: dict, typed) -> bool:
    """Words the teacher typed over on the student slides preview (Phase 186) beyond the title, the directions and
    the questions: the word bank and the lesson Lulia wrote for the slides (``student_slide_lesson.with_texts``).
    Words that read the same as the stored ones change nothing."""
    if not typed:
        return False
    if not isinstance(typed, dict):
        raise EditProblem(_STALE)
    from src.lms_agents.tools import student_slide_lesson as lesson_words

    changed, lesson_changes = False, {}
    for key, value in typed.items():
        key, value = str(key), str(value if value is not None else "")
        if key == "word_bank":
            words = content.get("word_bank")
            if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
                raise EditProblem(_STALE)
            kept = [word for word in (clean_text(part, LIMITS["choice"]) for part in re.split(r"[·;\n]", value)) if word]
            if [squash(w) for w in kept] != [squash(w) for w in words]:
                if kept:
                    new_content["word_bank"] = kept
                else:
                    new_content.pop("word_bank", None)     # every word taken out: the slides have no word bank
                changed = True
        elif key.startswith("lesson:"):
            lesson_changes[key[len("lesson:"):]] = value
        else:
            raise EditProblem(_STALE)
    if lesson_changes:
        lesson = content.get(lesson_words.FIELD)
        if not isinstance(lesson, dict) or any(lesson_words.text_at(lesson, key) is None for key in lesson_changes):
            raise EditProblem(_STALE)
        real = {key: value for key, value in lesson_changes.items() if squash(value) != squash(lesson_words.text_at(lesson, key))}
        if real:
            try:
                new_content[lesson_words.FIELD] = lesson_words.with_texts(lesson, real, lambda v: clean_text(v, 10_000))
            except ValueError as exc:
                raise EditProblem(str(exc)) from exc
            changed = True
    return changed


def _common_code(content: dict) -> str | None:
    codes = [str(q["standard_code"]) for q in content.get("questions") or [] if isinstance(q, dict) and q.get("standard_code")]
    return max(set(codes), key=codes.count) if codes else None


def _new_quiz_question(question, entry, plan, where):
    """Only a skill from this teacher's assessment can be assigned to a new question."""
    from src.lms_agents.tools.assessment_plan import Format
    skills = {skill["name"]: skill for skill in plan["skills"]}
    skill = skills.get(entry.get("skill")) if entry.get("skill") else (
        next(iter(skills.values())) if len(skills) == 1 else None)
    if not skill:
        raise EditProblem(f"{where} needs a skill from the assessment plan.")
    question.pop("standard_code", None)
    question["skill"] = skill["name"]
    if skill.get("code"):
        question["standard_code"] = skill["code"]
    kind = entry.get("question_type") or question["question_type"]
    if kind not in (plan.get("formats") or get_args(Format)):
        raise EditProblem(f"{where} needs a response format from the assessment plan.")
    if (kind in ("multiple_choice", "multi_select")) != bool(plain_choices(question)):
        raise EditProblem(f"{where} needs choices that match its response format.")
    question["question_type"] = kind
    if kind in ("open_response", "performance"):
        criteria = quiz_key.criteria_for(entry)
        if not criteria:
            raise EditProblem(f"{where} needs distinct scoring criteria.")
        question["criteria"] = [{**c, "criterion": clean_text(c["criterion"], 1000)} for c in criteria]
        question["points"] = sum(part["points"] for part in criteria)


def _keep_artwork(content: dict, new_content: dict, moved: dict[int, int]) -> None:
    """The sheet's illustration belongs to one question: it follows it, or goes when that question
    was removed or reworded. ``moved`` maps untouched questions to their new numbers."""
    from src.lms_agents.tools.slide_artwork import QUESTION_FIELD, WORKSHEET_FIELD
    brief = content.get("instructional_image")
    if not isinstance(brief, dict):
        return
    number = moved.get(brief.get("question_number"))
    if number is None:
        new_content.pop("instructional_image", None)
        new_content.pop(WORKSHEET_FIELD, None)
        new_content.pop(QUESTION_FIELD, None)
    else:
        new_content["instructional_image"] = {**brief, "question_number": number}


def apply_edit(row: dict, edit: dict) -> tuple[dict, dict, dict]:
    """The stored content and key with the teacher's changes: (content, rubric, what changed). No model
    call and nothing stored."""
    reason = why_not(row)
    if reason:
        raise RefineUnavailable(reason)
    row = quiz_key.corrected_copy(row)
    quiz = row.get("output_template_id") == "quiz_test"
    plan = (row.get("work_order") or {}).get("assessment_plan") if quiz else None
    content = row["content_json"]
    old, key = _numbered(content), _key(row, content)
    stored = row.get("answer_key")
    raw = {}
    for item in (stored.get("answer_key") if isinstance(stored, dict) else None) or []:
        if isinstance(item, dict) and str(item.get("question_number")).isdigit():
            raw.setdefault(int(item["question_number"]), item)

    entries = [entry for entry in edit.get("questions") or [] if isinstance(entry, dict)]
    adds = int(edit.get("lulia_adds") or 0)
    if not entries:
        raise EditProblem("Keep at least one question on the sheet.")
    if not 0 <= adds <= MAX_LULIA_ADDS:
        raise EditProblem(f"Lulia can write up to {MAX_LULIA_ADDS} questions at a time.")
    most = most_questions(row.get("output_template_id") or "worksheet")
    if len(entries) + adds > max(most, len(old)):
        raise EditProblem(f"A sheet can have up to {most} questions." if most == MAX_QUESTIONS
                          else f"This sheet prints up to {most} questions.")

    corrected = row.get("key_corrections") if isinstance(row.get("key_corrections"), dict) else {}
    code = _common_code(content)
    questions, items, changed, added = [], [], [], []
    moved: dict[int, int] = {}
    seen: set[int] = set()
    for number, entry in enumerate(entries, start=1):
        where = f"Question {number}"
        came_from = entry.get("from")
        if came_from is None:
            text = clean_text(entry.get("question_text"), LIMITS["question"])
            answer = clean_text(entry.get("answer"), LIMITS["answer"])
            if not text:
                raise EditProblem(f"{where} has no words. Write it, or remove it.")
            if not answer:
                raise EditProblem(f"{where} needs an answer, so it can be marked. For an open question, write what to look for.")
            question = {"question_number": number, "question_text": text, "answer": answer, "difficulty": "medium"}
            if code:
                question["standard_code"] = code
            choices = _clean_choices(entry.get("choices"), where)
            if choices:
                question["visual"] = {"type": "picture_choice", "options": choices}
            if quiz:
                question.update(question_type="multiple_choice" if choices else "short_answer", points=1)
                if choices:
                    question["visual"]["words"] = True
                if plan:
                    _new_quiz_question(question, entry, plan, where)
            item = {"question_number": number, "correct_answer": answer, "acceptable_alternatives": [], "points": question.get("points", 1),
                    "scoring_notes": ""}
            added.append(number)
        else:
            if came_from not in old or came_from in seen:
                raise EditProblem("This sheet changed since you opened it. Reload the page and try again.")
            seen.add(came_from)
            known = key.get(came_from) or {}
            question, wording, answered = _edited_question(old[came_from], known.get("correct_answer") or "", entry, where)
            question["question_number"] = number
            before = raw.get(came_from) or {}
            points = before.get("points", known.get("points")) or 1
            if wording or answered:
                item = {"question_number": number, "acceptable_alternatives": [], "points": points, "scoring_notes": "",
                        "correct_answer": question["answer"] if answered else known.get("correct_answer") or question.get("answer")}
                changed.append(number)
            else:
                item = {**before, "question_number": number, "points": points}
                if str(came_from) in corrected or "correct_answer" not in before:
                    item.update(correct_answer=known.get("correct_answer") or question.get("answer"),
                                acceptable_alternatives=known.get("acceptable_alternatives") or [],
                                scoring_notes=known.get("scoring_notes") or "")
                moved[came_from] = number
        if entry.get("evidence_refs") is not None and content.get("sources"):
            if question.get("evidence_refs") != entry["evidence_refs"]:
                question["evidence_refs"] = deepcopy(entry["evidence_refs"])
                if number not in added and number not in changed:
                    changed.append(number)
        if quiz and came_from is not None:
            prior = quiz_key.criteria_for(old[came_from])
            if number in changed:
                for field in quiz_key.ANSWER_DETAILS:
                    question.pop(field, None)
                if wording:
                    question.pop("scoring_rules", None)
                    if plain_choices(question) and question.get("question_type") == "short_answer":
                        question["question_type"] = "multiple_choice"
                    elif plain_choices(old[came_from]) and not plain_choices(question):
                        question["question_type"] = "short_answer"
                item = {"question_number": number, "correct_answer": item["correct_answer"], "points": points,
                        "acceptable_alternatives": [], "scoring_notes": ""}
            if entry.get("criteria") is not None:
                if not prior and old[came_from].get("question_type") not in ("open_response", "performance"):
                    raise EditProblem(f"{where} does not use scoring criteria.")
                criteria = quiz_key.criteria_for(entry)
                if not criteria or sum(c["points"] for c in criteria) != points:
                    raise EditProblem(f"{where} needs distinct scoring criteria adding up to {points} points.")
                if criteria == prior and number in changed and not entry.get("criteria_confirmed"):
                    raise EditProblem(f"{where} changed. Review its scoring criteria before saving.")
                if criteria != prior or number in changed:
                    question["criteria"] = [{**c, "criterion": clean_text(c["criterion"], 1000)} for c in criteria]
                    item.pop("criteria", None)
                    item["scoring_notes"] = ""
                    if number not in changed:
                        changed.append(number)
        questions.append(question)
        items.append(item)

    new_content = deepcopy(content)
    new_content["questions"] = questions
    _keep_artwork(content, new_content, moved)
    rubric_changed = False
    writing = new_content.get("analytic_rubric")
    if edit.get("rubric_criteria") is not None:
        if not writing:
            raise EditProblem("This sheet has no writing rubric to edit.")
        from src.lms_agents.tools.humanities_rubrics import edited_rubric
        try:
            updated = edited_rubric(writing, edit["rubric_criteria"])
        except ValueError as exc:
            raise EditProblem(str(exc)) from exc
        rubric_changed = updated != writing
        writing = new_content["analytic_rubric"] = updated
    if writing:
        target = next((n for n, entry in enumerate(entries, 1) if rubric_applies(writing, entry.get("from"))), None)
        if target is None:
            raise EditProblem("Keep the writing prompt that the rubric scores.")
        writing["question_number"] = target
    text_changed = False
    for field, name in (("title", "title"), ("instructions", "instructions")):
        if edit.get(field) is None or squash(edit[field]) == squash(content.get(field)):
            continue
        value = clean_text(edit[field], LIMITS[name])
        if field == "title" and not value:
            raise EditProblem("Give the sheet a title.")
        new_content[field], text_changed = value, True
    slides_changed = _slide_words(content, new_content, edit.get("slide_text"))

    removed = sorted(set(old) - seen)
    reordered = [entry["from"] for entry in entries if entry.get("from") is not None] != [n for n in old if n in seen]
    record = {"changed": changed, "added": added, "removed": removed, "reordered": reordered,
              "text": text_changed, "by_lulia": adds}
    if rubric_changed:
        record["writing_rubric"] = True
    if slides_changed:
        record["slides"] = True
    if edit.get("on_slides") or slides_changed:       # the lesson's own words were typed: never rewrite it over them
        record["on_slides"] = True
    if not (changed or added or removed or reordered or text_changed or rubric_changed or adds or slides_changed):
        raise EditProblem("Nothing has changed yet.")
    if record.get("on_slides") and (added or removed or reordered or adds):
        raise EditProblem("Words typed on the slides change words only. Add, remove or move questions in Edit.")
    rubric = {k: v for k, v in (stored if isinstance(stored, dict) else {}).items()
              if k not in ("answer_key", "total_points", "raw_response")}
    rubric["answer_key"] = items
    order = row.get("work_order") or {}
    if new_content.get("humanities_activity") or order.get("humanities_map_id"):
        from src.lms_agents.tools.humanities_work import evidence_errors, requested_map_errors, update_key
        update_key(new_content, rubric)
        errors = evidence_errors(new_content, rubric) + requested_map_errors(order, new_content, rubric)
        if errors:
            raise EditProblem(" ".join(errors))
    if plan:
        try:
            rubric = quiz_key.canonical_key(new_content, rubric)
        except ValueError as exc:
            raise EditProblem(str(exc)) from exc
        if rubric["total_points"] > 500:
            raise EditProblem("A planned assessment can have up to 500 points.")
    return new_content, crew._recompute_total_points(rubric), record


def summary(record: dict) -> str:
    def named(numbers: list[int], verb: str) -> str:
        return f"{verb} question{'s' if len(numbers) != 1 else ''} {', '.join(map(str, numbers))}"

    def counted(n: int, verb: str) -> str:
        return f"{verb} {n} question{'s' if n != 1 else ''}"

    bits = []
    if record["changed"]:
        bits.append(named(record["changed"], "changed"))
    if record["removed"]:
        bits.append(counted(len(record["removed"]), "removed"))
    count = len(record["added"]) + record["by_lulia"]
    if count:
        bits.append(counted(count, "added"))
    if record["reordered"]:
        bits.append("changed the order")
    if record["text"]:
        bits.append("changed the title or directions")
    if record.get("slides"):
        bits.append("changed words on the slides")
    if record.get("writing_rubric"):
        bits.append("edited the writing rubric")
    text = "; ".join(bits)
    return text[:1].upper() + text[1:] + "."


def edit_sheet(source: dict, teacher_id: str, edit: dict, *, client=None) -> dict:
    """Save the teacher's edit of ``source`` as a new version. Returns ``applied`` True with the new
    ``assignment_id``, or False with a ``note`` when Lulia could not write the questions asked of it
    (nothing is stored then)."""
    from src.lms_agents.tools import lesson_tables

    content, rubric, record = apply_edit(source, edit)
    if issue := lesson_tables.issue(source.get("work_order"), content):
        raise EditProblem(issue)
    source_id, version = str(source.get("assignment_id")), int(source.get("version") or 1)
    qa_report = dict(source.get("qa_report") or {}) if isinstance(source.get("qa_report"), dict) else {}
    qa_report["edit"] = record
    if record["changed"] or record["added"]:
        qa_report.pop("key_check", None)        # that check was of other words

    if content.get("sources") and (changed_numbers := set(record["added"] + record["changed"])):
        from src.lms_agents.tools.assignment_refiner import check_changed_answers
        keyed = {item["question_number"]: item for item in rubric["answer_key"]}
        changed = [{**q, "answer": keyed[q["question_number"]]["correct_answer"]} for q in content["questions"]
                   if q["question_number"] in changed_numbers]
        order = _work_order_from_row(source)
        try:
            verified = check_changed_answers(client or crew._get_client(), changed, order.get("grade_level"),
                                             order.get("subject"), documents=content["sources"])
        except Exception as exc:
            raise RefineUnavailable("The evidence check is unavailable. Your original sheet is saved.") from exc
        if not verified["ok"]:
            raise EditProblem("Check the changed questions, their answers and their document references.")
        qa_report["key_check"] = verified

    if record["by_lulia"]:
        adds = record["by_lulia"]
        result = refine_assignment(
            {**source, "content_json": content, "answer_key": rubric, "qa_report": qa_report, "key_corrections": {}},
            teacher_id,
            f"Add {adds} more question{'s' if adds != 1 else ''} like the ones on this sheet, on the same topic and no "
            "repeats. Copy every question already on it through unchanged, and keep the title and instructions.",
            question_count=len(content["questions"]) + adds, client=client,
        )
        if not result.get("applied"):
            return {**result, "note": "Lulia couldn't write the new questions cleanly, so nothing was saved. "
                                      "Ask for fewer, or write them yourself."}
        return {**result, "summary": summary(record)}

    work_order = _work_order_from_row(source)
    template_id = source.get("output_template_id") or work_order.get("output_template_id") or "worksheet"
    theme = source.get("design_theme") or work_order.get("design_theme") or "retro_earth"
    from src.lms_agents.tools import student_slide_lesson
    # Words typed on the slides change those words only: the teacher was looking at every slide, so the lesson and
    # its pictures stay as they are, with no model call (Phase 186). An edit made in the panel may need a new lesson.
    if not record.get("on_slides"):
        try:
            student_slide_lesson.refresh(source["content_json"], content, work_order, client=client)
        except ValueError as exc:
            raise EditProblem(str(exc)) from exc
    views = render_views(template_id, content, rubric, theme, work_order=work_order)
    new_work_order = {**work_order, "work_order_id": f"EDIT-{source_id[:8]}-{uuid4().hex[:6]}",
                      "output_template_id": template_id, "question_count": len(content["questions"]),
                      "source_assignment_id": source_id}
    resize = bool(record["added"] or record["removed"])
    quiz_key.review_edit(new_work_order, content, rubric, qa_report, resize=resize,
                         changed=bool(resize or record["changed"] or record["text"] or source.get("key_corrections")))
    new_id = crew._store_assignment(new_work_order, content, rubric, qa_report, views, version=version + 1,
                                    source_assignment_id=source_id, pack_id=source.get("pack_id"))
    log.info(f"[Edit] {source_id} -> {new_id} v{version + 1}: {summary(record)}")
    return {
        "applied": True, "assignment_id": new_id, "source_assignment_id": source_id, "version": version + 1,
        "template": template_id, "title": content.get("title"), "question_count": len(content["questions"]),
        "changed_questions": sorted([*record["changed"], *record["added"]]), "removed_questions": record["removed"],
        "summary": summary(record), "student_html": views["student_html"], "answer_key_html": views["answer_key_html"],
    }
