"""A matching exercise kept as one question, the way the teacher's file numbers it (Phase 201).

Brian, 2026-12-12: "the pdf has 8 questions, the Google Forms Lulia made has 14". His quiz had three matching
exercises of three items each, and the reader of a teacher's file had been told to make every item a question of
its own, so question 8 of his paper was questions 12, 13 and 14 of the Form.

A matching exercise is now ONE question. Its directions are the question's words. Its items and the list they
are answered from are this drawing (``{"type": "match_list", "items": [...], "choices": [...]}``), so the page
prints them once and nothing about them is stored twice. Its key is one line a teacher can read and correct,
"a. melting and cooling; b. compaction and cementation; c. heat and pressure", and the Google Form reads that
same line to mark each part on its own (``google_exports.form_plan``: 8a, 8b, 8c under the directions of 8).

Only the reader of a teacher's file makes one (``file_quiz.build``): it is not in the list of drawings a writer
is offered, because a sheet Lulia writes puts its matching in the word bank (Phase 185).
"""
from __future__ import annotations

import html
import re
from typing import Any, Optional

TYPE = "match_list"
MAX_ITEMS = 12                    # the parts of one exercise: a to l
MAX_CHOICES = 12
_INK = "var(--t-text, #1C1917)"


def label(index: int) -> str:
    """The letter of a part: a, b, c."""
    return chr(97 + index)


def _words(value: Any) -> str:
    return " ".join(str(value if value is not None else "").split()) if isinstance(value, (str, int, float)) else ""


def read(visual: Any) -> Optional[tuple[list[str], list[str]]]:
    """(items, choices) of a matching question's drawing. None when the drawing is not one, or holds nothing a
    student can answer: no item, or fewer than two choices."""
    if not isinstance(visual, dict) or str(visual.get("type") or "").strip().lower() != TYPE:
        return None
    items = [w for w in map(_words, visual.get("items") if isinstance(visual.get("items"), list) else []) if w]
    choices = [w for w in map(_words, visual.get("choices") if isinstance(visual.get("choices"), list) else []) if w]
    if not items or len(choices) < 2:
        return None
    return items[:MAX_ITEMS], choices[:MAX_CHOICES]


def picture_key(visual: Any) -> Optional[str]:
    """The key of the picture from the teacher's file that a matching question is answered from, if it has one."""
    picture = visual.get("picture") if isinstance(visual, dict) and str(visual.get("type") or "").strip().lower() == TYPE else None
    return str(picture["key"]) if isinstance(picture, dict) and picture.get("key") else None


def key_text(answers: list[str]) -> str:
    """The key of a matching question, one answer a part: "a. igneous; b. sedimentary"."""
    return "; ".join(f"{label(i)}. {_words(answer) or '?'}" for i, answer in enumerate(answers))


_PART = re.compile(r"(?:^|[;,\n]\s*|\s+)([a-z])[.)]\s+")


def part_answers(answer: Any, count: int) -> Optional[list[str]]:
    """A matching question's key as one answer a part, or None when it is not written a part at a time.

    The key is the teacher's to correct, so it is read as they may type it ("a. igneous; b. sedimentary",
    "a) igneous b) sedimentary"): each part's letter is looked for in order, and what follows it up to the next
    part's letter is that part's answer. A key that leaves a part out names none of them."""
    text = str(answer or "").strip()
    starts: list[tuple[int, int]] = []
    position = 0
    for index in range(count):
        found = next((m for m in _PART.finditer(text, position) if m.group(1) == label(index)), None)
        if found is None:
            return None
        starts.append((found.start(), found.end()))
        position = found.end()
    ends = [start for start, _ in starts[1:]] + [len(text)]
    return [text[begin:end].strip(" ;,") for (_, begin), end in zip(starts, ends)]


def render(v: dict) -> str:
    """The exercise on paper: the choices in a box, then each item on its own line with its letter and a blank
    to write the choice on. Dark line art, with its own styles, so every page and every export draws it alike."""
    found = read(v)
    if not found:
        return '<div class="visual-placeholder">(a matching exercise with nothing to match)</div>'
    items, choices = found
    longest = max(len(choice) for choice in choices)
    blank = "0.7in" if longest <= 4 else "1.7in" if longest <= 18 else "2.5in"
    picture = ""
    key = picture_key(v)
    if key:
        from src.lms_agents.tools.file_quiz import picture_uri
        uri = picture_uri(key)
        if uri:
            alt = html.escape(_words(v["picture"].get("alt")) or "A picture from the teacher's file")
            picture = (f'<img class="file-picture" src="{uri}" alt="{alt}" '
                       'style="display:block; max-width:100%; max-height:3.6in; height:auto; margin:0 0 10px;" />')
    chips = "".join(
        f'<span style="display:inline-block; margin:3px 8px 3px 0; padding:2px 10px; border:1.5px solid {_INK}; '
        f'border-radius:6px;">{html.escape(choice)}</span>' for choice in choices)
    box = ('<div class="match-choices" style="margin:0 0 12px; break-inside:avoid; page-break-inside:avoid;">'
           '<div style="font-size:0.8em; font-weight:800; letter-spacing:0.04em; text-transform:uppercase; '
           f'margin-bottom:2px;">Choose from</div>{chips}</div>')
    rows = "".join(
        '<div class="match-row" style="display:flex; align-items:flex-start; gap:10px; margin:0 0 10px; '
        'break-inside:avoid; page-break-inside:avoid;">'
        f'<span style="flex:0 0 auto; font-weight:800;">{label(i)}.</span>'
        f'<span class="match-blank" style="flex:0 0 {blank}; height:1.25em; border-bottom:1.5px solid {_INK};"></span>'
        f'<span style="flex:1 1 auto; min-width:0;">{html.escape(item)}</span></div>'
        for i, item in enumerate(items))
    return (f'<div class="match-list" style="align-self:stretch; max-width:6.6in; font-style:normal; color:{_INK};">'
            f'{picture}{box}{rows}</div>')
