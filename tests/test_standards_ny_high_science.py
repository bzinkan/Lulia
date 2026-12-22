"""New York high school performance expectations use one shared secondary band."""
import pytest

from scripts import standards_north as reader
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_nysed_high_school_spelling_and_scope():
    pub = PUBLICATIONS["ny-science-2016"]
    assert len(pub.codes["9"]) == 79
    assert all(pub.wording[g] == pub.wording["9"] for g in ("10", "11", "12"))
    assert len(pub.codes["8"]) == 62 and pub.codes["8"].isdisjoint(pub.codes["9"])
    unusual = {code for code in pub.codes["9"] if code.startswith("HS.")}
    assert unusual == {"HS. ESS2-2", "HS. ESS2-3", "HS. ESS2-4", "HS.ESS3-6"}
    assert unusual <= SOURCE_REVIEW["ny-science-2016"]


def test_high_school_keeps_printed_prefix_and_verbs_and_excludes_notes(monkeypatch):
    def line(value):
        return 42, "Tahoma-Bold", 9, value

    pages = [
        (54, [line("HS-PS1-10.Use available observations to explain the process.")]),
        (64, [line("HS-LS1-3. Describe the conditions that maintain homeostasis"),
              line("[Clarification Statement: Notes stay separate.]")]),
        (77, [line("HS. ESS2-2. Review examples and explain the differences.")]),
        (81, [line("HS.ESS3-6. Use measurements to compare these four examples.")]),
    ]
    monkeypatch.setattr(reader, "_NY_COUNTS", {"HS": 4})
    monkeypatch.setattr(reader, "_pages", lambda *_: pages)
    results = list(reader._ny_science(b""))
    assert all(grades == ("9", "10", "11", "12") for grades, _, _ in results)
    assert [code for _, code, _ in results] == ["HS-PS1-10", "HS-LS1-3", "HS. ESS2-2", "HS.ESS3-6"]
    assert results[0][2].startswith("Use available")
    assert results[1][2].endswith("maintain homeostasis")
    with pytest.raises(ValueError, match="misplaced"):
        reader._ny_rows([(53, pages[0][1])])
