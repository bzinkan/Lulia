"""Read a scanned stack of coded sheets and grade it (Lulia Scan stage 1).

``process_batch(batch_id)`` is the whole job, and everything before the grading
call is deterministic: no model sees a page until it has been straightened and
the strip and the handwritten Name line have been painted white.

    file (PDF or image) -> one grey image a page
      -> read the scan code (whole page, then each corner enlarged, then rebuilt when part of it is missing)
      -> place the page from the code's corners, refine on the three corner marks
      -> redraw it upright at 150 dpi
      -> page 1 of a master copy: read the class-number bubbles
      -> blank the strip and the Name line
      -> group pages into one copy per student -> grade each copy once
      -> a student's earlier scan of the same sheet is replaced, not kept beside it

Geometry comes from ``sheet_codes``, which printed it.
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
from typing import Any

import numpy as np

from src.lms_agents.tools import sheet_codes as sc

log = logging.getLogger(__name__)

# What a teacher reads when a stack fails for a reason nobody wrote a sentence for. The exception itself goes to the log
# and to the summary's "detail", which no page prints (Phase 141).
STACK_FAILED = "Lulia could not read this stack. Try it again."

DPI = 150
K = DPI / 72.0                               # pixels a point on the redrawn page
OUT_W, OUT_H = round(sc.PAGE_W * K), round(sc.PAGE_H * K)
BLANK_INK = 0.004                            # under this share of dark pixels a page is blank


def scans_bucket() -> str:
    return os.environ.get("S3_BUCKET_SCANS", "lulia-scans")


# ---------------------------------------------------------------------------
# Files -> page images
# ---------------------------------------------------------------------------
class ScanFile:
    """One uploaded PDF or image, a page at a time: a class set is too many pages to hold at once."""

    def __init__(self, data: bytes, dpi: int = DPI):
        self.data, self.dpi, self.doc = data, dpi, None
        self.is_pdf = data[:5] == b"%PDF-"
        if self.is_pdf:
            import fitz
            self.doc = fitz.open(stream=data, filetype="pdf")

    def __len__(self) -> int:
        return len(self.doc) if self.doc is not None else 1

    def page(self, i: int):
        """Page ``i`` as one grey PIL image."""
        if self.doc is None:
            return _picture(self.data)
        import fitz
        from PIL import Image
        pix = self.doc[i].get_pixmap(dpi=self.dpi, colorspace=fitz.csGRAY)
        return Image.frombytes("L", (pix.width, pix.height), pix.samples)

    def close(self) -> None:
        if self.doc is not None:
            self.doc.close()


def page_images(data: bytes, dpi: int = DPI) -> list:
    """One grey PIL image per page of an uploaded PDF or image."""
    f = ScanFile(data, dpi)
    try:
        return [f.page(i) for i in range(len(f))]
    finally:
        f.close()


def _picture(data: bytes):
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img = img.convert("L")
    longest = max(img.size)
    if longest > 2600:                        # a phone photo: more pixels than the page needs
        f = 2600 / longest
        img = img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS)
    return img


# ---------------------------------------------------------------------------
# The code
# ---------------------------------------------------------------------------
def _quad(result, scale: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> list[tuple[float, float]]:
    p = result.position
    return [(c.x / scale + dx, c.y / scale + dy) for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]


def _barcodes(img):
    import zxingcpp
    return zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode)


def read_code(img, quick: bool = False) -> tuple[tuple[str, int, int], list[tuple[float, float]], tuple[float, float, float, float]] | None:
    """``((code, page, pages), quad, rect)`` or None. ``quad`` is the code's four corners
    in image pixels, in the code's own order (top-left, top-right, bottom-right,
    bottom-left), which is what tells us how the page lies; ``rect`` is where on the
    page that code was printed. ``quick`` reads only a whole code and does not go looking for a
    damaged one (the teacher said these are not Lulia sheets)."""
    from PIL import Image, ImageFilter
    for r in _barcodes(img):
        parsed = sc.parse_payload(r.text)
        if parsed:
            return parsed, _quad(r), sc.qr_rect_of(r.text)
    if quick:
        return None
    hit = rebuild_code(img)                                # a code with part of it missing
    if hit:
        return hit
    # Last try: a faint or blurred copy reads once its corner is enlarged and smoothed.
    w, h = img.size
    cw, ch = int(w * 0.36), int(h * 0.36)
    for x0, y0 in ((w - cw, 0), (0, 0), (w - cw, h - ch), (0, h - ch)):
        crop = img.crop((x0, y0, x0 + cw, y0 + ch))
        big = crop.resize((cw * 3, ch * 3), Image.LANCZOS).filter(ImageFilter.MedianFilter(5))
        for r in _barcodes(big):
            parsed = sc.parse_payload(r.text)
            if parsed:
                return parsed, _quad(r, 3.0, x0, y0), sc.qr_rect_of(r.text)
    return None


# ---------------------------------------------------------------------------
# A code with part of it missing (Phase 133)
#
# Every sheet printed before Phase 133 has its code's top row inside the 1/6 in a printer leaves
# blank, and no barcode reader finds a code whose corner squares have no top. Each corner square's
# 3x3 centre is further in, so the three centres place the grid; the parts of a code that are the
# same on every code are painted back, and the code's own error correction makes up the rest.
# ---------------------------------------------------------------------------
_N = sc.QR_MODULES


def _fixed_modules() -> np.ndarray:
    """1 dark, 0 light, -1 for the modules that carry the message (QR version 1)."""
    out = np.full((_N, _N), -1)
    for row, col in ((0, 0), (0, _N - 7), (_N - 7, 0)):
        for i in range(-1, 8):
            for j in range(-1, 8):
                y, x = row + i, col + j
                if 0 <= y < _N and 0 <= x < _N:
                    inside = 0 <= i <= 6 and 0 <= j <= 6
                    out[y, x] = int(inside and (i in (0, 6) or j in (0, 6) or (2 <= i <= 4 and 2 <= j <= 4)))
    for k in range(8, _N - 8):
        out[6, k] = out[k, 6] = 1 - k % 2
    out[_N - 8, 8] = 1
    return out


_FIXED = _fixed_modules()


class _Boxes:
    """Mean grey of many small boxes at once."""

    def __init__(self, arr: np.ndarray):
        self.h, self.w = arr.shape
        self.cum = np.pad(arr.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def mean(self, x, y, rx: float, ry: float | None = None):
        ry = rx if ry is None else ry
        x0 = np.clip(np.rint(x - rx).astype(int), 0, self.w - 1)
        x1 = np.maximum(np.clip(np.rint(x + rx).astype(int) + 1, 1, self.w), x0 + 1)
        y0 = np.clip(np.rint(y - ry).astype(int), 0, self.h - 1)
        y1 = np.maximum(np.clip(np.rint(y + ry).astype(int) + 1, 1, self.h), y0 + 1)
        c = self.cum
        return (c[y1, x1] - c[y0, x1] - c[y1, x0] + c[y0, x0]) / ((x1 - x0) * (y1 - y0))


def _corner_centres(arr: np.ndarray, boxes: _Boxes, m: float) -> list[tuple[float, float, float]]:
    """Where the 3x3 centre of a corner square may be: dark, a light ring round it, and dark again
    outside that on at least two sides. ``m`` is the module in pixels. ``(score, x, y)``, best first."""
    edge = int(2.6 * m) + 1
    inner = arr[edge:-edge, edge:-edge]
    if inner.size == 0:
        return []
    ys, xs = np.nonzero(inner < 170)
    if not len(ys):
        return []
    xs, ys = xs.astype(np.float64) + edge, ys.astype(np.float64) + edge
    centre = boxes.mean(xs, ys, 1.1 * m)
    ring = sum(boxes.mean(xs + dx * m, ys + dy * m, 0.35 * m)
               for dx in (-2, 0, 2) for dy in (-2, 0, 2) if dx or dy) / 8
    mid = (centre + ring) / 2
    sides = sum(((boxes.mean(xs + dx * m, ys + dy * m, 0.35 * m if dx else m, m if dx else 0.35 * m) < mid)
                 & (xs + dx * m > 0) & (xs + dx * m < boxes.w) & (ys + dy * m > 0) & (ys + dy * m < boxes.h)).astype(int)
                for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)))
    score = np.where((ring - centre > 70) & (sides >= 2), ring - centre + 12 * sides, 0.0)
    out: list[tuple[float, float, float]] = []
    while len(out) < 14:
        best = int(score.argmax())
        if score[best] <= 0:
            break
        near = (abs(xs - xs[best]) < 1.2 * m) & (abs(ys - ys[best]) < 1.2 * m)
        top = near & (score >= score[best] * 0.94)
        out.append((float(score[best]), float(xs[top].mean()), float(ys[top].mean())))
        score[(abs(xs - xs[best]) < 3 * m) & (abs(ys - ys[best]) < 3 * m)] = 0
    return out


def _decode_grid(grey: np.ndarray, cut: float) -> tuple[tuple[str, int, int], str] | None:
    from PIL import Image
    bits = (grey < cut).astype(np.uint8)
    bits[_FIXED >= 0] = _FIXED[_FIXED >= 0]
    clean = np.pad(np.kron(1 - bits, np.ones((8, 8), np.uint8)), 32, constant_values=1) * 255
    for r in _barcodes(Image.fromarray(clean.astype(np.uint8))):
        parsed = sc.parse_payload(r.text)
        if parsed:
            return parsed, r.text
    return None


def _read_from_centres(boxes: _Boxes, tl, tr, bl):
    """The code whose three corner squares are centred here, or None."""
    a = _fit([(3.5, 3.5), (_N - 3.5, 3.5), (3.5, _N - 3.5)], [tl, tr, bl])
    m = float(np.hypot(a[0, 0], a[1, 0]))
    rows, cols = np.mgrid[0:_N, 0:_N] + 0.5
    for dx, dy in ((0, 0), (0.3, 0), (-0.3, 0), (0, 0.3), (0, -0.3)):
        x = a[0, 0] * (cols + dx) + a[0, 1] * (rows + dy) + a[0, 2]
        y = a[1, 0] * (cols + dx) + a[1, 1] * (rows + dy) + a[1, 2]
        grey = boxes.mean(x, y, 0.25 * m)
        dark, light = np.median(grey[_FIXED == 1]), np.median(grey[_FIXED == 0])
        if light - dark < 50:
            continue
        for share in (0.5, 0.38, 0.62):
            hit = _decode_grid(grey, dark + (light - dark) * share)
            if hit:
                parsed, text = hit
                quad = [_apply(a, p) for p in ((0, 0), (_N, 0), (_N, _N), (0, _N))]
                return parsed, quad, sc.qr_rect_of(text)
    return None


def rebuild_code(img):
    """Read a code that is not whole (its edge was never printed, or is torn or covered), in any
    corner and whichever way up. The same answer as ``read_code``, or None."""
    w, h = img.size
    base = min(w, h) / sc.PAGE_W * (sc.QR_SIZE / (_N + 2 * sc.QR_BORDER))
    if base < 1.8:                                         # too few pixels for a module to be told from its neighbour
        return None
    cw, ch = int(w * 0.30), int(h * 0.30)
    for x0, y0 in ((w - cw, 0), (0, h - ch), (0, 0), (w - cw, h - ch)):
        arr = np.asarray(img.crop((x0, y0, x0 + cw, y0 + ch)))
        if float((arr < 150).mean()) < 0.006:
            continue
        boxes = _Boxes(arr)
        for scale in (1.0, 0.94, 1.06, 0.88):
            m = base * scale
            found = _corner_centres(arr, boxes, m)
            tries = []
            for sa, *a in found:
                for sb, *b in found:
                    for sd, *d in found:
                        if a == b or a == d or b == d:
                            continue
                        u, v = (b[0] - a[0], b[1] - a[1]), (d[0] - a[0], d[1] - a[1])
                        lu, lv = float(np.hypot(*u)), float(np.hypot(*v))
                        if abs(lu / m - 14) > 2 or abs(lv / m - 14) > 2 or abs(u[0] * v[0] + u[1] * v[1]) > 0.14 * lu * lv:
                            continue
                        if u[0] * v[1] - u[1] * v[0] > 0:      # top-right is clockwise of bottom-left
                            tries.append((sa + sb + sd, a, b, d))
            for _, a, b, d in sorted(tries, key=lambda t: -t[0])[:4]:
                hit = _read_from_centres(boxes, a, b, d)
                if hit:
                    parsed, quad, rect = hit
                    return parsed, [(x + x0, y + y0) for x, y in quad], rect
    return None


def looks_like_lulia(img) -> bool:
    """Two or more of the corner marks are on the page, whichever way up: it is a Lulia page whose
    code cannot be read, not somebody else's sheet."""
    for turn in (0, 180, 90, 270):
        page = img.rotate(turn, expand=True) if turn else img
        k = page.width / sc.PAGE_W
        arr = np.asarray(page)
        boxes = _Boxes(arr)
        seen = 0
        for cx, cy in sc.MARK_CENTRES:
            ys, xs = np.mgrid[int((cy - 16) * k):int((cy + 16) * k), int((cx - 16) * k):int((cx + 16) * k)]
            half = sc.MARK / 2 * k
            inside = boxes.mean(xs, ys, half * 0.8)
            around = sum(boxes.mean(xs + dx * half, ys + dy * half, half * 0.3) for dx in (-1.8, 0, 1.8) for dy in (-1.8, 0, 1.8)
                         if dx or dy) / 8
            seen += bool(((around - inside) > 90).any())
        if seen >= 2:
            return True
    return False


