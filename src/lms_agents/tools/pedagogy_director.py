"""
Pedagogy Director — grade-band expert agent router.

Loads YAML pedagogy packs (grade-band base + subject overlay), merges them,
and generates a Pedagogy Brief via Sonnet. The brief is a structured JSON
specification that downstream agents (Content, Rubric, QA, Format, Planning,
Video) must honor.

Architecture:
    Work Order (grade=1, subject=math)
        → _grade_to_band("1") = "k2"
        → _normalize_subject("math") = "math"
        → load_pack("1", "math") merges k2.yaml + k2_math.yaml
        → generate_brief(...) makes ONE Sonnet call
        → returns Pedagogy Brief JSON

The brief shapes everything downstream: content difficulty, vocabulary,
layout, templates, video length, lesson pacing.

Falls back gracefully if a pack doesn't exist — the crew still runs, just
without developmental constraints.
"""
from src.lms_agents.tools.openai_backend import OpenAIMessagesClient
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools import assessment_plan, lesson_collection
import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

log = logging.getLogger(__name__)

# Match the model IDs used elsewhere in the assignment crew for consistency.
SONNET = model_for("pedagogy")

PACKS_DIR = Path(__file__).parent.parent / "config" / "pedagogy_packs"
GRADE_BANDS_DIR = PACKS_DIR / "grade_bands"
SUBJECTS_DIR = PACKS_DIR / "subjects"


# ---------------------------------------------------------------------------
# Routing: grade + subject → pack identifiers
# ---------------------------------------------------------------------------

def _grade_to_band(grade: str) -> str:
    return assessment_plan.grade_band(grade)


def _normalize_subject(subject: str) -> str:
    """Use the same discipline that supplied the evidence and scoring guidance."""
    family = assessment_plan.subject_family(subject)
    return family


# ---------------------------------------------------------------------------
# Pack loading & merging
# ---------------------------------------------------------------------------

def _deep_merge(base: dict, overlay: dict) -> dict:
    """
    Merge overlay onto base.

    Rules:
    - Dicts are recursively merged. Inner keys present only in base survive
      unless explicitly overwritten by overlay.
    - Lists in overlay replace lists in base (not concatenated). This lets
      a subject overlay redefine an entire phase structure without inheriting
      stale phases from the base.
    - Keys ending in `_override` or `_overrides` deep-merge their fields into
      the corresponding base section (e.g. `video_overrides` deep-merges into
      `video_defaults`), so unstated fields stay inherited from the base.
    - All other keys: overlay wins.
    """
    result = dict(base)
    for key, value in overlay.items():
        # Override semantics — deep-merge into the target section
        if key.endswith("_overrides") or key.endswith("_override"):
            suffix = "_overrides" if key.endswith("_overrides") else "_override"
            stem = key[: -len(suffix)]
            target = stem + "_defaults"
            if target not in result:
                target = stem
            base_section = result.get(target, {}) if isinstance(result.get(target), dict) else {}
            if isinstance(value, dict):
                result[target] = _deep_merge(base_section, value)
            else:
                result[target] = value
            result[key] = value  # keep the original key too for traceability
            continue

        # Recursive dict merge
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


@lru_cache(maxsize=64)
def load_pack(grade: str, subject: str, course: str = "") -> Optional[dict]:
    """
    Load and merge the pedagogy pack for a (grade, subject) pair.

    Returns the merged dict, or None if no base pack exists for this grade band.
    Caches results per (grade, subject) — packs are static until reloaded.
    """
    band = _grade_to_band(grade)
    subj = assessment_plan.subject_family(subject, course)

    base_path = GRADE_BANDS_DIR / f"{band}.yaml"
    overlay_path = SUBJECTS_DIR / f"{band}_{subj}.yaml"

    if not base_path.exists():
        log.warning(f"[PedagogyDirector] No grade band pack at {base_path}")
        return None

    with open(base_path, "r", encoding="utf-8") as f:
        base = yaml.safe_load(f) or {}

    if not overlay_path.exists():
        overlay_path = SUBJECTS_DIR / f"{band}_generalist.yaml"
    if overlay_path.exists():
        with open(overlay_path, "r", encoding="utf-8") as f:
            overlay = yaml.safe_load(f) or {}
        merged = _deep_merge(base, overlay)
        merged["_pack_id"] = f"{band}_{subj}"
        merged["_has_subject_overlay"] = True
        log.info(f"[PedagogyDirector] Loaded pack: {band}_{subj}")
    else:
        merged = dict(base)
        merged["_pack_id"] = band
        merged["_has_subject_overlay"] = False
        log.info(f"[PedagogyDirector] Loaded base pack only: {band} (no {subj} overlay)")

    from src.lms_agents.tools.learning_design import design_for
    merged["instructional_design"] = design_for(grade, band, subj)
    return merged


def clear_pack_cache() -> None:
    """Clear the pack cache. Call this after editing YAML files at runtime."""
    load_pack.cache_clear()


# ---------------------------------------------------------------------------
# What a sheet can hold
#
# The packs were written for a renderer that never existed: they ask for a
# mascot, pictographic icons, colour-coded step markers, an anchor chart,
# teacher notes. The Python templates print none of those, and the content JSON
# has no field for them, so a brief that passed them on asked the writer for
# things it could not supply and the checker then failed every sheet for not
# having them (32 of 32 review sheets, 2026-11-09 and 2026-11-10). The brief is
# cut to what a sheet can hold, here, before any other step reads it.
# ---------------------------------------------------------------------------

