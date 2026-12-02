"""Lulia Scan stage 1: scan codes, the class list, scan batches and scan devices.

A printed sheet carries a code that says which assignment (and, on a personal
copy, which student) it is. A scanned stack is read without a model: codes,
straightening, class-number bubbles, blanking the Name line, grouping pages by
student. Only then is each student's copy graded, once.

The reader (the one model call) is stubbed here; everything else is real: the
PDF stamp, the fake scans (rotated, upside down, faded), the database and the
API.

Run: docker compose exec api pytest tests/test_scan_batches.py -v
"""
from __future__ import annotations

import io
import json
import os
import time
import uuid

import httpx
import numpy as np
import pytest

from src.lms_agents.crews import grading_crew
from src.lms_agents.tools import ocr_processor
from src.lms_agents.tools import scan_ingest as si
from src.lms_agents.tools import sheet_codes as sc
from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.db import get_connection

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")
CODE = "ABCDEFGHJK"


# ---------------------------------------------------------------------------
# Helpers: a plain source PDF, and a scanner
# ---------------------------------------------------------------------------
def _source_pdf(pages: int = 2) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        pg = doc.new_page(width=612, height=792)
        if i == 0:
            pg.insert_text((60, 60), "Name ______________   Date ________", fontsize=12)
        pg.insert_text((60, 200), f"{i + 1}. What is {i + 3} + 4?", fontsize=14)
    return doc.tobytes()


def _scan(page, *, number=None, name=None, rotate=0.0, flip=False, dpi=150, harsh=False):
    """A stamped PDF page as a scanner would hand it back."""
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    k = dpi / 72
    draw = ImageDraw.Draw(img)
    if number is not None:
        for row, digit in enumerate(divmod(number, 10)):
            if row == 0 and digit == 0:
                continue                                    # a one-digit number leaves tens empty
            cx, cy = (sc.BUBBLE_X0 + digit * sc.BUBBLE_STEP) * k, sc.BUBBLE_ROWS_Y[row] * k
            r = sc.BUBBLE_R * k * 0.8
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=60)
    if name:
        draw.text((name[0] * k, name[1] * k), name[2], fill=0)
    img = img.rotate(rotate, resample=Image.BICUBIC, fillcolor=255, expand=True)
    if flip:
        img = img.rotate(180)
    if harsh:
        img = img.filter(ImageFilter.GaussianBlur(1.3))
        a = 255 - (255 - np.asarray(img, dtype=np.float32)) * 0.6
        a += np.random.default_rng(7).normal(0, 14, a.shape)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return img


def _pdf_of(images) -> bytes:
    buf = io.BytesIO()
    rgb = [im.convert("RGB") for im in images]
    rgb[0].save(buf, format="PDF", save_all=True, append_images=rgb[1:], resolution=150.0)
    return buf.getvalue()


@pytest.fixture(scope="module")
def master():
    pdf, meta = sc.stamp_pdf(_source_pdf(2), [{"code": CODE, "label": None}], "Adding Within 20")
    return fitz.open(stream=pdf, filetype="pdf"), meta


# ---------------------------------------------------------------------------
# 1. The code
# ---------------------------------------------------------------------------
def test_payload_round_trip_and_rejects_everything_else():
    assert sc.parse_payload(sc.payload(CODE, 2, 6)) == (CODE, 2, 6)
    for bad in ("", None, "LL1.ABCDEFGHJK.7.6", "LL1.ABCDEFGHJK.0.6", "LL3.ABCDEFGHJK.1.1",
                "LL1.abcdefghjk.1.1", "LL1.ABCDEFGH.1.1", "https://example.com/LL1.ABCDEFGHJK.1.1"):
        assert sc.parse_payload(bad) is None
    code = sc.new_code()
    assert len(code) == 10 and not set(code) & set("01IO")
    # the longest payload still fits the small code that survives a bad copy
    import segno
    assert segno.make(sc.payload(code, 99, 99), error="m", micro=False).designator == "1-M"


def test_stamp_puts_a_code_on_every_page_and_measures_the_name_line(master):
    doc, meta = master
    assert len(doc) == 2 and meta["pages"] == 2
    for i, page in enumerate(doc):
        r = si.read_page(_scan(page))
        assert (r["status"], r["code"], r["page"], r["pages"]) == ("matched", CODE, i + 1, 2)
    x0, y0, x1, y1 = meta["name_rect"]
    assert sc.STRIP < y0 < y1 < 200 and x0 < x1            # under the strip, near the top
    assert "My class" in doc[0].get_text() and "My class" not in doc[1].get_text()   # bubbles on page 1 only


def test_personal_copies_print_the_label_and_duplex_pads_odd_copies():
    copies = [{"code": sc.new_code(), "label": "Maya R.  (#7)"}, {"code": sc.new_code(), "label": "Student 8"}]
    pdf, _ = sc.stamp_pdf(_source_pdf(1), copies, "Quiz", duplex=True)
    doc = fitz.open(stream=pdf, filetype="pdf")
    assert len(doc) == 4                                    # 1 page + 1 blank back, twice
    assert "Maya R." in doc[0].get_text() and "My class" not in doc[0].get_text()
    assert doc[1].get_text().strip() == ""
    assert si.read_page(_scan(doc[2]))["code"] == copies[1]["code"]
    plain, _ = sc.stamp_pdf(_source_pdf(1), copies, "Quiz")
    assert len(fitz.open(stream=plain, filetype="pdf")) == 2