# ---------------------------------------------------------------------------
# Placing the page
# ---------------------------------------------------------------------------
def _qr_corners_pt(rect=None) -> list[tuple[float, float]]:
    """The printed code's symbol corners (without its quiet zone), in page points."""
    x0, y0, x1, y1 = rect or sc.QR_RECT
    inset = (x1 - x0) * sc.QR_BORDER / (sc.QR_MODULES + 2 * sc.QR_BORDER)
    return [(x0 + inset, y0 + inset), (x1 - inset, y0 + inset), (x1 - inset, y1 - inset), (x0 + inset, y1 - inset)]


def _fit(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> np.ndarray:
    """Least-squares affine taking page points to image pixels: a 2x3 matrix."""
    a = np.array([[x, y, 1.0] for x, y in src])
    b = np.array(dst)
    m, *_ = np.linalg.lstsq(a, b, rcond=None)
    return m.T


def _apply(m: np.ndarray, pt: tuple[float, float]) -> tuple[float, float]:
    x, y = pt
    return (float(m[0, 0] * x + m[0, 1] * y + m[0, 2]), float(m[1, 0] * x + m[1, 1] * y + m[1, 2]))


def _mark_candidates(arr: np.ndarray, centre: tuple[float, float], px_per_pt: float) -> list[tuple[float, float]]:
    """Where a corner mark may be near ``centre``, best first: a dark square of the mark's own size with
    light round it. A copier may print a mark as a pale pattern of dots, paler than the student's printed
    name beside it, so more than one place is returned and ``place_page`` takes the one that fits (Phase 133)."""
    reach = int(round(26 * px_per_pt))                     # search 0.36 in either way
    cx, cy = int(round(centre[0])), int(round(centre[1]))
    x0, y0 = max(0, cx - reach), max(0, cy - reach)
    x1, y1 = min(arr.shape[1], cx + reach), min(arr.shape[0], cy + reach)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return []
    win = arr[y0:y1, x0:x1].astype(np.float64)
    boxes = _Boxes(win)
    half = sc.MARK / 2 * px_per_pt
    edge = int(half * 0.6)
    ys, xs = np.mgrid[edge:win.shape[0] - edge, edge:win.shape[1] - edge]
    inside = boxes.mean(xs, ys, half * 0.85)
    around = sum(np.where((xs + dx < 0) | (xs + dx >= boxes.w) | (ys + dy < 0) | (ys + dy >= boxes.h), 255.0,
                          boxes.mean(xs + dx, ys + dy, half * 0.25))
                 for dx in (-1.6 * half, 0, 1.6 * half) for dy in (-1.6 * half, 0, 1.6 * half) if dx or dy) / 8
    score = around - inside
    out: list[tuple[float, float]] = []
    r = int(round(half * 1.25))
    while len(out) < 5:
        at = np.unravel_index(int(score.argmax()), score.shape)
        if score[at] < 22:                                 # nothing like a mark
            break
        bx, by = int(xs[at]), int(ys[at])
        ax, ay = max(0, bx - r), max(0, by - r)
        part = win[ay:by + r + 1, ax:bx + r + 1]
        ink = np.clip(255.0 - part - 40, 0, None)
        if ink.any():
            yy, xx = np.mgrid[0:part.shape[0], 0:part.shape[1]]
            out.append((x0 + ax + float((xx * ink).sum() / ink.sum()), y0 + ay + float((yy * ink).sum() / ink.sum())))
        score[max(0, at[0] - 2 * r):at[0] + 2 * r + 1, max(0, at[1] - 2 * r):at[1] + 2 * r + 1] = -1    # not its own edge
    return out


def _bent(m: np.ndarray) -> float:
    """How far an affine is from a page that only moved, turned and changed size: 0 when not at all."""
    sx, sy = float(np.hypot(m[0, 0], m[1, 0])), float(np.hypot(m[0, 1], m[1, 1]))
    if min(sx, sy) <= 0:
        return 9.0
    return abs(sx / sy - 1) + abs(float(m[0, 0] * m[0, 1] + m[1, 0] * m[1, 1]) / (sx * sy))


AGREE = 4.0                                  # points: how far the code may be from where the marks say it is (2 on real scans)
BENT = 0.03                                  # a printer and a scanner stretch a page this much between them (0.017 on real scans)


def place_page(img, quad: list[tuple[float, float]], rect=None) -> tuple[np.ndarray, int]:
    """The affine from page points to image pixels, and how many corner marks agreed.

    A place is taken for a mark only when it fits: with the other marks, with the code, and with a page
    that was moved, turned and resized but not bent. A wrong mark would shift the boxes that cover names."""
    import itertools

    corners = _qr_corners_pt(rect)
    first = _fit(corners, quad)
    px_per_pt = float(np.hypot(first[0, 0], first[1, 0]))
    arr = np.asarray(img)
    found = [_mark_candidates(arr, _apply(first, centre), px_per_pt) for centre in sc.MARK_CENTRES]
    middle, seen = tuple(np.mean(corners, axis=0)), tuple(np.mean(quad, axis=0))

    def fitted(marks: list[tuple[int, tuple[float, float]]]) -> np.ndarray:
        """Three marks place a page by themselves; with fewer, the code makes up the number."""
        src, dst = [sc.MARK_CENTRES[i] for i, _ in marks], [at for _, at in marks]
        if len(marks) == 2:
            src, dst = [*src, middle], [*dst, seen]
        elif len(marks) == 1:                              # a far mark outweighs a code corner
            src, dst = [*corners, *src * 4], [*quad, *dst * 4]
        return _fit(src, dst)

    def off(m: np.ndarray, marks: int) -> float:
        """How far the code is from where the affine puts it, in points."""
        at, to = ([middle], [seen]) if marks == 3 else (corners, quad)
        return max(float(np.hypot(*np.subtract(_apply(m, a), b))) for a, b in zip(at, to)) / px_per_pt

    for count in (3, 2, 1):
        best = None
        for which in itertools.combinations(range(3), count):
            for picks in itertools.product(*(range(len(found[i])) for i in which)):
                marks = [(i, found[i][k]) for i, k in zip(which, picks)]
                m = fitted(marks)
                bent, miss = _bent(m), off(m, count)
                if bent <= BENT and miss <= AGREE:
                    cost = 2 * sum(picks) + miss / AGREE + bent / BENT      # the best places that fit, then the closest fit
                    if best is None or cost < best[0]:
                        best = (cost, m)
        if best:
            return best[1], count
    return first, 0


def redraw(img, m: np.ndarray, dpi: int = DPI):
    """The page upright at ``dpi``, whatever way it went through the scanner."""
    from PIL import Image
    scale = dpi / 72.0
    k = 1.0 / scale
    data = (m[0, 0] * k, m[0, 1] * k, m[0, 2], m[1, 0] * k, m[1, 1] * k, m[1, 2])
    size = (round(sc.PAGE_W * scale), round(sc.PAGE_H * scale))
    return img.transform(size, Image.AFFINE, data, resample=Image.BICUBIC, fillcolor=255)


# ---------------------------------------------------------------------------
# Reading and blanking the upright page
# ---------------------------------------------------------------------------
def _bubble_ink(arr: np.ndarray, cx: float, cy: float) -> float:
    r = sc.BUBBLE_R * K * 0.62
    x0, x1 = int(cx * K - r), int(cx * K + r) + 1
    y0, y1 = int(cy * K - r), int(cy * K + r) + 1
    win = arr[max(0, y0):y1, max(0, x0):x1].astype(np.float32)
    return float((255.0 - win).mean() / 255.0) if win.size else 0.0


def read_class_number(page) -> int | None:
    """The two-digit number bubbled on a master copy, or None when it is not clear.
    An empty tens row reads as 0, so a student numbered 7 fills one bubble."""
    arr = np.asarray(page)
    digits: list[int | None] = []
    for row, cy in enumerate(sc.BUBBLE_ROWS_Y):
        ink = [_bubble_ink(arr, sc.BUBBLE_X0 + d * sc.BUBBLE_STEP, cy) for d in range(10)]
        # Measured against the row's empty bubbles, so a dark photocopy reads the same.
        empty = sorted(ink)[4]
        ink = [value - empty for value in ink]
        order = sorted(range(10), key=lambda d: -ink[d])
        best, second = ink[order[0]], ink[order[1]]
        if best >= 0.30 and best - second >= 0.14:
            digits.append(order[0])
        elif row == 0 and best < 0.08:          # a faint mark is unknown, or #17 would file as #7
            digits.append(0)
        else:
            digits.append(None)
    if digits[0] is None or digits[1] is None:
        return None
    return digits[0] * 10 + digits[1]


def blank_private(page, names, page_no: int, dpi: int = DPI):
    """White out what could name the student: the strip, and every Name line on the page.
    ``names`` is ``{"1": [rect, ...], "2": ...}`` in stamped-page points, or page 1's one rect."""
    from PIL import ImageDraw
    scale = dpi / 72.0
    out = page.copy()
    draw = ImageDraw.Draw(out)
    draw.rectangle([0, 0, out.width, round(sc.STRIP * scale)], fill=255)
    for rect in sc.QR_RECTS.values():                      # a code reaches a little under the strip
        draw.rectangle([v * scale for v in rect], fill=255)
    if isinstance(names, dict):
        rects = names.get(str(page_no)) or []
    else:
        rects = [names] if names and page_no == 1 else []
    for rect in rects:
        if len(rect) == 4:
            x0, y0, x1, y1 = (v * scale for v in rect)
            draw.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], fill=255)
    return out


