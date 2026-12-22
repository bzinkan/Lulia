"""The shared KS and ND bands are independent of optional instructional examples."""
import pytest

from scripts.standards_ks_social import _benchmarks, kansas_social
from scripts.standards_nd_secondary import _secondary, north_dakota_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_kansas_benchmarks_exclude_examples_and_keep_wrapped_text():
    statements = [f"STANDARD {i} Heading\nBenchmark:\n" + "\n".join(
        f"{i}.{n} The student will analyze\nexamples." for n in range(1, 5))
        for i in range(1, 6)]
    text = "\n".join(statements) + "\nHistory, Government, and Social Studies\nBest Practices\nExtra text"
    rows = _benchmarks(text)
    assert len(rows) == 20
    assert rows[-1] == ((*"K12345678", "9", "10", "11", "12"), "5.4", "The student will analyze examples.")
    for bad in ("3.3", "5.1", "STANDARD 5", "Benchmark:"):
        with pytest.raises(ValueError, match="Kansas"):
            _benchmarks(text.replace(bad, "changed", 1))


def test_north_dakota_reads_only_standards_and_reconciles_the_same_code_in_every_era(monkeypatch):
    monkeypatch.setattr("scripts.standards_nd_secondary._COUNTS", {"US": (1, 2)})
    page = [(35, "US.6_12.1"), (94, "Analyze"), (94, "documents. ♦"),
            (245, "Benchmark example"), (592, "Suggested topic")]
    assert _secondary([page, page]) == [
        (("6", "7", "8", "9", "10", "11", "12"), "US.6_12.1", "Analyze documents.")]
    with pytest.raises(ValueError, match="totals"):
        _secondary([page])
    with pytest.raises(ValueError, match="conflicting"):
        _secondary([page, [*page[:1], (94, "Explain documents.")]])
    with pytest.raises(ValueError, match="orphaned"):
        _secondary([page[1:]])


def test_both_publications_are_pinned_and_use_the_printed_grade_ranges():
    with pytest.raises(ValueError, match="publication"):
        kansas_social(b"new revision")
    with pytest.raises(ValueError, match="publication"):
        list(north_dakota_social(b"new revision"))
    bands = ("K", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12")
    ks = PUBLICATIONS["ks-social-2026"].codes
    nd = PUBLICATIONS["nd-social"].codes
    assert all(ks[g] == ks["K"] and len(ks[g]) == 20 for g in bands)
    assert [len(nd[g]) for g in bands] == [19] * 3 + [33] * 3 + [37] * 7
    assert all(nd[g] == nd["6"] for g in bands[6:])
    assert {code.split(".")[0] for code in nd["6"]} == {"US", "WH", "ND", "C", "E", "G", "PSY", "SOC"}
