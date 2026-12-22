"""Arkansas general science performance expectations from the nine state grade PDFs."""
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


# File hash, PDF page and number of student objectives on each page.
_GRADES = {
    "K": ("68af58039fe94e873be9cb11ab5d8e3eee5bbc7f13f682d43617781677daf2c3",
          {11: 2, 13: 4, 15: 4, 17: 3}),
    "1": ("36ea2665bf9323cecf86d604198d27779570040b24d7099a58cb824bb8efe17f",
          {8: 4, 10: 3, 12: 2, 13: 3}),
    "2": ("3d368f315498005145ad97767960ceeedee5d6ccd2ea00d0d8b093859247240a",
          {5: 4, 7: 3, 9: 4, 11: 3}),
    "3": ("792624aad716cef5ee1334b9ec7f737690e00badc0578a50e15ec04e72611c30",
          {5: 4, 7: 4, 9: 4, 11: 3, 13: 3}),
    "4": ("131a22607422e6ef3819c00585f38beaeec0d20ed30e6264727a850b9c9d6432",
          {5: 3, 6: 2, 8: 5, 11: 4, 13: 3}),
    "5": ("8ae460226d900450dd4375eb5a879f82166a797b9d5d10a93da36ad3d59724bf",
          {12: 3, 14: 3, 16: 4, 18: 3, 20: 3}),
    "6": ("1781717bdcda0902c331348b666a564b0f539090183b595caa8909b309cfe7ba",
          {12: 3, 14: 4, 16: 3, 18: 1, 19: 2, 21: 3, 23: 4}),
    "7": ("e02ba53789835b6026b7e3f8bff0200ce86238baae0eb4d31f727fd1c94cdf11",
          {12: 3, 14: 3, 16: 2, 18: 5, 21: 2, 23: 2, 25: 1, 26: 4}),
    "8": ("eca0c35b668974c9437aa038fb5fa989ba54ff4a0e67c95210fe04757a0fb097",
          {11: 3, 13: 5, 16: 2, 18: 3, 21: 1, 22: 2, 24: 5, 27: 4}),
}
_START = "Students who demonstrate understanding can:"
_END = "The performance expectations above"
_CODE = re.compile(r"(?:^| )([K1-8]-(?:ESS|ETS|PS|LS)\d-\d)\s+")


def _check(grade, body):
    if sha256(body).hexdigest() != _GRADES[grade][0]:
        raise ValueError(f"Arkansas science: changed grade {grade} file")
    return body


def science_bundle(directory):
    """Package the grade files deterministically for private staging."""
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for grade in _GRADES:
            member = ZipInfo(f"ar-science-{grade}.pdf")
            member.create_system = 3
            archive.writestr(member, _check(grade, (directory / member.filename).read_bytes()))
    return out.getvalue()


def _lines(page, grade):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", ()):
            text = "".join(span["text"] for span in line["spans"])
            # The K–4 font's text layer uses the glyph index for the Latin
            # alphabet, with U+0003 as its space. Keep ordinary PDF text intact.
            if grade in "K1234" and "\x03" in text:
                text = "".join(chr(ord(c) + 29) if ord(c) < 100 and c != " " else c for c in text)
                text = text.replace("¶s", "’s")
            if text.strip():
                yield " ".join(text.split())


def _page(grade, lines, expected):
    lines = list(lines)
    if lines.count(_START) != 1:
        raise ValueError(f"Arkansas science: missing student heading in grade {grade}")
    table, end, _ = " ".join(lines[lines.index(_START) + 1:]).partition(_END)
    parts = _CODE.split(table)
    if not end or parts[0] or len(parts) != 2 * expected + 1:
        raise ValueError(f"Arkansas science: check grade {grade} table")
    for code, cell in zip(parts[1::2], parts[2::2]):
        text = cell.partition("[")[0].strip()
        if code == "8-ETS1-1":
            # This clarification on page 27 has no opening bracket.
            text = text.partition(" AR Clarification:")[0]
        if (code[0] != grade or not re.fullmatch(r"[A-Z][a-zA-Z0-9 ./–’':,();-]+\.\*?", text)
                or "Assessment Boundary" in text or "Clarification" in text):
            raise ValueError(f"Arkansas science: check {code} in grade {grade}")
        yield (grade,), code, text


def arkansas_science(body):
    import pymupdf

    with ZipFile(BytesIO(body)) as archive:
        if archive.namelist() != [f"ar-science-{g}.pdf" for g in _GRADES]:
            raise ValueError("Arkansas science: expected nine grade files")
        for grade, (_, pages) in _GRADES.items():
            data = _check(grade, archive.read(f"ar-science-{grade}.pdf"))
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                for number, expected in pages.items():
                    yield from _page(grade, _lines(doc[number - 1], grade), expected)
