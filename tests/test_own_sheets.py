"""A teacher's own worksheet, ready to scan and grade (Phase 103).

The reader is a stand-in here: the test stack has no model key. What is real is everything
around it: the pages, the stored key in the shapes grading reads, the name box that is blanked
before a scan reaches a model, the print with codes, and who may see or change the sheet.

Run: docker compose exec api pytest tests/test_own_sheets.py -v
"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from src.lms_agents.tools import own_sheets as own
from src.lms_agents.tools import sheet_codes as sc
from src.lms_agents.tools.answer_rules import grading_key, key_is_usable
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

BASE = f"{API}/api/v1/own-sheets"


def _sheet_pdf(size=(612, 792), name=True) -> bytes:
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=size[0], height=size[1])
    if name:
        page.insert_text((40, 50), "Name: ______________________   Date: ________", fontsize=11)
    page.insert_text((40, 110), "Adding Practice", fontsize=16)
    for n, (q, y) in enumerate((("3 + 4 = ____", 160), ("9 + 2 = ____", 200), ("Explain how you added.", 240)), start=1):
        page.insert_text((40, y), f"{n}. {q}", fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def _picture(pdf: bytes) -> bytes:
    return own.page_pngs(pdf, dpi=60, limit=1)[0]


READING = {
    "title": "Adding Practice", "subject": "Math", "grade": "1", "name_line": [0.05, 0.03, 0.6, 0.08],
    "questions": [
        {"number": 1, "text": "3 + 4 = ____", "kind": "short", "answer": "7", "alternatives": ["seven"], "points": 1,
         "uses_picture": False, "unsure": None},
        {"number": 2, "text": "9 + 2 = ____", "kind": "short", "answer": "12", "alternatives": [], "points": 1,
         "uses_picture": False, "unsure": None},
        {"number": 3, "text": "Explain how you added.", "kind": "open", "answer": "Counts on or uses a fact", "points": 2,
         "uses_picture": False, "unsure": None},
    ],
}
CHECK = {"results": [{"question_number": 1, "correct": True}, {"question_number": 2, "correct": False,
                                                                "correct_answer": "11", "note": "9 + 2 is 11."}]}


def _client(*replies):
    texts = [json.dumps(r) if isinstance(r, dict) else r for r in replies]
    return SimpleNamespace(messages=SimpleNamespace(create=Mock(side_effect=[
        SimpleNamespace(content=[SimpleNamespace(type="text", text=t)]) for t in texts])))


# ---------------------------------------------------------------------------
# 1. No database
# ---------------------------------------------------------------------------
def test_pages_come_in_order_as_pdfs_and_photos_and_odd_files_are_refused():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 1000), "white").save(buf, "PNG")
    pdf = own.pages_pdf([("a.pdf", _sheet_pdf()), ("b.png", buf.getvalue())])
    assert own.page_count(pdf) == 2
    with pytest.raises(own.OwnSheetError, match="not a PDF or a picture"):
        own.pages_pdf([("notes.docx", b"PK\x03\x04 not a picture")])
    with pytest.raises(own.OwnSheetError, match="up to 10 pages"):
        own.pages_pdf([("long.pdf", _sheet_pdf())] * 11)
    with pytest.raises(own.OwnSheetError, match="Choose the worksheet"):
        own.pages_pdf([])


def test_a_text_sheet_shows_its_name_line_and_a_picture_does_not():
    box = own.text_name_box(_sheet_pdf())
    assert box and box[0] < 0.1 and box[1] < 0.08 and box[2] <= 0.6        # "Name: ____" stops before "Date"
    assert own.text_name_box(_sheet_pdf(name=False)) is None
    assert own.text_name_box(own.pages_pdf([("p.png", _picture(_sheet_pdf()))])) is None


def test_the_readers_thin_guess_is_grown_to_hold_a_written_name():
    box = own.guessed_box([0.08, 0.06, 0.42, 0.075])            # the printed line alone
    assert box[1] < 0.035 and box[3] > 0.08 and box[0] < 0.08 and box[2] > 0.42
    assert own.guessed_box([0.3, 0.1, 0.305, 0.2]) is None      # too narrow to be a name line
    assert own.guessed_box(None) is None and own.guessed_box({"left": 0.1}) is None


def test_the_reading_is_held_to_numbers_kinds_and_points():
    raw = [{"number": 2, "text": " a  b ", "kind": "essay", "answer": 5, "points": "x"},
           {"number": 2, "text": "c", "kind": "choice", "answer": "B", "points": 250}]
    q = own.clean_questions(raw)
    assert [x["number"] for x in q] == [1, 2]                     # a repeated number: 1, 2, 3 in order
    assert q[0]["kind"] == "other" and q[0]["text"] == "a b" and q[0]["answer"] == "5" and q[0]["points"] == 1
    assert q[1]["points"] == 100
    stored, key = own.stored_columns(own.clean_questions(READING["questions"]))
    items = grading_key({"questions": stored, "answer_key": key})
    assert [i["correct_answer"] for i in items] == ["7", "12", "Counts on or uses a fact"]
    assert items[0]["acceptable_alternatives"] == ["seven"] and items[2]["points"] == 2.0 and key_is_usable(items)


def test_the_reader_is_told_about_a_key_and_bad_replies_are_refused():
    client = _client(READING)
    assert own.read_sheet([b"\x89PNG\r\n\x1a\npage"], [b"\x89PNG\r\n\x1a\nkey"], client=client)["title"] == "Adding Practice"
    prompt = client.messages.create.call_args.kwargs["messages"][0]["content"][-1]["text"]
    assert "The last 1 image is the teacher's answer key" in prompt
    with pytest.raises(own.OwnSheetError, match="could not read"):
        own.read_sheet([b"\x89PNG\r\n\x1a\npage"], [], client=_client("not json at all"))


def test_the_teachers_box_is_what_the_print_blanks_on_any_page_size():
    letter = _sheet_pdf()
    _, meta = sc.stamp_pdf(letter, [{"code": "ABCDEFGHJK", "label": "Ava (#1)"}], "T", name_box=[0.1, 0.05, 0.5, 0.1])
    assert meta["name_rect"] == [round(sc.CONTENT_X0 + 0.1 * 612 * sc.SCALE, 1), round(sc.STRIP + 0.05 * 792 * sc.SCALE, 1),
                                 round(sc.CONTENT_X0 + 0.5 * 612 * sc.SCALE, 1), round(sc.STRIP + 0.1 * 792 * sc.SCALE, 1)]
    a4 = _sheet_pdf(size=(595, 842))                                # a taller page is fitted and centred, not stretched
    _, meta = sc.stamp_pdf(a4, [{"code": "ABCDEFGHJK", "label": None}], "T", name_box=[0, 0, 1, 1])
    x0, y0, x1, y1 = meta["name_rect"]
    assert y0 == round(sc.STRIP, 1) and y1 == round(sc.PAGE_H, 1) and x0 > sc.CONTENT_X0 and round(x1 + x0, 0) == sc.PAGE_W
    photo = own.pages_pdf([("p.png", _picture(letter))])
    with pytest.raises(sc.CodesUnavailable, match="Name line"):
        sc.stamp_pdf(photo, [{"code": "ABCDEFGHJK", "label": None}], "T")
    assert sc.stamp_pdf(photo, [{"code": "ABCDEFGHJK", "label": None}], "T", name_box="none")[1]["name_rect"] is None


def test_edits_settle_lulias_doubts_and_a_moved_box_is_a_new_version():
    stored, key = own.stored_columns(own.clean_questions(READING["questions"]))
    row = {"title": "Adding", "questions": stored, "answer_key": key,
           "file_paths": {"own_sheet": {"pdf_key": "k", "name_box": [0.1, 0.1, 0.5, 0.2], "name_from": "reader",
                                        "checks": {"2": {"issue": "9 + 2 is 11.", "suggested": "11"}}}}}
    assert "where students write their name" in own.print_block(row)
    fixed = [{**q, "answer": "11"} if q["number"] == 2 else q for q in own.questions_of(row)]
    out = own.apply_edits(row, title=None, questions=fixed, name_box=[0.1, 0.1, 0.5, 0.2])
    assert out["file_paths"]["own_sheet"]["checks"] == {} and out["new_version"] is False
    assert out["file_paths"]["own_sheet"]["name_from"] == "teacher"
    assert own.print_block({**row, "file_paths": out["file_paths"]}) is None
    moved = own.apply_edits(row, title=None, questions=None, name_box=[0.2, 0.1, 0.6, 0.2])
    assert moved["new_version"] is True
    assert own.apply_edits(row, title=None, questions=None, name_box="none")["file_paths"]["own_sheet"]["name_box"] == "none"
    with pytest.raises(own.OwnSheetError, match="Draw a box"):
        own.apply_edits(row, title=None, questions=None, name_box=[0.1, 0.1, 0.11, 0.2])
    with pytest.raises(own.OwnSheetError, match="same number"):
        own.apply_edits(row, title=None, questions=[{**fixed[0]}, {**fixed[1], "number": 1}], name_box=None)


# ---------------------------------------------------------------------------
# 2. Stored, printed and guarded, through the API
# ---------------------------------------------------------------------------
def _create(teacher, class_id, files, client):
    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    try:
        return own.create(conn, teacher_id=teacher["teacher_id"], class_id=class_id, title=None,
                          sheet_files=files, key_files=[], grade="1", subject="Math", client=client)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def room():
    a, b = _register("owna"), _register("ownb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Vale")])
    text = _create(a, cid, [("adding.pdf", _sheet_pdf())], _client(READING, CHECK))
    photo = _create(a, cid, [("adding.png", _picture(_sheet_pdf()))], _client(READING, CHECK))
    return {"a": a, "b": b, "cid": cid, "kids": kids, "text": text, "photo": photo}


def test_a_text_sheet_is_ready_with_lulias_doubt_marked(room):
    r = httpx.get(f"{BASE}/{room['text']}", headers=_auth(room["a"]), timeout=30)
    assert r.status_code == 200, r.text
    sheet = r.json()
    assert sheet["title"] == "Adding Practice" and sheet["pages"] == 1 and sheet["key_from"] == "lulia"
    assert sheet["name_from"] == "text" and sheet["ready"] is True and sheet["previews"][0].startswith("data:image/jpeg;base64,")
    q2 = next(q for q in sheet["questions"] if q["number"] == 2)
    assert q2["check"] == {"issue": "9 + 2 is 11.", "suggested": "11"} and sheet["to_check"] == 1
    fixed = [{**q, "answer": "11"} if q["number"] == 2 else q for q in sheet["questions"]]
    saved = httpx.put(f"{BASE}/{room['text']}", headers=_auth(room["a"]), timeout=30,
                      json={"questions": fixed, "name_boxes": sheet["name_boxes"]}).json()
    assert saved["to_check"] == 0 and next(q for q in saved["questions"] if q["number"] == 2)["answer"] == "11"


def test_a_photographed_sheet_waits_for_the_teachers_name_box_then_prints_with_it(room):
    a, cid, aid = room["a"], room["cid"], room["photo"]
    sheet = httpx.get(f"{BASE}/{aid}", headers=_auth(a), timeout=30).json()
    assert sheet["name_from"] == "reader" and sheet["ready"] is False and "name" in sheet["reason"]
    printed = httpx.post(f"{API}/api/v1/assignments/{aid}/print", headers=_auth(a), timeout=60,
                         json={"class_id": cid, "kind": "class_set"})
    assert printed.status_code == 409 and "name" in printed.json()["detail"]
    saved = httpx.put(f"{BASE}/{aid}", headers=_auth(a), timeout=30, json={"name_box": [0.05, 0.02, 0.62, 0.09]}).json()
    assert saved["ready"] is True and saved["name_from"] == "teacher"
    assert _sql("SELECT version FROM assignments WHERE assignment_id = %s::uuid", aid)[0][0] == 2
    printed = httpx.post(f"{API}/api/v1/assignments/{aid}/print", headers=_auth(a), timeout=120,
                         json={"class_id": cid, "kind": "class_set", "spares": 1})
    assert printed.status_code == 200, printed.text
    rows = _sql("SELECT student_id, meta FROM sheet_codes WHERE assignment_id = %s::uuid AND class_id = %s::uuid", aid, cid)
    assert len(rows) == 3                                                    # two named copies and a spare
    rect = rows[0][1]["name_rect"]
    assert rect[0] < sc.CONTENT_X0 + 0.06 * 612 * sc.SCALE and rect[3] > sc.STRIP      # the teacher's box, on the stamped page


def test_own_sheets_stay_private_and_are_the_teachers_alone(room):
    a, b, aid = room["a"], room["b"], room["text"]
    shared = httpx.post(f"{API}/api/v1/assignments/{aid}/share", headers=_auth(a), timeout=30,
                        json={"make_public": True, "owns_rights": True})
    assert shared.status_code == 409
    assert httpx.get(f"{BASE}/{aid}", headers=_auth(b), timeout=30).status_code in (403, 404)
    assert httpx.put(f"{BASE}/{aid}", headers=_auth(b), timeout=30, json={"title": "Mine"}).status_code in (403, 404)
    ordinary = _sql("SELECT assignment_id::text FROM assignments WHERE teacher_id = %s::uuid AND output_template_id <> 'own_sheet' "
                    "LIMIT 1", a["teacher_id"])
    if ordinary:                                                             # a Lulia sheet is not an own sheet
        assert httpx.get(f"{BASE}/{ordinary[0][0]}", headers=_auth(a), timeout=30).status_code == 404


def test_the_upload_route_checks_the_file_and_the_class(room):
    a, b, cid = room["a"], room["b"], room["cid"]
    bad = httpx.post(BASE, headers=_auth(a), timeout=60, files={"files": ("notes.docx", b"PK\x03\x04 nope", "application/octet-stream")},
                     data={"class_id": cid})
    assert bad.status_code == 422 and "PDF" in bad.json()["detail"]
    other = httpx.post(BASE, headers=_auth(b), timeout=60, files={"files": ("a.pdf", _sheet_pdf(), "application/pdf")},
                       data={"class_id": cid})
    assert other.status_code in (403, 404)
