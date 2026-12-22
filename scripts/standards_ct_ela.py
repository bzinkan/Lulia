"""Read Connecticut's eleven original ELA At-A-Glance PDFs as a single edition."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


_FILES = {
    "ct-core-standards-for-ela-at-a-glance-kindergarten.pdf":
        "6f5549e7b8d65c3d5fa7e680605e2e1cb4106034eba097ea661048ea2d39022b",
    "ct-core-standards-for-ela-at-a-glance-grade-1.pdf":
        "68c22cd244f52308d14aa77adf1c14ffce37e65c7653a1fb20b0358b48a376c1",
    "ct-core-standards-for-ela-at-a-glance-grade-2.pdf":
        "d0caadda8ae9614a8f11645f7743366b93499dc9fec735af047b61aef1cd74c6",
    "ct-core-standards-for-ela-at-a-glance-grade-3.pdf":
        "0edc7c9c0438c6d7809f523dfb656f8c5a9ea790ae249149ff53e943efa629f9",
    "ct-core-standards-for-ela-at-a-glance-grade-4.pdf":
        "7d1ea058f5e0677015b425906cbc521f059e042d54f762807f5fc98e4c122614",
    "ct-core-standards-for-ela-at-a-glance-grade-5.pdf":
        "d5e94c574de4ea6774cc1cfdc5f1c3a5670e7e3e80c7dfc61bef4cea8ad5e84d",
    "ct-core-standards-for-ela-at-a-glance-grade-6.pdf":
        "ea0c359db812fe9d671b75cab2c31b15dc276ea40edcd0e085c7a0dbdb611b8c",
    "ct-core-standards-for-ela-at-a-glance-grade-7.pdf":
        "d242e68cbf74b902b9c0e56a4ba7d2a2de7b5e28ebc63bef66152ebf031573cf",
    "ct-core-standards-for-ela-at-a-glance-grade-8.pdf":
        "f80d1ef01669ff5caff5fb49472814b23120ab90c7a6f690c3dc48d1b55e36d5",
    "ct-core-standards-for-ela-at-a-glance-grades-9-10.pdf":
        "f9b343bfd7edf9df37e3c2bbfcb33d67d0a6e5606de95cc6ec72464003a0dab1",
    "ct-core-standards-for-ela-at-a-glance-grades-11-12.pdf":
        "d31fb1859d6d97bb598909a012f7ef682a06ede2998379008256148132a8d081",
}
_LABELS = ("K", "1", "2", "3", "4", "5", "6", "7", "8", "9-10", "11-12")
_PAGES = (3, 3, 3, 4, 4, 4, 3, 3, 3, 4, 4)
_COUNTS = (41, 41, 40, 42, 43, 43, 41, 41, 41, 41, 41)
# The grade 2 and 3 font leaves a replacement glyph for the ff ligature.
_FF = re.compile(r"(?:di(?=\ufffderen)|sca(?=\ufffdold)|e(?=\ufffd(?:icien|ect))|su(?=\ufffdi)|o(?=\ufffdering)|a(?=\ufffdix))\ufffd")


def _verified(name, data):
    if sha256(data).hexdigest() != _FILES[name]:
        raise ValueError(f"Connecticut ELA PDF changed: {name}")
    return data


def ct_ela_bundle(directory):
    """Preserve the agency's file names, PDF bytes and ordering."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name in _FILES:
            info = ZipInfo(name)
            info.create_system = 3
            archive.writestr(info, _verified(name, (directory / name).read_bytes()))
    return output.getvalue()


def _body_lines(pages):
    for page in pages:
        for block in page.get_text("dict", flags=0)["blocks"]:
            for line in block["lines"]:
                x, y = map(round, line["bbox"][:2])
                # Headers end above the first content row. Footers and
                # centered headings lie outside the left text column.
                if y <= 30 or x > 100 or line["spans"][0]["font"] in {"Aptos,Bold", "CIDFont+F2"}:
                    continue
                text = " ".join("".join(s["text"] for s in line["spans"]).split())
                if text.startswith("Beginning in grade 3, skills and understandings"):
                    return  # final asterisk explanation on grades 3 and 4
                if text:
                    yield x, text


def _rows(label, lines):
    entries = {}
    for x, text in lines:
        code = re.fullmatch(r"([K0-9-]+\.[A-Z]+\.\d+)(?:\s+(.*))?", text)
        if code:
            current = code[1]
            if x != 36 or not current.startswith(label + ".") or current in entries:
                raise ValueError(f"Check Connecticut ELA grade or code: {current}")
            entries[current] = [code[2] or ""]
        elif entries:
            entries[current].append(text)
        else:
            raise ValueError("Connecticut ELA continuation without a code")
    for key, parts in entries.items():
        statement = " ".join(" ".join(parts).split())
        if re.fullmatch(r"\((Not applicable to literature|Begins in grade [234])\)", statement):
            continue
        if label in {"2", "3"}:
            statement = _FF.sub(lambda m: m[0][:-1] + "ff", statement)
        if "\ufffd" in statement or len(statement) < 16:
            raise ValueError(f"Check Connecticut ELA wording: {key}")
        yield tuple(label.split("-")), key, statement


def connecticut_ela(body):
    import pymupdf

    with ZipFile(BytesIO(body)) as archive:
        if archive.namelist() != list(_FILES):
            raise ValueError("Expected all eleven Connecticut ELA PDFs in grade order")
        for name, label, pages, total in zip(_FILES, _LABELS, _PAGES, _COUNTS, strict=True):
            data = _verified(name, archive.read(name))
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                rows = list(_rows(label, _body_lines(doc)))
                if len(doc) != pages or len(rows) != total:
                    raise ValueError(f"Check Connecticut ELA pages or scope: {label}")
                yield from rows
