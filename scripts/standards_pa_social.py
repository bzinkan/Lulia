"""Pennsylvania board benchmark tables, with the economics appendix effective July 2026."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, ZipInfo


_FILES = {
    "pa-civics-2003.pdf": "0a1d33c6970e5ec3ff89b58576fb8bc5c7fdfc7037743d04bb431e359851f5e6",
    "pa-economics-2026.pdf": "a421e969cf6ce1c009aeaebfdcd3445f27c9b96262168379ebb669dcc3fe15f8",
    "pa-geography-2003.pdf": "0a32d98e612813bd64e75ecd59c9b19ac392bb3aaf91dffad8d74308a214f50d",
    "pa-history-2003.pdf": "0148f21ddf77c473e7e8c6c4e02dacee8e97da5657d44388a7b6cb0a397da9ff",
}


def _verified(name, body):
    if sha256(body).hexdigest() != _FILES[name]:
        raise ValueError(f"{name}: Pennsylvania Board document changed")
    return body


def board_bundle(directory):
    """Fixed order, date and platform. Each PDF stays byte-for-byte original."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in _FILES:
            info = ZipInfo(name)
            info.create_system = 3
            archive.writestr(info, _verified(name, (directory / name).read_bytes()))
    return buffer.getvalue()


def _lines(page):
    import pymupdf

    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block["lines"]:
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            if text:
                x, y = (pymupdf.Rect(line["bbox"]) * page.rotation_matrix)[:2]
                yield round(x, 1), round(y, 1), text


# Each strand has a first page, last page and number of lettered entries.
# Last-page cutoffs omit cross-grade directions printed under the tables.
_LAYOUTS = {
    "5": (((6, 8, 13), (9, 10, 7), (11, 13, 11), (14, 14, 5)), {8: 468, 10: 228, 13: 174}),
    "7": (((5, 6, 2), (7, 8, 2), (9, 11, 5), (12, 13, 2)), {6: 480, 8: 170, 11: 435, 13: 205}),
    "8": (((7, 8, 4), (9, 11, 4), (12, 14, 4), (15, 16, 4)), {8: 296, 11: 457, 14: 475, 16: 458}),
}


def _benchmark(area, pages):
    sections, bottom = _LAYOUTS[area]
    for topic, (first, last, count) in enumerate(sections, 1):
        for grade, low, high in (("3", 0, 195), ("6", 195, 385), ("9", 385, 572), ("12", 572, 800)):
            prefix = f"{area}.{topic}.{grade}."
            if not any(low <= x < high and text.startswith(prefix) for x, y, text in pages[first - 1]):
                raise ValueError(f"Missing column {prefix}")
            groups = []
            for n in range(first, last + 1):
                for x, y, text in sorted(pages[n - 1], key=lambda v: (v[1], v[0])):
                    if not (low <= x < high and 38 <= y < bottom.get(n, 545)):
                        continue
                    if re.match("^[A-Z][.]", text) and x < low + 68:
                        if text[0] != chr(65 + len(groups)):
                            raise ValueError(f"Unexpected letter {prefix}{text[0]}")
                        groups.append([text[2:].strip()])
                    elif groups:
                        groups[-1].append(text)
            if len(groups) != count:
                raise ValueError(f"Missing entries {prefix} {len(groups)}")
            for i, parts in enumerate(groups):
                # Join line-wrapped compounds without changing internal spaces
                # in phrases such as "short- and long-term".
                joined = "\n".join(parts).replace("-\n", "-")
                text = " ".join(joined.split()).replace("¾", "•")
                yield (grade,), prefix + chr(65 + i), text


def _economics(pages):
    # Only attach economics to lists with the other three benchmark
    # subjects. Preserve the complete band label in every economics code.
    for grades, low, high, band in (
        (("3",), 289, 308, "3-5"), (("6",), 410, 430, "6-8"), (("9", "12"), 560, 581, "9-12"),
    ):
        for page in pages[2:]:
            cells = []
            for x, y, text in sorted(page, key=lambda v: (v[1], v[0])):
                # Continuations on pages 4–9 begin at y=97 or y=116.
                if not (low <= x <= high and 90 < y < 550) or text == "Intentionally blank":
                    continue
                if re.fullmatch(r"6\.[1-4]\." + band + r"\.[A-Z]", text):
                    cells.append((text, []))
                elif text.startswith("6.") or not cells:
                    raise ValueError(f"Unexpected economics entry in {band}")
                else:
                    cells[-1][1].append(text)
            for code, parts in cells:
                yield grades, code, " ".join(parts).replace("decision- making", "decision-making")


def pennsylvania_social(body):
    import pymupdf

    output = []
    with ZipFile(BytesIO(body)) as archive:
        if archive.namelist() != list(_FILES):
            raise ValueError("Expected the four Pennsylvania Board files")
        for area, name in zip("5678", _FILES, strict=True):
            data = _verified(name, archive.read(name))
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                pages = [list(_lines(page)) for page in pdf]
            output.extend(_economics(pages) if area == "6" else _benchmark(area, pages))
    counts = Counter(grade for grades, _, _ in output for grade in grades)
    if (counts != {"3": 88, "6": 100, "9": 102, "12": 102}
            or len({code for _, code, _ in output}) != 353
            or any(len(text) < 16 for _, _, text in output)):
        raise ValueError("Incomplete Pennsylvania social studies benchmark table")
    return output
