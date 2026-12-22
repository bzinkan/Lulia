"""Indiana grade PDFs for 2026–27. The source registry separately pins each file."""
from __future__ import annotations

import re

# Domain order and lengths come from the grade tables. A missing or repeated
# identifier must stop the comparison even if the overall row count is unchanged.
_MATH = {
    "K": dict(NS=7, CA=4, G=1, M=2, DA=1),
    "1": dict(NS=4, CA=4, G=3, M=3, DA=1),
    "2": dict(NS=5, CA=4, G=4, M=6, DA=1),
    "3": dict(NS=6, CA=8, G=3, M=6, DA=1),
    "4": dict(NS=7, CA=9, G=3, M=4, DA=2),
    "5": dict(NS=4, CA=11, G=1, M=5, DA=2),
    "6": dict(NS=8, RP=5, AF=5, GM=4, DS=3),
    "7": dict(NS=7, RP=3, AF=6, GM=3, DSP=5),
    "8": dict(NS=4, AF=8, GM=3, DSP=5),
}
_SOCIAL = {
    "K": dict(H=4, C=2, G=5, E=3),
    "1": dict(H=8, C=5, G=5, E=3),
    "2": dict(H=7, C=5, G=6, E=5),
    "3": dict(H=8, C=5, G=8, E=8),
    "4": dict(H=15, C=5, G=8, E=4),
    "5": dict(H=17, C=8, G=10, E=5),
    "6": dict(H=15, C=7, G=3, E=4),
    "7": dict(H=14, C=3, G=9, E=2),
    "8": dict(H=26, C=7, G=7, E=4),
}
_HEADINGS = {
    "Number Sense": "NS",
    "Computation and Algebraic Thinking": "CA",
    "Geometry": "G",
    "Measurement": "M",
    "Data Analysis": "DA",
    "Ratios and Proportional Reasoning": "RP",
    "Algebra and Functions": "AF",
    "Geometry and Measurement": "GM",
    "Data Analysis and Statistics": "DS",
    "Data Analysis, Statistics, and Probability": "DSP",
    "Domain 1: History": "H",
    "Domain 2: Civics and Government": "C",
    "Domain 3: Geography": "G",
    "Domain 4: Economics": "E",
}
_HEADER = re.compile(r"(\d{4}) Indiana Academic Standards: (Kindergarten|Grade [1-8]) (Mathematics|Social Studies)")
_CODE = re.compile(r"([K1-8])\.([A-Z]+)\.(\d+)")


def _grade_rows(pages, year, title, totals):
    """Read one grade, joining statements across page breaks and excluding domain introductions."""
    grade = current = domain = None
    domains, statements = [], {}
    for number, text in pages:
        lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
        head = _HEADER.fullmatch(lines[0]) if lines else None
        if not head or head[1] != year or head[3] != title or lines[-1] != str(number):
            raise ValueError(f"Check Indiana {title} edition and page {number}")
        page_grade = "K" if head[2] == "Kindergarten" else head[2][-1]
        if grade and grade != page_grade:
            raise ValueError("Mixed Indiana grades")
        grade = page_grade
        for line in lines[1:-1]:
            if line in _HEADINGS:
                # Both Geography and Geometry use G in the identifier.
                if line.startswith("Domain ") != (title == "Social Studies"):
                    raise ValueError("Unexpected Indiana subject heading")
                domain = _HEADINGS[line]
                domains.append(domain)
                current = None
            elif match := _CODE.fullmatch(line):
                if match[1] != grade or match[2] != domain or line in statements:
                    raise ValueError(f"Check Indiana grade, domain or duplicate for {line}")
                current = line
                statements[current] = []
            elif line.startswith("Domain ") or re.match(r"[K0-9]+\.[A-Z]+\.", line):
                raise ValueError(f"Unexpected Indiana table boundary on page {number}")
            elif current and line.startswith("Learning Outcome:"):
                raise ValueError("Missing Indiana domain heading")
            elif current:
                statements[current].append(line)

    if grade is None or domains != list(totals[grade]):
        raise ValueError("Missing or out-of-order Indiana domains")
    expected = [f"{grade}.{key}.{n}" for key, size in totals[grade].items() for n in range(1, size + 1)]
    if list(statements) != expected:
        raise ValueError("Missing or out-of-order Indiana identifiers")
    for code, pieces in statements.items():
        # Preserve IDOE's printed essential marker, punctuation and bracketed notes.
        body = " ".join(pieces)
        if not re.fullmatch(r'[A-Z].*\.(?:"?\])?(?:\s*\(E\))?', body):
            raise ValueError(f"Check incomplete Indiana statement {code}")
        yield (grade,), code, body


def _indiana(body, first, year, title, totals):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        pages = ((n, doc[n - 1].get_text()) for n in range(first, len(doc) + 1))
        yield from _grade_rows(pages, year, title, totals)


# Start after shared mathematical processes and K–8 introductory material.
# Grade 6 Middle School Civics has a separate course PDF and identifiers.
INDIANA_READERS = {
    ("IN", "Math"): lambda body: _indiana(body, 6, "2023", "Mathematics", _MATH),
    ("IN", "Social Studies"): lambda body: _indiana(body, 5, "2026", "Social Studies", _SOCIAL),
}
