"""Synthetic cells matching the geometry of the publisher's Common Core tables."""
import pytest

from scripts.standards_ccss import _ela_page


def test_primary_ela_never_invents_unassigned_placeholders_or_copies_headings():
    rows = list(_ela_page(19, [
        (77, 124, "4."), (95, 124, "(Begins in grade 3)"),
        (77, 146, "5."), (95, 146, "Tell a well-"), (95, 155, "known story."),
        (77, 175, "Research to Build and Present Knowledge"),
        (293, 146, "5."), (311, 146, "Revise the story."),
        (509, 146, "5."), (527, 146, "Continue the story."),
    ]))
    assert rows == [
        (("K",), "W.K.5", "Tell a well-known story."),
        (("1",), "W.1.5", "Revise the story."),
        (("2",), "W.2.5", "Continue the story."),
    ]


def test_literacy_bands_keep_lettered_parts_and_misaligned_first_line():
    rows = list(_ela_page(64, [
        (77, 147, "1."), (95, 147, "Write."),
        (292, 149, "1."), (310, 146, "Use"), (310, 158, "evidence."), (324, 175, "a. Cite."),
        (507, 149, "1."), (525, 146, "Explain."),
    ]))
    assert rows == [
        (("6", "7", "8"), "WHST.6-8.1", "Write."),
        (("9", "10"), "WHST.9-10.1", "Use evidence. a. Cite."),
        (("11", "12"), "WHST.11-12.1", "Explain."),
    ]


def test_incomplete_ela_columns_rejected():
    with pytest.raises(ValueError, match="grade columns"):
        list(_ela_page(38, [(77, 99, "1."), (95, 99, "Read.")]))


def test_domain_change_and_page_continuation_preserve_the_printed_code():
    from scripts.standards_ccss import _math_tables

    assert list(_math_tables([
        (377, "5.NF"), (81, "7. Divide."), (100, "a. Show a unit-"), (115, "fraction example."),
        (72, "Glossary reference"), (375, "N-RN"), (81, "1."), (96, "Explain."),
    ])) == [
        (("5",), "5.NF.7", "Divide. a. Show a unit-fraction example."),
        (("9", "10", "11", "12"), "N-RN.1", "Explain."),
    ]
    with pytest.raises(ValueError, match="heading"):
        list(_math_tables([(81, "3. Lost the domain.")]))


def test_notation_is_distinct_from_glossary_numbers_and_print_artifacts():
    from scripts.standards_ccss import _math_text

    def span(text, size=8, font="Gotham-Book"):
        return {"font": font, "size": size, "text": text, "flags": int(size < 7)}

    assert _math_text(15, [span("Count."), span("2", 4.8)]) == "Count."
    assert _math_text(23, [span("Í", 10, "ZapfDingbatsITC")]) == "□"
    assert _math_text(48, [span("1/2", 4.8), span("/"), span("1/4", 4.8)]) == "(1/2)/(1/4)"
    assert _math_text(54, [span("3"), span("–5", 4.8)]) == "3^(–5)"
    assert _math_text(64, [span("x"), span("12", 4.8), span("t", 4.8)]) == "x^(12t)"
    assert _math_text(61, [span("v", 8, "Gotham-BoldItalic"), span(" and v")]) == "𝐯 and v"