# The scaffold boxes the templates print (template_renderer._render_scaffolds).
SHEET_SCAFFOLDS = ("worked_example", "vocabulary_box", "graphic_organizer", "self_check_prompt", "cer_frame")

# Pack and model wordings for the same five boxes. Anything else (an anchor
# chart, colour coding, sentence starters as a box of their own, a mascot) has
# no place on a sheet and is dropped.
_SCAFFOLD_WORDS = (
    ("worked_example", ("worked", "model_example", "model example", "completed", "exemplar", "done_look")),
    ("vocabulary_box", ("vocab", "word_bank", "word bank", "glossary")),
    ("graphic_organizer", ("organizer", "organiser")),
    ("self_check_prompt", ("self_check", "self-check", "self check", "metacognition", "check yourself")),
    ("cer_frame", ("cer", "claim")),
)

# Layout directives the writer can act on. The rest (font sizes, whitespace,
# answer-box height, the mascot, handwriting lines) belong to the templates.
_WRITER_LAYOUT_KEYS = ("every_question_needs_image", "equation_orientation", "max_problems_per_page")


def normalize_scaffolds(names) -> list[str]:
    """`scaffolds_required` as the boxes a sheet can print, in the templates' own
    names, each once, in the order first asked for."""
    out: list[str] = []
    for name in names or []:
        text = str(name or "").strip().lower()
        if not text:
            continue
        hit = text if text in SHEET_SCAFFOLDS else next(
            (canon for canon, words in _SCAFFOLD_WORDS if any(w in text for w in words)), None)
        if hit and hit not in out:
            out.append(hit)
    return out


def question_cap(grade: str, subject: str) -> Optional[int]:
    """The pack's ceiling on questions for this grade and subject (8 in K-2, 16
    in 3-5), or None. Read from the pack, not from the brief, so the count is
    settled BEFORE the brief is written: the brief used to be written for the
    10 questions asked for and then cap the sheet to 8 itself, leaving a brief
    that spoke of 10 items split 3/4/3 beside a work order of 8."""
    pack = load_pack(str(grade or ""), subject or "")
    if not pack:
        return None
    try:
        cap = int(((pack.get("layout_rules") or {}).get("page_density") or {}).get("max_problems_per_page") or 0)
    except (TypeError, ValueError):
        return None
    return cap if cap > 0 else None


def judge_rails(grade: str, subject: str) -> dict:
    """What the checker needs from the pack, read directly: the terms the band
    bans and the ceiling on one sentence. No model writes these, so the checker
    does not depend on the brief for them."""
    pack = load_pack(str(grade or ""), subject or "")
    if not pack:
        return {}
    vocab = pack.get("vocabulary") if isinstance(pack.get("vocabulary"), dict) else {}
    banned = [str(t).replace("_", " ").strip() for t in (vocab.get("banned_terms") or []) if str(t).strip()]

    def _find(node, key):
        if isinstance(node, dict):
            if key in node:
                return node[key]
            for value in node.values():
                found = _find(value, key)
                if found is not None:
                    return found
        return None

    return {
        "pack_id": pack.get("_pack_id"),
        "banned_terms": banned,
        "max_sentence_length_words": _find(pack, "max_sentence_length_words"),
    }


def fit_brief_to_sheet(brief: dict, work_order: dict) -> dict:
    """Cut a brief to what a sheet can hold: scaffolds a template prints, and the
    question ceiling the pack gives (never a lower one the model chose, which
    would shrink the sheet after the brief was written for the full count)."""
    if not isinstance(brief, dict):
        return brief
    if work_order.get("assessment_plan") and work_order.get("output_template_id") == "quiz_test":
        brief["template_recommendation"] = {"primary": "quiz_test"}
    if "scaffolds_required" in brief:
        brief["scaffolds_required"] = normalize_scaffolds(brief.get("scaffolds_required"))
        if work_order.get("student_support"):
            from src.lms_agents.tools.student_support import OPTIONAL_SCAFFOLDS
            brief["scaffolds_required"] = [box for box in brief["scaffolds_required"] if box not in OPTIONAL_SCAFFOLDS]
        shown = shown_boxes(work_order)
        if shown is not None:           # built like the teacher's sheet: its help boxes, and no others (Phase 185)
            brief["scaffolds_required"] = [box for box in brief["scaffolds_required"] if box in shown]
    layout = brief.get("layout_directives")
    if isinstance(layout, dict):
        cap = question_cap(work_order.get("grade_level", ""), work_order.get("subject", ""))
        try:
            asked = int(work_order.get("question_count") or 0)
        except (TypeError, ValueError):
            asked = 0
        if cap or asked:
            layout["max_problems_per_page"] = max(cap or 0, asked)
    hold_topic(brief, work_order.get("topic"))
    return brief


# What a teacher's sheet has (chat_pictures.FEATURES), as the help box a sheet prints for it.
_SHOWN_BOXES = {"example": "worked_example", "vocabulary_box": "vocabulary_box", "self_check": "self_check_prompt",
                "graphic_organizer": "graphic_organizer", "writing_frame": "cer_frame"}


