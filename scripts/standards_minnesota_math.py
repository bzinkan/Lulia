"""Minnesota's 2007 Mathematics K–12, legislative library copy, pp. 3–45.

The Department of Education lists this edition through 2026–27. The printed
grade column on pp. 35–45 explicitly lists 9, 10 and 11. Do not infer grade
12 from the title or import the later 2022 standards into this comparison.
"""
import re

# Counts by grade, strand and standard, in published table order. High school
# has no strand 1. The last grade marker names three grades in a single cell.
_COUNTS = {
    "K": ((5, 2), (1,), (3, 2)),
    "1": ((7, 3), (1, 4), (2, 3)),
    "2": ((5, 6), (1, 2), (2, 2, 2)),
    "3": ((5, 5, 3), (1, 2), (2, 3, 4), (1,)),
    "4": ((6, 7), (1, 2), (2, 4, 4), (1,)),
    "5": ((4, 5, 4), (2, 1, 3), (2, 4), (2,)),
    "6": ((7, 4, 5), (2, 1, 2), (3, 3, 2), (4,)),
    "7": ((5, 6), (2, 4, 3, 2), (2, 4), (2, 1, 3)),
    "8": ((5,), (5, 5, 2, 9), (3, 3), (3,)),
    "9": ((), (9, 6, 7, 8), (5, 5, 8, 7), (4, 3, 9)),
}
_PAGE_COUNTS = (
    11, 13, 7, 9, 7, 9, 7, 8, 8, 9, 5, 8, 9, 9, 8, 6, 7, 9, 5, 8, 7, 8,
    6, 5, 6, 6, 5, 5, 7, 7, 8, 3, 9, 6, 7, 6, 6, 7, 6, 8, 7, 7, 2,
)
_CODE = re.compile(r"([K1-9]\.[1-4]\.\d+\.\d+)(?: (.+))?")

# The PDF puts equation pieces in drawing order. Restore only the exact runs
# checked visually on these pages. The two initial functions on p. 36 have
# identical extracted glyphs but different drawn radical and absolute bars.
_MATH = {
    "1.2.2.3": (("2 + 4 = \ufffd 3 + \ufffd = 7 5 = \ufffd – 3.", "2 + 4 = □\n3 + □ = 7\n5 = □ – 3."),),
    "6.3.1.1": (("cm 2 and cm 3 .", "cm² and cm³."),),
    "6.3.1.3": (("cm 2 .", "cm²."),),
    "7.1.1.1": (("22 7", "22/7"),),
    "7.2.1.1": (("y k x = or y kx = .", "y/x = k or y = kx."), ("( xy k = or k x y = )", "(xy = k or y = k/x)")),
    "7.3.1.1": (("π .", "π."),),
    "8.2.1.1": (("f ( x )", "f(x)"),),
    "8.2.1.3": (("( ) f x mx b = +", "f(x) = mx + b"),),
    "8.2.1.4": (("( ) f x mx b = + ,", "f(x) = mx + b,"),),
    "8.2.1.5": (("( ) x f x ab = ,", "f(x) = ab^x,"),),
    "8.2.2.3": (("f (x) = mx + b", "f(x) = mx + b"),),
    "9.2.1.5": (("f (x) = ax 2 + bx + c", "f(x) = ax² + bx + c"),
                ("f (x) = a(x – h) 2 + k ,", "f(x) = a(x – h)² + k,")),
    "9.2.2.6": (("( ) f x x = , ( ) f x x = , ( ) 1 x f x = , f (x) = x 3 ,",
                 "f(x) = √x, f(x) = |x|, f(x) = 1/x, f(x) = x³,"),
                ("( ) 2 4 x x f = − + .", "f(x) = √(x − 2) + 4.")),
    "9.2.3.6": (("n th roots", "nᵗʰ roots"),),
    "9.3.1.4": (("k, k 2 and k 3 ,", "k, k² and k³,"),),
    "9.3.4.5": (("( h , k ), ( x – h ) 2 + ( y – k ) 2 = r 2 ,", "(h, k), (x – h)² + (y – k)² = r²,"),),
}


def _expected():
    return [f"{grade}.{strand}.{standard}.{number}"
            for grade, strands in _COUNTS.items()
            for strand, standards in enumerate(strands, 1)
            for standard, size in enumerate(standards, 1)
            for number in range(1, size + 1)]


def _statement(code, pieces):
    text = re.sub(r"(?<!-)\n", " ", "\n".join(pieces)).replace("\n", "")
    for run, replacement in _MATH.get(code, ()):
        if text.count(run) != 1:
            raise ValueError(f"Check Minnesota math formula for {code}")
        text = text.replace(run, replacement)
    if not re.fullmatch(r"[A-Z].*\.", text, re.S) or re.search("[\ufffd\ue000-\uf8ff]", text):
        raise ValueError(f"Check incomplete Minnesota math benchmark {code}")
    return text


def _page(spans, expected):
    # The table is encoded by cell, not by line. Read in document order.
    # A short first line sometimes shares its text run with the identifier.
    records, labels = [], []
    examples = False
    for x, y, size, text in spans:
        if 70 <= x < 89 and 89 <= y < 720:
            labels.append(text)
        if x < 232 or y < 55 or y >= 720 or text in ("No.", "Benchmark", "No. Benchmark"):
            continue
        if x < 268:
            match = _CODE.fullmatch(text)
            if not match or x not in (235, 236) or round(size) != 11:
                raise ValueError("Check Minnesota math identifier column")
            records.append((match[1], []))
            examples = False
            if not match[2]:
                continue
            text = match[2]
        if not records:
            raise ValueError("Missing Minnesota math identifier")
        code, parts = records[-1]
        # Examples are in the same cell but start a separate nine-point paragraph.
        if x < 275 and size < 10 and text.startswith("For example"):
            examples = True
        if not examples:
            if code not in _MATH and (round(size) != 11 or x > 272):
                raise ValueError(f"Unexpected Minnesota math layout for {code}")
            parts.append(text)
    if not expected or [code for code, _ in records] != expected:
        raise ValueError("Minnesota math identifiers missing, reordered or repeated")
    grades = list(dict.fromkeys(code[0] for code in expected))
    if labels != (["9,", "10,", "11"] if grades == ["9"] else grades):
        raise ValueError("Check Minnesota math grade column")
    for code, pieces in records:
        yield (("9", "10", "11") if code[0] == "9" else (code[0],)), code, _statement(code, pieces)


def _spans(page):
    for block in page.get_text("dict", flags=3)["blocks"]:
        for line in block["lines"]:
            for span in line["spans"]:
                text = " ".join(span["text"].split())
                if text:
                    x, y = span["bbox"][:2]
                    yield round(x), round(y), span["size"], text


def _math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 45 or "Mathematics K-12 2007 version" not in " ".join(doc[0].get_text().split()):
            raise ValueError("Unexpected Minnesota mathematics edition")
        expected = _expected()
        offset = 0
        for page, count in enumerate(_PAGE_COUNTS, 3):
            spans = list(_spans(doc[page - 1]))
            heading = " ".join(text for _, _, _, text in spans[:6])
            if not heading.startswith(f"Minnesota K-12 Academic Standards in Mathematics Page {page} of 45 "
                                      "September 22, 2008 Strand Standard No. Benchmark"):
                raise ValueError(f"Check Minnesota math header on page {page}")
            yield from _page(spans, expected[offset:offset + count])
            offset += count
        if offset != len(expected):
            raise ValueError("Missing Minnesota math pages")


MINNESOTA_MATH_READERS = {("MN", "Math"): _math}
