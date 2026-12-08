"""Copies printed without Lulia codes, graded from a scan (Phase 181).

Brian scanned a quiz printed plain, and Scan & Grade sat at "Reading the codes…". Now the teacher says which
sheet and class the pages are; Lulia lines each page up with the sheet's own pages (no model), covers the Name
boxes and the blank top, grades the copies with no student, and the teacher says whose each paper is.

Run: docker compose exec api pytest tests/test_plain_pages.py -v
"""
from __future__ import annotations

import io
import time

import httpx
import numpy as np
import pytest

from src.lms_agents.crews import grading_crew
from src.lms_agents.tools import grade_review
from src.lms_agents.tools import plain_pages as pp
from src.lms_agents.tools import scan_ingest as si

fitz = pytest.importorskip("fitz")
pytest.importorskip("playwright")
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes  # noqa: E402
from tests.test_print_for_class import _roster, _sql  # noqa: E402
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _pdf_of, _register  # noqa: E402

_STYLE = """<style>@page { size: letter; margin: 0.5in } body { font: 15px sans-serif }
.box { border: 2px solid #333; border-radius: 8px; padding: 12px; margin: 14px 0 } .pb { break-before: page }
h1 { font-size: 26px; margin: 8px 0 } table { border-collapse: collapse; margin: 12px 0 }
td { border: 1px solid #333; padding: 6px 14px }</style>"""


def _html(title: str, q: list[str], bank: str, rows: list[tuple[str, str]], last: str) -> str:
    table = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows)
    return (f"<!DOCTYPE html><html><head>{_STYLE}</head><body>"
            "<div>Name ____________________ &nbsp; Date __________</div>"
            f"<h1>{title}</h1><p>Read each question. Show your thinking in the box, then write the answer on the line.</p>"
            f"<div class='box'>1. {q[0]}<br><br>Answer: ____________</div>"
            f"<div class='box'>2. {q[1]}<br><br>Answer: ____________</div>"
            f"<div class='box'>Word bank: {bank}</div>"
            f"<div class='box pb'>3. {q[2]}<br><br>Answer: ____________</div>"
            f"<table><tr><td>Material</td><td>Dissolves?</td></tr>{table}</table><p>{last}</p></body></html>")


SHEET = _html("Mixtures and Solutions",
              ["Sand and water are stirred together. Is this a mixture or a solution?",
               "Salt dissolves in water. What is the mixture called?",
               "How could you get the salt back out of salt water?"],
              "mixture &nbsp; solution &nbsp; dissolve &nbsp; filter &nbsp; evaporate",
              [("Sugar", "yes"), ("Pebbles", "no")], "Check your work before you hand it in.")
# Made in the same look, with other words: from across the room it is the same page.
TWIN = _html("Mixtures and Solutions",
             ["Oil floats on top of vinegar. Which liquid is denser, and how can you tell?",
              "Iron filings are mixed with sand. Which tool separates them fastest?",
              "Why does sugar disappear when it is stirred into warm tea?"],
             "magnet &nbsp; density &nbsp; particle &nbsp; sieve &nbsp; heat",
             [("Chalk", "no"), ("Kool-Aid", "yes")], "Explain your thinking in full sentences.")
ELSEWHERE = _html("Habitats of the Ocean",
                  ["Name two animals that live in the deep ocean.", "What do kelp forests give fish?",
                   "Why is the deep ocean dark?"],
                  "coral &nbsp; kelp &nbsp; tide &nbsp; reef", [("Shark", "no")], "Draw a fish in its habitat.")


def _doc(html: str):
    return fitz.open(stream=html_to_pdf_bytes(html), filetype="pdf")


def _sheet_of(doc, title="Mixtures and Solutions") -> dict:
    pages = [pp.page_ref(doc[i], i + 1, pp._names_in_text(doc[i])) for i in range(len(doc))]
    return {"sig": f"test.{title}", "assignment_id": "a", "title": title, "version": 1, "class_id": None, "pages": pages}


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                     # an older Pillow
        return ImageFont.load_default()


def _render(page, dpi: int = pp.OUT):
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _scan_of(page, *, name=None, names=None, turn=0, tilt=0.0, size=1.0, noise=0, keep=None, at_top=None):
    """A page as a scanner hands it back: a name written on its line (or at ``at_top``, a point in the page's
    blank top), then turned, tilted, shrunk or grainy."""
    img = _render(page)
    k = pp.OUT / 72.0
    if name and at_top:
        ImageDraw.Draw(img).text((at_top[0] * k, at_top[1] * k), name, fill=0, font=_font(26))
    elif name and names:
        x0, y0, x1, y1 = names[0]
        ImageDraw.Draw(img).text((x0 * k + 30, y0 * k - 4), name, fill=0, font=_font(26))
    if keep is not None:
        keep.append(img.copy())
    if size != 1.0:
        img = img.resize((round(img.width * size), round(img.height * size)), Image.BICUBIC)
    if tilt:
        img = img.rotate(tilt, resample=Image.BICUBIC, fillcolor=255, expand=True)
    if turn:
        img = img.rotate(turn, expand=True)
    if noise:
        a = np.asarray(img, dtype=np.float32) + np.random.default_rng(5).normal(0, noise, (img.height, img.width))
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return img


def _agree(upright, reference) -> float:
    """How much of the sheet's print the upright page has within two pixels of where the sheet has it."""
    a = np.asarray(reference.convert("L")) < 160
    b = np.asarray(upright.convert("L").resize(reference.size)) < 160
    near = b.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            near |= np.roll(np.roll(b, dy, axis=0), dx, axis=1)
    return float((a & near).sum() / max(1, a.sum()))


@pytest.fixture(scope="module")
def made():
    doc = _doc(SHEET)
    return {"doc": doc, "sheet": _sheet_of(doc), "twin": _doc(TWIN), "elsewhere": _doc(ELSEWHERE)}


# ---------------------------------------------------------------------------
# 1. Lining a page up with the sheet, with no model
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("how", [{}, {"turn": 180}, {"tilt": 1.4, "size": 0.94}, {"turn": 90, "tilt": -0.8},
                                 {"noise": 18}, {"size": 0.86, "tilt": -2.2}])
