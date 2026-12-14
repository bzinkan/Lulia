"""Phase 183: a coordinate grid prints at the size the Word copy draws it.

Brian exported a coordinate-plane warm-up to Word and its grids "were the right size, looked better than when i
tried to directly print". The Word copy draws each grid at its own size. The printed page drew every drawing of a
warm-up or exit ticket at 60% (a rule for two tickets to a page, applied when one printed), and a grade 6-12 math
worksheet held its graphs to 198 px: boxes of 12 and 11 px, under the 17 px Phase 161 set for a box a student counts.

Covered here: the smallest a grid may print (`grid_floor`); a ticket's drawings at their own size unless two tickets
share the page, and a ticket with a grid printing once; a worksheet's graphs held no smaller than 17 px boxes; a page
stored before this phase told apart and drawn again, unless copies of it were already printed with scan codes.

Run: docker compose exec api pytest tests/test_grids_print_full_size.py -v
"""
from __future__ import annotations

import json
import statistics
import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_pdf, sheet_codes, template_renderer as tr, visual_renderer as vr

GRADE_6 = {"grade_level": "6", "subject": "Mathematics", "topic": "Find Distance on the Coordinate Plane"}
GRADE_9 = {"grade_level": "9", "subject": "Algebra 1", "topic": "Graphing quadratics"}
GRADE_5 = {"grade_level": "5", "subject": "Mathematics", "topic": "Graphing points"}
GRADE_4 = {"grade_level": "4", "subject": "Mathematics", "topic": "Number lines"}
NATURAL_BOX = (280 - 36) / 12          # a -6 to 6 grid as the Word copy draws it: 20.3 px


def _grid(lo=-6, hi=6, points=(), **more):
    return {"type": "coordinate_grid", "x_min": lo, "x_max": hi, "y_min": lo, "y_max": hi, "show_axis_labels": True,
            "points": [{"x": x, "y": y, "label": label} for x, y, label in points], **more}


# Brian's warm-up of 2026-12-07, as the screenshot shows it
WARM_UP = {"title": "Coordinate Plane Distance Warm-Up", "instructions": "Find each distance in units and show your work.",
           "questions": [
               {"question_number": 1, "question_text": "Find the distance from A(2, 3) to B(6, 3).", "answer": "4 units",
                "visual": _grid(points=[(2, 3, "A"), (6, 3, "B")])},
               {"question_number": 2, "question_text": "Find the distance from C(-2, -6) to D(-2, -3). Circle 2 units, "
                "3 units, or 9 units.", "answer": "3 units", "visual": _grid(points=[(-2, -6, "C"), (-2, -3, "D")])},
               {"question_number": 3, "question_text": "Find the distance from E(-5, 2) to F(3, 2). Explain which "
                "coordinate changes.", "answer": "8 units", "visual": _grid(points=[(-5, 2, "E"), (3, 2, "F")])},
               {"question_number": 4, "question_text": "Find the distance from G(1, -4) to H(1, 5).", "answer": "9 units",
                "visual": _grid(points=[(1, -4, "G"), (1, 5, "H")])},
           ]}
NUMBER_LINE = {"type": "number_line", "min": 0, "max": 10, "step": 1}
TWO_LINES = {"title": "Number Lines", "instructions": "Answer each question.",
             "questions": [{"question_number": n, "question_text": f"Mark {n + 2} on the number line.",
                            "answer": str(n + 2), "visual": NUMBER_LINE} for n in (1, 2)]}
TEN_GRAPHS = {"title": "Graphing Quadratics in Vertex Form", "instructions": "Graph each function.",
              "questions": [{"question_number": n, "question_text": f"Graph y = (x - {n % 4})^2 - {n % 3}",
                             "answer": "graph", "visual": _grid(-8, 8)} for n in range(1, 11)]}


def _sheet(content, work_order=GRADE_6, template="warm_up", key=False):
    return crew.render_python_view(template, content, {"answer_key": []}, "retro_earth", answer_key=key,
                                   work_order=work_order)


def _as_stored_before(html: str) -> str:
    """The same page as a sheet stored before Phase 183 carries it: the ticket rule that drew drawings at 60%."""
    new = ".sheet .ticket .question-visual { margin: 2px 0 4px 38px; padding: 0; }"
    assert new in html
    return html.replace(new, tr._OLD_TICKET_ZOOM)


