"""Names are covered on every page of a scanned copy before it is read (Phase 128, decision 10).

Only page 1 was. A teacher's own sheet can have a Name line on every page, or two on one page, and
so do Lulia's own packets and the recording sheet of task cards.

Run: docker compose exec api pytest tests/test_names_every_page.py -v
"""
from __future__ import annotations

import io
import json

import fitz
import httpx
import numpy as np
import pytest

from src.lms_agents.tools import own_sheets as own
from src.lms_agents.tools import scan_ingest as si
from src.lms_agents.tools import sheet_codes as sc
from tests.test_own_sheets import BASE, CHECK, READING, _client, _create
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register

BOXES = [{"page": 1, "box": [0.05, 0.04, 0.6, 0.1]}, {"page": 2, "box": [0.05, 0.04, 0.6, 0.1]},
         {"page": 3, "box": [0.05, 0.04, 0.6, 0.1]}, {"page": 3, "box": [0.05, 0.5, 0.6, 0.56]}]


def _pages(*pages) -> bytes:
    """A PDF; each page is a list of (y, text)."""
    doc = fitz.open()
    for lines in pages:
        page = doc.new_page(width=612, height=792)
        for y, text in lines:
            page.insert_text((40, y), text, fontsize=12)
    return doc.tobytes()


HEADER = (60, "Name: ______________________  Date: ________")
TASKS = [HEADER, (140, "1. Which coordinate is the same? ________"), (200, "2. Name the quadrant of (2, 3). ________")]


def _three_pages() -> bytes:
    """Like Brian's file: a Name line on every page, and two tickets on the last."""
    return _pages([HEADER, *TASKS[1:]], TASKS, [*TASKS, (410, HEADER[1]), (470, "1. Plot and label the point.")])


def _as_pictures(pdf: bytes) -> bytes:
    out = fitz.open()
    src = fitz.open(stream=pdf)
    for p in src:
        page = out.new_page(width=612, height=792)
        page.insert_image(page.rect, stream=p.get_pixmap(dpi=100).tobytes("png"))
    return out.tobytes(deflate=True)


# ---------------------------------------------------------------------------
# 1. Finding Name lines
# ---------------------------------------------------------------------------
def test_a_label_is_a_name_line_and_a_sentence_is_not():
    page = fitz.open(stream=_pages([
        (60, "Name: ______________ Period: ____"), (110, "Partner's name ____________"), (160, "Name the quadrant of (2, 3)."),
        (210, "What is its name?"), (260, "Students name shapes every day."), (310, "Names: ________ and ________"),
    ]))[0]
    tops = [round(r.y0) for r in sc.name_lines_on(page, labels=True)]
    assert len(tops) == 3 and tops == sorted(tops) and tops[0] < 60 < tops[1] < 110 and 260 < tops[2] < 310
    first = sc.name_lines_on(page, labels=True)[0]
    assert first.x1 < page.search_for("Period")[0].x0                        # it stops at the next label
    assert sc.name_lines_on(page) == []                                      # Lulia's own sheets: Name and Date together


def test_every_place_is_found_and_only_a_plain_text_sheet_is_sure():
    boxes, sure = own.found_names(_pages(TASKS, TASKS, TASKS))
    assert sure and [b["page"] for b in boxes] == [1, 2, 3]
    boxes, sure = own.found_names(_three_pages())                            # a second ticket halfway down page 3
    assert not sure and [b["page"] for b in boxes] == [1, 2, 3, 3]
    assert own.found_names(_pages(TASKS, TASKS[1:]))[1]                      # page 2 has no Name line: it is text, so that is known
    assert not own.found_names(_pages(TASKS[1:]))[1]                         # page 1 with none is always the teacher's to say
    seen = {"name_lines": [{"page": 2, "box": [0.05, 0.6, 0.5, 0.62]}]}
    boxes, sure = own.found_names(_pages(TASKS, TASKS), seen)                # the reader saw one the text does not name
    assert not sure and [b["page"] for b in boxes] == [1, 2, 2]


def test_picture_pages_take_the_readers_word_as_a_guess():
    seen = {"name_line": [0.05, 0.06, 0.5, 0.08],                            # page 1 in the old shape
            "name_lines": [{"page": 2, "box": [0.05, 0.06, 0.5, 0.08]}, {"page": "3", "box": [0.05, 0.5, 0.5, 0.52]},
                           {"page": 9, "box": [0, 0, 1, 1]}, {"page": 1.5, "box": None}, "x"]}
    boxes, sure = own.found_names(_as_pictures(_three_pages()), seen)
    assert not sure and [b["page"] for b in boxes] == [1, 2, 3]
    assert own.found_names(_as_pictures(_three_pages())) == ([], False)
    assert "EVERY place on ANY worksheet page" in own._prompt(4, 0)