# ---------------------------------------------------------------------------
# 2. Reading a scan, without a model
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("number,kw", [
    (37, {}), (8, {"rotate": 2.5}), (20, {"flip": True, "rotate": -1.5}), (15, {"rotate": 90}),
    (26, {"rotate": 1.2, "harsh": True}), (99, {"dpi": 200}),
])
def test_class_number_reads_however_the_page_lies(master, number, kw):
    doc, _ = master
    r = si.read_page(_scan(doc[0], number=number, **kw))
    assert r["status"] == "matched" and r["marks"] == 3
    assert r["upright"].size == (si.OUT_W, si.OUT_H)
    assert si.read_class_number(r["upright"]) == number


def test_unclear_bubbles_read_as_unknown_never_as_a_guess(master):
    doc, _ = master
    assert si.read_class_number(si.read_page(_scan(doc[0]))["upright"]) is None       # nothing filled
    img = _scan(doc[0], number=34)
    draw, k = ImageDraw.Draw(img), 150 / 72
    cx, cy, r = (sc.BUBBLE_X0 + 6 * sc.BUBBLE_STEP) * k, sc.BUBBLE_ROWS_Y[1] * k, sc.BUBBLE_R * k * 0.8
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=60)                             # two "ones" filled
    assert si.read_class_number(si.read_page(img)["upright"]) is None


def test_the_strip_and_the_name_line_are_blank_before_any_model_sees_the_page(master):
    doc, meta = master
    x0, y0, x1, y1 = meta["name_rect"]
    scan = _scan(doc[0], number=12, rotate=1.8, name=(x0 + 40, y0 + 12, "Maya Rodriguez"))
    upright = si.read_page(scan)["upright"]
    box = lambda im: np.asarray(im)[int(y0 * si.K):int(y1 * si.K), int(x0 * si.K):int(x1 * si.K)]  # noqa: E731
    assert (box(upright) < 140).mean() > 0.01                    # the name is there on the scan
    clean = si.blank_private(upright, meta["name_rect"], 1)
    assert (box(clean) < 140).mean() == 0                        # and gone on what is graded
    assert (np.asarray(clean)[: int(sc.STRIP * si.K)] < 250).mean() == 0     # so are the code and the bubbles
    # the question is still there, and page 2 keeps its top
    assert (np.asarray(clean)[int(220 * si.K):int(250 * si.K)] < 140).mean() > 0
    page2 = si.blank_private(upright, meta["name_rect"], 2)
    assert (box(page2) < 140).mean() > 0.01


def test_a_blank_back_is_blank_and_a_page_without_a_code_is_unreadable():
    assert si.read_page(Image.new("L", (1275, 1650), 248))["status"] == "blank"
    busy = Image.new("L", (1275, 1650), 255)
    draw = ImageDraw.Draw(busy)
    for y in range(200, 1500, 40):
        draw.line([(120, y), (1100, y)], fill=0, width=4)
    assert si.read_page(busy)["status"] == "unreadable"


def test_page_images_takes_a_pdf_or_a_picture(master):
    doc, _ = master
    scans = [_scan(doc[0]), _scan(doc[1])]
    assert len(si.page_images(_pdf_of(scans))) == 2
    buf = io.BytesIO()
    scans[0].save(buf, format="PNG")
    (one,) = si.page_images(buf.getvalue())
    assert one.mode == "L" and si.read_code(one)[0] == (CODE, 1, 2)
    assert ocr_processor.media_type_of(buf.getvalue()) == "image/png"
    assert ocr_processor.media_type_of(si.jpeg(scans[0])) == "image/jpeg"


# ---------------------------------------------------------------------------
# 3. Pages -> one copy per student
# ---------------------------------------------------------------------------
def _p(seq, code, page, pages=2, number=None):
    return {"seq": seq, "code": code, "page": page, "pages": pages, "class_number": number}


def test_group_pages_personal_copies_wherever_their_pages_lie():
    codes = {"AAA": {"assignment_id": "a1", "student_id": "s1"}, "BBB": {"assignment_id": "a1", "student_id": "s2"}}
    copies, left = si.group_pages([_p(1, "AAA", 2), _p(2, "BBB", 1), _p(3, "AAA", 1), _p(4, "BBB", 2),
                                   _p(5, "AAA", 2)], codes)
    assert [(c["student_id"], sorted(c["pages"])) for c in copies] == [("s1", [1, 2]), ("s2", [1, 2])]
    assert [(p["seq"], p["status"]) for p in left] == [(5, "duplicate")]


def test_group_pages_master_copies_follow_their_first_page():
    codes = {"MMM": {"assignment_id": "a1", "student_id": None}}
    stack = [_p(1, "MMM", 2),                      # a back scanned before any front: waits for the next front
             _p(2, "MMM", 1, number=4), _p(3, "MMM", 1, number=9), _p(4, "MMM", 2),
             _p(5, "MMM", 1, number=None), _p(6, "MMM", 2), _p(7, "MMM", 2)]
    copies, left = si.group_pages(stack, codes)
    assert [(c["class_number"], sorted(p["seq"] for p in c["pages"].values())) for c in copies] == \
        [(4, [1, 2]), (9, [3, 4]), (None, [5, 6])]
    assert [(p["seq"], p["status"]) for p in left] == [(7, "orphan")]


# ---------------------------------------------------------------------------
# 4. Grading: several pages, the key's points and accepted answers
# ---------------------------------------------------------------------------
def test_points_and_accepted_answers_come_from_the_key():
    questions = [{"question_number": n, "answer": a} for n, a in ((1, "B"), (2, "6"), (3, "7"), (4, "9"))]
    key = [{"question_number": 2, "correct_answer": "6", "points": 2, "acceptable_alternatives": ["six", "6 apples"]},
           {"question_number": 3, "correct_answer": "7", "points": 3},
           {"question_number": 4, "correct_answer": "9", "points": "oops"}]
    grades = grading_crew._grade_responses({"1": "B", "2": " Six. ", "3": "8"},
                                           grading_key({"questions": questions, "answer_key": key}))
    assert [(g["points_earned"], g["points_possible"]) for g in grades] == [(1.0, 1.0), (2.0, 2.0), (0.0, 3.0), (0.0, 1.0)]
    assert "also accepts" in grades[1]["reason"] and "no answer" in grades[3]["reason"] and grades[3]["needs_review"]


