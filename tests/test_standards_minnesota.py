"""The Minnesota benchmark column carries the actual numbered expectations."""
import pytest

from scripts.standards_minnesota import _benchmarks
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def _cells():
    return [(379, 1, "Code"), (432, 1, "Benchmark"),
            (93, 30, "9"), (126, 30, "4. History"), (217, 30, "18. Heading."),
            (379, 30, "9.4.18.9"), (432, 30, "Compare self-"), (432, 41, "reports."),
            (93, 70, "9"), (126, 70, "4. History"), (217, 70, "18. Heading."),
            (379, 70, "9.4.18.10 Era 3—"), (432, 89, "Explain the change.")]


def test_benchmark_rows_keep_era_and_exclude_anchor():
    assert list(_benchmarks(_cells())) == [
        ("9.4.18.9", "Compare self-reports."), ("9.4.18.10", "Era 3—Explain the change.")]


@pytest.mark.parametrize("bad", [
    (93, 30, "8"), (126, 30, "3. Geography"), (217, 70, "19. Different heading."),
    (379, 30, "9.4.18."), (379, 70, "9.4.18.10"), (432, 89, "Incomplete"),
    (432, 70, "Two first lines."), (432, 25, "Unattached.")])
def test_disagreement_between_columns_or_missing_text_stops_import(bad):
    lines = [cell for cell in _cells() if cell[:2] != bad[:2]]
    with pytest.raises(ValueError):
        list(_benchmarks(lines + [bad]))


def test_high_school_benchmarks_are_published_for_the_band_only():
    source = PUBLICATIONS["mn-social-2021"]
    assert [len(source.codes[grade]) for grade in "K12345678"] == [19, 20, 20, 20, 22, 26, 34, 35, 35]
    assert len(source.codes["9"]) == 167
    assert "9.1.1.1" in source.codes["9"]
    for grade in ("9", "10", "11", "12"):
        assert REFERENCE["MN", grade, "Social Studies"] == "mn-social-2021"
        assert source.wording[grade] == source.wording["9"]