# ---------------------------------------------------------------------------
# 1. How small a grid may print
# ---------------------------------------------------------------------------
def test_a_grid_may_print_as_small_as_boxes_of_17_px_and_no_smaller():
    # -6 to 6 is drawn with 20.3 px boxes; at 234 px tall they are 17
    assert vr.grid_floor(_grid()) == pytest.approx(280 * 17 / NATURAL_BOX, abs=0.1)
    # -8 to 8 and -10 to 10 are drawn with 17 px boxes already, and -12 to 12 smaller: their own height
    assert vr.grid_floor(_grid(-8, 8)) == 308 and vr.grid_floor(_grid(-10, 10)) == 376
    assert vr.grid_floor(_grid(-12, 12)) == 380
    # boxes are square, so a flat grid's floor is its height at 17 px boxes
    flat = {"type": "coordinate_grid", "x_min": -1, "x_max": 5, "y_min": -1, "y_max": 4}
    assert vr.natural_size(flat) == (280, 239) and vr.grid_floor(flat) == pytest.approx(239 * 17 / (244 / 6), abs=0.1)
    # anything else has no floor
    assert vr.grid_floor(NUMBER_LINE) is None and vr.grid_floor({"type": "coordinate_grid", "x_min": 3, "x_max": 1}) is None
    assert vr.grid_floor(None) is None and vr.is_grid({"type": "coordinate_plane"}) and not vr.is_grid(NUMBER_LINE)


# ---------------------------------------------------------------------------
# 2. Tickets
# ---------------------------------------------------------------------------
def test_a_ticket_with_a_grid_prints_once_and_one_without_still_prints_twice():
    one_grid = {"title": "Plot a Point", "instructions": "Answer each question.", "questions": [
        {"question_number": 1, "question_text": "Plot A(3, -2) and name its quadrant.", "answer": "IV", "visual": _grid()},
        {"question_number": 2, "question_text": "What is 3 + 4?", "answer": "7"}]}
    assert not tr.ticket_fits_twice(one_grid["questions"])
    assert _sheet(one_grid, template="exit_ticket").count('class="half-page ticket"') == 1
    # a flat grid would fit twice by height, and still prints once: two copies draw at 60%
    assert not tr.ticket_fits_twice([{"question_text": "Plot (2, 1).", "visual": {"type": "coordinate_grid",
                                      "x_min": -10, "x_max": 10, "y_min": -1, "y_max": 2}}])
    assert tr.ticket_fits_twice(TWO_LINES["questions"])
    twice = _sheet(TWO_LINES, GRADE_4, "exit_ticket")
    assert twice.count('class="half-page ticket"') == 2 and 'class="cut-line sheet-cut"' in twice
    # the 60% belongs to the two tickets beside a cut line, and to nothing else
    assert ".ticket:has(+ .sheet-cut) .question-visual" in twice and tr._OLD_TICKET_ZOOM not in twice
    # the page's estimates count a grid at the height it now prints, not as a small picture
    assert tr._visual_inches(_grid()) >= vr.natural_size(_grid())[1] / 96 > 2.5
    assert tr._visual_inches({"type": "ten_frame", "filled": 3}) == 0.65


def test_only_a_page_stored_before_with_a_grid_is_told_apart():
    fresh = _sheet(WARM_UP)
    assert not tr.shrank_grids("warm_up", WARM_UP, fresh)
    assert tr.shrank_grids("warm_up", WARM_UP, _as_stored_before(fresh))
    assert tr.shrank_grids("exit_ticket", WARM_UP, _as_stored_before(fresh))
    # no grid: drawn again it would print the same, so it is left alone
    assert not tr.shrank_grids("exit_ticket", TWO_LINES, _as_stored_before(_sheet(TWO_LINES, GRADE_4, "exit_ticket")))
    # a quiz and task cards printed their grids at their own size already
    assert not tr.shrank_grids("quiz_test", WARM_UP, _as_stored_before(fresh))
    # a grade 6-12 worksheet's graphs were held to 198 px; a grade 5 worksheet's never were
    sixth = _sheet(WARM_UP, template="worksheet")
    assert "var(--grid-floor" in sixth and 'style="--grid-floor:234.1px"' in sixth
    assert not tr.shrank_grids("worksheet", WARM_UP, sixth)
    old_cap = sixth.replace("max-height: max(198px, var(--grid-floor, 0px));", "max-height: 198px;")
    assert old_cap != sixth and tr.shrank_grids("worksheet", WARM_UP, old_cap)
    assert not tr.shrank_grids("worksheet", WARM_UP, _sheet(WARM_UP, GRADE_5, "worksheet"))
    assert not tr.shrank_grids("warm_up", WARM_UP, "") and not tr.shrank_grids("warm_up", None, fresh)


