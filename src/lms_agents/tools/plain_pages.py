"""Copies of a sheet printed without Lulia's codes, graded from a scan (Phase 181).

A page with no code says nothing about itself: not the sheet, not the student, not which way up it went
through the scanner. The teacher says which sheet the uncoded pages of a stack are, and code does the rest
with no model, the way ``scan_ingest`` does for a coded page:

    the sheet's own blank pages, as the teacher printed them, drawn small and large
      -> each scanned page tried against each page of the sheet, every way up, at a few sizes and small
         turns, by its printed ink
      -> placed exactly from small pieces of print all over the page, each found where it lies, and kept
         only when they agree on one flat page
      -> redrawn upright, with every Name box and the blank top of the page painted white, with room to spare
      -> grouped into copies the way a master copy's pages are, and graded with no student

Whose paper it is stays the teacher's word: a picture of the Name box, kept privately for two weeks, is
shown beside "Whose paper is this?". A page that does not line up exactly is held and never read, because
its Name box could be anywhere (decision 10).
"""
from __future__ import annotations

import io
import logging
from typing import Any

import numpy as np

from src.lms_agents.tools import sheet_codes as sc

log = logging.getLogger(__name__)

VERSION = 2              # of a placement kept in scan_files.reading: raise it to place every page again
PLAIN = "plain"          # the stand-in code these pages carry through a stack
COARSE = 24              # dpi of the search
FINE = 100               # dpi of the exact placement
OUT = 150                # dpi of the page the reader is shown (scan_ingest.DPI)
MATCH = 0.40             # under this correlation a page is not a page of the sheet
CLEAR = 0.06             # a page of a sheet of several pages beats the other pages by this much
SURE = 0.55              # a page this like the last one's placement needs no search
PIECE = 48               # pixels a side of a piece of print, at FINE (about half an inch)
REACH = 14               # pixels a piece may be from where the search put it, at FINE
FIT_PT = 1.6             # how far a piece may be from the fitted page, in points
MIN_PIECES = 8           # pieces that must agree
ENOUGH = 24              # pieces looked for on a page, where it has print enough for them
SPREAD = 0.25            # how much of the printed width and height the pieces that agree must cover at least
MAX_DOUBT = 3.0          # points a Name box may be from where the placement puts it before a page is held
MISSING = 0.05           # share of the sheet's print that may be missing from a page of it (missing_print)
WORD = 24                # pixels a side, at FINE, of the squares whose print is looked for (about a word)
OLDER = 4                # earlier versions of a sheet a page may have been printed from
SHARP = 200              # dpi at which two versions of a page are told apart: one changed digit is a few pixels at FINE
SPOTS = 16               # the most places on a page where two versions differ that are looked at
TELLS = 0.04             # how far a page must lean to one version where they differ to be that version
BENT = 0.04              # a flat page scanned or photographed square on (scan_ingest.BENT is 0.03)
PAD = 10.0               # points of white round every Name box beyond its own edge
TOP_CAP = 90.0           # the most of a page's top taken as its blank top, in points
TWO_TICKETS = ("exit_ticket", "warm_up")


class PlainUnavailable(RuntimeError):
    """This sheet cannot be graded from copies printed without codes. The message is for the teacher."""


# ---------------------------------------------------------------------------
# Small image helpers
# ---------------------------------------------------------------------------
def _ink(arr: np.ndarray) -> np.ndarray:
    """0 for paper, 1 for full ink."""
    return np.clip((225.0 - arr.astype(np.float32)) / 145.0, 0.0, 1.0)


def _box(a: np.ndarray, r: int) -> np.ndarray:
    """The mean of the (2r+1)-square round every pixel."""
    if r < 1:
        return a
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge").astype(np.float64)
    c = np.vstack([np.zeros((1, p.shape[1])), p.cumsum(0)])
    rows = (c[k:] - c[:-k]) / k
    c = np.hstack([np.zeros((rows.shape[0], 1)), rows.cumsum(1)])
    return ((c[:, k:] - c[:, :-k]) / k).astype(np.float32)


def _sums(a: np.ndarray, n: int) -> np.ndarray:
    """The sum of every n-square window, by its top-left corner."""
    c = np.pad(a.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]


def _grey(page, dpi: int) -> np.ndarray:
    import fitz
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, : pix.width].copy()


def _fit(src, dst) -> np.ndarray:
    a = np.array([[x, y, 1.0] for x, y in src])
    m, *_ = np.linalg.lstsq(a, np.array(dst, dtype=np.float64), rcond=None)
    return m.T


def _fit_flat(src, dst) -> np.ndarray:
    """Turn, size and shift only: what a scanner or a copier does to a page. Pieces in one line of print settle
    it, where they cannot settle how a page stretches across the line."""
    src, dst = np.asarray(src, np.float64), np.asarray(dst, np.float64)
    a = np.zeros((2 * len(src), 4))
    a[0::2] = np.column_stack([src[:, 0], -src[:, 1], np.ones(len(src)), np.zeros(len(src))])
    a[1::2] = np.column_stack([src[:, 1], src[:, 0], np.zeros(len(src)), np.ones(len(src))])
    (c, s, tx, ty), *_ = np.linalg.lstsq(a, dst.reshape(-1), rcond=None)
    return np.array([[c, -s, tx], [s, c, ty]])


def _apply(m: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float64)
    return pts @ m[:, :2].T + m[:, 2]


def _bent(m: np.ndarray) -> float:
    sx, sy = float(np.hypot(m[0, 0], m[1, 0])), float(np.hypot(m[0, 1], m[1, 1]))
    if min(sx, sy) <= 0:
        return 9.0
    return abs(sx / sy - 1) + abs(float(m[0, 0] * m[0, 1] + m[1, 0] * m[1, 1]) / (sx * sy))


def _scale(m: np.ndarray) -> float:
    """Pixels of the scan a point of the page, on average."""
    return float(np.sqrt(abs(np.linalg.det(m[:, :2]))))


def redraw(img, m: np.ndarray, w: float, h: float, dpi: int):
    """The page ``w`` x ``h`` points upright at ``dpi``, ``m`` taking page points to the scan's pixels."""
    from PIL import Image
    k = 72.0 / dpi
    data = (m[0, 0] * k, m[0, 1] * k, m[0, 2], m[1, 0] * k, m[1, 1] * k, m[1, 2])
    return img.transform((max(1, round(w * dpi / 72)), max(1, round(h * dpi / 72))), Image.AFFINE, data,
                         resample=Image.BICUBIC, fillcolor=255)