@pytest.mark.parametrize("grade", [None, "1", "4", "8", "11"])
def test_lulias_own_packets_and_task_cards_show_every_name_line(grade):
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    from src.lms_agents.tools.template_renderer import render_template
    questions = [{"question_number": n, "question_text": f"{n} + 4", "answer": str(n + 4), "points": 1} for n in range(1, 21)]
    meta = {"grade": grade} if grade else None
    packet = fitz.open(stream=html_to_pdf_bytes(render_template("homework_packet", {"title": "Adding", "questions": questions}, meta=meta)))
    rects = sc.find_name_rects(packet)
    labelled = {str(i + 1) for i in range(len(packet))
                if any(a.y0 < 250 and abs(a.y0 - d.y0) < 6 for a in packet[i].search_for("Name") for d in packet[i].search_for("Date"))}
    assert len(labelled) >= 4 and labelled <= set(rects)                     # the cover and the nights
    for number, found in rects.items():
        page = packet[int(number) - 1]
        for label in (r for r in page.search_for("Name") if r.y1 < 250):
            box = sc.to_stamped(page, label)
            assert any(sc._overlap(box, r) for r in found)
    cards = fitz.open(stream=html_to_pdf_bytes(render_template("task_cards", {"title": "Adding", "questions": questions[:8]}, meta=meta)))
    assert [n for n in sc.find_name_rects(cards) if int(n) > 1]              # the recording sheet


def test_an_answer_line_that_says_name_is_never_covered_on_lulias_sheets():
    doc = fitz.open(stream=_pages([HEADER, (200, "1. Write the shape's name."), (240, "Name: ____________")],
                                  [(120, "2. Name ____________")]))
    assert sc.find_name_rects(doc) == {"1": [sc.find_name_rect(doc[0])]}


# ---------------------------------------------------------------------------
# 2. Covering them
# ---------------------------------------------------------------------------
def test_every_box_on_every_page_is_white_and_the_rest_is_kept():
    from PIL import Image, ImageDraw
    names = {"1": [[40, 80, 300, 120]], "3": [[40, 80, 300, 120], [40, 400, 300, 440]]}
    page = Image.new("L", (si.OUT_W, si.OUT_H), 255)
    draw = ImageDraw.Draw(page)
    for y in (100, 250, 420):
        draw.rectangle([60 * si.K, (y - 4) * si.K, 200 * si.K, (y + 4) * si.K], fill=0)

    def dark(image, y):
        return (np.asarray(image)[int((y - 4) * si.K):int((y + 4) * si.K), int(60 * si.K):int(200 * si.K)] < 140).mean() > 0.5

    assert [dark(si.blank_private(page, names, 1), y) for y in (100, 250, 420)] == [False, True, True]
    assert [dark(si.blank_private(page, names, 2), y) for y in (100, 250, 420)] == [True, True, True]
    assert [dark(si.blank_private(page, names, 3), y) for y in (100, 250, 420)] == [False, True, False]
    assert [dark(si.blank_private(page, [40, 80, 300, 120], 1), y) for y in (100, 250)] == [False, True]      # one box, page 1
    again = si.cover(si.jpeg(page), names, 3)                                # a page an earlier scan stored
    assert [dark(Image.open(io.BytesIO(again)), y) for y in (100, 250, 420)] == [False, True, False]


# ---------------------------------------------------------------------------
# 3. A teacher's own sheet, stored, printed and scanned
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def room():
    a = _register("names")
    cid = _new_class(a)
    _roster(a, cid, [(1, "Ava Stone")])
    return {"a": a, "cid": cid}


def _sheet(room, pdf, read=None) -> str:
    return _create(room["a"], room["cid"], [("sheet.pdf", pdf)], _client({**READING, "name_line": None, **(read or {})}, CHECK))


def _get(room, aid):
    return httpx.get(f"{BASE}/{aid}", headers=_auth(room["a"]), timeout=60).json()


def _put(room, aid, body):
    return httpx.put(f"{BASE}/{aid}", headers=_auth(room["a"]), timeout=60, json=body)


def _print(room, aid):
    return httpx.post(f"{API}/api/v1/assignments/{aid}/print", headers=_auth(room["a"]), timeout=120,
                      json={"class_id": room["cid"], "kind": "class_set"})


