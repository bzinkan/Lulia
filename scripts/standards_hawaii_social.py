"""Pack and read HIDOE's 2018 core grade and course PDFs without changing their bytes."""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZipInfo


_HIGH = ("9", "10", "11", "12")
# HCSSS file stem, printed content prefix, number of rows including inquiry, digest.
_FILES = (
    ("grK", "K", 22,
     "1947e972bffc2ab139e2ac32d454f5ff68b2fcdaeb99db5478e47bb0cf07688c"),
    ("gr1", "1", 26,
     "e6219923e9a357da44c275ef08db7015ba4800a6de1e349d4fc36bd8fcb14b15"),
    ("gr2", "2", 27,
     "456443d0551956502b03ac065f7dc84ffa5183c991f829c3651a5d9360393fab"),
    ("gr3", "3", 33,
     "a8096aeb06e9952be8a04382e8173387aff4f911d26494ce2d576025f54bf6a6"),
    ("gr4", "4", 34,
     "d0a0b31eb0475bc3e34c94c19ffbb8a93f42d39b1ca693f1ae628b0361705c40"),
    ("gr5", "5", 32,
     "8ffb0137ac26112f8611fb58fd1edb9fb1a6696dcdf2c282e77477b903e1d4a8"),
    ("gr6WorldHist", "6", 36,
     "f7f17e1f5401317d8722e665c023ef22d15de5f884265eddda7b3d13d7ceb922"),
    ("gr8USHist", "8", 34,
     "70d3d71b8016121f7fe63b89556402dda2e744192638bd3a1223b26f4019a65b"),
    ("HawaiianKingdom", "7HHK", 26,
     "17530ea932903acec93a98035376fadcc2f54232c0947e6e30bb5a8c4b14ece4"),
    ("ModernHistoryHawaii", "MHH", 27,
     "2bdc31688fc5924e931fdfb444cc5f132ce4c21baeecc9bddff702ec1659a619"),
    ("PacificIslandStudies", "7PI", 24,
     "505fa35f0529271b005535016147cec95ef93784a525fe0a7a3811c67429ef30"),
    ("Democracy", "PID", 25,
     "7d6ef92c2d2760643f73a0e0e0bee191dd231420c77f61882eaefd208e4ef25a"),
    ("USHistoryGovernment", "US", 47,
     "5b515616b1859929b8579690eba206ab32891c726da2db653b74cf0e9afbf08d"),
    ("WorldHistoryCulture", "WH", 38,
     "7a3d3fd039ba4954ae6c2a7302e372d46032f63a97bcc5309330c8d0fa57248e"),
)
_LABEL = re.compile(r"(Inquiry|Content) Standards? (SS[ .][A-Za-z0-9.-]+)$")
_DIFFERENCES = {
    "SS.K-2.5.3", "SS.6-8.5.1", "SS.6-8.5.4", "SS.9-12.1.1", "SS.9-12.4.2", "SS.9-12.5.4",
}


def _check(name, raw, digest):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Hawaiʻi publication changed: {name}")


def pack(directory):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as package:
        for name, _, _, digest in _FILES:
            entry = ZipInfo(f"HCSSS{name}.pdf")
            entry.create_system = 3
            raw = (directory / entry.filename).read_bytes()
            _check(entry.filename, raw, digest)
            package.writestr(entry, raw)
    return buffer.getvalue()


def _page(lines):
    # Two topic labels share a text line with the code at the next column.
    # Restrict continuations to the standard itself, excluding sample concepts.
    rows = []
    for x, _, text in sorted(lines, key=lambda line: line[1]):
        if match := _LABEL.search(text):
            rows.append((match[2], match[1], []))
        elif rows:
            _, kind, parts = rows[-1]
            left, right = (200, 215) if kind == "Inquiry" else (246, 280)
            if left <= x <= right:
                parts.append(text)
    for code, kind, parts in rows:
        if not parts:
            raise ValueError(f"Missing Hawaiʻi statement {code}")
        yield code, kind, " ".join(parts)


def _read_pdf(raw):
    import pymupdf

    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        for page in pdf:
            lines = []
            for block in page.get_text("dict", flags=flags)["blocks"]:
                for line in block["lines"]:
                    x, y, *_ = line["bbox"]
                    text = "".join(span["text"] for span in line["spans"])
                    if text.strip():
                        lines.append((round(x), y, " ".join(text.split())))
            yield from _page(lines)


def _combine(tables):
    selected, readings, inquiry = {}, {}, {}
    for prefix, rows in tables:
        # SS.7HHK and SS.7PI are grade 7. The four high school courses
        # explicitly use the 9–12 band and are not assigned a particular year.
        grades = (prefix[0],) if prefix[0] in "K12345678" else _HIGH
        for code, kind, text in rows:
            if kind == "Content" and code[3:].split(".")[0] != prefix:
                raise ValueError(f"Unexpected Hawaiʻi course label {code}")
            readings.setdefault(code, set()).add(text)
            # The catalog permits one description per code across grades.
            # Retain the first printed copy in HIDOE index order for comparison
            # only. SOURCE_DISAGREEMENTS holds every known conflicting code.
            if kind == "Inquiry":
                text = inquiry.setdefault(code, text)
            for grade in grades:
                key = (grade, code)
                if key in selected and kind != "Inquiry":
                    raise ValueError(f"Repeated Hawaiʻi content code {code}")
                selected.setdefault(key, text)
    if {c for c, texts in readings.items() if len(texts) > 1} != _DIFFERENCES:
        raise ValueError("Review differences in Hawaiʻi inquiry statements")
    for (grade, code), text in selected.items():
        yield (grade,), code, text


def hawaii_social(body):
    tables = []
    try:
        with ZipFile(BytesIO(body)) as package:
            if package.namelist() != [f"HCSSS{key}.pdf" for key, *_ in _FILES]:
                raise ValueError("Expected 14 Hawaiʻi core social studies PDFs in order")
            for entry, (_, prefix, count, digest) in zip(package.infolist(), _FILES, strict=True):
                if entry.file_size > 500_000:
                    raise ValueError("Unexpected Hawaiʻi PDF size")
                raw = package.read(entry)
                _check(entry.filename, raw, digest)
                rows = list(_read_pdf(raw))
                if len(rows) != count or len({r[0] for r in rows}) != count:
                    raise ValueError(f"Incomplete Hawaiʻi standards for {entry.filename}")
                tables.append((prefix, rows))
    except BadZipFile as exc:
        raise ValueError("Invalid Hawaiʻi archive") from exc
    return list(_combine(tables))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory with the original HCSSS PDFs")
    directory = parser.parse_args().directory
    payload = pack(directory)
    with (directory / "hi-social-2018.zip").open("xb") as archive:
        archive.write(payload)
