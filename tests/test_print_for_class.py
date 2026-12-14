"""Every print names its class, and the code decides where a paper lands (Phase 54)."""
from __future__ import annotations

import json

import httpx
import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("segno")
pytest.importorskip("zxingcpp")

from PIL import Image, ImageDraw  # noqa: E402

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import scan_ingest as si  # noqa: E402
from src.lms_agents.tools import sheet_codes as sc  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from tests.test_scan_batches import (  # noqa: E402
    API, _auth, _new_assignment, _new_class, _pdf_of, _register, _scan, _source_pdf, _stored_pdf,
)


def _roster(t, class_id, rows):
    r = httpx.put(f"{API}/api/v1/classes/{class_id}/students", headers=_auth(t), timeout=15,
                  json={"students": [{"class_number": n, "display_name": name} for n, name in rows]})
    r.raise_for_status()
    return {s["class_number"]: s["student_id"] for s in r.json()["students"]}


@pytest.fixture(scope="module")
def school():
    a, b = _register("printa"), _register("printb")
    fifth, sixth = _new_class(a), _new_class(a)
    return {"a": a, "b": b, "fifth": fifth, "sixth": sixth,
            "fifth_kids": _roster(a, fifth, [(1, "Ava"), (2, "Ben"), (3, "Cy")]),
            "sixth_kids": _roster(a, sixth, [(1, "Dee"), (2, "Eli")])}


@pytest.fixture
def reader(monkeypatch):
    sent: list = []

    def fake(pages, questions):
        sent.append(pages)
        return {"responses": {"1": "7", "2": "11", "3": "12"}, "confidence": {"1": 0.9, "2": 0.9, "3": 0.9},
                "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    return sent


def _print(t, aid, class_id, **body):
    return httpx.post(f"{API}/api/v1/assignments/{aid}/print", headers=_auth(t), timeout=120,
                      json={"class_id": class_id, **body})


def _master(t, aid, class_id):
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(t), timeout=120,
                  params={"class_id": class_id, "kind": "master"})
    r.raise_for_status()
    return fitz.open(stream=_stored_pdf(r.json()["storage_key"]), filetype="pdf")


def _stack(t, images, class_id=None):
    body = {"class_id": class_id} if class_id else {}
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(t), json=body, timeout=15).json()["batch_id"]
    httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(t), timeout=60,
               files={"file": ("stack.pdf", _pdf_of(images), "application/pdf")}).raise_for_status()
    return batch, si.process_batch(batch)


def _view(t, batch):
    return httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(t), timeout=30).json()


def _sql(query, *args):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(query, args)
    rows = cur.fetchall() if cur.description else []
    conn.commit()
    cur.close()
    conn.close()
    return rows


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------
def test_printing_files_an_unfiled_sheet_and_each_class_gets_its_own_code(school):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], None)
    first = _print(a, aid, school["fifth"], kind="master").json()
    assert (first["coded"], first["filed"], first["kind"]) == (True, True, "master") and first["pdf_url"]
    assert _sql("SELECT class_id::text FROM assignments WHERE assignment_id = %s::uuid", aid) == [(school["fifth"],)]
    # A second class is recorded by its code; the sheet stays filed where it was.
    second = _print(a, aid, school["sixth"], kind="master").json()
    assert (second["coded"], second["filed"]) == (True, False)
    assert _sql("SELECT class_id::text FROM assignments WHERE assignment_id = %s::uuid", aid) == [(school["fifth"],)]
    codes = _sql("SELECT class_id::text FROM sheet_codes WHERE assignment_id = %s::uuid AND student_id IS NULL", aid)
    assert sorted(c[0] for c in codes) == sorted([school["fifth"], school["sixth"]])
    # Each class has its own master file, so one class never receives the other's code.
    assert si.read_page(_scan(_master(a, aid, school["fifth"])[0]))["code"] != \
        si.read_page(_scan(_master(a, aid, school["sixth"])[0]))["code"]


def test_a_class_set_has_names_so_it_is_kept_in_the_private_bucket(school):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    made = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(a), timeout=120,
                     params={"class_id": school["fifth"]}).json()
    assert made["storage_key"].startswith("coded/") and made["copies"] == 3
    assert "Ava" in fitz.open(stream=_stored_pdf(made["storage_key"]), filetype="pdf")[0].get_text()
    printed = _print(a, aid, school["fifth"], kind="class_set", spares=1).json()
    assert (printed["coded"], printed["copies"], printed["spares"]) == (True, 4, 1)