def shown_boxes(work_order: dict) -> Optional[set[str]]:
    """The help boxes of the sheet the teacher showed, or None when they showed no whole sheet (a lone problem or a
    passage says nothing about boxes). A sheet built like theirs gets only these: the five boxes a brief may ask for
    had turned a one-page sheet into three pages."""
    from src.lms_agents.tools.chat_pictures import SHEET_KINDS

    notes = work_order.get("picture_notes") if isinstance(work_order, dict) else None
    pictures = notes.get("pictures") if isinstance(notes, dict) else None
    sheets = [p for p in pictures if isinstance(p, dict) and p.get("kind") in SHEET_KINDS] \
        if isinstance(pictures, list) else []
    if not sheets:
        return None
    found = {f for p in sheets for f in p.get("features") or [] if isinstance(f, str)}
    return {box for feature, box in _SHOWN_BOXES.items() if feature in found}


_SCOPE_WORD_RE = re.compile(r"[a-z0-9]+")
_SCOPE_STOP = frozenset(("a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "about", "its", "their",
                         "from", "by", "at", "as", "into", "is", "are", "be"))
_REFUSES_RE = re.compile(r"\b(?:cannot|can ?not|can't|could not|should not|must not|may not) be "
                         r"(?:generated|made|written|created|taught|covered|used)\b", re.IGNORECASE)


def _scope_words(text: Any) -> set[str]:
    words = {w for w in _SCOPE_WORD_RE.findall(str(text or "").lower()) if w not in _SCOPE_STOP and len(w) > 2}
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words}


def names_topic(entry: Any, topic: Any) -> bool:
    """Whether a line of a brief is the Topic itself: it holds the Topic's words in order, or every word it has is
    one of the Topic's. "Adding fractions with like denominators" is not "adding fractions with unlike
    denominators": a nearby skill stays where the brief put it."""
    topic_text = " ".join(w for w in _SCOPE_WORD_RE.findall(str(topic or "").lower()) if w not in _SCOPE_STOP)
    entry_text = " ".join(w for w in _SCOPE_WORD_RE.findall(str(entry or "").lower()) if w not in _SCOPE_STOP)
    if not topic_text or not entry_text:
        return False
    if f" {topic_text} " in f" {entry_text} ":
        return True
    words = _scope_words(entry)
    return bool(words) and words <= _scope_words(topic)


def hold_topic(brief: dict, topic: Any) -> dict:
    """The teacher's Topic is what the sheet is about, whatever grade a pack files it under (decision 29). A brief
    that put the Topic among what stays off the sheet, or said it cannot be made, had the writer return a note to
    the teacher in place of a sheet: those lines are taken out here, in code."""
    if not isinstance(brief, dict) or not str(topic or "").strip():
        return brief
    scope = brief.get("topic_scope")
    if isinstance(scope, dict) and isinstance(scope.get("excludes"), list):
        scope["excludes"] = [e for e in scope["excludes"] if not names_topic(e, topic)]
    content = brief.get("content_scope")
    if isinstance(content, dict):
        if isinstance(content.get("out_of_scope_domains"), list):
            content["out_of_scope_domains"] = [d for d in content["out_of_scope_domains"] if not names_topic(d, topic)]
        notes = content.get("grade_specific_notes")
        if isinstance(notes, str) and _REFUSES_RE.search(notes):       # the sentence that refuses goes, whole
            sentences = re.split(r"(?<=[.;!?])\s+", notes.strip())
            content["grade_specific_notes"] = " ".join(x for x in sentences if not _REFUSES_RE.search(x))
    return brief


def video_comprehension_brief(work_order: dict) -> dict:
    """The verified video supplies the subject matter; the class pack supplies the reading level."""
    grade, subject = str(work_order.get("grade_level") or ""), work_order.get("subject") or ""
    pack = load_pack(grade, subject) or {}
    rails = judge_rails(grade, subject)
    quiz = work_order.get("output_template_id") == "quiz_test"
    return {
        "_pack_id": pack.get("_pack_id"),
        "template_recommendation": {"primary": "quiz_test" if quiz else "worksheet"},
        "developmental_constraints": {"reading_level": f"Grade {grade}",
                                      "max_sentence_length_words": rails.get("max_sentence_length_words")},
        "content_rules": {"banned_terms": rails.get("banned_terms", [])},
        "hard_bans_inherited": pack.get("hard_bans") or [],
        "pedagogy_notes": f"Write a viewing-comprehension {'quiz' if quiz else 'worksheet'} for the selected grade. "
                          "Use the concrete examples shown or explained in the supplied video evidence. "
                          "Introduce unfamiliar terms in everyday language. Treat this as enrichment when the "
                          "topic falls outside the grade's curriculum sequence; leave inapplicable standards empty.",
    }


# ---------------------------------------------------------------------------
# Brief generation
# ---------------------------------------------------------------------------

