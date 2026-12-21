"""Illinois Board tables for English and math. Read each grade from its row."""

from __future__ import annotations

import re


_COLUMNS = {"ELA": (30, 72, 135, 198), "Math": (41, 83, 125, 189)}
_BANDS = {"9-10": ("9", "10"), "11-12": ("11", "12"), "9-12": ("9", "10", "11", "12")}
_COUNTS = {
    "ELA": dict(zip(("K", "1", "2", "3", "4", "5", "6", "7", "8", "9-10", "11-12"),
                    (41, 41, 40, 42, 43, 43, 41, 41, 41, 41, 41), strict=True)),
    "Math": dict(zip(("K", "1", "2", "3", "4", "5", "6", "7", "8", "9-12"),
                     (22, 21, 26, 25, 28, 26, 29, 24, 28, 155), strict=True)),
}


def _rows(subject, page):
    columns = _COLUMNS[subject]
    row = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            x = round(line["bbox"][0])
            spans = line["spans"]
            if x not in columns or spans[0]["font"] not in {"ArialMT", "Arial"}:
                continue
            text = " ".join("".join(s["text"] for s in spans).split())
            if not text:
                continue
            if x == columns[0] and row:
                yield _row(subject, page.number + 1, row)
                row = []
            if x != columns[min(len(row), 3)]:
                raise ValueError(f"Illinois {subject} column order changed")
            row.append(text)
    if not row:
        raise ValueError(f"No Illinois {subject} records on page {page.number + 1}")
    yield _row(subject, page.number + 1, row)


def _row(subject, page, fields):
    grade, strand, number, *parts = fields
    if not parts:
        raise ValueError("Illinois table row has no statement")
    if grade == "K-12" or strand in {"W.HST", "R.H", "R.ST"}:
        return None  # Anchors, mathematical practices and discipline-specific literacy.
    if grade not in _COUNTS[subject] or not re.fullmatch(r"(?:[A-Z]+\.)?\d+(?:\.?[a-z])?", number):
        raise ValueError("Check Illinois grade or standard number")
    code = f"CC.{grade}.{strand}.{number}"
    raw = "".join(s if s.endswith("-") else s + " " for s in parts).strip()
    # Page 19 repeats the preceding SL row's metadata. The explicit identifier
    # and the following language subparts agree. Keep this parent on review.
    if subject == "ELA" and page == 19 and code == "CC.3.SL.6" and raw.startswith("CC.3.L.1 "):
        code = "CC.3.L.1"
    if subject == "Math" and code in {"CC.8.NS.1", "CC.9-12.F.LE.1b"}:
        prefix = code + "."
    else:
        prefix = code + " "
    if not raw.startswith(prefix) or not raw[len(prefix):].strip():
        raise ValueError(f"Verify Illinois {subject} printed identifier {code} on page {page}")
    return grade, code, raw[len(prefix):].strip()


def _families(entries):
    """Group printed children only with an explicitly present parent in order."""
    label, parent, pieces = None, None, []
    seen = set()
    for entry in entries:
        if entry is None:
            continue
        grade, code, statement = entry
        if code in seen:
            raise ValueError(f"Duplicate Illinois code {code}")
        seen.add(code)
        if code[-1].isdigit():
            if parent:
                yield label, parent, " ".join(pieces)
            label, parent, pieces = grade, code, [statement]
        else:
            if code[:-1].rstrip(".") != parent:
                raise ValueError(f"Missing Illinois parent for {code}")
            pieces.append(f"{code} {statement}")
    if parent:
        yield label, parent, " ".join(pieces)


def _read(body, subject):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != (67 if subject == "ELA" else 52):
            raise ValueError(f"Check Illinois {subject} page count")
        entries = (entry for page in doc for entry in _rows(subject, page))
        counts = dict.fromkeys(_COUNTS[subject], 0)
        for grade, code, statement in _families(entries):
            counts[grade] += 1
            yield _BANDS.get(grade, (grade,)), code, statement
        if counts != _COUNTS[subject]:
            raise ValueError(f"Check Illinois {subject} grade totals")


def illinois_math(body):
    return _read(body, "Math")


def illinois_ela(body):
    return _read(body, "ELA")