def test_each_page_lines_up_however_it_was_scanned(made, how):
    for n in (1, 2):
        ref = made["sheet"]["pages"][n - 1]
        got = pp.place(_scan_of(made["doc"][n - 1], **how), made["sheet"])
        assert got["status"] == "matched", got
        assert (got["page"], got["pages"]) == (n, 2)
        assert got["doubt"] <= pp.MAX_DOUBT and got["missing"] <= pp.MISSING
        up = pp.upright(_scan_of(made["doc"][n - 1], **how), got, ref)
        assert up.size == _render(made["doc"][n - 1]).size
        assert _agree(up, _render(made["doc"][n - 1])) > 0.93


def test_the_page_before_it_makes_the_search_shorter_never_the_answer(made):
    first = pp.place(_scan_of(made["doc"][0], tilt=0.6), made["sheet"])
    # told to expect page 2, it still finds page 1
    again = pp.place(_scan_of(made["doc"][0], tilt=0.6), made["sheet"], hint=first["hint"], expect=2)
    assert (again["status"], again["page"]) == ("matched", 1)


def test_a_page_of_another_sheet_is_not_placed(made):
    for page in made["elsewhere"]:
        got = pp.place(_scan_of(page), made["sheet"])
        assert got["status"] == "unreadable" and got["why"] in ("plain_other", "plain_unsure"), got
    blank_ish = Image.new("L", (1275, 1650), 255)                      # a page that is nothing like it
    ImageDraw.Draw(blank_ish).ellipse([300, 300, 900, 900], outline=0, width=8)
    assert pp.place(blank_ish, made["sheet"])["why"] == "plain_other"


def test_a_sheet_in_the_same_look_with_other_words_is_not_placed(made):
    """Its boxes and lines are where the sheet's are; its words are not. One question of a child's paper must
    never be marked against another sheet's key."""
    for page in made["twin"]:
        got = pp.place(_scan_of(page), made["sheet"])
        assert got["status"] == "unreadable", got
        assert got["why"] in ("plain_other", "plain_unsure")


def test_a_short_last_page_lines_up():
    doc = _doc(f"<!DOCTYPE html><html><head>{_STYLE}</head><body><div>Name ____________________ &nbsp; Date ______"
               "</div><h1>Short page</h1><div class='box'>1. What is a solution? ________________</div>"
               "<div class='box pb'>2. Give an example of a mixture you can see at home.</div></body></html>")
    sheet = _sheet_of(doc, "Short page")
    got = pp.place(_scan_of(doc[1], tilt=0.9), sheet)
    assert (got["status"], got["page"]) == ("matched", 2), got


# ---------------------------------------------------------------------------
# 2. Names: covered for the reader, kept as a picture for the teacher alone
# ---------------------------------------------------------------------------
def test_the_name_and_the_blank_top_are_covered_and_the_name_picture_holds_the_name(made):
    ref = made["sheet"]["pages"][0]
    assert ref["names"], "the Name line was found in the sheet's text"
    kept: list = []
    scan = _scan_of(made["doc"][0], name="Ava Stone", names=ref["names"], tilt=1.1, keep=kept)
    got = pp.place(scan, made["sheet"])
    up = pp.upright(scan, got, ref)
    clean = np.asarray(pp.cover(up, ref, got["doubt"]))
    k = pp.OUT / 72.0
    for x0, y0, x1, y1 in ref["names"]:
        written = clean[round(y0 * k) - 4:round(y1 * k) + 4, round(x0 * k):round(x1 * k)]
        assert written.min() >= 250                                   # nothing of the name is left
    assert np.asarray(up)[round(ref["names"][0][1] * k):round(ref["names"][0][3] * k),
                          round(ref["names"][0][0] * k):round(ref["names"][0][2] * k)].min() < 100
    # the question itself is still there for the reader
    assert (clean[round(ref["names"][0][3] * k) + 120:, :] < 100).sum() > 2000
    picture = Image.open(io.BytesIO(pp.name_picture(up, ref)))
    assert (np.asarray(picture.convert("L")) < 100).sum() > 200          # the teacher sees the name
    assert picture.width < 0.6 * ref["w"] * k                          # and only round it, big enough to read

    # A name written in the blank top, away from the Name line, is in the picture too.
    assert ref["top"] > 20
    x = ref["w"] - 160.0
    scan = _scan_of(made["doc"][0], name="Ben Ortiz", at_top=(x, 4.0), tilt=-0.8)
    got = pp.place(scan, made["sheet"])
    up = pp.upright(scan, got, ref)
    picture = Image.open(io.BytesIO(pp.name_picture(up, ref)))
    ink = np.asarray(picture.convert("L")) < 100
    assert ink[:, -round(150 * k):].sum() > 200                         # the right end holds that name
    clean = np.asarray(pp.cover(up, ref, got["doubt"]))
    assert clean[: round(ref["top"] * k), round(x * k):].min() >= 250   # and the reader never sees it


def test_the_padding_grows_with_doubt():
    ref = {"names": [[100.0, 40.0, 300.0, 56.0]], "top": 30.0, "w": 612.0, "h": 792.0}
    sure, doubtful = pp.private_boxes(ref, 0.0), pp.private_boxes(ref, 3.0)
    assert sure[0] == [90.0, 30.0, 310.0, 66.0] and doubtful[0] == [84.0, 24.0, 316.0, 72.0]
    assert sure[1][3] == pytest.approx(35.0)                           # the blank top, with its own room


# ---------------------------------------------------------------------------
# 3. Which sheets can be graded this way
# ---------------------------------------------------------------------------
def _row(**more):
    base = {"assignment_id": "a", "output_template_id": "worksheet", "file_paths": {"student_html": SHEET},
            "questions": [{"question_number": 1, "question_text": "x", "answer": "7"}],
            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "7"}]}}
    return {**base, **more}


def test_a_sheet_says_why_it_cannot_be_graded_from_plain_copies():
    assert pp.why_not(_row()) is None
    assert "not handed in" in pp.why_not(_row(output_template_id="slide_deck"))
    assert "answer key" in pp.why_not(_row(questions=[{"question_number": 1, "question_text": "x"}], answer_key={}))
    from src.lms_agents.tools import sheet_codes as sc
    two = f"<html><body>{sc._TICKET_OPEN}a</div>{sc._TICKET_OPEN}b</div></body></html>"
    assert "two to a page" in pp.why_not(_row(output_template_id="exit_ticket", file_paths={"student_html": two}))


