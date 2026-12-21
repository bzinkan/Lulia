"""Offline readers for Tennessee's grade-specific publications. High school content retains its course code."""
from __future__ import annotations

import re


_GRADES = "K12345678"
_SCIENCE = ((23, 24), (27, 28), (31, 33), (36, 38), (41, 43), (46, 48), (51, 52), (55, 57), (60, 62))
_MATH = ((3, 6), (10, 12), (17, 20), (25, 30), (36, 40), (46, 50), (53, 57), (60, 64), (67, 70))
_SOCIAL = ((24, 26), (30, 33), (37, 41), (45, 51), (55, 62), (66, 75), (79, 88), (92, 101), (105, 116))
_EXPONENTS = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def _span(part):
    text = part["text"]
    if part["flags"] & 1 and re.fullmatch(r"-?\d+", text.strip()):
        return text.translate(_EXPONENTS)
    return text


def _pages(body, ranges, *, borders=False):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for grade, (start, end) in ranges:
            for number in range(start, end + 1):
                page = doc[number - 1]
                lines = []
                for block in page.get_text("dict", flags=3)["blocks"]:
                    for line in block["lines"]:
                        text = "".join(_span(part) for part in line["spans"]).strip()
                        if text:
                            x, top, _, bottom = line["bbox"]
                            lines.append((x, (top + bottom) / 2, text))
                rules = []
                if borders:
                    # Only the horizontal borders of the identifier column span every content row.
                    for path in page.get_drawings():
                        box = path["rect"]
                        if box.height <= 2 and box.x0 < 90 and 130 < box.x1 <= 150:
                            rules.append(box.y0)
                yield grade, number, lines, rules


def _join(lines):
    return " ".join(" ".join(lines).split())


def _science(body):
    # The DCI heading and its numbered statements can be on different pages.
    counts = dict.fromkeys(_GRADES, 0)
    heading = None
    index = 0
    fragments = []
    for grade, page, lines, _ in _pages(body, zip(_GRADES, _SCIENCE, strict=True)):
        for _, _, line in lines:
            if line == str(page) or line.endswith(": ACADEMIC STANDARDS"):
                continue
            section = re.match(r"([K1-8]\.(?:PS|LS|ESS|ETS)\d):", line)
            entry = re.match(r"(\d+)\)\s*(.*)", line)
            if not (section or entry):
                # Wrapped final words of the PS4 and ETS2 headings.
                if not index and line in {"Transfer", "Science"}:
                    continue
                if not index:
                    raise ValueError(f"Check science text on page {page}")
                fragments.append(line)
                continue
            if index:
                if not _join(fragments):
                    raise ValueError(f"Missing science wording for {heading}.{index}")
                yield (heading[0],), f"{heading}.{index}", _join(fragments)
            if section:
                if section[1][0] != grade or (heading and not index):
                    raise ValueError(f"Check science heading on page {page}")
                heading, index = section[1], 0
            else:
                if not heading or heading[0] != grade or entry[1] != str(index + 1):
                    raise ValueError(f"Check science numbering on page {page}")
                index += 1
                counts[grade] += 1
                fragments = [entry[2]]
    if not index or not _join(fragments) or tuple(counts.values()) != (18, 15, 22, 20, 20, 19, 20, 18, 24):
        raise ValueError("Check Tennessee science totals")
    yield (heading[0],), f"{heading}.{index}", _join(fragments)


def _math(body):
    counts = dict.fromkeys(_GRADES, 0)
    for grade, page, lines, _ in _pages(body, zip(_GRADES, _MATH, strict=True)):
        # Left column contains cluster labels, not standard wording.
        start = 225 if grade in "K1" else 181
        content = [text for x, _, text in lines if x >= start and text != "Content Standards"
                   and not text.startswith("Revised November") and not re.search(r" \([A-Z]{1,3}\)$", text)]
        parts = re.split(r"(?m)^([K1-8]\.[A-Z]+\.[A-Z]\.\d+)\s+", "\n".join(content))
        if len(parts) < 3:
            raise ValueError(f"Missing mathematics standards on page {page}")
        for code, wording in zip(parts[1::2], parts[2::2], strict=True):
            if code[0] != grade or not wording.strip():
                raise ValueError(f"Check mathematics grade or statement on page {page}")
            counts[grade] += 1
            yield (grade,), code, _join([wording])
    if tuple(counts.values()) != (24, 23, 26, 27, 28, 25, 29, 23, 26):
        raise ValueError("Check Tennessee mathematics totals")