def test_every_page_of_a_copy_goes_to_the_reader_in_one_call(monkeypatch):
    seen = {}

    def fake_reader(pages, questions):
        seen["pages"] = pages
        return {"responses": {"1": "7"}, "confidence": {"1": 0.9}, "flagged": [], "student_name": None}

    stored = {}
    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake_reader)
    monkeypatch.setattr(grading_crew, "_get_assignment", lambda aid: {
        "questions": [{"question_number": 1, "answer": "7", "standard_code": "1.OA.1"}], "answer_key": {}})
    monkeypatch.setattr(grading_crew, "_store_submission", lambda *a: stored.setdefault("sub", a) and "sub-1")
    monkeypatch.setattr(grading_crew, "_store_grades", lambda *a: None)
    monkeypatch.setattr(grading_crew, "_class_of", lambda *a: None)
    out = grading_crew.grade_scan_pages("a1", [b"p1", b"p2"], student_id="s1", student_name="Student 7",
                                        method="scan_batch")
    assert seen["pages"] == [b"p1", b"p2"] and out["status"] == "graded" and out["percentage"] == 100.0
    assert stored["sub"][1] == "s1" and stored["sub"][3] == "scan_batch"
    # a missing page, or nothing read at all, goes to the teacher
    assert grading_crew.grade_scan_pages("a1", [b"p1"], force_review=True)["status"] == "needs_review"
    monkeypatch.setattr(grading_crew, "process_pages_with_vision",
                        lambda p, q: {"responses": {}, "confidence": {}, "flagged": [], "student_name": None})
    assert grading_crew.grade_scan_pages("a1", [b"p1"])["status"] == "needs_review"


# ---------------------------------------------------------------------------
# 5. The API: two teachers, a class list, a stack, a device
# ---------------------------------------------------------------------------
def _register(suffix: str) -> dict:
    email = f"scan_{suffix}_{uuid.uuid4().hex[:8]}@lulia.example"
    r = httpx.post(f"{API}/api/v1/auth/register",
                   json={"email": email, "password": "TestPass123", "name": f"Scan {suffix}"}, timeout=15)
    r.raise_for_status()
    return r.json()


def _auth(t: dict) -> dict:
    return {"Authorization": f"Bearer {t['access_token']}"}


def _new_class(t: dict) -> str:
    r = httpx.post(f"{API}/api/v1/classes/", headers=_auth(t), timeout=15,
                   json={"teacher_id": t["teacher_id"], "name": "Scan test", "grade_level": "1", "subject": "Math",
                         "school_year": "2026-2027"})
    r.raise_for_status()
    return r.json()["class_id"]


SHEET_HTML = """<!DOCTYPE html><html><head><style>@page { size: letter; margin: 0.5in } body { font: 16px sans-serif }
.q { margin: 40px 0 } .pb { break-before: page }</style></head><body>
<div>Name ____________________ &nbsp; Date __________</div><h1>Adding Within 20</h1>
<div class="q">1. 3 + 4 = ______</div><div class="q">2. 9 + 2 = ______</div>
<div class="q pb">3. 6 + 6 = ______</div></body></html>"""


def _new_assignment(teacher_id: str, class_id: str | None, template: str = "worksheet",
                    html: str | None = None) -> str:
    aid = str(uuid.uuid4())
    questions = [{"question_number": n, "question_text": t, "answer": a, "standard_code": "1.OA.C.6"}
                 for n, t, a in ((1, "3 + 4", "7"), (2, "9 + 2", "11"), (3, "6 + 6", "12"))]
    key = {"answer_key": [{"question_number": 3, "correct_answer": "12", "points": 2,
                           "acceptable_alternatives": ["twelve"]}]}
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, "
        "questions, answer_key, status, file_paths, version) "
        "VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, 'print', %s, %s, 'ready', %s, 1)",
        (aid, teacher_id, class_id, "Adding Within 20", template, json.dumps(questions), json.dumps(key),
         json.dumps({"student_html": html or SHEET_HTML})),
    )
    conn.commit()
    cur.close()
    conn.close()
    return aid


@pytest.fixture(scope="module")
def world():
    a, b = _register("a"), _register("b")
    class_id = _new_class(a)
    r = httpx.put(f"{API}/api/v1/classes/{class_id}/students", headers=_auth(a), timeout=15, json={"students": [
        {"class_number": 4, "display_name": "Maya R."}, {"class_number": 9}, {"class_number": 12, "display_name": "Sam"}]})
    r.raise_for_status()
    students = {s["class_number"]: s for s in r.json()["students"]}
    return {"a": a, "b": b, "class_id": class_id, "students": students,
            "assignment_id": _new_assignment(a["teacher_id"], class_id)}


def _stored_pdf(key: str) -> bytes:
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.assignment_pdf import bucket_name
    buf = io.BytesIO()
    storage.get_to_fileobj(si.scans_bucket() if key.startswith("coded/") else bucket_name(), key, buf)
    return buf.getvalue()


