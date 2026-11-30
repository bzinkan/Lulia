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
"""
from __future__ import annotations

import json
import logging
import re
from copy import deepcopy
from uuid import uuid4

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.crews.assignment_crew import SONNET, _CONTENT_STATIC_RULES, _call_claude, _extract_json
from src.lms_agents.tools.assignment_refiner import _constraints_block, _work_order_from_row, pack_constraints
from src.lms_agents.tools.llm_usage import usage_context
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
  "closing": {"title": "at most 6 words", "prompt": "one exit question students answer, at most 20 words"}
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
"""


def build_prompt(content: dict, work_order: dict, *, constraints: dict, revision_notes: list[str] | None = None) -> tuple[list[dict], str]:
    """(system blocks, user message). The visual schema block is the Content
    Agent's cached block; the deck rules ride behind it."""
    grade = str(work_order.get("grade_level") or "")
    subject = str(work_order.get("subject") or "")
    system_blocks = [
        {"type": "text", "text": _CONTENT_STATIC_RULES, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": _DECK_RULES + "\n" + _constraints_block(constraints, grade, subject)},
    ]
    questions = [q for q in (content.get("questions") or []) if isinstance(q, dict)]
    codes = sorted({str(q.get("standard_code")) for q in questions if q.get("standard_code")})
    glossary = content.get("standards_glossary") if isinstance(content.get("standards_glossary"), dict) else {}
    sheet = {
        "title": content.get("title"),
        "instructions": content.get("instructions"),
        "questions": [
            {k: q.get(k) for k in ("question_number", "question_text", "answer", "difficulty", "standard_code", "visual") if q.get(k) is not None}
            for q in questions
        ],
        "scaffolds": content.get("scaffolds") or {},
        "word_bank": content.get("word_bank") or [],
    }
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


def normalize_deck(raw, content: dict) -> tuple[dict, list[str]]:
    """Deterministic checks (no LLM). Trims whitespace, lowercases visual types,
    drops empty bullets; reports what the prompt's rules do not allow."""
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
        errors.append("objective is required (an 'I can ...' statement)")
    elif _words(objective) > OBJECTIVE_SLACK:
        errors.append(f"objective must be at most {OBJECTIVE_WORDS} words (got {_words(objective)})")

    teach = deck.get("teach")
    if not isinstance(teach, list):
        errors.append("teach must be a list of 3-5 slides")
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
    if clean_teach and not (TEACH_MIN <= len(clean_teach) <= TEACH_MAX):
        errors.append(f"the deck needs {TEACH_MIN}-{TEACH_MAX} teach slides (got {len(clean_teach)})")
    elif not clean_teach:
        errors.append(f"the deck needs {TEACH_MIN}-{TEACH_MAX} teach slides (got 0)")
    deck["teach"] = clean_teach

    we = deck.get("worked_example")
    if not isinstance(we, dict) or not str(we.get("problem") or "").strip():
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
        deck["practice_notes"] = {str(k): str(v).strip() for k, v in list(notes.items())[:PRACTICE_NOTES_MAX]
                                  if str(k) in numbers and str(v or "").strip()}
    else:
        deck["practice_notes"] = {}

    closing = deck.get("closing")
    if isinstance(closing, dict) and str(closing.get("prompt") or "").strip():
        closing = {"title": str(closing.get("title") or "").strip(), "prompt": str(closing["prompt"]).strip()}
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


def make_deck(source: dict, teacher_id: str, *, client=None) -> dict:
    """Write the `deck` section for ``source`` and store the deck as a new
    assignment row. Returns ``applied`` True with the new ``assignment_id`` /
    ``version`` / ``slide_count`` / ``summary``, or ``applied`` False with a
    ``note`` when the checks could not be satisfied."""
    if str(source.get("status") or "complete") != "complete":
        raise DeckUnavailable("Only a completed sheet can become slides.")
    if (source.get("output_template_id") or "") == DECK_TEMPLATE:
        raise DeckUnavailable("That is already a slide deck. Change the sheet it came from, then make slides again.")
    content = source.get("content_json")
    if not isinstance(content, dict) or not content.get("questions"):
        raise DeckUnavailable(
            "This sheet was generated before slides existed and has no stored content. "
            "Regenerate it once, then make slides from the new copy."
        )
    source_id = str(source.get("assignment_id"))
    work_order = _work_order_from_row(source)
    grade = str(work_order.get("grade_level") or "")
    subject = str(work_order.get("subject") or "")
    constraints = pack_constraints(grade, subject)
    client = client or crew._get_client()
    version = int(source.get("version") or 1)
    tag = f"DECK-{source_id[:8]}-{uuid4().hex[:6]}"

    notes: list[str] = []
    deck: dict = {}
    with usage_context(agent="deck", assignment_id=source_id, teacher_id=str(teacher_id), work_order_id=tag):
        for attempt in range(MAX_ATTEMPTS):
            system_blocks, user = build_prompt(content, work_order, constraints=constraints, revision_notes=notes or None)
            try:
                text = _call_claude(client, DECK_MODEL, system_blocks, user, max_tokens=4096)
            except Exception as exc:  # noqa: BLE001
                raise DeckFailed(f"the model call failed: {exc}") from exc
            deck, errors = normalize_deck(_extract_json(text), content)
            if not errors:
                break
            notes = errors
            log.info(f"[Deck] attempt {attempt + 1} failed checks: {errors}")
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

    from src.lms_agents.tools.slide_html_builder import deck_slides

    codes = []
    for q in content.get("questions") or []:
        if isinstance(q, dict) and q.get("standard_code") and str(q["standard_code"]) not in codes:
            codes.append(str(q["standard_code"]))
    new_content = deepcopy(content)
    deck["meta"] = {"grade": grade, "subject": subject, "codes": codes, "model": DECK_MODEL,
                    "source_assignment_id": source_id}
    deck["title"] = deck.get("title") or f"{content.get('title') or 'Lesson'}"
    new_content["deck"] = deck
    from src.lms_agents.tools import slide_artwork
    if cover := slide_artwork.make_cover_art(teacher_id, deck["title"]):
        new_content[slide_artwork.FIELD] = cover
    from src.lms_agents.tools.sheet_looks import base_theme   # a deck made from an ink saver sheet is a normal deck
    work_order["design_theme"] = base_theme(work_order.get("design_theme") or "retro_earth")
    student = deck_slides(new_content, work_order, base_theme(source.get("design_theme") or "retro_earth"), teacher=False)
    deck["slide_count"] = len(student)
    new_content["deck"] = deck
    new_content["title"] = f"{deck['title']} — Slides" if not deck["title"].lower().endswith("slides") else deck["title"]

    theme = base_theme(source.get("design_theme") or work_order.get("design_theme") or "retro_earth")
    rubric = deepcopy(source.get("answer_key")) if isinstance(source.get("answer_key"), dict) else {"answer_key": []}
    views = {
        "student_html": crew.render_python_view(DECK_TEMPLATE, new_content, rubric, theme, answer_key=False),
        "answer_key_html": crew.render_python_view(DECK_TEMPLATE, new_content, rubric, theme, answer_key=True),
        "renderer": "python",
    }
    new_work_order = dict(work_order)
    new_work_order.update({
        "work_order_id": tag,
        "output_template_id": DECK_TEMPLATE,
        "question_count": len(new_content.get("questions") or []),
        "source_assignment_id": source_id,
        "deck_of": source_id,
    })
    counts = _summary(student)
    qa_report = dict(source.get("qa_report") or {}) if isinstance(source.get("qa_report"), dict) else {}
    qa_report["deck"] = {"model": DECK_MODEL, "slide_count": len(student), "kinds": counts, "attempts": len(notes) and 2 or 1}
    new_id = crew._store_assignment(
        new_work_order, new_content, rubric, qa_report, views,
        version=version + 1, source_assignment_id=source_id, pack_id=source.get("pack_id") or constraints.get("pack_id"),
    )
    summary = (
        f"{len(student)} slides: the goal, {counts.get('teach', 0)} teach slides, a worked example and "
        f"{counts.get('practice', 0)} practice slides" + (", plus a closing question" if counts.get("closing") else "")
        + ". The teacher copy adds the answers and speaker notes."
    )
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
        "model": DECK_MODEL,
        "student_html": views["student_html"],
        "answer_key_html": views["answer_key_html"],
    }
