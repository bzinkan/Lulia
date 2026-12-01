"""Read a scanned stack of coded sheets and grade it (Lulia Scan stage 1).

``process_batch(batch_id)`` is the whole job, and everything before the grading
call is deterministic: no model sees a page until it has been straightened and
the strip and the handwritten Name line have been painted white.

    file (PDF or image) -> one grey image a page
      -> read the scan code (twice: whole page, then each corner enlarged)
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

DPI = 150
K = DPI / 72.0                               # pixels a point on the redrawn page
OUT_W, OUT_H = round(sc.PAGE_W * K), round(sc.PAGE_H * K)
BLANK_INK = 0.004                            # under this share of dark pixels a page is blank


def scans_bucket() -> str:
    return os.environ.get("S3_BUCKET_SCANS", "lulia-scans")


# ---------------------------------------------------------------------------
# Files -> page images
# ---------------------------------------------------------------------------
def page_images(data: bytes, dpi: int = DPI) -> list:
    """One grey PIL image per page of an uploaded PDF or image."""
    from PIL import Image, ImageOps
    if data[:5] == b"%PDF-":
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            out = []
            for pg in doc:
                pix = pg.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
                out.append(Image.frombytes("L", (pix.width, pix.height), pix.samples))
            return out
        finally:
            doc.close()
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img = img.convert("L")
    longest = max(img.size)
    if longest > 2600:                        # a phone photo: more pixels than the page needs
        f = 2600 / longest
        img = img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS)
    return [img]


# ---------------------------------------------------------------------------
# The code
# ---------------------------------------------------------------------------
def _quad(result, scale: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> list[tuple[float, float]]:
    p = result.position
    return [(c.x / scale + dx, c.y / scale + dy) for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]


def read_code(img) -> tuple[tuple[str, int, int], list[tuple[float, float]]] | None:
    """``((code, page, pages), quad)`` or None. ``quad`` is the code's four corners
    in image pixels, in the code's own order (top-left, top-right, bottom-right,
    bottom-left), which is what tells us how the page lies."""
    import zxingcpp
    from PIL import Image, ImageFilter
    for r in zxingcpp.read_barcodes(img):
        parsed = sc.parse_payload(r.text)
        if parsed:
            return parsed, _quad(r)
    # Second try: a faint or blurred copy reads once its corner is enlarged and smoothed.
    w, h = img.size
    cw, ch = int(w * 0.36), int(h * 0.36)
    for x0, y0 in ((w - cw, 0), (0, 0), (w - cw, h - ch), (0, h - ch)):
        crop = img.crop((x0, y0, x0 + cw, y0 + ch))
        big = crop.resize((cw * 3, ch * 3), Image.LANCZOS).filter(ImageFilter.MedianFilter(5))
        for r in zxingcpp.read_barcodes(big):
            parsed = sc.parse_payload(r.text)
            if parsed:
                return parsed, _quad(r, 3.0, x0, y0)
    return None


# ---------------------------------------------------------------------------
# Placing the page
# ---------------------------------------------------------------------------
def _qr_corners_pt() -> list[tuple[float, float]]:
    """The printed code's symbol corners (without its quiet zone), in page points."""
    x0, y0, x1, y1 = sc.QR_RECT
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


def _find_mark(arr: np.ndarray, centre: tuple[float, float], px_per_pt: float) -> tuple[float, float] | None:
    """The centroid of the dark square near where a corner mark should be."""
    half = int(round(26 * px_per_pt))                      # search 0.36 in either way
    cx, cy = int(round(centre[0])), int(round(centre[1]))
    x0, y0 = max(0, cx - half), max(0, cy - half)
    x1, y1 = min(arr.shape[1], cx + half), min(arr.shape[0], cy + half)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    win = arr[y0:y1, x0:x1].astype(np.float32)
    lo, hi = float(win.min()), float(win.max())
    if hi - lo < 60:                                       # nothing dark here
        return None
    dark = win < (lo + (hi - lo) * 0.45)
    expected = (sc.MARK * px_per_pt) ** 2
    count = int(dark.sum())
    if not (0.35 * expected <= count <= 2.5 * expected):
        return None
    ys, xs = np.nonzero(dark)
    return (x0 + float(xs.mean()), y0 + float(ys.mean()))


