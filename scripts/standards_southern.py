"""Read the pinned Texas TEKS core subchapters and Oklahoma grade-level math objectives."""
from __future__ import annotations

from functools import partial
from hashlib import sha256
import re

from scripts.standards_appalachia import _join, _pages


# Each chapter has one elementary and one middle school publication.
# Exclude Reading/Speech electives (§110.25–26) and the separate advanced
# math sequence (§111.29–31). Never infer the grade from a course title alone.
_CHAPTERS = {
    "ELA": (110, 2017, 2, 22),
    "Math": (111, 2012, 2, 26),
    "Science": (112, 2021, 2, 26),
    "Social Studies": (113, 2022, 11, 18),
}
_FILES = {
    "110a": (32, "99822e94ce1566c99d95f4f62517c05905163f11bf63548160c6b7e3ce4a5c86"),
    "110b": (20, "004e5568524dac15ee3c9876b417d323f30856befa2ba001af2be896ac7cb31f"),
    "111a": (22, "8ce1badd79027d24d430c7494b05fe50abd5d90553039864286ac68bfacc073a"),
    "111b": (27, "c2abaca5c6d425ebf03b12436b098025e84cf250c027a0a97363622016a37ced"),
    "112a": (26, "955c803d9df51da7051469bd809d5407080c93730686a7add70c26d776773f43"),
    "112b": (15, "8676074c40ba18648aed14ac96834a65c908f384f6ca9e7eac07925442327fc4"),
    "113a": (26, "895226cd81311b817a97fd637f959809417fff901bd99871eee5c9464c3a386e"),
    "113b": (20, "8e1f7b5136faae4f0ebe4f65b8314a9e321815a35ce2b1971bff96fb5e1e14d9"),
}
# Counts include both numbered knowledge statements and lettered expectations.
_TX_COUNTS = {
    "ELA": (67, 71, 73, 76, 74, 74, 73, 73, 74),
    "Math": (43, 59, 61, 62, 63, 54, 72, 61, 63),
    "Science": (49, 56, 58, 58, 55, 53, 62, 66, 62),
    "Social Studies": (50, 66, 64, 63, 95, 101, 90, 96, 130),
}
_ROMAN = "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi".split()


def _sections(pages, expected):
    current = None
    table = None
    for number, lines in pages:
        for x, y, line in lines:
            if not 57 <= y <= 720:
                continue
            if match := re.match(r"^(§\d+\.\d+)\. ", line):
                if current:
                    raise ValueError(f"Missing section end for {current}")
                if match[1] not in expected:
                    continue
                current = match[1]
                if not line.endswith(expected[current]):
                    raise ValueError(f"Unexpected grade heading on page {number}")
            elif not current:
                continue
            elif line == "Knowledge and skills.":
                if table is not None:
                    raise ValueError(f"Duplicate table for {current}")
                table = []
            elif line.startswith("Source:"):
                if not table or not line.startswith("Source: The provisions of this " + current + " "):
                    raise ValueError(f"Unexpected section end for {current}")
                yield current, table
                table = current = None
            elif table is not None:
                table.append((round(x), line))
    if current:
        raise ValueError(f"Missing section end for {current}")


def _outline(lines):
    """Capture statement, expectation and roman subclauses in printed order."""
    headings = []
    indent = None
    for x, text in lines:
        if x == 108 and text == f"({len(headings) + 1})":
            parts = []
            expectations = {}
            headings.append((parts, expectations))
            indent = 144
        elif x == 144 and headings and text == f"({chr(65 + len(expectations))})":
            parts = []
            expectations[text[1]] = parts
            indent = 180
            index = 0
        elif x == 180 and headings and expectations and re.fullmatch(r"\([ivx]+\)", text):
            if not parts or index >= len(_ROMAN) or text != f"({_ROMAN[index]})":
                raise ValueError(f"Unexpected roman subclause {text}")
            parts.append(text)
            index += 1
            indent = 216
        elif x == indent and not re.fullmatch(r"\(\w+\)", text):
            parts.append(text)
        else:
            raise ValueError(f"Unexpected TEKS column or label at {x}")
    return headings


def _statements(grade, lines):
    for number, (heading, expectations) in enumerate(_outline(lines), 1):
        code = f"{grade}.{number}"
        # Strip strand titles, keeping the complete knowledge statement.
        full = _join(heading)
        start = full.find("The student")
        if start < 0 or not full[:start].endswith(". "):
            raise ValueError(f"Missing knowledge statement for {code}")
        sentence = full[start:]
        if expectations:
            if not sentence.endswith(" The student is expected to:"):
                raise ValueError(f"Unrecognized expectation lead-in for {code}")
            sentence = sentence.removesuffix(" The student is expected to:")
        if not sentence.endswith("."):
            raise ValueError(f"Incomplete knowledge statement for {code}")
        yield code, sentence
        for letter, parts in expectations.items():
            text = _join(parts)
            if not text.endswith((".", ";", "; and", "; or", '. "')):
                raise ValueError(f"Incomplete expectation for {code}.{letter}")
            # Page 10 of ch111b uses eight small, lowered digits for coordinates.
            if code == "8.4" and letter == "A" and "(y2 - y1)" in text:
                text, n = re.subn(r"([xy])([12])\b", lambda m: m[1] + ("₁" if m[2] == "1" else "₂"), text)
                if n != 8:
                    raise ValueError("Incomplete TEKS slope subscripts")
            yield f"{code}.{letter}", text