def _content_lines(lines):
    """Keep wrapped bullet text with its own column, preserving printed bullet order."""
    items = []
    anchors = sorted({round(x) for x, _, text in lines if text.startswith("•")})
    current = {}
    for x, _, text in lines:
        if text.startswith("•"):
            current[round(x)] = len(items)
            items.append([text])
        elif not current:
            items.append([text])
        else:
            column = max((a for a in anchors if a <= round(x)), default=None)
            if column not in current:
                raise ValueError("Check Tennessee list continuation")
            items[current[column]].append(text)
    return [part for item in items for part in item]


def _social(body):
    counts = dict.fromkeys(_GRADES, 0)
    for grade, page, lines, rules in _pages(body, zip(_GRADES, _SOCIAL, strict=True), borders=True):
        if page in (49, 70):  # part two course descriptions
            continue
        for x, center, code in lines:
            if not (90 < x < 100 and re.fullmatch(r"[K1-8]\.\d\d", code)):
                continue
            counts[grade] += 1
            top = max((y for y in rules if y < center), default=None)
            bottom = min((y for y in rules if y > center), default=None)
            if top is None or bottom is None or code != f"{grade}.{counts[grade]:02d}":
                raise ValueError(f"Check social studies numbering and table borders on page {page}")
            # From grade three, the final column contains subject strand abbreviations.
            words = _content_lines([(left, y, text) for left, y, text in lines
                                    if top < y < bottom and 145 < left < (720 if grade in "K12" else 650)])
            if not words:
                raise ValueError(f"Missing social studies statement for {code}")
            # In 5.24 and 5.35 the line-wrapped statute citation uses a soft hyphen.
            yield (grade,), code, _join(words).replace("49-6\xad 1028", "49-6-1028")
    if tuple(counts.values()) != (20, 26, 32, 31, 41, 54, 62, 65, 75):
        raise ValueError("Check Tennessee social studies totals")
    for course, (first, last, total) in _COURSES.items():
        pages = _pages(body, [(course, (first, last))], borders=True)
        yield from _course_rows(pages, course, total)


# Content only. The six shared practice identifiers recur in each course.
_COURSES = {
    "AAH": (120, 127, 52), "AH": (131, 139, 60), "CI": (143, 146, 27),
    "E": (150, 155, 50), "P": (159, 167, 61), "S": (171, 175, 32),
    "TN": (179, 189, 64), "GC": (193, 199, 35), "US": (203, 219, 95),
    "WG": (223, 230, 53), "W": (234, 245, 89),
}

# The PDF text layer joins these four strand labels to the content column.
_STRAND_ENDS = {"TN.48": " C, E, H, P,", "US.44": " C, E, H, P",
                "WG.40": " C, E, G, H,", "W.38": " C, E, G, H,"}


def _course_rows(pages, course, total):
    count = 0
    for _, page, lines, rules in pages:
        for x, center, code in lines:
            if x >= 145 or not re.fullmatch(r"[A-Z]+\.\d{2}", code):
                continue
            count += 1
            top = max((y for y in rules if y < center), default=None)
            bottom = min((y for y in rules if y > center), default=None)
            if top is None or bottom is None or code != f"{course}.{count:02d}":
                raise ValueError(f"Check Tennessee course and table on page {page}")
            # On page 243 the final line of W.74 extends below its border.
            if code == "W.74":
                bottom += 4
            if code == "W.75":
                top += 4
            parts = _content_lines([(left, y, text) for left, y, text in lines
                                    if top < y < bottom and 145 < left < 650])
            text = _join(parts)
            if code in _STRAND_ENDS:
                suffix = _STRAND_ENDS[code]
                if not text.endswith(suffix):
                    raise ValueError(f"Check strand placement for {code}")
                text = text.removesuffix(suffix)
            if not text or (code == "W.74" and not text.endswith("Yugoslavia")):
                raise ValueError(f"Check content for {code}")
            # Only join a hyphen at a physical line break. Preserve spaced pairs in S.30.
            text = text.replace("\xad ", "-")
            for part in parts[:-1]:
                if part.endswith("-"):
                    text = text.replace(part + " ", part)
            yield ("9", "10", "11", "12"), code, text
    if count != total:
        raise ValueError(f"Check {course} content count")