def place_page(img, quad: list[tuple[float, float]]) -> tuple[np.ndarray, int]:
    """The affine from page points to image pixels, and how many corner marks agreed."""
    m = _fit(_qr_corners_pt(), quad)
    px_per_pt = float(np.hypot(m[0, 0], m[1, 0]))
    arr = np.asarray(img)
    src, dst, found = list(_qr_corners_pt()), list(quad), 0
    for centre in sc.MARK_CENTRES:
        hit = _find_mark(arr, _apply(m, centre), px_per_pt)
        if hit:
            found += 1
            src += [centre] * 4                            # a far mark outweighs a code corner
            dst += [hit] * 4
    return (_fit(src, dst) if found else m), found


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
    """Where the names are on a copy, for every page; None when nobody can say, and the copy is
    held. ``known`` keeps what was found for the rest of the stack."""
    from src.lms_agents.tools.own_sheets import names_on_scan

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


def read_page(img, dpi: int = DPI) -> dict[str, Any]:
    """Everything code can tell about one scanned page (no database, no model).

    ``{"status": "matched", "code", "page", "pages", "upright", "marks"}``, or
    status ``blank`` / ``unreadable``.
    """
    hit = read_code(img)
    if not hit:
        return {"status": "blank" if ink_share(img) < BLANK_INK else "unreadable"}
    (code, page, pages), quad = hit
    m, marks = place_page(img, quad)
    return {"status": "matched", "code": code, "page": page, "pages": pages,
            "upright": redraw(img, m, dpi), "marks": marks}


# ---------------------------------------------------------------------------
# Pages -> one copy per student
# ---------------------------------------------------------------------------
def _unpaired_runs(pages: list[dict], codes: dict[str, dict]) -> set[int]:
    """``seq`` of master-copy pages in a run of 2+ fronts directly followed by 2+
    later pages of the same code: every back would land on the wrong child."""
    by_code: dict[str, list[dict]] = {}
    for p in sorted(pages, key=lambda x: x["seq"]):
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
    ``code``, ``page``, ``pages`` and (page 1 of a master) ``class_number``;
    ``codes`` is ``sheet_codes.lookup_codes``.

    A personal code is one student's copy wherever its pages lie in the stack.
    A master code is shared by the class, so its later pages belong to the page 1
    scanned just before them; pages that arrive before any page 1 wait for the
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
    for p in sorted(pages, key=lambda x: x["seq"]):
        info = codes[p["code"]]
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
        cur.execute("UPDATE scan_batches SET status = %s, summary = %s, completed_at = NOW() "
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
        "class_number, status, note, storage_key, submission_id) "
        "VALUES (%s::uuid, %s, %s, %s, %s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s::uuid)",
        (batch_id, seq, f.get("code"), f.get("page"), f.get("pages"), f.get("assignment_id"), f.get("student_id"),
         f.get("class_number"), f.get("status", "matched"), f.get("note"), f.get("storage_key"),
         f.get("submission_id")),
    )
    cur.close()


# ---------------------------------------------------------------------------
# A copy that was scanned before
# ---------------------------------------------------------------------------
REPLACED_NOTE = "This copy was scanned again later."