def test_a_stored_page_is_drawn_again_for_the_screen_and_print_but_a_shelf_copy_keeps_its_page():
    stored = _as_stored_before(_sheet(WARM_UP))
    row = {"output_template_id": "warm_up", "content_json": WARM_UP, "work_order": GRADE_6, "version": 2,
           "file_paths": {"student_html": stored, "answer_key_html": stored}, "answer_key": {}}
    assert assignment_pdf.grids_redrawn(row)
    drawn = assignment_pdf.html_for(row, "student")
    assert tr._OLD_TICKET_ZOOM not in drawn and "look-workbook" in drawn      # in its grade's look, from the work order
    assert assignment_pdf.html_for(row, "student", redraw_grids=False) == stored
    assert assignment_pdf.html_for(row, "teacher") != stored
    shelf = {**row, "file_paths": {**row["file_paths"], "source": "shelf/abc.html"}}
    assert not assignment_pdf.grids_redrawn(shelf) and assignment_pdf.html_for(shelf, "student") == stored


# ---------------------------------------------------------------------------
# 3. On paper (Playwright + PyMuPDF; skips without them)
# ---------------------------------------------------------------------------
def _pdf(html: str):
    pytest.importorskip("playwright")
    fitz = pytest.importorskip("fitz")
    try:
        pdf = assignment_pdf.html_to_pdf_bytes(html, timeout_ms=60_000)
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"Chromium not available: {exc}")
    return fitz.open(stream=pdf, filetype="pdf")


def _boxes(doc) -> list[float]:
    """The box of every printed grid, in CSS px: the median gap between its vertical lines."""
    out = []
    for page in doc:
        columns: dict[tuple, set] = {}
        for drawing in page.get_drawings():
            for item in drawing["items"]:
                if item[0] == "l" and abs(item[1].x - item[2].x) < 0.3 and abs(item[1].y - item[2].y) > 30:
                    span = (round(min(item[1].y, item[2].y)), round(max(item[1].y, item[2].y)))
                    columns.setdefault(span, set()).add(round(item[1].x * 2) / 2)
        for xs in columns.values():
            xs = sorted(xs)
            gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > 1]
            if len(xs) >= 5:
                out.append(statistics.median(gaps) * 96 / 72)
    return out


def _longest_line(doc) -> float:
    return max(abs(item[1].x - item[2].x) for page in doc for drawing in page.get_drawings()
               for item in drawing["items"] if item[0] == "l" and abs(item[1].y - item[2].y) < 0.3)


def test_the_warm_up_prints_its_grids_as_the_word_copy_draws_them():
    for key in (False, True):
        doc = _pdf(_sheet(WARM_UP, key=key))
        boxes = _boxes(doc)
        assert len(boxes) == 4 and all(b == pytest.approx(NATURAL_BOX, abs=0.4) for b in boxes), boxes
        assert doc.page_count == 2            # as before: drawing them at 60% saved no paper


def test_worksheet_graphs_keep_boxes_a_student_can_count():
    sixth = _pdf(_sheet(WARM_UP, template="worksheet"))
    assert len(_boxes(sixth)) == 4 and min(_boxes(sixth)) >= vr.GRID_MIN_BOX - 0.2
    # the ten-graph sheet of the high-school review: two across, and inside its three-page limit
    tenth = _pdf(_sheet(TEN_GRAPHS, GRADE_9, "worksheet"))
    assert min(_boxes(tenth)) >= vr.GRID_MIN_BOX - 0.2 and tenth.page_count <= 3


def test_two_tickets_to_a_page_draw_at_60_percent_and_a_coded_copy_of_one_does_not():
    twice = _sheet(TWO_LINES, GRADE_4, "exit_ticket")
    two_up, coded = _pdf(twice), _pdf(sheet_codes.one_ticket(twice))
    assert _longest_line(two_up) / _longest_line(coded) == pytest.approx(0.6, abs=0.03)


# ---------------------------------------------------------------------------
# 4. A sheet stored before, through the API (database, storage and Chromium)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def teacher():
    pytest.importorskip("fitz")
    from tests.test_scan_batches import _register
    return _register("grids")


