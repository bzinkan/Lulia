"""Montana OPI grade documents, adopted November 2011. Keep the literal printed codes."""
from hashlib import sha256
import re


_PAGES = {
    "1": (5, 11), "2": (4, 10), "3": (4, 11), "4": (4, 11), "5": (4, 11),
    "6": (3, 9), "7": (3, 8), "8": (4, 9), "11-12": (4, 10),
}
_HEADINGS = {
    "Key Ideas and Details", "Craft and Structure", "Integration of Knowledge and Ideas",
    "Range of Reading and Level of Text Complexity", "Phonics and Word Recognition", "Fluency",
    "Print Concepts", "Phonological Awareness", "Text Types and Purposes",
    "Production and Distribution of Writing", "Research to Build and Present Knowledge",
    "Range of Writing", "Comprehension and Collaboration", "Presentation of Knowledge and Ideas",
    "Conventions of Standard English", "Knowledge of Language", "Vocabulary Acquisition and Use",
}
_ID = re.compile(r"^((?:RL|RI|RF|RW|W|SL|L)\.\.?(K|[0-9-]+)\.\d+)(\.?[a-z])?(?:\s+|$)")
_SKIP = {"(Not applicable to literature)", "Begins in grade 2", "Begins in grade 3",
         "Begins in grade 4", "Begins at grade 4"}


def _lines(doc, band):
    first, last = _PAGES[band]
    for i in range(first - 1, last):
        text = doc[i].get_text()
        for raw in text.replace("RI.11-\n12.", "RI.11-12.").splitlines():
            line = " ".join(raw.split())
            if not line or line in _HEADINGS or line.startswith("M C S "):
                continue
            if re.match(r"^(Reading|Writing|Speaking and Listening|Language) Standards\b", line):
                continue
            yield line


def _rows(lines, band):
    groups = {}
    code = None
    for line in lines:
        m = _ID.match(line)
        if m:
            label, grade, sub = m.groups()
            if grade != band:
                raise ValueError(f"Montana ELA: wrong band for {label}")
            # The fluency table prints four letters with no parent code.
            if not sub or label == "RF.3.4":
                code = label + (sub or "")
                if code in groups:
                    raise ValueError(f"Montana ELA: duplicate {code}")
                groups[code] = []
                line = line[m.end():]
            elif code != label and (code, line) != ("L.11-12.4", "L.11-12.5.b"):
                # This misprinted subpart and its other use are held. Never relabel it.
                raise ValueError(f"Montana ELA: misplaced subpart {line}")
        if line:
            if code is None:
                raise ValueError(f"Montana ELA: unexpected heading {line}")
            groups[code].append(line)
    for key, parts in groups.items():
        statement = " ".join(parts)
        if not statement or not statement[0].isupper() and statement not in _SKIP:
            raise ValueError(f"Montana ELA: check text for {key}")
        if statement not in _SKIP:
            yield tuple(band.split("-")), key, statement


# These two documents have separate code and text columns. The combined
# publication supplies identifiers only where its wording agrees verbatim.
_PAIRED = {
    "K": ("mt-ela-k-2011", "- Kindergarten", 41),
    "9-10": ("mt-ela-9-10-2011", "Ninth-Tenth Grade", 41),
}


def _column_rows(page):
    marks, prose = [], []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            x, y = line["bbox"][:2]
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            if y > 525 or not text or text in _HEADINGS or re.match(
                    r"^(Reading|Writing|Speaking and Listening|Language) Standards\b", text):
                continue
            if x < 100:
                match = _ID.match(text)
                if not match:
                    raise ValueError(f"Montana ELA: unknown printed code {text}")
                marks.append((y, match.group().strip()))
                text = text[match.end():]
            if text:
                prose.append((y, text))
    # The long RL.9-10.10 entry centers its identifier on the second line.
    # The other entries have at most eight points of vertical drift.
    prose.sort()
    starts = []
    for y, code in sorted(marks):
        drift = 14 if code == "RL.9-10.10" else 8
        index = next((i for i, (top, _) in enumerate(prose) if abs(top - y) <= drift), None)
        if index is None or (starts and index <= starts[-1][0]):
            raise ValueError(f"Montana ELA: uncertain row for {code}")
        starts.append((index, code))
    if not starts or starts[0][0] != 0:
        raise ValueError("Montana ELA: unpaired column text")
    for i, (start, code) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(prose)
        yield code, " ".join(text for _, text in prose[start:end])


def _paired_lines(rows, band, guide):
    expected = ("RI.K.2", "RI.K.3") if band == "K" else ("W.9-10.10",)
    found = []
    for code, text in rows:
        if band == "K" and code == "RI.K.2":
            # Both rows in the grade book are printed RI.K.2.
            code = "RI.K.2" if not found else "RI.K.3"
            if guide.count(f"{code[-1]} {text} ({code})") != 1:
                raise ValueError(f"Montana ELA: check combined guide for {code}")
            found.append(code)
        if band == "9-10" and code == "W.9-10.9.b":
            before, marker, after = text.partition(" Write routinely ")
            if not marker or guide.count(f"10 Write routinely {after} (W.9-10.10)") != 1:
                raise ValueError("Montana ELA: check Range of Writing against combined guide")
            yield f"{code} {before}"
            code, text = "W.9-10.10", "Write routinely " + after
            found.append(code)
        yield f"{code} {text}"
    if tuple(found) != expected:
        raise ValueError("Montana ELA: missing or extra paired rows")


def _paired_book(doc, body, publisher, band):
    import pymupdf
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    name, _, count = _PAIRED[band]
    source = PUBLICATIONS[name]
    if (not publisher or sha256(body).hexdigest() != source.sha256
            or sha256(publisher).hexdigest() != source.companion_sha256):
        raise ValueError("Montana ELA: check both publications")
    with pymupdf.open(stream=publisher, filetype="pdf") as combined:
        guide = " ".join(combined[11 if band == "K" else 36].get_text().split())
    rows = (row for i in range(3, 9) for row in _column_rows(doc[i]))
    result = list(_rows(_paired_lines(rows, band, guide), band))
    if len(result) != count:
        raise ValueError("Montana ELA: check the number of grade book standards")
    return result


def montana_ela(body, publisher=None):
    import pymupdf

    names = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Eleventh-Twelfth")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        cover = " ".join(doc[0].get_text().split())
        for band, (_, title, _) in _PAIRED.items():
            if cover == f"Montana Content Standards for English Language Arts and Literacy {title} Adopted November 2011":
                yield from _paired_book(doc, body, publisher, band)
                return
        for band, name in zip(_PAGES, names, strict=True):
            title = name + (" Grades" if band == "11-12" else " Grade")
            if cover == f"Montana Content Standards for English Language Arts and Literacy – {title} Adopted November 2011":
                yield from _rows(_lines(doc, band), band)
                return
    raise ValueError("Montana ELA: unexpected edition or unresolved grade")
