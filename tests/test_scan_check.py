"""A printer's blank edge, a one-sided scanner, and a stack looked over before it is graded (Phase 133).

Brian's first real stack read 0 of 80 pages: his printer leaves the top 1/6 in of the paper blank, and the
code began inside it. He also has to scan each side into its own PDF, and grading began after the first.

Run: docker compose exec api pytest tests/test_scan_check.py -v
"""
from __future__ import annotations

import io
import uuid

import httpx
import numpy as np
import pytest

from src.lms_agents.crews import grading_crew
from src.lms_agents.tools import scan_check, scan_sides
from src.lms_agents.tools import scan_ingest as si
from src.lms_agents.tools import sheet_codes as sc
from src.lms_agents.tools.db import get_connection

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import (  # noqa: E402
    API, CODE, _auth, _new_assignment, _new_class, _pdf_of, _register, _scan, _source_pdf, _stored_pdf,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _old_layout(monkeypatch) -> None:
    """Print as every sheet before Phase 133 was: the code 0.14 in from the top."""
    monkeypatch.setattr(sc, "PREFIX", "LL1")
    monkeypatch.setattr(sc, "QR_RECT", sc.QR_RECTS["LL1"])


def _clip(img, *, top=0.0, left=0.0, right=0.0, bottom=0.0):
    """What a printer that leaves these many points of the paper blank would have printed."""
    k = img.width / sc.PAGE_W
    out = img.copy()
    draw = ImageDraw.Draw(out)
    w, h = out.size
    for box in ((0, 0, w, top * k), (0, 0, left * k, h), (w - right * k, 0, w, h), (0, h - bottom * k, w, h)):
        if box[2] > box[0] and box[3] > box[1]:
            draw.rectangle(box, fill=255)
    return out


def _one_bit(img):
    """A copier's black-and-white scan: 300 dpi, one bit, solid black broken up into dots."""
    big = img.resize((img.width * 2, img.height * 2), Image.BICUBIC)
    arr = np.asarray(big, dtype=np.float32) + np.random.default_rng(3).normal(0, 46, (big.height, big.width))
    return Image.fromarray(((arr > 120) * 255).astype(np.uint8)).resize(img.size, Image.BOX)


def _page(monkeypatch=None, *, code=CODE, pages=1):
    if monkeypatch is not None:
        _old_layout(monkeypatch)
    pdf, _ = sc.stamp_pdf(_source_pdf(pages), [{"code": code, "label": "Maya R.  (#7)"}], "Adding Within 20")
    return fitz.open(stream=pdf, filetype="pdf")


# ---------------------------------------------------------------------------
# 1. The code is clear of a printer's edge
# ---------------------------------------------------------------------------
def test_everything_a_scan_needs_is_inside_a_quarter_inch():
    """No printer leaves more than that. The code, the corner marks and the bubbles must all survive it."""
    x0, y0, x1, y1 = si._qr_corners_pt()[0] + si._qr_corners_pt()[2]
    assert min(x0, y0) >= sc.EDGE - 0.01 and x1 <= sc.PAGE_W - sc.EDGE + 0.01
    for cx, cy in sc.MARK_CENTRES:
        assert min(cx, cy) - sc.MARK / 2 >= sc.EDGE - 0.01
        assert max(cx - sc.PAGE_W, cy - sc.PAGE_H) + sc.MARK / 2 <= -sc.EDGE + 0.01
    assert min(sc.BUBBLE_ROWS_Y) - sc.BUBBLE_R >= 17


def test_a_new_sheet_reads_after_a_quarter_inch_is_lost_all_round():
    pdf, _ = sc.stamp_pdf(_source_pdf(2), [{"code": CODE, "label": None}], "Adding Within 20")
    doc = fitz.open(stream=pdf, filetype="pdf")
    for i, page in enumerate(doc):
        img = _clip(_scan(page, number=37 if i == 0 else None), top=17.5, left=17.5, right=17.5, bottom=17.5)
        assert si._barcodes(img), "read by an ordinary reader, with nothing rebuilt"
        r = si.read_page(img)
        assert (r["status"], r["code"], r["page"], r["marks"]) == ("matched", CODE, i + 1, 3)
        if i == 0:
            assert si.read_class_number(r["upright"]) == 37


def test_the_code_stays_out_of_the_label_and_its_prefix_says_where_it_is():
    page = _page()[0]
    for text in ("Maya R.", "Lulia Scan"):
        for hit in page.search_for(text):
            assert hit.y0 >= 17 and not hit.intersects(fitz.Rect(*sc.QR_RECT))
    assert sc.payload(CODE, 1, 2).startswith("LL2.")
    assert sc.qr_rect_of("LL1.ABCDEFGHJK.1.2") == sc.QR_RECTS["LL1"] != sc.qr_rect_of("LL2.ABCDEFGHJK.1.2")
    assert sc.parse_payload("LL1.ABCDEFGHJK.1.2") == sc.parse_payload("LL2.ABCDEFGHJK.1.2") == (CODE, 1, 2)


# ---------------------------------------------------------------------------
# 2. Sheets already printed, with the top of the code gone
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("kw", [{}, {"rotate": 0.9}, {"rotate": -1.6}, {"flip": True}, {"rotate": 90}, {"rotate": 270},
                                {"dpi": 200}])
def test_a_code_with_its_top_row_gone_is_read_whichever_way_up(monkeypatch, kw):
    page = _page(monkeypatch)[0]
    whole = _scan(page)
    cut = _clip(whole, top=12.2)
    assert si._barcodes(whole) and not si._barcodes(cut)      # this is why Brian's stack read nothing
    plain = {k: v for k, v in kw.items() if k != "dpi"}
    img = _clip(_scan(page, dpi=kw.get("dpi", 150)), top=12.2)
    img = img.rotate(plain.get("rotate", 0), resample=Image.BICUBIC, fillcolor=255, expand=True)
    img = img.rotate(180) if plain.get("flip") else img
    r = si.read_page(img)
    assert (r["status"], r["code"], r["page"], r["pages"]) == ("matched", CODE, 1, 1)
    # and the page is placed as well as from a whole code
    square = si.read_page(whole)["upright"]
    k = si.K
    for upright in (r["upright"], square):
        arr = np.asarray(upright)
        for cx, cy in sc.MARK_CENTRES:                         # every mark within a point of where it was printed
            assert arr[int((cy - 4) * k):int((cy + 4) * k), int((cx - 4) * k):int((cx + 4) * k)].mean() < 40


def test_a_cut_code_is_read_from_a_black_and_white_copier_scan(monkeypatch):
    img = _one_bit(_clip(_scan(_page(monkeypatch)[0], rotate=0.5), top=12.4))
    assert si.read_page(img)["code"] == CODE


def test_a_code_cut_at_the_side_or_marked_over_is_read(monkeypatch):
    page = _page(monkeypatch)[0]
    side = _clip(_scan(page), right=sc.EDGE + sc.QR_QUIET + 3.0)
    assert si.read_page(side)["code"] == CODE
    marked = _clip(_scan(page), top=12.2)
    k = 150 / 72
    ImageDraw.Draw(marked).line([(552 * k, 40 * k), (566 * k, 42 * k)], fill=30, width=5)
    assert si.read_page(marked)["code"] == CODE


@pytest.mark.parametrize("layout", ["old", "new"])
def test_a_pale_corner_mark_does_not_move_the_page(monkeypatch, layout):
    """Three real pages landed 13 points off: their top-left mark was a pale pattern of dots, and the printed
    name beside it was taken for it. The boxes that cover names are placed by these marks."""
    page = _page(monkeypatch if layout == "old" else None)[0]
    img = _clip(_scan(page, rotate=0.4), top=12.2) if layout == "old" else _scan(page, rotate=0.4)
    arr = np.asarray(img).copy()
    k = si.K
    spot = arr[int(14 * k):int(34 * k), int(14 * k):int(33 * k)]
    dots = np.random.default_rng(2).random(spot.shape) > 0.22
    spot[(spot < 140) & dots] = 255
    m = np.array(si.locate_page(Image.fromarray(arr))["m"])
    true = np.array(si.locate_page(img)["m"])
    for point in ((36, 90), (560, 120), (40, 760), (300, 400)):
        assert np.hypot(*np.subtract(si._apply(m, point), si._apply(true, point))) / k < 2.0


def test_a_mark_that_is_not_there_is_not_made_up():
    page = _page()[0]
    img = _scan(page)
    k = si.K
    draw = ImageDraw.Draw(img)
    draw.rectangle([12 * k, 12 * k, 34 * k, 34 * k], fill=255)              # the top-left mark is gone
    draw.rectangle([30 * k, 742 * k, 40 * k, 752 * k], fill=0)              # and somebody drew a square by another
    r = si.read_page(img)
    upright = np.asarray(r["upright"])
    assert r["marks"] == 2
    for cx, cy in sc.MARK_CENTRES[1:]:
        assert upright[int((cy - 4) * k):int((cy + 4) * k), int((cx - 4) * k):int((cx + 4) * k)].mean() < 40


def test_a_rebuilt_code_is_never_invented(monkeypatch):
    """What cannot be decoded stays unread: no page is given to a child on a guess."""
    page = _page(monkeypatch)[0]
    half = _scan(page)
    ImageDraw.Draw(half).rectangle([540 * si.K, 0, sc.PAGE_W * si.K, 32 * si.K], fill=255)      # both top squares gone
    assert si.rebuild_code(half) is None
    noise = Image.fromarray(np.random.default_rng(5).integers(0, 255, (1650, 1275), dtype=np.uint8))
    assert si.rebuild_code(noise) is None
    blank = Image.new("L", (1275, 1650), 250)
    assert si.rebuild_code(blank) is None and si.locate_page(blank)["status"] == "blank"


def test_an_unread_page_says_whether_it_is_lulias(monkeypatch):
    gone = _scan(_page(monkeypatch)[0])
    ImageDraw.Draw(gone).rectangle([540 * si.K, 0, sc.PAGE_W * si.K, 62 * si.K], fill=255)
    assert si.locate_page(gone) == {"status": "unreadable", "why": "damaged"}
    assert si.locate_page(gone.rotate(180)) == {"status": "unreadable", "why": "damaged"}
    other = Image.new("L", (1275, 1650), 255)
    draw = ImageDraw.Draw(other)
    for y in range(120, 1500, 40):
        draw.text((120, y), "Somebody else's worksheet, question and answer", fill=0)
        draw.line([(120, y + 24), (1100, y + 24)], fill=0, width=2)
    assert si.locate_page(other) == {"status": "unreadable", "why": "no_code"}


def test_a_blurred_photocopy_of_a_cut_code_still_reads(monkeypatch):
    img = _clip(_scan(_page(monkeypatch)[0]), top=12.2).filter(ImageFilter.GaussianBlur(0.9))
    assert si.read_page(img)["code"] == CODE


# ---------------------------------------------------------------------------
# 3. A name written above the first line of a page
# ---------------------------------------------------------------------------
def _with_margin(first: float) -> bytes:
    doc = fitz.open()
    for y in (first, first):
        page = doc.new_page(width=612, height=792)
        page.insert_text((60, y), "3. What is 3 + 4?", fontsize=14)
        page.draw_line((60, 700), (500, 700))
    return doc.tobytes()


def test_the_blank_top_of_every_page_is_covered_and_its_first_line_is_not():
    src = fitz.open(stream=_with_margin(60))
    tops = sc.find_tops(src)
    first = min(r.y0 for r in src[0].search_for("What is"))
    assert set(tops) == {"1", "2"} and sc.STRIP < tops["2"] < sc.STRIP + first * sc.SCALE + 4
    # a page with little or no margin, and one with a whole blank top half, give nothing away
    assert sc.find_tops(fitz.open(stream=_with_margin(14))) == {}
    deep = sc.find_tops(fitz.open(stream=_with_margin(400)))
    assert deep["1"] == round(sc.STRIP + sc.BAND, 1)           # lower down is where work is done

    pdf, meta = sc.stamp_pdf(_with_margin(60), [{"code": CODE, "label": "Maya R.  (#7)"}], "T", name_box="none")
    assert meta["tops"] == tops
    page = fitz.open(stream=pdf, filetype="pdf")[1]
    upright = si.read_page(_scan(page, name=(420, 62, "Maya Rodriguez")))["upright"]
    conn = None
    names = si.names_to_cover(conn, {"assignment_id": "a", "pages": 2, "meta": {"name_rects": {}, "tops": tops}},
                              {"a": (False, None)})
    clean = np.asarray(si.blank_private(upright, names, 2))
    top = int((tops["2"]) * si.K)
    assert (np.asarray(upright)[int(58 * si.K):top] < 140).any() and (clean[:top] < 250).mean() == 0
    line = int((sc.STRIP + first * sc.SCALE) * si.K)
    assert (clean[line:line + 40] < 140).any()                 # the question itself is all there


def test_a_code_that_hangs_below_the_strip_is_covered_too():
    page = si.read_page(_scan(_page()[0]))["upright"]
    clean = np.asarray(si.blank_private(page, {}, 1))
    x0, y0, x1, y1 = (int(v * si.K) for v in sc.QR_RECT)
    assert (clean[y0:y1, x0:x1] < 250).mean() == 0 and si.read_code(Image.fromarray(clean)) is None


# ---------------------------------------------------------------------------
# 4. Two passes of a one-sided scanner
# ---------------------------------------------------------------------------
NAMED = {"A": {"assignment_id": "x", "student_id": "s1"}, "B": {"assignment_id": "x", "student_id": "s2"},
         "C": {"assignment_id": "x", "student_id": "s3"}}
MASTER = {"M": {"assignment_id": "x", "student_id": None}}


def _stack(*files):
    """Pages as ``read_stack`` gives them: one list per PDF; "A1" is page 1 of code A, "-" a blank page."""
    out = []
    for part, pages in enumerate(files):
        for n, name in enumerate(pages, 1):
            base = {"seq": len(out) + 1, "part": part, "file": part, "file_page": n}
            out.append({**base, "status": "blank"} if name == "-" else
                       {**base, "status": "matched", "code": name[0], "page": int(name[1]), "pages": int(name[2] if name[2:] else 2),
                        "class_number": None})
    return out


def test_backs_last_paper_first_or_in_order_are_both_offered_and_neither_is_guessed():
    pages = _stack(["M1", "M1", "M1"], ["M2", "M2", "M2"])
    assert scan_sides.offers(pages, MASTER) == ["reverse", "same"] and scan_sides.proved(pages, MASTER) is None
    scan_sides.pair(pages, "reverse")
    copies, left = si.group_pages(pages, MASTER)
    assert left == [] and [sorted(p["seq"] for p in c["pages"].values()) for c in copies] == [[1, 6], [2, 5], [3, 4]]
    pages = _stack(["M1", "M1", "M1"], ["M2", "M2", "M2"])
    scan_sides.pair(pages, "same")
    copies, _ = si.group_pages(pages, MASTER)
    assert [sorted(p["seq"] for p in c["pages"].values()) for c in copies] == [[1, 4], [2, 5], [3, 6]]


def test_packets_of_two_papers_pair_by_paper_even_when_one_was_flipped():
    fronts, backs = ["M14", "M34", "M14", "M44"], ["M34", "M24", "M44", "M24"]      # the last paper lay face down
    pages = _stack(fronts, backs)
    assert scan_sides.offers(pages, MASTER) == ["reverse"]
    scan_sides.pair(pages, "reverse")
    copies, left = si.group_pages(pages, MASTER)
    assert left == [] and [sorted(c["pages"]) for c in copies] == [[1, 2, 3, 4], [1, 2, 3, 4]]
    assert {p["seq"] for p in copies[0]["pages"].values()} == {1, 8, 2, 7}


def test_named_copies_in_the_pile_settle_the_order_without_asking():
    codes = {**NAMED, **MASTER}
    pages = _stack(["A1", "M1", "B1"], ["B2", "M2", "A2"])
    assert scan_sides.proved(pages, codes) == "reverse"
    assert scan_sides.proved(_stack(["A1", "M1", "B1"], ["A2", "M2", "B2"]), codes) == "same"


def test_stacks_that_are_not_two_passes_are_never_asked_about():
    for files in ([["M1", "M2", "M1", "M2"]],                              # both sides at once
                  [["M14", "M24", "M34", "M44", "M14", "M24"]],            # both sides, one packet short a paper
                  [["M1", "M1", "M1"], ["M2", "M2"]],                      # a back too few: which one is missing is unknown
                  [["M1", "M1"], ["M2", "A2"]],                            # somebody else's back
                  [["M1", "M1", "M1"]]):
        assert scan_sides.offers(_stack(*files), {**MASTER, **NAMED}) == []
    photos = _stack(["M1", "M1"], ["M2", "M2"])
    for p in photos:
        p["part"] = None
    assert scan_sides.offers(photos, MASTER) == []


def test_an_odd_last_page_has_a_blank_back():
    pages = _stack(["M13", "M33", "M13", "M33"], ["-", "M23", "-", "M23"])
    assert scan_sides.offers(pages, MASTER) == ["reverse"]
    assert scan_sides.offers(_stack(["M12", "M12"], ["-", "M22"]), MASTER) == []       # a blank where a page 2 belongs


def test_one_child_never_gets_anothers_back_across_two_pdfs():
    """Fronts of two-paper packets end with a page 3, so the next PDF's pages used to join the last child's copy."""
    pages = _stack(["M14", "M34", "M14", "M34"], ["M24", "M44", "M24", "M44"])
    copies, left = si.group_pages(pages, MASTER)
    assert [sorted(c["pages"]) for c in copies] == [[1, 3], [1, 3]] and len(left) == 4


# ---------------------------------------------------------------------------
# 5. Looked over before anything is graded
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def room():
    a, b = _register("check"), _register("checkb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Ortiz"), (3, "Cy Lee"), (4, "Dee Fox")])
    return {"a": a, "b": b, "cid": cid, "kids": kids}


