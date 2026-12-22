"""New Mexico ELA combines the publisher's tables with 6.29.13 NMAC."""
from collections import Counter
from hashlib import sha256
import re

from scripts.standards_ccss import common_core_ela


# Only these subsections change the stated student grade with each numbered
# paragraph. In the other subsections numbered parts share their parent's scope.
_PARAGRAPHS = {"8 B": 6, "8 E": 3, "8 G": 3, "8 H": 4, "9 B": 3}
_SCOPE = re.compile(
    r"(?:Kindergarten|(?:Grade|In grades) (?:[1-8]|3, 4, and 5)) students will"
    r"|Students in grades (?:K, 1, and 2|6, 7, and 8|9, 10, 11, and 12) will"
)


def _addition(path, text):
    text = " ".join(text.split())
    scopes = _SCOPE.findall(text)
    if len(scopes) != 1 or not text.endswith(".") or "NMAC" in text:
        raise ValueError(f"Check New Mexico ELA grade and wording in {path}")
    grades = tuple(re.findall(r"K|\d+", scopes[0]))
    return grades, path, text


def _additional_standards(text):
    for section, letters in [("8", "ABCDEFGHI"), ("9", "ABCDE"), ("10", "ABC")]:
        code = f"6.29.13.{section}"
        start = text.split(f"{code}\nCONTENT STANDARDS FOR ENGLISH LANGUAGE ARTS,")
        if len(start) != 2:
            raise ValueError(f"Check New Mexico ELA title {code}")
        body, marker, _ = start[1].partition(f"[{code} NMAC - N")
        parts = re.split(r"(?m)^([A-I])\.$", body)
        if (not marker or "".join(parts[1::2]) != letters or "additional New Mexico standards" not in parts[2]):
            raise ValueError(f"Check New Mexico ELA subsections {code}")
        for letter, passage in zip(parts[3::2], parts[4::2], strict=True):
            path = f"{code} {letter}."
            count = _PARAGRAPHS.get(f"{section} {letter}")
            if not count:
                yield _addition(path, passage)
                continue
            entries = re.split(r"(?m)^\((\d+)\)\s+", passage)
            if entries[1::2] != list(map(str, range(1, count + 1))):
                raise ValueError(f"Check New Mexico ELA paragraphs {path}")
            for number, item in zip(entries[1::2], entries[2::2], strict=True):
                yield _addition(f"{path} ({number})", entries[0] + item)


def new_mexico_ela(body, publisher):
    import pymupdf
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    source = PUBLICATIONS["nm-ela-2010"]
    if (sha256(body).hexdigest() != source.sha256 or not publisher
            or sha256(publisher).hexdigest() != source.companion_sha256):
        raise ValueError("Check both New Mexico ELA publications")
    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        lines = []
        for number, page in enumerate(pdf, 1):
            page_lines = [s.strip() for s in page.get_text().splitlines() if s.strip()]
            if page_lines[:2] != ["6.29.13 NMAC", str(number)]:
                raise ValueError(f"Check the New Mexico ELA header on page {number}")
            lines.extend(page_lines[2:])
    extra = list(_additional_standards("\n".join(lines)))
    counts = Counter(grade for grades, _, _ in extra for grade in grades)
    expected = dict(zip("K12345678", (4, 6, 4, 4, 4, 4, 3, 3, 4), strict=True))
    expected.update(dict.fromkeys(("9", "10", "11", "12"), 2))
    if len(extra) != 28 or counts != expected:
        raise ValueError("Check New Mexico ELA grade placements")
    yield from common_core_ela(publisher)
    yield from extra
