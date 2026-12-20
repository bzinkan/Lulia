"""Code and placement checks for DC and Minnesota. No public agency prose is redistributed."""
from io import BytesIO

from openpyxl import Workbook
import pytest

from scripts.standards_editions import _dc_grade, _minnesota_ela


def test_dc_grade_finds_multiple_codes_even_after_a_preamble():
    blocks = ["Introduction\n3.1 First skill\ncontinued.\n3.2 Second skill.", "Context", "3.3 Third skill."]
    assert list(_dc_grade(blocks, "3", 3)) == [
        (("3",), "3.1", "First skill continued."),
        (("3",), "3.2", "Second skill."),
        (("3",), "3.3", "Third skill."),
    ]


def test_dc_grade_five_keeps_the_agency_gap_and_does_not_shift_the_remaining_codes():
    source = [f"5.{n} Skill number {n}." for n in range(1, 57) if n != 22]
    output = list(_dc_grade(source, "5", 56))
    assert len(output) == 55
    assert output[21][1:] == ("5.23", "Skill number 23.")
    with pytest.raises(ValueError):
        list(_dc_grade(source[:21] + ["5.22 Unpublished."] + source[21:], "5", 56))


@pytest.mark.parametrize("blocks", [
    ["K.1 A.", "K.3 C."], ["K.1 A.", "1.2 Wrong grade."], ["K.1 A.", "K.1 Duplicate."],
    ["K.1 A.", "K.2 "], ["K.1 A."],
])
def test_dc_rejects_ambiguous_or_incomplete_grade(blocks):
    with pytest.raises(ValueError):
        list(_dc_grade(blocks, "K", 2))


def _workbook(*lines):
    book = Workbook()
    sheet = book.active
    sheet.title = "K-12 ELA Benchmarks"
    sheet.append(["Grade", "Strand", "Anchor Standard", "Code", "Benchmark"])
    for grade, code, text in lines:
        sheet.append([grade, "Reading", "R1 Reading anchor", code, text])
    sheet.append(["end of worksheet", None, None, None, "February 2024 (Corrected)"])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def test_minnesota_keeps_original_ela_identifiers_and_joint_upper_grades():
    body = _workbook(("K", "0.1.1.0", "First skill."), (1, "1.1.1.2", "Benchmarks begin in grade 3."),
                     (2, "2.1.1.2", "Benchmarks end in grade 1."), (8, "8.1.1.2", "No benchmark at this grade level."),
                     ("11–12", "11.1.1.1", "Compare.\n a. Explain."))
    assert list(_minnesota_ela(body)) == [(("K",), "0.1.1.0", "First skill."),
                                         (("11", "12"), "11.1.1.1", "Compare.\n a. Explain.")]


@pytest.mark.parametrize("row", [
    ("K", "1.1.1.0", "Wrong grade."), (1, "1.2.1.3", "Wrong strand."), (5, "5.1.2.1", "Wrong anchor."),
    (10, "10.1.1.0", "Benchmarks begin in grade 3."), ("11–12", "11.1.1.1", ""),
    (11, "11.1.1.1", "Unsupported grade."), (5, "5.1.1.0", "Benchmarks begin in grade 4."),
])
def test_minnesota_rejects_inconsistent_grade_or_strand_even_for_placeholders(row):
    with pytest.raises(ValueError):
        list(_minnesota_ela(_workbook(row)))