@pytest.fixture
def reader(monkeypatch):
    sent: list = []

    def fake(pages, questions):
        sent.append(pages)
        return {"responses": {"1": "7", "2": "11", "3": "12"}, "confidence": {"1": 0.9, "2": 0.9, "3": 0.9},
                "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    return sent


def _class_set(room, aid):
    made = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(room["a"]), timeout=120,
                     params={"class_id": room["cid"]}).json()
    return fitz.open(stream=_stored_pdf(made["storage_key"]), filetype="pdf")


def _open(room):
    return httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(room["a"]), json={}, timeout=15).json()["batch_id"]


def _add(room, batch, name, images):
    r = httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(room["a"]), timeout=60,
                   files={"file": (name, _pdf_of(images), "application/pdf")})
    r.raise_for_status()
    return r.json()["file_id"]


def _check(room, batch, **body):
    """Ask for the check as the page does, then run it here (the job is the same one)."""
    r = httpx.post(f"{API}/api/v1/scan-batches/{batch}/check", headers=_auth(room["a"]), json=body, timeout=15)
    assert r.status_code == 200 and r.json()["status"] == "checking"
    for _ in range(60):
        view = _view(room, batch)
        if view["status"] == "open":
            return view
        import time
        time.sleep(0.5)
    raise AssertionError("the check never ended")


