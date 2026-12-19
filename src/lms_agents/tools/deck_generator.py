"""Chat-first Phase 3b: a slide deck from a stored sheet, never a regenerate.

"Make slides for this" takes the stored ``content_json`` of a finished sheet and
asks Sonnet for the TEACHING part only (a `deck` section: objective, 3-5 teach
slides, a worked example, practice notes, a closing prompt). The practice slides
come from the sheet's questions deterministically, so the deck teaches exactly
what the sheet practices. Deterministic checks gate the deck (counts, word
ceilings, visual types, no bracketed image text); one retry with the failed
checks, then ``applied: False``. The result is stored as a NEW assignment row
(``output_template_id`` = ``slide_deck``, ``source_assignment_id`` = the sheet,
``version`` + 1) whose rendered views are the student deck (16:9 pages) and the
teacher notes pages; PDF comes from the shared assignment PDF path and PPTX from
``tools/assignment_pptx.py``. The plan is docs/CHAT_FIRST_PLAN.md, Phase 3b.

Since Phase 130 the teaching slides are read before they are stored
(``deck_check``), a deck can also be written from a topic (``topic_deck``), and a
deck is changed by message (``change_deck``): the model sends back only the parts
it changes and code keeps every other slide as it was (``deck_patch``).
"""
from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import uuid4

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.crews.assignment_crew import SONNET, _CONTENT_STATIC_RULES, _call_claude, _extract_json
from src.lms_agents.tools.assignment_refiner import _constraints_block, _work_order_from_row, pack_constraints
from src.lms_agents.tools import deck_check, deck_patch, reader_text
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.slide_artwork import TEACHING_IMAGE_RULE
from src.lms_agents.tools.visual_renderer import VISUAL_HANDLERS

log = logging.getLogger(__name__)

DECK_TEMPLATE = "slide_deck"
DECK_MODEL = SONNET
MAX_ATTEMPTS = 2

# Prompt asks for these; the checks allow a little slack so a good deck is not
# thrown away for a seventh word.
TITLE_WORDS, TITLE_SLACK = 6, 8
BULLET_WORDS, BULLET_SLACK = 12, 14
OBJECTIVE_WORDS, OBJECTIVE_SLACK = 20, 24
TEACH_MIN, TEACH_MAX = 3, 5
BULLETS_MIN, BULLETS_MAX = 2, 4
PRACTICE_NOTES_MAX = 6
_BRACKET_RE = re.compile(r"\[(?:image|picture|diagram|visual|photo|illustration)\b[^\]]*\]", re.IGNORECASE)


class DeckUnavailable(RuntimeError):
    """The row cannot become a deck (not complete, no stored content, already a deck)."""


class DeckFailed(RuntimeError):
    """The model or a dependency failed outright (not a check failure)."""


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
_DECK_RULES = """You write the slide deck for a K-12 lesson from the assignment JSON you are given. The deck TEACHES what the sheet PRACTICES: the practice slides are built from the sheet's questions automatically, so you write only the teaching part.

Return ONLY a JSON object with this shape:
{
  "title": "deck title, at most 8 words",
  "objective": "an 'I can ...' statement students read, at most 20 words",
  "teach": [
    {"title": "at most 6 words", "bullets": ["at most 12 words each", "2 to 4 bullets"],
     "notes": "2-5 sentences the teacher says; the depth lives here", "visual": {"type": "...", "...": "..."}}
  ],
  "worked_example": {"title": "at most 6 words", "problem": "the problem, from the sheet's standards",
                     "steps": ["the moves a student makes", "3 to 6 steps"], "answer": "the result",
                     "visual": {"type": "...", "...": "..."}, "notes": "what to say while working it"},
  "practice_notes": {"1": "one sentence: the common mistake or what to listen for", "2": "..."},
  "closing": {"title": "at most 6 words", "prompt": "one explicit exit question students answer, at most 20 words", "notes": "brief expected response for the teacher"}
}

RULES
1. Students see the slide text; the teacher reads `notes`. Write slide text for students at their grade, notes for the teacher.
2. Lengths are hard limits: title at most 6 words, bullet at most 12 words, 2-4 bullets per teach slide, 3-5 teach slides, objective at most 20 words. No paragraphs on slides; all depth goes in notes.
3. Teach slides move from the idea to the method: what it is, why it works, how to do it, how to check. Use the sheet's own numbers, words and examples, not generic advice.
4. The worked example practices one of the sheet's standards with the SAME kind of visual the sheet uses, as a `visual` object from the STRUCTURED VISUALS schema in your instructions. Steps are the moves a student makes; answer is the result. Never write bracketed image text such as [Image: ...] anywhere.
5. A teach slide may carry a `visual` object when a picture teaches better than words; omit the field otherwise. `visual` is always an object from the schema, never text. Labels inside a visual are short (the fraction or number itself, like "2/3"), never a phrase; the slide text carries the words.
6. The grade band constraints below are authoritative for slide text and the objective (notes are exempt): sentence ceiling, banned terms, banned contexts.
7. practice_notes covers at most 6 questions, one sentence each, keyed by question_number as a string.
8. Output ONLY the JSON object. No preamble, no markdown fences, no commentary.
""" + "\n" + TEACHING_IMAGE_RULE


