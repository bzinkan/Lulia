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


# The June 2019 curriculum file has distinct RL.9 and RI.9 labels on
# consecutive pages. The assessment file used for the younger grades repeats
# RL.9 in the informational table. Do not splice the two editions together.
HIGH_SCHOOL_ELA_HASH = "f9e57f56f3a717f160636a2f2f19c79b0c4f32bbe1a71a5c7a9ac1d0cf20b006"
# Exact printed sequence per PDF page, including reserved RL.8 and lowercase w.
_HIGH_ELA = {
    77: "RL.1 RL.2 RL.3 RL.4 RL.5 RL.6 RL.7 RL.8 RL.9 RL.10",
    78: "RI.1 RI.2 RI.3 RI.4 RI.5 RI.6 RI.7 RI.8 RI.9 RI.10",
    79: "W.1 W.1a W.1b W.1c W.1d W.1e W.1f W.2 W.2a W.2b W.2c",
    80: "W.2d W.2e W.2f W.3 W.3a W.3b W.3c w.3d W.3e W.4 W.5 W.6 W.7 W.8",
    81: "W.9 W.10 L.1 L.1a L.1b L.2 L.2a L.2b L.2c L.3 L.3a L.4",
    82: "L.4a L.4b L.4c L.4d L.5 L.5a L.5b L.6 SL.1 SL.1a SL.1b SL.1c",
    83: "SL.1d SL.2 SL.3 SL.4 SL.5 SL.6",
}


def _high_ela_rows(pages):
    rows = []
    for number, labels in _HIGH_ELA.items():
        entries = [line.partition(" ") for line in pages[number] if line.startswith("9-10.")]
        codes = [token.removesuffix("*") for token, _, _ in entries]
        if codes != [f"9-10.{label}" for label in labels.split()]:
            raise ValueError(f"Check Oregon ELA codes on page {number}")
        for code, (_, _, statement) in zip(codes, entries, strict=True):
            statement = statement.removesuffix("*").rstrip()
            if code == "9-10.RL.8":
                if statement != "(Not applicable to literature)":
                    raise ValueError("Check Oregon ELA reserved RL.8")
                continue
            if code == "9-10.RL.10":
                continuation = next(iter(pages[78]), "")
                if (not statement.endswith("as needed at")
                        or not continuation.startswith("the high end of the range. By the end of grade 10,")
                        or not continuation.endswith("independently and proficiently.")):
                    raise ValueError("Check Oregon ELA RL.10 continuation on page 78")
                statement += " " + continuation
            if not statement.endswith((".", ".)")) or "9-10." in statement:
                raise ValueError(f"Check Oregon ELA statement {code}")
            rows.append((("9", "10"), code, statement))
    return rows


def high_school_ela(body):
    if sha256(body).hexdigest() != HIGH_SCHOOL_ELA_HASH:
        raise ValueError("Unexpected Oregon secondary ELA file")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        pages = {n: list(_blocks(pdf[n - 1], 60, 735)) for n in _HIGH_ELA}
        yield from _high_ela_rows(pages)
