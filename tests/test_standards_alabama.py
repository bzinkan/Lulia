"""Guard a numbered parent against a shifted column, grade or page break."""
import pytest

from scripts import standards_alabama as al
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def test_ela_keeps_split_lines_in_order_without_recurring_or_lettered_details(monkeypatch):
    lines = [(666, 31, 12, "Kindergarten"), (265, 72, 12, "1. Listen to"),
             (470, 72, 12, "a speaker"), (283, 86, 12, "with care ."),
             (169, 80, 12, "LISTENING"), (291, 100, 12, "a. Use a strategy."),
             (265, 140, 12, "R1. Recurring."), (265, 200, 12, "2."),
             (283, 200, 12, "Retell the story.")]
    monkeypatch.setattr(al, "_pages", lambda *a, **kw: [(36, lines)])
    monkeypatch.setattr(al, "_ELA", [(36, 36, 2)])
    assert list(al.alabama_ela(b"")) == [
        (("K",), "K.1", "Listen to a speaker with care."),
        (("K",), "K.2", "Retell the story."),
    ]
    lines[0] = (666, 31, 12, "Grade 1")
    with pytest.raises(ValueError, match="grade"):
        list(al.alabama_ela(b""))


def test_social_continuation_must_match_the_parent_on_the_previous_page(monkeypatch):
    lines = [(550, 35, 11, "Kindergarten")]
    for i in range(1, 14):
        lines += [(41, i * 35 + 60, 12, str(i)),
                  (73, i * 35 + 60, 12, "A sentence." if i < 13 else "Trace the Huang He River")]
    more = [(550, 35, 11, "Kindergarten"), (73, 76, 12, "through the Han Dynasty."),
            (45, 101, 12, "13a Another detail.")]
    monkeypatch.setattr(al, "_pages", lambda *a, **kw: [(70, lines), (71, more)])
    monkeypatch.setattr(al, "_SOCIAL", [(70, 71, 13)])
    assert list(al.alabama_social(b""))[-1][2] == "Trace the Huang He River through the Han Dynasty."
    more.pop(1)
    with pytest.raises(ValueError, match="page break"):
        list(al.alabama_social(b""))


@pytest.mark.parametrize("label, statement, error", [
    ("2", "Read.", "numbering"), ("1", "Read", "wording"), ("1", "A. Example: read.", "wording"),
])
def test_fail_closed_on_unexpected_number_or_text(monkeypatch, label, statement, error):
    lines = [(600, 29, 12, "Kindergarten"), (41, 72, 12, label), (73, 72, 12, statement)]
    monkeypatch.setattr(al, "_pages", lambda *a, **kw: [(22, lines)])
    monkeypatch.setattr(al, "_SOCIAL", [(22, 22, 1)])
    with pytest.raises(ValueError, match=error):
        list(al.alabama_social(b""))


def test_alabama_numbered_references_remain_separate_by_subject_and_grade():
    for subject, n in [("ELA", 464), ("Social Studies", 197)]:
        source = PUBLICATIONS[REFERENCE["AL", "K", subject]]
        assert sum(map(len, source.wording.values())) == n
        assert all(set(values) == {f"{g}.{i + 1}" for i in range(len(values))}
                   for g, values in source.wording.items())
        assert "integer" in source.transition and source.guidance
    assert ("AL", "12", "Social Studies") not in REFERENCE
