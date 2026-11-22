"""Scan codes on printed sheets (Lulia Scan stage 1, docs/LULIA_SCAN_PLAN.md).

A coded copy is the ordinary student PDF with a strip stamped on every page:

  * a QR code (top right) whose text is ``LL1.<code>.<page>.<pages>``. The code is
    an opaque token looked up in ``sheet_codes``; it never holds a name.
  * three corner marks (top left, bottom left, bottom right) that let a scan be
    straightened without a model.
  * a personal copy prints the student's label in the strip; a master copy (one
    original for the copier) prints a two-row class-number bubble grid instead.

Nothing here touches a template: each rendered page is placed at ``SCALE`` under
the strip with PyMuPDF, so every sheet-family document can carry a code and a
page of a long sheet gets its own. An exit ticket is coded one ticket to a page. The geometry constants are shared with
``scan_ingest``, which reads the same positions back from a scan.

Everything is in PDF points (72 to the inch) on a Letter page.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import secrets
from typing import Any

log = logging.getLogger(__name__)

PAGE_W, PAGE_H = 612.0, 792.0
SCALE = 0.93
STRIP = PAGE_H * (1 - SCALE)             # 55.4 pt (0.77 in) freed above the page
CONTENT_X0 = (PAGE_W - PAGE_W * SCALE) / 2
EDGE = 18.0                               # 0.25 in: clear of a printer's unprintable edge
MARK = 10.08                              # 0.14 in corner mark
QR_SIZE = 48.96                           # 0.68 in, version 1-M: 4 px a module at 150 dpi
QR_BORDER = 2                             # quiet-zone modules inside QR_SIZE
QR_MODULES = 21                           # version 1
QR_RECT = (PAGE_W - EDGE - QR_SIZE, 6.0, PAGE_W - EDGE, 6.0 + QR_SIZE)
# centres of the three corner marks
MARK_CENTRES = (
    (EDGE + MARK / 2, EDGE + MARK / 2),                        # top left
    (EDGE + MARK / 2, PAGE_H - EDGE - MARK / 2),               # bottom left
    (PAGE_W - EDGE - MARK / 2, PAGE_H - EDGE - MARK / 2),      # bottom right
)
# class-number bubbles: row 0 = tens, row 1 = ones; digit d at BUBBLE_X0 + d * BUBBLE_STEP
BUBBLE_R = 7.2                            # 0.2 in across
BUBBLE_STEP = 17.0
BUBBLE_X0 = 124.0
BUBBLE_ROWS_Y = (25.0, 43.0)

PREFIX = "LL1"
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"      # no 0/O, 1/I
_PAYLOAD_RE = re.compile(r"^LL1\.([A-Z2-9]{10})\.(\d{1,2})\.(\d{1,2})$")

# Templates a code cannot go on: a deck is not handed in.
UNCODED_TEMPLATES = ("slide_deck",)

# An exit ticket prints two copies to a page when they fit. One code would then
# cover two students, so a coded ticket prints one copy to a page (`one_ticket`).
_TICKET_OPEN = '<div class="half-page ticket">'
_TICKET_CUT = '<div class="cut-line sheet-cut"></div>'


class CodesUnavailable(RuntimeError):
    """This assignment cannot be printed with scan codes."""


# ---------------------------------------------------------------------------
# Codes
# ---------------------------------------------------------------------------
def new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(10))


def payload(code: str, page: int, pages: int) -> str:
    return f"{PREFIX}.{code}.{page}.{pages}"


def parse_payload(text: str | None) -> tuple[str, int, int] | None:
    """``(code, page, pages)`` for a Lulia scan code, else None."""
    m = _PAYLOAD_RE.match((text or "").strip())
    if not m:
        return None
    page, pages = int(m.group(2)), int(m.group(3))
    if page < 1 or pages < 1 or page > pages:
        return None
    return m.group(1), page, pages


def issue_code(conn, *, teacher_id: str, assignment_id: str, version: int,
               class_id: str | None = None, student_id: str | None = None) -> str:
    """The code for (assignment, version, student); the same one every time.
    ``student_id`` None is a copy anyone may fill in: the master (no class), or
    a class's spare copies (``class_id`` given, so the bubbles are matched to
    that class's list wherever the stack is scanned)."""
    cur = conn.cursor()
    if student_id:
        cur.execute(
            "SELECT code FROM sheet_codes WHERE assignment_id = %s::uuid AND version = %s "
            "AND student_id = %s::uuid ORDER BY created_at LIMIT 1",
            (str(assignment_id), int(version or 1), student_id),
        )
    else:
        cur.execute(
            "SELECT code FROM sheet_codes WHERE assignment_id = %s::uuid AND version = %s "
            "AND student_id IS NULL AND class_id IS NOT DISTINCT FROM %s::uuid ORDER BY created_at LIMIT 1",
            (str(assignment_id), int(version or 1), class_id),
        )
    row = cur.fetchone()
    if row:
        cur.close()
        return row[0]
    for _ in range(8):
        code = new_code()
        cur.execute(
            "INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, class_id, student_id) "
            "VALUES (%s, %s::uuid, %s::uuid, %s, %s::uuid, %s::uuid) ON CONFLICT (code) DO NOTHING",
            (code, str(teacher_id), str(assignment_id), int(version or 1), class_id, student_id),
        )
        if cur.rowcount:
            conn.commit()
            cur.close()
            return code
    cur.close()
    raise RuntimeError("could not issue a scan code")


