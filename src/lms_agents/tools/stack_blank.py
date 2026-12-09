"""A blank worksheet made from the scanned stack of it (Phase 189).

A teacher scans a class's copies of a worksheet Lulia did not make, and has no blank file of it to upload. Every
copy carries the same print and different handwriting, so the blank is in the stack. Each copy of a page is lined
up with the first copy of it by ``plain_pages``' own search and fit (no model), and a dot of the page is kept
dark only where most of the copies are dark. Print is on every copy and stays. A name, an answer or a doodle is
on one copy and goes, so the page that is kept holds no student's writing.

That page is then read like any worksheet a teacher uploads (``own_sheets.create``: the questions, a key to
check, the place a name is written), and the stack's pages are lined up with it. Nothing here names a paper or
marks an answer.
"""
from __future__ import annotations

import io
import logging
from typing import Any

import numpy as np

from src.lms_agents.tools import own_sheets
from src.lms_agents.tools import plain_pages as pp
from src.lms_agents.tools import scan_ingest as si

log = logging.getLogger(__name__)

MIN_COPIES = 6           # of each page: fewer, and one child's writing could outvote the paper
MAX_USE = 24             # copies of a page that vote; more add nothing
MAX_KINDS = 14           # different pages tried before the stack is plainly not copies of one sheet
SAME = 0.45              # how alike two pages must look from across the room to be tried as the same page
OTHER_PAGE = 0.35        # more of the first copy's ink missing than this, and it is another page. On Brian's real
                         # stack of 19 two-sided quizzes copies of a page missed 0.09 to 0.13 (the first child's
                         # writing), with 27 to 32 of 28 to 32 pieces in place; its other side never lined up at all.
KEEP = 0.6               # a dot stays dark only where this share of the copies is dark
SOME = 0.25              # ... and is counted as shared by some where this share is
BESIDE = 2               # dots: ink this near the kept print is the edge of a printed letter, not something else
AGREE = 0.92             # surer than this that the copies were of one page (``shared_print``), or no sheet is made
INK = 128                # darker than this is ink
DPI = 200                # of the blank that is kept
LONG_SIDE = 792.0        # a photo of a page is taken to be letter paper

TOO_FEW = ("Lulia needs at least {n} copies of each page to take the blank worksheet from a stack, so that nobody’s "
           "writing is left on it. Upload a blank copy in Materials instead, then choose it here.")
NOT_ONE = ("These pages do not look like copies of one worksheet. Scan one worksheet’s copies in a stack of their "
           "own, or upload a blank copy in Materials and choose it here.")
FAILED = "Lulia could not take the blank worksheet from these pages. Try again, or upload a blank copy in Materials."


class StackBlankError(ValueError):
    """Why a stack could not be made into a blank, in words for the teacher."""


def _reference(img, is_pdf: bool, dpi: int) -> dict:
    """The first copy of a page as the page the others are lined up with."""
    import fitz

    if is_pdf:
        w, h = img.width * 72.0 / dpi, img.height * 72.0 / dpi
    else:
        k = LONG_SIDE / max(img.size)
        w, h = img.width * k, img.height * k
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    doc = fitz.open()
    try:
        page = doc.new_page(width=w, height=h)
        page.insert_image(page.rect, stream=buf.getvalue())
        return pp.page_ref(page, 1, [])
    finally:
        doc.close()


