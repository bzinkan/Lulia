"""NYSED's Next Generation ELA and mathematics tables and K–8 social studies framework."""
from __future__ import annotations

from hashlib import sha256
import re


def _pages(body, digest, numbers, *, ela=False):
    if sha256(body).hexdigest() != digest:
        raise ValueError("NY: unreviewed publication")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for number in numbers:
            lines = []
            for block in pdf[number - 1].get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                for line in block["lines"]:
                    # On p. 92 the 22pt grade tab is a span inside a sentence in 8W2a.
                    spans = [s for s in line["spans"] if not (
                        ela and s["font"] == "Arial-BoldMT" and s["size"] >= 12)]
                    text = " ".join("".join(s["text"] for s in spans).split())
                    if text:
                        x, y = map(round, line["bbox"][:2])
                        lines.append((x, y, spans[0]["font"], text))
            yield number, lines


def _join(lines):
    return " ".join("\n".join(lines).replace("-\n", "-").split())


_ELA_GRADES = (*"K12345678", "9-10", "11-12")
_ELA_PAGES = {n: grade for grade, (start, end) in zip(_ELA_GRADES, (
    (21, 26), (29, 34), (38, 44), (47, 53), (56, 62), (65, 70),
    (74, 79), (82, 87), (90, 95), (99, 106), (109, 116),
), strict=True) for n in range(start, end + 1)}
_ELA_CODE = re.compile(r"((K|[1-8]|9-10|11-12)(?:RF|R|W|SL|L)\d)([a-z]?):")


def _ela_lines(page, lines):
    # Page 68 emits the end of a split word before its start. Join only
    # contiguous fragments on the same baseline in this pinned publication.
    suffix = None
    for x, y, font, text in lines:
        if suffix:
            if y != suffix[0] or not text.endswith("compr"):
                raise ValueError("NY ELA: changed split word at 5W2b")
            text += suffix[1]
            suffix = None
        if page == 68 and x == 513 and text == "ehension.":
            suffix = y, text
            continue
        yield font, text
    if suffix:
        raise ValueError("NY ELA: incomplete 5W2b")


def _ela_rows(pages):
    rows = {}
    for page, lines in pages:
        current, next_part = None, None
        for font, text in _ela_lines(page, lines):
            if match := _ELA_CODE.match(text):
                code, grade, letter = match.groups()
                if grade != _ELA_PAGES[page]:
                    raise ValueError(f"NY ELA page {page}: wrong grade for {code}")
                if letter:
                    if current != code or letter != next_part:
                        raise ValueError(f"NY ELA: misplaced subpart {code}{letter}")
                    rows[code].append(text)
                    next_part = chr(ord(letter) + 1)
                else:
                    if code in rows:
                        raise ValueError(f"NY ELA: duplicate {code}")
                    current, next_part = code, "a"
                    rows[code] = [text[match.end():].strip()]
            elif font.startswith("Calibri") or text.startswith(("RF1:", "RF2:", "W5:", "L3:", "PLEASE NOTE:")):
                current = None
            elif current:
                rows[current].append(text)
    return rows


def _ela(body):
    pages = _pages(body, "e32b36ec11d6b2503cf968a28efcf2b290554165444a0b3bf4efd23544cfe783", _ELA_PAGES, ela=True)
    rows = _ela_rows(pages)
    expected = set()
    for i, grade in enumerate(_ELA_GRADES):
        for strand, slots in (
            ("R", "123456789"), ("SL", "123456"), ("L", "456" if i < 2 else "3456"),
            ("W", "123467" if i < 4 else "1234567"), ("RF", "1234" if i < 2 else "34" if i < 6 else ""),
        ):
            expected.update(f"{grade}{strand}{num}" for num in slots)
    if rows.keys() != expected or sum(bool(_ELA_CODE.match(t)) for parts in rows.values() for t in parts) != 306:
        raise ValueError("NY ELA: incomplete standards or subparts")
    for code, parts in rows.items():
        text = _join(parts)
        if not text.endswith((".", ")")) and code not in {"1RF3", "7SL2", "8W5"}:
            raise ValueError(f"NY ELA: truncated {code}")
        yield tuple(_ELA_CODE.match(code + ":")[2].split("-")), code, text


_SOCIAL_PAGES = {n: g for g, (start, end) in zip("K12345678", (
    (17, 19), (24, 27), (33, 36), (42, 45), (53, 57),
    (75, 78), (83, 87), (93, 99), (104, 110),
), strict=True) for n in range(start, end + 1)}
# Number of lettered conceptual understandings under each key idea, by grade.
_SOCIAL_COUNTS = ("232233122", "3233334234", "424342143", "2222214322", "2345372",
                  "3343243", "4443343", "15434345", "354533535")
_REGION_COLUMNS = {"5.4b": 135, "6.1b": 153}


