"""Washington OSPI math, adoption workbook v4.0. Course placements stay out of grade lists."""
from collections import Counter
from io import BytesIO
import re


_COUNTS = dict(zip("K12345678", (26, 25, 30, 29, 32, 30, 33, 27, 32)))
_DOMAINS = {"DA": "Data Analysis", "Q": "Quantity", "R": "Relationships", "SR": "Spatial Reasoning"}


def _rows(data):
    observed = Counter()
    seen = set()
    for row in data:
        code, grade, domain, text = row[:4]
        match = re.fullmatch(r"M\.([K1-8])\.(DA|Q|R|SR)\.[A-Z]+\.[1-9]\d*", code or "")
        if (not match or match[1] != str(grade) or domain != _DOMAINS[match[2]]
                or code in seen or not isinstance(text, str) or not text.strip()):
            raise ValueError(f"Check Washington grade, domain, code or wording for {code}")
        observed[str(grade)] += 1
        seen.add(code)
        yield (str(grade),), code, " ".join(text.split())
    if observed != _COUNTS:
        raise ValueError("Incomplete Washington K–8 grade lists")


def math_2026(body):
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True, keep_links=False, data_only=True)
    try:
        if " ".join(str(book["File Overview"]["A2"].value).split()) != "November 2026 | v4.0":
            raise ValueError("Check the Washington workbook revision")
        rows = book["K-8 and Connections"].iter_rows(min_row=3, max_col=4, values_only=True)
        if [str(v).strip() for v in next(rows)] != ["Full Code", "Grade Level", "Domain", "2026 Mathematics Standard"]:
            raise ValueError("Check the Washington K–8 headers")
        yield from _rows(rows)
    finally:
        book.close()


def check_companion(grades, body, holds):
    """Require the same set of manual checks after comparing with the separately pinned PDF."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        pages = [" ".join(p.get_text().split()) for p in doc]
    exceptions = set()
    for values in grades.values():
        for code, text in values.items():
            pattern = re.compile(r"(?<!\w)" + re.escape(code) + r"(?![\w.])")
            locations = [page for page in pages if pattern.search(page)]
            if not any(text in page for page in locations):
                exceptions.add(code)
    if exceptions != holds:
        raise ValueError("Review the Washington workbook and PDF differences")
    if not re.search(r"\bM\.8\.G\.B\.6\b", pages[58]):
        raise ValueError("Reconcile the grade 8 geometry identifier on PDF page 59")
