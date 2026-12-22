"""North Dakota's shared 6–12 standards, including the elective strands."""
from collections import Counter
from hashlib import sha256
import re

from scripts.standards_dakota import _social


_SHA = "14db21408330f9e3b702ebce9cd1d87c7d71c6e9973115c9ed3dc51a65841a34"
_BAND = ("6", "7", "8", "9", "10", "11", "12")
# Each strand's count of parent statements, and how often its complete
# statement set appears across the source's historical eras or domains.
_COUNTS = {"C": (4, 1), "E": (7, 1), "G": (5, 1), "ND": (4, 1),
           "US": (6, 5), "WH": (6, 4), "SOC": (2, 4), "PSY": (3, 8)}


def _secondary(pages):
    statements = {}
    repeats = Counter()
    for page in pages:
        code = None
        for left, text in page:
            if left == 35 and re.fullmatch(r"[A-Z]+\.6_12\.\d+", text):
                code = text
                statements.setdefault(code, []).append([])
                repeats[code] += 1
            elif 85 <= left <= 98:
                if not code:
                    raise ValueError("North Dakota: orphaned standard")
                statements[code][-1].append(text)
    expected = {f"{strand}.6_12.{i}": count for strand, (total, count) in _COUNTS.items()
                for i in range(1, total + 1)}
    if repeats != expected:
        raise ValueError("North Dakota: check secondary strand and domain totals")
    rows = []
    for code, versions in statements.items():
        texts = {" ".join(parts).removesuffix(" ♦") for parts in versions}
        if len(texts) != 1 or not next(iter(texts)).endswith("."):
            raise ValueError(f"North Dakota: incomplete or conflicting wording for {code}")
        rows.append((_BAND, code, texts.pop()))
    return rows


def _columns(page):
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            text = " ".join("".join(s["text"] for s in line["spans"]).split())
            if text:
                yield round(line["bbox"][0]), text


def north_dakota_social(body):
    if sha256(body).hexdigest() != _SHA:
        raise ValueError("North Dakota: unrecognized social studies publication")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        secondary = _secondary(_columns(doc[n - 1]) for n in range(21, 46))
    yield from _social(body)
    yield from secondary