def test_class_list_keeps_a_student_through_a_rename_and_retires_a_dropped_number(world):
    a, class_id = world["a"], world["class_id"]
    assert sorted(world["students"]) == [4, 9, 12] and world["students"][9]["display_name"] is None
    other = _new_class(a)
    url = f"{API}/api/v1/classes/{other}/students"
    first = httpx.put(url, headers=_auth(a), json={"students": [{"class_number": 1, "display_name": "Al"},
                                                                  {"class_number": 2}]}, timeout=15).json()["students"]
    second = httpx.put(url, headers=_auth(a), json={"students": [{"class_number": 1, "display_name": "Alan"}]},
                       timeout=15).json()["students"]
    assert [s["class_number"] for s in second] == [1] and second[0]["display_name"] == "Alan"
    assert second[0]["student_id"] == first[0]["student_id"]
    dup = httpx.put(url, headers=_auth(a), json={"students": [{"class_number": 3}, {"class_number": 3}]}, timeout=15)
    assert dup.status_code == 422
    assert len(httpx.get(f"{API}/api/v1/classes/{class_id}/students", headers=_auth(a), timeout=15).json()["students"]) == 3


def test_another_teacher_cannot_touch_the_class_the_sheet_the_batch_or_the_device(world):
    a, b = world["a"], world["b"]
    h = _auth(b)
    assert httpx.get(f"{API}/api/v1/classes/{world['class_id']}/students", headers=h, timeout=15).status_code == 403
    assert httpx.put(f"{API}/api/v1/classes/{world['class_id']}/students", headers=h, timeout=15,
                     json={"students": []}).status_code == 403
    assert httpx.get(f"{API}/api/v1/assignments/{world['assignment_id']}/coded-pdf", headers=h, timeout=30).status_code == 403
    assert httpx.post(f"{API}/api/v1/scan-batches", headers=h, timeout=15,
                      json={"class_id": world["class_id"]}).status_code == 403
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    assert httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=h, timeout=15).status_code == 403
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=h, timeout=15,
                      files={"file": ("x.jpg", b"x", "image/jpeg")}).status_code == 403
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/complete", headers=h, timeout=15).status_code == 403
    device = httpx.post(f"{API}/api/v1/scan-devices", headers=_auth(a), json={}, timeout=15).json()["device_id"]
    assert httpx.delete(f"{API}/api/v1/scan-devices/{device}", headers=h, timeout=15).status_code == 403
    assert batch not in json.dumps(httpx.get(f"{API}/api/v1/scan-batches", headers=h, timeout=15).json())


def test_a_paired_device_can_upload_and_nothing_else(world):
    a = world["a"]
    made = httpx.post(f"{API}/api/v1/scan-devices", headers=_auth(a), json={"name": "Room 12"}, timeout=15).json()
    assert len(made["pairing_code"]) == 6
    assert httpx.post(f"{API}/api/v1/scan-devices/pair", json={"code": "000000x"}, timeout=15).status_code == 404
    paired = httpx.post(f"{API}/api/v1/scan-devices/pair", json={"code": made["pairing_code"]}, timeout=15)
    token = paired.json()["token"]
    assert httpx.post(f"{API}/api/v1/scan-devices/pair", json={"code": made["pairing_code"]}, timeout=15).status_code == 404
    dev = {"X-Lulia-Device": token}
    # its own batch: create, add a page, read the status (counts only)
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=dev, json={}, timeout=15).json()["batch_id"]
    page = si.jpeg(Image.new("L", (600, 800), 250))
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=dev, timeout=30,
                      files={"file": ("p1.jpg", page, "image/jpeg")}).json()["files"] == 1
    slot = httpx.post(f"{API}/api/v1/scan-batches/{batch}/uploads", headers=dev, timeout=15, json={"filename": "p2.jpg"})
    assert slot.status_code == 200 and slot.json()["files"] == 2
    status = httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=dev, timeout=15).json()
    assert status["status"] == "open" and status["source"] == "device" and "copies" not in status
    # a batch the teacher opened, the class list, the sheet, a teacher route: all closed to it
    teachers = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    assert httpx.get(f"{API}/api/v1/scan-batches/{teachers}", headers=dev, timeout=15).status_code == 403
    # The token is no teacher session. (With the dev bypass on, a request without a
    # teacher token is the seed teacher, who owns none of this: 403 instead of 401.)
    for path in (f"/classes/{world['class_id']}/students", f"/assignments/{world['assignment_id']}/coded-pdf"):
        assert httpx.get(f"{API}/api/v1{path}", headers=dev, timeout=15).status_code in (401, 403), path
    listed = httpx.get(f"{API}/api/v1/scan-batches", headers=dev, timeout=15)
    assert listed.status_code == 401 or batch not in listed.text
    me = httpx.get(f"{API}/api/v1/auth/me", headers=dev, timeout=15)
    assert me.status_code == 401 or me.json().get("teacher_id") != a["teacher_id"]
    assert httpx.get(f"{API}/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}, timeout=15).status_code == 401
    # revoked: the token stops working
    assert httpx.delete(f"{API}/api/v1/scan-devices/{made['device_id']}", headers=_auth(a), timeout=15).status_code == 200
    assert httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=dev, timeout=15).status_code == 401
    assert httpx.post(f"{API}/api/v1/scan-batches", headers={"X-Lulia-Device": "nope"}, json={}, timeout=15).status_code == 401


def _ticket_html(grade: str | None = None) -> str:
    from src.lms_agents.tools.template_renderer import render_template
    content = {"title": "Adding Within 20", "instructions": "Answer each one.",
               "questions": [{"question_number": n, "question_text": t, "answer": a}
                             for n, t, a in ((1, "3 + 4", "7"), (2, "9 + 2", "11"), (3, "6 + 6", "12"))]}
    return render_template("exit_ticket", content, meta={"grade": grade} if grade else None)


