"""Montana OPI grade documents, adopted November 2011. Keep the literal printed codes."""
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
_ID = re.compile(r"^((?:RL|RI|RF|RW|W|SL|L)\.\.?([0-9-]+)\.\d+)(\.?[a-z])?(?:\s+|$)")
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


def montana_ela(body):
    import pymupdf

    names = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Eleventh-Twelfth")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        cover = " ".join(doc[0].get_text().split())
        for band, name in zip(_PAGES, names, strict=True):
            title = name + (" Grades" if band == "11-12" else " Grade")
            if cover == f"Montana Content Standards for English Language Arts and Literacy – {title} Adopted November 2011":
                yield from _rows(_lines(doc, band), band)
                return
    raise ValueError("Montana ELA: unexpected edition or unresolved grade")
