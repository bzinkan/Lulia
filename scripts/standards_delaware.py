"""Delaware's four K–12 agency DOCX files. Pack them locally without changing the documents."""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZipInfo


_MEMBERS = {
    "Civics": "e887139ca56c1beceb23f4328a926a07b5bc1fc2f66c6d9ca29deb36ad766eff",
    "Economics": "36fa0a8d5143a58527faef761fa0d71cae222e5433aa73da5619b4dcaf1de3c7",
    "Geography": "73474bfd67efce2e32e529b6411f8fb9edf481f0cc3323f2eec66d562f2753fa",
    "History": "04d6c5e02182128520ffbef1120c868f03334ac915b827a97c73caa55c777a5d",
}
_BANDS = {"K-3": ("K", "1", "2", "3"), "4-5": ("4", "5"), "6-8": ("6", "7", "8"),
          "9-12": ("9", "10", "11", "12")}
_NUMBERS = ("One", "Two", "Three", "Four")
_COUNTS = {"Civics": 25, "Economics": 18, "Geography": 19, "History": 23}
# Continuation paragraphs belong to the same grade benchmark. Never turn a history
# period, example or component of a geography expectation into a separate code.
_PARTS = {"Geography.1.9-12a": 4, "History.4.K-3a": 2, "History.4.K-3b": 3,
          "History.4.4-5a": 5, "History.4.4-5b": 4, "History.4.6-8a": 5, "History.4.6-8b": 5,
          "History.4.9-12a": 6, "History.4.9-12b": 4}


def _filename(strand):
    return f"DE-K-12-{strand}-Standards-2018.docx"


def _verify(strand, payload):
    if hashlib.sha256(payload).hexdigest() != _MEMBERS[strand]:
        raise ValueError(f"Delaware {strand} file changed. Check the agency edition.")


def pack(directory):
    """Build identical archive bytes on Windows, Linux and macOS from the original four downloads."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for strand in _MEMBERS:
            info = ZipInfo(_filename(strand))
            info.create_system = 3
            data = (directory / info.filename).read_bytes()
            _verify(strand, data)
            archive.writestr(info, data)
    return output.getvalue()


def _benchmarks(strand, paragraphs):
    anchor = 0
    records = {}
    current = None
    for text in paragraphs:
        text = " ".join(text.split())
        if not text:
            continue
        if text.startswith(f"{strand} Anchor Standard "):
            if anchor >= 4 or not text.startswith(f"{strand} Anchor Standard {_NUMBERS[anchor]}:"):
                raise ValueError(f"Check Delaware {strand} anchor order")
            anchor += 1
            current = None
        elif match := re.fullmatch(r"(K-3|4-5|6-8|9-12)([ab]):\s*(Students will .+)", text):
            # K-3a, for example, is printed repeatedly. Include the printed
            # strand and anchor number to disambiguate the benchmark.
            band, part, statement = match.groups()
            code = f"{strand}.{anchor}.{band}{part}"
            if not anchor or code in records:
                raise ValueError(f"Invalid Delaware benchmark {code}")
            current = [statement]
            records[code] = (_BANDS[band], current)
        elif current is not None and text.startswith("--"):
            current.append(text)
        elif current is not None or re.match(r"[K0-9]+-", text):
            raise ValueError(f"Unexpected Delaware wording under {strand} {anchor}")
    if anchor != 4 or len(records) != _COUNTS[strand]:
        raise ValueError(f"Check completeness of the Delaware {strand} benchmarks")
    for code, (grades, parts) in records.items():
        if len(parts) != 1 + _PARTS.get(code, 0):
            raise ValueError(f"Check Delaware continuation paragraphs for {code}")
        yield grades, code, " ".join(parts)


def delaware_social(body):
    from docx import Document

    try:
        with ZipFile(BytesIO(body)) as archive:
            if archive.namelist() != [_filename(s) for s in _MEMBERS]:
                raise ValueError("Delaware requires exactly four agency files in order")
            for strand in _MEMBERS:
                info = archive.getinfo(_filename(strand))
                if info.file_size > 100_000:
                    raise ValueError("Unexpected Delaware document size")
                data = archive.read(info)
                _verify(strand, data)
                document = Document(BytesIO(data))
                yield from _benchmarks(strand, (p.text for p in document.paragraphs))
    except BadZipFile as exc:
        raise ValueError("Invalid Delaware archive") from exc


DELAWARE_READERS = {("DE", "Social Studies"): delaware_social}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with the four original DOCX files")
    args = parser.parse_args()
    data = pack(args.directory)
    with (args.directory / "de-social-2018.zip").open("xb") as output:
        output.write(data)


if __name__ == "__main__":
    main()
