"""New Jersey's end-of-grade-12 expectations in both published 2020 layouts."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import re

from scripts.standards_atlantic import _pages
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, SOURCE_DISAGREEMENTS, SOURCE_HOLDS, canonical_code, wording_digest,
)

_NAME = "nj-social-2020"
_BAND = ("9", "10", "11", "12")
# Section, pages by standard, pages by grade band, number of printed expectations.
_SECTIONS = (
    ("6.1.", (53, 73), (67, 87), 179),
    ("6.2.", (80, 89), (88, 97), 81),
    ("6.3.", (96, 97), (98, 99), 6),
)
_ITEM = re.compile(r"(6\.[123]\.12\.(?:Civics|Geo|Econ|History)[A-Za-z]{2,3}\.\d+(?:\.[a-z])?): (.+)")
# One comparison slot per printed code. Retain BOTH readings with their PDF
# page numbers (by standard, by grade band) and exact wording digests.
_DISPUTES = {
    "6.1.12.EconEM.5.a": (
        (58, 72, "1dd1f40406a31e52673fe9f4c5603de1b58ec8f4480268e6c240537ab056c60b"),
        (59, 73, "3dbf05e4dd03fed3fff74c2a9e4228bf5085e2bc409388e668af79c7ca004039"),
    ),
    "6.2.12.EconGE.1.a": (
        (80, 88, "6caefc005fb8caf0c14beb08e9b62f34704bc10aed17953cd1e611ca4a98dbe1"),
        (80, 88, "379dc0be6032b6703130820c8989431d1628e65698d687fc1170c02ec28aa142"),
    ),
}


def _section(pages, prefix, first):
    """Read only the performance column. The last table continues onto page 97."""
    pending = None
    for page, lines in enumerate(pages, first):
        for x, raw in lines:
            if not 290 <= x <= 330:
                continue
            text = " ".join(raw.split()).removeprefix("\u2022").strip()
            if not text:
                continue
            if item := _ITEM.fullmatch(text):
                if not item[1].startswith(prefix):
                    raise ValueError("Wrong New Jersey high school section")
                if pending:
                    yield pending[0], " ".join(pending[1]), pending[2]
                pending = item[1], [item[2]], page
            elif pending and not text.startswith("6."):
                pending[1].append(text)
            else:
                raise ValueError("Unrecognized New Jersey high school expectation")
    if pending:
        yield pending[0], " ".join(pending[1]), pending[2]


def _read(body, layout):
    ranges = tuple(section[layout] for section in _SECTIONS)
    pages = iter(_pages(body, ranges))
    for (prefix, _, _, expected), (first, last) in zip(_SECTIONS, ranges, strict=True):
        lines = [next(pages) for _ in range(first, last + 1)]
        rows = list(_section(lines, prefix, first))
        if len(rows) != expected:
            raise ValueError("Incomplete New Jersey high school section")
        yield from rows


def _compare(primary, companion):
    for (code, text, page), (other, wording, band_page) in zip(primary, companion, strict=True):
        if (code, text) != (other, wording):
            raise ValueError(f"{code}: New Jersey publications disagree")
        yield code, text, page, band_page


def high_school_evidence(body, companion):
    """Return all 266 occurrences, including both versions of each disputed code."""
    pub = PUBLICATIONS[_NAME]
    if sha256(body).hexdigest() != pub.sha256 or not companion or sha256(companion).hexdigest() != pub.companion_sha256:
        raise ValueError("Check both New Jersey social studies publications")
    return list(_compare(_read(body, 1), _read(companion, 2)))


def _index(rows):
    evidence = defaultdict(list)
    selected = {}
    for code, text, page, band_page in rows:
        evidence[code].append((page, band_page, wording_digest(text)))
        # The first occurrence is only a comparison anchor, never a decision.
        selected.setdefault(code, text)
    duplicates = {c: tuple(parts) for c, parts in evidence.items() if len(parts) > 1}
    held = {canonical_code(c) for c in _DISPUTES}
    if duplicates != _DISPUTES or not all(
        held <= gate.get(_NAME, set()) for gate in (SOURCE_DISAGREEMENTS, SOURCE_HOLDS)
    ):
        raise ValueError("Recheck New Jersey duplicate wording and source holds")
    return selected


def high_school(body, companion):
    for code, text in _index(high_school_evidence(body, companion)).items():
        yield _BAND, code, text