def _scan(room, aid, pdf, monkeypatch, *, meta=None):
    """Scan Ava's copy with a name written on every Name line. What the reader would be sent."""
    code, stored = _sql("SELECT code, meta FROM sheet_codes WHERE assignment_id = %s::uuid AND student_id IS NOT NULL "
                        "ORDER BY version DESC LIMIT 1", aid)[0]
    if meta is not None:                                                     # as it was printed before
        _sql("UPDATE sheet_codes SET meta = %s::jsonb WHERE code = %s RETURNING 1", json.dumps(meta), code)
    written, _ = sc.stamp_pdf(pdf, [{"code": code, "label": "Ava Stone  (#1)"}], "T", name_box="none")
    doc = fitz.open(stream=written)
    for number, rects in sc.stamped_boxes(fitz.open(stream=pdf), BOXES).items():
        for r in rects:
            doc[int(number) - 1].draw_rect(fitz.Rect(r[0] + 60, r[1] + 8, r[0] + 160, r[1] + 20), fill=(0, 0, 0))
    sent: dict[int, bytes] = {}
    monkeypatch.setattr(si, "_grade_copy", lambda *a, **k: sent.update({i: s[0] for i, s in a[8].items()}))
    stores: list[str] = []

    class _Storage:
        @staticmethod
        def get_to_fileobj(bucket, key, buf):
            buf.write(doc.tobytes())

        @staticmethod
        def put_bytes(bucket, key, data, **kw):
            stores.append(key)

    from src.lms_agents.tools.db import get_connection
    batch = _sql("INSERT INTO scan_batches (teacher_id, status) VALUES (%s::uuid, 'processing') RETURNING batch_id::text",
                 room["a"]["teacher_id"])[0][0]
    conn = get_connection()
    try:
        counts = si._process(conn, {"batch_id": batch, "teacher_id": room["a"]["teacher_id"], "assignment_id": None, "class_id": None},
                             [{"storage_key": "x", "filename": "stack.pdf"}], _Storage)
    finally:
        conn.close()
    notes = [n for (n,) in _sql("SELECT note FROM scan_pages WHERE batch_id = %s::uuid ORDER BY seq", batch)]
    return {"sent": sent, "stored": stores, "counts": counts, "notes": notes}


def _ink_where_names_are(pdf, sent) -> float:
    """The share of dark ink left where the names were written, over every page."""
    from PIL import Image
    worst = 0.0
    for number, rects in sc.stamped_boxes(fitz.open(stream=pdf), BOXES).items():
        page = np.asarray(Image.open(io.BytesIO(sent[int(number)])).convert("L"))
        for r in rects:
            part = page[int((r[1] + 9) * si.K):int((r[1] + 19) * si.K), int((r[0] + 62) * si.K):int((r[0] + 158) * si.K)]
            worst = max(worst, float((part < 140).mean()))
    return worst


def test_a_sheet_of_pictures_waits_for_every_page_then_covers_them_all(room, monkeypatch):
    pdf = _as_pictures(_three_pages())
    aid = _sheet(room, pdf, {"name_lines": [{"page": 1, "box": [0.05, 0.06, 0.6, 0.08]}]})
    sheet = _get(room, aid)
    assert sheet["pages"] == 3 and len(sheet["previews"]) == 3 and sheet["name_from"] == "reader"
    assert sheet["ready"] is False and "each page" in sheet["reason"]
    assert _put(room, aid, {"name_box": [0.05, 0.04, 0.6, 0.1]}).json()["ready"] is False       # page 1 alone is not enough
    assert _put(room, aid, {"title": "Grids"}).json()["ready"] is False                         # nor is saving the key
    assert _print(room, aid).status_code == 409
    for bad in ({"page": 4, "box": [0.1, 0.1, 0.5, 0.2]}, {"page": 1, "box": [0.1, 0.1, 0.11, 0.2]}):
        assert _put(room, aid, {"name_boxes": [bad]}).status_code == 422
    saved = _put(room, aid, {"name_boxes": BOXES}).json()
    assert saved["ready"] is True and saved["names_settled"] is True and saved["name_boxes"] == BOXES
    assert _print(room, aid).status_code == 200
    meta = _sql("SELECT meta FROM sheet_codes WHERE assignment_id = %s::uuid ORDER BY version DESC LIMIT 1", aid)[0][0]
    assert {p: len(r) for p, r in meta["name_rects"].items()} == {"1": 1, "2": 1, "3": 2}
    got = _scan(room, aid, pdf, monkeypatch)
    assert sorted(got["sent"]) == [1, 2, 3] and _ink_where_names_are(pdf, got["sent"]) == 0


