"""Read the pinned NGSS topic arrangement only for explicit state adoptions."""
import hashlib
import re
from collections import Counter

_BANDS = {
    "K-2": ("K", "1", "2"), "3-5": ("3", "4", "5"),
    "MS": ("6", "7", "8"), "HS": ("9", "10", "11", "12"),
}
_EXPECTED = {"K": 10, "1": 9, "2": 11, "3": 15, "4": 14, "5": 13, "K-2": 3, "3-5": 3, "MS": 59, "HS": 71}
_CODE = re.compile(r"((K-2|3-5|MS|HS|[K1-5])-(?:PS|LS|ESS|ETS)\d-\d+)\.\s*(.*)")


def _statement_line(spans):
    """Keep the main type size. A few words are split into separate PDF runs."""
    parts = []
    right = None
    for span in spans:
        text = span["text"]
        if span["size"] < 8.8:
            # MS-ESS1-4 ends with a bold period in the footnote type size.
            if text.strip() == "." and "Bold" in span["font"]:
                parts.append(".")
            continue
        if right is not None and span["bbox"][0] - right > 1.5:
            parts.append(" ")
        right = span["bbox"][2]
        parts.append(text)
    return "".join(parts).strip()


def _boxes(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for page in doc:
            active = False
            lines = []
            for block in page.get_text("dict", flags=3)["blocks"]:
                for line in block["lines"]:
                    spans = line["spans"]
                    text = "".join(s["text"] for s in spans)
                    if "Students who demonstrate understanding can" in text:
                        active = True
                    elif active and "performance expectations above" in text:
                        yield page.number + 1, lines
                        active = False
                        lines = []
                    elif active and (main := _statement_line(spans)):
                        lines.append(main)
            if active:
                raise ValueError(f"Unclosed NGSS table on page {page.number + 1}")


def _entries(lines):
    code = band = None
    parts = []
    for line in lines:
        if match := _CODE.fullmatch(line):
            if code:
                yield code, band, parts
            code, band, start = match.groups()
            parts = [start]
        elif not code or re.match(r"^(?:MS|HS|[K1-5])-\w", line):
            raise ValueError("Check NGSS identifier column")
        else:
            parts.append(line)
    if not code:
        raise ValueError("Missing NGSS identifier")
    yield code, band, parts


def ngss(body):
    counts = Counter()
    for page, lines in _boxes(body):
        for code, band, parts in _entries(lines):
            text = " ".join(" ".join(parts).split())
            # The trailing star points to an engineering note outside the expectation.
            if text.endswith(".*"):
                text = text[:-1]
            if not text.endswith(".") or not text[0].isupper() or "[" in text:
                raise ValueError(f"Check NGSS wording on page {page} for {code}")
            counts[band] += 1
            yield _BANDS.get(band, (band,)), code, text
    if counts != _EXPECTED:
        raise ValueError("Incomplete NGSS grade or band")


_NM_CODES = ("1-SS-1 NM", "5-SS-1 NM", "MS-ESS3-3 NM", "HS-LS2-7 NM", "HS-SS-1 NM", "HS-SS-2 NM")


def _state_additions(text):
    # The NM suffix distinguishes state-specific additions from two national codes.
    parts = re.split(r"\([a-d]\) ([A-Z0-9]+-[A-Z]+\d?-\d NM): ", " ".join(text.split()))
    if tuple(parts[1::2]) != _NM_CODES:
        raise ValueError("Check New Mexico state additions")
    for code, item in zip(parts[1::2], parts[2::2], strict=True):
        statement = item.strip().removesuffix(" (2) Middle and high school:")
        if not statement.endswith(".") or " NM:" in statement or not statement[0].isupper():
            raise ValueError(f"Check New Mexico wording for {code}")
        band = code.split("-")[0]
        yield _BANDS.get(band, (band,)), code, statement


def new_mexico(rule, topics):
    """Require both components of 6.29.10.8 NMAC before exposing any comparison."""
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    if not topics or hashlib.sha256(topics).hexdigest() != PUBLICATIONS["nm-science-2018"].companion_sha256:
        raise ValueError("New Mexico requires the pinned NGSS topic PDF")
    if hashlib.sha256(rule).hexdigest() != PUBLICATIONS["nm-science-2018"].sha256:
        raise ValueError("New Mexico rule changed")
    import pymupdf

    with pymupdf.open(stream=rule, filetype="pdf") as pdf:
        additions = list(_state_additions(pdf[0].get_text()))
    yield from ngss(topics)
    yield from additions