def _view(room, batch):
    return httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(room["a"]), timeout=30).json()


def test_a_second_pdf_joins_the_stack_and_nothing_is_graded_in_between(room, reader):
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    doc = _class_set(room, aid)
    fronts = [_scan(doc[2 * i]) for i in range(3)]                          # the fourth child handed nothing in
    backs = [_scan(doc[2 * i + 1]) for i in (2, 1, 0)]
    batch = _open(room)
    one = _add(room, batch, "front.pdf", fronts)
    view = _check(room, batch)
    check = view["checked"]
    assert (check["papers"], check["complete"], check["pages"]) == (3, 0, 3)
    assert check["sheets"][0]["missing_from_all"] == [2] and check["problems"] == []
    assert check["absent"] == [{"assignment_id": aid, "class": "Scan test", "students": ["Dee Fox  (#4)"]}]
    assert [f["filename"] for f in view["file_list"]] == ["front.pdf"] and view["file_list"][0]["read"] is True
    assert reader == [] and view["copies"] == []
    assert _sql("SELECT COUNT(*) FROM submissions WHERE assignment_id = %s::uuid", aid) == [(0,)]
    assert _sql("SELECT COUNT(*) FROM scan_pages WHERE batch_id = %s::uuid", batch) == [(0,)]

    _add(room, batch, "back.pdf", backs)
    check = _check(room, batch)["checked"]
    assert (check["papers"], check["complete"], check["incomplete"]) == (3, 3, [])
    assert [(f["filename"], f["pages"], f["read"]) for f in check["files"]] == [("front.pdf", 3, 3), ("back.pdf", 3, 3)]
    # the first file was read once: what was read is kept with it
    kept = _sql("SELECT reading->'pages' FROM scan_files WHERE file_id = %s::uuid", one)[0][0]
    assert len(kept) == 3 and all(p["status"] == "matched" for p in kept)

    summary = si.process_batch(batch)
    assert (summary["submissions"], summary["needs_review"], summary["matched"]) == (3, 0, 6) and len(reader) == 3
    assert all(len(p) == 2 for p in reader)
    done = _view(room, batch)
    assert done["status"] == "done" and done["checked"] is None            # names are not kept in a second place


