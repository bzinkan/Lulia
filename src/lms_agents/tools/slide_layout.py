"""Space on an editable 16:9 slide, in inches. Keep student preview and native slides in step."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from math import ceil

from src.lms_agents.tools.slide_practice import SLIDE_H, SLIDE_W

MARGIN, TOP, BOTTOM = 0.6, 0.9, SLIDE_H - 0.6
WIDTH = SLIDE_W - 2 * MARGIN
Rect = tuple[float, float, float, float]
_WRITING = re.compile(r"\b(explain|describe|justify|compare|contrast|summarize|defend|evidence|paragraph|sentences|essay)\b",
                      re.I)


class SlideTooFull(ValueError):
    """Never discard words, answers or illustrations to force content onto one slide."""


@lru_cache(maxsize=512)
def _em(letter: str, bold: bool) -> float:
    # Helvetica has similar advances to Arial. Only cache character widths, never a student's text.
    from pymupdf import get_text_length
    if letter == "•":
        return 0.35
    if ord(letter) > 255:
        return 1.0
    return get_text_length(letter, fontname="hebo" if bold else "helv", fontsize=1)


def _rows(text: str, width: float, size: int, bold: bool) -> int:
    # Leave 4% horizontal tolerance for font substitution on import. Honor manual line breaks,
    # including the separate choices of a multiple-choice question.
    limit = max(1, (width - 0.2) * 72 * 0.96 / size)
    space = _em(" ", bold)
    count = 0
    for line in text.split("\n"):
        count += 1
        used = 0
        for word in line.split(" "):
            advance = sum(_em(ch, bold) for ch in word)
            if used and used + advance > limit:
                count += 1
                used = 0
            wraps = max(0, ceil(advance / limit) - 1)
            count += wraps
            used += advance - wraps * limit + space
    return count


def _height(text: str, width: float, size: int, bold: bool = False) -> float:
    # Native text frames allow 0.05 inches above and below. Include the paragraph gap too.
    return (1.23 * _rows(text, width, size, bold) + 0.35) * size / 72


def _columns(picture: bool, top: float):
    for fraction in ((0.50, 0.56, 0.62) if picture else (1.0,)):
        width = WIDTH * fraction
        art = (MARGIN + width + 0.3, top, WIDTH - width - 0.3, BOTTOM - top) if picture else None
        yield width, art


@dataclass(frozen=True)
class QuestionLayout:
    prompt: Rect
    size: int
    art: Rect | None
    response: Rect
    response_size: int
    top: bool


def adaptive(text: str, picture: bool, extra_space: bool) -> bool:
    return picture or extra_space or len(text) > 90 or "\n" in text or bool(_WRITING.search(text))


def question(text: str, picture: bool, *, answer: str = "", extra_space: bool = False,
             sheet: bool = False, legacy: bool = False) -> QuestionLayout:
    """Student prompts never receive the teacher's answer. Preserve short, plain Chromebook questions."""
    if legacy or (sheet and not adaptive(text, picture, extra_space)):
        width = WIDTH * 0.55 if picture else WIDTH
        art = (MARGIN + width + 0.3, TOP, WIDTH - width - 0.3, 3.4) if picture else None
        size = next((s for n, s in ((90, 30), (180, 26), (320, 22), (520, 19)) if len(text) <= n), 16)
        return QuestionLayout((MARGIN, TOP, width, 3.4), size, art, (MARGIN, 4.5, WIDTH, 2.4), 20, False)

    # First give explanations a generous answer area. For a dense prompt, spend some of that
    # space on the prompt before shrinking text further. An illustration keeps its whole column.
    writing = extra_space or _WRITING.search(text)
    for minimum, smallest in ((3.1 if writing and not answer else 2.1, 21), (1.5, 17)):
        for size in range(32, smallest - 1, -1):
            for width, art in _columns(picture, TOP):
                prompt = _height(text, width, size) + 0.1
                room = BOTTOM - TOP - prompt - 0.24
                if room < minimum:
                    continue
                response_size, height = 20, min(room, 4.4 if writing else 2.6)
                if answer:
                    # Use the same words as the exported box, including its "Answer" label.
                    for response_size in range(min(24, size), 16, -1):
                        height = max(1.35, _height(answer, width - 0.35, response_size, True) + 0.34)
                        if height <= room:
                            break
                    else:
                        continue
                y = TOP + prompt + 0.24 + (room - height) * 0.45
                return QuestionLayout((MARGIN, TOP, width, prompt), size, art,
                                      (MARGIN, y, width, height), response_size, True)
    raise SlideTooFull("Shorten the question or split it into two questions before sharing.")


@dataclass(frozen=True)
class LessonLayout:
    heading: Rect
    title_size: int
    body: Rect
    size: int
    art: Rect | None


def lesson(heading: str, lines: list[str], picture: bool, *, result: str = "") -> LessonLayout:
    """Allocate a full-width title before dividing the remaining space between text and artwork."""
    # Prefer a complete one-line heading to a second line containing only the last word.
    # Keep a large title when it needs two lines even at 30 points.
    heading_max = next((n for n in range(36, 29, -1) if _rows(heading, WIDTH, n, True) == 1), 36)
    for size in range(28, 16, -1):
        title_size = min(heading_max, size + 9)
        title_height = _height(heading, WIDTH, title_size, True) + 0.1 if heading else 0
        top = TOP + title_height + 0.12
        if top >= BOTTOM - 0.8:
            continue
        for width, art in _columns(picture, top):
            # Wrapped lines begin under their text, clear of the bullet or step number.
            height = 0.1 + sum(_height(line, width - hanging(line, size), size) for line in lines)
            if result:
                height += _height(result, width, size, True)
            if height <= BOTTOM - top:
                return LessonLayout((MARGIN, TOP, WIDTH, title_height), title_size,
                                    (MARGIN, top, width, BOTTOM - top), size, art)
    raise SlideTooFull("Split the teaching points into shorter slides before sharing.")


def hanging(line: str, size: int) -> float:
    """Space occupied by our explicit bullet or step number, in inches."""
    marker, separator, _ = line.partition("  ")
    if len(marker) > 6:
        return 0.0
    return size * sum(_em(ch, False) for ch in marker + separator) / 72 if separator else 0.0


def key_size(columns: list[list[str]], width: float, height: float) -> int:
    """Use a common font size in both columns of the private teacher key."""
    for size in range(23, 13, -1):
        if all(0.1 + sum(_height(row, width - hanging(row, size), size) for row in column) <= height for column in columns):
            return size
    raise SlideTooFull("The answer key needs more room. Shorten the answers before sharing.")