# ---------------------------------------------------------------------------
# The sheet: its pages as they print, and where names are written on them
# ---------------------------------------------------------------------------
def _printed(fine: np.ndarray) -> tuple[int, int, int, int]:
    """The part of the page that holds print, in FINE pixels: a last page often holds one row of questions."""
    rows = np.nonzero((fine > 0.15).any(axis=1))[0]
    cols = np.nonzero((fine > 0.15).any(axis=0))[0]
    if not len(rows):
        return 0, 0, fine.shape[1], fine.shape[0]
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def _pieces(fine: np.ndarray) -> list[tuple[int, int]]:
    """Top-left corners of the pieces of print the placement looks for: in each cell of a grid over the printed
    part of the page, the piece whose print has edges both ways (a word, not a ruled line, which could slide
    along itself)."""
    h, w = fine.shape
    gy, gx = np.gradient(fine)
    sxx, syy, sxy = (_sums(v, PIECE) for v in (gx * gx, gy * gy, gx * gy))
    weakest = ((sxx + syy) - np.sqrt((sxx - syy) ** 2 + 4 * sxy ** 2)) / 2
    floor = PIECE * PIECE * 0.002
    out: list[tuple[int, int]] = []
    px0, py0, px1, py1 = _printed(fine)
    px0, py0 = max(0, px0 - PIECE // 2), max(0, py0 - PIECE // 2)
    px1, py1 = min(w, px1 + PIECE // 2), min(h, py1 + PIECE // 2)
    rows = int(np.clip(round((py1 - py0) / (1.5 * PIECE)), 1, 7))
    short = rows <= 2               # a row or two of print: pieces closer together, so enough of them land on words
    cols = int(np.clip(round((px1 - px0) / ((0.8 if short else 1.5) * PIECE)), 3, 20 if short else 12))
    cols = max(3, min(cols, 40 // rows))
    lo = REACH + 2
    for i in range(rows):
        for j in range(cols):
            y0 = max(lo, py0 + int(i * (py1 - py0) / rows))
            y1 = min(h - PIECE - lo, py0 + int((i + 1) * (py1 - py0) / rows) - PIECE // 2)
            x0 = max(lo, px0 + int(j * (px1 - px0) / cols))
            x1 = min(w - PIECE - lo, px0 + int((j + 1) * (px1 - px0) / cols) - PIECE // 2)
            if y1 <= y0 or x1 <= x0:
                continue
            cell = weakest[y0:y1:4, x0:x1:4]
            if not cell.size:
                continue
            at = np.unravel_index(int(cell.argmax()), cell.shape)
            if cell[at] > floor:
                out.append((x0 + at[1] * 4, y0 + at[0] * 4))
    # A sparse page (questions down one side, room to write beside them) leaves many cells empty: more pieces are
    # taken wherever there is print, apart from those already chosen, so a page never rests on a bare few.
    ys0, xs0 = max(lo, py0), max(lo, px0)
    ys1, xs1 = min(h - PIECE - lo, py1 - PIECE // 2), min(w - PIECE - lo, px1 - PIECE // 2)
    if len(out) < ENOUGH and ys1 > ys0 and xs1 > xs0:
        sub = weakest[ys0:ys1:4, xs0:xs1:4]
        gap = int(PIECE * 0.75)
        for flat in np.argsort(sub, axis=None)[::-1][:5000]:
            iy, ix = np.unravel_index(int(flat), sub.shape)
            if len(out) >= ENOUGH or sub[iy, ix] <= floor:
                break
            x, y = xs0 + int(ix) * 4, ys0 + int(iy) * 4
            if all(abs(x - a) >= gap or abs(y - b) >= gap for a, b in out):
                out.append((x, y))
    return out


def page_ref(page, number: int, names: list[list[float]]) -> dict[str, Any]:
    """Everything the placement needs of one page of the sheet. ``names`` are boxes in the page's points."""
    w, h = float(page.rect.width), float(page.rect.height)
    coarse = _box(_ink(_grey(page, COARSE)), 1)
    r0 = coarse - coarse.mean()
    margin = round(0.22 * max(r0.shape))
    shape = (r0.shape[0] + 2 * margin, r0.shape[1] + 2 * margin)
    canvas = np.zeros(shape, np.float32)
    canvas[: r0.shape[0], : r0.shape[1]] = r0
    fine_grey = _grey(page, FINE)
    fine = _box(_ink(fine_grey), 1)
    rows = np.nonzero(fine_grey.min(axis=1) < 235)[0]
    top = min(float(rows[0]) * 72.0 / FINE - 6.0, TOP_CAP) if len(rows) else 0.0
    ink = [v * 72.0 / FINE for v in _printed(fine)]
    return {"n": number, "w": w, "h": h, "r0": r0, "norm": float(np.linalg.norm(r0)) or 1.0, "margin": margin,
            "shape": shape, "spectrum": np.conj(np.fft.rfft2(canvas)), "fine": fine, "pieces": _pieces(fine),
            "core": fine_grey < 130,
            "ink": ink, "names": [list(map(float, b)) for b in names], "top": top if top > 2.0 else 0.0}


def _names_in_text(page) -> list[list[float]]:
    """A sheet Lulia made: its Name lines from the page's text, in the page's own points."""
    boxes = []
    first = sc.name_line_on(page) if page.number == 0 else None
    for r in ([first] if first is not None else []) + sc.name_lines_on(page):
        b = [r.x0 - page.rect.x0, r.y0 - page.rect.y0, r.x1 - page.rect.x0, r.y1 - page.rect.y0]
        if not any(sc._overlap(b, k) for k in boxes):
            boxes.append(b)
    return boxes


def sheet_row(conn, assignment_id: str) -> dict | None:
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT assignment_id::text, teacher_id::text, class_id::text, title, status, version, file_paths, "
        "output_template_id, questions, answer_key, content_json, key_corrections, design_theme, work_order, "
        "source_assignment_id::text "
        "FROM assignments WHERE assignment_id = %s::uuid", (str(assignment_id),))
    row = cur.fetchone()
    cur.close()
    return dict(row) if row else None


def why_not(row: dict) -> str | None:
    """Why copies of this sheet printed without codes cannot be graded from a scan, or None."""
    from src.lms_agents.tools.answer_rules import grading_key, key_is_usable
    from src.lms_agents.tools.assignment_pdf import html_for

    template = row.get("output_template_id") or ""
    if template in sc.UNCODED_TEMPLATES:
        return "Slides and teacher guides are not handed in, so they cannot be graded from a scan."
    if template == "own_sheet":
        from src.lms_agents.tools import own_sheets
        reason = own_sheets.print_block(row)
        if reason:
            return reason
    elif template in TWO_TICKETS and html_for(row, "student").count(sc._TICKET_OPEN) >= 2:
        return ("This sheet prints two to a page without codes, so one page holds two students. "
                "Print it from Lulia with codes to grade it from a scan.")
    if not key_is_usable(grading_key(row)):
        return "This sheet has no answer key Lulia can grade from."
    return None


def source_pdf(row: dict) -> bytes:
    """The student pages as a teacher prints them without codes: their own upload, or Lulia's student PDF."""
    from src.lms_agents.tools import own_sheets, storage
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable, bucket_name, ensure_pdf, html_for, html_to_pdf_bytes

    own = own_sheets.own_meta(row)
    if own.get("pdf_key"):
        data = own_sheets.read_pdf(own["pdf_key"])
        if not data:
            raise PlainUnavailable("This sheet's pages could not be read. Upload it again.")
        return sc.upright(data)
    if html_for(row, "student").strip():
        try:
            info = ensure_pdf(row["assignment_id"], row, "student")
        except PdfUnavailable as exc:
            raise PlainUnavailable(str(exc)) from exc
        buf = io.BytesIO()
        storage.get_to_fileobj(bucket_name(), info["key"], buf)
        return buf.getvalue()
    paths = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
    if paths.get("pdf_url"):
        data = storage.read_public_bytes(paths["pdf_url"])
        if data:
            return sc.upright(data)
    if paths.get("asset_url"):
        data = storage.read_public_bytes(paths["asset_url"])
        if data:
            return html_to_pdf_bytes(data.decode("utf-8", "replace"))
    raise PlainUnavailable("This sheet has no pages to compare a scan with yet.")


def signature(row: dict) -> str:
    return f"{row['assignment_id']}.v{int(row.get('version') or 1)}.p{VERSION}"


def layout(conn, assignment_id: str) -> dict[str, Any]:
    """The sheet's pages ready for placing scans, or ``PlainUnavailable``. SYNC: reads storage, may render."""
    import fitz
    from src.lms_agents.tools import own_sheets

    row = sheet_row(conn, assignment_id)
    if not row:
        raise PlainUnavailable("That sheet is not in Lulia any more.")
    if row.get("output_template_id") == own_sheets.TEMPLATE and own_sheets.ensure_looked(conn, assignment_id):
        row = sheet_row(conn, assignment_id) or row
    reason = why_not(row)
    if reason:
        raise PlainUnavailable(reason)
    doc = fitz.open(stream=source_pdf(row), filetype="pdf")
    try:
        if not len(doc):
            raise PlainUnavailable("This sheet has no pages to compare a scan with yet.")
        if len(doc) > 20:
            raise PlainUnavailable("This sheet is too long to grade from copies without codes.")
        own = own_sheets.own_meta(row)
        boxes_by_page: dict[int, list[list[float]]] = {}
        if own:
            for item in own_sheets.name_boxes(own):
                page = doc[min(len(doc), item["page"]) - 1]
                x0, y0, x1, y1 = item["box"]
                w, h = page.rect.width, page.rect.height
                boxes_by_page.setdefault(item["page"], []).append([x0 * w, y0 * h, x1 * w, y1 * h])
        else:
            for i in range(len(doc)):
                boxes_by_page[i + 1] = _names_in_text(doc[i])
            if not boxes_by_page.get(1) and not doc[0].get_text().strip():
                raise PlainUnavailable("This sheet is a picture, so Lulia cannot find its Name line to keep names private.")
            if not boxes_by_page.get(1):
                raise PlainUnavailable("Lulia cannot find this sheet's Name line, so it cannot keep names private. "
                                       "Print it from Lulia with codes to grade it from a scan.")
        pages = [page_ref(doc[i], i + 1, boxes_by_page.get(i + 1, [])) for i in range(len(doc))]
        versions = [] if own else _versions(conn, row, doc)
    finally:
        doc.close()
    return {"sig": signature(row), "assignment_id": row["assignment_id"], "title": (row.get("title") or "this sheet")[:80],
            "version": int(row.get("version") or 1), "class_id": row.get("class_id"), "pages": pages,
            "versions": versions}


def _earlier(conn, row: dict) -> list[dict]:
    """The sheet's earlier versions in the same template, newest first: a teacher may have printed one and
    changed the sheet afterwards."""
    out, seen = [], {row["assignment_id"]}
    source = row.get("source_assignment_id")
    while source and source not in seen and len(out) < OLDER:
        older = sheet_row(conn, source)
        if not older or (older.get("output_template_id") or "") != (row.get("output_template_id") or ""):
            break
        seen.add(source)
        out.append(older)
        source = older.get("source_assignment_id")
    return out


def _spots(ours: np.ndarray, theirs: np.ndarray) -> list[dict]:
    """Where two versions of a page print differently, at SHARP: each a box and both versions' print in it,
    the places with the most difference first."""
    h, w = min(ours.shape[0], theirs.shape[0]), min(ours.shape[1], theirs.shape[1])
    ours, theirs = ours[:h, :w], theirs[:h, :w]
    apart = np.abs(ours.astype(np.int16) - theirs.astype(np.int16)) > 60
    grid, pad = 128, 10
    found = []
    for y in range(0, h, grid):
        for x in range(0, w, grid):
            cell = apart[y:y + grid, x:x + grid]
            n = int(cell.sum())
            if n < 4:
                continue
            ys, xs = np.nonzero(cell)
            x0, y0 = max(0, x + int(xs.min()) - pad), max(0, y + int(ys.min()) - pad)
            x1, y1 = min(w, x + int(xs.max()) + 1 + pad), min(h, y + int(ys.max()) + 1 + pad)
            found.append((n, [x0, y0, x1, y1]))
    found.sort(key=lambda f: -f[0])
    return [{"weight": n, "box": b, "ours": ours[b[1]:b[3], b[0]:b[2]], "theirs": theirs[b[1]:b[3], b[0]:b[2]]}
            for n, b in found[:SPOTS]]


def _versions(conn, row: dict, doc) -> list[dict]:
    """Each earlier version whose pages print differently from this one, with where:
    ``{"assignment_id", "version", "pages": {n: [spot, ...]}}``. A page alike in both needs no telling apart, and an
    earlier version that cannot be drawn is not looked at."""
    import fitz

    out, ours = [], {}
    for older in _earlier(conn, row):
        try:
            if why_not(older):
                continue
            other = fitz.open(stream=source_pdf(older), filetype="pdf")
            try:
                differ = {}
                for i in range(min(len(other), len(doc))):
                    if i not in ours:
                        ours[i] = _grey(doc[i], SHARP)
                    spots = _spots(ours[i], _grey(other[i], SHARP))
                    if spots:
                        differ[i + 1] = spots
            finally:
                other.close()
        except Exception:  # noqa: BLE001 - a version that cannot be drawn is one fewer to tell apart
            log.warning(f"[plain_pages] could not draw earlier version {older['assignment_id']}")
            continue
        if differ:
            out.append({"assignment_id": older["assignment_id"], "version": int(older.get("version") or 1),
                        "pages": differ})
    return out


# ---------------------------------------------------------------------------
# Placing one scanned page
# ---------------------------------------------------------------------------
class _Scan:
    """One scanned page, made small once for the search."""

    def __init__(self, img):
        self.img = img
        self.k_est = 1.0                                     # set per sheet: scan pixels a point of the page
        self.small = None
        self.s0 = 1.0

    def ready(self, w: float, h: float) -> None:
        from PIL import Image
        k_est = float(np.sqrt(self.img.width * self.img.height / (w * h)))
        if self.small is not None and abs(k_est - self.k_est) < 1e-6:
            return
        self.k_est = k_est
        self.s0 = min(1.0, 2.0 * (COARSE / 72.0) / k_est)
        self.small = self.img.resize((max(1, round(self.img.width * self.s0)), max(1, round(self.img.height * self.s0))),
                                     Image.BOX)


def _try(scan: _Scan, ref: dict, phi: float, f: float) -> tuple[float, np.ndarray]:
    """How well the page fits ``ref`` turned ``phi`` degrees at ``f`` times the size the scan suggests, and the
    affine (page points to scan pixels) of that fit."""
    from PIL import Image
    c = COARSE / 72.0
    h_s, w_s = ref["shape"]
    h_r, w_r = ref["r0"].shape
    q = scan.k_est * f * scan.s0 / c                         # small-scan pixels a search pixel
    t = np.radians(phi)
    a, b, d, e = q * np.cos(t), -q * np.sin(t), q * np.sin(t), q * np.cos(t)
    cx_s, cy_s = (w_s - 1) / 2, (h_s - 1) / 2
    cx_i, cy_i = (scan.small.width - 1) / 2, (scan.small.height - 1) / 2
    c0, f0 = cx_i - (a * cx_s + b * cy_s), cy_i - (d * cx_s + e * cy_s)
    s = scan.small.transform((w_s, h_s), Image.AFFINE, (a, b, c0, d, e, f0), resample=Image.BILINEAR, fillcolor=255)
    sink = _box(_ink(np.asarray(s)), 1)
    corr = np.fft.irfft2(np.fft.rfft2(sink) * ref["spectrum"], s=(h_s, w_s))
    span = 2 * ref["margin"] + 1
    valid = corr[:span, :span]
    dy, dx = np.unravel_index(int(valid.argmax()), valid.shape)
    win = sink[dy:dy + h_r, dx:dx + w_r]
    spread = float(np.linalg.norm(win - win.mean()))
    score = float((ref["r0"] * win).sum() / (ref["norm"] * spread)) if spread > 0 else 0.0
    # page points -> search pixels -> small-scan pixels -> scan pixels
    corners = np.array([[0.0, 0.0], [ref["w"], 0.0], [0.0, ref["h"]]])
    at = corners * c + [dx, dy]
    small = np.column_stack([a * at[:, 0] + b * at[:, 1] + c0, d * at[:, 0] + e * at[:, 1] + f0])
    return score, _fit(corners, small / scan.s0)


def _turns(scan: _Scan, ref: dict) -> tuple[int, ...]:
    """The ways up worth trying: a page lying the other way round fills a picture of the other shape."""
    page, picture = ref["w"] / ref["h"], scan.img.width / scan.img.height
    if 0.85 < picture / page < 1.18:
        return (0, 180)
    if 0.85 < picture * page < 1.18:
        return (90, 270)
    return (0, 180, 90, 270)


SIZES = (0.80, 0.86, 0.91, 0.95, 0.98, 1.0, 1.02, 1.05)


def _search(scan: _Scan, ref: dict, hint: dict | None) -> tuple[float, float, float, np.ndarray]:
    """``(score, phi, f, affine)``: the best way this page lies on ``ref``."""
    scan.ready(ref["w"], ref["h"])
    best = (-1.0, 0.0, 1.0, None)
    if hint:
        for phi in (hint["phi"], hint["phi"] + 180):
            score, m = _try(scan, ref, phi, hint["f"])
            if score > best[0]:
                best = (score, phi, hint["f"], m)
    if best[0] < SURE:
        for phi in _turns(scan, ref):
            for f in SIZES:
                score, m = _try(scan, ref, phi, f)
                if score > best[0]:
                    best = (score, phi, f, m)
    _, phi, f, _ = best
    for step in (1.0, 0.5, 0.25):                            # small turns, then sizes, closer each time
        for dphi in (-2 * step, -step, step, 2 * step):
            score, m = _try(scan, ref, phi + dphi, f)
            if score > best[0]:
                best = (score, phi + dphi, f, m)
        phi = best[1]
        for df in (-0.02 * step, 0.02 * step):
            score, m = _try(scan, ref, phi, f + df)
            if score > best[0]:
                best = (score, phi, f + df, m)
        f = best[2]
    return best


def _refine(img, ref: dict, m0: np.ndarray) -> tuple[np.ndarray | None, float, int]:
    """The exact affine from pieces of print found where they lie, the pieces' distance from it in points, and
    how many agree. None when they do not agree on one flat page."""
    from numpy.lib.stride_tricks import sliding_window_view

    k = FINE / 72.0
    seen = _box(_ink(np.asarray(redraw(img, m0, ref["w"], ref["h"], FINE))), 1)
    fine = ref["fine"]
    h, w = fine.shape
    seen = seen[:h, :w]
    src, dst = [], []
    for x0, y0 in ref["pieces"]:
        patch = fine[y0:y0 + PIECE, x0:x0 + PIECE]
        area = seen[y0 - REACH:y0 + PIECE + REACH, x0 - REACH:x0 + PIECE + REACH]
        if area.shape != (PIECE + 2 * REACH, PIECE + 2 * REACH):
            continue
        pz = patch - patch.mean()
        pn = float(np.linalg.norm(pz))
        if pn <= 0:
            continue
        wins = sliding_window_view(area, (PIECE, PIECE))
        means = wins.mean(axis=(2, 3))
        num = np.einsum("ijkl,kl->ij", wins, pz)
        var = np.einsum("ijkl,ijkl->ij", wins, wins) - PIECE * PIECE * means ** 2
        ncc = num / (pn * np.sqrt(np.maximum(var, 1e-6)))
        iy, ix = np.unravel_index(int(ncc.argmax()), ncc.shape)
        peak = float(ncc[iy, ix])
        rest = ncc.copy()
        rest[max(0, iy - 3):iy + 4, max(0, ix - 3):ix + 4] = -1
        if peak < 0.55 or float(rest.max()) > peak - 0.08:      # faint, or more than one place it could be
            continue

        def sub(v_minus, v0, v_plus):
            den = v_minus - 2 * v0 + v_plus
            return 0.0 if den >= 0 else float(np.clip(0.5 * (v_minus - v_plus) / den, -0.5, 0.5))

        oy = sub(ncc[iy - 1, ix], peak, ncc[iy + 1, ix]) if 0 < iy < ncc.shape[0] - 1 else 0.0
        ox = sub(ncc[iy, ix - 1], peak, ncc[iy, ix + 1]) if 0 < ix < ncc.shape[1] - 1 else 0.0
        cx, cy = x0 + PIECE / 2, y0 + PIECE / 2
        moved = np.array([cx + ix - REACH + ox, cy + iy - REACH + oy]) / k
        src.append((cx / k, cy / k))
        dst.append(_apply(m0, moved[None, :])[0])
    if len(src) < MIN_PIECES:
        return None, 99.0, len(src)
    src_a, dst_a = np.array(src), np.array(dst)
    x0, y0, x1, y1 = ref["ink"]

    def wide(pts):                                           # pieces both across and down the printed part
        return np.ptp(pts[:, 0]) >= SPREAD * (x1 - x0) and np.ptp(pts[:, 1]) >= SPREAD * (y1 - y0)

    def long(pts):                                           # pieces far enough apart to settle a turn and a size
        return max(np.ptp(pts[:, 0]) / max(x1 - x0, 1.0), np.ptp(pts[:, 1]) / max(y1 - y0, 1.0)) >= 1.5 * SPREAD

    fit_with = _fit if wide(src_a) else _fit_flat
    keep, m, off = _settle(src_a, dst_a, fit_with)
    if fit_with is _fit and not wide(src_a[keep]):           # what agreed lies in one line of print
        fit_with = _fit_flat
        keep, m, off = _settle(src_a, dst_a, fit_with)
    used = src_a[keep]
    fit = float(np.sqrt((off ** 2).mean()))
    if (keep.sum() < MIN_PIECES or float(off.max()) > FIT_PT or not long(used) or _bent(m) > BENT):
        return None, fit, int(keep.sum())
    corners = [(x, y) for x0, y0, x1, y1 in private_boxes(ref, pad=0.0) for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
    doubt = max(fit, _doubt(src_a[keep], dst_a[keep], m, np.array(corners), fit_with)) if corners else fit
    if doubt > MAX_DOUBT:
        return None, doubt, int(keep.sum())
    return m, doubt, int(keep.sum())


def _settle(src: np.ndarray, dst: np.ndarray, fit_with) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The pieces that agree, the page fitted to them, and how far each is from it in points: the worst piece is
    left out, one at a time, until the rest sit within ``FIT_PT``."""
    keep = np.ones(len(src), bool)
    m = fit_with(src, dst)
    for _ in range(len(src)):
        m = fit_with(src[keep], dst[keep])
        off = np.hypot(*(_apply(m, src) - dst).T) / _scale(m)
        worst = int(np.argmax(np.where(keep, off, -1)))
        if off[worst] <= FIT_PT or keep.sum() <= MIN_PIECES:
            break
        keep[worst] = False
    return keep, m, np.hypot(*(_apply(m, src[keep]) - dst[keep]).T) / _scale(m)


def _doubt(src: np.ndarray, dst: np.ndarray, m: np.ndarray, points: np.ndarray, fit_with=_fit) -> float:
    """How far, in points, ``points`` could be from where ``m`` puts them: the page fitted again from many smaller
    sets of the same pieces, and the farthest any of those puts one of them. Pieces bunched on one side of the
    page place its other side loosely, and that is where a Name box may be."""
    rng = np.random.default_rng(0)                           # the same answer every time for the same pieces
    n = len(src)
    size = max(MIN_PIECES - 2, int(n * 0.6))
    base = _apply(m, points)
    worst = 0.0
    for _ in range(16):
        pick = rng.choice(n, size=size, replace=False)
        worst = max(worst, float(np.hypot(*(_apply(fit_with(src[pick], dst[pick]), points) - base).T).max()))
    return worst / _scale(m)


def place(img, sheet: dict, hint: dict | None = None, expect: int | None = None) -> dict[str, Any]:
    """Where one scanned page lies on the sheet, small enough to keep:
    ``{"status": "matched", "page", "pages", "m", "score", "doubt", "pieces", "missing", "hint"}``, or
    ``{"status": "unreadable", "why"}`` with ``why`` ``plain_other`` (not a page of this sheet) or
    ``plain_unsure`` (it is, but cannot be placed exactly). ``hint`` is how the page before it in the same file
    lay, and ``expect`` the page of the sheet it probably is: they make the search shorter, never the answer."""
    scan = _Scan(img)
    got = _place(img, scan, sheet, hint, expect, short=bool(hint and expect))
    if got["status"] != "matched" and hint and expect:
        got = _place(img, scan, sheet, hint, expect, short=False)
    return got


def _place(img, scan: _Scan, sheet: dict, hint: dict | None, expect: int | None, short: bool) -> dict[str, Any]:
    pages = sheet["pages"]
    order = sorted(pages, key=lambda r: (r["n"] != expect, r["n"]))
    tried = []
    for ref in order:
        score, phi, f, m = _search(scan, ref, hint)
        tried.append((score, ref, phi, f, m))
        if short and ref["n"] == expect and score >= SURE + 0.1:
            break                                            # plainly the page it should be
    tried.sort(key=lambda t: -t[0])
    score = tried[0][0]
    if score < MATCH:
        return {"status": "unreadable", "why": "plain_other", "score": round(score, 3)}
    # Pages of one sheet can look alike from across the room (the same lines and boxes): every page that comes
    # close is placed exactly, and only one that its own words agree with, plainly more than any other, is kept.
    placed = []
    for s, ref, phi, f, m0 in [t for t in tried if t[0] > score - CLEAR][:3]:
        m, doubt, used = _refine(img, ref, m0)
        missing = missing_print(img, m, ref) if m is not None else 1.0
        placed.append({"m": m, "doubt": doubt, "used": used, "score": s, "ref": ref, "phi": phi, "f": f,
                       "missing": missing})
    if not any(p["m"] is not None for p in placed):
        p = placed[0]
        # Most of its print is somewhere else: another sheet that looks like this one from across the room.
        why = ("plain_other" if p["used"] < max(MIN_PIECES, len(p["ref"]["pieces"]) // 3) and p["score"] < SURE
               else "plain_unsure")
        return {"status": "unreadable", "why": why, "score": round(p["score"], 3), "pieces": p["used"]}
    good = sorted((p for p in placed if p["m"] is not None and p["missing"] <= MISSING),
                  key=lambda p: (p["missing"], -p["used"]))
    if not good:
        # It lines up, but words of the sheet are not on it: another sheet made in the same look.
        p = min((p for p in placed if p["m"] is not None), key=lambda p: p["missing"])
        return {"status": "unreadable", "why": "plain_other", "score": round(p["score"], 3),
                "missing": round(p["missing"], 3)}
    if len(good) > 1 and good[1]["missing"] - good[0]["missing"] < 0.02 and good[0]["used"] < 1.5 * good[1]["used"]:
        return {"status": "unreadable", "why": "plain_unsure", "score": round(score, 3)}
    p = good[0]
    can_be, unclear = fits(img, p["m"], p["ref"], sheet)
    if unclear:
        return {"status": "unreadable", "why": "plain_version", "score": round(p["score"], 3)}
    return {"status": "matched", "page": p["ref"]["n"], "pages": len(pages), "m": p["m"].tolist(),
            "score": round(p["score"], 3), "doubt": round(p["doubt"], 2), "pieces": p["used"],
            "missing": round(p["missing"], 3), "hint": {"phi": round(p["phi"], 3), "f": round(p["f"], 4)},
            "fits": can_be}


def _seen(img, m: np.ndarray, ref: dict) -> np.ndarray:
    """The ink of the placed page at FINE, the line between paper and ink set by the scan itself."""
    grey = np.asarray(redraw(img, m, ref["w"], ref["h"], FINE).convert("L"), dtype=np.float32)
    paper, ink = float(np.percentile(grey, 75)), float(np.percentile(grey, 1))
    return grey < paper - max(20.0, 0.3 * (paper - ink))


def _unit(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.float64)
    a = a - a.mean()
    n = float(np.linalg.norm(a))
    return a / n if n > 0 else a


def _leans(page: np.ndarray, spots: list[dict]) -> float:
    """Which of two versions the redrawn page is, where they differ: above 0 ours, below 0 theirs. Each spot is
    lined up by what the versions share, then the page is held against their difference; writing over a spot
    pulls it toward neither."""
    total = weight = 0.0
    for spot in spots:
        x0, y0, x1, y1 = spot["box"]
        ours, theirs = spot["ours"].astype(np.float64), spot["theirs"].astype(np.float64)
        shared, apart = _unit(ours + theirs), _unit(ours - theirs)
        best, at = -2.0, None
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if y0 + dy < 0 or x0 + dx < 0:
                    continue
                win = page[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
                if win.shape != ours.shape:
                    continue
                c = float((_unit(win) * shared).sum())
                if c > best:
                    best, at = c, win
        if at is not None:
            total += spot["weight"] * float((_unit(at) * apart).sum())
            weight += spot["weight"]
    return total / weight if weight else 0.0


def fits(img, m: np.ndarray, ref: dict, sheet: dict) -> tuple[list | None, bool]:
    """Which versions of the sheet a placed page can be: ``(None, False)`` when every version prints it alike,
    else the ``[assignment_id, version]`` of each it can be, and whether the page left it unclear. Only where two
    versions print differently is looked at, sharply, so one changed digit tells them apart."""
    olds = [v for v in sheet.get("versions") or [] if ref["n"] in v["pages"]]
    if not olds:
        return None, False
    page = np.asarray(redraw(img, m, ref["w"], ref["h"], SHARP).convert("L"))
    ours_ok, theirs = True, []
    for v in olds:
        lean = _leans(page, v["pages"][ref["n"]])
        if lean >= TELLS:
            continue                         # ours here, not that version
        if lean <= -TELLS:
            ours_ok = False
            theirs.append([v["assignment_id"], v["version"]])
            continue
        return [], True
    if ours_ok:
        # ours, and every earlier version that prints this page alike
        alike = [[v["assignment_id"], v["version"]] for v in sheet.get("versions") or [] if ref["n"] not in v["pages"]]
        return [[sheet["assignment_id"], sheet["version"]]] + alike, False
    return theirs, False


def missing_print(img, m: np.ndarray, ref: dict) -> float:
    """How much of the sheet's print is not on the placed page, by weight of ink. The sheet is cut into squares
    about a word wide, and each square's printed pixels are looked for on the placed page where they lie, or a
    pixel away. Writing adds ink and never takes the sheet's away; a faint or grey scan sets its own line between
    paper and ink; another sheet made in the same look keeps its header, lines and boxes, but its words fall on
    other pixels. (Half-inch squares with thickened print let another sheet's words pass for these.)"""
    core = ref["core"]
    seen = _seen(img, m, ref)
    h, w = min(core.shape[0], seen.shape[0]), min(core.shape[1], seen.shape[1])
    seen = np.pad(seen[:h, :w], 1)
    rows, cols = h // WORD, w // WORD
    printed = core[: rows * WORD, : cols * WORD]
    counts = printed.reshape(rows, WORD, cols, WORD).sum((1, 3))
    found = np.zeros(counts.shape)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            there = seen[1 + dy: 1 + dy + rows * WORD, 1 + dx: 1 + dx + cols * WORD]
            found = np.maximum(found, (printed & there).reshape(rows, WORD, cols, WORD).sum((1, 3)))
    keep = counts >= 20
    if not keep.any():
        return 0.0
    shares, weights = found[keep] / counts[keep], counts[keep].astype(float)
    low = shares < 0.8 * float(np.percentile(shares, 75))
    return float(weights[low].sum() / weights.sum())


# ---------------------------------------------------------------------------
# The upright page the reader sees, and the picture of the name the teacher sees
# ---------------------------------------------------------------------------
def upright(img, placed: dict, ref: dict, dpi: int = OUT):
    return redraw(img, np.array(placed["m"]), ref["w"], ref["h"], dpi)


def private_boxes(ref: dict, doubt: float = 0.0, pad: float | None = None) -> list[list[float]]:
    """In the page's points, what is painted white before a model sees the page: each Name box with room to
    spare, more when the placement is less sure, and the blank top of the page, where a child also writes a name."""
    pad = (PAD if pad is None else pad) + 2 * float(doubt or 0)
    out = [[x0 - pad, y0 - pad, x1 + pad, y1 + pad] for x0, y0, x1, y1 in ref["names"]]
    if ref["top"]:
        out.append([-pad, -pad, ref["w"] + pad, ref["top"] + pad / 2])
    return out


def cover(page_img, ref: dict, doubt: float = 0.0, dpi: int = OUT):
    from PIL import ImageDraw
    k = dpi / 72.0
    out = page_img.copy()
    draw = ImageDraw.Draw(out)
    for x0, y0, x1, y1 in private_boxes(ref, doubt):
        draw.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], fill=255)
    return out


def _top_writing(page_img, ref: dict, k: float) -> list[float] | None:
    """In points, round what is written in the page's blank top (a child may write a name there), or None."""
    if not ref.get("top"):
        return None
    grey = np.asarray(page_img.convert("L"))
    band = grey[: max(1, round(ref["top"] * k)), :]
    dark = band < 128
    cols, rows = np.nonzero(dark.sum(0) >= 2)[0], np.nonzero(dark.sum(1) >= 2)[0]
    if dark.sum() < 60 or not len(cols) or not len(rows):
        return None
    return [cols[0] / k - PAD, rows[0] / k - PAD, (cols[-1] + 1) / k + PAD, (rows[-1] + 1) / k + PAD]


def name_picture(page_img, ref: dict, dpi: int = OUT) -> bytes | None:
    """The part of an upright page where its name is written, for the teacher alone. Never sent to a model.
    Only the Name lines and what was written in the blank top, so a name is big enough to read in a row."""
    k = dpi / 72.0
    boxes = [[x0 - 2 * PAD, y0 - PAD, x1 + PAD, y1 + 3] for x0, y0, x1, y1 in ref["names"]]
    top = _top_writing(page_img, ref, k)
    if top:
        boxes.append(top)
    if not boxes:
        boxes = private_boxes(ref) or [[0.0, 0.0, ref["w"], ref["h"] * 0.2]]
    x0 = max(0.0, min(b[0] for b in boxes) - 8)
    y0 = max(0.0, min(b[1] for b in boxes) - 8)
    x1 = min(ref["w"], max(b[2] for b in boxes) + 8)
    y1 = min(ref["h"], max(b[3] for b in boxes) + 8)
    if x1 - x0 < 20 or y1 - y0 < 10:
        return None
    crop = page_img.crop((round(x0 * k), round(y0 * k), round(x1 * k), round(y1 * k)))
    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# A stack: its pages with no code, as pages of the sheet the teacher chose
# ---------------------------------------------------------------------------
NOTES = {
    "plain_other": ("This page has no Lulia code and is not a page of “{title}”, so it was not graded. If it is "
                    "another sheet, scan it in a stack of its own and choose that sheet."),
    "plain_unsure": ("This page has no Lulia code, and Lulia could not line it up exactly with “{title}”, so it was "
                     "not read. If it is a page of that sheet, scan it again flat and straight."),
    "plain_version": ("This page has no Lulia code. “{title}” was changed after it was printed, and Lulia could not "
                      "tell which version this page is, so it was not read."),
    "plain_mixed": ("This copy has no Lulia code, and its pages are from different versions of “{title}”, so it was "
                    "not read."),
}


def version_of(copy: dict, sheet_versions: list[list]) -> list | None:
    """The version a copy printed without codes was printed from: the newest every one of its pages can be.
    ``sheet_versions`` is the chosen version and its earlier ones, newest first. None when none fits all."""
    allowed = None
    for p in copy["pages"].values():
        can_be = (p.get("plain") or {}).get("fits")
        if can_be is None:
            continue
        keys = {tuple(v) for v in can_be}
        allowed = keys if allowed is None else allowed & keys
    if allowed is None:
        return list(sheet_versions[0])
    for v in sheet_versions:
        if tuple(v) in allowed:
            return list(v)
    return None
WHOSE = "This paper has no Lulia code. Say whose it is."         # grade_review.WHOSE_NOTES clears it once named

_LAYOUTS: dict[str, dict] = {}                               # a sheet's pages, ready, for the stacks being read


def cached_layout(conn, assignment_id: str) -> dict[str, Any]:
    """``layout`` once a version: a stack is checked several times while it is added to."""
    row = sheet_row(conn, assignment_id)
    sig = signature(row) if row else None
    if sig and sig in _LAYOUTS:
        return _LAYOUTS[sig]
    sheet = layout(conn, assignment_id)
    while len(_LAYOUTS) >= 2:
        _LAYOUTS.pop(next(iter(_LAYOUTS)))
    _LAYOUTS[sheet["sig"]] = sheet
    return sheet


def chosen(batch: dict) -> dict | None:
    """The teacher's word on the stack's uncoded pages: ``{"assignment_id", "class_id"}``, or None."""
    plain = batch.get("plain")
    return plain if isinstance(plain, dict) and plain.get("assignment_id") else None


def unread_note(p: dict) -> str | None:
    """What the teacher is told about a page with no code that was not read."""
    why = p.get("why")
    if why in NOTES:
        return NOTES[why].format(title=p.get("plain_title") or "this sheet")
    if why == "plain_sheet":
        return p.get("plain_note")
    return None


def place_stack(conn, batch: dict, stack, read: dict) -> dict[str, Any]:
    """Every page of ``read`` that has no code, placed on the sheet the teacher chose for the stack. A page that
    lines up becomes a ``matched`` page with the code ``PLAIN`` and its placement as ``plain``; any other keeps
    ``unreadable`` with why. What was placed is kept in ``scan_files.reading``, so it is done once a sheet.
    Sets and returns ``read["plain"]``: ``{"pages", "placed", "assignment_id", "class_id", "title", "info",
    "error"}``. No model, nothing stored but the placements."""
    from psycopg2.extras import Json

    loose = [p for p in read["pages"] if p["status"] == "unreadable" and p.get("why") == "no_code"]
    out: dict[str, Any] = {"pages": len(loose), "placed": 0}
    choice = chosen(batch)
    read["plain"] = out
    if not choice:
        asked = batch.get("plain") if isinstance(batch.get("plain"), dict) else {}
        if asked.get("made_error"):                        # the sheet could not be made from the stack (stack_blank)
            out["error"] = asked["made_error"]
        return out
    out.update(assignment_id=choice["assignment_id"], class_id=choice.get("class_id"))
    try:
        sheet = cached_layout(conn, choice["assignment_id"])
    except PlainUnavailable as exc:
        out["error"] = str(exc)
        for p in loose:
            p.update(why="plain_sheet", plain_note=str(exc))
        return out
    except Exception:  # noqa: BLE001 - the coded pages of the stack go on without these
        log.exception(f"[plain_pages] could not ready sheet {choice['assignment_id']}")
        out["error"] = "Lulia could not open that sheet. Try again in a few minutes."
        for p in loose:
            p.update(why="plain_sheet", plain_note=out["error"])
        return out
    stack.plain_sheet = sheet
    out["versions"] = [[sheet["assignment_id"], sheet["version"]]] + [[v["assignment_id"], v["version"]]
                                                                     for v in sheet.get("versions") or []]
    out.update(title=sheet["title"], info={
        "teacher_id": batch["teacher_id"], "assignment_id": sheet["assignment_id"], "version": sheet["version"],
        "class_id": choice.get("class_id"), "student_id": None, "pages": len(sheet["pages"]), "meta": {},
        "plain": True})
    dirty: set[int] = set()
    hint = expect = last = None
    for p in loose:
        if p["file"] != last:                                # another file may lie another way
            hint = expect = None
            last = p["file"]
        reading = stack.files[p["file"]].get("reading")
        if not isinstance(reading, dict):
            continue
        kept = reading.get("plain")
        if not (isinstance(kept, dict) and kept.get("sig") == sheet["sig"]):
            kept = reading["plain"] = {"sig": sheet["sig"], "pages": {}}
        got = kept["pages"].get(str(p["file_page"]))
        if got is None:
            try:
                got = place(stack.file(p["file"]).page(p["file_page"] - 1), sheet, hint, expect)
            except Exception:  # noqa: BLE001 - one odd page is held, never guessed
                log.exception("[plain_pages] a page could not be placed")
                got = {"status": "unreadable", "why": "plain_unsure"}
            kept["pages"][str(p["file_page"])] = got
            dirty.add(p["file"])
        if got["status"] == "matched":
            p.update(status="matched", code=PLAIN, page=got["page"], pages=got["pages"], plain=got)
            p.pop("why", None)
            hint, expect = got.get("hint"), got["page"] % got["pages"] + 1
            out["placed"] += 1
            if p["file"] < len(read.get("files") or []):
                info = read["files"][p["file"]]
                info["read"] += 1
                info["lined"] = info.get("lined", 0) + 1
        else:
            p.update(why=got.get("why") or "plain_unsure", plain_title=sheet["title"])
    for i in sorted(dirty):
        f = stack.files[i]
        if f.get("file_id"):
            cur = conn.cursor()
            cur.execute("UPDATE scan_files SET reading = %s WHERE file_id = %s::uuid", (Json(f["reading"]), f["file_id"]))
            conn.commit()
            cur.close()
    return out


def page_of(sheet: dict, n: int) -> dict:
    return sheet["pages"][n - 1]


# ---------------------------------------------------------------------------
# What the teacher can choose
# ---------------------------------------------------------------------------
def sheet_choices(conn, teacher_id: str, class_id: str | None, limit: int = 80) -> list[dict]:
    """The teacher's sheets a stack of uncoded copies may be, the class's own first, newest first, each with
    ``ready`` and, when it is not, why (``reason``)."""
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT a.assignment_id::text, a.teacher_id::text, a.class_id::text, a.title, a.status, a.version,
                  a.file_paths, a.output_template_id, a.questions, a.answer_key, a.content_json, a.key_corrections,
                  a.created_at,
                  (a.class_id = %(c)s::uuid OR EXISTS (SELECT 1 FROM sheet_codes k WHERE k.assignment_id = a.assignment_id
                                                       AND k.class_id = %(c)s::uuid)) AS in_class
           FROM assignments a
           WHERE a.teacher_id = %(t)s::uuid AND a.status IN ('complete', 'ready')
             AND NOT EXISTS (SELECT 1 FROM assignments n WHERE n.source_assignment_id = a.assignment_id
                             AND n.output_template_id IS NOT DISTINCT FROM a.output_template_id
                             AND n.status IN ('complete', 'ready'))
             AND COALESCE(a.output_template_id, '') <> ALL(%(skip)s)
           ORDER BY in_class DESC NULLS LAST, a.created_at DESC LIMIT %(n)s""",
        {"t": teacher_id, "c": class_id, "skip": list(sc.UNCODED_TEMPLATES), "n": limit},
    )
    out = []
    for r in cur.fetchall():
        row = dict(r)
        try:
            reason = why_not(row)
        except Exception:  # noqa: BLE001 - one odd row must not empty the list
            reason = "Lulia could not open this sheet."
        out.append({"assignment_id": row["assignment_id"], "title": row.get("title") or "Untitled sheet",
                    "class_id": row.get("class_id"), "in_class": bool(row.get("in_class")),
                    "own": row.get("output_template_id") == "own_sheet",
                    "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
                    "ready": reason is None, "reason": reason})
    cur.close()
    return out