def test_an_exit_ticket_is_coded_one_to_a_page(world):
    """Two tickets share a printed page, and one code must never cover two
    students: the coded copy keeps one ticket."""
    for grade in (None, "4"):
        html = _ticket_html(grade)
        assert html.count(sc._TICKET_OPEN) == 2                    # the ordinary print: two to a page
        one = sc.one_ticket(html)
        assert one.count(sc._TICKET_OPEN) == 1 and sc._TICKET_CUT not in one
        assert one.count("3 + 4") == 1 and sc.one_ticket(one) == one
    with pytest.raises(sc.CodesUnavailable):                       # two tickets that are not the same ticket
        sc.one_ticket(html.replace("3 + 4", "3 + 5", 1))
    a = world["a"]
    ticket = _new_assignment(a["teacher_id"], world["class_id"], template="exit_ticket", html=html)
    r = httpx.get(f"{API}/api/v1/assignments/{ticket}/coded-pdf", headers=_auth(a), timeout=120)
    assert r.status_code == 200 and r.json()["variant"] == "coded"
    doc = fitz.open(stream=_stored_pdf(f"assignments/{ticket}/v1/coded_l{sc.LAYOUT}.pdf"), filetype="pdf")
    assert len(doc) == 1 and doc[0].get_text().count("9 + 2") == 1
    assert si.read_page(_scan(doc[0], rotate=1.0))["status"] == "matched"


@pytest.mark.parametrize("template", ["worksheet", "exit_ticket"])
@pytest.mark.parametrize("grade", [None, "1", "4", "8", "11"])
def test_the_blanked_box_reaches_the_line_the_name_is_written_on(template, grade):
    """Each look puts the Name line somewhere else (beside the label, or under
    it). Whatever the look, the box that is painted white before a model sees
    the scan covers the label, the rule and the space a name is written in."""
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    from src.lms_agents.tools.template_renderer import render_template
    content = {"title": "Adding Within 20", "instructions": "Answer each one.",
               "questions": [{"question_number": n, "question_text": "3 + 4", "answer": "7"} for n in range(1, 4)]}
    html = render_template(template, content, meta={"grade": grade} if grade else None)
    page = fitz.open(stream=html_to_pdf_bytes(sc.one_ticket(html) if template == "exit_ticket" else html), filetype="pdf")[0]
    label = min((r for r in page.search_for("Name") if r.y1 < page.rect.height * 0.4), key=lambda r: (r.y0, r.x0))
    x0, y0, x1, y1 = sc.find_name_rect(page)
    date = [r.x0 for r in page.search_for("Date") if abs(r.y0 - label.y0) < 6 and r.x0 > label.x1]
    edge = min(date) if date else label.x0 + 250                      # the Date line beside it is not a name
    rules = [d["rect"] for d in page.get_drawings()
             if d["rect"].height < 3 and d["rect"].width > 40 and label.y1 - 2 < d["rect"].y0 < label.y1 + 32
             and d["rect"].x1 > label.x0 and d["rect"].x0 < edge]
    to_stamped = lambda y: sc.STRIP + y * sc.SCALE                    # noqa: E731
    assert y0 <= to_stamped(label.y0 - 10) and y1 >= to_stamped(label.y1 + 8)
    for rule in rules:
        assert y1 >= to_stamped(rule.y1 + 6), (template, grade, rule)
    assert x1 - x0 >= 60


def test_codes_are_refused_for_a_deck_and_for_a_class_with_no_list(world):
    deck = _new_assignment(world["a"]["teacher_id"], world["class_id"], template="slide_deck")
    r = httpx.get(f"{API}/api/v1/assignments/{deck}/coded-pdf", headers=_auth(world["a"]), timeout=30)
    assert r.status_code == 409 and "not available" in r.json()["error"]
    empty = _new_class(world["a"])
    r = httpx.get(f"{API}/api/v1/assignments/{world['assignment_id']}/coded-pdf", headers=_auth(world["a"]),
                  params={"class_id": empty}, timeout=30)
    assert r.status_code == 409 and "class list" in r.json()["error"]


