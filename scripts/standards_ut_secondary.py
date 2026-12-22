"""Utah's two middle-school courses, with separate evidence for grade placement."""
from hashlib import sha256
import re


_PUBLICATION = "224e8b43f42ded3a3ca5d47649ec3ea4029054d6b21d6967bd3a52d647f323d7"
# The guides anchor the comparison grades. R277-700-5 leaves the order local.
_GUIDES = {
    "7": ("SEVENTH GRADE", "UTAH STUDIES", "1154d9b5ef0fb1dbced43256bdbd637c966e55438f567e4e4dc4b26e0e458af4"),
    "8": ("EIGHTH GRADE", "U.S. HISTORY I", "707982a4c04649bf037bd1df8c430c430f9299a8b3d38265e75207e8229ed1e0"),
}
# PDF pages count the cover. The two courses restart the strand numbers.
_COURSES = {
    "7": ("UT", "UTAH STUDIES", 9, 16, (5, 8, 4, 6, 5)),
    "8": ("U.S. I", "UNITED STATES HISTORY I", 17, 24, (4, 4, 4, 4, 3, 4, 4)),
}


def _lines(page):
    return [" ".join(line.split()) for line in page.get_text().splitlines() if line.strip()]


def _check_guides(guides):
    import pymupdf

    if not isinstance(guides, dict) or set(guides) != set(_GUIDES):
        raise ValueError("Expected Utah parent guides for both grades 7 and 8")
    for grade, (title, course, digest) in _GUIDES.items():
        body = guides[grade]
        if not body or sha256(body).hexdigest() != digest:
            raise ValueError(f"Check Utah grade {grade} parent guide digest")
        with pymupdf.open(stream=body, filetype="pdf") as guide:
            if len(guide) != 12 or _lines(guide[0])[:1] != [title]:
                raise ValueError(f"Check Utah grade {grade} guide title")
            lines = _lines(guide[10])
            if not any(pair == ("SOCIAL STUDIES", course) for pair in zip(lines, lines[1:])):
                raise ValueError(f"Check Utah grade {grade} social studies course")


def _course(grade, pages):
    prefix, title, first, last, counts = _COURSES[grade]
    expected = []
    for strand, total in enumerate(counts, 1):
        expected.append(f"{prefix} Strand {strand}")
        expected.extend(f"{prefix} Standard {strand}.{n}" for n in range(1, total + 1))

    # A strand heading closes the preceding statement before background
    # paragraphs or guiding questions. A page break alone does not (UT 1.2).
    markers = []
    for page in range(first, last + 1):
        lines = pages[page]
        if (len(lines) < 3 or lines[0] != "UTAH CORE STATE STANDARDS for SOCIAL STUDIES"
                or lines[-1] != f"{title} | {page - 8}" or (page == first and lines[1] != title)):
            raise ValueError(f"Check Utah course heading and footer on page {page}")
        for line in lines[1:-1]:
            if " Strand " in line or " Standard " in line or line.startswith("\uf06e"):
                label, separator, text = line.removeprefix("\uf06e ").partition(": ")
                if not separator or not text:
                    raise ValueError(f"Check Utah social studies marker on page {page}")
                markers.append((label, page, [text]))
            elif markers:
                markers[-1][2].append(line)

    if [label for label, _, _ in markers] != expected:
        raise ValueError(f"Check Utah {title} strand and standard numbering")
    for code, page, parts in markers:
        if " Standard " not in code:
            continue
        # Lowercase-to-lowercase wraps in the pinned numbered paragraphs
        # divide single words. Leave ordinary compound hyphens untouched.
        text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", "\n".join(parts)).replace("\n", " ")
        if (not text.startswith("Students will ") or "]" in text or "?" in text
                or not text.endswith(")" if grade == "7" else ".")):
            raise ValueError(f"Incomplete Utah statement {code}")
        yield grade, code, text, page


def evidence(body, grade_guides):
    """Return grade, literal course identifier, statement and starting PDF page."""
    import pymupdf

    if sha256(body).hexdigest() != _PUBLICATION:
        raise ValueError("Check Utah secondary social studies publication")
    _check_guides(grade_guides)
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 58 or "Adopted December 2016" not in _lines(doc[2]):
            raise ValueError("Check Utah secondary social studies edition")
        pages = {page: _lines(doc[page - 1]) for page in range(9, 25)}
        return [entry for grade in _COURSES for entry in _course(grade, pages)]


def utah_secondary(body, grade_guides):
    for grade, code, text, _ in evidence(body, grade_guides):
        yield (grade,), code, text
