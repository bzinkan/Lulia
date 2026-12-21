"""Minnesota's 2007 math table, using synthetic prose and reviewed equation glyphs."""
from collections import Counter

import pytest

from scripts import standards_minnesota_math as mn


def test_published_grade_strand_and_standard_counts():
    codes = mn._expected()
    assert len(set(codes)) == len(codes) == sum(mn._PAGE_COUNTS) == 306
    assert len(mn._PAGE_COUNTS) == 43
    assert Counter(c[0] for c in codes) == dict(zip("K123456789", (13, 20, 20, 26, 27, 27, 33, 34, 35, 71)))
    assert codes[:2] == ["K.1.1.1", "K.1.1.2"]
    assert codes[-1] == "9.4.3.9" and not any(c.startswith("9.1.") for c in codes)


def test_identifier_and_benchmark_can_share_a_span_but_not_the_example():
    spans = [
        (234, 87, 11, "No. Benchmark"),
        (235, 143, 11, "K.3.2.2 Observe."),
        (270, 154, 9, "For example: Ignore me."),
        (76, 168, 11, "K"),
        (236, 187, 11, "1.1.1.1"),
        (270, 173, 11, "Compare multi-"),
        (270, 186, 11, "digit sums."),
        (77, 209, 11, "1"),
    ]
    assert list(mn._page(spans, ["K.3.2.2", "1.1.1.1"])) == [
        (("K",), "K.3.2.2", "Observe."), (("1",), "1.1.1.1", "Compare multi-digit sums.")]


@pytest.mark.parametrize("labels", [("9,", "10,", "11"), ("9,", "10,", "11,", "12"), ("9",), ("11", "9,", "10,")])
def test_high_school_band_requires_exact_printed_grades(labels):
    spans = [(236, 143, 11, "9.2.1.1 Graph."), *((76, 200, 11, x) for x in labels)]
    if labels == ("9,", "10,", "11"):
        assert list(mn._page(spans, ["9.2.1.1"])) == [(("9", "10", "11"), "9.2.1.1", "Graph.")]
    else:
        with pytest.raises(ValueError, match="grade column"):
            list(mn._page(spans, ["9.2.1.1"]))


@pytest.mark.parametrize("replacement", [
    [], [(236, 120, 11, "1.1.1.2")], [(236, 120, 11, "1.1.1.1"), (236, 124, 11, "1.1.1.1")],
    [(236, 120, 11, "1.1.1.?")], [(240, 120, 11, "1.1.1.1")],
])
def test_broken_or_unexpected_identifier_stops_table(replacement):
    with pytest.raises(ValueError):
        list(mn._page([*replacement, (270, 142, 11, "Compare."), (77, 158, 11, "1")], ["1.1.1.1"]))


@pytest.mark.parametrize("size,text", [(11, "Partial text"), (9, "Small."), (11, "Invalid \ufffd.")])
def test_reject_corrupt_statements(size, text):
    with pytest.raises(ValueError):
        list(mn._page([(236, 120, 11, "1.1.1.1"), (270, 141, size, text), (77, 184, 11, "1")], ["1.1.1.1"]))


def test_fraction_order_exponents_radicals_and_missing_number_boxes():
    assert mn._statement("7.1.1.1", ["Compare 22 7 to pi."]) == "Compare 22/7 to pi."
    assert mn._statement("8.2.1.5", ["Use ( ) x f x ab = , then graph."]) == "Use f(x) = ab^x, then graph."
    marks = mn._statement("1.2.2.3", ["Fill 2 + 4 = \ufffd 3 + \ufffd = 7 5 = \ufffd – 3."])
    assert marks.splitlines() == ["Fill 2 + 4 = □", "3 + □ = 7", "5 = □ – 3."]
    graphs = mn._statement("9.2.2.6", ["Draw ( ) f x x = , ( ) f x x = , ( ) 1 x f x = , f (x) = x 3 ,",
                                        "then ( ) 2 4 x x f = − + ."])
    assert graphs == "Draw f(x) = √x, f(x) = |x|, f(x) = 1/x, f(x) = x³, then f(x) = √(x − 2) + 4."


@pytest.mark.parametrize("code", mn._MATH)
def test_unexpected_equation_changes_stop_comparison(code):
    with pytest.raises(ValueError, match="formula"):
        mn._statement(code, ["Altered equation."])