def test_a_scanned_stack_grades_itself(world, monkeypatch):
    """Master copies for students 4 and 9 plus one nobody bubbled, a personal copy
    for student 12 with a page missing, a blank back and a page from another
    teacher: one batch, read and graded with the reader stubbed."""
    a, aid, class_id = world["a"], world["assignment_id"], world["class_id"]
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(a), timeout=120)
    assert r.status_code == 200 and r.json()["variant"] == "coded" and r.json()["copies"] == 1
    again = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(a), timeout=120).json()
    assert again["cached"] is True
    master = fitz.open(stream=_stored_pdf(f"assignments/{aid}/v1/coded_l{sc.LAYOUT}.pdf"), filetype="pdf")
    assert len(master) == 2

    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(a), params={"class_id": class_id}, timeout=120)
    assert r.json()["variant"] == "class_set" and r.json()["copies"] == 3
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT code, student_id::text, pages, meta FROM sheet_codes WHERE assignment_id = %s::uuid", (aid,))
    rows = cur.fetchall()
    assert len(rows) == 4 and all(r[2] == 2 for r in rows)             # one master + three students, 2 pages each
    assert all((r[3] or {}).get("name_rect") for r in rows)
    sam = world["students"][12]["student_id"]
    sam_code = next(r[0] for r in rows if r[1] == sam)
    sam_pdf, _ = sc.stamp_pdf(_source_pdf(2), [{"code": sam_code, "label": "Sam  (#12)"}], "Adding Within 20")
    sam_doc = fitz.open(stream=sam_pdf, filetype="pdf")
    # a code that belongs to the other teacher
    theirs = _new_assignment(world["b"]["teacher_id"], None)
    foreign = sc.issue_code(conn, teacher_id=world["b"]["teacher_id"], assignment_id=theirs, version=1)
    foreign_pdf, _ = sc.stamp_pdf(_source_pdf(1), [{"code": foreign, "label": None}], "Theirs")
    foreign_doc = fitz.open(stream=foreign_pdf, filetype="pdf")

    stack = [
        _scan(master[0], number=4, rotate=1.5), _scan(master[1], rotate=-1.0),
        _scan(master[0], number=9, flip=True), _scan(master[1], flip=True),
        Image.new("L", (1275, 1650), 250),                                          # a blank back
        _scan(master[0]), _scan(master[1]),                                         # nobody bubbled
        _scan(sam_doc[0], rotate=0.8),                                              # Sam: page 2 missing
        _scan(foreign_doc[0], number=4),
    ]
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={"class_id": class_id}, timeout=15).json()["batch_id"]
    up = httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(a), timeout=60,
                    files={"file": ("stack.pdf", _pdf_of(stack), "application/pdf")})
    assert up.json()["files"] == 1

    sent = []

    def fake_reader(pages, questions):
        sent.append(pages)
        return {"responses": {"1": "7", "2": "10", "3": "twelve"}, "confidence": {"1": 0.9, "2": 0.9, "3": 0.9},
                "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake_reader)
    summary = si.process_batch(batch)
    assert summary == {"pages": 9, "matched": 7, "blank": 1, "unreadable": 0, "unknown_code": 1, "duplicate": 0,
                       "orphan": 0, "wrong_assignment": 0, "needs_pairing": 0, "needs_class": 0,
                       "copies": 4, "submissions": 4, "needs_review": 2,
                       "replaced": 0, "duplicate_files": 0}
    assert [len(p) for p in sent] == [2, 2, 2, 1]
    # what the reader was sent has no strip and no code on it
    first = Image.open(io.BytesIO(sent[0][0])).convert("L")
    assert first.size == (si.OUT_W, si.OUT_H) and (np.asarray(first)[: int(sc.STRIP * si.K) - 4] < 200).mean() == 0
    assert si.read_code(first) is None

    view = httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(a), timeout=30).json()
    assert view["status"] == "done" and view["summary"]["submissions"] == 4
    by_name = {c["student_name"]: c for c in view["copies"]}
    assert set(by_name) == {"Maya R.  (#4)", "Student 9", None, "Sam  (#12)"}
    maya = by_name["Maya R.  (#4)"]
    assert (maya["status"], maya["earned"], maya["possible"], maya["percentage"]) == ("graded", 3.0, 4.0, 75.0)
    assert maya["student_id"] == world["students"][4]["student_id"]
    assert by_name[None]["status"] == "needs_review" and "class number" in by_name[None]["note"]
    assert by_name["Sam  (#12)"]["status"] == "needs_review" and "Missing page 2" in by_name["Sam  (#12)"]["note"]
    assert [(p["status"], p["seq"]) for p in view["problems"]] == [("unknown_code", 9)]
    assert view["missing"] == [] and view["roster_size"] == 3
    # the other teacher's sheet got no submission out of this stack
    cur.execute("SELECT COUNT(*) FROM submissions WHERE assignment_id = %s::uuid", (theirs,))
    assert cur.fetchone()[0] == 0
    # a graded paper is a draft: its mastery is written when the teacher approves it
    cur.execute("SELECT COUNT(*) FROM student_mastery WHERE student_id = %s::uuid", (maya["student_id"],))
    assert cur.fetchone()[0] == 0
    assert httpx.post(f"{API}/api/v1/submissions/{maya['submission_id']}/approve", headers=_auth(a), timeout=15).status_code == 200
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM student_mastery WHERE student_id = %s::uuid", (maya["student_id"],))
    assert cur.fetchone()[0] == 1
    cur.close()
    conn.close()

    # the teacher says whose paper the unbubbled copy is (never another teacher's student)
    nobody = by_name[None]["submission_id"]
    spare = httpx.put(f"{API}/api/v1/classes/{_new_class(a)}/students", headers=_auth(a), timeout=15,
                      json={"students": [{"class_number": 5, "display_name": "Lee"}]}).json()["students"][0]
    url = f"{API}/api/v1/submissions/{nobody}/student"
    assert httpx.put(url, headers=_auth(world["b"]), json={"student_id": spare["student_id"]}, timeout=15).status_code == 403
    done = httpx.put(url, headers=_auth(a), json={"student_id": spare["student_id"]}, timeout=15).json()
    assert done["student_name"] == "Lee  (#5)"
    # a finished batch cannot be run or added to again
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/complete", headers=_auth(a), timeout=15).status_code == 409
    assert httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(a), timeout=15,
                      files={"file": ("x.jpg", b"x", "image/jpeg")}).status_code == 409


# ---------------------------------------------------------------------------
# 6. A copy scanned again, and a scan sent straight to storage
# ---------------------------------------------------------------------------
def _stub_reader(monkeypatch) -> list:
    sent: list = []

    def fake_reader(pages, questions):
        sent.append(pages)
        return {"responses": {"1": "7", "2": "11", "3": "12"}, "confidence": {"1": 0.9, "2": 0.9, "3": 0.9},
                "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake_reader)
    return sent


def _run_stack(a: dict, class_id: str, images) -> tuple[str, dict]:
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={"class_id": class_id}, timeout=15).json()["batch_id"]
    httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(a), timeout=60,
               files={"file": ("stack.pdf", _pdf_of(images), "application/pdf")}).raise_for_status()
    return batch, si.process_batch(batch)


