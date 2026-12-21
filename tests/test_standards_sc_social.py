"""Fictional table fragments. Reproduction of the pinned editions stays offline."""
from dataclasses import replace
import hashlib

import pytest

from scripts import standards_sc_social as sc


def test_grade_table_keeps_continuation_but_not_teacher_notes():
    pages = [
        (12, [(223, 70, 16, "Kindergarten Standards"),
              (210, 119.9, 12, "Compare two"),
              (141, 120.1, 12, "K.H.1"), (73, 121, 12, "Strand"),
              (72, 742, 11, "Page 9")]),
        (13, [(309, 73, 12, "Standards"), (210, 86, 12, "events."),
              (210, 104, 12, "This indicator encourages inquiry."),
              (210, 119, 12, "Example prompts.")]),
    ]
    assert sc._grade_table("K", pages, 141, 210, 1) == {"K.H.1": "Compare two events."}


def test_inline_key_and_next_standard_are_distinct():
    pages = [(27, [(220, 70, 16, "Grade 3 Standards"),
                   (174, 122, 12, "3.1.1.AG Use a grid."),
                   (174, 162, 12, "Standard 2: Understand geography."),
                   (231, 178, 12, "Related vocabulary.")])]
    assert sc._grade_table("3", pages, 174, 231, 1) == {"3.1.1.AG": "Use a grid."}


@pytest.mark.parametrize("title,key,x,text,count", [
    ("Grade 2 Standards", "1.H.1", 141, "Identify.", 1),
    ("Grade 1 Standards", "2.H.1", 141, "Identify.", 1),
    ("Grade 1 Standards", "1.H.1", 152, "Identify.", 1),
    ("Grade 1 Standards", "1.H.1", 141, "Unfinished", 1),
    ("Grade 1 Standards", "1.H.1", 141, "Identify.", 2),
])
def test_table_damage_stops_ingestion(title, key, x, text, count):
    with pytest.raises(ValueError):
        sc._grade_table("1", [(16, [(225, 70, 16, title), (x, 130, 12, key),
                                    (202, 130, 12, text)])], 141, 202, count)


def test_corrections_cannot_leak_standard_or_explanation_into_the_indicator():
    content = [(1, [(90, 120, 11, "● 2.CG.3 (p. 20)"), (126, 141, 11, "○ A note."),
                    (162, 165, 11, "■ 2.CG.3 Analyze events in"),
                    (180, 192, 11, "a city. This indicator gives context."),
                    (90, 228, 11, "● Standard 5.3 (p. 44)"),
                    (162, 260, 11, "■ An unrelated statement.")])]
    assert sc._corrected_indicators(content, {"2.CG.3"}) == {"2.CG.3": "Analyze events in a city."}
    with pytest.raises(ValueError):
        sc._corrected_indicators(content, {"2.CG.3", "5.2.CC"})
    with pytest.raises(ValueError):
        sc._corrected_indicators(content * 2, {"2.CG.3"})


def test_paired_source_is_required_and_bound_to_this_edition(tmp_path, monkeypatch):
    from scripts.check_standards_sources import checked_statements
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    name = "sc-social-2019"
    pub = PUBLICATIONS[name]
    assert tuple(pub.codes) == tuple("K12345678")
    assert sum(map(len, pub.codes.values())) == 216
    assert pub.companion_sha256 and pub.guidance.startswith("https://www.ed.sc.gov/")
    assert "3.5.4.AG" in pub.codes["3"] and "8.4.CX" in pub.codes["8"]
    main = tmp_path / f"{name}.pdf"
    main.write_bytes(b"controlled")
    monkeypatch.setitem(PUBLICATIONS, name, replace(pub, sha256=hashlib.sha256(b"controlled").hexdigest()))
    with pytest.raises(FileNotFoundError):
        checked_statements(name, main)
    (tmp_path / f"{name}-corrections.pdf").write_bytes(b"other edition")
    with pytest.raises(ValueError, match="corrections"):
        checked_statements(name, main)