def test_a_copy_for_chosen_students_is_each_ones_own_copy(school, reader):
    """Phase 151: a reprint for a student who was away or lost theirs, without the whole class."""
    a, b, kids = school["a"], school["b"], school["fifth_kids"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    assert _print(a, aid, school["fifth"], kind="class_set").status_code == 200
    one = _print(a, aid, school["fifth"], kind="students", student_ids=[kids[2]])
    assert one.status_code == 200, one.text
    made = one.json()
    assert (made["coded"], made["kind"], made["copies"], made["spares"]) == (True, "students", 1, 0)
    assert httpx.get(made["pdf_url"], headers=_auth(b), timeout=20).status_code in (403, 404)
    assert httpx.get(made["pdf_url"], timeout=20).status_code in (401, 403, 404)
    doc = fitz.open(stream=httpx.get(made["pdf_url"], headers=_auth(a), timeout=60).content, filetype="pdf")
    text = "".join(page.get_text() for page in doc)
    assert "Ben" in text and "Ava" not in text and "Cy" not in text
    # The same code Ben's class-set copy carries, so a scan of it is his paper.
    bens = _sql("SELECT code FROM sheet_codes WHERE assignment_id = %s::uuid AND student_id = %s::uuid", aid, kids[2])
    assert len(bens) == 1 and si.read_page(_scan(doc[0]))["code"] == bens[0][0]
    _stack(a, [_scan(page) for page in doc])
    assert _sql("SELECT student_id::text FROM submissions WHERE assignment_id = %s::uuid", aid) == [(kids[2],)]

    two = _print(a, aid, school["fifth"], kind="students", student_ids=[kids[3], kids[1], kids[3]]).json()
    assert two["copies"] == 2                                    # a name ticked twice prints once
    assert _print(a, aid, school["fifth"], kind="students", student_ids=[]).status_code == 422
    other = _print(a, aid, school["fifth"], kind="students", student_ids=[school["sixth_kids"][1]])
    assert other.status_code == 422 and "this class" in other.json()["detail"]
    assert _print(b, aid, school["fifth"], kind="students", student_ids=[kids[2]]).status_code == 403


def test_a_class_with_no_list_is_numbered_when_the_teacher_says_how_many(school):
    a = school["a"]
    empty = _new_class(a)
    aid = _new_assignment(a["teacher_id"], empty)
    refused = _print(a, aid, empty, kind="class_set")
    assert refused.status_code == 409 and "how many" in refused.json()["detail"]
    made = _print(a, aid, empty, kind="class_set", student_count=4).json()
    assert made["coded"] and made["copies"] == 4
    listed = httpx.get(f"{API}/api/v1/classes/{empty}/students", headers=_auth(a), timeout=15).json()["students"]
    assert [(s["class_number"], s["display_name"]) for s in listed] == [(n, None) for n in (1, 2, 3, 4)]


def test_a_sheet_that_cannot_be_graded_prints_plain_and_says_why(school):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    _sql("UPDATE assignments SET answer_key = NULL, questions = %s WHERE assignment_id = %s::uuid",
         json.dumps([{"question_number": 1, "question_text": "Draw it", "answer": "(open response)"}]), aid)
    options = httpx.get(f"{API}/api/v1/assignments/{aid}/print-options", headers=_auth(a), timeout=15).json()
    assert options["can_code"] is False and "answer key" in options["reason"]
    printed = _print(a, aid, school["fifth"]).json()
    assert (printed["coded"], printed["kind"]) == (False, "plain") and "answer key" in printed["reason"]
    deck = _new_assignment(a["teacher_id"], school["fifth"], template="slide_deck")
    assert "Slides" in _print(a, aid=deck, class_id=school["fifth"]).json()["reason"]


def test_a_picture_only_page_is_refused_because_its_name_line_cannot_be_found():
    image = Image.new("RGB", (612, 792), "white")
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    buf = __import__("io").BytesIO()
    image.save(buf, format="PNG")
    page.insert_image(page.rect, stream=buf.getvalue())
    with pytest.raises(sc.CodesUnavailable, match="Name line"):
        sc.stamp_pdf(doc.tobytes(), [{"code": sc.new_code(), "label": None}], "Picture")


def test_only_the_owner_can_print_or_file_into_a_class(school):
    a, b = school["a"], school["b"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    assert _print(b, aid, school["fifth"]).status_code == 403
    theirs = _new_assignment(b["teacher_id"], None)
    assert _print(b, theirs, school["fifth"]).status_code == 403
    assert httpx.post(f"{API}/api/v1/assignments/generate", headers=_auth(b), timeout=15,
                      json={"class_id": school["fifth"], "topic": "x"}).status_code == 403
    assert httpx.post(f"{API}/api/v1/assignments/{aid}/use", headers=_auth(b), timeout=15,
                      json={"class_id": school["fifth"]}).status_code == 403


# ---------------------------------------------------------------------------
# The code decides the class
# ---------------------------------------------------------------------------
def test_a_stack_lands_in_its_own_class_whatever_class_is_selected(school, reader):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], None)
    doc = _master(a, aid, school["fifth"])
    batch, summary = _stack(a, [_scan(doc[0], number=1), _scan(doc[1]), _scan(doc[0], number=2), _scan(doc[1])],
                            class_id=school["sixth"])                 # the wrong class was open in the app
    assert summary["submissions"] == 2
    view = _view(a, batch)
    assert {c["class_id"] for c in view["copies"]} == {school["fifth"]}
    assert {c["student_id"] for c in view["copies"]} == {school["fifth_kids"][1], school["fifth_kids"][2]}
    assert [c["class_id"] for c in view["classes"]] == [school["fifth"]]
    assert [m["student_id"] for m in view["missing"]] == [school["fifth_kids"][3]]        # never the sixth grade list


