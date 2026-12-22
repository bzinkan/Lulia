"""Nevada ELA v1.3 grade tables and separate April 2025 individual-code comparison."""
from collections import defaultdict
import re


# PDF page numbers include two unnumbered cover pages. Keep the supplementary
# history/science literacy sections separate from grade-level ELA.
_PAGES = {
    **dict.fromkeys(range(20, 24), "RL"), **dict.fromkeys(range(24, 28), "RI"),
    **dict.fromkeys(range(28, 33), "RF"), **dict.fromkeys(range(35, 42), "W"),
    **dict.fromkeys(range(43, 47), "SL"), **dict.fromkeys(range(48, 57), "L"),
    **dict.fromkeys(range(66, 70), "RL"), **dict.fromkeys(range(70, 74), "RI"),
    **dict.fromkeys(range(76, 86), "W"), **dict.fromkeys(range(87, 91), "SL"),
    **dict.fromkeys(range(92, 98), "L"),
}
_SLOTS = re.compile(r"^(\d+)\. (.+)")
_HEADER = re.compile(r"(?:Kindergarteners|Grade ([0-9-]+) [sS]tudents):")
_DEFER = {"(Not applicable to literature)", "(Begins in grade 2)", "(Begins in grade 3)", "(Begins in grade 4)"}
_INDIVIDUAL = re.compile(r"^[●•] ((?:RL|RI|RF|SL|W|L)\.[0-9K–-]+\.\d+)\. (.+)")


def _join(parts):
    return re.sub(r"(?<=\w)- (?!and\b)", "-", " ".join(parts))


def _table(page, lines):
    strand = _PAGES[page]
    if page == 28:
        heading = "Reading Standards: Foundational Skills K–5"
    else:
        heading = f"[{strand}]"
    headers = [m[1] or "K" for _, text in lines if (m := _HEADER.fullmatch(text))]
    lefts = sorted({x for x, text in lines if _SLOTS.match(text)})
    if (not any(text == heading for _, text in lines) or len(lefts) != len(headers)
            or tuple(headers) not in (("K", "1"), tuple("K12"), tuple("345"), tuple("678"), ("9-10", "11-12"))):
        raise ValueError(f"Nevada ELA: check columns on page {page}")
    for left, band in zip(lefts, headers, strict=True):
        cells = {}
        parts = None
        for x, text in lines:
            if x == left and (match := _SLOTS.match(text)):
                key = f"{strand}.{band}.{match[1]}"
                if key in cells:
                    raise ValueError(f"Nevada ELA duplicate {key}")
                parts = cells[key] = [match[2]]
            elif parts and left < x <= left + 80 and text:
                # The other columns start at least 240pt away. Titles and
                # the page 29 pronunciation note are flush with the left edge.
                parts.append(text)
        for key, words in cells.items():
            text = _join(words)
            if text in _DEFER:
                continue
            if not text[0].isupper() or not text.endswith((".", ")", "”", '"', "?", "*")):
                raise ValueError(f"Nevada ELA incomplete {key}")
            yield tuple(band.split("-")), key, text


def nevada_ela(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if len(doc) != 114 or "Version 1.3" not in doc[0].get_text():
            raise ValueError("Nevada ELA full publication changed")
        for number in _PAGES:
            lines = [
                (round(line["bbox"][0]), " ".join("".join(s["text"] for s in line["spans"]).split()))
                for block in doc[number - 1].get_text("dict")["blocks"] for line in block.get("lines", [])
            ]
            yield from _table(number, lines)


def _individual(pages):
    """Retain all alternatives for repeated labels without substituting a different code."""
    rows = defaultdict(list)
    current = None
    for page in pages:
        lines = [" ".join(line.split()) for line in page.splitlines() if line.strip()]
        if lines[0] != "Reformatted April 2025":
            raise ValueError("Nevada ELA individual edition changed")
        if lines[2].startswith(("READING", "WRITING", "SPEAKING", "LANGUAGE")):
            current = None
        for line in lines[2:]:
            if m := _INDIVIDUAL.fullmatch(line):
                current = [m[2]]
                rows[m[1].replace("–", "-")].append(current)
            elif current and line not in ("●", "Return to Top"):
                current.append(line)
    return {key: [_join(parts) for parts in versions] for key, versions in rows.items()}


def check_nevada_ela(grades, companion, holds):
    import pymupdf

    with pymupdf.open(stream=companion, filetype="pdf") as doc:
        # Individual collection excludes supplementary literacy and anchor pages.
        pages = (*range(8, 33), *range(41, 60), *range(67, 95))
        versions = _individual(doc[i - 1].get_text() for i in pages)
    full = {}
    for grade, group in grades.items():
        for key, text in group.items():
            if grade not in key.split(".")[1].split("-") or full.setdefault(key, text) != text:
                raise ValueError(f"Nevada ELA inconsistent band for {key}")
    disputed = {key for key, text in full.items() if versions.get(key) != [text]}
    if len(full) != 455 or disputed != set(holds):
        raise ValueError("Nevada ELA discrepancy register changed")