def lookup_codes(conn, codes: list[str]) -> dict[str, dict]:
    """``{code: {teacher_id, assignment_id, version, class_id, student_id, pages, meta}}``."""
    if not codes:
        return {}
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT code, teacher_id::text, assignment_id::text, version, class_id::text, "
        "student_id::text, pages, meta FROM sheet_codes WHERE code = ANY(%s)",
        (list(set(codes)),),
    )
    out = {r["code"]: dict(r) for r in cur.fetchall()}
    cur.close()
    return out


# ---------------------------------------------------------------------------
# Stamping
# ---------------------------------------------------------------------------
def _qr_png(text: str) -> bytes:
    import segno
    buf = io.BytesIO()
    segno.make(text, error="m", micro=False, version=1).save(buf, kind="png", scale=12, border=QR_BORDER)
    return buf.getvalue()


def _latin(text: str) -> str:
    """The built-in PDF fonts are Latin-1; anything else prints as '?'."""
    return (text or "").encode("latin-1", "replace").decode("latin-1")


def find_name_rect(src_page) -> list[float] | None:
    """Where the handwritten Name line sits on a source page, in STAMPED-page points.

    Measured from the rendered PDF, so it follows whatever look the sheet wears.
    ``scan_ingest`` blanks this box before a scan goes to a model.
    """
    import fitz
    top = src_page.rect.height * 0.4
    names = [r for r in src_page.search_for("Name") if r.y1 < top]
    if not names:
        return None
    hit = min(names, key=lambda r: (r.y0, r.x0))
    right = min(hit.x0 + 300.0, src_page.rect.width - 20.0)
    for d in src_page.search_for("Date"):
        if abs(d.y0 - hit.y0) < 6 and d.x0 > hit.x1:
            right = min(right, d.x0 - 4.0)
    bottom = hit.y1 + 9
    # A look may draw the write-on rule under the label instead of beside it; the
    # name is then written between the two, so the box reaches past that rule.
    for drawing in src_page.get_drawings():
        r = drawing["rect"]
        if r.height < 3 and r.width > 40 and hit.y1 - 2 < r.y0 < hit.y1 + 32 and r.x1 > hit.x0 and r.x0 < right:
            bottom = max(bottom, r.y1 + 8)
    box = fitz.Rect(hit.x0 - 3, hit.y0 - 12, right, bottom)
    return [round(CONTENT_X0 + box.x0 * SCALE, 1), round(STRIP + box.y0 * SCALE, 1),
            round(CONTENT_X0 + box.x1 * SCALE, 1), round(STRIP + box.y1 * SCALE, 1)]


