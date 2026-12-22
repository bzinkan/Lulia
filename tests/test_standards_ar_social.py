"""Arkansas source boundaries, including repeated tables and original misprints."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_ar_social import _read_table, arkansas_bundle, arkansas_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def _page(grade, *lines):
    return "\n".join((grade, "Social Studies", *lines, "Social Studies - Revised 2022", "Department", "Page"))


def test_page_continuations_keep_examples_and_exclude_teacher_notes():
    pages = [(8, _page("Grade 8", "H.4.8.3", "Explain the historical examples:", "●", "first event")),
             (9, _page("Grade 8", "●", "second event", "Teacher Note: Example.", "●", "teacher tip")),
             (10, _page("Grade 8", "another tip", "H.4.8.4", "Describe the historical context."))]
    assert list(_read_table("ar-8.pdf", pages)) == [
        ("8", "H.4.8.3", "Explain the historical examples: ● first event ● second event"),
        ("8", "H.4.8.4", "Describe the historical context."),
    ]


def test_duplicate_cell_must_match_and_identifiers_are_never_rewritten():
    page = _page("Grades K-4", "H.1.K.6", "Describe different opinions.")
    assert list(_read_table("ar-k4.pdf", [(26, page), (27, page)])) == [
        ("K", "H.1.K.6", "Describe different opinions.")]
    with pytest.raises(ValueError, match="conflicting"):
        list(_read_table("ar-k4.pdf", [(26, page), (27, page.replace("Describe", "Compare"))]))
    seventh = _page("Grade 7", "G.1.5.7", "Discuss two examples.", "H32.7.7", "Explain the effects.")
    assert [(g, c) for g, c, _ in _read_table("ar-7.pdf", [(16, seventh)])] == [
        ("7", "G.1.5.7"), ("7", "H32.7.7")]
    with pytest.raises(ValueError, match="grade"):
        list(_read_table("ar-7.pdf", [(16, seventh.replace("Grade 7", "Grade 8"))]))


def test_all_five_files_are_required_and_pinned(tmp_path):
    data = BytesIO()
    with ZipFile(data, "w") as output:
        output.writestr("ar-8.pdf", b"changed")
    with pytest.raises(ValueError, match="five publications"):
        list(arkansas_social(data.getvalue()))
    (tmp_path / "ar-k4.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed publication"):
        arkansas_bundle(tmp_path)


def test_index_retains_shared_history_and_printed_geography_labels():
    grades = PUBLICATIONS["ar-social-2022"].codes
    assert [len(grades[g]) for g in "K12345678"] == [36, 37, 38, 39, 40, 25, 45, 78, 56]
    shared = grades["7"] & grades["8"]
    assert len(shared) == 34 and all(".ARH." in key for key in shared)
    assert "G.1.5.7" in grades["7"] and "G.1.5.7" not in grades["5"]
    assert "E.1.3.7E.G.," in grades["3"] and "H32.7.7" in grades["7"]
