"""Scan codes on printed sheets (Lulia Scan stage 1, docs/LULIA_SCAN_PLAN.md).

A coded copy is the ordinary student PDF with a strip stamped on every page:

  * a QR code (top right) whose text is ``LL2.<code>.<page>.<pages>``. The code is
    an opaque token looked up in ``sheet_codes``; it never holds a name. The prefix says
    where on the page the code was printed: ``LL1`` is every sheet printed before Phase 133,
    whose code began 0.14 in from the paper's top, inside the 1/6 in most printers leave blank.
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
import os
import re
import secrets
from contextlib import closing
from typing import Any

from src.lms_agents.tools.db import get_connection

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
QR_QUIET = QR_SIZE * QR_BORDER / (QR_MODULES + 2 * QR_BORDER)      # the white around the symbol, in points


def _qr_at(top: float) -> tuple[float, float, float, float]:
    return (PAGE_W - EDGE - QR_SIZE, top, PAGE_W - EDGE, top + QR_SIZE)


# Where each prefix's code is on the page. The symbol itself now starts at EDGE, like the corner marks.
# A prefix is for ever: papers with it are in classrooms.
QR_RECTS = {"LL1": _qr_at(6.0), "LL2": _qr_at(EDGE - QR_QUIET)}
PREFIX = "LL2"
QR_RECT = QR_RECTS[PREFIX]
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

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"      # no 0/O, 1/I
_PAYLOAD_RE = re.compile(r"^(LL[12])\.([A-Z2-9]{10})\.(\d{1,2})\.(\d{1,2})$")
LAYOUT = PREFIX[2:]                       # in the name of every stored coded PDF, so none of an older layout is printed again

# Templates a code cannot go on: a deck is not handed in, and a teacher guide is the teacher's.
UNCODED_TEMPLATES = ("slide_deck", "teacher_guide", "key_terms")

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
    page, pages = int(m.group(3)), int(m.group(4))
    if page < 1 or pages < 1 or page > pages:
        return None
    return m.group(2), page, pages


def qr_rect_of(text: str | None) -> tuple[float, float, float, float]:
    """Where on the page the code with this text was printed."""
    m = _PAYLOAD_RE.match((text or "").strip())
    return QR_RECTS[m.group(1) if m else PREFIX]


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


def upright(src_pdf: bytes) -> bytes:
    """The same pages with no turn left in them (Phase 128). A scanner often stores a page
    sideways with a /Rotate mark that turns it when shown. ``show_pdf_page`` and a text search
    ignore that mark, so a turned page would print sideways and cut off, with its name box in
    the wrong place. A PDF with no turned page comes back as it is."""
    import fitz
    src = fitz.open(stream=src_pdf, filetype="pdf")
    try:
        if not any(page.rotation for page in src):
            return src_pdf
        out = fitz.open()
        for i in range(len(src)):
            page = src[i]
            turn = page.rotation
            if not turn:
                out.insert_pdf(src, from_page=i, to_page=i)
                continue
            width, height = page.rect.width, page.rect.height       # as it is shown
            page.set_rotation(0)
            new = out.new_page(width=width, height=height)
            new.show_pdf_page(new.rect, src, i, rotate=-turn % 360)
        data = out.tobytes(garbage=3, deflate=True)
        out.close()
        return data
    finally:
        src.close()


def placement(src_page) -> tuple[float, float, float]:
    """``(x, y, scale)`` of a source page on the stamped page: fitted inside the space under
    the strip and centred, as ``show_pdf_page`` places it. A Letter page sits at ``SCALE``
    from ``(CONTENT_X0, STRIP)``; a page of another size (A4, a photo) is fitted the same way."""
    width, height = src_page.rect.width, src_page.rect.height
    box_w, box_h = PAGE_W * SCALE, PAGE_H - STRIP
    scale = min(box_w / width, box_h / height)
    return CONTENT_X0 + (box_w - width * scale) / 2, STRIP + (box_h - height * scale) / 2, scale


def to_stamped(src_page, rect) -> list[float]:
    """A box on a source page, in stamped-page points."""
    x, y, scale = placement(src_page)
    ox, oy = src_page.rect.x0, src_page.rect.y0
    return [round(x + (rect.x0 - ox) * scale, 1), round(y + (rect.y0 - oy) * scale, 1),
            round(x + (rect.x1 - ox) * scale, 1), round(y + (rect.y1 - oy) * scale, 1)]


def find_name_rect(src_page) -> list[float] | None:
    """Where the handwritten Name line sits on a source page, in STAMPED-page points.

    Measured from the rendered PDF, so it follows whatever look the sheet wears.
    ``scan_ingest`` blanks this box before a scan goes to a model.
    """
    box = name_line_on(src_page)
    return to_stamped(src_page, box) if box is not None else None


def name_line_on(src_page):
    """The Name line's box on a source page, in that page's own points, from its text; or None."""
    import fitz
    top = src_page.rect.height * 0.4
    names = [r for r in src_page.search_for("Name") if r.y1 < top]
    if not names:
        return None
    hit = min(names, key=lambda r: (r.y0, r.x0))
    dates = [d.x0 for d in src_page.search_for("Date") if abs(d.y0 - hit.y0) < 6 and d.x0 > hit.x1]
    return _written_box(src_page, hit, dates, src_page.get_drawings())


def _written_box(src_page, hit, stops: list[float], drawings: list[dict]):
    """The box a name is written in beside (or under) its label, up to the next label on the line."""
    import fitz
    right = min([hit.x0 + 300.0, src_page.rect.width - 20.0, *(x - 4.0 for x in stops)])
    bottom = hit.y1 + 9
    # A look may draw the write-on rule under the label instead of beside it; the
    # name is then written between the two, so the box reaches past that rule.
    for drawing in drawings:
        r = drawing["rect"]
        if r.height < 3 and r.width > 40 and hit.y1 - 2 < r.y0 < hit.y1 + 32 and r.x1 > hit.x0 and r.x0 < right:
            bottom = max(bottom, r.y1 + 8)
    return fitz.Rect(hit.x0 - 3, hit.y0 - 12, right, bottom)


# What stands beside a Name label on its line. Anything else after "Name" is a sentence.
_BESIDE_NAME = {"date", "period", "class", "hour", "block", "teacher", "score", "grade", "section", "room",
                "homeroom", "group", "number", "no", "#", ""}


def name_lines_on(src_page, *, labels: bool = False) -> list:
    """Every Name line on a page, from its text, in the page's own points (Phase 128).

    A sheet Lulia made prints "Name ... Date" wherever a page has one (a packet's nights, the
    recording sheet of task cards), and only that pair counts: "Name ____" under a picture is an
    answer. ``labels`` is for a teacher's own sheet, whose boxes the teacher sees: there any label
    counts ("Name:", "Partner's name ____"), and a sentence that starts "Name the ..." does not."""
    import fitz

    def plain(text: str) -> str:
        return text.strip(" :_.\u2026-()").replace("\u2019", "'").lower()

    words = [(fitz.Rect(w[:4]), w[4]) for w in src_page.get_text("words")]
    hits = [(r, t) for r, t in words if plain(t) in ("name", "names", "name(s", "name/s")]
    if not hits:
        return []
    drawings = src_page.get_drawings()
    out = []
    for hit, text in hits:
        middle = (hit.y0 + hit.y1) / 2
        beside = sorted(((r, t) for r, t in words if r.x0 > hit.x0 and r.x0 >= hit.x1 - 1
                         and abs((r.y0 + r.y1) / 2 - middle) < 6), key=lambda x: x[0].x0)
        stops = [r.x0 for r, t in beside if plain(t) in _BESIDE_NAME - {""}]
        if not labels:
            wanted = any(plain(t) == "date" for _, t in beside)
        elif ":" in text or "_" in text:
            wanted = True
        elif beside:
            wanted = plain(beside[0][1]) in _BESIDE_NAME
        else:                                   # nothing after it: a label when a line to write on is there
            wanted = any(d["rect"].height < 3 and d["rect"].width > 40 and d["rect"].x1 > hit.x1
                         and hit.y0 < d["rect"].y0 < hit.y1 + 32 for d in drawings)
        if wanted:
            out.append(_written_box(src_page, hit, stops, drawings))
    return out


def find_name_rects(src) -> dict[str, list[list[float]]]:
    """Every Name line of a sheet Lulia made, by page number, in STAMPED-page points."""
    out: dict[str, list[list[float]]] = {}
    for i in range(len(src)):
        page = src[i]
        rects = [find_name_rect(page)] if i == 0 else []
        rects += [to_stamped(page, box) for box in name_lines_on(page)]
        kept: list[list[float]] = []
        for r in rects:
            if r is not None and not any(_overlap(r, k) for k in kept):
                kept.append(r)
        if kept:
            out[str(i + 1)] = kept
    return out


BAND = 36.0                               # the most of the page under the strip that is taken as its blank top


def find_tops(src) -> dict[str, float]:
    """How far down the blank top of each page goes, in STAMPED-page points (Phase 133).

    A child also writes a name above the first line of a page, half under the strip. Nothing is
    printed there, so ``scan_ingest`` covers all of it. Measured on the page as it prints, a little
    short of its first mark, and never more than ``BAND`` under the strip: lower down, a blank
    place is where work is done."""
    import numpy as np
    out: dict[str, float] = {}
    for i in range(len(src)):
        page = src[i]
        pix = page.get_pixmap(dpi=72)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, : pix.width * pix.n]
        rows = np.nonzero((arr.min(axis=1) < 235))[0]
        if not len(rows):
            continue
        _, y, scale = placement(page)
        top = min(y + float(rows[0]) * page.rect.height / pix.height * scale - 6.0, STRIP + BAND)
        if top > STRIP + 2:
            out[str(i + 1)] = round(top, 1)
    return out


def _overlap(a, b) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def stamped_boxes(src, boxes: list[dict]) -> dict[str, list[list[float]]]:
    """Boxes given as fractions of their pages (``{"page", "box"}``), in STAMPED-page points."""
    import fitz
    out: dict[str, list[list[float]]] = {}
    for item in boxes:
        number, box = int(item["page"]), item["box"]
        if 1 <= number <= len(src):
            page = src[number - 1]
            r = page.rect
            out.setdefault(str(number), []).append(to_stamped(page, fitz.Rect(
                r.x0 + box[0] * r.width, r.y0 + box[1] * r.height, r.x0 + box[2] * r.width, r.y0 + box[3] * r.height)))
    return out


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
    page.insert_text((36, 55), head, fontname="helv", fontsize=5.8, color=(0.35, 0.35, 0.35))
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


def stamp_pdf(src_pdf: bytes, copies: list[dict], title: str, *, duplex: bool = False,
              name_box=None) -> tuple[bytes, dict]:
    """Stamp one copy of ``src_pdf`` per entry of ``copies`` and join them.

    A copy is ``{"code": str, "label": str | None}``; no label means a master copy
    with the bubble grid on its first page (``"spare": True`` says so in the strip). ``duplex`` pads a copy with an odd
    number of pages so the next student never starts on the back of this one.
    ``name_box`` is the teacher's own word on where names are written (an own sheet, Phase 103):
    a list of ``{"page": n, "box": [left, top, right, bottom]}`` as fractions of each page, one
    such box for page 1, or ``"none"`` for a sheet with no place for a name. Without it the Name
    lines are found in the text of every page. Returns ``(pdf_bytes, {"pages": n, "name_rects":
    {"1": [[...]], ...}, "name_rect": page 1's first one or None, "tops": {"1": y, ...}})``.
    """
    import fitz
    src = fitz.open(stream=upright(src_pdf), filetype="pdf")
    n = len(src)
    if n == 0:
        raise CodesUnavailable("This assignment has no pages to print.")
    if n > 99:
        raise CodesUnavailable("This assignment is too long for scan codes.")
    if name_box is None:
        name_rects = find_name_rects(src)
    elif name_box == "none":
        name_rects = {}
    else:
        one = bool(name_box) and not isinstance(name_box[0], dict)
        name_rects = stamped_boxes(src, [{"page": 1, "box": name_box}] if one else name_box)
    name_rect = (name_rects.get("1") or [None])[0]
    tops = find_tops(src)
    if name_rect is None and name_box is None and not src[0].get_text().strip():
        # A page that is only a picture may have a Name line nobody can locate, and
        # a scan of it would reach the reader with the child's name on it.
        src.close()
        raise CodesUnavailable("This sheet is a picture, so Lulia cannot find its Name line to keep it private.")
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
    return data, {"pages": n, "name_rect": name_rect, "name_rects": name_rects, "tops": tops}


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
        raise CodesUnavailable("Scan codes are not available for this sheet: it prints two to a page.")
    return parts[0] + parts[1][len(ticket):]


def student_label(student: dict) -> str:
    name = (student.get("display_name") or "").strip()
    number = student.get("class_number")
    if number is not None and number < 0:       # a former student whose number went to someone new
        return name or "Former student"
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


def print_block(row: dict) -> str | None:
    """Why this sheet prints without a scan code, or None when it can carry one."""
    from src.lms_agents.tools.answer_rules import grading_key, key_is_usable

    if (row.get("output_template_id") or "") in UNCODED_TEMPLATES:
        if row["output_template_id"] == "teacher_guide":
            return "A teacher guide is for you, so it prints without a scan code."
        if row["output_template_id"] == "key_terms":
            return "Key terms are for students to keep, not to hand in, so they print without a scan code."
        return "Slides are not handed in, so they print without a scan code."
    if (row.get("output_template_id") or "") == "own_sheet":
        from src.lms_agents.tools import own_sheets
        reason = own_sheets.print_block(row)
        if reason:
            return reason
    if not key_is_usable(grading_key(row)):
        return "This sheet has no answer key Lulia can grade from, so it prints without a scan code."
    return None


def printed_from_stored_page(conn, assignment_id: str, version: int) -> bool:
    """Whether copies of this version were printed with scan codes from its stored page
    rather than from the page drawn again with full-size grids (Phase 183). Rows stamped
    before Phase 183 say nothing, so they are the stored page."""
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM sheet_codes WHERE assignment_id = %s::uuid AND version = %s "
                    "AND pages IS NOT NULL AND COALESCE(meta->>'page', 'stored') <> 'drawn' LIMIT 1",
                    (str(assignment_id), int(version or 1)))
        return cur.fetchone() is not None
    finally:
        cur.close()


def redraws_grids(conn, assignment_id: str, row: dict) -> bool:
    """Whether this sheet is shown and printed drawn again with full-size grids (Phase 183,
    `assignment_pdf.grids_redrawn`). Not when copies of this version were already printed
    with codes from its stored page: a reprint for a student who lost theirs, and the
    page the teacher sees, stay the page the class has, so its codes, pages and covered
    names still match. Any change to the sheet makes a new version, drawn afresh."""
    from src.lms_agents.tools.assignment_pdf import grids_redrawn
    return grids_redrawn(row) and not printed_from_stored_page(conn, assignment_id, row.get("version") or 1)


def _source_pdf(row: dict, template: str, *, redraw_grids: bool = True) -> bytes:
    """The student page as a PDF. A shelf copy keeps its page as a stored file, and a
    teacher's own sheet its uploaded pages in the private uploads bucket. ``redraw_grids``
    as in `assignment_pdf.html_for`."""
    from src.lms_agents.tools import own_sheets, storage
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, html_for, html_to_pdf_bytes

    own = own_sheets.own_meta(row)
    if own.get("pdf_key"):
        data = own_sheets.read_pdf(own["pdf_key"])
        if data:
            return data
        raise PdfUnavailable("This sheet's pages could not be read. Upload it again.")
    html = html_for(row, "student", redraw_grids=redraw_grids)
    if html.strip():
        return html_to_pdf_bytes(one_ticket(html) if template in ("exit_ticket", "warm_up") else html)
    paths = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
    if paths.get("pdf_url"):
        data = storage.read_public_bytes(paths["pdf_url"])
        if data:
            return data
    if paths.get("asset_url"):
        data = storage.read_public_bytes(paths["asset_url"])
        if data:
            return html_to_pdf_bytes(data.decode("utf-8", "replace"))
    raise PdfUnavailable("This assignment has no rendered copy yet.")


def _has_student_page(row: dict) -> bool:
    from src.lms_agents.tools.assignment_pdf import html_for

    from src.lms_agents.tools.own_sheets import own_meta

    paths = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
    return bool(html_for(row, "student", redraw_grids=False).strip() or paths.get("pdf_url") or paths.get("asset_url")
                or own_meta(row).get("pdf_key"))


def names_of_stored_sheet(conn, assignment_id: str) -> dict[str, list[list[float]]] | None:
    """Where names are written on a sheet Lulia made whose copies were printed before every page
    was looked at (Phase 128), found on its page again and kept on its codes. None: nobody can say."""
    from psycopg2.extras import Json, RealDictCursor
    import fitz

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT title, version, file_paths, output_template_id, content_json, work_order "
                    "FROM assignments WHERE assignment_id = %s::uuid", (str(assignment_id),))
        row = cur.fetchone()
        if not row:
            return None
        # The copies were printed before their names were measured, so from the stored page (Phase 183).
        src = fitz.open(stream=upright(_source_pdf(dict(row), row.get("output_template_id") or "", redraw_grids=False)),
                        filetype="pdf")
        rects = find_name_rects(src)
        src.close()
        cur.execute("UPDATE sheet_codes SET meta = COALESCE(meta, '{}'::jsonb) || %s "
                    "WHERE assignment_id = %s::uuid AND meta->'name_rects' IS NULL",
                    (Json({"name_rects": rects}), str(assignment_id)))
        conn.commit()
        return rects
    except Exception as exc:  # noqa: BLE001 - the copy is held, never read on a guess
        conn.rollback()
        log.warning(f"[sheet_codes] names of {assignment_id} could not be found: {exc}")
        return None
    finally:
        cur.close()


def tops_of_stored_sheet(conn, assignment_id: str) -> dict[str, float]:
    """The blank tops of a sheet whose copies were printed before they were measured (Phase 133),
    kept on its codes. {} when the sheet cannot be drawn: its Name lines are covered all the same."""
    from psycopg2.extras import Json, RealDictCursor
    import fitz

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT title, version, file_paths, output_template_id, content_json, work_order "
                    "FROM assignments WHERE assignment_id = %s::uuid", (str(assignment_id),))
        row = cur.fetchone()
        if not row:
            return {}
        src = fitz.open(stream=upright(_source_pdf(dict(row), row.get("output_template_id") or "", redraw_grids=False)),
                        filetype="pdf")
        tops = find_tops(src)
        src.close()
        cur.execute("UPDATE sheet_codes SET meta = COALESCE(meta, '{}'::jsonb) || %s "
                    "WHERE assignment_id = %s::uuid AND meta->'tops' IS NULL", (Json({"tops": tops}), str(assignment_id)))
        conn.commit()
        return tops
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        log.warning(f"[sheet_codes] the blank tops of {assignment_id} could not be found: {exc}")
        return {}
    finally:
        cur.close()


def ensure_coded_pdf(assignment_id: str, row: dict, *, teacher_id: str,
                     class_id: str | None = None, kind: str | None = None, duplex: bool = False,
                     spares: int = 0, download_name: str | None = None, force: bool = False,
                     student_ids: list[str] | None = None) -> dict[str, Any]:
    """Render (or reuse) the coded PDF of ``row``.

    ``kind="class_set"`` (the default with a class): one personal copy per student,
    then ``spares`` extra copies with the bubble grid for a student who lost theirs
    (a named copy must never go to another student: its code is that student).
    ``kind="students"``: the personal copies of only ``student_ids`` (a reprint for a
    student who was away or lost theirs, Phase 151), each with that student's own code,
    the one a class set gives them, so a scan of it is that student's paper.
    ``kind="master"``: one copy with the bubble grid to photocopy. With a class its
    code carries that class, so the stack files itself wherever it is scanned.
    Copies with names on them are stored in the private scans bucket.
    SYNC: call via asyncio.to_thread.
    Returns ``{key, bucket, url, cached, variant, version, pages, copies, spares}``.
    """
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, bucket_name

    template = row.get("output_template_id") or ""
    if template in UNCODED_TEMPLATES:
        raise CodesUnavailable("Scan codes are not available for this kind of sheet yet.")
    if template == "own_sheet":                # its name box must be the teacher's word before names print
        from src.lms_agents.tools.own_sheets import print_block as own_block
        if own_block(row):
            raise CodesUnavailable(own_block(row))
    if not _has_student_page(row):
        raise PdfUnavailable("This assignment has no rendered copy yet.")
    version = int(row.get("version") or 1)
    # A page stored with small grids is printed drawn again, unless this version's copies came from it (Phase 183).
    from src.lms_agents.tools.assignment_pdf import grids_redrawn
    old_page = grids_redrawn(row)
    kind = kind or ("class_set" if class_id else "master")
    with closing(get_connection()) as conn:
        redraw = old_page and not printed_from_stored_page(conn, assignment_id, version)
        students = roster(conn, class_id) if class_id and kind in ("class_set", "students") else []
        if kind == "students":
            chosen = {str(s) for s in student_ids or []}
            students = [s for s in students if s["student_id"] in chosen]
            if not students or len(students) != len(chosen):
                raise ValueError("Choose students from this class's list.")
            spares = 0
        if kind == "class_set" and not students:
            raise CodesUnavailable("This class has no students yet. Add the class list first.")

        if kind in ("class_set", "students"):
            sig = hashlib.sha1(repr([(s["student_id"], s["class_number"], s.get("display_name")) for s in students]
                                    + [bool(duplex), int(spares)]).encode()).hexdigest()[:10]
            variant = kind
            key = f"coded/{assignment_id}/v{version}/{kind}_l{LAYOUT}_{sig}.pdf"
            bucket = os.environ.get("S3_BUCKET_SCANS", "lulia-scans")     # names: never a public bucket
            copies = [{"code": issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version,
                                          class_id=class_id, student_id=s["student_id"]),
                       "label": student_label(s)} for s in students]
            if spares:
                spare_code = issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version,
                                        class_id=class_id)
                copies += [{"code": spare_code, "label": None, "spare": True}] * int(spares)
        else:
            variant = "class_master" if class_id else "coded"
            name = f"class_master_{class_id}{'_duplex' if duplex else ''}_l{LAYOUT}.pdf" if class_id else f"coded_l{LAYOUT}.pdf"
            key = f"assignments/{assignment_id}/v{version}/{name}"
            bucket = bucket_name()
            copies = [{"code": issue_code(conn, teacher_id=teacher_id, assignment_id=assignment_id, version=version,
                                          class_id=class_id),
                       "label": None}]

    cached = (not force) and storage.exists(bucket, key)
    pages = None
    if not cached:
        from src.lms_agents.tools.own_sheets import name_boxes, own_meta
        pdf, meta = stamp_pdf(_source_pdf(row, template, redraw_grids=redraw), copies, row.get("title") or "",
                              duplex=duplex, name_box=name_boxes(own_meta(row)) if template == "own_sheet" else None)
        pages = meta["pages"]
        from psycopg2.extras import Json
        marks = {"name_rect": meta["name_rect"], "name_rects": meta["name_rects"], "tops": meta["tops"]}
        if old_page:                                # which page these copies are: `printed_from_stored_page`
            marks["page"] = "drawn" if redraw else "stored"
        with closing(get_connection()) as conn, conn.cursor() as cur:
            cur.execute("UPDATE sheet_codes SET pages = %s, meta = meta || %s WHERE code = ANY(%s)",
                        (pages, Json(marks), [c["code"] for c in copies]))
            conn.commit()
        # A cache hit is usable only after the code has its scan/redaction metadata.
        storage.put_bytes(bucket, key, pdf, content_type="application/pdf")
        log.info(f"[sheet_codes] stamped {key}: {len(copies)} copies x {pages} pages")
    url = storage.presigned_get(bucket, key, download_name=download_name)
    return {"key": key, "bucket": bucket, "url": url, "cached": cached, "variant": variant, "version": version,
            "pages": pages, "copies": len(copies), "spares": int(spares) if students else 0}
