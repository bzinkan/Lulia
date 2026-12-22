"""Oklahoma Social Studies, July 2026 file, grades K–8 only."""
import re


# Inclusive PDF page ranges and expected numbers of content objectives in
# each strand. All nine grades share the four practice strand lengths.
_GRADES = {
    "K": (8, 12, (6, 5, 7, 6)),
    "1": (13, 18, (7, 8, 10, 8)),
    "2": (19, 24, (10, 7, 10, 9)),
    "3": (25, 31, (4, 4, 3, 3)),
    "4": (32, 38, (3, 5, 2, 3)),
    "5": (39, 48, (10, 6, 4, 5, 4, 5, 3)),
    "6": (49, 56, (4, 4, 6, 6, 2, 4, 6)),
    "7": (57, 64, (2, 4, 5, 3, 3, 4, 6, 7)),
    "8": (65, 80, (5, 3, 3, 6, 2, 3, 5, 3, 2, 5, 2, 4, 5)),
}
_CODE = re.compile(r"([K1-8]\.[PC]\.\d+)(\.\d+)?(?: (.*))?")


def _read(grade, pages, content_lengths):
    rows = {}
    current = None
    title = "Kindergarten" if grade == "K" else "Grade " + grade
    for page, raw in pages:
        lines = [" ".join(line.split()) for line in raw.replace("\u200b", "").splitlines() if line.strip()]
        if (len(lines) < 3 or lines[0] != "Oklahoma Academic Standards for Social Studies"
                or lines[-1] != str(page - 2)):
            raise ValueError(f"Oklahoma social studies: changed page {page}")
        for line in lines[1:-1]:
            if line.startswith("Practice Standards:") or line == title + " Content Standards":
                current = None
                continue
            # PDF page 52 adds a final period to this one identifier.
            if page == 52 and line.startswith("6.C.2.2. "):
                line = line.replace("6.C.2.2. ", "6.C.2.2 ", 1)
            if match := _CODE.fullmatch(line):
                current = None
                if match[1][0] != grade:
                    raise ValueError("Oklahoma social studies: incorrect grade")
                if match[2]:
                    code = match[1] + match[2]
                    if code in rows:
                        raise ValueError(f"Oklahoma social studies: repeated {code}")
                    rows[code] = current = [match[3] or ""]
            elif re.match(r"[K1-8]\.[PC]\.", line):
                raise ValueError(f"Oklahoma social studies: malformed code on page {page}")
            elif current is not None:
                current.append(line)
    expected = [f"{grade}.{kind}.{n}.{i}" for kind, lengths in (("P", (2, 4, 2, 2)), ("C", content_lengths))
                for n, length in enumerate(lengths, 1) for i in range(1, length + 1)]
    if list(rows) != expected:
        raise ValueError(f"Oklahoma social studies: check grade {grade} sequence")
    for code, parts in rows.items():
        text = " ".join(parts).strip()
        # Keep the final comma on PDF page 63 and the unpunctuated last
        # subpart of 8.P.3.2 on page 67 exactly as published.
        ending = {"7.C.7.5": "income),", "8.P.3.2": "of others"}.get(code, (".", ".”"))
        if not text or not text[0].isupper() or not text.endswith(ending):
            raise ValueError(f"Oklahoma social studies: check wording of {code}")
        yield (grade,), code, text


def oklahoma_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for grade, (first, last, lengths) in _GRADES.items():
            pages = ((n, doc[n - 1].get_text()) for n in range(first, last + 1))
            yield from _read(grade, pages, lengths)
