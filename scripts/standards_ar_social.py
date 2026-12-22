"""Arkansas 2022 social studies performance expectations, K–8."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


# Source files in a fixed order, with the pages containing the performance tables.
_FILES = {
    "ar-k4.pdf": ("deed251de955ff38f701d319d29a53f495aca94c69b9930f3e0012eb084d621b", range(10, 28)),
    "ar-56.pdf": ("ad4a0718ab4375a83e058a0aaac910bdf06b66942ee9454a441005f2a4e2844a", (*range(8, 15), *range(22, 36))),
    "ar-7.pdf": ("a4c5d2244a581b0e141b1f448f0ee5d6273397c88788dd08683d342ed1cb7fb4", range(8, 22)),
    "ar-8.pdf": ("9a79bde45c0010ac3005eda563fa3794f7eaf8f6ab93dfd735f3ec9d6771c72c", range(7, 13)),
    "ar-hist.pdf": ("e6de7f7f003933341933e48408e490c584b43aa6f843f945a6dcbbb8da381af7", range(8, 18)),
}
_CODE = re.compile(r"[CEGH]\.\d+\.(K|[1-8]|ARH)\.\d+|H32\.7\.7|E\.1\.3\.7e\.g\.,")
_COUNTS = {"K": 36, "1": 37, "2": 38, "3": 39, "4": 40, "5": 25, "6": 45, "7": 44, "8": 22, "ARH": 34}
# The K–4 file repeats these six cells on the last two pages.
_REPEATS = {f"H.1.{g}.6" for g in "K1234"} | {"H.1.4.7"}


def _check(name, body):
    if sha256(body).hexdigest() != _FILES[name][0]:
        raise ValueError(f"Arkansas: changed publication {name}")
    return body


def arkansas_bundle(folder):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        for name in _FILES:
            info = ZipInfo(name)
            info.create_system = 3
            archive.writestr(info, _check(name, (folder / name).read_bytes()))
    return data.getvalue()


def _read_table(name, pages):
    records = {}
    current = None
    for number, page in pages:
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        if len(lines) < 5 or not lines[-3].endswith("- Revised 2022"):
            raise ValueError(f"Arkansas: changed page footer in {name} page {number}")
        # Preserve examples that cross page breaks. A teacher note can also
        # continue on the next page, but it is outside the student objective.
        for line in lines[2:-3]:
            if match := _CODE.fullmatch(line):
                grade = match[1] or ("7" if line == "H32.7.7" else "3")
                if name == "ar-7.pdf" and line.startswith("G.1.5."):
                    grade = "7"  # Grade 7 heading, printed 5 in code. Keep the discrepancy.
                title = {"K": "Grades K-4", "ARH": "Grades 7/8 Arkansas History"}.get(grade, f"Grade {grade}")
                if (lines[0] != title and not (lines[0] == "Grades K-4" and grade in "1234")):
                    raise ValueError(f"Arkansas: unexpected grade for {line}")
                current = []
                records.setdefault((grade, line), []).append(current)
            elif line in {"Disciplinary Strand", "Civics", "Economics", "Geography", "History"} or line.startswith(("History - ", "Teacher Note:")):
                current = None
            elif current is not None:
                current.append(line)
    for (grade, code), versions in records.items():
        bodies = {" ".join(parts) for parts in versions}
        if len(bodies) != 1 or len(versions) != (2 if code in _REPEATS else 1):
            raise ValueError(f"Arkansas: conflicting or repeated code {code}")
        text = bodies.pop()
        if len(text) < 15 or "Knowledge and Skill Performance" in text or text.endswith((":", "●", ",")):
            raise ValueError(f"Arkansas: check statement boundary {code}")
        yield grade, code, text


def arkansas_social(body):
    import pymupdf

    rows = []
    with ZipFile(BytesIO(body)) as archive:
        if archive.namelist() != list(_FILES):
            raise ValueError("Arkansas: expected five publications")
        for name, (_, numbers) in _FILES.items():
            with pymupdf.open(stream=_check(name, archive.read(name)), filetype="pdf") as doc:
                rows.extend(_read_table(name, ((n, doc[n - 1].get_text()) for n in numbers)))
    if Counter(grade for grade, _, _ in rows) != _COUNTS:
        raise ValueError("Arkansas: incomplete performance expectations")
    for grade, code, text in rows:
        yield ("7", "8") if grade == "ARH" else (grade,), code, text
