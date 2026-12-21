"""Read only non-overlapping grade tables from Oregon's adopted publications."""
from hashlib import sha256
import re


ELA_HASH = "3f96e6784a3aae9040914201d9d0c356b82e73a92569da8cbcea178a70787341"
MATH_HASH = "3542eebe80fe8f008188c70ad3783c34c28033ea6d18d7ba2023b45d4ae6f68d"
# Keyed by PDF page, including the cover. Each letter is a printed cluster.
_ALGEBRA = {
    4: ("AEE", "AAABBBCCDDD"),
    5: ("AFN", "AAABBCCDDD"),
    6: ("NQ", "AABBB"),
    8: ("GM", "AAAABBBCCCCDDD"),
    10: ("DR", "AAAABBBCCCDDDEE"),
}
# Grades 2, 5, and both secondary bands have printed label conflicts.
_LANGUAGE = {
    "K": (14, 20, 75), "1": (21, 28, 83), "3": (37, 45, 87),
    "4": (46, 54, 85), "6": (72, 79, 77), "7": (80, 87, 74), "8": (88, 95, 76),
}
_ITEM = re.compile(r"([K1-8])\.((?:RF|RI|RL|W|w|SL|L)\.\d+[a-z]?)\*? (.+)")


def _blocks(page, lower, upper):
    for block in page.get_text("blocks"):
        if lower < int(block[1]) < upper and block[4].strip():
            yield " ".join(block[4].split())


def _math_page(number, blocks):
    domain, letters = _ALGEBRA[number]
    expected = [f"HS.{domain}.{letter}.{i}" for i, letter in enumerate(letters, 1)]
    parts = re.split(r"\b(HS\.[A-Z]+\.[A-Z](?:\.\d+)?) ", " ".join(blocks))
    # Cluster titles and the first numbered objective can share a PDF block.
    rows = [(code, text.strip()) for code, text in zip(parts[1::2], parts[2::2], strict=True)
            if code[-1].isdigit()]
    if ([code for code, _ in rows] != expected
            or any(not text.endswith(".") or "HS." in text for _, text in rows)):
        raise ValueError(f"Check Oregon math page {number}")
    for code, text in rows:
        yield ("9", "10", "11", "12"), code, text


def high_school_math(body):
    if sha256(body).hexdigest() != MATH_HASH:
        raise ValueError("Unexpected Oregon secondary math file")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for number in _ALGEBRA:
            yield from _math_page(number, _blocks(pdf[number - 1], 100, 710))


def _ela_rows(grade, blocks):
    seen = set()
    for text in blocks:
        match = _ITEM.fullmatch(text)
        if not match:
            continue
        printed, suffix, statement = match.groups()
        code = f"{printed}.{suffix}"
        if printed != grade or code.upper() in seen:
            raise ValueError(f"Repeated or misplaced Oregon ELA item {code}")
        seen.add(code.upper())
        if statement.startswith(("(Not applicable", "(Begins in grade", "(There is not a grade")):
            continue
        # Asterisks are revision or continuing-skill annotations.
        yield (grade,), code, statement.removesuffix("*").rstrip()


def oregon_ela(body):
    if sha256(body).hexdigest() != ELA_HASH:
        raise ValueError("Unexpected Oregon ELA file")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for grade, (first, last, count) in _LANGUAGE.items():
            blocks = (t for n in range(first, last + 1) for t in _blocks(pdf[n - 1], 90, 718))
            rows = list(_ela_rows(grade, blocks))
            if len(rows) != count:
                raise ValueError(f"Check Oregon ELA grade {grade}: {len(rows)}")
            yield from rows
