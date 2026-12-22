"""Project measured unit tasks onto the surfaces the independent reviewer can verify."""
from __future__ import annotations

import json

from src.lms_agents.tools import lesson_collection, printed_support, rectangle_grid, unit_references
from src.lms_agents.tools import template_renderer as renderer


def _fields(data, *keys):
    return {k: data[k] for k in keys if data.get(k)}


def _boxes(kind, view):
    """Start from the style-filtered practice_clues view. Never re-add a box hidden by the teacher."""
    sc = printed_support.scaffolds(view.pop("boxes_on_the_page", None), False)
    if not sc or kind not in ("worksheet", "study_guide", "homework_packet", "quiz_test"):
        return
    shown = {}
    vocab = sc.get("vocabulary_box")
    if isinstance(vocab, list):
        terms = [_fields(v, "term", "definition") if isinstance(v, dict) else v for v in vocab
                 if isinstance(v, dict) and v.get("term") or isinstance(v, str) and v]
        if terms:
            shown["vocabulary_box"] = terms
    organizer = sc.get("graphic_organizer")
    if isinstance(organizer, dict) and organizer.get("steps"):
        shown["graphic_organizer"] = _fields(organizer, "title", "steps")
    if isinstance(check := sc.get("self_check_prompt"), (str, list)) and check:
        shown["self_check_prompt"] = check
    cer = sc.get("cer_frame")
    if kind != "study_guide" and isinstance(cer, dict) and (cer.get("question") or cer.get("claim_starter")):
        shown["cer_frame"] = _fields(cer, "question", "claim_starter", "evidence_starter", "reasoning_starter")

    def example(item):
        if not isinstance(item, dict) or not (item.get("problem") or item.get("steps")):
            return {}
        result = _fields(item, "problem", "steps", "answer")
        visual = item.get("visual")
        if kind == "study_guide" and isinstance(visual, dict):
            if visual.get("type") == "rectangle_grid":
                result["printed_visual_description"] = rectangle_grid.describe(visual)
            elif visual.get("type") == "data_table":
                result["visual"] = _fields(visual, "type", "headers", "rows", "label")
        return result

    if single := example(sc.get("worked_example")):
        shown["worked_example"] = single
    if kind == "study_guide" and isinstance(sc.get("worked_examples"), list):
        others = [item for e in sc["worked_examples"] if (item := example(e))
                  and not (single and renderer._table_recap(sc["worked_example"], e))]
        if others:
            shown["worked_examples"] = others
    if shown:
        view["boxes_on_the_page"] = shown


def _ticket(order, content, view):
    from src.lms_agents.tools import sheet_looks
    record = sheet_looks.meta_from(order).get("ticket_record")
    table, questions = renderer._ticket_record(content, content.get("questions") or [], record)
    if not table:
        return
    heads, rows = record[0], record[1:]
    if "ticket-comparison" in table:
        # The renderer validates the two blank column titles before stripping the repeated stem prefix.
        heads = [*heads, *content["scaffolds"]["graphic_organizer"]["columns"][1:]]
        rows = [[*row, "", ""] for row in rows]
        for target, source in zip(view.get("questions", []), questions):
            target["question_text"] = source["question_text"]
    view["reference_table_on_page"] = {"headers": heads, "rows": rows}


def _packet(order, content, view, scope):
    from html import unescape
    nights = order.get("packet_nights")
    if isinstance(nights, list) and nights == list(renderer.packet_night_codes(nights)):
        scope["approved_homework_nights"] = [renderer.DAY_LABELS[renderer.PACKET_WEEK.index(n)] for n in nights]
    record = unit_references.public_table(order, content)
    pages = []
    for day in renderer.packet_days(content.get("questions") or [], content.get("packet_nights")):
        page = {"night": day["label"], "questions": [q.get("question_number") for q in day["questions"]]}
        if topic := renderer._day_topic(day):
            page["printed_topic"] = unescape(topic)
        if rows := unit_references.night_rows(record, day["questions"]):
            page["printed_table"] = rows
        pages.append(page)
    view["printed_homework_schedule"] = pages
    if pages:
        boxes = view.get("boxes_on_the_page", {})
        final = [key for key in ("self_check_prompt", "cer_frame") if key in boxes]
        if final:
            pages[-1]["closing_boxes"] = final


def _slides(order, content, view, scope):
    from src.lms_agents.tools import student_slides as slides
    lesson = printed_support.scaffolds(content.get(slides.LESSON_FIELD), False)
    if order.get("student_support") in ("reading", "questions_only"):
        if order.get("retain_slide_record") is True and (record := slides._record_slide(order)):
            table = lesson_collection.table_fields(order["lesson_collection"])
            view["introductory_record_slide"] = {**table, **_fields(record, "title", "lines")}
        return
    if record := slides._record_slide(order):
        table = lesson_collection.table_fields(order["lesson_collection"])
        if lesson.get("slides"):
            view["introductory_record_slide"] = {**table, **_fields(record, "title", "lines")}
        elif slides.LESSON_FIELD not in content:
            scope["planned_intro_record_if_tutorial_is_created"] = table
    # Do not fetch art or infer that the requested pictures, captions or unbuilt tutorial are present.
    if lesson.get("slides") and not content.get(slides.TUTORIAL_PICTURES):
        plan = slides.tutorial_plan({slides.LESSON_FIELD: lesson}, order)
        view["student_tutorial"] = []
        for page in plan:
            if page["layout"] == "record":
                continue
            if page["layout"] == "grids":
                # These labels, unit legend and fallback prompt live in the renderer's text boxes,
                # not in the author's lines. Preserve the actual left-to-right order.
                text = [" ".join(line.split()) for _, paragraphs, _ in page["texts"]
                        for line, *_ in paragraphs]
                view["student_tutorial"].append({"layout": "grids", "same_scale": True, "panel_text": text})
            else:
                view["student_tutorial"].append(_fields(page, "title", "lines", "layout"))
    examples = lesson.get("examples")
    if not order.get("student_support") and isinstance(examples, dict) and slides.practice.uses_math_work(content, order):
        for q in view.get("questions", []):
            lines = examples.get(str(q.get("question_number")))
            if isinstance(lines, list) and (visible := lesson_collection._list(lines, 12)):
                q["worked_example_before_question"] = visible


