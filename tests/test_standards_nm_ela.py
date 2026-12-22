"""No state-specific text is inferred from the Common Core base."""
from hashlib import sha256

import pytest

from scripts.standards_nm_ela import _addition, _additional_standards, new_mexico_ela
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def test_new_mexico_uses_both_published_documents_and_explicit_grade_scopes():
    nm = PUBLICATIONS["nm-ela-2010"]
    base = PUBLICATIONS["vt-ccss-ela-2010"]
    assert nm.companion_sha256 == base.sha256
    assert nm.sha256 != nm.companion_sha256
    all_extra = set()
    for g in [*map(str, range(1, 13)), "K"]:
        assert REFERENCE["NM", g, "ELA"] == "nm-ela-2010"
        assert nm.wording[g].items() >= base.wording[g].items()
        additions = nm.codes[g] - base.codes[g]
        assert all(code.startswith("6.29.13.") for code in additions)
        assert ("6.29.13.8 H. (4)" in additions) == (g in {"3", "4", "5"})
        assert ("6.29.13.8 I." in additions) == (g in {"K", "1", "2"})
        assert ("6.29.13.9 C." in additions) == (g == "8")
        assert ("6.29.13.10 B." in additions) == (g in {"9", "10", "11", "12"})
        assert "assessment excludes" in comparison("NM", g, "ELA", [])["transition"]
        all_extra.update(additions)
    assert len(all_extra) == 28


def test_grouped_parts_preserve_the_printed_labels_and_reject_unclear_scope():
    path = "6.29.13.8 H. (4)"
    text = "Listening. Grade 3, 4, and 5 students will: (a) listen; (b) respond."
    assert _addition(path, text) == (("3", "4", "5"), path, text)
    with pytest.raises(ValueError, match="grade and wording"):
        _addition(path, text + " Grade 1 students will respond.")
    with pytest.raises(ValueError, match="grade and wording"):
        _addition(path, text[:-1])
    with pytest.raises(ValueError, match="title"):
        list(_additional_standards("6.29.13.8\nMissing sections"))


def test_wrong_or_missing_publisher_rejected_before_parsing(monkeypatch):
    from dataclasses import replace

    name = "nm-ela-2010"
    body = b"state rule"
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], sha256=sha256(body).hexdigest()))
    for publisher in (None, b"unrelated edition"):
        with pytest.raises(ValueError, match="both New Mexico"):
            list(new_mexico_ela(body, publisher))
