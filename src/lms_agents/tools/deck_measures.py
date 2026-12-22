"""Exact measurements for teaching slides and worked examples in table-based units."""
from __future__ import annotations

import re

from src.lms_agents.tools import rectangle_grid, rectangle_plate, unit_author


REPAIR = (
    'Each teach slide and worked_example can show ONE visual. A data_table has no drawable edges. '
    'For a named rectangle use "visual":{"type":"rectangle_grid","name":"EXACT ROW NAME","edge_dots":true}. '
    'Use the approved row name. Code draws its unshaded grid, length across and width down, with a dot at '
    'every boundary mark. State the unit. Put the grid on EACH slide that uses it, including the worked example. '
    'Give any needed table values in the slide text. A bracket, arrow, shading or side label cannot be printed '
    'on this grid. Replace such plans with a spoken action, e.g. trace the first gap between two dots. '
    'Otherwise use the actual data_table and teach directly from its rows. Never refer to another slide for '
    'a missing picture. Do not use grid_list, text art or extra drawing fields. Align the speaker notes too.'
)
# An instruction to draw a mark does not claim one has already been drawn.
_MARKER = re.compile(
    r"\b(?:the|this|that|these|those) (?:\w+ ){0,2}(?:brackets?|arrows?) "
    r"(?:sits?|shows?|marks?|points?|above|below|on|over|under|along|from|is|are)\b|"
    r"\b(?:follow|trace|notice|point to|look at) (?:the |this |these )?(?:arrows?|brackets?)\b", re.I)
_DOTS = re.compile(r"\b(?:neighboring|consecutive|adjacent) dots\b|\b(?:first|next|second) dot\b", re.I)


def enabled(order):
    return unit_author.table_deck(order) and rectangle_plate.supports(order["lesson_collection"])


def visual_retry(notes):
    """A count or wording retry must not ask for a different visual layout."""
    return any(str(note).startswith(("A teaching grid must ", "A practice grid must ", "bracketed image text "))
               or re.search(r": (?:unknown visual type|visual must be an object)", str(note)) for note in notes)


def _slides(content):
    deck = content.get("deck") or {}
    for i, slide in enumerate(deck.get("teach") or [], 1):
        if isinstance(slide, dict):
            yield ("teach", i), slide
    if isinstance(deck.get("worked_example"), dict):
        yield ("worked_example",), deck["worked_example"]


def _grid_slots(content):
    yield from _slides(content)
    for i, question in enumerate(content.get("questions") or [], 1):
        if isinstance(question, dict):
            yield ("question", i), question


def _text(slide):
    return " ".join(str(slide.get(k) or "") for k in ("title", "bullets", "problem", "steps", "notes"))


def bind(order, content, *, only=None):
    """Bind explicit visual requests before preview or QA. Never guess a row from example prose."""
    if not enabled(order):
        return []
    errors = []
    for path, slide in _grid_slots(content):
        if only is not None and path not in only:
            continue
        visual = slide.get("visual")
        if not isinstance(visual, dict) or visual.get("type") != "rectangle_grid":
            continue
        # Use the same binding and validation as student practice. No model-authored dimensions survive.
        practice = path[0] == "question"
        text = slide.get("question_text") if practice else _text(slide)
        slot = {"question_text": text, "visual": visual}
        draft = {"questions": [slot]}
        shared = order["lesson_collection"]
        rectangle_grid.bind(shared, draft, order=order)
        if rectangle_grid.issue(shared, draft):
            kind = "practice" if practice else "teaching"
            errors.append(f"A {kind} grid must use an exact name from the approved table.")
        else:
            slide["visual"] = slot["visual"]
    return errors


def problems(order, content):
    """Detect drawings the slide renderer cannot show, including claims in speaker notes."""
    if not enabled(order):
        return
    for path, slide in _slides(content):
        visual = slide.get("visual") or {}
        if not isinstance(visual, dict) or visual.get("type") not in (None, "data_table", "rectangle_grid"):
            continue
        text = _text(slide)
        if slide.get("grid_list") or visual.get("grid_list"):
            yield path, "A typed grid_list is invisible on the slide.", True
        elif _MARKER.search(text):
            yield path, "The slide refers to an arrow or bracket absent from its visual.", False
        elif _DOTS.search(text) and not (visual.get("type") == "rectangle_grid" and visual.get("edge_dots")):
            yield path, "The slide refers to a sequence of dots that its visual does not show.", False
        else:
            slot = {"question_text": text, "visual": visual}
            issue = rectangle_grid.authoring_issue(order["lesson_collection"], {"questions": [slot]}, "slide_deck")
            if issue:
                yield path, issue.replace("Question 1", "The slide"), False
