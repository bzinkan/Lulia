"""Ohio's 2018 K–8 grade-level statements. Current classroom activation is a separate review."""

from __future__ import annotations

import re

_GRADES = ("K", "1", "2", "3", "4", "5", "6", "7", "8")
_SCIENCE = re.compile(r"(([K1-8])\.(?:ESS|PS|LS)\.\d+):\s+(.+)")
_NUMBER = re.compile(r"^(\d+)\.(?:[ \t]+|$)", re.MULTILINE)


def _pages(body, first, last):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for page in range(first, last + 1):
            yield page, [text for block in pdf[page - 1].get_text("blocks")
                         if (text := block[4].strip())]


def _wording(text):
    # The PDF wraps short-term (p. 19) and 1400s-1600s (p. 21) immediately after
    # the hyphen. Keep deliberate spaces such as "Long- and short-term".
    return " ".join(re.sub(r"-[ \t]*\n", "-", text).split())


def _science(body):
    # The overview and the classroom examples can repeat a code with different
    # wording. Only the bold lead under CONTENT STATEMENT is the indexed text.
    counts = dict.fromkeys(_GRADES, 0)
    for page, blocks in _pages(body, 19, 206):
        if "CONTENT STATEMENT" not in blocks:
            continue
        start = blocks.index("CONTENT STATEMENT") + 1
        match = _SCIENCE.fullmatch(_wording(blocks[start])) if start < len(blocks) else None
        if not match or blocks.count("CONTENT STATEMENT") != 1:
            raise ValueError(f"Check Ohio science content statement on page {page}")
        code, grade, statement = match.groups()
        heading = "Kindergarten" if grade == "K" else f"Grade {grade}"
        if f"{heading} continued" not in blocks[:start]:
            raise ValueError(f"{code}: grade differs from Ohio science page {page}")
        counts[grade] += 1
        yield (grade,), code, statement
    if tuple(counts.values()) != (6, 6, 6, 9, 7, 7, 13, 11, 9):
        raise ValueError("Check Ohio science K–8 grade totals")


def _social(body):
    # Statement numbers restart in each grade. The two-part comparison key
    # retains both printed fields without claiming an official code prefix.
    counts = dict.fromkeys(_GRADES, 0)
    for page, blocks in _pages(body, 11, 29):
        labels = [s.removesuffix(", continued") for s in blocks
                  if re.fullmatch(r"(?:Kindergarten|Grade [1-8])(?:, continued)?", s)]
        if len(labels) != 1:
            raise ValueError(f"Check Ohio social studies grade on page {page}")
        grade = "K" if labels[0] == "Kindergarten" else labels[0][-1]
        # A line or the next statement may move to a separate block across
        # PyMuPDF versions. The printed number, not the block, starts a row.
        # The table uses all caps for strand and topic headings.
        lines = (line.strip() for block in blocks for line in block.splitlines())
        body_lines = (line for line in lines if line and not line.isupper()
                      and line not in ("Content Statement:", "Content Statements:"))
        parts = _NUMBER.split("\n".join(body_lines))[1:]
        for number, statement in zip(parts[::2], parts[1::2], strict=True):
            counts[grade] += 1
            if number != str(counts[grade]) or not statement.strip():
                raise ValueError(f"Check Ohio social studies number {grade}.{number} on page {page}")
            yield (grade,), f"{grade}.{number}", _wording(statement)
    if tuple(counts.values()) != (12, 14, 17, 20, 22, 18, 16, 21, 26):
        raise ValueError("Check Ohio social studies K–8 grade totals")


OHIO_READERS = {
    ("OH", "Science"): _science,
    ("OH", "Social Studies"): _social,
}