def test_whose_note_is_the_one_review_clears():
    assert pp.WHOSE == grade_review.WHOSE_NOTES[0]
    assert pp.unread_note({"why": "plain_other", "plain_title": "Quiz"}).startswith("This page has no Lulia code and is not a page of “Quiz”")
    assert pp.unread_note({"why": "plain_sheet", "plain_note": "Upload it again."}) == "Upload it again."
    assert pp.unread_note({"why": "no_code"}) is None


# ---------------------------------------------------------------------------
# 4. A stack, end to end
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def room():
    a, b = _register("plain"), _register("plainb")
    cid = _new_class(a)
    other = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Ortiz"), (3, "Cy Lee"), (4, "Dee Fox")])
    aid = _new_assignment(a["teacher_id"], cid, html=SHEET)
    conn = _conn()
    try:
        sheet = pp.layout(conn, aid)
        doc = fitz.open(stream=pp.source_pdf(pp.sheet_row(conn, aid)), filetype="pdf")
    finally:
        conn.close()
    return {"a": a, "b": b, "cid": cid, "other": other, "kids": kids, "aid": aid, "sheet": sheet, "doc": doc}


def _conn():
    from src.lms_agents.tools.db import get_connection
    return get_connection()


@pytest.fixture
def reader(monkeypatch):
    sent: list = []

    def fake(pages, questions):
        sent.append(pages)
        return {"responses": {"1": "7", "2": "11", "3": "12"}, "confidence": {"1": 0.9, "2": 0.9, "3": 0.9},
                "flagged": [], "student_name": None}

    monkeypatch.setattr(grading_crew, "process_pages_with_vision", fake)
    return sent


def _open(room):
    return httpx.post(f"{API}/api/v1/scan-batches", headers=_auth(room["a"]), json={}, timeout=15).json()["batch_id"]


def _add(room, batch, name, images):
    r = httpx.post(f"{API}/api/v1/scan-batches/{batch}/files", headers=_auth(room["a"]), timeout=60,
                   files={"file": (name, _pdf_of(images), "application/pdf")})
    r.raise_for_status()


def _view(room, batch):
    return httpx.get(f"{API}/api/v1/scan-batches/{batch}", headers=_auth(room["a"]), timeout=30).json()


def _settled(room, batch):
    for _ in range(120):
        view = _view(room, batch)
        if view["status"] == "open":
            return view
        time.sleep(0.5)
    raise AssertionError("the check never ended")


def _check(room, batch):
    r = httpx.post(f"{API}/api/v1/scan-batches/{batch}/check", headers=_auth(room["a"]), json={}, timeout=15)
    assert r.status_code == 200
    return _settled(room, batch)


def _choose(room, batch, body, who="a"):
    return httpx.put(f"{API}/api/v1/scan-batches/{batch}/plain", headers=_auth(room[who]), json=body, timeout=30)


def _copies(room, names, **how):
    ref = room["sheet"]["pages"][0]
    out = []
    for name in names:
        out += [_scan_of(room["doc"][0], name=name, names=ref["names"], **how), _scan_of(room["doc"][1], **how)]
    return out


def test_a_stack_with_no_codes_waits_for_the_sheet_then_grades_with_names_covered(room, reader):
    batch = _open(room)
    _add(room, batch, "plain.pdf", _copies(room, ["Ava Stone", "Ben Ortiz"], tilt=0.7))
    view = _check(room, batch)
    check = view["checked"]
    assert check["papers"] == 0 and check["problems"] == []          # not a problem: a question for the teacher
    assert check["uncoded"] == {"pages": 4, "placed": 0, "papers": 0, "error": None, "earlier": 0, "chosen": None,
                                "reads_names": False}

    listed = httpx.get(f"{API}/api/v1/scan-batches/{batch}/plain-sheets", params={"class_id": room["cid"]},
                       headers=_auth(room["a"]), timeout=30).json()
    mine = next(s for s in listed["sheets"] if s["assignment_id"] == room["aid"])
    assert mine["ready"] and mine["in_class"] and listed["sheets"][0]["in_class"]
    assert {c["class_id"] for c in listed["classes"]} >= {room["cid"], room["other"]}

    r = _choose(room, batch, {"assignment_id": room["aid"]})            # the class is the sheet's own
    assert r.status_code == 200 and r.json()["plain"] == {"assignment_id": room["aid"], "class_id": room["cid"]}
    check = _settled(room, batch)["checked"]
    assert (check["uncoded"]["placed"], check["uncoded"]["papers"], check["papers"], check["complete"]) == (4, 2, 2, 2)
    assert check["uncoded"]["chosen"]["title"] == "Adding Within 20"
    assert check["files"][0]["lined"] == 4 and check["absent"] == []    # nobody is missing until they are named

    summary = si.process_batch(batch)
    assert summary["submissions"] == 2 and len(reader) == 2 and all(len(p) == 2 for p in reader)
    box = [round(v * pp.OUT / 72.0) for v in room["sheet"]["pages"][0]["names"][0]]
    for pages in reader:                                               # the name never reached the reader
        first = np.asarray(Image.open(io.BytesIO(pages[0])).convert("L"))
        assert first[box[1] - 4:box[3] + 4, box[0]:box[2]].min() >= 250
    rows = _sql("SELECT submission_id::text, student_id, status, class_id::text FROM submissions "
                "WHERE assignment_id = %s::uuid ORDER BY created_at", room["aid"])
    assert [(r[1], r[2], r[3]) for r in rows] == [(None, "needs_review", room["cid"])] * 2
    notes = _sql("SELECT note FROM scan_pages WHERE submission_id = %s::uuid AND note IS NOT NULL", rows[0][0])
    assert any(pp.WHOSE in n[0] for n in notes)

    view = _view(room, batch)
    copies = [c for c in view["copies"] if c["assignment_id"] == room["aid"]]
    assert all(c["plain"] and c["name_picture"] for c in copies)
    mine = next(c for c in view["classes"] if c["class_id"] == room["cid"])
    assert (mine["unnamed"], mine["missing"]) == (2, [])
    from src.lms_agents.tools import storage
    for (key,) in _sql("SELECT name_key FROM scan_pages WHERE submission_id = ANY(%s::uuid[]) AND name_key IS NOT NULL",
                       [r[0] for r in rows]):
        buf = io.BytesIO()                                             # the name picture holds the name
        storage.get_to_fileobj(si.scans_bucket(), key, buf)
        assert (np.asarray(Image.open(io.BytesIO(buf.getvalue())).convert("L")) < 100).sum() > 200

    # The teacher says whose: the note goes, and a paper nothing else holds back is ready to approve.
    named = httpx.put(f"{API}/api/v1/submissions/{rows[0][0]}/student", headers=_auth(room["a"]),
                      json={"student_id": room["kids"][1]}, timeout=15)
    assert named.status_code == 200 and named.json()["review_state"] == "ready", named.text
    assert _sql("SELECT COUNT(*) FROM scan_pages WHERE submission_id = %s::uuid AND note LIKE %s",
                rows[0][0], f"%{pp.WHOSE}%") == [(0,)]
    mine = next(c for c in _view(room, batch)["classes"] if c["class_id"] == room["cid"])
    assert mine["unnamed"] == 1 and mine["missing"] == []