def earlier_scans(cur, assignment_id: str, student_id: str, not_these: list[str]) -> list[dict]:
    """The student's scanned copies of this sheet that are already stored, newest
    first: ``{"submission_id", "corrected"}``. ``corrected`` means the teacher
    approved it or changed a mark by hand, and such a copy is never removed by a scan."""
    cur.execute(
        """SELECT s.submission_id::text AS submission_id,
                  (s.approved_at IS NOT NULL OR EXISTS (SELECT 1 FROM grades g
                      WHERE g.submission_id = s.submission_id AND g.teacher_override)) AS corrected
           FROM submissions s
           WHERE s.assignment_id = %s::uuid AND s.student_id = %s::uuid AND s.submission_method = 'scan_batch'
             AND NOT (s.submission_id::text = ANY(%s))
           ORDER BY s.created_at DESC""",
        (assignment_id, student_id, list(not_these)),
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


def process_batch(batch_id: str) -> dict:
    """Read, sort and grade every file of a batch. SYNC and long: run it off the
    request (FastAPI BackgroundTasks runs a sync function in the thread pool)."""
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT batch_id::text, teacher_id::text, class_id::text, assignment_id::text "
                    "FROM scan_batches WHERE batch_id = %s::uuid", (batch_id,))
        batch = cur.fetchone()
        if not batch:
            return {"error": "Batch not found"}
        cur.execute("SELECT storage_key, filename FROM scan_files WHERE batch_id = %s::uuid ORDER BY seq, created_at",
                    (batch_id,))
        files = cur.fetchall()
        cur.close()
        _clear_previous_run(conn, batch_id)
        _set_status(conn, batch_id, "processing")
        summary = _process(conn, dict(batch), [dict(f) for f in files], storage)
        _set_status(conn, batch_id, "done", summary)
        return summary
    except Exception as exc:  # noqa: BLE001 - the batch must never stay "processing"
        log.exception(f"[scan_ingest] batch {batch_id} failed")
        try:
            conn.rollback()
            _set_status(conn, batch_id, "failed", {"error": str(exc)[:300]})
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
    read: list[dict] = []
    seq = 0
    seen_files: set[str] = set()
    duplicate_files = 0
    for f in files:
        _beat(conn, batch_id)
        buf = io.BytesIO()
        storage.get_to_fileobj(bucket, f["storage_key"], buf)
        # The same file sent twice (a retried upload) is read once.
        digest = hashlib.sha256(buf.getvalue()).hexdigest()
        if digest in seen_files:
            duplicate_files += 1
            continue
        seen_files.add(digest)
        try:
            images = page_images(buf.getvalue())
        except Exception as exc:  # noqa: BLE001 - one bad file must not stop the stack
            seq += 1
            counts["pages"] += 1
            counts["unreadable"] += 1
            _insert_page(conn, batch_id, seq, status="unreadable", note=f"Could not open {f.get('filename')}: {exc}"[:200])
            continue
        for img in images:
            seq += 1
            counts["pages"] += 1
            page = read_page(img)
            page["seq"] = seq
            if page["status"] != "matched":
                counts[page["status"]] += 1
                key = None
                if page["status"] == "unreadable":      # kept for the teacher; never sent to a model
                    key = f"scan-batches/{batch_id}/unread/{seq}.jpg"
                    storage.put_bytes(bucket, key, jpeg(img), content_type="image/jpeg")
                _insert_page(conn, batch_id, seq, status=page["status"], storage_key=key,
                             note=None if page["status"] == "blank" else "No Lulia scan code could be read on this page.")
            else:
                read.append(page)
    conn.commit()

    codes = sc.lookup_codes(conn, [p["code"] for p in read])
    if _look_at_own_sheets(conn, codes, batch["teacher_id"]):      # copies printed sideways are marked now
        codes = sc.lookup_codes(conn, [p["code"] for p in read])
    known: list[dict] = []
    for p in read:
        info = codes.get(p["code"])
        # A code another teacher printed is treated exactly like a code that does not exist.
        if not info or info["teacher_id"] != batch["teacher_id"]:
            counts["unknown_code"] += 1
            _insert_page(conn, batch_id, p["seq"], code=p["code"], page=p["page"], pages=p["pages"],
                         status="unknown_code", note="This code is not one of your sheets.")
            continue
        # Printed sideways before Phase 128, so nobody can say where its Name line is. It is held:
        # never kept as a picture, never sent to a model.
        if (info.get("meta") or {}).get("turned"):
            counts["unknown_code"] += 1
            _insert_page(conn, batch_id, p["seq"], code=p["code"], page=p["page"], pages=p["pages"],
                         assignment_id=info["assignment_id"], status="unknown_code",
                         note=f"This copy of {_title(conn, info['assignment_id'])} was printed sideways, so Lulia cannot "
                              "tell where the name is. It was not read. Print the sheet again and scan the new copies.")
            continue
        # The teacher said which sheet this stack is: a page of another sheet is held, not graded.
        if batch.get("assignment_id") and info["assignment_id"] != batch["assignment_id"]:
            counts["wrong_assignment"] += 1
            _insert_page(conn, batch_id, p["seq"], code=p["code"], page=p["page"], pages=p["pages"],
                         assignment_id=info["assignment_id"], status="wrong_assignment",
                         note=f"This page is from a different sheet ({_title(conn, info['assignment_id'])}). "
                              "It was not graded.")
            continue
        if p["page"] == 1 and not info.get("student_id"):
            p["class_number"] = read_class_number(p["upright"])
        known.append(p)
    conn.commit()

    copies, leftovers = group_pages(known, codes)
    notes = {"duplicate": "This page was scanned twice.",
             "needs_pairing": "This stack was scanned all fronts, then all backs, so Lulia cannot tell whose back is "
                              "whose. Scan these sheets again with both sides at once.",
             "orphan": "This page could not be matched to a student's first page."}
    for p in leftovers:
        counts[p["status"]] += 1
        _insert_page(conn, batch_id, p["seq"], code=p["code"], page=p["page"], pages=p["pages"],
                     assignment_id=codes[p["code"]]["assignment_id"], status=p["status"], note=notes[p["status"]])
    conn.commit()

    only_class = _only_class(conn, batch["teacher_id"])
    cur = conn.cursor(cursor_factory=RealDictCursor)
    tally = {"submissions": 0, "review": 0, "replaced": 0, "seen": set(), "stored": []}
    sheet_names: dict[str, Any] = {}
    for n, copy in enumerate(copies, 1):
        _beat(conn, batch_id)
        info = codes[copy["code"]]
        names = names_to_cover(conn, info, sheet_names)
        if names is None:                               # decision 10: nothing of it is kept or read
            for i in sorted(copy["pages"]):
                p = copy["pages"][i]
                counts["unknown_code"] += 1
                _insert_page(conn, batch_id, p["seq"], code=copy["code"], page=i, pages=p["pages"],
                             assignment_id=copy["assignment_id"], status="unknown_code", note=held_note(info, sheet_names))
            conn.commit()
            continue
        # The class comes from the code. A batch class is only there if someone chose
        # it for this stack; the class open in the app is never used.
        class_id = info.get("class_id") or batch.get("class_id") or only_class
        # sheets: page number -> (cleaned image, storage key, the scanned page or None when borrowed)
        sheets: dict[int, tuple[bytes, str, dict | None]] = {}
        for i in sorted(copy["pages"]):
            p = copy["pages"][i]
            clean = jpeg(blank_private(p["upright"], names, p["page"]))
            key = f"scan-batches/{batch_id}/copy{n:03d}/p{p['page']}.jpg"
            storage.put_bytes(bucket, key, clean, content_type="image/jpeg")
            sheets[i] = (clean, key, p)
        if not class_id and not copy["student_id"]:
            counts["needs_class"] += 1              # an old master with no class on it: ask, then grade
            for i, (_, key, p) in sorted(sheets.items()):
                _insert_page(conn, batch_id, p["seq"], code=copy["code"], page=i, pages=p["pages"],
                             assignment_id=copy["assignment_id"], class_number=copy["class_number"],
                             status="needs_class", note="This sheet has no class on it. Say which class it is from.",
                             storage_key=key)
            conn.commit()
            continue
        _grade_copy(conn, cur, batch_id, bucket, storage, copy, info, class_id, sheets, counts, tally, names)
    cur.close()
    return {**counts, "copies": len(copies), "submissions": tally["submissions"], "needs_review": int(tally["review"]),
            "replaced": tally["replaced"], "duplicate_files": duplicate_files}


