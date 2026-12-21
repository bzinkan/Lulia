"""Minnesota's 2021 social studies benchmarks in the state library's final PDF."""
from collections import Counter
import re

_TOTALS = dict(zip("K123456789", (19, 20, 20, 20, 22, 26, 34, 35, 35, 167)))
_CODE = re.compile(r"[K1-9]\.[1-5]\.\d{1,2}\.\d{1,2}")


def _lines(page):
    for block in page.get_text("dict", flags=3)["blocks"]:
        for line in block["lines"]:
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            if text:
                x, y = line["bbox"][:2]
                yield round(x), round(y), text


def _benchmarks(lines):
    """Read the Benchmark column, leaving the repeated Standard column out."""
    rows = {}
    for x, y, text in lines:
        if x in (93, 126, 217, 379, 432):
            if x in rows.setdefault(y, {}):
                raise ValueError("Overlapping Minnesota social studies cells")
            rows[y][x] = text
    code = None
    records = []
    for _, row in sorted(rows.items()):
        if row.get(379) == "Code" and row.get(432) == "Benchmark":
            continue
        if 379 in row:
            # Longer history identifiers and the first benchmark line sometimes
            # share one PDF text run. Preserve both sides of the split.
            code, _, first = row[379].partition(" ")
            if not _CODE.fullmatch(code):
                raise ValueError(f"Unknown Minnesota benchmark identifier {code}")
            grade, strand, standard, _ = code.split(".")
            if (row.get(93) != grade or not row.get(126, "").startswith(strand + ".")
                    or not row.get(217, "").startswith(standard + ".")):
                raise ValueError(f"Check Minnesota grade, strand and standard for {code}")
            if bool(first) == (432 in row):
                raise ValueError(f"Check Minnesota benchmark start for {code}")
            records.append((code, [first or row[432]]))
        elif 93 in row or (432 in row and not code):
            raise ValueError("Missing Minnesota benchmark identifier")
        elif 432 in row:
            records[-1][1].append(row[432])
    if not records:
        raise ValueError("No Minnesota benchmarks on this page")
    for code, parts in records:
        text = re.sub(r"(?<![-–—])\n", " ", "\n".join(parts)).replace("\n", "")
        # Page 86 ends with a parenthetical note after the sentence.
        ending = ". (Demographic transition models)" if code == "9.3.15.2" else "."
        if not text.endswith(ending) or "\ufffd" in text:
            raise ValueError(f"Incomplete Minnesota benchmark {code}")
        yield code, text


def _social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 110 or "2021 Minnesota" not in doc[0].get_text():
            raise ValueError("Unexpected Minnesota social studies edition")
        totals = Counter()
        for page in range(9, 110):
            for code, text in _benchmarks(_lines(doc[page])):
                grade = code[0]
                # The publication labels every 9–12 benchmark with a leading 9.
                if (grade == "9") != (page >= 68):
                    raise ValueError(f"Unexpected Minnesota grade band for {code}")
                totals[grade] += 1
                yield ("9", "10", "11", "12") if grade == "9" else (grade,), code, text
        if totals != _TOTALS:
            raise ValueError("Unexpected Minnesota grade counts")


MINNESOTA_READERS = {("MN", "Social Studies"): _social}
