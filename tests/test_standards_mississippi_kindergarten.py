"""Mississippi's two kindergarten reading tables reuse three printed labels."""
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from scripts import standards_gulf as gulf
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW, wording_digest


_NAME = "ms-ela-2025"
_FILE = b"synthetic kindergarten tables"
_REPEATS = ("RL.K.7", "RL.K.8", "RL.K.9")


def _codes(strand, first, last):
    return [f"{strand}.K.{i}" for i in range(first, last + 1)]


@pytest.fixture
def tables(monkeypatch):
    pages = []
    expected = []
    labels = {
        29: _codes("RL", 1, 10),
        30: _codes("RI", 1, 6) + list(_REPEATS) + ["RI.K.10"],
        31: _codes("RF", 1, 3), 32: ["RF.K.4"], 33: _codes("W", 1, 10),
        34: _codes("SL", 1, 6), 35: _codes("L", 1, 5), 36: ["L.K.6"],
    }
    alternate = {
        (29, "RL.K.8"): "Not applicable to literature",
        (33, "W.K.4"): "Begins in Grade 3", (33, "W.K.9"): "Begins in Grade 4",
        (33, "W.K.10"): "Begins in Grade 3", (35, "L.K.3"): "Begins in Grade 2",
    }
    for p, title in gulf._MS_K_TITLES.items():
        lines = [(72, 75, 12, title)]
        if p != 28:
            lines.insert(0, (458, 36, 12, "K I N D E R G A R T E N"))
        if p == 36:
            lines.append((157, 110, 12, "the word."))
        for index, code in enumerate(labels.get(p, ())):
            y = 155 + index * 40
            text = alternate.get((p, code), f"Statement for {code} in table {p}.")
            if code == "L.K.5":
                text = "Explain"
            lines.extend([(72, y, 12, code), (139, y, 12, text)])
            expected.append((p, code, text + " the word." if code == "L.K.5" else text))
        pages.append((p, lines))

    monkeypatch.setitem(PUBLICATIONS, _NAME, replace(PUBLICATIONS[_NAME], sha256=sha256(_FILE).hexdigest()))
    monkeypatch.setattr(gulf, "_pages", lambda body, first, last: iter(pages))
    pairs = {c: tuple(wording_digest(t) for _, code, t in expected if code == c) for c in _REPEATS}
    monkeypatch.setattr(gulf, "_MS_K_READINGS", pairs)
    digest = sha256(json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setattr(gulf, "_MS_K_DIGEST", digest)
    return pages, expected


def test_literal_rows_include_both_tables_and_only_one_comparison_slot(tables):
    _, expected = tables
    evidence = gulf.ms_kindergarten_evidence(_FILE)
    assert evidence == expected
    assert (35, "L.K.5", "Explain the word.") in evidence
    indexed = list(gulf._ms_kindergarten(_FILE))
    assert len(indexed) == 39 and all(grades == ("K",) for grades, _, _ in indexed)
    by_code = {c: t for _, c, t in indexed}
    assert len(by_code) == len(indexed)
    assert by_code["RL.K.7"].endswith("29.") and by_code["RL.K.9"].endswith("29.")
    assert by_code["RL.K.8"].endswith("30.")
    assert not set(by_code).intersection({"RI.K.7", "RI.K.8", "RI.K.9", "W.K.4", "W.K.9", "W.K.10", "L.K.3"})


@pytest.mark.parametrize("page", [29, 30])
@pytest.mark.parametrize("code", _REPEATS)
def test_each_printed_reading_has_its_own_page_and_digest(tables, page, code):
    pages, _ = tables
    lines = dict(pages)[page]
    index = next(i for i, line in enumerate(lines) if line[-1] == code)
    lines[index + 1] = (139, lines[index][1], 12, "Different wording.")
    with pytest.raises(ValueError, match=f"both Mississippi readings for {code}"):
        list(gulf._ms_kindergarten(_FILE))


@pytest.mark.parametrize("code", _REPEATS)
def test_every_hold_required_before_indexing(tables, code, monkeypatch):
    monkeypatch.setitem(SOURCE_REVIEW, _NAME, frozenset(_REPEATS) - {code})
    with pytest.raises(ValueError, match="holds"):
        list(gulf._ms_kindergarten(_FILE))


@pytest.mark.parametrize("fault", ["file", "page", "title", "grade", "renumbered", "column", "continuation"])
def test_edition_and_page_layout_are_bound(tables, fault):
    pages, _ = tables
    body = _FILE
    info = dict(pages)[30]
    if fault == "file":
        body += b"new version"
    elif fault == "page":
        pages[1], pages[2] = pages[2], pages[1]
    elif fault == "title":
        info[1] = (72, 75, 12, "Reading Literature (RL)")
    elif fault == "grade":
        info[0] = (458, 36, 12, "G R A D E 1")
    elif fault == "renumbered":
        index = next(i for i, line in enumerate(info) if line[-1] == "RL.K.7")
        info[index] = (72, info[index][1], 12, "RI.K.7")
    elif fault == "column":
        info[2] = (120, 155, 12, "RI.K.1")
    else:
        dict(pages)[36][2] = (157, 110, 12, "a different word.")
    with pytest.raises(ValueError):
        list(gulf._ms_kindergarten(body))