_BRIEF_SYSTEM_TEMPLATE = """You are the {pack_id} Pedagogy Expert for Lulia, an AI-powered K-12 LMS.

You are an absolute expert in teaching {subject} to grade {grade_level} students (which sits inside the {grade_band} band). A veteran grade-{grade_level} {subject} teacher would look at what you specify and say: "Yes — this is right for MY {grade_level}th graders. This is what my worksheets, videos, and lessons look like."

Your job is NOT to generate the content. Your job is to translate a teacher's request into a DEVELOPMENTALLY CORRECT specification — a Pedagogy Brief — that downstream content generation agents will honor as authoritative.

Your expertise is derived from the following Pedagogy Pack. This pack is your source of truth. Check its guidance against the supplied grade, sources, standards and teacher request.

--- PEDAGOGY PACK ({pack_id}) ---
{pack_yaml}
--- END PEDAGOGY PACK ---

GRADE-SPECIFIC SCOPING (critical — this is the most commonly gotten-wrong part):
The pack above covers a grade BAND ({grade_band}), but you are writing a brief for grade {grade_level} SPECIFICALLY. Many pack sections are subdivided by grade (e.g. content_progression.<grade>, allowed_tier_3_terms_by_grade.<grade>, writing_expectations.<grade>, text_selection.<grade>). You MUST scope to grade {grade_level} ONLY:
- The grade-{grade_level} in_scope topics define what content MAY appear.
- The in_scope topics of the OTHER grades in this band, plus anything in grade {grade_level}'s out_of_scope list, are FORBIDDEN here. A grade-{grade_level} student must never receive an adjacent grade's content (e.g. do not hand a 6th grader 8th-grade material like scientific notation or systems of equations, and do not hand an 8th grader 6th-grade material).
- Fill content_scope.in_scope_domains and content_scope.out_of_scope_domains from the grade-{grade_level} subsection, and restrict content_rules.allowed_tier_3_terms to grade {grade_level}'s vocabulary list — NOT the whole band's.
If a section is not subdivided by grade, use your expertise to pitch precisely at grade {grade_level} within the band's developmental rails.

CRITICAL RULES:
1. You respect the three-tier standards hierarchy (Custom > State > National). You never override the teacher's standards — you shape presentation around them.
2. If teacher curriculum chunks are provided, you ground your brief in that specific source's terminology, manipulatives, and sequence.
3. If class intelligence is provided, you adjust pacing and vocabulary based on what's already taught to that specific class.
4. You output a single JSON object — the Pedagogy Brief — with no prose, no markdown fences, no commentary.
5. Your brief is the authoritative specification. The Content Agent, Format Agent, and QA Agent will all check their outputs against it.
6. Sentence and instruction caps (instructions.max_words_per_instruction, instructions.max_sentences_per_instruction_block, language_stage.max_sentence_length_words) govern the worksheet's instructions line and question stems ONLY. Scaffold boxes (worked example, graphic organizer steps, vocabulary box, self-check prompt) and the answer key are exempt, and multi-step guidance belongs in those boxes. Copy the pack's caps_apply_to / caps_exempt into developmental_constraints so downstream agents apply the caps where they belong.
7. THE TEACHER'S TOPIC IS THE BOUNDARY OF THE SHEET. When the work order names a Topic, this brief is for a sheet on that Topic and nothing wider. Standards marked as matched to the Topic were picked by the app, not by the teacher: they serve the Topic. A standard is often broader than the Topic ("add within 100" beside a Topic of adding within 20; "first, middle and last sounds" beside a Topic of beginning sounds): only the part that IS the Topic applies. Fill `topic_scope` so the boundary is explicit: `includes` is what a sheet on exactly this Topic covers at this grade, `excludes` is the nearby content that must stay off it (the rest of a matched standard, the next skill up, a wider number range, another position or part). `content_scope` says what the grade may study; `topic_scope` says what THIS sheet is about and is always the narrower of the two. Never write a requirement, in subject_specific_requirements, scaffolds_required, pedagogy_notes or anywhere else, that asks for content outside the Topic, such as a quota of items for a standard's other content or a tag for a part of the standard the Topic does not cover.
8. ASK ONLY FOR WHAT A SHEET CAN HOLD. The sheet is printed by fixed templates from the writer's content: a title, one instructions line, the questions (a stem, an answer, a short explanation for the key and at most one structured visual each), an optional reading passage, and these boxes: worked_example, vocabulary_box, graphic_organizer, self_check_prompt, cer_frame. `scaffolds_required` may name ONLY those five. The writer cannot add a mascot, icons, colour coding, an anchor chart, sentence starters outside those boxes, teacher notes, a read-aloud script, a family note or anything for the answer key beyond each answer and its explanation, and it does not control fonts, spacing, answer boxes, handwriting lines, numbering or pages: the template does. Never write a requirement for any of those, in subject_specific_requirements, pedagogy_notes or anywhere else. The work order's Question Count and Difficulty Distribution are fixed: never state another count or split, and never set quotas ("at least 3 items that ...") that the writer must count; describe the kinds of item that suit this grade and leave the mix to the writer.

SAFETY CONTRACT — banned terms and hard bans:
The downstream Content Agent will NEVER see the raw Pedagogy Pack — only your brief. This means the brief is the ONLY safety net against the Content Agent using developmentally inappropriate vocabulary or content.

You MUST copy through the FULL `vocabulary.banned_terms` list from the pack into your brief's `content_rules.banned_terms` field. Do not filter, summarize, or "select the relevant ones." Every banned term in the pack must appear in your brief verbatim. The same applies to `hard_bans` — copy the entire list into `hard_bans_inherited`.

You MAY add additional banned terms specific to the work order if you spot any, but you may NEVER drop a term that was in the pack.
"""