def test_a_page_of_another_sheet_in_the_stack_is_held_with_why(room, reader):
    batch = _open(room)
    elsewhere = _doc(ELSEWHERE)
    _add(room, batch, "mixed.pdf", _copies(room, ["Cy Lee"]) + [_scan_of(elsewhere[0])])
    _check(room, batch)
    assert _choose(room, batch, {"assignment_id": room["aid"], "class_id": room["cid"]}).status_code == 200
    check = _settled(room, batch)["checked"]
    assert (check["uncoded"]["pages"], check["uncoded"]["placed"], check["papers"]) == (3, 2, 1)
    assert [(p["count"], p["note"]) for p in check["problems"]] == [
        (1, "This page has no Lulia code and is not a page of “Adding Within 20”, so it was not graded. If it is "
            "another sheet, scan it in a stack of its own and choose that sheet.")]
    # changing their mind: the pages are not graded and are asked about again
    assert _choose(room, batch, {"assignment_id": None}).status_code == 200
    check = _settled(room, batch)["checked"]
    assert check["papers"] == 0 and check["uncoded"]["chosen"] is None and check["uncoded"]["pages"] == 3


def test_a_copy_printed_before_the_sheet_was_changed_is_marked_against_its_own_version(room, reader):
    """The teacher printed the sheet plain, changed one number in Lulia, then scanned: the old copies are marked
    against the version they show, though only one digit differs, and the new ones against the new."""
    first = SHEET.replace("Salt dissolves in water.", "Salt dissolves in 250 mL of water.")
    old = _new_assignment(room["a"]["teacher_id"], room["cid"], html=first)
    new = _new_assignment(room["a"]["teacher_id"], room["cid"], html=first.replace("250 mL", "350 mL"))
    _sql("UPDATE assignments SET source_assignment_id = %s::uuid, version = 2 WHERE assignment_id = %s::uuid RETURNING 1",
         old, new)
    conn = _conn()
    try:
        doc = {aid: fitz.open(stream=pp.source_pdf(pp.sheet_row(conn, aid)), filetype="pdf") for aid in (old, new)}
        sheet = pp.layout(conn, new)
    finally:
        conn.close()
    assert [v["assignment_id"] for v in sheet["versions"]] == [old] and list(sheet["versions"][0]["pages"]) == [1]
    names = sheet["pages"][0]["names"]
    batch = _open(room)
    _add(room, batch, "both.pdf", [_scan_of(doc[old][0], name="Ben Ortiz", names=names, tilt=0.8), _scan_of(doc[old][1]),
                                   _scan_of(doc[new][0], name="Cy Lee", names=names, noise=12), _scan_of(doc[new][1])])
    _check(room, batch)
    listed = httpx.get(f"{API}/api/v1/scan-batches/{batch}/plain-sheets", headers=_auth(room["a"]), timeout=30).json()
    assert old not in {s["assignment_id"] for s in listed["sheets"]}    # one entry a sheet, its newest version
    assert _choose(room, batch, {"assignment_id": new}).status_code == 200
    check = _settled(room, batch)["checked"]
    assert (check["papers"], check["uncoded"]["placed"], check["uncoded"]["earlier"]) == (2, 4, 1)
    assert {s["assignment_id"]: s["papers"] for s in check["sheets"]} == {old: 1, new: 1}
    si.process_batch(batch)
    assert sorted(r[0] for r in _sql("SELECT assignment_id::text FROM submissions WHERE assignment_id = ANY(%s::uuid[])",
                                     [old, new])) == sorted([old, new])


def test_a_copy_whose_pages_are_of_different_versions_is_not_read():
    copy = {"pages": {1: {"plain": {"fits": [["old", 1]]}}, 2: {"plain": {"fits": [["new", 2]]}}}}
    assert pp.version_of(copy, [["new", 2], ["old", 1]]) is None
    same = {"pages": {1: {"plain": {"fits": None}}, 2: {"plain": {"fits": [["new", 2], ["old", 1]]}}}}
    assert pp.version_of(same, [["new", 2], ["old", 1]]) == ["new", 2]
    older = {"pages": {1: {"plain": {"fits": [["old", 1], ["oldest", 0]]}}, 2: {"plain": {"fits": None}}}}
    assert pp.version_of(older, [["new", 2], ["old", 1], ["oldest", 0]]) == ["old", 1]


def test_only_the_teachers_own_sheet_and_class_and_a_sheet_that_can_be_graded(room):
    batch = _open(room)
    _add(room, batch, "one.pdf", _copies(room, ["Dee Fox"]))
    _check(room, batch)
    theirs = _new_assignment(room["b"]["teacher_id"], None, html=SHEET)
    assert _choose(room, batch, {"assignment_id": theirs}).status_code == 403
    their_class = _new_class(room["b"])
    assert _choose(room, batch, {"assignment_id": room["aid"], "class_id": their_class}).status_code == 403
    assert _choose(room, batch, {"assignment_id": room["aid"]}, who="b").status_code in (403, 404)
    deck = _new_assignment(room["a"]["teacher_id"], room["cid"], template="slide_deck", html=SHEET)
    r = _choose(room, batch, {"assignment_id": deck})
    assert r.status_code == 422 and "not handed in" in r.json()["detail"]
    loose = _new_assignment(room["a"]["teacher_id"], None, html=SHEET)  # filed in no class, and two classes to pick from
    r = _choose(room, batch, {"assignment_id": loose})
    assert r.status_code == 422 and r.json()["detail"] == "Say which class these copies are from."
    listed = httpx.get(f"{API}/api/v1/scan-batches/{batch}/plain-sheets", headers=_auth(room["a"]), timeout=30).json()
    assert theirs not in {s["assignment_id"] for s in listed["sheets"]}
    assert not any(s["assignment_id"] == deck for s in listed["sheets"])    # slides are never offered