def test_a_mixed_stack_sorts_itself(school, reader):
    a = school["a"]
    aid = _new_assignment(a["teacher_id"], None)
    fifth, sixth = _master(a, aid, school["fifth"]), _master(a, aid, school["sixth"])
    batch, summary = _stack(a, [_scan(fifth[0], number=3), _scan(fifth[1]), _scan(sixth[0], number=2), _scan(sixth[1])])
    assert summary["submissions"] == 2 and summary["needs_class"] == 0
    view = _view(a, batch)
    by_class = {c["class_id"]: c for c in view["classes"]}
    assert by_class[school["fifth"]]["copies"] == 1 and by_class[school["sixth"]]["copies"] == 1
    assert len(by_class[school["fifth"]]["missing"]) == 2 and len(by_class[school["sixth"]]["missing"]) == 1
    assert view["roster_size"] == 5
    # The class filter on Grades follows the paper, not the sheet.
    listed = httpx.get(f"{API}/api/v1/submissions", headers=_auth(a), params={"class_id": school["sixth"]}, timeout=15).json()
    assert any(s["assignment_id"] == aid and s["student_id"] == school["sixth_kids"][2] for s in listed["submissions"])


def test_an_old_master_with_no_class_waits_and_costs_nothing_until_the_teacher_says(school, reader):
    a, b = school["a"], school["b"]
    aid = _new_assignment(a["teacher_id"], school["fifth"])
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(a), timeout=120).json()   # no class
    doc = fitz.open(stream=_stored_pdf(r["storage_key"]), filetype="pdf")
    batch, summary = _stack(a, [_scan(doc[0], number=1), _scan(doc[1]), _scan(doc[0], number=2), _scan(doc[1])])
    assert (summary["needs_class"], summary["submissions"]) == (2, 0) and reader == []
    view = _view(a, batch)
    assert len(view["held"]) == 1 and view["held"][0]["copies"] == 2
    assert view["held"][0]["suggested_class_id"] == school["fifth"] and view["copies"] == []
    code = view["held"][0]["code"]

    url = f"{API}/api/v1/scan-batches/{batch}/resolve-class"
    assert httpx.post(url, headers=_auth(b), json={"code": code, "class_id": school["sixth"]}, timeout=15).status_code == 403
    assert httpx.post(url, headers=_auth(a), json={"code": "ABCDEFGHJK", "class_id": school["sixth"]},
                      timeout=15).status_code == 409

    done = si.resolve_class(batch, code, school["sixth"])
    assert (done["needs_class"], done["submissions"]) == (0, 2) and len(reader) == 2
    after = _view(a, batch)
    assert after["held"] == [] and {c["class_id"] for c in after["copies"]} == {school["sixth"]}
    assert {c["student_id"] for c in after["copies"]} == set(school["sixth_kids"].values())


def test_a_teacher_with_one_class_is_never_asked(reader):
    solo = _register("printsolo")
    only = _new_class(solo)
    kids = _roster(solo, only, [(1, "Fay")])
    aid = _new_assignment(solo["teacher_id"], None)
    r = httpx.get(f"{API}/api/v1/assignments/{aid}/coded-pdf", headers=_auth(solo), timeout=120).json()
    doc = fitz.open(stream=_stored_pdf(r["storage_key"]), filetype="pdf")
    batch, summary = _stack(solo, [_scan(doc[0], number=1), _scan(doc[1])])
    assert (summary["needs_class"], summary["submissions"]) == (0, 1)
    assert _view(solo, batch)["copies"][0]["student_id"] == kids[1]