def test_grading_reads_no_page_a_second_time(room, reader, monkeypatch):
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    doc = _class_set(room, aid)
    batch = _open(room)
    _add(room, batch, "all.pdf", [_scan(doc[0]), _scan(doc[1])])
    _check(room, batch)
    monkeypatch.setattr(si, "locate_page", lambda img, **how: pytest.fail("this page was read already"))
    assert si.process_batch(batch)["submissions"] == 1


def _scanned_pdf(images, mode: str) -> bytes:
    """A copier's PDF: one picture a page, saved in black and white (one bit) or in grayscale."""
    buf = io.BytesIO()
    pages = [im.convert(mode) for im in images]
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=300.0)
    return buf.getvalue()


def test_a_black_and_white_scan_is_named_and_grayscale_is_not(room):
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    doc = _class_set(room, aid)
    big = [_scan(doc[i], dpi=300) for i in (0, 1)]
    batch = _open(room)
    for name, mode in (("bw.pdf", "1"), ("gray.pdf", "L")):
        httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(room["a"]), timeout=60,
                   files={"file": (name, _scanned_pdf(big, mode), "application/pdf")}).raise_for_status()
    files = {f["filename"]: f for f in _check(room, batch)["checked"]["files"]}
    assert (files["bw.pdf"]["black_white"], files["gray.pdf"]["black_white"]) == (True, False)
    assert files["bw.pdf"]["read"] == 2                                     # it is still read, and can be graded
    assert not files["gray.pdf"]["low_dpi"]
    coarse = fitz.open()                                                    # a Letter page holding a 100 dpi picture
    png = io.BytesIO()
    _scan(doc[0], dpi=100).save(png, format="PNG")
    coarse.new_page(width=612, height=792).insert_image(fitz.Rect(0, 0, 612, 792), stream=png.getvalue())
    assert si.how_scanned(coarse) == {"scanned": 1, "black_white": 0, "low_dpi": 1}
    made = fitz.open(stream=_source_pdf(1))                                 # a page a program made has no picture
    assert si.how_scanned(made)["scanned"] == 0