def cover(stored: bytes, names, page_no: int) -> bytes:
    """A page stored by an earlier scan, covered again before it is read: that scan may have
    covered only page 1 (Phase 128)."""
    from PIL import Image
    return jpeg(blank_private(Image.open(io.BytesIO(stored)).convert("L"), names, page_no))


HELD_NAMES = ("Lulia does not know every place a name is written on this sheet, so this page was not read. "
              "Open the sheet, show Lulia each place, then scan it again.")
HELD_CHECK = ("Lulia could not check where names are written on this sheet, so this page was not read. "
              "Scan it again in a few minutes.")


def held_note(info: dict, known: dict[str, Any]) -> str:
    return HELD_NAMES if known.get(info.get("assignment_id"), (False, None))[0] else HELD_CHECK


def names_to_cover(conn, info: dict, known: dict[str, Any]) -> dict | None:
    """What to cover on every page of a copy: its Name lines, and the blank top of each page, where
    a child also writes a name. None when nobody can say where its Name lines are, and the copy is
    held. ``known`` keeps what was found for the rest of the stack."""
    from src.lms_agents.tools.own_sheets import names_on_scan

    names = _name_boxes(conn, info, known, names_on_scan)
    if names is None:
        return None
    aid, tops = info["assignment_id"], (info.get("meta") or {}).get("tops")
    if not isinstance(tops, dict):                           # printed before the blank tops were measured
        if f"tops {aid}" not in known:
            known[f"tops {aid}"] = sc.tops_of_stored_sheet(conn, aid)
        tops = known[f"tops {aid}"]
    return {p: [*names.get(p, []), *([[0, 0, sc.PAGE_W, tops[p]]] if p in tops else [])] for p in {*names, *tops}}


def _name_boxes(conn, info: dict, known: dict[str, Any], names_on_scan) -> dict | None:
    """The Name lines alone."""
    aid, meta = info["assignment_id"], info.get("meta") or {}
    printed = meta.get("name_rects")
    if not isinstance(printed, dict):
        printed = {"1": [meta["name_rect"]]} if meta.get("name_rect") else {}
    if aid not in known:
        known[aid] = names_on_scan(conn, aid)
    own, now = known[aid]
    if own:                                              # the teacher's latest word, beside what it printed with
        return None if now is None else {p: [*printed.get(p, []), *now.get(p, [])] for p in {*printed, *now}}
    if isinstance(meta.get("name_rects"), dict) or info.get("pages") == 1:
        return printed
    if f"made {aid}" not in known:                       # printed before every page was looked at
        known[f"made {aid}"] = sc.names_of_stored_sheet(conn, aid)
    return known[f"made {aid}"]


