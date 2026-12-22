"""Connecticut's K–8 mathematics table. Read JSON only, never run site scripts."""
from collections import Counter
from html import unescape
import json
import re
from string import ascii_lowercase

_COUNTS = dict(zip("K12345678", (22, 21, 26, 25, 28, 26, 29, 24, 28), strict=True))
_EXPONENT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def _math_text(value):
    # Superscripts encode a stacked fraction and temperatures as well as
    # exponents and footnote markers. Stripping all tags changes the math.
    value = value.replace("<sup>1/2</sup>/<sub>1/4</sub>", "(1/2)/(1/4)")
    value = value.replace("<sup>o</sup>C", "°C")
    value = re.sub(r"<sup>(-?\d+)</sup>", lambda m: m[1].translate(_EXPONENT), value)
    if value.count('<ol type="a">') != value.count("</ol>") or value.count("<li>") > 26:
        raise ValueError("Unexpected Connecticut math subparts")
    labels = iter(ascii_lowercase)
    value = re.sub(r"<li>", lambda _: f" {next(labels)}. ", value)
    # 7.G.B.5 and 7.SP.C.5 both end with a stray closing li.
    value = re.sub(r'</?(?:i|em)>|<ol type="a">|</(?:li|ol)>', "", value)
    if "<" in value or ">" in value or "\ufffd" in value or not value.strip():
        raise ValueError("Check Connecticut math notation")
    return " ".join(unescape(value).split())


def _entry(row):
    grade, code = str(row["Grade"]), row["StandardCode"]
    match = re.fullmatch(r"CCSS\.Math\.Content\.([K1-8])\.[A-Z]+\.[A-E]\.\d+", code)
    if not match or match[1] != grade:
        raise ValueError(f"Unexpected Connecticut math code for {grade}: {code}")
    return (grade,), code, _math_text(row["Standard"])


def connecticut_math(body):
    document = body.decode("utf-8")
    marker = "const mathDataset = "
    if document.count(marker) != 1:
        raise ValueError("Cannot identify Connecticut math table")
    source = document.split(marker, 1)[1]
    table, end = json.JSONDecoder().raw_decode(source)
    if not source[end:].lstrip().startswith(";") or not isinstance(table, list):
        raise ValueError("Unexpected Connecticut math table format")
    rows = [_entry(row) for row in table]
    counts = Counter(grades[0] for grades, _, _ in rows)
    if counts != _COUNTS or len({code for _, code, _ in rows}) != len(rows):
        raise ValueError("Check Connecticut math grade scope or duplicate codes")
    return rows