def _stamp_page(page, *, code: str, page_no: int, pages: int, title: str,
                label: str | None, bubbles: bool, spare: bool = False) -> None:
    import fitz
    for cx, cy in MARK_CENTRES:
        page.draw_rect(fitz.Rect(cx - MARK / 2, cy - MARK / 2, cx + MARK / 2, cy + MARK / 2),
                       color=None, fill=(0, 0, 0))
    page.insert_image(fitz.Rect(*QR_RECT), stream=_qr_png(payload(code, page_no, pages)))
    head = f"Lulia Scan  \xb7  {_latin(title)[:60]}  \xb7  page {page_no} of {pages}"
    if spare:
        head += "  \xb7  spare copy"
    page.insert_text((36, 13), head, fontname="helv", fontsize=6.5, color=(0.35, 0.35, 0.35))
    if label:
        page.insert_text((36, 38), _latin(label)[:48], fontname="hebo", fontsize=12)
    elif bubbles:
        page.insert_text((36, 29), "My class", fontname="hebo", fontsize=8.5)
        page.insert_text((36, 40), "number", fontname="hebo", fontsize=8.5)
        for row, cy in enumerate(BUBBLE_ROWS_Y):
            page.insert_text((BUBBLE_X0 - 34, cy + 2.4), "tens" if row == 0 else "ones",
                             fontname="helv", fontsize=6.5, color=(0.35, 0.35, 0.35))
            for d in range(10):
                cx = BUBBLE_X0 + d * BUBBLE_STEP
                page.draw_circle((cx, cy), BUBBLE_R, color=(0, 0, 0), width=0.7)
                page.insert_text((cx - 2.0, cy + 2.4), str(d), fontname="helv", fontsize=6.5,
                                 color=(0.62, 0.62, 0.62))


def stamp_pdf(src_pdf: bytes, copies: list[dict], title: str, *, duplex: bool = False) -> tuple[bytes, dict]:
    """Stamp one copy of ``src_pdf`` per entry of ``copies`` and join them.

    A copy is ``{"code": str, "label": str | None}``; no label means a master copy
    with the bubble grid on its first page (``"spare": True`` says so in the strip). ``duplex`` pads a copy with an odd
    number of pages so the next student never starts on the back of this one.
    Returns ``(pdf_bytes, {"pages": n, "name_rect": [...] | None})``.
    """
    import fitz
    src = fitz.open(stream=src_pdf, filetype="pdf")
    n = len(src)
    if n == 0:
        raise CodesUnavailable("This assignment has no pages to print.")
    if n > 99:
        raise CodesUnavailable("This assignment is too long for scan codes.")
    name_rect = find_name_rect(src[0])
    out = fitz.open()
    for copy in copies:
        for i in range(n):
            page = out.new_page(width=PAGE_W, height=PAGE_H)
            page.show_pdf_page(fitz.Rect(CONTENT_X0, STRIP, CONTENT_X0 + PAGE_W * SCALE, PAGE_H), src, i)
            _stamp_page(page, code=copy["code"], page_no=i + 1, pages=n, title=title,
                        label=copy.get("label"), bubbles=(i == 0 and not copy.get("label")),
                        spare=bool(copy.get("spare")))
        if duplex and n % 2:
            out.new_page(width=PAGE_W, height=PAGE_H)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    src.close()
    return data, {"pages": n, "name_rect": name_rect}


