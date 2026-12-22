"""Synthetic Indiana publications. No agency or teacher text."""
import pytest

from scripts.standards_indiana import INDIANA_READERS, _grade_rows


def _pdf(first_page, text):
    import pymupdf

    with pymupdf.open() as pdf:
        for _ in range(first_page - 1):
            pdf.new_page().insert_text((60, 60), "PS.1\nExcluded front matter.")
        pdf.new_page().insert_text((60, 60), text, fontsize=9)
        return pdf.tobytes()


def _kindergarten():
    lines = ["2026 Indiana Academic Standards: Kindergarten Social Studies", "Kindergarten Social Studies"]
    for n, (title, prefix, size) in enumerate([
        ("History", "H", 4), ("Civics and Government", "C", 2), ("Geography", "G", 5), ("Economics", "E", 3)
    ], start=1):
        lines.extend([f"Domain {n}: {title}", "Learning Outcome: Introduction."])
        for i in range(1, size + 1):
            lines.extend([f"K.{prefix}.{i}", f"Draw a picture for step {i}. (E)"])
    return "\n".join(lines + ["5"])


def test_social_studies_reads_grade_table_and_omits_domain_introductions():
    rows = list(INDIANA_READERS["IN", "Social Studies"](_pdf(5, _kindergarten())))
    assert len(rows) == 14
    assert rows[0] == (("K",), "K.H.1", "Draw a picture for step 1. (E)")
    assert rows[-1] == (("K",), "K.E.3", "Draw a picture for step 3. (E)")


def test_math_uses_own_grade_domains_and_excludes_shared_processes():
    lines = ["2023 Indiana Academic Standards: Grade 8 Mathematics"]
    for domain, prefix, count in [
        ("Number Sense", "NS", 4), ("Algebra and Functions", "AF", 8),
        ("Geometry and Measurement", "GM", 3), ("Data Analysis, Statistics, and Probability", "DSP", 5),
    ]:
        lines.append(domain)
        for i in range(1, count + 1):
            lines.extend([f"8.{prefix}.{i}", "Show your reasoning."])
    rows = list(INDIANA_READERS["IN", "Math"](_pdf(6, "\n".join(lines + ["6"]))))
    assert len(rows) == 20
    assert rows[0] == (("8",), "8.NS.1", "Show your reasoning.")
    assert rows[-1] == (("8",), "8.DSP.5", "Show your reasoning.")


def test_math_continuation_keeps_symbols_and_printed_annotation():
    header = "2023 Indiana Academic Standards: Grade 3 Mathematics"
    pages = [
        (6, header + "\nNumber Sense\n3.NS.1\nCompare 3 × 2 and\n6"),
        (7, header + "\n8 ÷ 2. [Use ≥ or ≤.] (E)\nMeasurement\nLearning Outcome: Intro.\n3.M.1\nMeasure.\n7"),
    ]
    assert list(_grade_rows(pages, "2023", "Mathematics", {"3": {"NS": 1, "M": 1}})) == [
        (("3",), "3.NS.1", "Compare 3 × 2 and 8 ÷ 2. [Use ≥ or ≤.] (E)"),
        (("3",), "3.M.1", "Measure."),
    ]


@pytest.mark.parametrize("old,new", [
    ("2026", "2023"),
    ("Kindergarten Social Studies", "Grade 6 Middle School Civics"),
    ("Domain 3: Geography", "Geometry"),
    ("Domain 2: Civics and Government", "Domain 2: Unrecognized"),
    ("K.H.2", "K.H.1"),
    ("K.G.3", "1.G.3"),
    ("K.C.1", "K.CIV.1"),
    ("K.E.1", "K.E.7"),
    ("K.H.1", "K.H.1 Unexpected text."),
    ("Draw a picture for step 1. (E)", ""),
    ("Draw a picture for step 1. (E)", "Missing words at"),
    ("\n5", "\n6"),
])
def test_missing_or_inconsistent_rows_fail_closed(old, new):
    text = _kindergarten().replace(old, new, 1)
    with pytest.raises(ValueError, match="Indiana"):
        list(INDIANA_READERS["IN", "Social Studies"](_pdf(5, text)))


def test_mixed_grade_headers_are_rejected_even_when_all_codes_match():
    pages = [
        (6, "2023 Indiana Academic Standards: Grade 3 Mathematics\nGeometry\n3.G.1\nCompare.\n6"),
        (7, "2023 Indiana Academic Standards: Grade 4 Mathematics\n7"),
    ]
    with pytest.raises(ValueError, match="Mixed Indiana grades"):
        list(_grade_rows(pages, "2023", "Mathematics", {"3": {"G": 1}}))