def test_a_file_can_be_taken_out_and_only_by_its_teacher(room):
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    doc = _class_set(room, aid)
    batch = _open(room)
    keep = _add(room, batch, "front.pdf", [_scan(doc[0])])
    wrong = _add(room, batch, "holiday.pdf", [Image.new("L", (1275, 1650), 250)])
    url = f"{API}/api/v1/scan-batches/{batch}/files/{wrong}"
    assert httpx.delete(url, headers=_auth(room["b"]), timeout=15).status_code == 403
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/check", headers=_auth(room["b"]), json={}, timeout=15).status_code == 403
    assert httpx.delete(url, headers=_auth(room["a"]), timeout=15).status_code == 200
    assert httpx.delete(url, headers=_auth(room["a"]), timeout=15).status_code == 404
    assert [f["file_id"] for f in _view(room, batch)["file_list"]] == [keep]
    # the next file does not take the removed one's place in storage
    _add(room, batch, "back.pdf", [_scan(doc[1])])
    keys = [k for (k,) in _sql("SELECT storage_key FROM scan_files WHERE batch_id = %s::uuid ORDER BY seq", batch)]
    assert len(set(keys)) == 2 and _check(room, batch)["checked"]["complete"] == 1


def test_forty_bad_pages_are_one_line_with_a_reason(room):
    batch = _open(room)
    busy = Image.new("L", (1275, 1650), 255)
    draw = ImageDraw.Draw(busy)
    for y in range(120, 1500, 30):
        draw.line([(120, y), (1100, y)], fill=0, width=4)
    _add(room, batch, "other.pdf", [busy] * 5)
    check = _check(room, batch)["checked"]
    assert check["papers"] == 0
    # pages with no code are counted on their own card, where the teacher can say which sheet they are (Phase 181)
    assert check["problems"] == [] and check["uncoded"]["pages"] == 5
    si.process_batch(batch)
    groups = _view(room, batch)["problem_groups"]
    assert [(g["count"], g["where"]) for g in groups] == [(5, "other.pdf, pages 1–5")]


