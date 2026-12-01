"""A worksheet a scanner stored sideways, with a mark that turns it when shown (Phase 128).

Brian's own sheet looked upright in Lulia and printed sideways, cut off, under its codes. The
name box Lulia blanks before a scan is read was in the wrong place too, so this is also decision 10.

Run: docker compose exec api pytest tests/test_turned_pages.py -v
"""
from __future__ import annotations

import httpx
import pytest

from src.lms_agents.tools import own_sheets as own
from src.lms_agents.tools import scan_ingest as si
from src.lms_agents.tools import sheet_codes as sc
from tests.test_own_sheets import BASE, CHECK, READING, _client, _create, _sheet_pdf
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

TURNS = (90, 180, 270)
CODE = [{"code": "ABCDEFGHJK", "label": "Student 1"}]


def _turned(pdf: bytes, turn: int, *, margin: float = 0) -> bytes:
    """The same page stored turned, with the mark that shows it upright; ``margin`` adds a crop box."""
    import fitz
    src = fitz.open(stream=pdf)
    w, h = src[0].rect.width, src[0].rect.height
    if turn in (90, 270):
        w, h = h, w
    out = fitz.open()
    page = out.new_page(width=w + 2 * margin, height=h + 2 * margin)
    page.show_pdf_page(fitz.Rect(margin, margin, margin + w, margin + h), src, 0, rotate=turn)
    if margin:
        page.set_cropbox(fitz.Rect(margin, margin, margin + w, margin + h))
    page.set_rotation(turn)
    return out.tobytes()