_ELA_PAGES = (21, 22, 23, 24, 25, 26, 29, 30, 31, 32, 34, 35, 36, 38, 39, 41,
              45, 46, 48, 49, 50, 51, 54, 57, 60, 63, 64, 65, 66, 67, 68, 69)
_ELA_CODE = re.compile(r"^((9-10|11-12|9|10|11|12)\.(?:L|RL|RI|W|SL)\.[A-Z]+\.\d+)\s+(.*)")


# Keep the two complete lower-grade sequences separate from the banded
# high school tables and the kindergarten row with a contradictory prefix.
_LOWER_ELA_PAGES = (9, 11, 13, 15, 17, *range(21, 27), *range(29, 37), 38, 39, 41, 42,
                    45, 46, 48, 49, 50, 51, 54, 56, 57, 59, 60, *range(62, 70))
_LOWER_ELA_CODE = re.compile(r"^([28]\. ?(?:(?:FL|L|RL|RI|W|SL)\.[A-Z]+|TTP)\.\d+[a-c]?)\.? (.+)")


def _lower_ela_page(page, lines):
    words = {}
    current = None
    for x, y, line in lines:
        # Page 60 finishes 8.W.TTP.3 below the usual 731pt cutoff.
        # The chart on 45–51 also has a right-hand cross-reference column.
        if x < 125 or y > (742 if page == 60 else 731) or (45 <= page <= 51 and x > 450):
            continue
        if match := _LOWER_ELA_CODE.fullmatch(line):
            current = match[1].replace(" ", "")
            if current in words:
                raise ValueError(f"Repeated Tennessee ELA code {current}")
            words[current] = [match[2]]
        elif re.match(r"^(?:K|\d+(?:-\d+)?)\.", line):
            current = None
        elif current is not None:
            words[current].append(line)
    for code, elements in words.items():
        text = re.sub(r"- (specific|paragraph)\b", r"-\1", _join(elements))
        if not text[0].isupper() or not text.endswith((".", ")")) or text.count("(") != text.count(")"):
            raise ValueError(f"Check Tennessee ELA text for {code}")
        yield (code[0],), code, text


def _lower_ela(body):
    seen = {"2": set(), "8": set()}
    ranges = ((None, (p, p)) for p in _LOWER_ELA_PAGES)
    for _, page, lines, _ in _pages(body, ranges):
        for grades, code, text in _lower_ela_page(page, lines):
            grade = grades[0]
            if code in seen[grade]:
                raise ValueError(f"Duplicate Tennessee ELA standard {code}")
            seen[grade].add(code)
            yield grades, code, text
    if [len(seen[g]) for g in "28"] != [41, 41] or "8.TTP.1" not in seen["8"]:
        raise ValueError("Check Tennessee lower-grade ELA inventory")


def _ela(body):
    # Existing high school rows. Reading standard 10 has four distinct grade rows.
    counts = dict.fromkeys(("9", "10", "11", "12"), 0)
    for _, page, lines, _ in _pages(body, ((None, (number, number)) for number in _ELA_PAGES)):
        words = {}
        code = None
        for x, y, line in lines:
            if x < 125 or y > 731 or (45 <= page <= 51 and x > 450):
                continue
            match = _ELA_CODE.fullmatch(line)
            if match:
                code = match[1]
                if code in words or ("-" in match[2]) == (page == 41):
                    raise ValueError(f"Check Tennessee ELA scope for {code}")
                words[code] = [match[3]]
            elif re.match(r"^[K1-8]\.", line):
                break
            elif code:
                words[code].append(line)
        for code, fragments in words.items():
            statement = _join(fragments)
            if not statement or not statement.endswith((".", ")")):
                raise ValueError(f"Check ELA wording of {code}")
            grades = tuple(code.split(".")[0].split("-"))
            for grade in grades:
                counts[grade] += 1
            yield grades, code, statement
    if tuple(counts.values()) != (41, 41, 41, 41):
        raise ValueError(f"Check Tennessee ELA grade totals: {counts}")
    yield from _lower_ela(body)


SOUTH_READERS = {
    ("TN", "ELA"): _ela,
    ("TN", "Science"): _science,
    ("TN", "Math"): _math,
    ("TN", "Social Studies"): _social,
}