def test_a_sheet_whose_name_line_cannot_be_found_is_refused(room):
    no_name = SHEET.replace("<div>Name ____________________ &nbsp; Date __________</div>", "")
    aid = _new_assignment(room["a"]["teacher_id"], room["cid"], html=no_name)
    conn = _conn()
    try:                    # the connection goes back to the pool when layout refuses, or the pool tests see it
        with pytest.raises(pp.PlainUnavailable, match="Name line"):
            pp.layout(conn, aid)
    finally:
        conn.close()


def _name(room, paper, kid, who="a"):
    return httpx.put(f"{API}/api/v1/submissions/{paper}/student", headers=_auth(room[who]), json={"student_id": kid},
                     timeout=15)


def _leave_out(room, paper, who="a"):
    return httpx.post(f"{API}/api/v1/submissions/{paper}/leave-out", headers=_auth(room[who]), timeout=15)


def test_a_stack_with_two_classes_files_each_paper_in_its_students_class_or_leaves_it_out(room, reader):
    """Phase 188: Brian's stack of a sheet printed without codes held his 5th graders' copies as well as his 6th
    graders'. Nothing reads a name: the teacher names each paper from any of their classes, and it files there."""
    fifth = _roster(room["a"], room["other"], [(1, "Eli Park"), (2, "Fay Moss")])
    batch = _open(room)
    _add(room, batch, "two classes.pdf", _copies(room, ["Ava Stone", "Eli Park", "Zed Nobody"]))
    _check(room, batch)
    assert _choose(room, batch, {"assignment_id": room["aid"], "class_id": room["cid"]}).status_code == 200
    _settled(room, batch)
    assert si.process_batch(batch)["submissions"] == 3
    view = _view(room, batch)
    papers = [c["submission_id"] for c in view["copies"]]
    assert all(c["class_id"] == room["cid"] and c["plain"] and not c["student_id"] for c in view["copies"])
    review = httpx.get(f"{API}/api/v1/submissions/{papers[1]}/review", headers=_auth(room["a"]), timeout=30).json()
    assert review["plain"] is True and review["class_id"] == room["cid"]

    r = _name(room, papers[0], room["kids"][1])
    assert r.status_code == 200 and not r.json()["moved"] and r.json()["class_id"] == room["cid"]
    r = _name(room, papers[1], fifth[1])                   # a 5th grader's copy goes to 5th grade
    assert r.status_code == 200, r.text
    assert r.json()["moved"] and r.json()["class_id"] == room["other"] and r.json()["review_state"] == "ready"
    assert _sql("SELECT class_id::text, student_id::text FROM submissions WHERE submission_id = %s::uuid",
                papers[1]) == [(room["other"], fifth[1])]
    view = _view(room, batch)
    assert {c["class_id"] for c in view["classes"]} == {room["cid"], room["other"]}
    assert all(c["missing"] == [] for c in view["classes"]) and view["missing"] == []   # one paper has no name yet

    # The paper's own page leaves off the students who already have a paper of this sheet.
    review = httpx.get(f"{API}/api/v1/submissions/{papers[2]}/review", headers=_auth(room["a"]), timeout=30).json()
    assert {room["kids"][1], fifth[1]} <= set(review["taken"])
    # Another teacher cannot name it or leave it out, and a named paper is not left out.
    assert _name(room, papers[2], fifth[1], who="b").status_code in (403, 404)
    assert _leave_out(room, papers[2], who="b").status_code in (403, 404)
    assert _leave_out(room, papers[0]).status_code == 409
    # None of the teacher's students: its marks go, and its pages stay in the stack, unread, with why.
    r = _leave_out(room, papers[2])
    assert r.status_code == 200 and r.json()["left_out"] is True
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id = %s::uuid", papers[2]) == [(0,)]
    assert _sql("SELECT COUNT(*) FROM grades WHERE submission_id = %s::uuid", papers[2]) == [(0,)]
    assert _sql("SELECT status, note FROM scan_pages WHERE batch_id = %s::uuid AND submission_id IS NULL "
                "AND status = 'left_out'", batch) == [("left_out", "You left this paper out: it is not one of your "
                                                      "students'.")] * 2
    view = _view(room, batch)
    assert view["left_out"] == 1 and len(view["copies"]) == 2 and view["problems"] == []
    by_class = {c["class_id"]: c for c in view["classes"]}
    assert {m["student_id"] for m in by_class[room["cid"]]["missing"]} == {room["kids"][2], room["kids"][3], room["kids"][4]}
    assert {m["student_id"] for m in by_class[room["other"]]["missing"]} == {fifth[2]}

    # A paper's student can change until it is approved, and it moves back with them.
    r = _name(room, papers[1], room["kids"][3])
    assert r.status_code == 200 and r.json()["moved"] and r.json()["class_id"] == room["cid"]

    # A coded paper is never left out: its code says it is this teacher's sheet for this class.
    coded = _sql("INSERT INTO submissions (assignment_id, class_id, status, submission_method) "
                 "VALUES (%s::uuid, %s::uuid, 'needs_review', 'scan') RETURNING submission_id::text",
                 room["aid"], room["cid"])[0][0]
    try:
        assert _leave_out(room, coded).status_code == 409
    finally:
        _sql("DELETE FROM submissions WHERE submission_id = %s::uuid", coded)


# ---------------------------------------------------------------------------
# 5. The name on a paper, read (Phase 189)
# ---------------------------------------------------------------------------
def _hand(*texts, confidence=97.0):
    return [{"text": "Name", "confidence": 99.0, "handwriting": False, "line": 0}] + [
        {"text": t, "confidence": confidence, "handwriting": True, "line": 0} for t in texts]