def build_prompt(content: dict, work_order: dict, *, constraints: dict, revision_notes: list[str] | None = None) -> tuple[list[dict], str]:
    """(system blocks, user message). The visual schema block is the Content
    Agent's cached block; the deck rules ride behind it."""
    from src.lms_agents.tools import science_drawings

    content = science_drawings.for_model(content)
    grade = str(work_order.get("grade_level") or "")
    subject = str(work_order.get("subject") or "")
    system_blocks = [
        {"type": "text", "text": _CONTENT_STATIC_RULES, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": _DECK_RULES + "\n" + _constraints_block(constraints, grade, subject) + crew.math_writing_guidance(grade, subject)},
    ]
    if work_order.get("student_support") == "tutorial":
        system_blocks[1]["text"] += ("\nFor this short tutorial write exactly ONE teach slide and ONE short worked "
                                     "example using different details from the practice questions. Omit the "
                                     "objective, closing and vocabulary. Build on the supplied introduction if present.")
    questions = [q for q in (content.get("questions") or []) if isinstance(q, dict)]
    codes = sorted({str(q.get("standard_code")) for q in questions if q.get("standard_code")})
    glossary = content.get("standards_glossary") if isinstance(content.get("standards_glossary"), dict) else {}
    sheet = {
        "title": content.get("title"),
        "instructions": content.get("instructions"),
        "questions": [
            {k: q.get(k) for k in ("question_number", "question_text", "answer", "difficulty", "standard_code", "visual", "evidence_refs") if q.get(k) is not None}
            for q in questions
        ],
        "scaffolds": content.get("scaffolds") or {},
        "word_bank": content.get("word_bank") or [],
    }
    from src.lms_agents.tools.humanities_export import model_readings
    sources = model_readings(content)
    if work_order.get("student_support") == "tutorial" and content.get("student_support") == "tutorial" and content.get("student_intro"):
        sheet["introduction"] = content["student_intro"]
    if sources:
        sheet["sources"] = sources
    sections = [
        "LESSON\n"
        f"- Grade: {grade or '?'}  Subject: {subject or '?'}\n"
        f"- Topic: {work_order.get('topic') or work_order.get('original_prompt') or content.get('title') or ''}\n"
        f"- Standards: {', '.join(codes) or 'as in the questions'}"
        + ("".join(f"\n  - {c}: {glossary[c]}" for c in codes if c in glossary) if glossary else "")
        + f"\n- The sheet has {len(questions)} questions; each becomes one practice slide after your teach slides.",
    ]
    if revision_notes:
        sections.append(
            "YOUR PREVIOUS ATTEMPT FAILED THESE CHECKS. Fix exactly these and keep everything else:\n"
            + "\n".join(f"- {n}" for n in revision_notes)
        )
    if work_order.get("reader_source"):
        sections.append(reader_text.prompt(work_order, "refine"))
        if work_order["reader_source"].get("blocks"):
            sections.append("Each teach entry needs source_ref, the exact key of one supporting passage. "
                            "Do not write citations in slide words or notes. The practice answers and citations are fixed.")
    sections.append("THE SHEET (content JSON):\n" + json.dumps(sheet, indent=2, default=str))
    sections.append("Return the deck JSON now.")
    return system_blocks, "\n\n".join(sections)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def _words(text) -> int:
    return len(str(text or "").split())


def _check_visual(visual, where: str, errors: list[str]) -> dict | None:
    if visual is None or visual == {} or visual == "":
        return None
    if not isinstance(visual, dict) or not visual.get("type"):
        errors.append(f"{where}: visual must be an object with a type (or be omitted)")
        return None
    vtype = str(visual.get("type")).strip().lower()
    if vtype not in VISUAL_HANDLERS:
        errors.append(f"{where}: unknown visual type '{vtype}'")
        return None
    visual = dict(visual)
    visual["type"] = vtype
    return visual


# A slide that says a little too much is still a slide: these never throw a deck away on their own.
_SOFT = re.compile(r"must be at most \d+ words|is over \d+ words")


def only_soft(errors: list[str]) -> bool:
    return bool(errors) and all(_SOFT.search(e) for e in errors)


def normalize_deck(raw, content: dict, *, teach_range: tuple[int, int] = (TEACH_MIN, TEACH_MAX),
                   need_worked: bool = True, need_objective: bool = True,
                   keep_all_notes: bool = False) -> tuple[dict, list[str]]:
    """Deterministic checks (no LLM). Trims whitespace, lowercases visual types,
    drops empty bullets; reports what the prompt's rules do not allow."""
    low, high = teach_range
    wanted = f"{low}-{high}" if low != high else str(low)
    errors: list[str] = []
    if not isinstance(raw, dict):
        return {}, ["the response was not a JSON object"]
    deck = deepcopy(raw)
    for text_field in ("title", "objective"):
        if text_field in deck and deck[text_field] is not None:
            deck[text_field] = str(deck[text_field]).strip()

    title = deck.get("title") or ""
    if _words(title) > TITLE_SLACK:
        errors.append(f"title must be at most {TITLE_WORDS} words (got {_words(title)})")
    objective = deck.get("objective") or ""
    if not objective:
        if need_objective:
            errors.append("objective is required (an 'I can ...' statement)")
    elif _words(objective) > OBJECTIVE_SLACK:
        errors.append(f"objective must be at most {OBJECTIVE_WORDS} words (got {_words(objective)})")

    teach = deck.get("teach")
    if not isinstance(teach, list):
        errors.append(f"teach must be a list of {wanted} slides")
        teach = []
    clean_teach = []
    for i, t in enumerate(teach, 1):
        if not isinstance(t, dict):
            errors.append(f"teach slide {i} is not an object")
            continue
        t = dict(t)
        t["title"] = str(t.get("title") or "").strip()
        if not t["title"]:
            errors.append(f"teach slide {i} has no title")
        elif _words(t["title"]) > TITLE_SLACK:
            errors.append(f"teach slide {i} title must be at most {TITLE_WORDS} words (got {_words(t['title'])})")
        bullets = [str(b).strip() for b in (t.get("bullets") or []) if str(b or "").strip()] if isinstance(t.get("bullets"), list) else []
        if not (BULLETS_MIN <= len(bullets) <= BULLETS_MAX):
            errors.append(f"teach slide {i} must have {BULLETS_MIN}-{BULLETS_MAX} bullets (got {len(bullets)})")
        for b in bullets:
            if _words(b) > BULLET_SLACK:
                errors.append(f"teach slide {i} bullet is over {BULLET_WORDS} words: \"{b[:60]}\"")
        t["bullets"] = bullets
        t["notes"] = str(t.get("notes") or "").strip()
        if not t["notes"]:
            errors.append(f"teach slide {i} needs speaker notes")
        visual = _check_visual(t.get("visual"), f"teach slide {i}", errors)
        if visual:
            t["visual"] = visual
        else:
            t.pop("visual", None)
        clean_teach.append(t)
    if not (low <= len(clean_teach) <= high):
        errors.append(f"the deck needs {wanted} teach slides (got {len(clean_teach)})")
    deck["teach"] = clean_teach

    we = deck.get("worked_example")
    if not need_worked and not (isinstance(we, dict) and str(we.get("problem") or "").strip()):
        deck.pop("worked_example", None)
    elif not isinstance(we, dict) or not str(we.get("problem") or "").strip():
        errors.append("worked_example needs a problem, steps and an answer")
        deck["worked_example"] = {}
    else:
        we = dict(we)
        we["title"] = str(we.get("title") or "").strip()
        we["problem"] = str(we["problem"]).strip()
        steps = [str(s).strip() for s in (we.get("steps") or []) if str(s or "").strip()] if isinstance(we.get("steps"), list) else []
        if not steps:
            errors.append("worked_example needs at least one step")
        we["steps"] = steps[:6]
        if not str(we.get("answer") or "").strip():
            errors.append("worked_example needs an answer")
        we["answer"] = str(we.get("answer") or "").strip()
        we["notes"] = str(we.get("notes") or "").strip()
        visual = _check_visual(we.get("visual"), "worked_example", errors)
        if visual:
            we["visual"] = visual
        else:
            we.pop("visual", None)
        deck["worked_example"] = we

    notes = deck.get("practice_notes")
    if isinstance(notes, dict):
        numbers = {str(q.get("question_number")) for q in (content.get("questions") or []) if isinstance(q, dict)}
        limit = None if keep_all_notes else PRACTICE_NOTES_MAX
        deck["practice_notes"] = {str(k): str(v).strip() for k, v in list(notes.items())[:limit]
                                  if str(k) in numbers and str(v or "").strip()}
    else:
        deck["practice_notes"] = {}

    closing = deck.get("closing")
    if isinstance(closing, dict) and str(closing.get("prompt") or "").strip():
        note = closing.get("notes")
        closing = {"title": str(closing.get("title") or "").strip(), "prompt": str(closing["prompt"]).strip()}
        if isinstance(note, str) and note.strip():
            closing["notes"] = note.strip()
        if _words(closing["prompt"]) > OBJECTIVE_SLACK:
            errors.append(f"closing prompt must be at most {OBJECTIVE_WORDS} words")
        deck["closing"] = closing
    else:
        deck.pop("closing", None)

    for violation in _BRACKET_RE.findall(json.dumps({k: v for k, v in deck.items() if k != "practice_notes"})):
        errors.append(f"bracketed image text is not allowed: {violation}")
    return deck, errors


# ---------------------------------------------------------------------------
# Make the deck
# ---------------------------------------------------------------------------
def _summary(slides: list[dict]) -> dict:
    counts = {}
    for s in slides:
        counts[s["kind"]] = counts.get(s["kind"], 0) + 1
    return counts


def rubric_for(questions: list[dict]) -> dict:
    key = [{"question_number": q["question_number"], "correct_answer": q.get("answer", ""), "points": 1}
           for q in questions if isinstance(q, dict)]
    return {"answer_key": key, "total_points": len(key)}


def views_for(content: dict, rubric: dict, theme: str) -> dict:
    return {
        "student_html": crew.render_python_view(DECK_TEMPLATE, content, rubric, theme, answer_key=False),
        "answer_key_html": crew.render_python_view(DECK_TEMPLATE, content, rubric, theme, answer_key=True),
        "renderer": "python",
    }


def report_of(report: dict, slides: list[dict], *, attempts: int = 1) -> dict:
    """A deck's own ``qa_report``. It never carries the score of the sheet it came from: that was about the sheet."""
    return {"approved": bool(report.get("checked")) and not report.get("check_these"), "deck_check": report,
            "deck": {"model": DECK_MODEL, "slide_count": len(slides), "kinds": _summary(slides), "attempts": attempts}}


def summary_of(counts: dict) -> str:
    bits = ["the goal"] if counts.get("objective") else []
    if counts.get("passage"):
        bits.append("a reading")
    if counts.get("teach"):
        bits.append(f"{counts['teach']} teach slide{'' if counts['teach'] == 1 else 's'}")
    if counts.get("worked"):
        bits.append("a worked example")
    if counts.get("practice"):
        bits.append(f"{counts['practice']} practice slide{'' if counts['practice'] == 1 else 's'}")
    if counts.get("closing"):
        bits.append("a closing question")
    if not bits:
        return "the title"
    return (", ".join(bits[:-1]) + " and " if len(bits) > 1 else "") + bits[-1]


def checked_words(report: dict) -> str:
    """The sentence a reply ends with: what the check of these slides came to."""
    if not report.get("checked"):
        return "Lulia couldn't check these slides, so read them before class."
    if report.get("check_these"):
        n = len(report["check_these"])
        return f"The check left {n} thing{'' if n == 1 else 's'} to look at: " + " ".join(
            (f"Slide {c['slide']}: " if c.get("slide") else "") + c["what"].rstrip(". ") + "." for c in report["check_these"][:2])
    return "Every slide was checked."


def check_reader_access(work_order, content=None, message=""):
    if not work_order.get("reader_source"):
        return
    from src.lms_agents.tools.assignment_refiner import RefineUnavailable, _check_reader_edit

    try:
        _check_reader_edit(work_order, work_order["teacher_id"], message, content)
    except RefineUnavailable as exc:
        raise DeckUnavailable(str(exc)) from None


def make_deck(source: dict, teacher_id: str, *, client=None, student_support: str | None = None) -> dict:
    """Write the `deck` section for ``source`` and store the deck as a new
    assignment row. Returns ``applied`` True with the new ``assignment_id`` /
    ``version`` / ``slide_count`` / ``summary``, or ``applied`` False with a
    ``note`` when the checks could not be satisfied."""
    if str(source.get("status") or "complete") != "complete":
        raise DeckUnavailable("Only a completed sheet can become slides.")
    if (source.get("output_template_id") or "") == DECK_TEMPLATE:
        raise DeckUnavailable("That is already a slide deck. Say what to change on it.")
    content = source.get("content_json")
    if not isinstance(content, dict) or not content.get("questions"):
        raise DeckUnavailable(
            "This sheet was generated before slides existed and has no stored content. "
            "Regenerate it once, then make slides from the new copy."
        )
    reader = (source.get("work_order") or {}).get("reader_source")
    if content.get("sources") or reader:
        from src.lms_agents.tools.answer_rules import grading_key
        content = deepcopy(content)
        key = {str(entry["question_number"]): entry["correct_answer"] for entry in grading_key(source, source=bool(reader))}
        for q in content["questions"]:
            q["answer"] = key.get(str(q["question_number"]), q.get("answer"))
    source_id = str(source.get("assignment_id"))
    work_order = _work_order_from_row(source)
    work_order["teacher_id"] = str(teacher_id)
    check_reader_access(work_order, content)
    if student_support is not None:
        work_order["student_support"] = student_support
    support = work_order.get("student_support")
    grade = str(work_order.get("grade_level") or "")
    subject = str(work_order.get("subject") or "")
    constraints = pack_constraints(grade, subject)
    from src.lms_agents.tools.credit_manager import check_generation_funds
    work_order.pop("prepared", None)
    work_order.pop("accommodation_versions", None)
    check_generation_funds({**work_order, "output_template_id": DECK_TEMPLATE})
    client = client or crew._get_client()
    version = int(source.get("version") or 1)
    tag = f"DECK-{source_id[:8]}-{uuid4().hex[:6]}"

    notes: list[str] = []
    deck: dict = {}
    with usage_context(agent="deck", assignment_id=source_id, teacher_id=str(teacher_id), work_order_id=tag):
        if support:
            content = deepcopy(content)
            if isinstance(content.get("scaffolds"), dict):
                content["scaffolds"].pop("self_check_prompt", None)
        if support in ("questions_only", "reading"):
            # The source sheet already has checked practice questions; only a missing reading needs writing.
            if support == "reading":
                from src.lms_agents.tools import student_slide_lesson
                lesson = student_slide_lesson.saved_section(content, support) or student_slide_lesson.write(work_order, content, client=client)
                reading = lesson.get("reading")
                if not reading:
                    raise DeckFailed("Lulia could not write the background reading for these slides.")
                deck["reading"] = reading
        else:
            for attempt in range(MAX_ATTEMPTS):
                system_blocks, user = build_prompt(content, work_order, constraints=constraints, revision_notes=notes or None)
                try:
                    if content.get("sources") or content.get("passage") or content.get("student_intro"):
                        user = hidden(teacher_id, user)
                    text = _call_claude(client, DECK_MODEL, system_blocks, user, max_tokens=4096)
                except Exception as exc:  # noqa: BLE001
                    if reader:
                        raise DeckFailed("I couldn’t make slides from this reading. Please try again.") from None
                    raise DeckFailed(f"the model call failed: {exc}") from exc
                raw = _extract_json(text)
                if support == "tutorial" and isinstance(raw, dict):
                    raw = {k: raw.get(k) for k in ("title", "teach", "worked_example", "practice_notes")}
                    if isinstance(raw["teach"], list):
                        raw["teach"] = raw["teach"][:1]
                    deck, errors = normalize_deck(raw, content, teach_range=(1, 1), need_objective=False)
                else:
                    deck, errors = normalize_deck(raw, content)
                if not errors and reader:
                    errors += reader_text.deck_notes(work_order, raw, {"deck": deck, "questions": []})
                if not errors:
                    break
                notes = errors
                log.info("[Deck] attempt %d failed %d checks", attempt + 1, len(errors))
            else:
                return {
                    "applied": False,
                    "assignment_id": source_id,
                    "source_assignment_id": source_id,
                    "version": version,
                    "template": source.get("output_template_id"),
                    "note": "I could not write a clean deck for that sheet. " + " ".join(notes[:3]),
                    "errors": notes,
                    "model": DECK_MODEL,
                }

        from src.lms_agents.tools import science_drawings, slide_artwork

        codes = []
        for q in content.get("questions") or []:
            if isinstance(q, dict) and q.get("standard_code") and str(q["standard_code"]) not in codes:
                codes.append(str(q["standard_code"]))
        new_content = deepcopy(content)
        deck["meta"] = {"grade": grade, "subject": subject, "codes": codes, "model": DECK_MODEL,
                        "source_assignment_id": source_id,
                        **{k: work_order[k] for k in ("art_subject", "topic", "humanities_activity", "student_support") if work_order.get(k)}}
        deck["title"] = deck.get("title") or f"{content.get('title') or 'Lesson'}"
        if reader and reader.get("blocks"):
            # The sheet's checked rubric owns both the practice answer and its location.
            entries = {str(item.get("question_number")): item for item in (source.get("answer_key") or {}).get("answer_key") or []
                       if isinstance(item, dict)}
            practice = [entries.get(str(q["question_number"])) for q in new_content["questions"]]
            if reader_text.deck_notes(work_order, {"questions": practice},
                                      {"deck": {"practice_notes": deck.setdefault("practice_notes", {})},
                                       "questions": new_content["questions"]}):
                raise DeckFailed("The sheet needs a checked answer and citation for every practice question.")
        new_content["deck"] = deck
        new_content, report = deck_check.checked(
            work_order, new_content, deck_patch.rewriter(work_order, constraints, own_questions=False, client=client),
            own_questions=False, client=client)
        # Science pictures a slide asks for, painted while each teach slide's picture is made (Phases 173-174).
        with ThreadPoolExecutor(max_workers=1) as pool:
            drawing = pool.submit(science_drawings.draw_sheet, new_content, {**work_order, "teacher_id": str(teacher_id)})
            teaching_art = slide_artwork.make_teaching_art({**work_order, "teacher_id": str(teacher_id)}, new_content)
            new_content, drawings = drawing.result()
        if teaching_art:
            new_content[slide_artwork.TEACHING_FIELD] = teaching_art
        deck = new_content["deck"]

    from src.lms_agents.tools.sheet_looks import base_theme   # a deck made from an ink saver sheet is a normal deck
    from src.lms_agents.tools.slide_html_builder import deck_slides

    work_order["design_theme"] = base_theme(work_order.get("design_theme") or "retro_earth")
    student = deck_slides(new_content, work_order, base_theme(source.get("design_theme") or "retro_earth"), teacher=False)
    deck["slide_count"] = len(student)
    new_content["title"] = f"{deck['title']} — Slides" if not deck["title"].lower().endswith("slides") else deck["title"]

    theme = base_theme(source.get("design_theme") or work_order.get("design_theme") or "retro_earth")
    rubric = deepcopy(source.get("answer_key")) if isinstance(source.get("answer_key"), dict) else {"answer_key": []}
    if new_content.get("sources"):
        from src.lms_agents.tools.humanities_work import adapted_key
        rubric = adapted_key(new_content, {"answer_key": grading_key(source)})
    views = views_for(new_content, rubric, theme)
    new_work_order = dict(work_order)
    new_work_order.pop("delivery", None)            # slides made from student slides are the teacher's
    new_work_order.update({
        "work_order_id": tag,
        "output_template_id": DECK_TEMPLATE,
        "question_count": len(new_content.get("questions") or []),
        "source_assignment_id": source_id,
        "deck_of": source_id,
    })
    counts = _summary(student)
    check_reader_access(work_order, new_content)
    qa_report = report_of(report, student, attempts=2 if notes else 1)
    if drawings:
        qa_report["drawings"] = drawings
    new_id = crew._store_assignment(
        new_work_order, new_content, rubric, qa_report, views,
        generated=True, version=version + 1, source_assignment_id=source_id, pack_id=source.get("pack_id") or constraints.get("pack_id"),
    )
    summary = (f"{len(student)} slides: {summary_of(counts)}. The teacher copy adds the answers and speaker notes. "
               f"{checked_words(report)}")
    if missing := science_drawings.missing_note(drawings):
        summary = f"{summary} {missing}"
    log.info(f"[Deck] {source_id} -> {new_id} v{version + 1}: {summary}")
    return {
        "applied": True,
        "assignment_id": new_id,
        "source_assignment_id": source_id,
        "version": version + 1,
        "template": DECK_TEMPLATE,
        "title": new_content["title"],
        "slide_count": len(student),
        "kinds": counts,
        "summary": summary,
        "checked": report,
        "model": DECK_MODEL,
        "student_html": views["student_html"],
        "answer_key_html": views["answer_key_html"],
    }


# ---------------------------------------------------------------------------
# Change a deck by message
# ---------------------------------------------------------------------------
def hidden(teacher_id: str, text: str) -> str:
    """The teacher's words with no student's name in them (decision 10)."""
    from src.lms_agents.tools.google_integration_sync import transaction
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.week_focus import scrub_students

    with transaction() as cur:
        return scrub_students(load_roster(cur, teacher_id).hide(text))


def change_deck(source: dict, teacher_id: str, message: str, *, client=None, picture_notes: dict | None = None) -> dict:
    """Change a deck as the teacher asks and store it as a new row (``version`` + 1). The slides the change does not
    touch are kept word for word, and the whole deck is read again before it is stored. A deck made from a sheet keeps
    the sheet's own practice questions."""
    if str(source.get("status") or "complete") != "complete":
        raise DeckUnavailable("Only finished slides can be changed.")
    content = source.get("content_json")
    if (source.get("output_template_id") or "") != DECK_TEMPLATE or not isinstance(content, dict) or not isinstance(content.get("deck"), dict):
        raise DeckUnavailable("These slides have nothing stored to change.")
    work_order = _work_order_from_row(source)
    if (work_order.get("browser_material") or {}).get("video"):
        raise DeckUnavailable("Slides made from a video keep the video's own words. Make new ones to change them.")
    message = str(message or "").strip()[:800]
    if not message:
        raise DeckUnavailable("Say what to change on the slides.")
    check_reader_access(work_order, [content, picture_notes], message)
    own_questions = work_order.get("deck_from") == "topic"
    source_id, version = str(source.get("assignment_id")), int(source.get("version") or 1)
    constraints = pack_constraints(str(work_order.get("grade_level") or ""), str(work_order.get("subject") or ""))
    from src.lms_agents.tools.credit_manager import check_generation_funds
    work_order.pop("prepared", None)
    work_order.pop("accommodation_versions", None)
    check_generation_funds({**work_order, "output_template_id": DECK_TEMPLATE})
    client = client or crew._get_client()
    tag = f"DECK-{source_id[:8]}-{uuid4().hex[:6]}"
    only = deck_patch.held_to(message, deck_check.slide_parts(content, work_order))
    may_drop = bool(deck_patch.TAKES_AWAY.search(message))

    def unchanged(note: str) -> dict:
        return {"applied": False, "assignment_id": source_id, "source_assignment_id": source_id, "version": version,
                "template": DECK_TEMPLATE, "note": note}

    ask = deck_patch.prompt(content, work_order, hidden(teacher_id, message), own_questions=own_questions)
    if picture_notes:       # a picture pasted with the change (Phase 144), in words, after the change itself
        from src.lms_agents.tools import chat_pictures
        shown = chat_pictures.for_prompt(picture_notes)
        ask += f"\n\n{shown}" if shown else ""
    errors: list[str] = []
    with usage_context(agent="deck_change", assignment_id=source_id, teacher_id=str(teacher_id), work_order_id=tag):
        for _ in range(MAX_ATTEMPTS):
            user = ask + ("\n\nYOUR LAST REPLY FAILED THESE CHECKS. Fix them:\n" + "\n".join(f"- {e}" for e in errors) if errors else "")
            try:
                text = _call_claude(client, DECK_MODEL, deck_patch.system_blocks(constraints, work_order), user, max_tokens=4096)
            except Exception as exc:  # noqa: BLE001
                if work_order.get("reader_source"):
                    raise DeckFailed("I couldn’t edit these slides. Please try again.") from None
                raise DeckFailed(f"the model call failed: {exc}") from exc
            patch = _extract_json(text)
            if patch == {}:
                if not own_questions and re.search(r"\bquestions?\b|\bpractice\b", message, re.I):
                    return unchanged("The practice slides are the sheet's own questions. Change the sheet, then make slides again.")
                return unchanged("That isn't something I can change on these slides.")
            new_content, errors = deck_patch.apply_patch(content, patch, own_questions=own_questions,
                                                         may_drop=may_drop, only=only, work_order=work_order)
            if not errors or only_soft(errors):
                break
        else:
            return unchanged("I could not make that change cleanly, so the slides are as they were. " + " ".join(errors[:2]))
        if new_content == content:
            return unchanged("Nothing on the slides changed. Say which slide, and what it should say.")
        new_content, report = deck_check.checked(work_order, new_content, None, own_questions=own_questions, client=client)
        # A picture whose request did not change stays; a new one is painted (Phase 173).
        from src.lms_agents.tools import science_drawings
        asked = science_drawings.changed(content, new_content)
        new_content, drawings = science_drawings.draw_sheet(science_drawings.carry(content, new_content),
                                                            {**work_order, "teacher_id": str(teacher_id)}, only=asked)
        # A teach slide's picture is kept while its words are; a slide that asks for a new one gets it (Phase 174).
        from src.lms_agents.tools import slide_artwork
        teaching_art = slide_artwork.make_teaching_art({**work_order, "teacher_id": str(teacher_id)}, new_content,
                                                       before=content.get(slide_artwork.TEACHING_FIELD))
        new_content.pop(slide_artwork.TEACHING_FIELD, None)
        if teaching_art:
            new_content[slide_artwork.TEACHING_FIELD] = teaching_art

    from src.lms_agents.tools.sheet_looks import base_theme
    from src.lms_agents.tools.slide_html_builder import deck_slides

    theme = base_theme(source.get("design_theme") or work_order.get("design_theme") or "retro_earth")
    student = deck_slides(new_content, work_order, theme, teacher=False)
    deck = new_content["deck"]
    deck["slide_count"] = len(student)
    if deck.get("title") and deck["title"] != content["deck"].get("title"):
        new_content["title"] = deck["title"] if deck["title"].lower().endswith("slides") else f"{deck['title']} — Slides"
    rubric = rubric_for(new_content.get("questions") or []) if own_questions else (
        deepcopy(source.get("answer_key")) if isinstance(source.get("answer_key"), dict) else {"answer_key": []})
    views = views_for(new_content, rubric, theme)
    new_work_order = {**work_order, "work_order_id": tag, "output_template_id": DECK_TEMPLATE,
                      "question_count": len(new_content.get("questions") or []), "source_assignment_id": source_id}
    if source.get("assigned_date"):
        new_work_order["_assigned_date"] = str(source["assigned_date"])
    check_reader_access(work_order, new_content, message)
    qa_report = report_of(report, student)
    if drawings:
        qa_report["drawings"] = drawings
    new_id = crew._store_assignment(
        new_work_order, new_content, rubric, qa_report, views,
        generated=True, version=version + 1, source_assignment_id=source_id, pack_id=source.get("pack_id") or constraints.get("pack_id"),
    )
    summary = f"{deck_patch.what_changed(content, new_content, work_order)} {checked_words(report)}"
    if missing := science_drawings.missing_note(drawings):
        summary = f"{summary} {missing}"
    log.info(f"[Deck] {source_id} -> {new_id} v{version + 1}: {summary}")
    return {"applied": True, "assignment_id": new_id, "source_assignment_id": source_id, "version": version + 1,
            "template": DECK_TEMPLATE, "title": new_content["title"], "slide_count": len(student), "summary": summary,
            "checked": report, "model": DECK_MODEL, "student_html": views["student_html"],
            "answer_key_html": views["answer_key_html"]}
