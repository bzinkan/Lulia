"""Maine Learning Results for Social Studies, revised 2019."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree
from zipfile import ZipFile


_SHA256 = "233dc110ee945e23c2f1e816db3d21f7fa21ca38c3769bd929859d978c0885ed"
_LABEL = re.compile(
    r"(Civics & Government [1-6]|Geography [12]|History [123]|"
    r"Personal Finance|Economics|Global Connections): (.+)"
)
_SCOPES = {
    "Kindergarten": ("K",),
    **{f"Grade {i}": (str(i),) for i in range(1, 6)},
    "Grades 6-8": ("6", "7", "8"),
    "Grades 9-Diploma": ("9", "10", "11", "12"),
}


def _text(element):
    return " ".join("".join(t.text or "" for t in element.findall(".//{*}t")).split())


def _expectations(header, paragraphs):
    scope = _SCOPES[header]
    prefix = {"Grades 6-8": "6-8", "Grades 9-Diploma": "9-Diploma"}.get(header, scope[0])
    items = {}
    current = None
    for text in paragraphs:
        if label := _LABEL.fullmatch(text):
            # Display identifiers qualify the published labels by grade or band.
            code = prefix + "." + label[1].replace(" & ", ".").replace(" ", ".")
            if code in items:
                raise ValueError("Duplicate Maine expectation")
            current = items[code] = [label[2]]
        elif current and (re.match(r"^\([FD]\d+\)", text) or text.startswith("Students ")):
            current.append(text)
        else:
            raise ValueError("Unexpected Maine expectation continuation")
    for code, parts in items.items():
        if len(scope) > 1 and not all(any(p.startswith(f"({s}") for p in parts) for s in "FD"):
            raise ValueError("Missing Maine indicator column")
        yield scope, code, " ".join(parts)


def _table(table):
    rows = table.findall("{*}tr")
    headers = [_text(c) for c in rows[3].findall("{*}tc")[1:]]
    if headers in (["Grades 6-8"], ["Grades 9-Diploma"]):
        # Merged expectation cells alternate with separate F and D indicator columns.
        cells = [c for row in rows[4:] for c in row.findall("{*}tc")[1:]]
        yield from _expectations(headers[0], (
            _text(p) for c in cells for p in c.findall("{*}p") if _text(p)
        ))
    else:
        for header, cell in zip(headers, rows[4].findall("{*}tc")[1:], strict=True):
            yield from _expectations(header, (_text(p) for p in cell.findall("{*}p") if _text(p)))


def maine_social(body):
    if sha256(body).hexdigest() != _SHA256:
        raise ValueError("Unexpected Maine social studies edition")
    with ZipFile(BytesIO(body)) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    # Table zero is a historical eras reference.
    tables = document.findall(".//{*}body/{*}tbl")
    result = [row for table in tables[1:] for row in _table(table)]
    counts = Counter(scope[0] for scope, _, _ in result)
    if len(tables) != 17 or counts != {"K": 13, "1": 11, "2": 12, "3": 13, "4": 13, "5": 13, "6": 10, "9": 10}:
        raise ValueError("Incomplete Maine social studies tables")
    return result