@pytest.fixture
def names(monkeypatch):
    """The name reader turned on, with a stand-in for Amazon's reader: it is given each name picture in turn and
    answers with the next of ``names.say``. ``names.seen`` are the pictures it was given."""
    from types import SimpleNamespace
    from src.lms_agents.tools import name_reader

    box = SimpleNamespace(say=[], seen=[])

    def read(picture, client=None):
        box.seen.append(picture)
        return _hand(*box.say.pop(0).split()) if box.say else []

    monkeypatch.setattr(name_reader, "enabled", lambda: True)
    monkeypatch.setattr(name_reader, "read", read)
    return box


@pytest.fixture(scope="module")
def hall():
    """A teacher with two classes and a sheet of their own, apart from ``room`` so its papers are its own."""
    a = _register("readnames")
    sixth, fifth = _new_class(a), _new_class(a)
    kids = _roster(a, sixth, [(1, "Ava Stone"), (2, "Ben Ortiz"), (3, "Cy Lee"), (4, "Emma Smith"), (5, "Emma Jones")])
    young = _roster(a, fifth, [(1, "Eli Park"), (2, "Fay Moss")])
    aid = _new_assignment(a["teacher_id"], sixth, html=SHEET)
    conn = _conn()
    try:
        sheet = pp.layout(conn, aid)
        doc = fitz.open(stream=pp.source_pdf(pp.sheet_row(conn, aid)), filetype="pdf")
    finally:
        conn.close()
    return {"a": a, "cid": sixth, "other": fifth, "kids": kids, "young": young, "aid": aid, "sheet": sheet, "doc": doc}


def _graded(hall, written, **how):
    """A stack of copies with these names written on them, lined up with the sheet and graded."""
    batch = _open(hall)
    _add(hall, batch, "plain.pdf", _copies(hall, written, **how))
    _check(hall, batch)
    assert _choose(hall, batch, {"assignment_id": hall["aid"], "class_id": hall["cid"]}).status_code == 200
    _settled(hall, batch)
    return batch, si.process_batch(batch)


def _papers(hall, batch):
    return [c for c in _view(hall, batch)["copies"] if c["assignment_id"] == hall["aid"]]


def test_the_name_on_a_paper_is_read_and_the_paper_is_that_students(hall, reader, names):
    from src.lms_agents.tools import name_reader
    names.say = ["Ava Stone", "Ortiz Ben", "Eli", "Emma", "Zed Nobody"]
    batch, summary = _graded(hall, ["Ava Stone", "Ben Ortiz", "Eli Park", "Emma", "Zed Nobody"])
    assert summary["submissions"] == 5

    # Only the picture of the name went to the name reader, and no name went to the reader that grades.
    assert len(names.seen) == 5 and len(reader) == 5
    box = [round(v * pp.OUT / 72.0) for v in hall["sheet"]["pages"][0]["names"][0]]
    for picture in names.seen:
        img = Image.open(io.BytesIO(picture))
        assert img.height < 200 and (np.asarray(img.convert("L")) < 100).sum() > 200      # a strip with writing on it
    for pages in reader:
        first = np.asarray(Image.open(io.BytesIO(pages[0])).convert("L"))
        assert first[box[1] - 4:box[3] + 4, box[0]:box[2]].min() >= 250

    papers = _papers(hall, batch)
    assert [(p["student_id"], p["class_id"], p["read_name"]) for p in papers] == [
        (hall["kids"][1], hall["cid"], True),
        (hall["kids"][2], hall["cid"], True),
        (hall["young"][1], hall["other"], True),              # a 5th grader's copy in a 6th grade stack goes to 5th
        (None, hall["cid"], False),                           # two Emmas: the teacher says which
        (None, hall["cid"], False),                           # nobody on any list
    ]
    assert all(p["plain"] and p["name_picture"] for p in papers)
    # A read name holds nothing back: the paper is a draft that is ready, and still the teacher's to approve.
    assert [p["review_state"] for p in papers] == ["ready", "ready", "ready", "needs_you", "needs_you"]
    assert name_reader.READ in papers[0]["note"] and pp.WHOSE in papers[3]["note"]
    assert _sql("SELECT COUNT(*) FROM submissions WHERE assignment_id = %s::uuid AND approved_at IS NOT NULL",
                hall["aid"]) == [(0,)]
    by_class = {c["class_id"]: c for c in _view(hall, batch)["classes"]}
    assert (by_class[hall["cid"]]["unnamed"], by_class[hall["other"]]["unnamed"]) == (2, 0)

    review = httpx.get(f"{API}/api/v1/submissions/{papers[0]['submission_id']}/review", headers=_auth(hall["a"]),
                       timeout=30).json()
    assert review["read_name"] is True and review["plain"] is True and review["name_picture"]

    # The teacher changes one Lulia read: it is theirs now, and what the pages said about the reading goes.
    r = _name(hall, papers[1]["submission_id"], hall["kids"][3])
    assert r.status_code == 200 and r.json()["review_state"] == "ready", r.text
    after = _papers(hall, batch)[1]
    assert (after["student_id"], after["read_name"], after["note"]) == (hall["kids"][3], False, None)
    # A changed mark does not send a paper back to the teacher only because its name was read.
    conn = _conn()
    try:
        cur = conn.cursor()
        assert grade_review.forced(cur, papers[0]["submission_id"]) is False
        assert grade_review.forced(cur, papers[3]["submission_id"]) is True
        cur.close()
    finally:
        conn.close()


def test_a_read_name_never_takes_the_place_of_a_paper_the_teacher_named(hall, reader, names):
    """A name that was read is likely, not certain. It takes the place of an earlier paper only when that one was
    named by reading too; one the teacher named stays, and both are shown."""
    from src.lms_agents.tools import name_reader
    names.say = ["Zed Nobody"]                              # 1. not read: the teacher says it is Emma Smith's
    first, _ = _graded(hall, ["Emma Smith"])
    mine = _papers(hall, first)[0]
    assert mine["student_id"] is None
    assert _name(hall, mine["submission_id"], hall["kids"][4]).status_code == 200

    names.say = ["Emma Smith"]                              # 2. the same copy scanned again, and read this time
    second, summary = _graded(hall, ["Emma Smith"])
    assert summary["submissions"] == 1 and summary.get("replaced", 0) == 0
    again = _papers(hall, second)[0]
    assert again["student_id"] == hall["kids"][4] and again["review_state"] == "needs_you"
    assert name_reader.KEPT_BOTH in again["note"] and again["read_name"]
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id = %s::uuid", mine["submission_id"]) == [(1,)]

    names.say = ["Emma Smith"]                              # 3. and again: the paper read last time is replaced
    third, summary = _graded(hall, ["Emma Smith"])
    assert summary["replaced"] == 1
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id = %s::uuid", again["submission_id"]) == [(0,)]
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id = %s::uuid", mine["submission_id"]) == [(1,)]

    names.say = ["Eli Park", "Eli Park"]                    # two copies with one name in a stack: both are shown
    twice, _ = _graded(hall, ["Eli Park", "Eli Park"])
    assert [p["review_state"] for p in _papers(hall, twice)][1] == "needs_you"
    assert "A second copy for this student was in the stack." in _papers(hall, twice)[1]["note"]


