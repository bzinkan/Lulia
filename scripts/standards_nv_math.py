"""Nevada Academic Content Standards, individual K–8 mathematics publications."""
import re


_COUNTS = {"K": 22, "1": 21, "2": 26, "3": 25, "4": 28, "5": 26, "6": 29, "7": 24, "8": 28}
_DOMAIN = re.compile(r"([K1-8])\.[A-Z]+")
# Printed superscripts referring to notes in the margin or at the bottom of a
# page. A note in a domain or cluster heading belongs on each statement in scope.
_NOTES = {
    "K": {1: "K.CC.C.6", 2: "K.OA.A.1", 3: "K.MD.B.3"},
    "1": {2: "1.OA.A.1", 3: "1.OA.B.3", 4: "1.G.A.2"},
    "2": {1: "2.OA.A.1", 2: "2.OA.B.2", 3: "2.NBT.B.9", 4: "2.MD.D.10", 5: "2.G.A.1"},
    "3": {1: "3.OA.A.3", 2: "3.OA.B.5", 3: "3.OA.D.8", 4: "3.NBT.A.", 5: "3.NF.", 6: "3.MD.A.2", 7: "3.MD.A.2"},
    "4": {1: "4.OA.A.2", 2: "4.NBT.", 3: "4.NF.", 4: "4.NF.C.5"},
    "5": {1: "5.NF.B.7"},
    "6": {1: "6.RP.A.2"},
    "7": {1: "7.NS.A.3"},
    "8": {1: "8.F.A.1"},
}


def _extract(pages):
    group = domain = None
    records, notes = {}, {}
    parts = None
    for page in pages:
        footnote = False
        for bold, text in page:
            if _DOMAIN.fullmatch(text):
                domain = text
                group = None
            elif bold or re.match(r"^[A-Z]\. ", text):
                if re.match(r"^[A-Z]\. ", text):
                    group = text[0]
                continue
            elif re.match(r"^\d[A-Z]", text):
                footnote = True
                key = int(text[0])
                if key in notes:
                    raise ValueError("Nevada math repeated note")
                notes[key] = [text[1:]]
            elif footnote:
                notes[key].append(text)
            elif m := re.match(r"^(\d{1,2})\.(?: |$)", text):
                if not group or not domain:
                    raise ValueError("Nevada math missing cluster")
                code = f"{domain}.{group}.{m[1]}"
                if code in records:
                    raise ValueError(f"Nevada math repeated standard {code}")
                parts = records[code] = [text[m.end():]]
            elif parts is not None:
                parts.append(text)
            else:
                raise ValueError("Nevada math unexpected page heading")
    return records, notes


def _join(parts):
    text = " ".join(parts).strip()
    for word in ("conven- tional", "frac- tions", "un- like"):
        text = text.replace(word, word.replace("- ", ""))
    return re.sub(r"- (?=column|digit|dimensional|number|world|sided|together|overlapping|zero|time|way)", "-", text)


def _check(records, notes):
    grade = next(iter(records), "")[:1]
    # Grade 1 page 11 ends with an isolated '4.' before footnote 4. This
    # empty line has no statement. Its appearance or disappearance needs review.
    if grade == "1" and records.pop("1.G.A.4", None) != [""]:
        raise ValueError("Nevada math grade 1 ending changed")
    if grade not in _COUNTS or len(records) != _COUNTS[grade] or notes.keys() != _NOTES[grade].keys():
        raise ValueError("Nevada math inventory changed")
    for code, parts in records.items():
        text = _join(parts)
        if not code.startswith(grade + ".") or not text or not text[0].isupper():
            raise ValueError(f"Nevada math incomplete {code}")
        for n, scope in _NOTES[grade].items():
            if scope == code:
                text, count = re.subn(rf'(?<=[.s”]) ?{n}(?=[, ]|$)', '', text)
                if count != 1:
                    raise ValueError(f"Nevada math missing note marker {n} in {code}")
            if scope == code or scope.endswith(".") and code.startswith(scope):
                text += " " + _join(notes[n])
        yield (grade,), code, text


def _page(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = " ".join("".join(span["text"] for span in spans).split())
            if not text or re.fullmatch(r"\d+ \| P a g e", text):
                continue
            # Restore powers, degree signs and the complex fraction obscured
            # by the flattened text stream on printed pages 10, 11, 12, 13.
            for plain, rendered in (
                ("V = s3 and A = 6 s2", "V = s³ and A = 6 s²"),
                ("cm3", "cm³"), (" oC", " °C"), ("1/2/1/4", "(1/2)/(1/4)"),
                ("π2", "π²"), ("32 × 3–5 = 3–3 = 1/33", "3² × 3⁻⁵ = 3⁻³ = 1/3³"),
                ("x2 = p and x3", "x² = p and x³"),
                ("3 × 108", "3 × 10⁸"), ("7 × 109", "7 × 10⁹"), ("A = s2", "A = s²"),
            ):
                text = text.replace(plain, rendered)
            yield spans[0]["flags"] & 16, text


def nevada_math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        # Grade 6 has an extra introduction page. Never include its overview.
        start = 10 if "Grade 6 Overview" in doc[9].get_text() else 9
        records, notes = _extract(_page(doc[i]) for i in range(start, len(doc)))
        yield from _check(records, notes)
