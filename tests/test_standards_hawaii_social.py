"""Synthetic HIDOE social studies PDF lines and package rejection cases."""
import pytest

from scripts import standards_hawaii_social as hi


def test_keep_wrapped_requirements_and_exclude_neighboring_examples():
    assert list(hi._page([
        (205, 101, "Inquiry Standard SS.K-2.1.1"),
        (205, 113, "Pose a question."),
        (178, 131, "Interdependence Content Standard SS.2.3.12.2"),
        (272, 142, "Describe a"),
        (478, 142, "Sample concepts"),
        (72, 142, "Anchor"),
        (272, 155, "trade relationship."),
        (260, 174, "Content Standard SS 1.3.17.1"),
        (260, 192, "Compare experiences."),
    ])) == [
        ("SS.K-2.1.1", "Inquiry", "Pose a question."),
        ("SS.2.3.12.2", "Content", "Describe a trade relationship."),
        ("SS 1.3.17.1", "Content", "Compare experiences."),
    ]


def test_both_seventh_grade_courses_and_high_school_band(monkeypatch):
    monkeypatch.setattr(hi, "_DIFFERENCES", {"SS.6-8.5.1"})
    rows = list(hi._combine([
        ("7HHK", [("SS.6-8.5.1", "Inquiry", "Ask."), ("SS.7HHK.1.17.1", "Content", "Compare.")]),
        ("7PI", [("SS.6-8.5.1", "Inquiry", "Ask why."), ("SS.7PI.1.13.1", "Content", "Explain.")]),
        ("MHH", [("SS.MHH.1.19.1", "Content", "Investigate.")]),
    ]))
    assert [code for grades, code, _ in rows if grades == ("7",)] == [
        "SS.6-8.5.1", "SS.7HHK.1.17.1", "SS.7PI.1.13.1",
    ]
    assert [grades[0] for grades, code, _ in rows if code.startswith("SS.MHH")] == ["9", "10", "11", "12"]
    with pytest.raises(ValueError, match="differences"):
        list(hi._combine([("7PI", [("SS.6-8.5.1", "Inquiry", "Ask.")])]))


def test_missing_payloads_and_empty_cells_are_blocked():
    with pytest.raises(ValueError, match="archive"):
        hi.hawaii_social(b"broken")
    with pytest.raises(ValueError, match="changed"):
        hi._check("changed.pdf", b"changed", "0" * 64)
    with pytest.raises(ValueError, match="Missing"):
        list(hi._page([(260, 100, "Content Standard SS.1.2.5.3")]))