def test_masters_from_a_one_sided_scanner_wait_for_one_answer_then_grade(room, reader):
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(room["a"]), timeout=120,
                  params={"class_id": room["cid"], "kind": "master"}).json()
    doc = fitz.open(stream=_stored_pdf(r["storage_key"]), filetype="pdf")

    def back(mark):                                                          # each child's own mark, to follow the paper
        img = _scan(doc[1])
        ImageDraw.Draw(img).rectangle([300, 900 + mark * 100, 360, 960 + mark * 100], fill=0)
        return img

    batch = _open(room)
    _add(room, batch, "front.pdf", [_scan(doc[0], number=n) for n in (1, 2, 3)])
    _add(room, batch, "back.pdf", [back(n) for n in (3, 2, 1)])
    check = _check(room, batch)["checked"]
    assert check["papers"] == 0 and check["sides"] == {"offers": ["reverse", "same"], "chosen": None, "waiting": 6}
    assert "scanned one side at a time" in check["problems"][0]["note"]

    check = _check(room, batch, sides="reverse")["checked"]
    assert (check["papers"], check["complete"], check["sides"]["waiting"]) == (3, 3, 0)
    summary = si.process_batch(batch)
    assert (summary["submissions"], summary["needs_pairing"]) == (3, 0)
    for child, pages in enumerate(reader, 1):                                # the front of child n with the back of child n
        arr = np.asarray(Image.open(io.BytesIO(pages[1])).convert("L"))
        seen = [n for n in (1, 2, 3) if arr[910 + n * 100:950 + n * 100, 310:350].mean() < 90]
        assert seen == [child]


def test_a_stack_nobody_was_asked_about_holds_the_unpaired_copies(room, reader):
    """A paired scanner sends files and completes the batch with no check in between."""
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"])
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(room["a"]), timeout=120,
                  params={"class_id": room["cid"], "kind": "master"}).json()
    doc = fitz.open(stream=_stored_pdf(r["storage_key"]), filetype="pdf")
    batch = _open(room)
    _add(room, batch, "front.pdf", [_scan(doc[0], number=n) for n in (1, 2)])
    _add(room, batch, "back.pdf", [_scan(doc[1]) for _ in (1, 2)])
    summary = si.process_batch(batch)
    assert (summary["needs_pairing"], summary["submissions"]) == (4, 0) and reader == []


def test_one_sheet_of_a_mixed_stack_can_be_graded_alone(room, reader):
    first, second = (_new_assignment(room["a"]["teacher_id"], room["cid"]) for _ in range(2))
    stack = [_scan(d[p]) for d in (_class_set(room, first), _class_set(room, second)) for p in (0, 1)]
    batch = _open(room)
    _add(room, batch, "mixed.pdf", stack)
    check = _check(room, batch)["checked"]
    assert {s["assignment_id"] for s in check["sheets"]} == {first, second} and check["complete"] == 2
    url = f"{API}/api/v1/scan-batches/{batch}/complete"
    theirs = _new_assignment(room["b"]["teacher_id"], None)
    assert httpx.post(url, headers=_auth(room["a"]), json={"assignment_id": theirs}, timeout=15).status_code == 403
    _sql("UPDATE scan_batches SET assignment_id = %s::uuid WHERE batch_id = %s::uuid RETURNING 1", first, batch)
    summary = si.process_batch(batch)
    assert (summary["submissions"], summary["wrong_assignment"]) == (1, 2)