def _same(img, scan, ref: dict, hint: dict | None):
    """This page on ``ref`` if it is another copy of it: ``(affine, hint)``, or None. Two pages of one worksheet
    share a heading and a footer, so a few pieces that agree are not enough: most of the first copy's ink has to
    be on this one too (what is not is the first child's writing)."""
    score, phi, f, m0 = pp._search(scan, ref, hint)
    if score < SAME or m0 is None:
        return None
    m, doubt, used = pp._refine(img, ref, m0)
    if m is None or doubt > pp.MAX_DOUBT or used < max(pp.MIN_PIECES, len(ref["pieces"]) // 3):
        return None
    if pp.missing_print(img, m, ref) > OTHER_PAGE:
        return None
    return m, {"phi": phi, "f": f}


def sort_pages(pages, beat=lambda: None) -> list[dict]:
    """Group pages that carry the same print. ``pages`` yields ``(key, grey image, is_pdf)`` in the stack's order;
    each group is ``{"ref", "members": [(key, affine)]}``, in the order its first page came."""
    groups: list[dict] = []
    last = -1
    for key, img, is_pdf in pages:
        beat()
        scan = pp._Scan(img)
        # A two-sided stack goes front, back, front, back; a one-sided scanner gives every front, then every back.
        order = sorted(range(len(groups)), key=lambda g: (g != (last + 1) % max(1, len(groups)), g != last, g))
        placed = None
        for g in order:
            got = _same(img, scan, groups[g]["ref"], groups[g].get("hint"))
            if got:
                placed = (g, got)
                break
        if placed is None:
            if len(groups) >= MAX_KINDS:
                raise StackBlankError(NOT_ONE)
            ref = _reference(img, is_pdf, si.DPI)
            got = _same(img, scan, ref, None)
            if not got:                                    # a page with too little print to line anything up with
                continue
            groups.append({"ref": ref, "members": []})
            placed = (len(groups) - 1, got)
        g, (m, hint) = placed
        groups[g]["members"].append((key, m))
        groups[g]["hint"] = hint
        last = g
    return groups


def shared_print(layers: list[np.ndarray]) -> tuple[np.ndarray, float]:
    """One page from copies of it lined up: a dot is as dark as the ``KEEP`` share of the copies agree it is.

    Also how sure it is that these were copies of one page, from 0 to 1. Ink that a quarter of the copies share
    and most do not, away from the print they all share, is print of a second worksheet (a child's writing is on
    one copy, and the edge of a printed letter sits beside the letter). The answer is the kept print's share of
    the two together. Measured at 200 dpi: 0.98 and 0.99 on a real class's scanned stack, 0.99 and more on
    made-up class sets, 0.86 on two worksheets in one look scanned together in equal numbers."""
    from PIL import Image, ImageFilter

    stack = np.stack(layers)
    n = len(layers)
    k, some = min(n - 1, int(KEEP * n)), min(n - 1, int(SOME * n))
    out = np.empty(stack.shape[1:], np.uint8)
    part = np.empty(stack.shape[1:], bool)
    for y in range(0, stack.shape[1], 128):                 # a band at a time: the whole pile sorted at once is too big
        band = np.partition(stack[:, y:y + 128], sorted({some, k}), axis=0)
        out[y:y + 128] = band[k]
        part[y:y + 128] = band[some] < INK
    most = out < INK
    near = np.asarray(Image.fromarray(most.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * BESIDE + 1))) > 0
    kept, apart = int(most.sum()), int((part & ~near).sum())
    return out, (kept / (kept + apart) if kept + apart else 1.0)


def _spread(members: list, limit: int) -> list:
    if len(members) <= limit:
        return members
    step = len(members) / limit
    return [members[int(i * step)] for i in range(limit)]


def blank_pdf(groups: list[dict], big_page, beat=lambda: None) -> bytes:
    """The worksheet as a PDF, a page for each group. ``big_page(key)`` gives ``(grey image, scale)``: the page
    drawn for keeping, and how many of its pixels one pixel of the page the affine was found on is."""
    import fitz
    from PIL import Image

    doc = fitz.open()
    try:
        for group in groups:
            ref = group["ref"]
            layers = []
            for key, m in _spread(group["members"], MAX_USE):
                beat()
                img, scale = big_page(key)
                layers.append(np.asarray(pp.redraw(img, np.asarray(m, dtype=np.float64) * scale, ref["w"], ref["h"], DPI),
                                         dtype=np.uint8))
            shared, agree = shared_print(layers)
            del layers
            if agree < AGREE:                              # two worksheets in one look, scanned together
                raise StackBlankError(NOT_ONE)
            page_img = Image.fromarray(shared)
            buf = io.BytesIO()
            page_img.save(buf, format="JPEG", quality=88)
            page = doc.new_page(width=ref["w"], height=ref["h"])
            page.insert_image(page.rect, stream=buf.getvalue())
        return doc.tobytes(deflate=True)
    finally:
        doc.close()