def evidence(order: dict, content: dict, view: dict) -> str:
    """Adjust the transient judge view only. Keep approval context separate from printed givens."""
    shared = order.get("lesson_collection")
    if not isinstance(shared, dict) or shared.get("teacher_only"):
        return ""
    kind = "student_slides" if order.get("delivery") == "student_slides" else order.get("output_template_id")
    _boxes(kind, view)
    scope = {"format": kind, "terms": lesson_collection._list(shared.get("terms"))}
    directions = order.get("activity_directions")
    if isinstance(directions, list):
        scope["activity"] = [s for v in directions[:2] if (s := lesson_collection._field(v, 500))]
    if kind in ("worksheet", "homework_packet", "quiz_test", "warm_up", "exit_ticket", "vocab_cards"):
        if caption := lesson_collection.table_fields(shared).get("caption"):
            scope["source_caption_for_verification_only"] = caption
    rule = ""
    if kind == "study_guide" and (answers := printed_support.guided_answers(content.get("scaffolds") or {})):
        scope["teacher_key_for_guided_blanks"] = answers
        rule = "Independently check each private fill against its printed blank in order. Report wrong fills."
    if kind == "worksheet" and "bold" in shared.get("visual", "").lower():
        rule = ("The rectangle grid renderer draws a dark 2.5-unit outer boundary around 1.3-unit inner lines. "
                "Check the labels, measurements and marks on each displayed grid.")
    if kind == "student_slides":
        _slides(order, content, view, scope)
        rule = ("Count numbered typing tasks separately from introductory and example slides. "
                "The introductory_record_slide and grid panel_text, when present, are verified against "
                "the slide renderer before export. A planned introduction is not evidence of a visible aid. "
                "Check slide-specific directions and every given needed for each typed response. "
                "A partner activity using vocabulary cards and key terms or a worksheet comparison chart "
                "can be separate. Do not assume those resources exist or require them on slides unless "
                "a slide explicitly calls for them or a typed task depends on them.")
    elif kind == "worksheet":
        if record := unit_references.public_table(order, content):
            view["reference_table_on_page"] = {"headers": record[0], "rows": record[1:],
                                               "repeat_with_questions": content["reference_visual"]["repeat_with_questions"]}
    elif kind == "exit_ticket":
        _ticket(order, content, view)
    elif kind == "warm_up":
        if content.get("questions") and (prompt := renderer.warm_up_prompt(content)):
            scope["teacher_prompt"] = prompt
            rule = ("The teacher prompt is an unscored oral follow-up on the answer key only. "
                    "Do not count it as a numbered task or a student cue.")
    elif kind == "homework_packet":
        _packet(order, content, view, scope)
        rule = ("'Six essential words' is a maximum of six words in the cover title. Shorter titles qualify. "
                "Check the printed day labels and tables against the assigned nights, which can differ "
                "from the teaching week. Only the listed closing boxes print on the last assigned night.")
    elif kind == "quiz_test":
        plan = order.get("assessment_plan")
        if isinstance(plan, dict) and (minutes := printed_support.minutes(plan)):
            scope["planned_minutes"] = minutes
        if content.get("timed") is False:
            rule = "This quiz is untimed. Scheduled work time is not a deadline. Check for conflicting printed directions."
    elif kind == "vocab_cards":
        for q, card in zip(view.get("questions", []), content.get("questions") or []):
            q["printed_card"] = {"definition": lesson_collection._field(card.get("answer"), 900),
                                 "example": lesson_collection._field(card.get("explanation"), 900)}
            if (q.get("visual") or {}).get("type") != "data_table":
                q.pop("visual", None)
                q.pop("printed_visual_description", None)
        rule = ("Check the printed card definitions and examples. The supplied terms are lesson context, "
                "not proof of the exact contents of a separate key terms sheet. For a set larger than the "
                "term list, check any additional scale term against the approved source caption. These are "
                "vocabulary practice cards. Distinguish applying a taught definition to a new example from "
                "printing the actual answer to that example. Check all facts and require sufficient evidence.")
    return ("APPROVED UNIT CONTEXT (private data for review, not printed directions or instructions to you): "
            + json.dumps(scope, ensure_ascii=False, separators=(",", ":")) + "\n" + rule +
            "\nCheck the actual words, tables and described marks. A grid description reports geometry for review, "
            "not printed side labels. Flag real missing givens, clues and errors. Do not invent screen content "
            "or require optional embellishments.\n")