def _count(cur, sql: str, *args) -> int:
    cur.execute(sql, args)
    return cur.fetchone()[0]


def test_a_rescan_takes_the_place_of_the_earlier_copy(world, monkeypatch):
    """Sam's page 2 is missing from the first stack. Scanning only that page later
    completes the copy from the stored page 1 and replaces the first submission:
    one grade, one set of mastery rows. A copy the teacher corrected by hand is
    never removed by a scan."""
    a, class_id = world["a"], world["class_id"]
    aid = _new_assignment(a["teacher_id"], class_id)
    sam = world["students"][12]["student_id"]
    conn = get_connection()
    cur = conn.cursor()
    code = sc.issue_code(conn, teacher_id=a["teacher_id"], assignment_id=aid, version=1, class_id=class_id, student_id=sam)
    pdf, _ = sc.stamp_pdf(_source_pdf(2), [{"code": code, "label": "Sam  (#12)"}], "Adding Within 20")
    doc = fitz.open(stream=pdf, filetype="pdf")
    sent = _stub_reader(monkeypatch)
    subs = "SELECT COUNT(*) FROM submissions WHERE assignment_id = %s::uuid AND student_id = %s::uuid"
    mastery = "SELECT COUNT(*) FROM student_mastery WHERE student_id = %s::uuid"
    mastery_before = _count(cur, mastery, sam)

    first, s1 = _run_stack(a, class_id, [_scan(doc[0])])
    assert (s1["submissions"], s1["needs_review"], s1["replaced"]) == (1, 1, 0)
    second, s2 = _run_stack(a, class_id, [_scan(doc[1], rotate=1.0)])
    assert (s2["submissions"], s2["needs_review"], s2["replaced"], s2["matched"]) == (1, 0, 1, 1)
    assert [len(p) for p in sent] == [1, 2]                       # the second reading had both pages
    conn.commit()
    assert _count(cur, subs, aid, sam) == 1
    assert _count(cur, mastery, sam) == mastery_before            # a draft writes no mastery

    view = httpx.get(f"{API}/api/v1/scan-batches/{second}", headers=_auth(a), timeout=30).json()
    assert [(c["status"], c["earned"], c["possible"]) for c in view["copies"]] == [("graded", 4.0, 4.0)]
    assert "from the earlier scan" in view["copies"][0]["note"] and view["rescanned_later"] == 0
    old = httpx.get(f"{API}/api/v1/scan-batches/{first}", headers=_auth(a), timeout=30).json()
    assert old["copies"] == [] and old["problems"] == [] and old["rescanned_later"] == 1
    assert sam not in [m["student_id"] for m in old["missing"]] and len(old["missing"]) == 2

    # the teacher corrects a mark by hand and approves: the next scan is kept beside it and sent for review
    cur.execute("UPDATE grades SET teacher_override = true WHERE submission_id = %s::uuid AND question_number = 1",
                (view["copies"][0]["submission_id"],))
    conn.commit()
    assert httpx.post(f"{API}/api/v1/submissions/{view['copies'][0]['submission_id']}/approve", headers=_auth(a),
                      timeout=15).status_code == 200
    conn.commit()
    assert _count(cur, mastery, sam) == mastery_before + 1
    third, s3 = _run_stack(a, class_id, [_scan(doc[0]), _scan(doc[1])])
    assert (s3["submissions"], s3["needs_review"], s3["replaced"]) == (1, 1, 0)
    conn.commit()
    assert _count(cur, subs, aid, sam) == 2
    note = httpx.get(f"{API}/api/v1/scan-batches/{third}", headers=_auth(a), timeout=30).json()["copies"][0]["note"]
    assert "corrected by hand" in note
    # reading the same batch again does not add a third
    assert si.process_batch(third)["submissions"] == 1
    conn.commit()
    assert _count(cur, subs, aid, sam) == 2
    assert _count(cur, mastery, sam) == mastery_before + 1        # only the approved copy counts
    cur.close()
    conn.close()


def test_a_scan_can_go_straight_to_storage(world, monkeypatch):
    """The API signs a place to PUT each file and never sees the bytes, so it
    checks storage when the batch is completed: a file that never arrived or is
    over the limit is left out."""
    from src.lms_agents.routers import scan_batches as sb
    from src.lms_agents.tools import storage
    a = world["a"]
    bucket = si.scans_bucket()
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    url = f"{API}/api/v1/scan-batches/{batch}/uploads"
    slots = [httpx.post(url, headers=_auth(a), timeout=15, json={"filename": name, "content_type": "image/jpeg"}).json()
             for name in ("page 1.jpg", "never sent.jpg", "too big.jpg")]
    assert [s["files"] for s in slots] == [1, 2, 3]
    assert all(s["upload_headers"] == {"Content-Type": "image/jpeg"} for s in slots)
    assert all("Signature" in s["upload_url"] and "/in/000" in s["upload_url"] for s in slots)
    public = os.environ.get("S3_PUBLIC_ENDPOINT")
    if public and os.environ.get("S3_ENDPOINT"):
        assert all(s["upload_url"].startswith(public.rstrip("/") + "/") for s in slots)   # an address the browser can reach
    assert httpx.post(url, headers=_auth(world["b"]), json={}, timeout=15).status_code == 403

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT storage_key FROM scan_files WHERE batch_id = %s::uuid ORDER BY seq", (batch,))
    keys = [r[0] for r in cur.fetchall()]
    small = si.jpeg(Image.new("L", (600, 800), 250))
    storage.put_bytes(bucket, keys[0], small, content_type="image/jpeg")           # what the browser's PUT does
    storage.put_bytes(bucket, keys[2], small + bytes(64), content_type="image/jpeg")
    assert storage.size(bucket, keys[0]) == len(small) and storage.size(bucket, keys[1]) is None
    monkeypatch.setattr(sb, "MAX_FILE_BYTES", len(small))
    kept, skipped = sb._drop_unusable_files(conn, batch)
    assert kept == 1 and skipped == [{"filename": "never sent.jpg", "reason": "not_received"},
                                     {"filename": "too big.jpg", "reason": "too_large"}]
    assert storage.size(bucket, keys[2]) is None
    cur.close()
    conn.close()

    done = httpx.post(f"{API}/api/v1/scan-batches/{batch}/complete", headers=_auth(a), timeout=30).json()
    assert done["files"] == 1 and done["skipped"] == []
    for _ in range(40):
        view = httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(a), timeout=30).json()
        if view["status"] != "processing":
            break
        time.sleep(0.5)
    assert view["status"] == "done" and (view["summary"]["pages"], view["summary"]["blank"]) == (1, 1)

    # nothing arrived at all: there is nothing to read
    empty = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    httpx.post(f"{API}/api/v1/scan-batches/{empty}/uploads", headers=_auth(a), json={}, timeout=15).raise_for_status()
    assert httpx.post(f"{API}/api/v1/scan-batches/{empty}/complete", headers=_auth(a), timeout=30).status_code == 409