def _grade_copy(conn, cur, batch_id: str, bucket: str, storage, copy: dict, info: dict, class_id: str | None,
                sheets: dict, counts: dict, tally: dict, names: dict) -> None:
    """Match one copy to its student, grade it once and store its pages."""
    from src.lms_agents.crews.grading_crew import grade_scan_pages

    note_bits: list[str] = []
    student_id, student_name = copy["student_id"], None
    if not student_id:
        number = copy["class_number"]
        if number is None:
            note_bits.append("The class number was not filled in clearly.")
        else:
            cur.execute("SELECT student_id::text FROM students WHERE class_id = %s::uuid AND class_number = %s AND active",
                        (class_id, number))
            srow = cur.fetchone()
            if srow:
                student_id = srow["student_id"]
            else:
                note_bits.append(f"No student has class number {number}.")
    if student_id:
        cur.execute("SELECT class_id::text, class_number, display_name FROM students WHERE student_id = %s::uuid",
                    (student_id,))
        srow = cur.fetchone()
        if srow:
            student_name = sc.student_label(dict(srow))
            class_id = srow["class_id"]
        if student_id in tally["seen"]:
            note_bits.append("A second copy for this student was in the stack.")
        tally["seen"].add(student_id)
    elif copy["class_number"] is not None:
        student_name = f"Class number {copy['class_number']}"
    expected = max(p["pages"] for p in copy["pages"].values())
    missing = [i for i in range(1, expected + 1) if i not in copy["pages"]]
    # A copy this student handed in before: a page missing now is taken from it,
    # and it is replaced once this one is graded.
    earlier = earlier_scans(cur, copy["assignment_id"], student_id, tally["stored"]) if student_id else []
    info_bits: list[str] = []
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
                                  force_review=bool(note_bits), class_id=class_id)
        if result.get("error"):
            raise RuntimeError(result["error"])
        submission_id = result["submission_id"]
        tally["stored"].append(submission_id)
        tally["submissions"] += 1
        tally["review"] += result["status"] == "needs_review"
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
                     submission_id=submission_id)
    if submission_id:                       # only a copy that was graded takes the place of an earlier one
        for e in earlier:
            if not e["corrected"]:
                replace_scan(cur, e["submission_id"])
                tally["replaced"] += 1
    conn.commit()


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
        tally = {"submissions": 0, "review": 0, "replaced": 0, "seen": set(), "stored": []}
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
        _set_status(conn, batch_id, "failed", {"error": str(exc)[:300]})
        return {"error": str(exc)}
    finally:
        conn.close()