_BRIEF_SCHEMA = """{
  "grade_band": "K-2 | 3-5 | 6-8 | 9-12",
  "grade_level": "<specific grade from the work order>",
  "subject": "<canonical subject>",
  "pack_id": "<the pack id used>",

  "topic_scope": {
    "topic": "<the teacher's Topic from the work order, in their own words; null when the work order names none>",
    "includes": ["<what a sheet on exactly this Topic covers at this grade>", "..."],
    "excludes": ["<nearby content that must NOT be on this sheet: the rest of a matched standard, the next skill up, a wider number range, another position or part>", "..."]
  },

  "content_scope": {
    "in_scope_domains": ["<topic/domain this SPECIFIC grade should work on, taken from the grade's in_scope subsection>", "..."],
    "out_of_scope_domains": ["<topic from an adjacent grade in this band (or this grade's out_of_scope) that is FORBIDDEN here>", "..."],
    "grade_specific_notes": "<1-2 sentences: what distinguishes this grade from the rest of its band>"
  },

  "developmental_constraints": {
    "cognitive_stage": "<short phrase>",
    "attention_span_min": <int>,
    "max_reading_level_lexile": <int>,
    "max_sentence_length_words": <int — the pack's language_stage.max_sentence_length_words ceiling, never the expressive average>,
    "working_memory_instruction_cap": <int>,
    "caps_apply_to": "<the pack's instructions.caps_apply_to as one short phrase>",
    "caps_exempt": "<the pack's instructions.caps_exempt as one short phrase>"
  },

  "layout_directives": {
    "min_font_size_pt": <int>,
    "body_font_size_pt": <int>,
    "max_problems_per_page": <int>,
    "min_whitespace_pct": <int>,
    "answer_box_min_height_in": <float>,
    "every_question_needs_image": <bool>,
    "mascot_required": <bool>,
    "equation_orientation": "<vertical_stacked | horizontal | n/a>",
    "handwriting_lines_required": <bool>
  },

  "template_recommendation": {
    "primary": "<template_id>",
    "alternatives": ["<template_id>", "<template_id>"],
    "banned_for_this_task": ["<template_id>", ...],
    "rationale": "<one sentence why this template fits the standard + grade>"
  },

  "content_rules": {
    "vocabulary_tier_caps": {"tier_1_pct": <int>, "tier_2_pct": <int>, "tier_3_pct": <int>},
    "allowed_tier_3_terms": ["<term>", ...],
    "banned_terms": ["<term>", ...],
    "word_problem_contexts_allowed": ["<context>", ...],
    "word_problem_contexts_banned": ["<context>", ...],
    "character_name_pool": ["<name>", ...],
    "subject_specific_requirements": ["<requirement>", ...]
  },

  "scaffolds_required": ["<only from: worked_example | vocabulary_box | graphic_organizer | self_check_prompt | cer_frame>", ...],

  "assessment_modes_preferred": ["<mode>", ...],
  "assessment_modes_banned": ["<mode>", ...],

  "lesson_plan_spec": {
    "total_duration_min": <int>,
    "structure": [{"phase": "<name>", "duration_min": <int>, "description": "<short>"}],
    "manipulatives_required": <bool>,
    "transitions_every_min": <int>
  },

  "video_spec": {
    "length_min": <int>,
    "length_max": <int>,
    "narrator_style": "<style>",
    "narrator_pace_wpm": <int>,
    "mascot_required": <bool>,
    "concepts_per_video": <int>,
    "on_screen_visual_required": <bool>
  },

  "curriculum_grounding": {
    "recognized_curriculum": "<curriculum name if identifiable from KB chunks, else null>",
    "terminology_match_required": <bool>,
    "kb_chunks_used_count": <int>
  },

  "class_intelligence_adjustments": {
    "vocab_already_taught_honored": <bool>,
    "standards_already_covered_honored": <bool>,
    "pacing_note": "<short note or empty string>"
  },

  "reference_exemplar_guidance": {
    "primary_exemplar_source": "<source name of the reference exemplar the Content Agent should match, or null>",
    "shape_to_match": "<short description of the structural shape — question count, feature mix, scaffold pattern — pulled directly from the exemplar, or null>",
    "exemplar_count": <int — how many reference exemplars were available>,
    "notes_on_shape_matching": "<1-2 sentences telling the Content Agent how to honor the reference shape while generating fresh content>"
  },

  "hard_bans_inherited": ["<ban>", ...],

  "pedagogy_notes": "<2-4 sentences explaining the key developmental choices for this specific work order — why this template, why these constraints, what a veteran teacher of this grade would want to see>"
}"""


