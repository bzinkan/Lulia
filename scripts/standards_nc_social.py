"""North Carolina social studies. Keep the March 2026 grade objectives as printed."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


_FILES = {
    "nc-K.txt": "a1601a79cda506db2296967fc4a9f313d304bf9249e93d1a2031534b44ff3794",
    "nc-1.txt": "77b22c152d0699885b23cd8d9053a73da96eb3b93b857eeaf78b48bd419546f0",
    "nc-2.txt": "773fdcec09c2a54319dd77a7d143692eb9ab6e927d07174043ecae59379c7ff6",
    "nc-3.txt": "113a06831b340b1ac81ec6d1b4089115f313e444cd08a9518301f13a0793bc3c",
    "nc-4.txt": "ed0deac6cab750277609469a1855e5129f06de09b97bd52f5cb0298816dcc03a",
    "nc-5.txt": "fc60c373b50f07a7dd78c997774bd5a2338477ca1e7974f31f9251c92eed19f1",
    "nc-6.txt": "fb5a9b3c8c0d3ea16dd74fadada28b8b77e1be434dd69700442979a0f06d8a8c",
    "nc-7.txt": "39e6cea699d3caad92f6c023d543c22b143a1628e1ca7d5fe89e77a5a4ee7e65",
    "nc-8.txt": "8e363bdb24311a29a24f726e0e2fefabdf92ec2e4942d7fe3f3b34471e057f6c"
}
_COUNTS = dict(zip("K12345678", (17, 18, 14, 14, 19, 23, 18, 20, 25), strict=True))
_LINE = re.compile(r"([K1-8][. ](?:B|C&G|E|G|H)[. ]? ?\d+)(\.\d+)? (.+)")


def _verified(name, body):
    if sha256(body).hexdigest() != _FILES[name]:
        raise ValueError(f"{name}: North Carolina grade file changed")
    return body


def social_bundle(directory):
    """Join agency exports unchanged, with stable ZIP metadata on all platforms."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for filename in _FILES:
            entry = ZipInfo(filename)
            entry.create_system = 3
            archive.writestr(entry, _verified(filename, (directory / filename).read_bytes()))
    return buffer.getvalue()


def _objectives(text, grade):
    # Inquiry labels repeat across three distinct bands. Read only the grade table.
    lines = [" ".join(s.strip().lstrip("*").split()) for s in text.splitlines() if s.strip()]
    if (not lines or not lines[0].startswith("North Carolina Content Standards ")
            or lines[-1] != "March 11, 2026" or lines.count("Objectives") != 1):
        raise ValueError("Expected North Carolina 2026 grade objectives")
    for line in lines[lines.index("Objectives") + 1:-1]:
        # The kindergarten export joins the third civics objective directly to the second.
        for item in re.split(r"(?<=\.)(?=K\.C&G\.1\.3 )", line):
            match = _LINE.fullmatch(item)
            if not match or match[1][0] != grade:
                raise ValueError(f"Unexpected grade {grade} objective")
            if match[2]:
                yield (grade,), match[1] + match[2], match[3]


def north_carolina_social(body):
    with ZipFile(BytesIO(body)) as archive:
        if archive.namelist() != list(_FILES):
            raise ValueError("Expected nine North Carolina grade documents")
        for filename, grade in zip(_FILES, _COUNTS, strict=True):
            data = _verified(filename, archive.read(filename))
            rows = list(_objectives(data.decode("utf-8-sig"), grade))
            if len(rows) != _COUNTS[grade] or len({r[1] for r in rows}) != len(rows):
                raise ValueError(f"Check grade {grade} social studies objectives")
            yield from rows