def ink_share(img) -> float:
    arr = np.asarray(img)
    h, w = arr.shape
    inner = arr[int(h * 0.04):int(h * 0.96), int(w * 0.04):int(w * 0.96)]
    return float((inner < 140).mean()) if inner.size else 0.0


def jpeg(img, quality: int = 82) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def locate_page(img, quick: bool = False) -> dict[str, Any]:
    """Everything code can tell about one scanned page (no database, no model), small enough to keep.

    ``{"status": "matched", "code", "page", "pages", "m", "marks"}`` with ``m`` the affine that
    ``redraw`` takes, or status ``blank`` / ``unreadable`` (``why``: ``damaged`` for a Lulia page
    whose code cannot be read, ``no_code`` for any other page).

    ``quick`` is for a stack the teacher said is not Lulia sheets: a whole code is still read, since that
    costs next to nothing, but a page without one is not searched for a damaged code or for Lulia's
    corner marks. Those three searches are nearly all of the time a page with no code takes.
    """
    hit = read_code(img, quick)
    if not hit:
        if not quick and looks_like_lulia(img):            # even with next to nothing on it: it is not a blank back
            return {"status": "unreadable", "why": "damaged"}
        return {"status": "blank"} if ink_share(img) < BLANK_INK else {"status": "unreadable", "why": "no_code"}
    (code, page, pages), quad, rect = hit
    m, marks = place_page(img, quad, rect)
    return {"status": "matched", "code": code, "page": page, "pages": pages, "m": m.tolist(), "marks": marks}


def read_page(img, dpi: int = DPI) -> dict[str, Any]:
    """``locate_page`` with the page itself redrawn upright as ``upright``."""
    page = locate_page(img)
    if page["status"] == "matched":
        page["upright"] = redraw(img, np.array(page["m"]), dpi)
    return page


# ---------------------------------------------------------------------------
# Pages -> one copy per student
# ---------------------------------------------------------------------------
def _place(p: dict) -> int:
    return p["order"] if p.get("order") is not None else p["seq"]


def _unpaired_runs(pages: list[dict], codes: dict[str, dict]) -> set[int]:
    """``seq`` of master-copy pages in a run of 2+ fronts directly followed by 2+
    later pages of the same code: every back would land on the wrong child."""
    by_code: dict[str, list[dict]] = {}
    for p in sorted(pages, key=_place):
        if not codes[p["code"]].get("student_id"):
            by_code.setdefault(p["code"], []).append(p)
    held: set[int] = set()
    for run in by_code.values():
        i = 0
        while i < len(run):
            if run[i]["page"] != 1:
                i += 1
                continue
            fronts_end = i
            while fronts_end < len(run) and run[fronts_end]["page"] == 1:
                fronts_end += 1
            backs_end = fronts_end
            while backs_end < len(run) and run[backs_end]["page"] != 1:
                backs_end += 1
            if fronts_end - i >= 2 and backs_end - fronts_end >= 2:
                held.update(p["seq"] for p in run[i:backs_end])
            i = max(backs_end, i + 1)
    return held


