"""NC DPI's public K–12 tables. Use numbered grades, not inferred course order."""

from __future__ import annotations

from collections import Counter
import re


_GRADES = ("K", "1", "2", "3", "4", "5", "6", "7", "8")
_HEADINGS = ("Kindergarten", "First Grade", "Second Grade", "Third Grade", "Fourth Grade",
             "Fifth Grade", "Sixth Grade", "Seventh Grade", "Eighth Grade")
_SCIENCE = re.compile(r"^((?:PS|LS|ESS)\.([K1-8])(?:\.| )\d+\.\d+)\s*(?=[A-Z])(.+)$")
_MATH = re.compile(r"^(NC\.([K1-8])\.?[A-Z]+\. ?\d+)\s*(?=[A-Z])(.+)$")


def _read(lines, subject):
    science = subject == "Science"
    headings = [v.replace("Seventh", "7th") if science else v for v in _HEADINGS]
    end = "K-12 Science, Biology" if science else "North Carolina Math 1"
    headers = []
    rows = []
    seen = set()
    active = False
    for line in lines:
        line = " ".join(line.split())
        if not line:
            continue
        if line == end:
            break
        title = line.removeprefix("K-12 Science, ").removeprefix("K-12 Science - ") if science else line
        if title in headings:
            headers.append(title)
            active = False
            continue
        if not line.startswith("* ") or line.startswith("* Standard:"):
            active = False
            continue
        text = line[2:]
        match = (_SCIENCE if science else _MATH).fullmatch(text)
        if not match:
            if science or text.startswith("NC.") or not active:
                raise ValueError(f"Check North Carolina {subject} bullet or identifier")
            rows[-1][2].append(text)
            continue
        code, grade, statement = match.groups()
        if code in seen or not headers or headings[_GRADES.index(grade)] != headers[-1]:
            raise ValueError(f"Check North Carolina grade and identifier for {code}")
        seen.add(code)
        active = True
        rows.append((grade, code, [statement]))
    else:
        raise ValueError(f"Missing North Carolina {subject} course boundary")
    if headers != headings:
        raise ValueError(f"Check North Carolina {subject} grade order")
    return [((grade,), code, " • ".join(parts)) for grade, code, parts in rows]


def nc_math_2017(body):
    lines = body.decode("utf-8-sig").splitlines()
    if lines[0] != "North Carolina K-12 Mathematics Standard Course of Study":
        raise ValueError("Check NC mathematics header")
    rows = _read(lines, "Math")
    if Counter(g[0] for g, _, _ in rows) != dict(zip(_GRADES, (23, 23, 23, 20, 25, 17, 31, 23, 25), strict=True)):
        raise ValueError("Check NC mathematics grade counts")
    yield from rows


def nc_science_2023(body):
    lines = body.decode("utf-8-sig").splitlines()
    if lines[0] != "North Carolina Standard Course of Study K-12 Science":
        raise ValueError("Check NC science header")
    # Both layouts in this file must agree on every objective, including the
    # unusual spacing in PS.3 1.3. Preserve that label for separate review.
    starts = [i for i, line in enumerate(lines) if line.strip() == "K-12 Science - Kindergarten"]
    if len(starts) != 1:
        raise ValueError("Check second North Carolina science table")
    rows = _read(lines[:starts[0]], "Science")
    if rows != _read(lines[starts[0]:], "Science"):
        raise ValueError("North Carolina science copies disagree")
    if Counter(g[0] for g, _, _ in rows) != dict(zip(_GRADES, (11, 10, 13, 19, 20, 16, 26, 23, 23), strict=True)):
        raise ValueError("Check NC science objective counts")
    yield from rows


NC_READERS = {("NC", "Math"): nc_math_2017, ("NC", "Science"): nc_science_2023}