def test_with_the_reader_off_nothing_reads_a_name(hall, reader, monkeypatch):
    from src.lms_agents.tools import name_reader
    called = []
    monkeypatch.delenv("NAME_READER", raising=False)
    monkeypatch.setattr(name_reader, "_textract", lambda: called.append(1))
    batch, summary = _graded(hall, ["Dee Fox"])
    assert summary["submissions"] == 1 and called == []
    assert [(p["student_id"], p["read_name"]) for p in _papers(hall, batch)] == [(None, False)]


# ---------------------------------------------------------------------------
# 6. The worksheet made from the stack itself (Phase 189)
# ---------------------------------------------------------------------------
class _Kept:
    """Storage that holds one stack in memory, for ``si.Stack``."""

    def __init__(self, files):
        self.files = files

    def get_to_fileobj(self, bucket, key, buf):
        buf.write(self.files[key])


def _answered(page, name, names_box, seed):
    """A copy a child filled in: their name on the line and their own writing in the answer spaces."""
    img = _scan_of(page, name=name, names=names_box) if name else _render(page)
    rng = np.random.default_rng(seed)
    draw = ImageDraw.Draw(img)
    for _ in range(5):
        x, y = int(rng.integers(150, img.width - 400)), int(rng.integers(420, img.height - 200))
        draw.text((x, y), "".join(rng.choice(list("abcdefghkmnprstuwxyz 37"), size=int(rng.integers(4, 12)))),
                  fill=0, font=_font(int(rng.integers(20, 30))))
    return img


def _class_set(doc, ref, kids, **how):
    out = []
    for n, kid in enumerate(kids):
        for i in range(len(doc)):
            img = _answered(doc[i], kid if i == 0 else None, ref["names"], seed=n * 10 + i)
            if how.get("tilt"):
                img = img.rotate(how["tilt"] * (1 if n % 2 else -1), resample=Image.BICUBIC, fillcolor=255)
            out.append(img)
    return out


KIDS = ["Ava Stone", "Ben Ortiz", "Cy Lee", "Dee Fox", "Eli Park", "Fay Moss", "Gus Hale", "Ida Roy"]


def test_a_blank_worksheet_is_what_every_copy_in_a_stack_has_in_common():
    from src.lms_agents.tools import stack_blank

    doc = _doc(SHEET)
    sheet = _sheet_of(doc)
    images = _class_set(doc, sheet["pages"][0], KIDS, tilt=0.5)
    stack = si.Stack([{"storage_key": "k", "reading": None}], _Kept({"k": _pdf_of(images)}))
    loose = [{"file": 0, "file_page": n + 1} for n in range(len(images))]
    try:
        pdf, facts = stack_blank.from_stack(stack, loose)
    finally:
        stack.close()
    assert facts == {"pages": 2, "copies": [8, 8], "strays": 0, "loose": 16}

    made = fitz.open(stream=pdf, filetype="pdf")
    assert len(made) == 2
    front = _render(made[0])
    # Nobody's name and nobody's writing is on it: where the first copy has ink the sheet does not, the blank has none.
    # The sheet is in the first copy's own frame, so the clean page is tilted the way that copy was.
    first = np.asarray(images[0].convert("L").resize(front.size)) < 110
    tilted = _render(doc[0]).rotate(-0.5, resample=Image.BICUBIC, fillcolor=255)
    clean = np.asarray(tilted.resize(front.size)) < 200
    grown = clean.copy()
    for dy in range(-6, 7, 3):
        for dx in range(-6, 7, 3):
            grown |= np.roll(np.roll(clean, dy, axis=0), dx, axis=1)
    written = first & ~grown
    assert written.sum() > 1500                                         # the first child wrote plenty
    assert ((np.asarray(front.convert("L")) < 110) & written).sum() < 0.03 * written.sum()
    # ... and every page of the stack lines up with it as with the sheet itself.
    blank = {"sig": "made", "assignment_id": "a", "title": "made", "version": 1, "class_id": None, "versions": [],
             "pages": [pp.page_ref(made[i], i + 1, sheet["pages"][i]["names"] if i == 0 else []) for i in range(2)]}
    got = [pp.place(img, blank) for img in images]
    assert [g["status"] for g in got] == ["matched"] * 16
    assert [g["page"] for g in got] == [1, 2] * 8


def test_too_few_copies_or_pages_of_different_sheets_make_no_worksheet():
    from src.lms_agents.tools import stack_blank

    doc = _doc(SHEET)
    sheet = _sheet_of(doc)

    def made_from(images):
        stack = si.Stack([{"storage_key": "k", "reading": None}], _Kept({"k": _pdf_of(images)}))
        try:
            return stack_blank.from_stack(stack, [{"file": 0, "file_page": n + 1} for n in range(len(images))])
        finally:
            stack.close()

    with pytest.raises(stack_blank.StackBlankError, match="at least 6 copies"):
        made_from(_class_set(doc, sheet["pages"][0], KIDS[:3]))         # one child's writing could outvote the paper
    others = [_render(_doc(h)[0]) for h in (SHEET, TWIN, ELSEWHERE)] * 5
    with pytest.raises(stack_blank.StackBlankError):
        made_from(others[:13])                                          # no page has six copies
    # Two worksheets in one look with other words, scanned together: neither one's words are on most copies, so
    # what they share is a page without its questions. No sheet is made of that.
    twin = _doc(TWIN)
    ours = _class_set(doc, sheet["pages"][0], KIDS, tilt=0.4)
    theirs = _class_set(twin, _sheet_of(twin, "twin")["pages"][0], KIDS, tilt=0.4)
    with pytest.raises(stack_blank.StackBlankError, match="copies of one worksheet"):
        made_from([page for pair in zip(ours, theirs) for page in pair])