def test_a_stack_for_one_sheet_holds_other_sheets_and_reads_a_repeated_file_once(world, monkeypatch):
    """The teacher says which sheet the stack is. A page of another of their
    sheets is held, not graded, and the same PDF sent twice (a retried upload)
    gives one result."""
    a, class_id = world["a"], world["class_id"]
    mine, other = _new_assignment(a["teacher_id"], class_id), _new_assignment(a["teacher_id"], class_id)
    conn = get_connection()
    docs = []
    for aid in (mine, other):
        code = sc.issue_code(conn, teacher_id=a["teacher_id"], assignment_id=aid, version=1)
        pdf, _ = sc.stamp_pdf(_source_pdf(1), [{"code": code, "label": None}], "Adding Within 20")
        docs.append(fitz.open(stream=pdf, filetype="pdf"))
    conn.close()
    sent = _stub_reader(monkeypatch)
    stack = _pdf_of([_scan(docs[0][0], number=4), _scan(docs[1][0], number=9)])
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), timeout=15,
                       json={"class_id": class_id, "assignment_id": mine}).json()["batch_id"]
    for name in ("stack.pdf", "stack (1).pdf"):
        httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(a), timeout=60,
                   files={"file": (name, stack, "application/pdf")}).raise_for_status()
    summary = si.process_batch(batch)
    assert (summary["pages"], summary["duplicate_files"], summary["wrong_assignment"]) == (2, 1, 1)
    assert (summary["submissions"], summary["needs_review"]) == (1, 0) and len(sent) == 1
    view = httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(a), timeout=30).json()
    assert [c["student_name"] for c in view["copies"]] == ["Maya R.  (#4)"]
    assert [(p["status"], p["seq"]) for p in view["problems"]] == [("wrong_assignment", 2)]
    assert "different sheet (Adding Within 20)" in view["problems"][0]["note"]
    # with no sheet chosen, the codes decide and both are graded
    _, free = _run_stack(a, class_id, [_scan(docs[0][0], number=4), _scan(docs[1][0], number=9)])
    assert (free["wrong_assignment"], free["submissions"]) == (0, 2)


def test_a_class_set_can_end_with_spare_copies_anyone_may_fill_in(world, monkeypatch):
    """A teacher prints extras for students who lose theirs. A spare has no name:
    it carries the class's own bubble code, so whoever fills in their number is
    graded, even when the stack is scanned with no class chosen."""
    a, class_id = world["a"], world["class_id"]
    aid = _new_assignment(a["teacher_id"], None)                    # the sheet itself is filed under no class
    url = f"{API}/api/v1/assignments/{aid}/coded-pdf"
    made = httpx.get(url, headers=_auth(a), params={"class_id": class_id, "spares": 2}, timeout=120).json()
    assert (made["variant"], made["copies"], made["spares"]) == ("class_set", 5, 2)
    assert httpx.get(url, headers=_auth(a), params={"class_id": class_id, "spares": 21}, timeout=30).status_code == 422
    # the master copy of the same sheet keeps its own code, tied to no class
    assert httpx.get(url, headers=_auth(a), timeout=120).json()["copies"] == 1
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT class_id::text FROM sheet_codes WHERE assignment_id = %s::uuid AND student_id IS NULL "
                "ORDER BY created_at", (aid,))
    assert [r[0] for r in cur.fetchall()] == [class_id, None]      # one code for the spares, one for the master
    cur.close()
    conn.close()
    doc = fitz.open(stream=_stored_pdf(made["storage_key"]), filetype="pdf")
    assert len(doc) == 10                                           # three students and two spares, two pages each
    assert "spare copy" not in doc[0].get_text() and "Maya R." in doc[0].get_text()
    assert "spare copy" in doc[6].get_text() and "My class" in doc[6].get_text() and "spare copy" in doc[9].get_text()

    _stub_reader(monkeypatch)
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(a), timeout=60,
               files={"file": ("s.pdf", _pdf_of([_scan(doc[6], number=9), _scan(doc[7])]), "application/pdf")}).raise_for_status()
    summary = si.process_batch(batch)
    assert (summary["submissions"], summary["needs_review"]) == (1, 0)
    view = httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(a), timeout=30).json()
    assert view["copies"][0]["student_id"] == world["students"][9]["student_id"]
