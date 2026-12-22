"""OSPI ELA transition indexing requires the paired publications and keeps all holds."""
import pytest

from scripts import check_standards_sources as check, standards_editions
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW, comparison, source_disagreement

NAME = "wa-ela-2026"


def test_ospi_transition_and_banded_ela_holds_stay_separate():
    source = PUBLICATIONS[NAME]
    assert "2026–27" in source.transition and "requires it in 2027–28" in source.transition
    held = SOURCE_REVIEW[NAME]
    assert len(held) == 77
    assert held.isdisjoint(SOURCE_REVIEW["wa-math-2026"])
    grades = (*"K123456789", "10", "11", "12")
    assert [len(source.codes[g]) for g in grades] == [21, *([26] * 6), 25, 25, 24, 24, 24, 24]
    assert source.codes["9"] == source.codes["10"]
    assert source.codes["11"] == source.codes["12"]
    assert source.codes["9"].isdisjoint(source.codes["11"])
    counts = [7, 4, 5, 8, 4, 3, 5, 5, 7, 11, 11, 18, 18]
    for grade, count in zip(grades, counts, strict=True):
        report = comparison("WA", grade, "ELA", source.codes[grade])
        assert set(report["source_review"]) == held & source.codes[grade]
        assert len(report["source_review"]) == count
    for code in held:
        row = dict(tier="state", state_code="WA", subject="ELA", code=code)
        assert source_disagreement(row)
        for change in [dict(tier="national"), dict(uploaded_by="mine"), dict(subject="Math"), dict(state_code="OR")]:
            assert not source_disagreement({**row, **change})


def test_ela_staging_needs_pinned_companion(tmp_path, monkeypatch):
    path = tmp_path / f"{NAME}.xlsx"
    monkeypatch.setattr(check, "_read_pinned", lambda *_: b"workbook")
    monkeypatch.setattr(standards_editions, "statements", lambda *_: {})
    with pytest.raises(FileNotFoundError):
        check.checked_statements(NAME, path)
    path.with_suffix(".pdf").write_bytes(b"another PDF")
    with pytest.raises(ValueError, match="PDF changed"):
        check.checked_statements(NAME, path)
