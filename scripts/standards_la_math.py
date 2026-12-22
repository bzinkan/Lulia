"""Louisiana K–8 mathematics, December 2017 update, content tables on PDF pp. 9–42."""
import re
from collections import Counter


# The overview precedes the first domain. High school courses start on p. 43.
_TABLES = {
    "K": (9, 11, 23), "1": (12, 14, 22), "2": (15, 17, 26),
    "3": (18, 21, 26), "4": (22, 25, 29), "5": (26, 29, 26),
    "6": (30, 34, 29), "7": (35, 38, 24), "8": (39, 42, 28),
}
_SYMBOL = str.maketrans({
    "\uf0b4": "×", "\uf0b8": "÷", "\uf07f": "□", "\uf0b9": "≠", "\uf070": "π", "\uf0d7": "·",
})
# Only these pages have small superscripts in equations. Full-size raised
# numerators precede a slash. A raised number on other pages cites a footnote.
_POWERS = {27, 32, 39, 40, 41}


def _line(page, spans):
    parts = []
    for span in spans:
        text = span["text"]
        if span["font"] == "SymbolMT":
            text = text.translate(_SYMBOL)
        if re.search(r"[\ue000-\uf8ff\ufffd]", text):
            raise ValueError("Unmapped Louisiana mathematics glyph")
        if span["flags"] & 1 and span["size"] < 8 and text.strip():
            mark = text.strip()
            if page == 32 and mark == "o":
                text = "°"
            elif page in _POWERS and re.fullmatch("–?[0-9]", mark):
                text = "^(" + mark.replace("–", "-") + ")"
            elif page not in _POWERS and re.fullmatch("[1-6]", mark):
                text = text.replace(mark, f"[{mark}]")
            else:
                raise ValueError("Unexpected Louisiana mathematics superscript")
        parts.append(text)
    return " ".join("".join(parts).split())


def _page(pdf, page, grade):
    import pymupdf

    source = pdf[page - 1]
    content = source.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
    heading = "Kindergarten" if grade == "K" else f"Grade {grade}"
    if heading not in source.get_text()[:105]:
        raise ValueError(f"Louisiana grade heading changed on p. {page}")
    for block in content["blocks"]:
        for row in block["lines"]:
            x, y = row["bbox"][:2]
            if not 90 <= y < 740:
                continue
            spans = row["spans"]
            text = _line(page, spans)
            if not text:
                continue
            if x < 48 and y >= 690:
                # Retain the note on compound units, including its exponent.
                yield "note", text.replace("cm3", "cm^(3)") if page == 20 else text
            elif x > 500 and re.fullmatch(r"[K1-8]\.[A-Z]+", text):
                yield "domain", text
            elif x < 48:
                if re.match(r"^[A-Z]\.\s", text):
                    yield "cluster", text
            elif 53 <= x < 61 and re.match(r"^\d+\.\s", text):
                yield "number", text
            elif 64 < x < 140:
                yield "body", text
            elif x >= 53 and not spans[0]["flags"] & 16 and text != "Teachers Companion Documents.zip":
                raise ValueError(f"Unexpected Louisiana content position on p. {page}")


def _grade(grade, events):
    domain = cluster = code = None
    items, notes, cluster_notes = {}, {}, {}
    note = None
    numbers = Counter()
    for kind, text in events:
        if kind == "note":
            hit = re.match(r"^([1-6])\s*(.+)$", text)
            if hit:
                note, value = hit.groups()
                if note in notes:
                    raise ValueError("Repeated Louisiana footnote")
                notes[note] = value
            elif note:
                notes[note] += " " + text
            else:
                raise ValueError("Unexpected Louisiana footnote continuation")
        elif kind == "domain":
            if text.split(".")[0] != grade or text in numbers:
                raise ValueError("Unexpected Louisiana domain")
            domain, cluster, code = text, None, None
        elif kind == "cluster":
            if not domain or text[0] != ("A" if not cluster else chr(ord(cluster) + 1)):
                raise ValueError("Unexpected Louisiana cluster")
            cluster, code = text[0], None
            cluster_notes[f"{domain}.{cluster}"] = re.findall(r"\[([1-6])\]", text)
        elif kind == "number":
            label, statement = text.split(". ", 1)
            if not cluster or label != str(numbers[domain] + 1):
                raise ValueError("Unexpected Louisiana standard number")
            numbers[domain] += 1
            code = f"{domain}.{cluster}.{label}"
            items[code] = statement
        elif kind == "body" and code:
            # The example on p. 16 wraps at “900.” in the continuation
            # column. Page breaks within an item also retain their context.
            sep = "" if items[code].endswith(("real-", "three-", "3/4-", "y-", "100–")) else " "
            items[code] += sep + text
        else:
            raise ValueError("Unexpected Louisiana continuation")

    for identifier, statement in items.items():
        if not re.sub(r"\s*\[[1-6]\]$", "", statement).endswith((".", "?", ")", "…", "”")):
            raise ValueError(f"Incomplete Louisiana standard {identifier}")
        refs = re.findall(r"\[([1-6])\]", statement)
        # Note 4 on page 19 belongs to the entire 3.NBT.A cluster.
        refs += cluster_notes[identifier.rsplit(".", 1)[0]]
        if any(k not in notes for k in refs):
            raise ValueError(f"Missing Louisiana footnote on {identifier}")
        for k in refs:
            statement = statement.removesuffix(f"[{k}]").rstrip()
            statement += f" [{k}] {notes[k]}"
        yield (grade,), identifier, statement


def louisiana_math(body):
    import pymupdf

    rows = []
    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        if len(pdf) != 64 or "Updated December 21, 2017" not in pdf[0].get_text():
            raise ValueError("Unknown Louisiana mathematics edition")
        for grade, (start, end, size) in _TABLES.items():
            events = (event for page in range(start, end + 1) for event in _page(pdf, page, grade))
            grade_rows = list(_grade(grade, events))
            if len(grade_rows) != size:
                raise ValueError(f"Louisiana mathematics grade {grade} size changed")
            rows.extend(grade_rows)
    return rows