# ---------------------------------------------------------------------------
# Never the wrong child
# ---------------------------------------------------------------------------
def _p(seq, code, page, number=None):
    return {"seq": seq, "code": code, "page": page, "pages": 2, "class_number": number}


def test_fronts_then_backs_are_held_instead_of_paired_to_the_wrong_child():
    codes = {"M": {"assignment_id": "a", "student_id": None}}
    stack = [_p(1, "M", 1, 4), _p(2, "M", 1, 9), _p(3, "M", 1, 12), _p(4, "M", 2), _p(5, "M", 2), _p(6, "M", 2)]
    copies, left = si.group_pages(stack, codes)
    assert copies == [] and [p["status"] for p in left] == ["needs_pairing"] * 6


def test_normal_duplex_order_is_not_held():
    codes = {"M": {"assignment_id": "a", "student_id": None}}
    stack = [_p(1, "M", 1, 4), _p(2, "M", 2), _p(3, "M", 1, 9), _p(4, "M", 2)]
    copies, left = si.group_pages(stack, codes)
    assert [c["class_number"] for c in copies] == [4, 9] and left == []


def _mark(image, row, digit, fill):
    k = 150 / 72
    draw = ImageDraw.Draw(image)
    cx, cy = (sc.BUBBLE_X0 + digit * sc.BUBBLE_STEP) * k, sc.BUBBLE_ROWS_Y[row] * k
    r = sc.BUBBLE_R * k * 0.8
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)
    return image


def _bubble_page():
    pdf, _ = sc.stamp_pdf(_source_pdf(1), [{"code": sc.new_code(), "label": None}], "x")
    pix = fitz.open(stream=pdf, filetype="pdf")[0].get_pixmap(dpi=150, colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def test_a_faint_tens_mark_is_unknown_so_17_never_files_as_7():
    page = _mark(_mark(_bubble_page(), 1, 7, 60), 0, 1, 205)
    assert si.read_class_number(page) is None
    assert si.read_class_number(_mark(_bubble_page(), 1, 7, 60)) == 7
    assert si.read_class_number(_mark(_mark(_bubble_page(), 1, 7, 60), 0, 1, 60)) == 17


def test_a_dark_photocopy_still_reads_its_bubbles():
    dark = _mark(_mark(_bubble_page(), 1, 7, 40), 0, 1, 40).point(lambda v: int(v * 0.72))
    assert si.read_class_number(dark) == 17


def test_a_new_child_on_a_number_does_not_inherit_the_old_record(school):
    a = school["a"]
    room = _new_class(a)
    old = _roster(a, room, [(5, "Gus")])[5]
    renamed = _roster(a, room, [(5, "Gustavo")])[5]
    assert renamed == old                                           # a new spelling is the same child
    r = httpx.put(f"{API}/api/v1/classes/{room}/students", headers=_auth(a), timeout=15,
                  json={"students": [{"class_number": 5, "display_name": "Hana", "new_student": True}]})
    new = r.json()["students"][0]
    assert new["student_id"] != old and new["class_number"] == 5 and new["display_name"] == "Hana"
    assert _sql("SELECT active, class_number < 0 FROM students WHERE student_id = %s::uuid", old) == [(False, True)]
    # and the next one too: retired numbers never collide
    r = httpx.put(f"{API}/api/v1/classes/{room}/students", headers=_auth(a), timeout=15,
                  json={"students": [{"class_number": 5, "display_name": "Ida", "new_student": True}]})
    assert r.status_code == 200 and r.json()["students"][0]["display_name"] == "Ida"
    assert sc.student_label({"class_number": -1, "display_name": "Gus"}) == "Gus"


def test_a_batch_that_stopped_partway_is_marked_failed_so_it_can_be_retried(school):
    a = school["a"]
    batch = httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(a), json={}, timeout=15).json()["batch_id"]
    _sql("UPDATE scan_batches SET status = 'processing', heartbeat_at = NOW() - INTERVAL '1 hour' "
         "WHERE batch_id = %s::uuid", batch)
    view = _view(a, batch)
    assert view["status"] == "failed" and "Try it again" in view["summary"]["error"]
