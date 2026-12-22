"""Synthetic cells only. The pinned publications are checked separately offline."""
from types import SimpleNamespace

import pytest

from scripts import standards_plains as plains


def test_ela_vertical_clauses_follow_their_own_grade_and_band():
    assert list(plains._ela_rows([
        "Chart", "RL.2.8 Not applicable for literature.", "W.K.1\nDraw.",
        "W.9-10.1 Write.", "W.K.1.a Sketch.", "W.9-10.1.a Revise.",
        "W.9-10.1.b Edit.", "W.6.10 Held for review.", "RF.1.2 Begins in third grade.",
    ])) == [
        (("K",), "W.K.1", "Draw. a. Sketch."),
        (("9", "10"), "W.9-10.1", "Write. a. Revise. b. Edit."),
        (("6",), "W.6.10", "Held for review."),
    ]


@pytest.mark.parametrize("cells", [
    ["SL.K.1.a Orphan."],
    ["SL.K.1 Listen.", "SL.K.1.b Respond."],
    ["W.3.1 Write.", "W.3.1 Other."],
    ["RL.10.1 Wrong band."],
    ["RI.11-12.1"],
])
def test_ela_refuses_malformed_or_duplicate_rows(cells):
    with pytest.raises(ValueError, match="Kansas"):
        list(plains._ela_rows(cells))


def _block(text, y=100, x=64):
    return (x, y, 440, y + 11, text)


def test_primary_math_separates_aligned_cells_and_excludes_crosswalk_ids():
    cells = plains._ks_cells([
        _block("K.OA.1"), _block("K.OA.2", 125),
        _block("Move blocks. [K.OA.2]", 124, 118),
        _block("Draw squares. [K.OA.1]", 100, 118),
        _block("For example: 3 + 4", 124, 117),
        _block("2.NBT.1\nTry these:"),
        _block("2.NBT.\nCompare. [2.NBT.1a]"),
        _block("2.NBT.\nOrder. [2.NBT.1b]"),
        _block("2.NBT.1c\nExplain. (2017)"),
        _block("2.MD.10\nMeasure. [2.MD.9]"),
    ])
    assert list(plains._ks_rows(cells, plains._KS_MATH)) == [
        (("K",), "K.OA.1", "Draw squares."),
        (("K",), "K.OA.2", "Move blocks."),
        (("2",), "2.NBT.1", "Try these: a. Compare. b. Order. c. Explain."),
        (("2",), "2.MD.10", "Measure."),
    ]


def test_geometry_keeps_expectation_after_fraction_note():
    assert list(plains._ks_cells([
        _block("2.G.3 Split. Note: fraction notation 1"),
        _block("4 is omitted at this grade level. Then", 110, 290),
        _block("compare. [2.G.3]", 122, 116),
    ])) == [("2.G.3", "Split. Then compare.")]


@pytest.mark.parametrize("blocks", [
    [_block("2.NBT. Incomplete.")],
    [_block("1.NBT.5 Missing continuation.")],
    [_block("K.OA.1"), _block("Wrong row. [K.OA.1]", 124, 118)],
    [_block("K.OA.1"), _block("A. [K.OA.1]", 100, 118), _block("B. [K.OA.1]", 100, 117)],
])
def test_primary_math_requires_an_unambiguous_statement(blocks):
    with pytest.raises(ValueError, match="Kansas"):
        list(plains._ks_cells(blocks))


def test_nd_left_cell_retains_suspended_hyphens_and_excludes_examples():
    def line(x, y, text):
        return {"bbox": (x, y, x + 200, y + 12), "spans": [{"text": text}]}

    content = {"blocks": [{"lines": [
        line(49, 40, "2.AR.OA.1 Solve one- and two-"),
        line(307, 42, "Example: more explanation."),
        line(49, 54, "step tasks."),
        line(49, 75, "New strand."),
    ]}]}
    rules = [{"rect": SimpleNamespace(x0=44, y0=y, width=265, height=1)} for y in (40, 68, 96)]
    page = SimpleNamespace(get_text=lambda *_: content, get_drawings=lambda: rules)
    assert [plains._nd_entry(t) for t in plains._nd_cells(page)] == [
        (("2",), "2.AR.OA.1", "Solve one- and two-step tasks."),
    ]


def test_nd_modeling_bands_and_advanced_markers():
    assert plains._nd_entry("9-10.DPS.8* Analyze.") == (("9", "10"), "9-10.DPS.8", "Analyze.")
    assert plains._nd_entry("11-12.NO.1.Rewrite x².") == (("11", "12"), "11-12.NO.1", "Rewrite x².")
    assert plains._nd_entry("(+) 11-12. AR.F.21* Advanced.") is None
    with pytest.raises(ValueError, match="boundary"):
        plains._nd_entry("9-10.NO.2 Truncated")


@pytest.mark.parametrize("reader", plains.PLAINS_READERS.values())
def test_missing_pages_fail_grade_totals(monkeypatch, reader):
    monkeypatch.setattr(plains, "_pages", lambda *_: [])
    with pytest.raises(ValueError, match="totals"):
        list(reader(b""))


def test_kansas_grade_six_chart_disagreement_is_preserved_and_held():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, comparison, source_disagreement

    source = PUBLICATIONS["ks-ela-vertical-2025"]
    assert len(source.codes["6"]) == 45
    result = comparison("KS", "6", "ELA", source.codes["6"])
    assert result["source_disagreements"] == ["W.6.10"]
    assert result["guidance_url"].endswith("#page=55") and "W.6.10.g" in result["transition"]
    assert "source_disagreements" not in comparison("KS", "7", "ELA", [])
    row = dict(code="W.6.10", tier="state", state_code="KS", subject="ELA")
    assert source_disagreement(row)
    assert source_disagreement(dict(row, code="w.6.10.g"))
    assert not source_disagreement(dict(row, code="W.6.100"))
    assert not source_disagreement(dict(row, code="W.6.10.g", tier="custom"))
    for change in (dict(state_code="OH"), dict(subject="Math"), dict(code="W.6.11"),
                   dict(uploaded_by="teacher"), dict(tier="national")):
        assert not source_disagreement(dict(row, **change))


@pytest.mark.parametrize("code", ["CCSS.ELA-Literacy.W.6.10.g", "CCSS.ELA.W.6.10", "CCSS.W.6.10.G"])
def test_kansas_held_alias_cannot_resolve_on_its_own_or_fall_through(code):
    from unittest.mock import Mock

    from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows
    from src.lms_agents.tools.standards_sources import source_disagreement

    state = dict(code=code, tier="state", state_code="KS", subject="ELA", grade_level="6",
                 standard_id="held", framework_id="ks", description="Disputed text.")
    national = dict(state, tier="national", state_code=None, standard_id="fallback", framework_id="ccss")
    private = dict(state, tier="custom", uploaded_by="teacher", standard_id="own", framework_id="mine")
    assert source_disagreement(state)
    assert not source_disagreement(national) and not source_disagreement(private)
    for rows, expected in (([state], None), ([state, national], None), ([national], "fallback"),
                           ([state, national, private], "own")):
        cursor, disputed = Mock(), set()
        cursor.fetchall.return_value = [dict(row) for row in rows]
        result = resolve_standard_rows(cursor, [code], teacher_id="teacher", state_code="KS",
                                       grade="6", subject="ELA", disputed=disputed)
        assert result.get(code, {}).get("standard_id") == expected
        assert disputed == (set() if expected else {code_key(code)})