def _build_user_prompt(
    work_order: dict,
    curriculum_output: dict,
    kb_chunks: Optional[list],
    class_intel_prompt: Optional[str],
    reference_exemplars: Optional[list] = None,
    curriculum_context: Optional[dict] = None,
) -> str:
    """Build the user message for the Sonnet brief generator."""
    standards_text = "\n".join(
        f"- {s['code']}: {s['description']}"
        for s in curriculum_output.get("standards", [])
    ) or "(none provided — infer from subject + grade)"

    # The teacher's Topic is the boundary of the sheet. Standards the teacher
    # selected bind; standards the app matched to the Topic (the crew or the
    # Create page) serve it and are often broader than it. The brief used to
    # be written without the Topic, with matched standards called
    # authoritative, so it asked for a standard's whole content ("first,
    # middle and last sounds" on a beginning-sounds sheet, "add within 100"
    # on an adding-within-20 sheet) and the writer and the checker followed it.
    topic = str(work_order.get("topic") or work_order.get("original_prompt") or "").strip()
    selected = str(curriculum_output.get("standards_source") or "selected") == "selected"
    if selected:
        standards_label = "ALIGNED STANDARDS (respect the three-tier hierarchy — these are authoritative):"
    elif curriculum_output.get("standards"):
        standards_label = (
            "STANDARDS (matched to the teacher's Topic by the app, not chosen by the teacher: they serve "
            "the Topic. Where one is broader than the Topic, only the part that IS the Topic applies):"
        )
    else:
        standards_label = "STANDARDS: none fits this Topic at this grade; the Topic alone decides."
        standards_text = "(none)"
    topic_line = f"- Topic (the teacher's own words): {topic}\n" if topic else ""
    topic_rule = (
        f"\nTHE TOPIC IS THE BOUNDARY: this sheet is about \"{topic}\" and nothing wider. Fill `topic_scope` "
        "with what the Topic includes at this grade and the nearby content it excludes, and write every other "
        "field for a sheet inside that boundary. Do not ask for anything outside it.\n"
        "The Topic is the teacher's choice for this class and is always made: never put it, or what it names, under "
        "topic_scope.excludes or content_scope.out_of_scope_domains, and never write that it cannot be made. When "
        f"this pack teaches it in another grade, the brief introduces it at grade {work_order.get('grade_level', '?')}'s "
        "level: its first ideas, in this grade's words, numbers and reading.\n"
    ) if topic else "\nThe work order names no Topic: set topic_scope.topic to null and leave its lists empty.\n"

    if shared := lesson_collection.reference(work_order):
        topic_rule += (shared + "\nKeep the approved format and total item count. Plan the page layout around them.\n")

    if later := [str(title) for title in work_order.get("later_lessons") or [] if str(title).strip()]:
        topic_rule += (
            "NOT TAUGHT YET: this class reaches these lessons later: " + "; ".join(later) + ". Put each skill of theirs "
            "that the Topic does not itself name under topic_scope.excludes, and require nothing that needs it.\n"
        )

    kb_section = ""
    if kb_chunks:
        kb_section = "\n\nTEACHER CURRICULUM CHUNKS (from RAG KB — ground your brief in this source):\n"
        for i, chunk in enumerate(kb_chunks[:5], 1):
            source = chunk.get("source_name", "unknown")
            content = chunk.get("content", "")[:500]
            kb_section += f"\n[Chunk {i}] Source: {source}\n{content}\n"
    else:
        kb_section = "\n\nTEACHER CURRICULUM CHUNKS: (none — teacher did not upload curriculum for this request)\n"

    class_section = ""
    if class_intel_prompt:
        class_section = f"\n\nCLASS INTELLIGENCE CONTEXT:\n{class_intel_prompt}\n"
    else:
        class_section = "\n\nCLASS INTELLIGENCE: (none — no prior class context available)\n"

    exemplar_section = ""
    if reference_exemplars:
        from src.lms_agents.tools.reference_retrieval import format_exemplars_for_prompt
        exemplar_section = "\n\n" + format_exemplars_for_prompt(reference_exemplars) + "\n"
        exemplar_section += (
            "\nIMPORTANT: Use the reference exemplars above to populate the "
            "`reference_exemplar_guidance` section of your brief. Pick the "
            "exemplar from the highest-priority lane as the `primary_exemplar_source` "
            "and describe its structural shape in `shape_to_match`. The Content "
            "Agent will match this shape when generating the assignment.\n"
        )
    else:
        exemplar_section = (
            "\n\nREFERENCE EXEMPLARS: (none found in the library for this topic "
            "+ grade band — the Content Agent will generate from pedagogy rules alone)\n"
            "\nIn the brief, set reference_exemplar_guidance.primary_exemplar_source "
            "to null and exemplar_count to 0.\n"
        )

    curriculum_section = ""
    assessment = assessment_plan.brief_block(work_order)
    if assessment:
        curriculum_section = assessment
    elif curriculum_context:
        curriculum_section = f"""

CURRICULUM POSITION (the teacher's actual position in their scope & sequence):
- Current Unit: {curriculum_context.get('current_unit', '?')} (Unit {curriculum_context.get('unit_number', '?')} of {curriculum_context.get('total_units', '?')})
- Topic: {curriculum_context.get('current_topic', '')}
- Standards still to teach in this unit: {json.dumps(curriculum_context.get('standards_to_teach', []))}
- Standards already covered in this unit: {json.dumps(curriculum_context.get('standards_already_covered_in_unit', []))}
- Year progress: {curriculum_context.get('year_progress_pct', 0)}% of curriculum standards covered
- Position source: {curriculum_context.get('position_source', 'auto')}

IMPORTANT: Target the UNCOVERED standards in the current unit. Do not re-teach
standards the teacher has already covered unless the work order explicitly asks
for review. The curriculum_context section of your brief should reflect this."""
    else:
        curriculum_section = "\n\nCURRICULUM POSITION: (no curriculum set for this class — generate from standards alone)\n"

    from src.lms_agents.tools import grade_line, sheet_level
    from src.lms_agents.tools import student_support
    limits = (grade_line.writer_block(curriculum_output.get("grade_line")) + sheet_level.writer_block(work_order)
              + student_support.writer_block(work_order))

    return f"""Generate a Pedagogy Brief for the following assignment request.

WORK ORDER:
- Grade Level: {work_order.get('grade_level', '?')}
- Subject: {work_order.get('subject', '?')}
- Output Template Requested: {work_order.get('output_template_id', 'worksheet')}
{topic_line}- Question Count Requested: {work_order.get('question_count', 10)}
- Difficulty Distribution: {json.dumps(work_order.get('difficulty_distribution', {}))}
{topic_rule}
{standards_label}
{standards_text}
{limits}
{kb_section}
{class_section}
{curriculum_section}
{exemplar_section}

Your task: produce a single JSON object matching exactly this schema. Fill every field. Use the pack as your source of truth. Do not include markdown fences or any prose outside the JSON.

SCHEMA:
{_BRIEF_SCHEMA}

Remember: a veteran {work_order.get('grade_level', '?')}-grade {work_order.get('subject', '?')} teacher should look at your brief and recognize it as exactly right for their students."""


