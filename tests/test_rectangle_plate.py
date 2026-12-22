"""Read the student PDF back, including the geometry of every vector grid."""
from copy import deepcopy

import pymupdf
import pytest

from src.lms_agents.tools import rectangle_plate as plate


HEADER = ["Garden", "Length in meters", "Width in meters"]
GARDENS = [["Pond", 6, 4], ["Gate", 5, 3], ["Hill", 8, 2], ["Oak", 7, 3]]


@pytest.mark.parametrize("shared", [
    None, {}, {"record": [HEADER]}, {"record": "Length in meters"},
    {"record": [HEADER, ["Pond", 3]]},
    {"record": [HEADER + ["Area"], ["Pond", 6, 4, 24]]},
    {"record": [["Perimeter", *HEADER[1:]], ["Twenty", 6, 4]]},
    {"record": [["Name", "Length", "Width"], ["Box", 6, 4]]},
    {"record": [["Name", "Length (m)", "Width (ft)"], ["Box", 6, 4]]},
    {"record": [["Name", "Length (m)", "Length [m]"], ["Box", 6, 4]]},
    {"record": [["Name", "Length in years", "Width in years"], ["Box", 6, 4]]},
    {"record": [HEADER, *GARDENS, ["pond", 1, 2]]},
    {"record": [HEADER, ["<img src=picture>", 1, 2]]},
    {"record": [HEADER, ["Area 24", 6, 4]]},
    {"record": [HEADER, [None, 1, 2]]},
])
def test_unsupported_records_skip_rendering(shared):
    assert not plate.supports(shared)
    assert plate.dimensions(shared) is None
    assert plate.render(shared, page=object()) is None


@pytest.mark.parametrize("value", [0, -1, 21, "3 m", "1/2", "6.1", 2.5, True, float("nan"), ""])
def test_invalid_dimension_cannot_silently_drop_one_row(value):
    assert plate.render({"record": [HEADER, *GARDENS, ["Lake", 6, value]]}, page=object()) is None


@pytest.mark.parametrize("full,symbol", [
    ("centimetres", "cm"), ("yards", "yd"), ("feet", "ft"), ("inches", "in"), ("units", "unit"),
])
def test_axis_order_and_compatible_unit_spellings(full, symbol):
    shared = {"record": [[f"WIDTH [{symbol}]", "Region", f"Length in {full}"], ["3.0", "Field", 6.0]]}
    assert plate.dimensions(shared) == (symbol, [("Field", 6, 3)])


def _descriptions(pdf):
    assert pdf.xref_get_key(pdf.pdf_catalog(), "StructTreeRoot")[0] == "xref"
    return [pdf.xref_get_key(n, "Alt")[1] for n in range(1, pdf.xref_length())
            if pdf.xref_get_key(n, "S")[1] == "/Figure"]


def _assert_grid_geometry(page, expected, step):
    drawings = page.get_drawings()
    frames = [d["rect"] for d in drawings if d.get("width") == 2.25]
    rules = [line for d in drawings if d.get("width") == 1.125 for line in d["items"]]
    assert len(frames) == len(expected)
    expected_rules = []
    for frame, (_, across, down) in zip(frames, expected):
        assert page.rect.contains(frame)
        assert (frame.width, frame.height) == pytest.approx((across * step, down * step))
        for x in range(1, across):
            expected_rules.append((frame.x0 + x * step, frame.y0, frame.x0 + x * step, frame.y1))
        for y in range(1, down):
            expected_rules.append((frame.x0, frame.y0 + y * step, frame.x1, frame.y0 + y * step))
    assert len(rules) == len(expected_rules)
    for (kind, start, end), target in zip(rules, expected_rules):
        assert kind == "l"
        assert (*start, *end) == pytest.approx(target)


def test_student_print_contains_tagged_grids_on_a_shared_scale_and_no_keys():
    shared = {"record": [HEADER, *GARDENS], "caption": "Private directions", "example": "Area 24"}
    before = deepcopy(shared)
    result = plate.render(shared)
    assert shared == before
    with pymupdf.open(stream=result, filetype="pdf") as pdf:
        assert len(pdf) == 1
        assert not pdf.metadata["creationDate"]
        page = pdf[0]
        assert (page.rect.width, page.rect.height) == (612, 792)
        text = page.get_text()
        assert "1 meter (m)" in text
        assert text.count("Length") == text.count("Width") == 4
        assert all(name in text for name, _, _ in GARDENS)
        assert all(word not in text.casefold() for word in ("area", "perimeter", "private", "answer"))
        assert set(c for c in text if c.isdigit()) == {"1"}  # legend and pagination only
        assert _descriptions(pdf) == [f"{name}. Grid with {x} columns and {y} rows." for name, x, y in GARDENS]
        _assert_grid_geometry(page, GARDENS, step=28.5)


def test_archive_reuses_offline_page_across_sheets_and_retries():
    from playwright.sync_api import sync_playwright

    rows = [["East & West", 1, 1], ["W" * 28, 2, 3], ["A", 4, 6], ["B", 5, 5],
            ["C", 20, 20], ["D", 1, 4], ["E", 4, 1], ["F", 7, 12]]
    shared = {"record": [["Plot", "Length (cm)", "Width [cm]"], *rows]}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            page.emulate_media(media="print")
            result = plate.render(shared, page=page)
            assert result == plate.render(shared, page=page)
        finally:
            browser.close()
    with pymupdf.open(stream=result, filetype="pdf") as pdf:
        assert len(pdf) == 2
        assert _descriptions(pdf)[0] == "East & West. Grid with 1 column and 1 row."
        for index, page in enumerate(pdf):
            text = page.get_text()
            assert f"Page {index + 1} of 2" in text
            assert "1 centimeter (cm)" in text
            assert text.count("Length") == text.count("Width") == 4
            _assert_grid_geometry(page, rows[index * 4:(index + 1) * 4], step=7.5)