def test_a_stack_of_a_worksheet_lulia_did_not_make_becomes_the_sheet_and_is_graded(hall, reader, names):
    """The whole of what Brian asked for: a worksheet that is not Lulia's, no blank to upload, names read."""
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock
    from src.lms_agents.tools import stack_blank

    doc = _doc(TWIN)                                         # a worksheet Lulia has never seen
    ref = _sheet_of(doc, "twin")["pages"][0]
    kids = ["Ava Stone", "Ben Ortiz", "Cy Lee", "Emma Smith", "Emma Jones", "Eli Park"]
    batch = _open(hall)
    _add(hall, batch, "quiz.pdf", _class_set(doc, ref, kids))
    check = _check(hall, batch)["checked"]
    assert check["uncoded"]["pages"] == 12 and check["uncoded"]["chosen"] is None

    # Another teacher cannot start it, and a class has to be said when the teacher has two.
    other = _register("readnamesb")
    make = f"{API}/api/v1/scan-batches/{batch}/plain/make-sheet"
    assert httpx.post(make, headers=_auth(other), json={}, timeout=15).status_code in (403, 404)
    assert httpx.post(make, headers=_auth(hall["a"]), json={}, timeout=15).status_code == 422

    # The job, run here with a stand-in for the model that reads the made sheet (the route runs the same job).
    _sql("UPDATE scan_batches SET plain = %s::jsonb, status = 'checking', heartbeat_at = NOW() WHERE batch_id = %s::uuid "
         "RETURNING 1", json.dumps({"making": True, "class_id": hall["cid"]}), batch)
    reading = {"title": "Mixtures Quiz", "subject": "Science", "grade": "6", "name_line": [0.05, 0.05, 0.5, 0.09],
               "questions": [{"number": n, "text": f"Question {n}", "kind": "short", "answer": a, "alternatives": [],
                              "points": 1, "uses_picture": False, "unsure": None}
                             for n, a in ((1, "7"), (2, "11"), (3, "12"))]}
    client = SimpleNamespace(messages=SimpleNamespace(create=Mock(side_effect=[
        SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(r))])
        for r in (reading, {"results": [{"question_number": n, "correct": True} for n in (1, 2, 3)]})])))
    plain = stack_blank.make_for_batch(batch, client=client)
    aid = plain["assignment_id"]
    assert plain == {"class_id": hall["cid"], "assignment_id": aid, "made": True}
    sent = client.messages.create.call_args_list[0]          # what the model read holds nobody's writing: see above
    assert sent is not None

    view = _settled(hall, batch)
    chosen = view["checked"]["uncoded"]["chosen"]
    assert (chosen["assignment_id"], chosen["title"], chosen["own"], chosen["made"]) == (aid, "Mixtures Quiz", True, True)
    assert "write their name" in chosen["setup"] and view["checked"]["uncoded"]["placed"] == 0    # nothing read yet
    assert view["checked"]["papers"] == 0
    row = _sql("SELECT output_template_id, class_id::text, file_paths->'own_sheet'->>'from_stack', "
               "file_paths->'own_sheet'->>'pages' FROM assignments WHERE assignment_id = %s::uuid", aid)
    assert row == [("own_sheet", hall["cid"], "true", "2")]

    # The teacher checks the key and shows where the name is written; then the pages line up and are graded.
    box = [ref["names"][0][0] / ref["w"] - 0.01, ref["names"][0][1] / ref["h"] - 0.012,
           ref["names"][0][2] / ref["w"] + 0.01, ref["names"][0][3] / ref["h"] + 0.012]
    saved = httpx.put(f"{API}/api/v1/own-sheets/{aid}", headers=_auth(hall["a"]), timeout=60,
                      json={"name_boxes": [{"page": 1, "box": box}]})
    assert saved.status_code == 200 and saved.json()["ready"], saved.text
    assert _choose(hall, batch, {"assignment_id": aid, "class_id": hall["cid"]}).status_code == 200
    check = _settled(hall, batch)["checked"]
    assert (check["uncoded"]["placed"], check["uncoded"]["papers"], check["uncoded"]["chosen"]["setup"]) == (12, 6, None)

    names.say = ["Ava Stone", "Ben Ortiz", "Cy Lee", "Emma Smith", "Emma J", "Eli"]
    summary = si.process_batch(batch)
    assert summary["submissions"] == 6
    papers = [c for c in _view(hall, batch)["copies"] if c["assignment_id"] == aid]
    assert [p["student_id"] for p in papers] == [hall["kids"][1], hall["kids"][2], hall["kids"][3], hall["kids"][4],
                                                 hall["kids"][5], hall["young"][1]]
    assert all(p["read_name"] and p["review_state"] == "ready" for p in papers)
    assert papers[5]["class_id"] == hall["other"]


def test_a_stack_that_cannot_be_made_into_a_sheet_says_why_and_goes_back_to_the_teacher(hall):
    import json
    from src.lms_agents.tools import stack_blank

    doc = _doc(ELSEWHERE)
    batch = _open(hall)
    _add(hall, batch, "few.pdf", [_render(doc[0]), _render(doc[1])] * 2)          # two copies: too few
    _check(hall, batch)
    _sql("UPDATE scan_batches SET plain = %s::jsonb, status = 'checking', heartbeat_at = NOW() WHERE batch_id = %s::uuid "
         "RETURNING 1", json.dumps({"making": True, "class_id": hall["cid"]}), batch)
    plain = stack_blank.make_for_batch(batch)
    assert "at least 6 copies" in plain["made_error"] and "assignment_id" not in plain
    view = _settled(hall, batch)
    assert view["status"] == "open" and view["checked"]["uncoded"]["chosen"] is None
    assert view["checked"]["uncoded"]["error"] == plain["made_error"]
    # Choosing a sheet afterwards works as before.
    assert _choose(hall, batch, {"assignment_id": None}).status_code == 200
    assert _settled(hall, batch)["checked"]["uncoded"]["error"] is None
    # A stack whose pages all have codes has nothing to make a sheet from.
    empty = _open(hall)
    assert httpx.post(f"{API}/api/v1/scan-batches/{empty}/plain/make-sheet", headers=_auth(hall["a"]),
                      json={"class_id": hall["cid"]}, timeout=15).status_code == 409