def group_pages(pages: list[dict], codes: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Sort matched pages into copies. Pure: ``pages`` are dicts with ``seq``,
    ``code``, ``page``, ``pages`` and (page 1 of a master) ``class_number``; ``order``
    is its place in the pile when that is not the order it was scanned in, and
    ``part`` the PDF it came in. ``codes`` is ``sheet_codes.lookup_codes``.

    A personal code is one student's copy wherever its pages lie in the stack.
    A master code is shared by the class, so its later pages belong to the page 1
    scanned just before them in the same PDF; pages that arrive before any page 1 wait for the
    next one. A run of fronts followed by a run of backs of one master (a one-sided
    scanner) cannot be paired safely, so those pages are held, never guessed.
    Returns ``(copies, leftovers)``: a copy is
    ``{"code", "assignment_id", "student_id", "class_number", "pages": {n: page}}``,
    a leftover is a page with a ``status`` of ``duplicate``, ``orphan`` or
    ``needs_pairing``.
    """
    copies: list[dict] = []
    leftovers: list[dict] = []
    personal: dict[str, dict] = {}
    open_master: dict[str, dict] = {}
    waiting: dict[str, list[dict]] = {}
    held = _unpaired_runs(pages, codes)
    part = None
    for p in sorted(pages, key=_place):
        info = codes[p["code"]]
        if p.get("part") != part:            # another PDF: the copy open at the end of the last one is closed
            part = p.get("part")
            open_master.clear()
            for rest in waiting.values():
                leftovers += [{**early, "status": "orphan"} for early in rest]
            waiting.clear()
        if p["seq"] in held:
            leftovers.append({**p, "status": "needs_pairing"})
            continue
        if info.get("student_id"):
            copy = personal.get(p["code"])
            if copy is None:
                copy = {"code": p["code"], "assignment_id": info["assignment_id"],
                        "student_id": info["student_id"], "class_number": None, "pages": {}}
                personal[p["code"]] = copy
                copies.append(copy)
            if p["page"] in copy["pages"]:
                leftovers.append({**p, "status": "duplicate"})
            else:
                copy["pages"][p["page"]] = p
            continue
        if p["page"] == 1:
            copy = {"code": p["code"], "assignment_id": info["assignment_id"], "student_id": None,
                    "class_number": p.get("class_number"), "pages": {1: p}}
            copies.append(copy)
            open_master[p["code"]] = copy
            for early in waiting.pop(p["code"], []):
                if early["page"] in copy["pages"]:
                    leftovers.append({**early, "status": "orphan"})
                else:
                    copy["pages"][early["page"]] = early
            continue
        copy = open_master.get(p["code"])
        if copy is not None and p["page"] not in copy["pages"]:
            copy["pages"][p["page"]] = p
        else:
            waiting.setdefault(p["code"], []).append(p)
    for rest in waiting.values():
        leftovers += [{**p, "status": "orphan"} for p in rest]
    return copies, leftovers


# ---------------------------------------------------------------------------
# The job
# ---------------------------------------------------------------------------
def _list_is_stale(cur, batch_id: str) -> None:
    """New papers: Lulia's list reads the classes again on the next open."""
    cur.execute("UPDATE teachers t SET lulia_checked_at = NULL FROM scan_batches b "
                "WHERE b.batch_id = %s::uuid AND t.teacher_id = b.teacher_id", (batch_id,))


def _set_status(conn, batch_id: str, status: str, summary: dict | None = None) -> None:
    from psycopg2.extras import Json
    cur = conn.cursor()
    if summary is None:
        cur.execute("UPDATE scan_batches SET status = %s WHERE batch_id = %s::uuid", (status, batch_id))
    else:
        cur.execute("UPDATE scan_batches SET status = %s, summary = %s, completed_at = NOW(), checked = NULL "
                    "WHERE batch_id = %s::uuid", (status, Json(summary), batch_id))
    _list_is_stale(cur, batch_id)
    conn.commit()
    cur.close()


def _title(conn, assignment_id: str) -> str:
    cur = conn.cursor()
    cur.execute("SELECT title FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
    row = cur.fetchone()
    cur.close()
    return ((row[0] if row else None) or "another sheet")[:80]


def _look_at_own_sheets(conn, codes: dict[str, dict], teacher_id: str) -> bool:
    """Sheets the teacher uploaded before Phase 128, looked at before any page of them is read."""
    from src.lms_agents.tools.own_sheets import ensure_looked
    changed = False
    for assignment_id in sorted({i["assignment_id"] for i in codes.values() if i["teacher_id"] == teacher_id}):
        changed = ensure_looked(conn, assignment_id) or changed
    return changed


def _insert_page(conn, batch_id: str, seq: int, **f) -> None:
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO scan_pages (batch_id, seq, code, page_number, page_count, assignment_id, student_id, "
        "class_number, status, note, storage_key, submission_id, file_id, file_page, name_key) "
        "VALUES (%s::uuid, %s, %s, %s, %s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s::uuid, %s::uuid, %s, %s)",
        (batch_id, seq, f.get("code"), f.get("page"), f.get("pages"), f.get("assignment_id"), f.get("student_id"),
         f.get("class_number"), f.get("status", "matched"), f.get("note"), f.get("storage_key"),
         f.get("submission_id"), f.get("file_id"), f.get("file_page"), f.get("name_key")),
    )
    cur.close()


# ---------------------------------------------------------------------------
# Reading a stack: no model, nothing graded
# ---------------------------------------------------------------------------
READING = 2                                  # of what is kept in scan_files.reading; raise it to read files again
LOW_DPI = 150                                # under this a scanned page is too coarse for handwriting


def how_scanned(doc) -> dict[str, int]:
    """How a PDF's pages were scanned, from the picture on each page: ``{"scanned", "black_white", "low_dpi"}``
    page counts. A copier set to black and white saves one bit a pixel, and light pencil breaks up into dots
    (Brian's first stack, 2026-12-01). A page made by a program has no picture and is not counted."""
    scanned = black_white = low = 0
    for page in doc:
        pictures = page.get_images(full=True)
        if not pictures:
            continue
        biggest = max(pictures, key=lambda p: p[2] * p[3])
        short_side = min(page.rect.width, page.rect.height) / 72 or 1
        scanned += 1
        black_white += biggest[4] == 1
        low += min(biggest[2], biggest[3]) / short_side < LOW_DPI
    return {"scanned": scanned, "black_white": black_white, "low_dpi": low}
NOTES = {
    "no_code": "There is no Lulia code on this page. It may be another sheet, or a copy printed without codes.",
    "damaged": "This is a Lulia page, but its code could not be read. It may be covered, torn or cut off.",
    "duplicate": "This page was scanned twice.",
    "needs_pairing": "These copies have no names and were scanned one side at a time, so Lulia cannot tell whose back "
                     "is whose until you say how the second side was scanned.",
    "orphan": "This page could not be matched to a student's first page.",
}


class Stack:
    """The files of one batch, fetched when a page of them is wanted."""

    def __init__(self, files: list[dict], storage):
        self.files, self.storage = files, storage
        self._open: dict[int, ScanFile] = {}
        self.plain_sheet: dict | None = None             # the sheet its pages with no code are (plain_pages)

    def bytes_of(self, i: int) -> bytes:
        buf = io.BytesIO()
        self.storage.get_to_fileobj(scans_bucket(), self.files[i]["storage_key"], buf)
        return buf.getvalue()

    def file(self, i: int, data: bytes | None = None) -> ScanFile:
        if i not in self._open:
            while len(self._open) >= 4:
                self._open.pop(next(iter(self._open))).close()
            self._open[i] = ScanFile(self.bytes_of(i) if data is None else data)
        return self._open[i]

    def upright(self, p: dict):
        """A matched page redrawn upright."""
        img = self.file(p["file"]).page(p["file_page"] - 1)
        if p.get("plain"):
            from src.lms_agents.tools import plain_pages
            return plain_pages.upright(img, p["plain"], plain_pages.page_of(self.plain_sheet, p["page"]))
        return redraw(img, np.array(p["m"]))

    def close(self) -> None:
        for f in self._open.values():
            f.close()
        self._open.clear()


def _read_file(stack: Stack, i: int, beat, quick=None) -> dict:
    """What is on every page of one file: ``{"v", "sha", "pdf", "pages": [...]}``, or ``error``.

    ``quick`` is asked before each page whether the teacher has said these are not Lulia sheets (they may say
    so while the file is being read); from then on a page is given the quick look only. A file with a page
    that got only the quick look and no code is kept with ``quick``, so it is read in full if they take it back."""
    data = stack.bytes_of(i)
    out: dict[str, Any] = {"v": READING, "sha": hashlib.sha256(data).hexdigest(), "pages": []}
    fast = False
    try:
        f = stack.file(i, data)
        out["pdf"] = f.is_pdf
        if f.is_pdf:
            out["scan"] = how_scanned(f.doc)
        for n in range(len(f)):
            if n % 10 == 9:
                beat()
            fast = fast or bool(quick and quick())
            img = f.page(n)
            page = locate_page(img, quick=fast)
            if fast and page["status"] != "matched":
                out["quick"] = True
            if page["status"] == "matched" and page["page"] == 1:
                page["class_number"] = read_class_number(redraw(img, np.array(page["m"])))
            out["pages"].append(page)
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the stack
        out["error"] = str(exc)[:160]
        out["pages"] = []
    return out


def said_no_codes(conn, batch_id: str) -> bool:
    """Has the teacher said this stack is not Lulia sheets? Asked afresh each time: they may say so, or take it
    back, while the stack is being read."""
    cur = conn.cursor()
    try:
        cur.execute("SELECT COALESCE(no_codes, false) FROM scan_batches WHERE batch_id = %s::uuid", (batch_id,))
        row = cur.fetchone()
        return bool(row and row[0])
    finally:
        cur.close()


def read_stack(conn, batch_id: str, stack: Stack) -> dict:
    """Every page of every file in order. A file read before is not read again, and the same file
    sent twice counts once. ``{"pages": [...], "files": [...], "duplicate_files": n}``.

    A file that was given only the quick look (the teacher said the stack is not Lulia sheets) is read
    again in full once they take that back, because a damaged Lulia code was never looked for on it."""
    from psycopg2.extras import Json

    pages: list[dict] = []
    files: list[dict] = []
    seen: set[str] = set()
    quick = lambda: said_no_codes(conn, batch_id)          # noqa: E731 - asked per page, never kept
    for i, f in enumerate(stack.files):
        _beat(conn, batch_id)
        reading = f.get("reading")
        kept = isinstance(reading, dict) and reading.get("v") == READING
        if kept and reading.get("quick") and not quick():
            kept = False
        if not kept:
            reading = _read_file(stack, i, lambda: _beat(conn, batch_id), quick)
            f["reading"] = reading
            if f.get("file_id"):
                cur = conn.cursor()
                cur.execute("UPDATE scan_files SET reading = %s WHERE file_id = %s::uuid", (Json(reading), f["file_id"]))
                conn.commit()
                cur.close()
        scan = reading.get("scan") or {}
        info = {"file_id": f.get("file_id"), "filename": f.get("filename"), "pages": len(reading["pages"]),
                "read": sum(p["status"] == "matched" for p in reading["pages"]),
                "blank": sum(p["status"] == "blank" for p in reading["pages"]),
                "error": reading.get("error"), "duplicate": reading["sha"] in seen,
                # most of its pages: one odd page (a colour page in a black-and-white stack) says nothing
                "black_white": scan.get("black_white", 0) * 2 > scan.get("scanned", 0) > 0,
                "low_dpi": scan.get("low_dpi", 0) * 2 > scan.get("scanned", 0) > 0}
        files.append(info)
        if info["duplicate"]:
            continue
        seen.add(reading["sha"])
        found = reading["pages"] or [{"status": "unreadable", "why": "file"}] if reading.get("error") else reading["pages"]
        for n, page in enumerate(found, 1):
            pages.append({**page, "seq": len(pages) + 1, "file": i, "file_id": f.get("file_id"), "file_page": n,
                          "filename": f.get("filename"), "part": i if reading.get("pdf") else None,
                          "error": reading.get("error")})
    return {"pages": pages, "files": files, "duplicate_files": sum(f["duplicate"] for f in files)}


def read_and_place(conn, batch: dict, stack: Stack) -> dict:
    """``read_stack``, then the pages with no code placed on the sheet the teacher said they are
    (``plain_pages.place_stack``, kept as ``read["plain"]``). Needs the stack's files open."""
    from src.lms_agents.tools import plain_pages
    read = read_stack(conn, batch["batch_id"], stack)
    plain_pages.place_stack(conn, batch, stack, read)
    return read


def sort_stack(conn, batch: dict, pages: list[dict], plain: dict | None = None) -> dict:
    """Which pages are whose: ``{"codes", "copies", "problems", "offers", "sides"}``. A problem is a page
    with the ``status``, ``note`` and ``assignment_id`` it is kept with. Nothing is stored or graded.
    ``plain`` is ``read["plain"]``: the sheet the pages with no code were placed on."""
    from src.lms_agents.tools import plain_pages, scan_sides

    problems: list[dict] = []

    def problem(p, status, note, **more):
        problems.append({**p, "status": status, "note": note, "assignment_id": None, **more})

    read = []
    for p in pages:
        if p["status"] == "matched":
            read.append(p)
        elif p["status"] == "blank":
            problem(p, "blank", None)
        else:
            problem(p, "unreadable", f"Could not open {p.get('filename')}: {p['error']}"[:200] if p.get("why") == "file"
                    else plain_pages.unread_note(p) or NOTES[p.get("why") or "no_code"])

    def lookup():
        found = sc.lookup_codes(conn, [p["code"] for p in read if p["code"] != plain_pages.PLAIN])
        if (plain or {}).get("info"):
            found[plain_pages.PLAIN] = plain["info"]
        return found

    codes = lookup()
    if _look_at_own_sheets(conn, codes, batch["teacher_id"]):      # copies printed sideways are marked now
        codes = lookup()
    known: list[dict] = []
    for p in read:
        info = codes.get(p["code"])
        # A code another teacher printed is treated exactly like a code that does not exist.
        if not info or info["teacher_id"] != batch["teacher_id"]:
            problem(p, "unknown_code", "This code is not one of your sheets.")
            continue
        # Printed sideways before Phase 128, so nobody can say where its Name line is. It is held:
        # never kept as a picture, never sent to a model.
        if (info.get("meta") or {}).get("turned"):
            problem(p, "unknown_code",
                    f"This copy of {_title(conn, info['assignment_id'])} was printed sideways, so Lulia cannot "
                    "tell where the name is. It was not read. Print the sheet again and scan the new copies.",
                    assignment_id=info["assignment_id"])
            continue
        # The teacher said which sheet this stack is: a page of another sheet is held, not graded.
        if batch.get("assignment_id") and info["assignment_id"] != batch["assignment_id"]:
            problem(p, "wrong_assignment", f"This page is from a different sheet ({_title(conn, info['assignment_id'])}). "
                    "It was not graded.", assignment_id=info["assignment_id"])
            continue
        if info.get("student_id"):
            p["class_number"] = None
        known.append(p)

    def unnamed(code):
        return not codes[code].get("student_id")

    copies, leftovers = group_pages(known, codes)
    offers: list[str] = []
    sides = None
    if any(unnamed(p["code"]) for p in leftovers if p["status"] != "duplicate") \
            or any(unnamed(c["code"]) and len(c["pages"]) < max(p["pages"] for p in c["pages"].values()) for c in copies):
        offers = scan_sides.offers(pages, codes)
        sides = batch.get("sides") if batch.get("sides") in offers else scan_sides.proved(pages, codes)
        if sides:
            scan_sides.pair(pages, sides)
            copies, leftovers = group_pages(known, codes)
        elif offers:                                        # nobody has said yet: none of them is guessed
            copies = [c for c in copies if not unnamed(c["code"])]
            leftovers = [p for p in leftovers if not unnamed(p["code"])] \
                + [{**p, "status": "needs_pairing"} for p in known if unnamed(p["code"])]
    for p in leftovers:
        problem(p, p["status"], NOTES[p["status"]], assignment_id=codes[p["code"]]["assignment_id"])
    if len((plain or {}).get("versions") or []) > 1:
        # Printed without codes, then the sheet was changed: each copy is marked against the version it shows.
        kept = []
        for c in copies:
            if c["code"] == plain_pages.PLAIN:
                version = plain_pages.version_of(c, plain["versions"])
                if version is None:
                    for p in c["pages"].values():
                        problem(p, "unreadable", plain_pages.NOTES["plain_mixed"].format(title=plain.get("title") or "this sheet"))
                    continue
                if version[0] != c["assignment_id"]:
                    c.update(assignment_id=version[0], earlier=version[1])
            kept.append(c)
        copies = kept
    return {"codes": codes, "copies": copies, "problems": problems, "offers": offers, "sides": sides}


# ---------------------------------------------------------------------------
# A copy that was scanned before
# ---------------------------------------------------------------------------
REPLACED_NOTE = "This copy was scanned again later."


def earlier_scans(cur, assignment_id: str, student_id: str, not_these: list[str]) -> list[dict]:
    """The student's scanned copies of this sheet that are already stored, newest
    first: ``{"submission_id", "corrected", "read_name"}``. ``corrected`` means the teacher
    approved it or changed a mark by hand, and such a copy is never removed by a scan. ``read_name`` means the copy
    had no code and its student is the name Lulia read on it (``name_reader``), not one a code or the teacher gave."""
    from src.lms_agents.tools import name_reader
    cur.execute(
        """SELECT s.submission_id::text AS submission_id,
                  (s.approved_at IS NOT NULL OR EXISTS (SELECT 1 FROM grades g
                      WHERE g.submission_id = s.submission_id AND g.teacher_override)) AS corrected,
                  EXISTS (SELECT 1 FROM scan_pages p WHERE p.submission_id = s.submission_id
                          AND POSITION(%s IN COALESCE(p.note, '')) > 0) AS read_name
           FROM submissions s
           WHERE s.assignment_id = %s::uuid AND s.student_id = %s::uuid AND s.submission_method = 'scan_batch'
             AND NOT (s.submission_id::text = ANY(%s))
           ORDER BY s.created_at DESC""",
        (name_reader.READ, assignment_id, student_id, list(not_these)),
    )
    return [dict(r) for r in cur.fetchall()]


def earlier_pages(cur, submission_id: str, numbers: list[int]) -> dict[int, str]:
    """``{page number: storage key}`` for the cleaned pages an earlier scan stored."""
    if not numbers:
        return {}
    cur.execute(
        "SELECT page_number, storage_key FROM scan_pages WHERE submission_id = %s::uuid "
        "AND page_number = ANY(%s) AND storage_key IS NOT NULL ORDER BY seq",
        (submission_id, list(numbers)),
    )
    out: dict[int, str] = {}
    for r in cur.fetchall():
        out.setdefault(r["page_number"], r["storage_key"])
    return out


def replace_scan(cur, submission_id: str) -> None:
    """Take an earlier scanned copy out: its grades and mastery go, and its pages
    stay in their batch marked as replaced (the stored images are kept)."""
    from src.lms_agents.crews.grading_crew import delete_submission
    cur.execute("UPDATE scan_pages SET submission_id = NULL, status = 'replaced', note = %s "
                "WHERE submission_id = %s::uuid", (REPLACED_NOTE, submission_id))
    delete_submission(cur, submission_id)


def _clear_previous_run(conn, batch_id: str) -> None:
    """Reading a batch again starts clean: what its last run stored goes first,
    except a copy the teacher has approved or corrected by hand, which keeps its pages."""
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.crews.grading_crew import delete_submission
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT DISTINCT p.submission_id::text AS submission_id FROM scan_pages p
           JOIN submissions s ON s.submission_id = p.submission_id
           WHERE p.batch_id = %s::uuid AND s.approved_at IS NULL
             AND NOT EXISTS (SELECT 1 FROM grades g WHERE g.submission_id = p.submission_id AND g.teacher_override)""",
        (batch_id,),
    )
    for r in cur.fetchall():
        cur.execute("DELETE FROM scan_pages WHERE submission_id = %s::uuid", (r["submission_id"],))
        delete_submission(cur, r["submission_id"])
    cur.execute("DELETE FROM scan_pages WHERE batch_id = %s::uuid AND submission_id IS NULL", (batch_id,))
    conn.commit()
    cur.close()


def load_batch(cur, batch_id: str) -> tuple[dict | None, list[dict]]:
    cur.execute("SELECT batch_id::text, teacher_id::text, class_id::text, assignment_id::text, sides, plain "
                "FROM scan_batches WHERE batch_id = %s::uuid", (batch_id,))
    row = cur.fetchone()
    cur.execute("SELECT file_id::text, storage_key, filename, reading FROM scan_files WHERE batch_id = %s::uuid "
                "ORDER BY seq, created_at", (batch_id,))
    return (dict(row) if row else None), [dict(f) for f in cur.fetchall()]


def process_batch(batch_id: str) -> dict:
    """Read, sort and grade every file of a batch. SYNC and long: run it off the
    request (FastAPI BackgroundTasks runs a sync function in the thread pool)."""
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        batch, files = load_batch(cur, batch_id)
        if not batch:
            return {"error": "Batch not found"}
        cur.close()
        _clear_previous_run(conn, batch_id)
        _set_status(conn, batch_id, "processing")
        summary = _process(conn, batch, files, storage)
        _set_status(conn, batch_id, "done", summary)
        return summary
    except Exception as exc:  # noqa: BLE001 - the batch must never stay "processing"
        log.exception(f"[scan_ingest] batch {batch_id} failed")
        try:
            conn.rollback()
            _set_status(conn, batch_id, "failed", {"error": STACK_FAILED, "detail": str(exc)[:300]})
        except Exception:  # noqa: BLE001
            pass
        return {"error": str(exc)}
    finally:
        conn.close()


def _only_class(conn, teacher_id: str) -> str | None:
    """The teacher's class when there is exactly one, so there is nothing to ask."""
    cur = conn.cursor()
    cur.execute("SELECT class_id::text FROM classes WHERE teacher_id = %s::uuid AND archived_at IS NULL LIMIT 2",
                (teacher_id,))
    rows = cur.fetchall()
    cur.close()
    return rows[0][0] if len(rows) == 1 else None


def _beat(conn, batch_id: str) -> None:
    """Say the batch is still being worked on, so a stopped one can be told apart."""
    cur = conn.cursor()
    cur.execute("UPDATE scan_batches SET heartbeat_at = NOW() WHERE batch_id = %s::uuid", (batch_id,))
    cur.close()
    conn.commit()


def _process(conn, batch: dict, files: list[dict], storage) -> dict:
    from psycopg2.extras import RealDictCursor

    batch_id, bucket = batch["batch_id"], scans_bucket()
    counts = {"pages": 0, "matched": 0, "blank": 0, "unreadable": 0, "unknown_code": 0,
              "duplicate": 0, "orphan": 0, "wrong_assignment": 0, "needs_pairing": 0, "needs_class": 0}
    stack = Stack(files, storage)
    try:
        return _grade_stack(conn, batch, stack, counts, bucket, RealDictCursor)
    finally:
        stack.close()


def _where(p: dict) -> dict:
    return {"file_id": p.get("file_id"), "file_page": p.get("file_page")}


def _grade_stack(conn, batch: dict, stack: Stack, counts: dict, bucket: str, RealDictCursor) -> dict:
    from src.lms_agents.tools import plain_pages

    batch_id, storage = batch["batch_id"], stack.storage
    read = read_and_place(conn, batch, stack)
    counts["pages"] = len(read["pages"])
    found = sort_stack(conn, batch, read["pages"], read.get("plain"))
    codes, copies = found["codes"], found["copies"]
    for p in sorted(found["problems"], key=lambda x: x["seq"]):
        counts[p["status"]] += 1
        key = None
        if p["status"] == "unreadable" and p.get("why") != "file":     # kept a while for the teacher; never sent to a model
            key = f"scan-batches/{batch_id}/unread/{p['seq']}.jpg"
            storage.put_bytes(bucket, key, jpeg(stack.file(p["file"]).page(p["file_page"] - 1)), content_type="image/jpeg")
        _insert_page(conn, batch_id, p["seq"], code=p.get("code"), page=p.get("page"), pages=p.get("pages"),
                     assignment_id=p["assignment_id"], status=p["status"], note=p["note"], storage_key=key, **_where(p))
    conn.commit()

    only_class = _only_class(conn, batch["teacher_id"])
    cur = conn.cursor(cursor_factory=RealDictCursor)
    tally = {"submissions": 0, "review": 0, "replaced": 0, "seen": set(), "stored": [], "pending": []}
    sheet_names: dict[str, Any] = {}
    for n, copy in enumerate(copies, 1):
        _beat(conn, batch_id)
        info = codes[copy["code"]]
        if copy["code"] == plain_pages.PLAIN:
            _grade_plain(conn, cur, batch, stack, n, copy, info, only_class, counts, tally)
            continue
        names = names_to_cover(conn, info, sheet_names)
        if names is None:                               # decision 10: nothing of it is kept or read
            for i in sorted(copy["pages"]):
                p = copy["pages"][i]
                counts["unknown_code"] += 1
                _insert_page(conn, batch_id, p["seq"], code=copy["code"], page=i, pages=p["pages"],
                             assignment_id=copy["assignment_id"], status="unknown_code", note=held_note(info, sheet_names),
                             **_where(p))
            conn.commit()
            continue
        # The class comes from the code. A batch class is only there if someone chose
        # it for this stack; the class open in the app is never used.
        class_id = info.get("class_id") or batch.get("class_id") or only_class
        # sheets: page number -> (cleaned image, storage key, the scanned page or None when borrowed)
        sheets: dict[int, tuple[bytes, str, dict | None]] = {}
        for i in sorted(copy["pages"]):
            p = copy["pages"][i]
            clean = jpeg(blank_private(stack.upright(p), names, p["page"]))
            key = f"scan-batches/{batch_id}/copy{n:03d}/p{p['page']}.jpg"
            storage.put_bytes(bucket, key, clean, content_type="image/jpeg")
            sheets[i] = (clean, key, p)
        if not class_id and not copy["student_id"]:
            counts["needs_class"] += 1              # an old master with no class on it: ask, then grade
            for i, (_, key, p) in sorted(sheets.items()):
                _insert_page(conn, batch_id, p["seq"], code=copy["code"], page=i, pages=p["pages"],
                             assignment_id=copy["assignment_id"], class_number=copy["class_number"],
                             status="needs_class", note="This sheet has no class on it. Say which class it is from.",
                             storage_key=key, **_where(p))
            conn.commit()
            continue
        _grade_copy(conn, cur, batch_id, bucket, storage, copy, info, class_id, sheets, counts, tally, names)
    _judge(conn, cur, batch_id, tally)
    cur.close()
    return {**counts, "copies": len(copies), "submissions": tally["submissions"], "needs_review": int(tally["review"]),
            "replaced": tally["replaced"], "duplicate_files": read["duplicate_files"]}


def whose(cur, copy: dict, class_id: str | None) -> tuple[str | None, str | None, str | None, list[str]]:
    """``(student_id, label, class_id, notes)`` for one copy: its code's student, else its class number. A copy
    printed without codes is nobody's until the teacher says (``plain_pages``), unless the name written on it was
    read and names exactly one of the teacher's students (``name_reader``): then it is that student's, in that
    student's class, and still a draft the teacher can rename."""
    from src.lms_agents.tools import plain_pages
    if copy["code"] == plain_pages.PLAIN:
        read = copy.get("read_student")
        if read:
            return read["student_id"], read["label"], read["class_id"], []
        return None, None, class_id, [plain_pages.WHOSE]
    notes: list[str] = []
    student_id, label = copy["student_id"], None
    if not student_id:
        number = copy["class_number"]
        if number is None:
            notes.append("The class number was not filled in clearly.")
        else:
            cur.execute("SELECT student_id::text FROM students WHERE class_id = %s::uuid AND class_number = %s AND active",
                        (class_id, number))
            row = cur.fetchone()
            if row:
                student_id = row["student_id"]
            else:
                notes.append(f"No student has class number {number}.")
    if student_id:
        cur.execute("SELECT class_id::text, class_number, display_name FROM students WHERE student_id = %s::uuid",
                    (student_id,))
        row = cur.fetchone()
        if row:
            label, class_id = sc.student_label(dict(row)), row["class_id"]
    elif copy["class_number"] is not None:
        label = f"Class number {copy['class_number']}"
    return student_id, label, class_id, notes


def _judge(conn, cur, batch_id: str, tally: dict) -> None:
    """Mark what the rules left, across the whole stack, and count the papers that need the teacher. The papers are
    stored by now: if the judge cannot be reached, its questions stay flagged and nothing is lost."""
    from src.lms_agents.crews.grading_crew import judge_stack

    _beat(conn, batch_id)
    if tally["pending"]:
        try:
            judge_stack(tally["pending"])
        except Exception:  # noqa: BLE001
            log.exception(f"[scan_ingest] judging failed for batch {batch_id}")
    if tally["stored"]:
        cur.execute("SELECT COUNT(*) AS n FROM submissions WHERE submission_id = ANY(%s::uuid[]) AND status = 'needs_review'",
                    (list(tally["stored"]),))
        tally["review"] = cur.fetchone()["n"]
    conn.commit()


def _grade_copy(conn, cur, batch_id: str, bucket: str, storage, copy: dict, info: dict, class_id: str | None,
                sheets: dict, counts: dict, tally: dict, names: dict) -> None:
    """Match one copy to its student, grade it once and store its pages."""
    from src.lms_agents.crews.grading_crew import grade_scan_pages
    from src.lms_agents.tools import name_reader

    student_id, student_name, class_id, note_bits = whose(cur, copy, class_id)
    if student_id:
        if student_id in tally["seen"]:
            note_bits.append("A second copy for this student was in the stack.")
        tally["seen"].add(student_id)
    expected = max(p["pages"] for p in copy["pages"].values())
    missing = [i for i in range(1, expected + 1) if i not in copy["pages"]]
    # A copy this student handed in before: a page missing now is taken from it,
    # and it is replaced once this one is graded.
    earlier = earlier_scans(cur, copy["assignment_id"], student_id, tally["stored"]) if student_id else []
    info_bits: list[str] = []
    if copy.get("read_student") and student_id:
        # A name that was read is likely, not certain: it takes the place only of an earlier paper that was named
        # by reading too, never of one a code or the teacher named. Those are kept beside it, for the teacher.
        info_bits.append(name_reader.READ)
        if any(not e["read_name"] and not e["corrected"] for e in earlier):
            note_bits.append(name_reader.KEPT_BOTH)
        earlier = [e for e in earlier if e["read_name"] or e["corrected"]]
    if missing and earlier:
        borrowed = []
        for i, key in sorted(earlier_pages(cur, earlier[0]["submission_id"], missing).items()):
            buf = io.BytesIO()
            try:
                storage.get_to_fileobj(bucket, key, buf)
            except Exception:  # noqa: BLE001 - a page that cannot be fetched stays missing
                continue
            sheets[i] = (cover(buf.getvalue(), names, i), key, None)
            borrowed.append(i)
        if borrowed:
            missing = [i for i in missing if i not in borrowed]
            info_bits.append("Page " + ", ".join(str(i) for i in borrowed) + " is from the earlier scan.")
    if missing:
        note_bits.append("Missing page " + ", ".join(str(i) for i in missing) + ".")
    if any(e["corrected"] for e in earlier):
        note_bits.append("An earlier scan of this copy was approved or corrected by hand, so both are kept.")
    ordered = [sheets[i] for i in sorted(sheets)]
    note = " ".join(note_bits + info_bits) or None
    submission_id, status = None, "matched"
    try:
        result = grade_scan_pages(copy["assignment_id"], [s[0] for s in ordered], student_id=student_id,
                                  student_name=student_name, file_url=ordered[0][1], method="scan_batch",
                                  force_review=bool(note_bits), class_id=class_id, judge_later=True)
        if result.get("error"):
            raise RuntimeError(result["error"])
        submission_id = result["submission_id"]
        tally["stored"].append(submission_id)
        tally["submissions"] += 1
        tally["pending"] += result.get("pending") or []
    except Exception as exc:  # noqa: BLE001 - one copy failing must not lose the rest
        log.exception(f"[scan_ingest] grading failed for a copy of batch {batch_id}")
        status, note = "failed", f"{note or ''} Grading failed: {exc}"[:240].strip()
    first_seq = min(p["seq"] for p in copy["pages"].values())
    for i in sorted(sheets):
        _, key, p = sheets[i]
        if p is not None:
            counts["matched"] += 1
        _insert_page(conn, batch_id, p["seq"] if p else first_seq, code=copy["code"], page=i, pages=expected,
                     assignment_id=copy["assignment_id"], student_id=student_id,
                     class_number=copy["class_number"], status=status, note=note, storage_key=key,
                     submission_id=submission_id, name_key=(p or {}).get("name_key"), **(_where(p) if p else {}))
    if submission_id:                       # only a copy that was graded takes the place of an earlier one
        for e in earlier:
            if not e["corrected"]:
                replace_scan(cur, e["submission_id"])
                tally["replaced"] += 1
    conn.commit()


def _grade_plain(conn, cur, batch: dict, stack: Stack, n: int, copy: dict, info: dict, only_class: str | None,
                 counts: dict, tally: dict) -> None:
    """A copy printed without codes: each page redrawn on the sheet's own page, every Name box and the blank top
    painted white with room for how sure the placement is, and the name kept as a picture for the teacher alone.
    It is graded with no student, and the teacher says whose it is, unless the name reader is on and the name
    written there is exactly one of the teacher's students (``name_reader``: the name picture alone goes to
    Amazon Textract, never to a model, and what was read is not kept)."""
    from src.lms_agents.tools import name_reader, plain_pages

    batch_id, storage, bucket = batch["batch_id"], stack.storage, scans_bucket()
    class_id = info.get("class_id") or batch.get("class_id") or only_class
    sheets: dict[int, tuple[bytes, str, dict | None]] = {}
    for i in sorted(copy["pages"]):
        p = copy["pages"][i]
        ref = plain_pages.page_of(stack.plain_sheet, i)
        page = stack.upright(p)
        clean = jpeg(plain_pages.cover(page, ref, p["plain"].get("doubt") or 0.0))
        key = f"scan-batches/{batch_id}/copy{n:03d}/p{i}.jpg"
        storage.put_bytes(bucket, key, clean, content_type="image/jpeg")
        if i == 1:                                        # never sent to a model; deleted after two weeks
            name = plain_pages.name_picture(page, ref)
            if name:
                p["name_key"] = f"scan-batches/{batch_id}/copy{n:03d}/name.jpg"
                storage.put_bytes(bucket, p["name_key"], name, content_type="image/jpeg")
                if name_reader.enabled():
                    if "people" not in tally:                 # the teacher's students, asked for once a stack
                        tally["people"] = name_reader.candidates(cur, batch["teacher_id"])
                    copy["read_student"] = name_reader.whose(name, tally["people"], class_id)
        sheets[i] = (clean, key, p)
    _grade_copy(conn, cur, batch_id, bucket, storage, copy, info, class_id, sheets, counts, tally, {})


def resolve_class(batch_id: str, code: str, class_id: str) -> dict:
    """The teacher said which class an old, class-less master stack is from: grade
    the held copies now. SYNC and long: run it off the request."""
    from psycopg2.extras import Json, RealDictCursor
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT summary FROM scan_batches WHERE batch_id = %s::uuid", (batch_id,))
        batch = cur.fetchone()
        cur.execute(
            "SELECT seq, code, page_number, page_count, class_number, assignment_id::text, storage_key "
            "FROM scan_pages WHERE batch_id = %s::uuid AND code = %s AND status = 'needs_class' ORDER BY seq",
            (batch_id, code),
        )
        rows = [dict(r) for r in cur.fetchall()]
        info = sc.lookup_codes(conn, [code]).get(code) or {}
        found: dict[str, Any] = {}
        names = names_to_cover(conn, info, found) if info else None
        if names is None:
            cur.execute("UPDATE scan_pages SET status = 'unknown_code', note = %s WHERE batch_id = %s::uuid AND code = %s "
                        "AND status = 'needs_class'", (held_note(info, found), batch_id, code))
            conn.commit()
            rows = []
        groups: dict[str, list[dict]] = {}
        for row in rows:
            groups.setdefault(row["storage_key"].rsplit("/", 1)[0], []).append(row)
        cur.execute("DELETE FROM scan_pages WHERE batch_id = %s::uuid AND code = %s AND status = 'needs_class'",
                    (batch_id, code))
        conn.commit()
        counts = {"matched": 0}
        tally = {"submissions": 0, "review": 0, "replaced": 0, "seen": set(), "stored": [], "pending": []}
        bucket = scans_bucket()
        for group in groups.values():
            _beat(conn, batch_id)
            pages, sheets = {}, {}
            for row in group:
                buf = io.BytesIO()
                storage.get_to_fileobj(bucket, row["storage_key"], buf)
                page = {"seq": row["seq"], "page": row["page_number"], "pages": row["page_count"]}
                pages[row["page_number"]] = page
                sheets[row["page_number"]] = (cover(buf.getvalue(), names, row["page_number"]), row["storage_key"], page)
            first = next((r for r in group if r["page_number"] == 1), group[0])
            copy = {"code": code, "assignment_id": first["assignment_id"], "student_id": None,
                    "class_number": first["class_number"], "pages": pages}
            _grade_copy(conn, cur, batch_id, bucket, storage, copy, info, class_id, sheets, counts, tally, names)
        _judge(conn, cur, batch_id, tally)
        summary = dict((batch or {}).get("summary") or {})
        summary["needs_class"] = max(0, int(summary.get("needs_class") or 0) - len(groups))
        for field, value in (("matched", counts["matched"]), ("submissions", tally["submissions"]),
                             ("needs_review", int(tally["review"])), ("replaced", tally["replaced"])):
            summary[field] = int(summary.get(field) or 0) + value
        cur.execute("UPDATE scan_batches SET status = 'done', summary = %s, completed_at = NOW() "
                    "WHERE batch_id = %s::uuid", (Json(summary), batch_id))
        _list_is_stale(cur, batch_id)
        conn.commit()
        cur.close()
        return summary
    except Exception as exc:  # noqa: BLE001 - the batch must never stay "processing"
        log.exception(f"[scan_ingest] resolving class failed for batch {batch_id}")
        conn.rollback()
        _set_status(conn, batch_id, "failed", {"error": STACK_FAILED, "detail": str(exc)[:300]})
        return {"error": str(exc)}
    finally:
        conn.close()
