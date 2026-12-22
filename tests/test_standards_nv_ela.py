"""Nevada primary tables and companion discrepancy checks."""
import pytest

from scripts import check_standards_sources, standards_editions
from scripts.standards_nv_ela import _individual, _table
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW, comparison, source_disagreement


NAME = "nv-ela-v1-3"


def test_published_grade_headings_keep_subparts_and_exclude_deferred_cells():
    lines = [(740, "[W]"), (120, "Kindergarteners:"), (350, "Grade 1 students:"), (590, "Grade 2 students:"),
             (36, "4. (Begins in grade 3)"), (280, "4. (Begins in grade 3)"), (524, "4. (Begins in grade 3)"),
             (36, "5. Write."), (54, "a. Check spelling."), (280, "5. Revise."), (524, "5. Edit."),
             (36, "Research to Build and Present Knowledge")]
    assert list(_table(36, lines)) == [
        (("K",), "W.K.5", "Write. a. Check spelling."),
        (("1",), "W.1.5", "Revise."),
        (("2",), "W.2.5", "Edit."),
    ]
    with pytest.raises(ValueError, match="columns"):
        list(_table(36, lines[1:]))
    with pytest.raises(ValueError, match="duplicate"):
        list(_table(36, [*lines, (36, "5. Repeat.")]))


def test_individual_file_never_merges_repeated_identifiers():
    first = "Reformatted April 2025\nPage 1\nREADING LITERATURE\n● RL.9–10.7. Read the text.\nReturn to Top"
    second = "Reformatted April 2025\nPage 2\nREADING INFORMATIONAL TEXT\n● RL.9-10.7. Compare."
    assert _individual([first, second]) == {"RL.9-10.7": ["Read the text.", "Compare."]}


def test_source_holds_propagate_once_per_band_and_remain_local():
    source = PUBLICATIONS[NAME]
    holds = SOURCE_REVIEW[NAME]
    assert len(holds) == 121
    assert len(set().union(*source.codes.values())) == 455
    assert sum(map(len, source.codes.values())) == 537
    assert {"RL.4.7", "RI.4.7", "W.2.2", "W.9-10.1"} <= holds
    counts = (7, 6, 9, 11, 11, 13, 12, 14, 14, 14, 14, 10, 10)
    for grade, count in zip((*"K123456789", "10", "11", "12"), counts, strict=True):
        report = comparison("NV", grade, "ELA", source.codes[grade])
        assert len(report["source_review"]) == count
        assert set(report["source_review"]) == source.codes[grade] & holds
    row = dict(code="W.2.2", subject="ELA", state_code="NV", tier="state")
    assert source_disagreement(row)
    assert not source_disagreement({**row, "uploaded_by": "custom"})
    assert not source_disagreement({**row, "subject": "Math"})


def test_replay_requires_matching_april_companion(tmp_path, monkeypatch):
    path = tmp_path / f"{NAME}.pdf"
    monkeypatch.setattr(check_standards_sources, "_read_pinned", lambda *_: b"primary")
    monkeypatch.setattr(standards_editions, "statements", lambda *_: {})
    with pytest.raises(FileNotFoundError):
        check_standards_sources.checked_statements(NAME, path)
    path.with_name(f"{NAME}-individual.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="individual PDF changed"):
        check_standards_sources.checked_statements(NAME, path)