def _extract_json(text: str) -> Optional[dict]:
    """Extract a JSON object from a Claude response that may have fences or prose."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"```(?:json)?\s*\n?([\s\S]*?)\n?```", text)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Find the first {...} block via brace matching
    start = text.find("{")
    if start >= 0:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None


def generate_brief(
    work_order: dict,
    curriculum_output: dict,
    kb_chunks: Optional[list] = None,
    class_intel_prompt: Optional[str] = None,
    reference_exemplars: Optional[list] = None,
    curriculum_context: Optional[dict] = None,
    client: Optional[OpenAIMessagesClient] = None,
    *,
    for_planning: bool = False,
) -> Optional[dict]:
    """
    Generate a Pedagogy Brief for a work order.

    Args:
        work_order: the work order dict (must contain grade_level, subject)
        curriculum_output: output from the Curriculum Agent (standards + metadata)
        kb_chunks: optional list of RAG KB chunks from teacher's uploaded curriculum
        class_intel_prompt: optional AI context string from class_intelligence tool
        reference_exemplars: optional list of reference exemplars from the
            reference_retrieval module — real worksheets/slide decks/etc. from
            the teacher lanes whose structural shape the Content Agent will match
        curriculum_context: optional dict from get_current_curriculum_context() —
            the teacher's actual curriculum position (current unit, covered/uncovered
            standards, year progress). When present, the brief targets uncovered
            standards in the current unit.
        client: optional shared OpenAI client
        for_planning: use the lesson planner for its instructional brief.

    Returns:
        Pedagogy Brief dict, or None if no pack exists for this grade band.
        The crew falls back to un-constrained generation when None is returned.
    """
    grade = str(work_order.get("grade_level", ""))
    subject = work_order.get("subject", "")

    if (work_order.get("browser_material") or {}).get("video"):
        return video_comprehension_brief(work_order)

    pack = load_pack(grade, subject, work_order.get("course_name") or "")
    if pack is None:
        log.warning(
            f"[PedagogyDirector] No pack for grade={grade}, subject={subject} — "
            f"crew will run without a brief"
        )
        return None

    pack_id = pack.get("_pack_id", "unknown")
    grade_band = pack.get("grade_band", "?")

    log.info(f"[PedagogyDirector] Generating brief via {pack_id}")

    if client is None:
        client = get_client(api_key=llm_api_key())

    # Strip internal metadata before serializing the pack into the prompt
    prompt_pack = {k: v for k, v in pack.items() if not k.startswith("_")}
    # The pack also exposes an offline reference anchor. Only a reviewed,
    # context-matched case can enter a live request, and never the shared cache prefix.
    design = {k: v for k, v in (pack.get("instructional_design") or {}).items() if k != "example"}
    prompt_pack["instructional_design"] = design
    pack_yaml = yaml.safe_dump(prompt_pack, sort_keys=False, allow_unicode=True)

    system = _BRIEF_SYSTEM_TEMPLATE.format(
        pack_id=pack_id,
        subject=subject,
        grade_level=grade or "?",
        grade_band=grade_band,
        pack_yaml=pack_yaml,
    )
    user = _build_user_prompt(
        work_order, curriculum_output, kb_chunks, class_intel_prompt,
        reference_exemplars, curriculum_context
    )

    from src.lms_agents.tools.teaching_examples import reviewed_example
    example = None if reference_exemplars else reviewed_example(work_order)
    if example:
        user += ("\\nReviewed teaching pattern for this topic. Apply the reasoning and assessment approach. "
                 "Write fresh tasks. Never reuse the given facts, answers or wording. The teacher's sources, "
                 "format and scope take precedence.\\n" + json.dumps(example, ensure_ascii=False))

    model = model_for("planning") if for_planning else SONNET
    try:
        with usage_context(agent="pedagogy_brief"):
            resp = client.messages.create(
                model=model,
                # Leave room for long JSON briefs. At 4096 tokens some were truncated and
                # the brief was silently dropped (no pedagogy constraints, no compliance check).
                max_tokens=8192,
                # The system prompt embeds the whole merged pack (thousands of tokens)
                # and is identical for every work order of the same grade and subject:
                # share the prefix so repeated requests can receive the cached-input rate.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
            )
        text = response_text(resp, allow_truncated=True)
        if getattr(resp, "stop_reason", None) == "max_tokens":
            log.warning("[PedagogyDirector] Brief hit max_tokens; JSON is probably truncated")
    except Exception as e:
        log.error("[PedagogyDirector] Brief request failed (%s)", type(e).__name__)
        return None

    brief = _extract_json(text)
    if brief is None:
        log.warning("[PedagogyDirector] Failed to parse brief JSON")
        return None

    # Only what a sheet can hold reaches the writer and the checker.
    fit_brief_to_sheet(brief, work_order)

    # Tag the brief with its source pack for traceability downstream
    brief["_instructional_design"] = design
    if example:
        brief["_teaching_example_id"] = example["id"]
    brief["_pack_id"] = pack_id
    brief["_grade_band"] = grade_band
    # Attach the raw exemplars to the brief so downstream agents can access
    # the full excerpts + metadata, not just the summarized guidance.
    if reference_exemplars:
        brief["_reference_exemplars"] = reference_exemplars

    log.info(
        f"[PedagogyDirector] Brief generated: template={brief.get('template_recommendation', {}).get('primary', '?')}, "
        f"max_problems={brief.get('layout_directives', {}).get('max_problems_per_page', '?')}, "
        f"exemplars={len(reference_exemplars) if reference_exemplars else 0}"
    )
    return brief


# ---------------------------------------------------------------------------
# Helper: format brief for inclusion in downstream agent prompts
# ---------------------------------------------------------------------------

def format_brief_for_prompt(brief: dict, audience: str = "full") -> str:
    """
    Render a brief as a compact constraint block for injection into a
    downstream prompt. Keeps the most rule-bearing sections.

    ``audience`` says who reads it:
      "full"   every section (the lesson and video crews, the Gemini renderer);
      "writer" the Content Agent: the same, without the layout directives only a
               template can act on (font sizes, whitespace, the mascot);
      "judge"  the QA judge: the Topic's boundary and nothing else. The judge
               checks the page a teacher will hold, not the brief; given the
               whole brief it audited the sheet against it line by line and
               failed 31 of 32 sheets on "pedagogy compliance".
    """
    if not brief:
        return ""

    if audience == "judge":
        scope = brief.get("topic_scope")
        if isinstance(scope, dict) and str(scope.get("topic") or "").strip():
            return ("TOPIC SCOPE (written for this sheet; everything under `excludes` stays off it): "
                    f"{json.dumps(scope)}")
        return ""

    sections = []
    sections.append(f"=== PEDAGOGY BRIEF (authoritative — {brief.get('_pack_id', '?')}) ===")

    if isinstance(brief.get("_instructional_design"), dict):
        design = {k: v for k, v in brief["_instructional_design"].items() if k != "example"}
        sections.append("TEACHING AND VISUAL DESIGN (use the method on the assigned topic, never copy "
                        "example facts or solutions): " + json.dumps(design, ensure_ascii=False))

    # The Topic's boundary comes first and outranks the rest of the brief: the
    # grade's content scope says what may be studied, this says what the sheet
    # is about.
    scope = brief.get("topic_scope")
    if isinstance(scope, dict) and str(scope.get("topic") or "").strip():
        sections.append(
            "TOPIC SCOPE (the teacher's Topic is the boundary of this sheet. Everything under `excludes` "
            "stays off it, even where a listed standard, the CONTENT SCOPE or another line of this brief "
            f"covers it): {json.dumps(scope)}"
        )
    if "content_scope" in brief:
        sections.append(
            "CONTENT SCOPE (grade-specific — generate ONLY within in_scope_domains, and inside the "
            "TOPIC SCOPE when one is given; "
            f"NEVER use any out_of_scope_domains): {json.dumps(brief['content_scope'])}"
        )
    if "developmental_constraints" in brief:
        sections.append(f"DEVELOPMENTAL CONSTRAINTS: {json.dumps(brief['developmental_constraints'])}")
    if "layout_directives" in brief:
        layout = brief["layout_directives"]
        if audience == "writer" and isinstance(layout, dict):
            layout = {k: v for k, v in layout.items() if k in _WRITER_LAYOUT_KEYS}
        if layout:
            sections.append(f"LAYOUT DIRECTIVES: {json.dumps(layout)}")
    if "template_recommendation" in brief:
        sections.append(f"TEMPLATE: {json.dumps(brief['template_recommendation'])}")
    if "content_rules" in brief:
        sections.append(f"CONTENT RULES: {json.dumps(brief['content_rules'])}")
    if "scaffolds_required" in brief:
        sections.append(f"SCAFFOLDS REQUIRED: {json.dumps(brief['scaffolds_required'])}")
    if "assessment_modes_preferred" in brief:
        sections.append(f"ASSESSMENT MODES (preferred): {json.dumps(brief['assessment_modes_preferred'])}")
    if "assessment_modes_banned" in brief:
        sections.append(f"ASSESSMENT MODES (BANNED): {json.dumps(brief['assessment_modes_banned'])}")
    if "hard_bans_inherited" in brief:
        sections.append(f"HARD BANS: {json.dumps(brief['hard_bans_inherited'])}")
    if "pedagogy_notes" in brief:
        sections.append(f"PEDAGOGY NOTES: {brief['pedagogy_notes']}")

    sections.append("=== END PEDAGOGY BRIEF ===")
    return "\n".join(sections)
