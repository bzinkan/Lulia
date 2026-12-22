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


_MATH_PAGES = {n: g for g, (start, end) in zip("K12345678", (
    (18, 24), (26, 34), (36, 44), (46, 54), (56, 66), (68, 76), (78, 88), (90, 96), (98, 104),
), strict=True)
               for n in range(start, end + 1)}
_MATH_NUMBER = re.compile(r"(\d+)([a-z]?)\. ")


def _math_rows(pages):
    rows = {}
    prefix = current = next_part = None
    for page, lines in pages:
        # Only these pages continue the previous domain. NY-4.NF.4 itself
        # continues with part b on page 62.
        if page not in (21, 62, 73, 81, 93, 103):
            prefix = None
        if page != 62:
            current, next_part = None, None
        elif current != "NY-4.NF.4":
            raise ValueError("NY math: missing first part of NY-4.NF.4")
        for x, y, font, text in lines:
            # The left column holds the standard, including embedded notes.
            # The right column holds coherence crosswalks and examples.
            # Pages 65 and 74 put the last eighth at x=401. The right
            # column starts further left than usual on pages 72 and 73.
            limit = 395 if page in (72, 73) else 402 if page in (65, 74) else 400
            if x >= limit or y >= 560:
                continue
            if page == 47 and x == 44 and text in ("5.", "6."):
                text += " "  # Number and prose are separate text objects.
            if x < 42 and font == "Calibri-Bold":
                current = None
                if text.startswith("NY-"):
                    prefix = text
            elif x < 54 and font == "Calibri" and (match := _MATH_NUMBER.match(text)):
                if not prefix or not prefix.startswith(f"NY-{_MATH_PAGES[page]}."):
                    raise ValueError(f"NY math: wrong grade on page {page}")
                number, letter = match.groups()
                code = f"{prefix}.{number}"
                # NYSED uses lettered codes in the coherence column on
                # pp. 32, 49 and 86. Preserve the printed subpart labels.
                if code in ("NY-1.MD.3", "NY-3.NBT.4", "NY-6.SP.1"):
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


# These are the literal extraction fragments of the stacked fractions in the
# left column. The 2019 file repeats some denominator glyphs in its text layer.
# Require each complete fragment exactly as checked on the rendered page.
_MATH_STACKS = {
    "NY-3.NF.1": (("1 𝑏𝑏", "1/b", 2), ("𝑎 𝑏𝑏", "a/b", 1)),
    "NY-3.NF.2": (("1 𝑏𝑏", "1/b", 4), ("𝑎 𝑏𝑏", "a/b", 3)),
    "NY-3.MD.2": (("cm3", "cm³", 1),),
    "NY-4.NF.1": (("𝑎𝑎 × 𝑛 𝑏𝑏 × 𝑛𝑛", "(a × n)/(b × n)", 1), ("𝑎 𝑏𝑏", "a/b", 1)),
    "NY-4.NF.3": (("𝑎 𝑏𝑏", "a/b", 1), ("1 𝑏𝑏", "1/b", 1)),
    "NY-4.NF.4": (("𝑎 𝑏𝑏", "a/b", 2), ("1 𝑏𝑏", "1/b", 2)),
    "NY-4.MD.4": (("\ufffd 1 2 , 1 4 , 1 8\ufffd", "(1/2, 1/4, 1/8)", 1),),
    "NY-4.MD.5": (("1 360", "1/360", 1),),
    "NY-5.NBT.1": (("1 10", "1/10", 1),),
    "NY-5.NF.3": (("( 𝑎 𝑏𝑏 = a ÷ b). Coherence:", "(a/b = a ÷ b).", 1),),
    "NY-5.NF.4": (("𝑎 𝑏𝑏", "a/b", 1),),
    "NY-5.NF.5": (("𝑎 𝑏𝑏", "a/b", 3), ("𝑛 𝑛𝑛", "n/n", 1)),
    "NY-5.MD.2": (("\ufffd 1 2 , 1 4 , 1 8\ufffd", "(1/2, 1/4, 1/8)", 1),),
    "NY-6.EE.7": (("𝑥 𝑝𝑝", "x/p", 1),),
    "NY-7.NS.2": (("–( 𝑝 𝑞𝑞) = −𝑝𝑝 𝑞𝑞 = 𝑝 −𝑞𝑞", "–(p/q) = (−p)/q = p/(−q)", 1),),
    "NY-7.NS.3": (("𝒂 𝒃𝒃𝒄 𝒅", "(a/b)/(c/d)", 1),),
    "NY-8.EE.2": (("x2 = p", "x² = p", 1), ("x3 = p", "x³ = p", 1)),
}


def _math_text(code, parts):
    text = _join(parts)
    for raw, rendered, count in _MATH_STACKS.get(code, ()):
        if text.count(raw) != count:
            raise ValueError(f"NY math: recheck rendered expression in {code}")
        text = text.replace(raw, rendered)
    if (not text.endswith((".", "”")) or "Coherence:" in text or "\ufffd" in text
            or re.search(r"[\U0001d400-\U0001d7ff]", text)):
        raise ValueError(f"NY math: damaged {code}")
    return text


def _math(body):
    pages = _pages(body, "1bc23fd7e8793c22ba2d398be43411f570b043e4a4da930662c22b81cd5def95", _MATH_PAGES)
    rows = _math_rows(pages)
    domains = {"K": {"CC": 7, "OA": 6, "NBT": 1, "MD": 4, "G": 6},
               "1": {"OA": 8, "NBT": 6, "MD": 4, "G": 3},
               "2": {"OA": 4, "NBT": 9, "MD": 10, "G": 3},
               "3": {"OA": 9, "NBT": 4, "NF": 3, "MD": 8, "G": 2},
               "4": {"OA": 5, "NBT": 6, "NF": 7, "MD": 7, "G": 3},
               "5": {"OA": 3, "NBT": 7, "NF": 7, "MD": 5, "G": 4},
               "6": {"RP": 3, "NS": 8, "EE": 9, "G": 5, "SP": 8},
               "7": {"RP": 3, "NS": 3, "EE": 4, "G": 6},
               "8": {"NS": 2, "EE": 8, "F": 5, "G": 9, "SP": 3}}
    expected = {f"NY-{grade}.{domain}.{n}" for grade, counts in domains.items()
                for domain, count in counts.items() for n in range(1, count + 1)}
    for stem, labels in (("NY-1.MD.3", "abc"), ("NY-3.NBT.4", "ab"), ("NY-6.SP.1", "abc")):
        expected.remove(stem)
        expected.update(stem + part for part in labels)
    # The published grade 7 statistics table on page 96 skips 2 and 5–7.
    expected.update(f"NY-7.SP.{n}" for n in (1, 3, 4, 8))
    if rows.keys() != expected:
        raise ValueError("NY math: incomplete K–8 inventory")
    for code, parts in rows.items():
        yield (code[3],), code, _math_text(code, parts)


EASTERN_READERS = {("NY", "ELA"): _ela, ("NY", "Social Studies"): _social, ("NY", "Math"): _math}
