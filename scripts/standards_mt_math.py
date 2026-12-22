"""Montana mathematics, grades 3–8. Read only the pinned state PDF, pp. 41–58."""
import re


MONTANA_SHA = "1c374744288fd799a0074a416b2b0c13a46ecb99a393e704ba50893f802ab0f8"
# Grade order and domain sizes are printed in the main tables. The later
# alignment appendix includes references, not additional grade objectives.
_COUNTS = {
    "3": ("OA NBT NF MD G", (9, 3, 3, 8, 2)),
    "4": ("OA NBT NF MD G", (5, 6, 7, 7, 3)),
    "5": ("OA NBT NF MD G", (3, 7, 7, 5, 4)),
    "6": ("RP NS EE G SP", (3, 8, 8, 4, 5)),
    "7": ("RP NS EE G SP", (3, 3, 4, 5, 8)),
    "8": ("NS EE F G SP", (2, 8, 5, 9, 4)),
}

# Only these specific expressions use stacked fractions, superscripts, or
# ambiguous symbols. The PDF text layer doubles italic letters, maps both m
# and x to m in mx, and repeats the first letter for the words "and" and "or".
_EXPRESSIONS = {
    "MT.3.NF.1": (("1 𝑏𝑏", "1/b"), ("𝑎 𝑏𝑏", "a/b")),
    "MT.4.NF.1": (("𝑎 𝑏𝑏", "a/b"), ("(𝑛𝑛 × 𝑎𝑎) (𝑛𝑛 × 𝑏𝑏)", "(n × a)/(n × b)")),
    "MT.4.NF.3": (("𝑎 𝑏𝑏", "a/b"), ("1 𝑏𝑏", "1/b")),
    "MT.4.NF.4": (("𝑎 𝑏𝑏", "a/b"), ("1 𝑏𝑏", "1/b"), ("(𝑛𝑛 × 𝑎𝑎) 𝑏", "(n × a)/b")),
    "MT.5.NF.3": (("𝑎 𝑏𝑏", "a/b"),),
    "MT.5.NF.4": (("𝑎 𝑏𝑏", "a/b"),),
    # The printed numerator is q, even though a appears later. This identifier
    # is on source hold. Never silently substitute a in the edition record.
    "MT.5.NF.5": (("𝑞 𝑏𝑏= 𝑛𝑛 ×𝑎 𝑛𝑛 ×𝑏𝑏", "q/b = (n × a)/(n × b)"), ("𝑎 𝑏𝑏", "a/b")),
    "MT.8.EE.2": (("𝑥𝑥2", "x²"), ("𝑥𝑥3", "x³")),
    "MT.8.EE.6": (("𝑚𝑚𝑚𝑚", "mx"),),
    "MT.8.F.3": (("𝑚𝑚𝑚𝑚", "mx"),),
}
_GLYPHS = {
    "𝑎𝑎𝑎𝑎𝑎𝑎": "and", "𝑜𝑜𝑜𝑜": "or", "𝑎𝑎": "a", "𝑏𝑏": "b", "𝑐𝑐": "c", "𝑛𝑛": "n", "𝑝𝑝": "p",
    "𝑞𝑞": "q", "𝑟𝑟": "r", "𝑥𝑥": "x", "𝑦𝑦": "y", "𝑙𝑙": "l", "𝑤𝑤": "w", "ℎ": "h", "𝑉𝑉": "V", "𝐵𝐵": "B",
}


def _math(code, text):
    for raw, printed in _EXPRESSIONS.get(code, ()):
        if raw not in text:
            raise ValueError(f"Montana {code}: recheck typeset expression")
        text = text.replace(raw, printed)
    for raw, printed in _GLYPHS.items():
        text = text.replace(raw, printed)
    if re.search(r"[^\x20-\x7e×÷∙≠−²³]", text) or not text.endswith(".") or not text[0].isupper():
        raise ValueError(f"Montana {code}: unrecognized glyph or wording")
    return text.replace(" .", ".").replace(" ,", ",").replace("( ", "(")


def grade_tables(pages):

    expected = [f"MT.{g}.{strand}.{n}" for g, (domains, counts) in _COUNTS.items()
                for strand, size in zip(domains.split(), counts, strict=True) for n in range(1, size + 1)]
    records, parts = [], []
    for page, lines in pages:
        grade = str(3 + (page - 41) // 3)
        for x, y, _, line in lines:
            if x == 36 or (x == 740 and y < 40) or line.startswith("END OF GRADE "):
                continue
            if x == 54:
                if parts or not line.startswith("•"):
                    raise ValueError(f"Montana page {page}: unexpected bullet")
                line = line.removeprefix("•").strip()
            elif not parts:
                raise ValueError(f"Montana page {page}: orphan text")
            if x == 90:
                line = line.removeprefix("o ")
            parts.append(line)
            joined = " ".join("\n".join(parts).replace("-\n", "-").split())
            if match := re.fullmatch(r"(.+) \((MT\.[3-8]\.[A-Z]+\.\d+)\)", joined):
                text, code = match.groups()
                if code[3] != grade or "(MT." in text:
                    raise ValueError(f"Montana page {page}: misplaced code")
                records.append(((grade,), code, _math(code, text)))
                parts = []
    if parts or [code for _, code, _ in records] != expected:
        raise ValueError("Montana grades 3–8: incomplete or reordered inventory")
    return records