def _texas(body, subject):
    chapter, year, first, middle = _CHAPTERS[subject]
    for part, grades, base in (("a", "K12345", first), ("b", "678", middle)):
        length, digest = _FILES[f"{chapter}{part}"]
        if sha256(body).hexdigest() != digest:
            continue
        sections = {f"§{chapter}.{base+i}": grade for i, grade in enumerate(grades)}
        expected = {k: ("Kindergarten" if g == "K" else "Grade " + g) + f", Adopted {year}."
                    for k, g in sections.items()}
        found = []
        for key, lines in _sections(_pages(body, length, 1, length), expected):
            grade = sections[key]
            found.append(grade)
            items = list(_statements(grade, lines))
            if len(items) != _TX_COUNTS[subject][int(grade) if grade != "K" else 0]:
                raise ValueError(f"Incomplete TEKS objectives for {subject} {grade}")
            for code, text in items:
                yield (grade,), code, text
        if found != list(grades):
            raise ValueError(f"Incomplete TEKS grade coverage, chapter {chapter}")
        return
    raise ValueError(f"Unreviewed Texas {subject} publication")


_OK_PAGES = "KK112233344455666777"
_OK_CODE = re.compile(r"^([K1-7]\.(?:N|A|GM|D)\.\d+\.\d+)\s+(.+)")


def _ok_rows(lines, grade):
    entries = {}
    active = None
    if grade == "7":
        # The last clause of the formula on p. 28 is the last PDF text object.
        tail = [entry for entry in lines if entry[2] == "or y=kx; distinguish"]
        if tail:
            lines = [entry for entry in lines if entry not in tail]
            indices = [i for i, (_, _, t) in enumerate(lines) if t == "= 𝑘"]
            if len(indices) != 1 or len(tail) != 1:
                raise ValueError("Incomplete Oklahoma proportionality formula")
            lines.insert(indices[0] + 1, tail[0])
    for x, y, text in lines:
        # Content objectives occupy the right column, to the right of each
        # strand's summary. Process titles precede the first objective.
        if x < 191 or not 56 <= y <= 545 or text.isdigit():
            continue
        text = text.replace("3.GM 1.1 ", "3.GM.1.1 ").replace("6.GM .3.2 ", "6.GM.3.2 ")
        if 193 <= int(x) <= 200 and (match := _OK_CODE.fullmatch(text)):
            code = match[1]
            if code in entries or code[0] != grade:
                raise ValueError(f"Unexpected Oklahoma objective {code}")
            active = [match[2]]
            entries[code] = active
        elif active is not None:
            if re.fullmatch(r".+\((?:N|A|GM|D)\)", text):
                active = None
            else:
                active.append(text)
    return entries


# The embedded equation font emits punctuation for stacked numerals.
# Only restore the runs checked against the printed examples on these pages.
_FRACTIONS = ('! " , ! # , ! $ , $ # , # "', "1/4, 1/3, 1/2, 2/3, 3/4")
_FORMULAS = {
    "4.N.3.2": _FRACTIONS,  # page 20
    "4.N.3.4": ('# " = ! " + ! " + ! " 𝑎𝑛𝑑 # " = $ " + ! "', "3/4 = 1/4 + 1/4 + 1/4 and 3/4 = 2/4 + 1/4"),
    "4.N.3.9": _FRACTIONS,  # page 21
    "4.D.1.2": _FRACTIONS,  # page 22
    "4.GM.2.3": ("cm3", "cm³"),
    "6.GM.3.2": ("180 ̊", "180°"),
    "7.A.1.1": ("% & = 𝑘 or y=kx", "y/x = k or y=kx"),  # page 28
    "7.GM.1.2": ("cm2", "cm²"),
    "7.GM.1.3": ("cm3", "cm³"),
    "7.GM.3.2": ("$$ '", "22/7"),  # page 29
    "7.GM.4.3": ("90o", "90°"),
}


def _ok_text(code, parts):
    text = _join(parts)
    if code in _FORMULAS:
        pdf, normalized = _FORMULAS[code]
        if text.count(pdf) != 1:
            raise ValueError(f"Check Oklahoma notation for {code}")
        text = text.replace(pdf, normalized)
    if not text[0].isupper() or not text.endswith((".", ".”")) or re.search(r"[#$!]", text):
        raise ValueError(f"Check Oklahoma objective {code}")
    return text


def _ok_math(body):
    if sha256(body).hexdigest() != "c6af8e694fc025858ddb1a546cdb12e16ecb908d7959b01871bf55966dbdef55":
        raise ValueError("Unreviewed Oklahoma mathematics publication")
    # p. 10 is pre-K. p. 31 starts a course sequence with Pre-Algebra.
    counts = (13, 14, 17, 15, 17, 19, 13, 18, 7, 13, 16, 12, 12, 17, 17, 16, 5, 14, 15, 6)
    for (page, lines), grade, count in zip(_pages(body, 44, 11, 30), _OK_PAGES, counts, strict=True):
        if not lines[0][2].endswith(f"({grade})"):
            raise ValueError(f"Check grade on Oklahoma page {page}")
        entries = _ok_rows(lines, grade)
        if len(entries) != count:
            raise ValueError(f"Check objective count on Oklahoma page {page}")
        for code, parts in entries.items():
            yield (grade,), code, _ok_text(code, parts)


SOUTHERN_READERS = {
    **{("TX", subject): partial(_texas, subject=subject) for subject in _CHAPTERS},
    ("OK", "Math"): _ok_math,
}