def from_stack(stack, loose: list[dict], beat=lambda: None) -> tuple[bytes, dict[str, Any]]:
    """``(pdf, facts)`` from a stack's pages with no code. ``facts`` are counts, for the log and the tests."""
    def small():
        for p in loose:
            f = stack.file(p["file"])
            yield (p["file"], p["file_page"]), f.page(p["file_page"] - 1), f.is_pdf

    groups = sort_pages(small(), beat)
    kept = [g for g in groups if len(g["members"]) >= MIN_COPIES]
    if not kept:
        raise StackBlankError(TOO_FEW.format(n=MIN_COPIES) if len(groups) <= 3 or len(loose) < 2 * MIN_COPIES
                              else NOT_ONE)
    if len(kept) > own_sheets.MAX_PAGES:
        raise StackBlankError(NOT_ONE)

    opened: dict[int, si.ScanFile] = {}

    def big_page(key):
        i, n = key
        if i not in opened:
            for f in opened.values():
                f.close()
            opened.clear()
            opened[i] = si.ScanFile(stack.bytes_of(i), dpi=DPI)
        f = opened[i]
        return f.page(n - 1), (DPI / si.DPI if f.is_pdf else 1.0)

    try:
        pdf = blank_pdf(kept, big_page, beat)
    finally:
        for f in opened.values():
            f.close()
    copies = [len(g["members"]) for g in kept]
    return pdf, {"pages": len(kept), "copies": copies,
                 "strays": sum(len(g["members"]) for g in groups) - sum(copies), "loose": len(loose)}


# ---------------------------------------------------------------------------
# The job: make the sheet, keep it as the teacher's own, line the stack up with it
# ---------------------------------------------------------------------------
def make_for_batch(batch_id: str, client=None) -> dict:
    """Make the worksheet from a batch's pages with no code and choose it for them. SYNC and long (it reads the
    sheet with a model, as an upload does): run it off the request. It always ends by looking at the stack again,
    so the batch never stays "checking"; what went wrong is kept for the teacher as ``plain.made_error``."""
    from psycopg2.extras import Json, RealDictCursor
    from src.lms_agents.tools import scan_check, storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    plain: dict[str, Any] = {}
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        batch, files = si.load_batch(cur, batch_id)
        if not batch:
            cur.close()
            return {"error": "Batch not found"}
        asked = batch.get("plain") if isinstance(batch.get("plain"), dict) else {}
        class_id = asked.get("class_id")
        grade = subject = ""
        if class_id:
            cur.execute("SELECT grade_level, subject FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid",
                        (class_id, batch["teacher_id"]))
            cls = cur.fetchone()
            if cls:
                grade, subject = str(cls.get("grade_level") or ""), str(cls.get("subject") or "")
            else:
                class_id = None
        cur.close()
        plain = {"class_id": class_id} if class_id else {}

        def beat():
            si._beat(conn, batch_id)

        here = [f for f in files if f["reading"] or storage.size(si.scans_bucket(), f["storage_key"])]
        stack = si.Stack(here, storage)
        try:
            read = si.read_stack(conn, batch_id, stack)
            loose = [p for p in read["pages"] if p["status"] == "unreadable" and p.get("why") == "no_code"]
            pdf, facts = from_stack(stack, loose, beat)
        finally:
            stack.close()
        log.info(f"[stack_blank] batch {batch_id}: {facts}")
        beat()
        aid = own_sheets.create(conn, teacher_id=batch["teacher_id"], class_id=class_id, title=None,
                                sheet_files=[("worksheet.pdf", pdf)], key_files=[], grade=grade, subject=subject,
                                client=client)
        cur = conn.cursor()
        cur.execute("UPDATE assignments SET file_paths = jsonb_set(file_paths, '{own_sheet,from_stack}', 'true'::jsonb) "
                    "WHERE assignment_id = %s::uuid", (aid,))
        conn.commit()
        cur.close()
        plain = {**plain, "assignment_id": aid, "made": True}
    except (StackBlankError, own_sheets.OwnSheetError) as exc:
        conn.rollback()
        plain = {**plain, "made_error": str(exc)}
    except Exception:  # noqa: BLE001 - the stack goes back to the teacher with a plain sentence
        log.exception(f"[stack_blank] batch {batch_id} could not be made into a sheet")
        conn.rollback()
        plain = {**plain, "made_error": FAILED}
    try:
        cur = conn.cursor()
        cur.execute("UPDATE scan_batches SET plain = %s, heartbeat_at = NOW() WHERE batch_id = %s::uuid "
                    "AND status = 'checking'", (Json(plain), batch_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    scan_check.check_batch(batch_id)
    return plain
