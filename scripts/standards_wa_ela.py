"""Agency comparison for OSPI's formally adopted ELA edition during the transition year."""
from hashlib import sha256

from scripts.preview_wa_ela import _PDF, _compare, _read


def washington_ela(body):
    """Respect the two separate high school bands and the agency's 22 deferrals."""
    for code, text in _read(body).items():
        yield tuple(code.split(".")[1].split("-")), code, text


def check_ela_companion(grades, pdf, holds):
    """Fail closed on a changed source, band, statement or discrepancy inventory."""
    if sha256(pdf).hexdigest() != _PDF:
        raise ValueError("Washington ELA PDF changed. Review both source files.")
    import pymupdf

    records = {}
    for grade, rows in grades.items():
        for code, text in rows.items():
            if grade not in code.split(".")[1].split("-") or records.setdefault(code, text) != text:
                raise ValueError(f"Washington ELA: inconsistent grade band for {code}")
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        differences = _compare(records, (document[i].get_text() for i in range(15, 89)))
    if len(differences) != 77 or frozenset(differences) != frozenset(holds):
        raise ValueError("Washington ELA: check workbook and PDF differences before staging")