def _grey(pdf: bytes, page: int = 0):
    import fitz
    from PIL import Image
    pix = fitz.open(stream=pdf)[page].get_pixmap(dpi=60, colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _same(a: bytes, b: bytes, page_a: int = 0, page_b: int = 0) -> bool:
    """Two pages look the same: the same size, and all but stray anti-aliasing alike."""
    from PIL import ImageChops
    x, y = _grey(a, page_a), _grey(b, page_b)
    if abs(x.width - y.width) > 1 or abs(x.height - y.height) > 1:
        return False
    diff = ImageChops.difference(x, y.resize(x.size))
    return sum(1 for v in diff.getdata() if v > 120) < 0.002 * x.width * x.height


# ---------------------------------------------------------------------------
# 1. Pages
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("turn", TURNS)
@pytest.mark.parametrize("margin", (0, 30))
def test_a_turned_page_is_stored_as_it_is_shown(turn, margin):
    import fitz
    plain = _sheet_pdf()
    stored = _turned(plain, turn, margin=margin)
    assert _same(stored, plain)                                              # it always looked upright on screen
    fixed = sc.upright(stored)
    page = fitz.open(stream=fixed)[0]
    assert page.rotation == 0 and (round(page.rect.width), round(page.rect.height)) == (612, 792)
    assert _same(fixed, plain)
    assert own.text_name_box(fixed) == pytest.approx(own.text_name_box(plain), abs=0.01)   # text is still text


def test_upright_pages_are_left_exactly_alone_and_a_mixed_file_keeps_its_order():
    import fitz
    plain = _sheet_pdf()
    assert sc.upright(plain) is plain
    second = fitz.open()
    second.new_page(width=792, height=612).insert_text((60, 60), "A wide page", fontsize=20)      # wide on purpose
    mixed = fitz.open(stream=_turned(plain, 270))
    mixed.insert_pdf(second)
    mixed.insert_pdf(fitz.open(stream=_turned(plain, 90)))
    fixed = sc.upright(mixed.tobytes())
    pages = fitz.open(stream=fixed)
    assert [(round(p.rect.width), round(p.rect.height), p.rotation) for p in pages] == [(612, 792, 0), (792, 612, 0), (612, 792, 0)]
    assert _same(fixed, plain, 0) and _same(fixed, second.tobytes(), 1) and _same(fixed, plain, 2)


@pytest.mark.parametrize("turn", TURNS)
def test_a_turned_page_prints_like_an_upright_one_with_its_name_under_the_box(turn):
    import fitz
    plain, stored = _sheet_pdf(), _turned(_sheet_pdf(), turn)
    for box in (None, [0.05, 0.02, 0.62, 0.09]):                             # found in the text, and drawn by the teacher
        good, good_meta = sc.stamp_pdf(plain, CODE, "Adding", name_box=box)
        printed, meta = sc.stamp_pdf(stored, CODE, "Adding", name_box=box)
        assert _same(printed, good)
        assert meta["name_rect"] == pytest.approx(good_meta["name_rect"], abs=2)
        name = fitz.open(stream=printed)[0].search_for("Name")[0]
        assert fitz.Rect(meta["name_rect"]).contains(fitz.Point((name.x0 + name.x1) / 2, (name.y0 + name.y1) / 2))


def test_an_upload_is_stored_upright():
    import fitz
    stored = own.pages_pdf([("scan.pdf", _turned(_sheet_pdf(), 270))])
    assert fitz.open(stream=stored)[0].rotation == 0 and _same(stored, _sheet_pdf())


# ---------------------------------------------------------------------------
# 2. A sheet uploaded before this was fixed
# ---------------------------------------------------------------------------
NEW = ("looked", "name_boxes", "names_all")                                  # kept since Phase 128


def _as_stored_before(aid: str, *, turn: int, name_from: str = "text") -> None:
    """Put an own sheet back as it was stored before: turned pages, and what a text search said of them."""
    teacher, paths = _sql("SELECT teacher_id::text, file_paths FROM assignments WHERE assignment_id = %s::uuid", aid)[0]
    stored = _turned(_sheet_pdf(), turn)
    meta = {**paths["own_sheet"], "pdf_key": own.store_pdf(teacher, stored), "name_from": name_from,
            "name_box": own.text_name_box(stored) if name_from == "text" else [0.05, 0.02, 0.62, 0.09]}
    for field in NEW:
        meta.pop(field, None)
    import json
    _sql("UPDATE assignments SET file_paths = %s::jsonb WHERE assignment_id = %s::uuid RETURNING 1",
         json.dumps({**paths, "own_sheet": meta}), aid)


def _meta(aid: str):
    paths, version = _sql("SELECT file_paths, version FROM assignments WHERE assignment_id = %s::uuid", aid)[0]
    return paths["own_sheet"], version


@pytest.fixture(scope="module")
def room():
    a, b = _register("turna"), _register("turnb")
    cid = _new_class(a)
    _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Vale")])
    return {"a": a, "b": b, "cid": cid}


def _new_sheet(room) -> str:
    return _create(room["a"], room["cid"], [("adding.pdf", _sheet_pdf())], _client(READING, CHECK))


def _print(room, aid):
    r = httpx.post(f"{API}/api/v1/assignments/{aid}/print", headers=_auth(room["a"]), timeout=120,
                   json={"class_id": room["cid"], "kind": "class_set"})
    assert r.status_code == 200, r.text
    return r.json()


def test_opening_an_old_sheet_puts_it_right_once(room):
    aid = _new_sheet(room)
    _as_stored_before(aid, turn=270)
    wrong, version = _meta(aid)
    assert wrong["name_box"][0] > 0.9                                        # it was trusted, and it was wrong
    sheet = httpx.get(f"{BASE}/{aid}", headers=_auth(room["a"]), timeout=60).json()
    fixed, now = _meta(aid)
    assert sheet["name_boxes"] == fixed["name_boxes"] and len(fixed["name_boxes"]) == 1
    assert fixed["name_box"] == fixed["name_boxes"][0]["box"] == pytest.approx(own.found_names(_sheet_pdf())[0][0]["box"], abs=0.01)
    assert sheet["ready"] is True and now == version + 1 and fixed["pdf_key"] != wrong["pdf_key"]
    assert _same(own.read_pdf(fixed["pdf_key"]), _sheet_pdf())
    httpx.get(f"{BASE}/{aid}", headers=_auth(room["a"]), timeout=60)
    assert _meta(aid) == (fixed, now)                                        # looked at once


def test_a_name_box_the_teacher_drew_stays_and_an_upright_sheet_keeps_its_version(room):
    aid = _new_sheet(room)
    _as_stored_before(aid, turn=90, name_from="teacher")
    httpx.get(f"{API}/api/v1/assignments/{aid}/print-options", headers=_auth(room["a"]), timeout=60)
    meta, version = _meta(aid)
    assert meta["name_boxes"] == [{"page": 1, "box": [0.05, 0.02, 0.62, 0.09]}] and meta["name_from"] == "teacher"
    assert version == 2 and own.names_settled(meta)                          # one page: they saw all of it
    plain = _new_sheet(room)
    meta, version = _meta(plain)
    for field in NEW:
        _sql("UPDATE assignments SET file_paths = file_paths #- %s::text[] WHERE assignment_id = %s::uuid RETURNING 1",
             ["own_sheet", field], plain)
    httpx.get(f"{BASE}/{plain}", headers=_auth(room["a"]), timeout=60)
    assert _meta(plain) == (meta, version)


def test_an_old_sheet_is_put_right_before_it_prints_and_only_for_its_teacher(room):
    aid = _new_sheet(room)
    _as_stored_before(aid, turn=270)
    before = _meta(aid)
    assert httpx.get(f"{BASE}/{aid}", headers=_auth(room["b"]), timeout=30).status_code in (403, 404)
    assert _meta(aid) == before
    printed = _print(room, aid)
    assert printed["coded"] is True and _meta(aid)[1] == 2
    rects = [m["name_rect"] for (m,) in _sql("SELECT meta FROM sheet_codes WHERE assignment_id = %s::uuid AND version = 2", aid)]
    good = sc.stamp_pdf(_sheet_pdf(), CODE, "T")[1]["name_rect"]
    assert len(rects) == 2 and all(r == pytest.approx(good, abs=8) for r in rects)


def test_a_copy_printed_sideways_is_held_and_never_read(room, monkeypatch):
    import fitz
    aid = _new_sheet(room)
    _print(room, aid)                                                        # codes are on paper
    _as_stored_before(aid, turn=90)
    code = _sql("SELECT code FROM sheet_codes WHERE assignment_id = %s::uuid AND student_id IS NOT NULL LIMIT 1", aid)[0][0]
    # What that print looked like: the page placed as stored, its Name line outside the box.
    turned = fitz.open(stream=_turned(_sheet_pdf(), 90))
    turned[0].set_rotation(0)
    sideways, _ = sc.stamp_pdf(turned.tobytes(), [{"code": code, "label": "Ava Stone  (#1)"}], "T", name_box="none")
    pix = fitz.open(stream=sideways)[0].get_pixmap(dpi=150)

    monkeypatch.setattr(si, "_grade_copy", lambda *a, **k: pytest.fail("a sideways copy must not be graded"))
    stored: list[str] = []

    class _Storage:
        @staticmethod
        def get_to_fileobj(bucket, key, buf):
            buf.write(pix.tobytes("png"))

        @staticmethod
        def put_bytes(bucket, key, data, **kw):
            stored.append(key)

    from src.lms_agents.tools.db import get_connection
    batch = _sql("INSERT INTO scan_batches (teacher_id, status) VALUES (%s::uuid, 'processing') RETURNING batch_id::text",
                 room["a"]["teacher_id"])[0][0]
    conn = get_connection()
    try:
        counts = si._process(conn, {"batch_id": batch, "teacher_id": room["a"]["teacher_id"], "assignment_id": None, "class_id": None},
                             [{"storage_key": "x", "filename": "stack.png"}], _Storage)
    finally:
        conn.close()
    assert counts["pages"] == 1 and counts["unknown_code"] == 1 and counts["copies"] == 0 and stored == []
    note, status = _sql("SELECT note, status FROM scan_pages WHERE batch_id = %s::uuid", batch)[0]
    assert status == "unknown_code" and "printed sideways" in note and "Print the sheet again" in note
    assert own.looked(_meta(aid)[0])                                         # the scan itself put the sheet right