def test_a_sheet_confirmed_when_only_page_1_had_a_box_is_held_until_it_is_looked_at(room, monkeypatch):
    pdf = _as_pictures(_three_pages())
    aid = _sheet(room, pdf)
    _put(room, aid, {"name_boxes": BOXES})
    assert _print(room, aid).status_code == 200
    paths = _sql("SELECT file_paths FROM assignments WHERE assignment_id = %s::uuid", aid)[0][0]
    old = {k: v for k, v in paths["own_sheet"].items() if k not in ("looked", "name_boxes", "names_all")}
    _sql("UPDATE assignments SET file_paths = %s::jsonb WHERE assignment_id = %s::uuid RETURNING 1",
         json.dumps({**paths, "own_sheet": {**old, "name_box": BOXES[0]["box"], "name_from": "teacher"}}), aid)
    before = {"name_rect": sc.stamped_boxes(fitz.open(stream=pdf), BOXES[:1])["1"][0]}         # what its codes carried
    got = _scan(room, aid, pdf, monkeypatch, meta=before)
    assert got["sent"] == {} and got["stored"] == [] and got["counts"]["unknown_code"] == 3
    assert all("every place a name is written" in n for n in got["notes"])
    sheet = _get(room, aid)
    assert sheet["ready"] is False and sheet["name_boxes"] == BOXES[:1] and sheet["name_from"] == "teacher"   # their box stays
    assert _print(room, aid).status_code == 409
    assert _put(room, aid, {"name_boxes": BOXES}).json()["ready"] is True
    got = _scan(room, aid, pdf, monkeypatch, meta=before)                    # copies already on paper can be scanned now
    assert sorted(got["sent"]) == [1, 2, 3] and _ink_where_names_are(pdf, got["sent"]) == 0


def test_a_text_sheet_needs_no_word_from_the_teacher_and_nobody_writing_a_name_is_an_answer(room):
    aid = _sheet(room, _pages(TASKS, TASKS))
    sheet = _get(room, aid)
    assert sheet["ready"] is True and sheet["name_from"] == "text" and [b["page"] for b in sheet["name_boxes"]] == [1, 2]
    none = _put(room, aid, {"name_boxes": []}).json()
    assert none["ready"] is True and none["name_boxes"] == [] and none["names_settled"] is True


def test_a_lulia_sheet_printed_before_this_has_its_names_found_again(room, monkeypatch):
    head = ('<div style="position:absolute;top:{}in;left:0.4in;font:16px sans-serif">Name ________________ Date ______</div>')
    html = ('<!DOCTYPE html><html><head><style>@page{size:letter;margin:0} body{margin:0} .p{position:relative;height:11in;'
            'break-after:page}</style></head><body>' + "".join(
                f'<div class="p">{head.format(0.55)}<p style="position:absolute;top:3in;left:.4in">{n}. 3 + {n} = ____</p></div>'
                for n in (1, 2)) + "</body></html>")
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"], "homework_packet", html)
    assert _print(room, aid).status_code == 200
    meta = _sql("SELECT meta FROM sheet_codes WHERE assignment_id = %s::uuid LIMIT 1", aid)[0][0]
    assert set(meta["name_rects"]) == {"1", "2"}                             # a new print carries both pages
    _sql("UPDATE sheet_codes SET meta = %s::jsonb WHERE assignment_id = %s::uuid RETURNING 1",
         json.dumps({"name_rect": meta["name_rect"]}), aid)                  # as one printed before did
    info = {"assignment_id": aid, "meta": {"name_rect": meta["name_rect"]}, "pages": 2}
    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    try:
        tops = {p: [0, 0, sc.PAGE_W, y] for p, y in meta["tops"].items()}        # and the blank top of each page (Phase 133)
        assert set(tops) == {"1", "2"}
        assert si.names_to_cover(conn, info, {}) == {p: [*meta["name_rects"][p], tops[p]] for p in ("1", "2")}
        one = si.names_to_cover(conn, {**info, "pages": 1}, {})                  # one page: no other Name line to look for
        assert one["1"] == [meta["name_rect"], tops["1"]]
        monkeypatch.setattr(sc, "_source_pdf", lambda *a: (_ for _ in ()).throw(RuntimeError("no browser")))
        known: dict = {}
        assert si.names_to_cover(conn, info, known) is None                  # nobody can say: the copy is held
        assert "Scan it again" in si.held_note(info, known)
    finally:
        conn.close()
    kept = _sql("SELECT meta FROM sheet_codes WHERE assignment_id = %s::uuid LIMIT 1", aid)[0][0]
    assert kept["name_rects"] == meta["name_rects"]                          # found once and kept

