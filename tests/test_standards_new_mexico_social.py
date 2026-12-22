"""Regression tests use synthetic cells, without bundling the state's PDF."""
import pytest

from scripts.standards_new_mexico_social import _performance_column


def test_columns_wrap_but_do_not_consume_neighboring_anchors_or_headers():
    assert list(_performance_column([
        ((70, 524), 78, "Ignore this anchor"),
        ((70, 532), 211, "9-12.Econ.54. Compare costs"),
        ((70, 547), 715, "70"),
        ((71, 45), 211, "of loans."),
        ((71, 70), 211, "9-12.Econ.55. Estimate interest."),
    ])) == [
        (("9", "10", "11", "12"), "9-12.Econ.54", "Compare costs of loans."),
        (("9", "10", "11", "12"), "9-12.Econ.55", "Estimate interest."),
    ]


def test_source_separators_and_bullet_on_world_history_page():
    rows = list(_performance_column([
        (1, 212, "K.5. Draw a map."),
        (2, 213, "5.16. Identify cause-and-"),
        (3, 213, "effect links."),
        (4, 213, "8.26 Compare roles."),
        (5, 213, "9-12 Civ.23. Analyze principles."),
        (6, 213, "9-12.NMH.18 Assess the changes."),
        (7, 213, "9-12 US.131. Explain impacts."),
        (8, 195, "● 9-12.WH.17. Assess events."),
    ]))
    assert [r[1] for r in rows] == [
        "K.5", "5.16", "8.26", "9-12 Civ.23", "9-12.NMH.18", "9-12 US.131", "9-12.WH.17",
    ]
    assert rows[1] == (("5",), "5.16", "Identify cause-and-effect links.")
    assert rows[2][2] == "Compare roles."


@pytest.mark.parametrize("lines", [[(5, 78, "Anchor only")], [(1, 213, "Unattached line.")]])
def test_invalid_table_blocked(lines):
    with pytest.raises(ValueError):
        list(_performance_column(lines))
