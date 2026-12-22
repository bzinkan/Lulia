"""Oregon kindergarten social science. Check both state PDFs before staging."""

import re
from hashlib import sha256

from scripts.standards_atlantic import _pages
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW, wording_digest

_NAME = "or-social-2024"
_DUPLICATE = "K.G.GR.2"
_READINGS = (
    "499e714b45c86667ed49d7fc729838fc808a8530d1cf6e40b3a10cd769954210",
    "e68c6bedfd2c5313cce2386e4a7e5038fd94c36bb89339f179bd16ba983c48a4",
)


def _entries(body, first):
    for page, lines in enumerate(_pages(body, ((first, first + 4),)), first):
        code, parts = None, []
        for left, line in lines:
            if not line or not 155 <= left < 480 or line in ("Code", "Standard"):
                continue
            if left < 226:
                if not re.fullmatch(r"K\.[A-Z]+\.[A-Z]+\.\d+", line):
                    raise ValueError("Unexpected Oregon kindergarten code")
                if code:
                    yield page, code, " ".join(parts)
                code, parts = line, []
            elif code:
                parts.append(line)
            else:
                raise ValueError("Oregon statement has no identifier")
        if code:
            yield page, code, " ".join(parts)


def evidence(body, companion):
    pub = PUBLICATIONS[_NAME]
    if (sha256(body).hexdigest() != pub.sha256 or not companion
            or sha256(companion).hexdigest() != pub.companion_sha256):
        raise ValueError("Check both Oregon publications")
    rows = list(_entries(body, 10))
    if rows != [(p + 2, c, s) for p, c, s in _entries(companion, 8)]:
        raise ValueError("Oregon kindergarten publications differ")
    _check(rows)
    return rows


def _check(rows):
    readings = tuple(wording_digest(s) for p, c, s in rows if c == _DUPLICATE and p == 12)
    if (len(rows) != 21 or len({c for _, c, _ in rows}) != 20
            or readings != _READINGS or _DUPLICATE not in SOURCE_REVIEW.get(_NAME, ())
            or any(not s.strip() for _, _, s in rows)):
        raise ValueError("Recheck the Oregon kindergarten geography hold")


def kindergarten(body, companion):
    # As in NJ, use one comparison slot per literal code. The two printed
    # statements stay in evidence and neither is available for planning.
    seen = set()
    for _, code, statement in evidence(body, companion):
        if code not in seen:
            seen.add(code)
            yield ("K",), code, statement
