"""Wisconsin DPI's 2017 science performance indicators, for offline comparison only."""

from __future__ import annotations

from scripts.standards_gulf import _join, _pages


_HEADERS = ("K-2", "3-5", "6-8 (m)", "9-12 (h)")
_BANDS = {"K-2": ("K", "1", "2"), "3-5": ("3", "4", "5"),
          "m": ("6", "7", "8"), "h": ("9", "10", "11", "12")}
# Two cells reprint an identifier that belongs to another learning priority.
# Keep the matching occurrence only, with SOURCE_REVIEW holds. Do not invent
# the intended code or append the conflicting text as a continuation.
_MISPRINTS = {(66, "LS4.C", "SCI.LS4.A.3"), (81, "PS4.A", "SCI.PS4.C.m")}


def _grades(code, column):
    suffix = code.rsplit(".", 1)[-1]
    grades = _BANDS.get(suffix, tuple(suffix.split(",")))
    band = ("K-2", "3-5", "m", "h")[column]
    if suffix == band or (column < 2 and (len(grades) == 1 or suffix == "3,4")
                          and all(g in _BANDS[band] for g in grades)):
        return grades
    raise ValueError(f"Wisconsin grade column disagrees with {code}")


def _cells(number, lines):
    headings = sorted((x, text) for x, _, size, text in lines if x > 165 and size == 11
                      and text in _HEADERS)
    if tuple(label for _, label in headings) != _HEADERS:
        raise ValueError(f"Wisconsin grade headings on page {number}")
    sections = [text.split(":")[0].removeprefix("Standard SCI.") for _, _, _, text in lines
                if text.startswith("Standard SCI.")]
    rows = sorted((y, text.removeprefix("SCI.").removesuffix(":")) for x, y, size, text in lines
                  if x < 165 and size == 11 and text.endswith(":"))
    if len(sections) != 1 or not rows:
        raise ValueError(f"Wisconsin learning priority on page {number}")
    columns = [[] for _ in headings]
    for x, y, size, text in lines:
        if x <= 165 or size not in (9, 10):
            continue
        matches = [i for i, (left, _) in enumerate(headings) if abs(x - left) < 4]
        if len(matches) != 1:
            raise ValueError(f"Wisconsin table alignment on page {number}")
        columns[matches[0]].append((y, text))
    for i, (top, priority) in enumerate(rows):
        end = rows[i + 1][0] if i + 1 < len(rows) else float("inf")
        continued = any(x < 165 and size == 11 and top <= y < end and "(cont’d)" in text
                        for x, y, size, text in lines)
        for column, data in enumerate(columns):
            cells = {}
            active = None
            for y, text in sorted(data):
                if y < rows[0][0]:
                    raise ValueError(f"Wisconsin text before first priority on page {number}")
                if not top <= y < end:
                    continue
                if text.startswith("SCI."):
                    if text in cells:
                        raise ValueError(f"Wisconsin duplicate indicator {text}")
                    active = text
                    cells[active] = []
                elif active:
                    cells[active].append(text)
                else:
                    raise ValueError(f"Wisconsin text without an indicator on page {number}")
            for code, parts in cells.items():
                grades = _grades(code, column)
                if (number, priority, code) in _MISPRINTS:
                    continue
                parent = code[4:].rsplit(".", 1)[0]
                # Printed p. 60 also calls Biodiversity and Humans LS1.D
                # within LS4. Keep the printed identifiers under review.
                held = number == 66 and priority == "LS1.D" and code in {
                    "SCI.LS1.D.2", "SCI.LS4.D.3", "SCI.LS4.D.m", "SCI.LS4.D.h"}
                if not held and (priority != parent or parent.split(".")[0] != sections[0]):
                    raise ValueError(f"Wisconsin learning priority disagrees with {code}")
                yield code, grades, continued, parts


def _indicators(pages):
    records, previous = {}, {}
    for number, lines in pages:
        # The interleaved example three-dimensional performance indicators
        # illustrate instruction. They are not additional WSS grade tables.
        if not any(text.startswith("Performance Indicators (by Grade") for *_, text in lines):
            continue
        for code, grades, continued, parts in _cells(number, lines):
            if not parts:
                raise ValueError(f"Wisconsin missing indicator text for {code}")
            if continued:
                if previous.get(code) != number - 1:
                    raise ValueError(f"Wisconsin broken continuation for {code}")
                records[code][1].extend(parts)
            elif code in records:
                raise ValueError(f"Wisconsin duplicate indicator {code}")
            else:
                records[code] = grades, parts
            previous[code] = number
    for code, (grades, parts) in records.items():
        yield grades, code, _join(parts)


def wisconsin_science(body):
    rows = list(_indicators(_pages(body, 25, 107)))
    if len(rows) != 239:
        raise ValueError("Check Wisconsin science performance indicator count")
    yield from rows
