"""Kansas HGSS uses twenty cross-grade benchmarks. Appendices suggest local topics."""
from hashlib import sha256
import re


_DIGEST = "fa565d2781f2b130ae4b601e345ea9d85d7419e383fe6a742ffd7b8927e873b4"
_GRADES = (*"K12345678", "9", "10", "11", "12")


def _benchmarks(text):
    # Appendix examples repeat these numbers. Read only the five normative
    # sections, stopping before the classroom practice guidance on page 9.
    blocks = re.split(r"(?m)^STANDARD (\d+) ", text.partition("\nHistory, Government, and Social Studies\nBest Practices")[0])
    if blocks[1::2] != list("12345"):
        raise ValueError("Kansas HGSS: expected five numbered standards")
    rows = []
    for strand, block in zip(blocks[1::2], blocks[2::2], strict=True):
        if block.count("Benchmark:\n") != 1:
            raise ValueError(f"Kansas HGSS: missing benchmark section {strand}")
        parts = re.split(r"(?m)^(\d+\.\d+) ", block.split("Benchmark:\n")[1])
        if parts[0] or parts[1::2] != [f"{strand}.{n}" for n in range(1, 5)]:
            raise ValueError(f"Kansas HGSS: check benchmark numbering {strand}")
        for code, lines in zip(parts[1::2], parts[2::2], strict=True):
            statement = " ".join(lines.split())
            if not statement.startswith("The student will ") or not statement.endswith("."):
                raise ValueError(f"Kansas HGSS: incomplete statement {code}")
            rows.append((_GRADES, code, statement))
    return rows


def kansas_social(body):
    if sha256(body).hexdigest() != _DIGEST:
        raise ValueError("Kansas HGSS: unexpected publication")
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        if not all("The K-12 standards and benchmarks" in doc[n - 1].get_text() for n in (24, 59)):
            raise ValueError("Kansas HGSS: check scope across grades")
        pages = []
        for number in (7, 8, 9):
            lines = [line.strip() for line in doc[number - 1].get_text().splitlines() if line.strip()]
            start = next(i for i, line in enumerate(lines) if line.startswith("STANDARD "))
            pages.extend(lines[start:])
    return _benchmarks("\n".join(pages))