def test_a_device_never_sees_the_report(room):
    made = httpx.post(f"{API}/api/v1/scan-devices", headers=_auth(room["a"]), json={"name": "Scanner"}, timeout=15).json()
    token = httpx.post(f"{API}/api/v1/scan-devices/pair", json={"code": made["pairing_code"]}, timeout=15).json()["token"]
    head = {"X-Lulia-Device": token}
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=head, json={}, timeout=15).json()["batch_id"]
    _sql("UPDATE scan_batches SET checked = '{\"incomplete\": [{\"label\": \"Ava Stone\"}]}' WHERE batch_id = %s::uuid RETURNING 1", batch)
    assert "Ava" not in httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=head, timeout=15).text


def test_a_check_that_stopped_partway_can_be_asked_for_again(room):
    batch = _open(room)
    _sql("UPDATE scan_batches SET status = 'checking', heartbeat_at = NOW() - INTERVAL '1 hour' WHERE batch_id = %s::uuid RETURNING 1", batch)
    view = _view(room, batch)
    assert view["status"] == "open" and "Try it again" in view["checked"]["error"]
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/complete", headers=_auth(room["a"]), timeout=15).status_code == 409


# ---------------------------------------------------------------------------
# 6. Pictures of unread pages do not stay
# ---------------------------------------------------------------------------
def test_pictures_of_unread_pages_are_deleted_after_two_weeks_and_nothing_else_is(room):
    from src.lms_agents.tools import storage
    batch, bucket = _open(room), si.scans_bucket()
    keys = {name: f"scan-batches/{batch}/{name}.jpg" for name in ("unread/1", "unread/2", "copy001/p1")}
    for key in keys.values():
        storage.put_bytes(bucket, key, b"x", content_type="image/jpeg")
    for name, status, age in (("unread/1", "unreadable", 15), ("unread/2", "unreadable", 3), ("copy001/p1", "matched", 200)):
        _sql("INSERT INTO scan_pages (batch_id, seq, status, storage_key, created_at) VALUES (%s::uuid, 1, %s, %s, "
             "NOW() - make_interval(days => %s)) RETURNING 1", batch, status, keys[name], age)
    assert scan_check.forget_unread() >= 1
    assert [storage.exists(bucket, keys[n]) for n in ("unread/1", "unread/2", "copy001/p1")] == [False, True, True]
    left = _sql("SELECT status, storage_key FROM scan_pages WHERE batch_id = %s::uuid ORDER BY created_at", batch)
    assert left == [("matched", keys["copy001/p1"]), ("unreadable", None), ("unreadable", keys["unread/2"])]


def test_the_cleanup_runs_every_night():
    from src.lms_agents.inngest.functions import all_functions, scan_cleanup
    assert scan_cleanup in all_functions


def test_a_page_list_reads_plainly():
    runs = scan_check._runs
    assert (runs([1, 2, 3, 7]), runs([4]), runs([])) == ("1–3, 7", "4", "")
    groups = scan_check.group_problems([
        {"status": "unreadable", "note": "n", "filename": "a.pdf", "file_page": 1, "seq": 1},
        {"status": "unreadable", "note": "n", "filename": "b.pdf", "file_page": 4, "seq": 9},
        {"status": "orphan", "note": "o", "filename": None, "file_page": None, "seq": 3},
    ])
    assert [(g["count"], g["where"]) for g in groups] == [(2, "a.pdf, page 1; b.pdf, page 4"), (1, "page 3 of the stack")]
    assert uuid and get_connection


# ---------------------------------------------------------------------------
# 7. A stack the teacher says is not Lulia sheets (2026-12-08)
#
# Brian watched "Reading the codes" for most of a minute on a publisher's quiz and asked whether a teacher can
# "tell lulia that it is not Lulia material being scanned so it skips trying to read code that isnt there". A
# page with no code is the slowest page there is: the three searches for a damaged code are nearly all of it.
# ---------------------------------------------------------------------------
def _somebody_elses(n: int = 0):
    page = Image.new("L", (1275, 1650), 255)
    draw = ImageDraw.Draw(page)
    for y in range(120, 1500, 40):
        draw.text((120, y), f"Somebody else's worksheet {n}, question and answer", fill=0)
        draw.line([(120, y + 24), (1100, y + 24)], fill=0, width=2)
    return page


class _Kept:
    def __init__(self, files):
        self.files = files

    def get_to_fileobj(self, bucket, key, buf):
        buf.write(self.files[key])


