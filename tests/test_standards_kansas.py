"""Synthetic Kansas tables only. Verify the actual PDF with check_standards_sources."""
from hashlib import sha256

import pytest

from scripts import standards_kansas as kansas, standards_plains as plains


def _span(text, x, y, font="OpenSans-Light", size=9):
    return {"text": text, "origin": (x, y), "font": font, "size": size}


def _code(text, y):
    return _span(text, 74, y, "OpenSans", 10)


def _data(*spans):
    return {"blocks": [{"lines": [{"spans": list(spans)}]}]}


def _math(text, x, y):
    return _span(text, x, y, "CambriaMath", 6)


def test_reading_order_follows_the_printed_column_and_groups_all_lettered_parts():
    data = _data(
        _code("6.RP.3c", 170), _span("Compare. [6.RP.3d]", 114, 170),
        _span("Plot. [6.RP.3a] [6.RP.3b]", 125, 120),
        _code("6.RP.3b", 140), _span("Read", 130, 140), _math("3", 200, 135),
        _math("100", 198, 145), _span(". [6.RP.3c]", 214, 140),
        _code("6.RP.3", 94), _span("Choose", 123, 94), _span("a model.", 98, 106),
        _code("6.RP.3a", 120),
        _span("Next section", 57, 210, size=12), _span("Section note", 119, 240),
    )
    assert list(plains._ks_rows(kansas._cells(6, data), plains._KS_MATH)) == [
        (("6",), "6.RP.3", "Choose a model. a. Plot. b. Read 3/100. c. Compare.")
    ]


def test_separate_example_after_the_reference_stays_outside_the_statement():
    data = _data(
        _code("4.OA.3", 100), _span("Design a graph. [4.OA.3]", 116, 100),
        _span("For example", 120, 150, "OpenSans-Semibold"),
        _span("Unrelated.", 115, 166), _span("x", 140, 180, "Webdings"),
    )
    assert list(kansas._cells(4, data)) == [("4.OA.3", "Design a graph.")]


def test_merged_clause_and_wrapped_text_survive_the_table_boundaries():
    data = _data(
        _code("5.NF.5a Compare", 85), _span("quantities (", 121, 102),
        _math("1", 200, 97), _math("2", 201, 107), _math("∙", 212, 102),
        _span(" 4). [5.NF.5a]", 216, 102),
        _code("5.G.1", 140), _span("Plot the x-", 120, 140), _span("coordinate. [5.G.1]", 121, 153),
    )
    assert list(kansas._cells(5, data)) == [
        ("5.NF.5a", "Compare quantities (1/2 ∙ 4)."),
        ("5.G.1", "Plot the x-coordinate."),
    ]


def test_nested_fraction_is_one_run_even_across_adjacent_baselines():
    data = _data(
        _code("7.RP.1", 172), _span("Walk", 120, 172), _math("1", 405, 167),
        _math("2", 405, 177), _span(" mile per", 414, 172), _math("1", 465, 167),
        _math("4", 465, 177), _span(" hour.", 475, 172),
        _span("Evaluate", 124, 200), _math("1", 299, 184), _math("2", 299, 195),
        _math("1", 299, 202), _math("4", 299, 213), _span("as a", 311, 200),
        _span("rate. [7.RP.1]", 124, 223),
    )
    assert list(kansas._cells(7, data)) == [
        ("7.RP.1", "Walk 1/2 mile per 1/4 hour. Evaluate (1/2)/(1/4) as a rate.")
    ]


def test_eighth_grade_code_punctuation_and_wrapped_coordinates():
    data = _data(
        _code("8.G.2.", 100), _span("Measure. [4.MD.6]", 110, 100),
        _code("8.EE.5", 130), _span("Use ", 106, 130),
        _math("m=", 456, 130), _math("fraction", 111, 146),
        _span(" for ", 150, 146), _math("point1", 220, 146),
        _span(" and ", 275, 146), _math("point2", 380, 146),
        _span(". [8.EE.6]", 410, 146),
    )
    assert list(kansas._cells(8, data)) == [
        ("8.G.2", "Measure."),
        ("8.EE.5", "Use m = (y₂−y₁)/(x₂−x₁) for (x₁, y₁) and (x₂, y₂)."),
    ]


@pytest.mark.parametrize("spans", [
    [_code("3.OA.2", 100)],
    [_code("4.OA.1", 100), _span("Different grade.", 125, 100)],
    [_code("3.MD.2", 100), _span("Missing units.", 125, 100)],
    [_code("3.OA.3", 100), _span("Unexpected", 125, 100), _math("1", 200, 100)],
    [_code("3.OA.2", 100), _span("Unknown", 125, 100), _span("x", 204, 100, "Symbol")],
    [_code("3.OA.8", 100), _span("No example boundary.", 125, 100)],
    [_code("3.OA.7 Extra", 100), _span("Unexpected join.", 120, 100)],
])
def test_unexpected_tables_fail_without_best_effort_substitution(spans):
    with pytest.raises(ValueError, match="Kansas"):
        list(kansas._cells(3, _data(*spans)))


def test_formula_transcriptions_cannot_be_applied_to_another_file():
    with pytest.raises(ValueError, match="reviewed 2025 PDF"):
        kansas.math_cells(b"another edition", lambda *_: [])


@pytest.mark.parametrize("code", ["3.OA.2", "3.OA.3"])
def test_mismatch_with_overview_fails_even_if_counts_are_right(monkeypatch, code):
    class Page:
        def get_text(self, mode):
            if mode == "words":
                return [(0, 0, 100, 100, "3.OA.2", 0, 0, 0)]
            return _data(_code(code, 100), _span("Read the chart.", 120, 100),
                         _code(code + "a", 124), _span("Count.", 120, 124))

    monkeypatch.setattr(kansas, "_SHA256", sha256(b"tables").hexdigest())
    monkeypatch.setattr(kansas, "_OVERVIEWS", {26: (3, 1, 1)})
    pages = [(26, Page()), (27, Page())]
    if code == "3.OA.2":
        assert kansas.math_cells(b"tables", lambda *_: pages) == [(code, "Read the chart."), (code + "a", "Count.")]
    else:
        with pytest.raises(ValueError, match="overview"):
            kansas.math_cells(b"tables", lambda *_: pages)