def _social_rows(pages):
    rows = {}
    for page, lines in pages:
        current = None
        for x, y, font, text in sorted(lines, key=lambda line: (line[1], line[0])):
            if font not in {"TimesNewRomanPS-BoldMT", "TimesNewRomanPSMT"}:
                continue
            # Avoid normal-weight references in the course introduction.
            key_idea = x < 50 and font == "TimesNewRomanPS-BoldMT"
            if ((key_idea or 60 < x < 84) and
                    (match := re.match(r"(([K1-8])\.\d+([a-z]?))\.? ", text))):
                code, grade, suffix = match.groups()
                if _SOCIAL_PAGES[page] != grade or bool(suffix) == key_idea or code in rows:
                    raise ValueError(f"NY social studies page {page}: misplaced or duplicate {code}")
                current, indent = code, x
                rows[code] = [text[match.end():]]
            elif current and (abs(x - indent) < 3 or _REGION_COLUMNS.get(current) == x):
                rows[current].append(text)
            else:
                current = None  # Student activities at a deeper indentation.
    return rows


def _social(body):
    pages = _pages(body, "029c37e4eb45691d7ae724cd6e47e025ce3d4a2d442f61920a3de9960d927e14", _SOCIAL_PAGES)
    rows = _social_rows(pages)
    expected = {f"{grade}.{i}{letter}" for grade, counts in zip("K12345678", _SOCIAL_COUNTS, strict=True)
                for i, count in enumerate(counts, 1) for letter in ("", *"abcdefg"[:int(count)])}
    if rows.keys() != expected:
        raise ValueError("NY social studies: incomplete key ideas or conceptual understandings")
    for code, parts in rows.items():
        text = _join(parts)
        endings = {"5.4b": "South America", "6.1b": "Oceania (Australia, New Zealand, the Pacific)"}
        if not text.endswith(endings.get(code, (".", ")", "?"))) or "Students will" in text:
            raise ValueError(f"NY social studies: damaged {code}")
        yield (code[0],), code, text


_MATH_PAGES = {n: g for g, (start, end) in zip("K12", ((18, 24), (26, 34), (36, 44)), strict=True)
               for n in range(start, end + 1)}
_MATH_NUMBER = re.compile(r"(\d+)([a-z]?)\. ")


def _math_rows(pages):
    rows = {}
    prefix = None
    for page, lines in pages:
        if page != 21:  # K.OA.3 resumes on page 21 above the next domain header.
            prefix = None
        current, next_part = None, None
        for x, y, font, text in lines:
            # The left column holds the standard, including embedded notes.
            # The right column holds coherence crosswalks and examples.
            if x >= 400 or y >= 560:
                continue
            if x < 42 and font == "Calibri-Bold":
                current = None
                if text.startswith("NY-"):
                    prefix = text
            elif x < 54 and font == "Calibri" and (match := _MATH_NUMBER.match(text)):
                if not prefix or not prefix.startswith(f"NY-{_MATH_PAGES[page]}."):
                    raise ValueError(f"NY math: wrong grade on page {page}")
                number, letter = match.groups()
                code = f"{prefix}.{number}"
                # p. 32 explicitly labels 3a, 3b and 3c separately in the coherence column.
                if code == "NY-1.MD.3":
                    code += letter
                    letter = ""
                if code in rows and (code != current or not letter or letter != next_part):
                    raise ValueError(f"NY math: duplicate or misplaced {code}")
                if code not in rows and letter not in ("", "a"):
                    raise ValueError(f"NY math: missing initial subpart of {code}")
                current = code
                next_part = chr(ord(letter) + 1) if letter else None
                rows.setdefault(code, []).append((letter + ". " if letter else "") + text[match.end():])
            elif current:
                rows[current].append(text)
    return rows


def _math(body):
    pages = _pages(body, "1bc23fd7e8793c22ba2d398be43411f570b043e4a4da930662c22b81cd5def95", _MATH_PAGES)
    rows = _math_rows(pages)
    domains = {"K": {"CC": 7, "OA": 6, "NBT": 1, "MD": 4, "G": 6},
               "1": {"OA": 8, "NBT": 6, "MD": 4, "G": 3},
               "2": {"OA": 4, "NBT": 9, "MD": 10, "G": 3}}
    expected = {f"NY-{grade}.{domain}.{n}" for grade, counts in domains.items()
                for domain, count in counts.items() for n in range(1, count + 1)}
    expected.remove("NY-1.MD.3")
    expected.update(f"NY-1.MD.3{part}" for part in "abc")
    if rows.keys() != expected:
        raise ValueError("NY math: incomplete K–2 inventory")
    for code, parts in rows.items():
        text = _join(parts)
        if not text.endswith((".", "”")) or "Coherence:" in text:
            raise ValueError(f"NY math: damaged {code}")
        yield (code[3],), code, text


EASTERN_READERS = {("NY", "ELA"): _ela, ("NY", "Social Studies"): _social, ("NY", "Math"): _math}