def _stored_warm_up(teacher_id: str) -> str:
    from src.lms_agents.tools.db import get_connection
    aid = str(uuid.uuid4())
    stored = _as_stored_before(_sheet(WARM_UP))
    questions = [{"question_number": q["question_number"], "question_text": q["question_text"], "answer": q["answer"]}
                 for q in WARM_UP["questions"]]
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO assignments (assignment_id, teacher_id, title, output_template_id, output_format, questions, "
        "answer_key, status, file_paths, content_json, work_order, version) "
        "VALUES (%s::uuid, %s::uuid, %s, 'warm_up', 'print', %s, %s, 'complete', %s, %s, %s, 1)",
        (aid, teacher_id, WARM_UP["title"], json.dumps(questions), json.dumps({"answer_key": []}),
         json.dumps({"student_html": stored, "answer_key_html": stored}), json.dumps(WARM_UP), json.dumps(GRADE_6)))
    conn.commit()
    cur.close()
    conn.close()
    return aid


def _codes(aid: str) -> list[dict]:
    from tests.test_print_for_class import _sql
    return [r[0] for r in _sql("SELECT meta FROM sheet_codes WHERE assignment_id = %s::uuid AND pages IS NOT NULL", aid)]


def _api(teacher, path, **params):
    import httpx
    from tests.test_scan_batches import API, _auth
    r = httpx.get(f"{API}/api/v1/assignments/{path}", headers=_auth(teacher), params=params, timeout=180)
    r.raise_for_status()
    return r.json() if "json" in r.headers.get("content-type", "") else r.text


def _student_boxes(teacher, aid):
    import fitz
    import httpx
    from tests.test_scan_batches import _auth

    # Inspect the delivered pages. Private grants must conceal storage names.
    url = _api(teacher, f"{aid}/pdf")["pdf_url"]
    assert "/api/v1/assignments/files/" in url and aid not in url
    response = httpx.get(url, headers=_auth(teacher), timeout=60)
    response.raise_for_status()
    with fitz.open(stream=response.content, filetype="pdf") as doc:
        boxes = _boxes(doc)
        assert len(boxes) == 4
        return boxes


def test_a_sheet_stored_before_shows_and_prints_its_grids_full_size(teacher):
    import fitz
    from tests.test_scan_batches import _stored_pdf
    aid = _stored_warm_up(teacher["teacher_id"])
    shown = _api(teacher, aid)
    assert tr._OLD_TICKET_ZOOM not in shown["student_html"] and tr._OLD_TICKET_ZOOM not in shown["answer_key_html"]
    assert tr._OLD_TICKET_ZOOM not in _api(teacher, f"{aid}/preview")
    assert min(_student_boxes(teacher, aid)) >= vr.GRID_MIN_BOX
    master = _api(teacher, f"{aid}/coded-pdf")
    boxes = _boxes(fitz.open(stream=_stored_pdf(master["storage_key"]), filetype="pdf"))
    assert len(boxes) == 4 and min(boxes) >= vr.GRID_MIN_BOX
    assert [m.get("page") for m in _codes(aid)] == ["drawn"]
    # copies printed from the page drawn again: the screen and the next print stay that page
    assert _api(teacher, aid)["student_html"] == shown["student_html"]
    assert min(_student_boxes(teacher, aid)) >= vr.GRID_MIN_BOX


def test_a_sheet_whose_copies_were_printed_small_keeps_that_page_for_reprints(teacher):
    import fitz
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _stored_pdf
    aid = _stored_warm_up(teacher["teacher_id"])
    # its master was printed before Phase 183: a code with pages and no word on which page
    _sql("INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, pages) VALUES (%s, %s::uuid, %s::uuid, 1, 2)",
         sheet_codes.new_code(), teacher["teacher_id"], aid)
    shown = _api(teacher, aid)
    assert tr._OLD_TICKET_ZOOM in shown["student_html"]             # the page the class has
    master = _api(teacher, f"{aid}/coded-pdf")
    boxes = _boxes(fitz.open(stream=_stored_pdf(master["storage_key"]), filetype="pdf"))
    assert len(boxes) == 4 and max(boxes) < 13                       # the copies the class has: 12 px boxes
    assert [m.get("page") for m in _codes(aid)] == ["stored"]        # the same master code, now said
    assert max(_student_boxes(teacher, aid)) < 13
