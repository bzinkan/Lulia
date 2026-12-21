"""Massachusetts DESE Standards Navigator, History and Social Science, all courses."""
from collections import Counter
from html import unescape
import re


_COUNT = dict(zip("K12345678", (16, 27, 23, 20, 39, 36, 51, 35, 50), strict=True))
_RECORD = re.compile(r'<span id="[^"]*?_ctl(\d+)_RadLabel(Code|Text)">(.*?)</span>', re.DOTALL)
_GRADE = re.compile(r"(?:HSS\.([K1-7])|8)\.T\d[a-z]?\.\d+")


def _pairs(html):
    # Pair the code and objective by the agency's row ID. The grade 8 codes
    # omit the HSS prefix and use unpadded numbers. Keep the published forms.
    rows = {}
    for number, key, value in _RECORD.findall(html):
        row = rows.setdefault(number, {})
        if key in row:
            raise ValueError("Duplicate Massachusetts agency field")
        row[key] = value.strip()
    for row in rows.values():
        if row.keys() != {"Code", "Text"}:
            raise ValueError("Unpaired Massachusetts agency fields")
        code = row["Code"]
        if not (grade := _GRADE.fullmatch(code)):
            continue  # Pre-K and course-only identifiers
        text = " ".join(row["Text"].replace("<br />", " ").split())
        if "<" in text or not text:
            raise ValueError(f"{code}: unexpected Massachusetts statement markup")
        yield (grade[1] or "8",), code, unescape(text)


def massachusetts_social(body):
    html = body.decode("utf-8-sig")
    rows = list(_pairs(html))
    if ("History and Social Science" not in html
            or Counter(g[0] for g, _, _ in rows) != _COUNT
            or len({code for _, code, _ in rows}) != len(rows)):
        raise ValueError("Incomplete Massachusetts history and social science table")
    return rows


MASSACHUSETTS_READERS = {("MA", "Social Studies"): massachusetts_social}
