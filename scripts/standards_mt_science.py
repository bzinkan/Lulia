"""Pair Montana science wording with the identifiers printed in OPI's guides."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


_SOURCE = "Montana-Science-Content-Standards-2016.pdf"
_HASHES = {
    "Montana-Science-Content-Standards-2016.pdf":
        "737bb2b13fb720b4b2bd90d667932e4d06536f6968617fdf9ce2900e1090938a",
    "00.Grade-K-Science-Model-Curriculum-Guide-11-29-17.pdf":
        "f4d2b70dee68b2d3555598f48532774171a986a740db1304571efc97570a97c3",
    "01.Grade-1-Science-Model-Curriculum-Guide-11-2-18.pdf":
        "8bc7e35a33434e8fd1f87e8ab7376580bea87f7b1b524fb020cea34698891fc1",
    "02.Grade-2-Science-Model-Curriculum-Guide-10-15-18-1.pdf":
        "0c49a8b0c8298796e98071fd65f0156b20a498f68bf7cf97ee924e46776f515b",
    "03.Grade-3-Science-Model-Curriculum-Guide-11-29-17.pdf":
        "d832fb96393893fdc0b722ff5830fb8dab6ccab420815d819926a98a792492bd",
    "04.Grade-4-Science-Model-Curriculum-Guide-11-29-17.pdf":
        "a6d9ce899577f2da949af18771d81ae395e5ef77107be9a77ef37838cb6db4b0",
    "05.Grade-5-Science-Model-Curriculum-Guide-10-15-2018-1.pdf":
        "eac4ac44cddb395a77730a0b2814f3a07736e2b36b7f7cff590fc818faf16326",
    "06-8.Grade-6-8-Earth-and-Space-Science-Model-Curriculum-Guide-11-29-17.pdf":
        "6d68fb53d3450f6fd66187263472e5fc42e899642e2717920e47b77c8bf9962a",
    "06-8.Grade-6-8-Life-Science-Model-Curriculum-Guide-11-29-17.pdf":
        "7f6790eadd3d09f46175ed5a5fe918788886a0338de86f8cf434844bac15abf8",
    "06-8.Grade-6-8-Physical-Science-Model-Curriculum-Guide-11-2-17.pdf":
        "904c81a949f6418bd6fa9c1566d1dd7c6ebfc666f54e4249d7bff25af85c3771",
}

# Guide order, source PDF page, grade heading, identifier prefix, bullet count.
_TABLES = (
    (5, "Kindergarten", "K", 10),
    (6, "First Grade", "1", 9),
    (7, "Second Grade", "2", 11),
    (8, "Third Grade", "3", 15),
    (9, "Fourth Grade", "4", 14),
    (10, "Fifth Grade", "5", 13),
    (13, "Sixth-Eighth Grades", "MS-ESS", 15),
    (12, "Sixth-Eighth Grades", "MS-LS", 19),
    (11, "Sixth-Eighth Grades", "MS-PS", 18),
)
_STRAND = re.compile(r"(?m)^(?:PHYSICAL|LIFE|EARTH AND SPACE) SCIENCE content standards[^\n]+$")
_IDENTIFIER = re.compile(r"((?:K|[1-5]|MS)-(?:PS|LS|ESS)\d-\d{1,2})\.?NGSSIdentifier")


def _original(name, data):
    if sha256(data).hexdigest() != _HASHES[name]:
        raise ValueError(f"Montana science file changed: {name}")
    return data


def mt_science_bundle(directory):
    """Keep exact agency bytes in a reproducible archive."""
    stream = BytesIO()
    with ZipFile(stream, "w") as bundle:
        for name in _HASHES:
            info = ZipInfo(name)
            info.create_system = 3
            bundle.writestr(info, _original(name, (directory / name).read_bytes()))
    return stream.getvalue()


def _pair(page_text, guide_text, heading, prefix, count):
    if "Science Content Standards for " + heading not in page_text:
        raise ValueError(f"Wrong Montana science page for {heading}")
    sections = _STRAND.split(page_text)[1:]
    middle = prefix.startswith("MS-")
    if len(sections) != (1 if middle else 3):
        raise ValueError(f"Check Montana science strands for {heading}")
    statements = [" ".join(s.replace("\uf020", "").split())
                  for section in sections for s in section.split("\uf0b7")[1:]]
    if len(statements) != count:
        raise ValueError(f"Check Montana science bullet count for {heading}")
    guide = " ".join(guide_text.split())
    grades = ("6", "7", "8") if middle else (prefix,)
    for statement in statements:
        if len(statement) < 20 or guide.count(statement) != 1:
            raise ValueError(f"Montana content and guide differ for {heading}")
        # Wraps can split the printed identifier, including between its letters.
        # Strip spaces only from the text following the exact statement match.
        suffix = guide.partition(statement)[2][:80].replace(" ", "")
        match = _IDENTIFIER.match(suffix)
        if not match or not match[1].startswith(prefix if middle else prefix + "-"):
            raise ValueError(f"Missing or misplaced Montana guide identifier for {heading}")
        yield grades, match[1], statement


def montana_science(body):
    import pymupdf

    with ZipFile(BytesIO(body)) as bundle:
        names = bundle.namelist()
        if names != list(_HASHES):
            raise ValueError("Expected the Montana standards and nine K–8 science guides")
        source = _original(_SOURCE, bundle.read(_SOURCE))
        with pymupdf.open(stream=source, filetype="pdf") as doc:
            if len(doc) != 20:
                raise ValueError("Expected Montana's 2016 science standards")
            for name, (number, heading, prefix, count) in zip(names[1:], _TABLES, strict=True):
                data = _original(name, bundle.read(name))
                with pymupdf.open(stream=data, filetype="pdf") as guide:
                    text = "\n".join(page.get_text() for page in guide)
                    yield from _pair(doc[number - 1].get_text(), text, heading, prefix, count)