# ---------------------------------------------------------------------------
# The coded PDF of a stored assignment
# ---------------------------------------------------------------------------
def one_ticket(html: str) -> str:
    """The student page of an exit ticket with a single ticket on it.

    `render_exit_ticket` prints the same ticket twice with a cut line between
    when two fit; the second one is taken out here, so the stored page and the
    templates stay as they are. A page that already holds one ticket comes back
    unchanged. A page with two tickets in a shape this cannot take apart safely
    is refused rather than coded for two students at once.
    """
    if html.count(_TICKET_OPEN) < 2:
        return html
    parts = html.split(_TICKET_CUT)
    start = parts[0].find(_TICKET_OPEN)
    ticket = parts[0][start:] if start >= 0 else ""
    if len(parts) != 2 or html.count(_TICKET_OPEN) != 2 or not ticket or not parts[1].startswith(ticket):
        raise CodesUnavailable("Scan codes are not available for this exit ticket: it prints two to a page.")
    return parts[0] + parts[1][len(ticket):]


def student_label(student: dict) -> str:
    name = (student.get("display_name") or "").strip()
    number = student.get("class_number")
    return f"{name}  (#{number})" if name else f"Student {number}"


def roster(conn, class_id: str) -> list[dict]:
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT student_id::text, class_number, display_name FROM students "
        "WHERE class_id = %s::uuid AND active ORDER BY class_number",
        (str(class_id),),
    )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return rows


def ensure_coded_pdf(conn, assignment_id: str, row: dict, *, teacher_id: str,
                     class_id: str | None = None, duplex: bool = False, spares: int = 0,
                     download_name: str | None = None, force: bool = False) -> dict[str, Any]:
    """Render (or reuse) the coded PDF of ``row``.

    Without ``class_id``: the master copy (one code, bubble grid). With it: one
    personal copy per student of that class, then ``spares`` extra copies with
    the bubble grid for a student who lost theirs (a named copy must never go to
    another student: its code is that student). SYNC: call via asyncio.to_thread.
    Returns ``{key, url, cached, variant, version, pages, copies}``.
    """
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, bucket_name, html_for, html_to_pdf_bytes

    template = row.get("output_template_id") or ""
    if template in UNCODED_TEMPLATES:
        raise CodesUnavailable("Scan codes are not available for this kind of sheet yet.")
    html = html_for(row, "student")
    if not html.strip():
        raise PdfUnavailable("This assignment has no rendered copy yet.")
    if template == "exit_ticket":
        html = one_ticket(html)
    version = int(row.get("version") or 1)
    students = roster(conn, class_id) if class_id else []
    if class_id and not students:
        raise CodesUnavailable("This class has no students yet. Add the class list first.")

    if students:
        sig = hashlib.sha1(repr([(s["student_id"], s["class_number"], s.get("display_name")) for s in students]
                                + [bool(duplex), int(spares)]).encode()).hexdigest()[:10]
        variant, name = "class_set", f"class_set_{sig}.pdf"
    else:
        variant, name = "coded", "coded.pdf"
    key = f"assignments/{assignment_id}/v{version}/{name}"
    bucket = bucket_name()

    if students:
        copies = [{"code": issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version,
                                      class_id=class_id, student_id=s["student_id"]),
                   "label": student_label(s)} for s in students]
        if spares:
            spare_code = issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version,
                                    class_id=class_id)
            copies += [{"code": spare_code, "label": None, "spare": True}] * int(spares)
    else:
        copies = [{"code": issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version),
                   "label": None}]

    cached = (not force) and storage.exists(bucket, key)
    pages = None
    if not cached:
        pdf, meta = stamp_pdf(html_to_pdf_bytes(html), copies, row.get("title") or "", duplex=duplex)
        storage.put_bytes(bucket, key, pdf, content_type="application/pdf")
        pages = meta["pages"]
        from psycopg2.extras import Json
        cur = conn.cursor()
        cur.execute("UPDATE sheet_codes SET pages = %s, meta = meta || %s WHERE code = ANY(%s)",
                    (pages, Json({"name_rect": meta["name_rect"]}), [c["code"] for c in copies]))
        conn.commit()
        cur.close()
        log.info(f"[sheet_codes] stamped {key}: {len(copies)} copies x {pages} pages")
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "url": url, "cached": cached, "variant": variant, "version": version,
            "pages": pages, "copies": len(copies), "spares": int(spares) if students else 0}
