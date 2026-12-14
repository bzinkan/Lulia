"""Bounded PDF text preview for Reader. A short-lived child processes the bytes in RAM."""
from __future__ import annotations

import json
import re
import subprocess
import sys

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 10
MAX_PAGE_CHARS = 20_000
FAILURE = "I couldn’t read this PDF. Try an accessible file or paste a permitted passage."


class PdfProblem(ValueError):
    pass


def _pages(selection: str, total: int) -> list[int]:
    if not selection.strip():
        return list(range(1, min(total, MAX_PAGES) + 1))
    pages = []
    if len(selection) > 160:
        raise PdfProblem("Choose up to 10 page numbers or ranges.")
    for part in selection.split(","):
        match = re.fullmatch(r"([1-9][0-9]{0,5})(?:\s*-\s*([1-9][0-9]{0,5}))?", part.strip())
        if not match:
            raise PdfProblem("Enter page numbers or ranges, for example 2, 5-7.")
        first, last = int(match[1]), int(match[2] or match[1])
        if first > last or last > total:
            raise PdfProblem(f"Choose pages within this file’s {total} pages.")
        if len(pages) + last - first + 1 > MAX_PAGES:
            raise PdfProblem("Select up to 10 pages for this activity.")
        pages.extend(range(first, last + 1))
    if len(set(pages)) != len(pages):
        raise PdfProblem("Select each page only once.")
    return sorted(pages)


def extract(data: bytes, pages: str) -> dict:
    """Only ever called inside the parser process in production."""
    import fitz

    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-"):
        raise PdfProblem("Choose a PDF no larger than 20 MiB.")
    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or doc.is_encrypted or not doc.permissions & fitz.PDF_PERM_COPY:
                raise PdfProblem("This PDF restricts reading or copying. Choose an accessible file.")
            if not 1 <= doc.page_count <= 10000:
                raise PdfProblem("Choose a PDF between 1 and 10,000 pages.")
            blocks = []
            for number in _pages(pages, doc.page_count):
                text = doc[number - 1].get_text("text", sort=True).strip()
                blocks.append({"id": number, "text": text[:MAX_PAGE_CHARS], "unreadable": not text,
                               "truncated": len(text) > MAX_PAGE_CHARS})
            return {"page_count": doc.page_count, "blocks": blocks}
    except PdfProblem:
        raise
    except Exception:
        raise PdfProblem(FAILURE) from None


def preview(data: bytes, pages: str) -> dict:
    """Isolate MuPDF and bound its memory, wall clock and CPU. Nothing is retained after preview."""
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-") or len(pages) > 160 or "\0" in pages:
        raise PdfProblem("Choose a PDF up to 20 MiB and up to 10 pages.")
    try:
        child = subprocess.run([sys.executable, "-I", "-B", __file__, pages], input=data, timeout=12,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
        result = json.loads(child.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise PdfProblem(FAILURE) from None
    if "error" in result:
        raise PdfProblem(result["error"])
    return result


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
    try:
        print(json.dumps(extract(sys.stdin.buffer.read(MAX_BYTES + 1), sys.argv[1])))
    except PdfProblem as exc:
        print(json.dumps({"error": str(exc)}))
