"""South Carolina K–8 social studies. Verify the 2019 tables and the 2023 correction notice together."""
import hashlib
import re

from scripts.standards_gulf import _join, _pages


# First and last PDF page, x coordinates of the two columns, indicator count.
_GRADES = {
    "K": (12, 14, 141, 210, 14),
    "1": (16, 19, 141, 202, 15),
    "2": (21, 24, 134, 183, 15),
    "3": (27, 30, 174, 231, 16),
    "4": (35, 40, 142, 220, 30),
    "5": (45, 51, 143, 197, 30),
    "6": (56, 62, 176, 235, 30),
    "7": (67, 75, 161, 250, 36),
    "8": (80, 86, 145, 215, 30),
}
_KEY = re.compile(r"([K1-8]\.(?:[A-Z]{1,2}\.[1-4]|[1-6]\.(?:[1-6]\.)?[A-Z]{1,2}))(?: (.+))?$")


_CORRECTED = frozenset({
    "2.CG.1", "2.CG.3", "4.3.CC", "4.4.E", "4.5.E", "5.1.CE", "5.1.P", "5.1.E", "5.2.CO",
    "5.2.CC", "5.4.CC", "5.4.CE", "5.5.CO", "5.5.P", "8.4.CX",
})


def _grade_table(grade, pages, left, right, count):
    rows = {}
    active = None
    title = ("Kindergarten" if grade == "K" else f"Grade {grade}") + " Standards"
    for index, (page, lines) in enumerate(pages):
        if not index and not any(size == 16 and t == title for _, _, size, t in lines):
            raise ValueError(f"Check South Carolina grade heading on page {page}")
        # Two cells on one baseline can be fractions of a point apart.
        # Read the identifier before the sentence, even across a page break.
        for x, y, size, text in sorted(lines, key=lambda r: (r[1] + (2 if r[0] > left + 20 else 0), r[0])):
            if size != 12 or y > 740:
                continue
            if match := _KEY.fullmatch(text):
                active = match[1]
                if abs(x - left) > 3 or active[0] != grade or active in rows:
                    raise ValueError(f"Check South Carolina indicator {active} on page {page}")
                rows[active] = [match[2]] if match[2] else []
            elif text.startswith(("This indicator", "Standard ", "Enduring Understanding:", "The student will:")):
                active = None
            elif active and abs(x - right) < 4:
                rows[active].append(text)
    if len(rows) != count:
        raise ValueError(f"Check South Carolina grade {grade} indicator count")
    result = {}
    for code, parts in rows.items():
        statement = _join(parts)
        # These two printed statements have no final period.
        if not statement or not statement[0].isupper() or (
            code not in {"6.4.CO", "7.6.5.HS"} and not statement.endswith(".")
        ):
            raise ValueError(f"Check South Carolina indicator text for {code}")
        result[code] = statement
    return result


def _corrected_indicators(pages, expected):
    # Skip contextual notes, general headings and the separate government course.
    text = " ".join(t for _, lines in pages for _, _, _, t in lines)
    changes = {}
    for section in text.split("●")[1:]:
        key = section.strip().split()[0]
        if not _KEY.fullmatch(key):
            continue
        if key in changes or section.count("■") != 1:
            raise ValueError(f"Check South Carolina correction for {key}")
        replacement = section.partition("■")[2].partition("This indicator")[0].strip()
        replacement = replacement.removeprefix(key + " ").strip()
        if not replacement.endswith(".") or not replacement[0].isupper():
            raise ValueError(f"Check corrected indicator for {key}")
        changes[key] = replacement
    if changes.keys() != expected:
        raise ValueError("Check South Carolina corrected indicator list")
    return changes


def south_carolina_social(body, corrections):
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    pub = PUBLICATIONS["sc-social-2019"]
    if not corrections or hashlib.sha256(corrections).hexdigest() != pub.companion_sha256:
        raise ValueError("South Carolina corrections changed or missing. Check both documents.")
    changes = _corrected_indicators(_pages(corrections, 1, 5, whole_file=True), _CORRECTED)
    for grade, (first, last, left, right, count) in _GRADES.items():
        rows = _grade_table(grade, _pages(body, first, last), left, right, count)
        for code, statement in rows.items():
            yield (grade,), code, changes.pop(code, statement)
    if changes:
        raise ValueError("South Carolina corrections do not match printed grade codes")