def test_the_quick_look_reads_a_whole_code_and_hunts_for_nothing_else(monkeypatch):
    clean = _scan(_page()[0])
    full, quick = si.locate_page(clean), si.locate_page(clean, quick=True)
    assert quick["status"] == "matched" and quick == full            # a whole code costs nothing to read: it is read
    # A Lulia page whose code is gone is "damaged" when it is searched. The quick look does not search, so it is
    # a page with no code like any other (this one has next to nothing printed on it, so it is a blank back).
    gone = _scan(_page(monkeypatch)[0])
    ImageDraw.Draw(gone).rectangle([540 * si.K, 0, sc.PAGE_W * si.K, 62 * si.K], fill=255)
    assert si.locate_page(gone) == {"status": "unreadable", "why": "damaged"}
    assert si.locate_page(gone, quick=True) == {"status": "blank"}
    # None of the slow searches runs: the barcode reader sees the whole page once and no enlarged corner.
    looks: list = []
    real = si._barcodes
    monkeypatch.setattr(si, "_barcodes", lambda img: looks.append(img.size) or real(img))
    for name in ("rebuild_code", "looks_like_lulia"):
        monkeypatch.setattr(si, name, lambda img, name=name: pytest.fail(f"the quick look ran {name}"))
    assert si.locate_page(_somebody_elses(), quick=True) == {"status": "unreadable", "why": "no_code"}
    assert looks == [(1275, 1650)]
    assert si.locate_page(Image.new("L", (1275, 1650), 250), quick=True) == {"status": "blank"}


def test_saying_so_while_a_file_is_read_quickens_the_pages_still_to_come(monkeypatch):
    stack = si.Stack([{"storage_key": "k", "reading": None}], _Kept({"k": _pdf_of([_somebody_elses(n) for n in range(4)])}))
    how: list = []
    real = si.locate_page
    monkeypatch.setattr(si, "locate_page", lambda img, quick=False: how.append(quick) or real(img, quick))
    said = iter([False, False, True])                      # the teacher presses Skip as the third page comes up
    try:
        out = si._read_file(stack, 0, lambda: None, lambda: next(said))
    finally:
        stack.close()
    assert how == [False, False, True, True]               # and is not asked again once it is said
    assert out["quick"] is True and [p["status"] for p in out["pages"]] == ["unreadable"] * 4
    # A file whose every page has a whole code loses nothing to the quick look, so it is never read again for it.
    coded = si.Stack([{"storage_key": "k", "reading": None}], _Kept({"k": _pdf_of([_scan(_page()[0])])}))
    try:
        out = si._read_file(coded, 0, lambda: None, lambda: True)
    finally:
        coded.close()
    assert "quick" not in out and out["pages"][0]["status"] == "matched"


def _quick_files(batch) -> list:
    return [r[0] for r in _sql("SELECT reading->>'quick' FROM scan_files WHERE batch_id = %s::uuid ORDER BY seq", batch)]


def _until_open(room, batch):
    import time
    for _ in range(60):
        view = _view(room, batch)
        if view["status"] == "open":
            return view
        time.sleep(0.5)
    raise AssertionError("the check never ended")


def test_a_teacher_says_a_stack_is_not_lulia_sheets_and_can_take_it_back(room):
    put = lambda who, value, batch: httpx.put(f"{API}/api/v1/scan-batches/{batch}/no-codes", headers=_auth(room[who]),  # noqa: E731
                                              json={"no_codes": value}, timeout=15)
    assert _view(room, _open(room))["no_codes"] is False             # nobody said so: every stack before this
    made = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(room["a"]), json={"no_codes": True}, timeout=15).json()
    batch = made["batch_id"]
    assert made["no_codes"] is True and _view(room, batch)["no_codes"] is True
    _add(room, batch, "quiz.pdf", [_somebody_elses(n) for n in range(3)])
    view = _check(room, batch)
    assert view["checked"]["uncoded"]["pages"] == 3 and view["no_codes"] is True
    assert _quick_files(batch) == ["true"]                           # given the quick look only, and kept as that

    # Taken back: a damaged Lulia code was never looked for on that file, so it is read again in full.
    r = put("a", False, batch)
    assert r.status_code == 200 and r.json() == {"batch_id": batch, "no_codes": False, "status": "checking"}
    view = _until_open(room, batch)
    assert view["no_codes"] is False and view["checked"]["uncoded"]["pages"] == 3
    assert _quick_files(batch) == [None]

    # Said once everything is read in full: nothing is read again, and it is kept for the next file and the card.
    r = put("a", True, batch)
    assert r.status_code == 200 and r.json()["status"] == "open"
    assert _view(room, batch)["no_codes"] is True and _quick_files(batch) == [None]

    # It is the stack's own teacher's to say, and only while files can still be added.
    assert put("b", True, batch).status_code == 403
    _sql("UPDATE scan_batches SET status = 'processing', heartbeat_at = NOW() WHERE batch_id = %s::uuid RETURNING 1", batch)
    assert put("a", False, batch).status_code == 409
