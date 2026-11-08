"""Deterministic fixes behind the QA approval loop (2026-11-07).

Six A/B runs never reached approval: the 3/4/3 difficulty default was demanded
of 8-question worksheets, the answer key's stated total disagreed with its items,
and the visual schema could not express a two-fraction comparison or a fraction
number line. These guard the deterministic parts of those fixes.
"""
from src.lms_agents.crews.assignment_crew import (
    _normalize_difficulty, _recompute_total_points, qa_verdict_passes,
)
from src.lms_agents.tools.visual_renderer import render_visual


def test_normalize_scales_default_split_to_question_count():
    assert _normalize_difficulty({"easy": 3, "medium": 4, "hard": 3}, 8) == {"easy": 3, "medium": 3, "hard": 2}
    five = _normalize_difficulty({"easy": 3, "medium": 4, "hard": 3}, 5)
    assert sum(five.values()) == 5 and min(five.values()) >= 1


def test_normalize_keeps_a_split_that_already_matches():
    assert _normalize_difficulty({"easy": 3, "medium": 4, "hard": 3}, 10) == {"easy": 3, "medium": 4, "hard": 3}
    assert _normalize_difficulty({"easy": 6, "medium": 3, "hard": 1}, 10) == {"easy": 6, "medium": 3, "hard": 1}


def test_normalize_empty_or_junk_uses_default_proportions():
    out = _normalize_difficulty({}, 6)
    assert sum(out.values()) == 6 and set(out) == {"easy", "medium", "hard"}
    out = _normalize_difficulty({"easy": "lots", "hard": None}, 4)
    assert sum(out.values()) == 4
    assert _normalize_difficulty(None, 0) == {"easy": 3, "medium": 4, "hard": 3}


def test_recompute_total_points_from_items():
    r = {"answer_key": [{"points": 2}, {"points": "3"}, {"points": 4}, "junk"], "total_points": 24}
    _recompute_total_points(r)
    assert r["total_points"] == 9
    assert r["answer_key"][1]["points"] == 3
    empty = {"answer_key": [], "total_points": 0}
    assert _recompute_total_points(empty)["total_points"] == 0


def test_fraction_bar_comparison_renders_equal_length_bars():
    svg = render_visual({"type": "fraction_bar", "bars": [
        {"numerator": 1, "denominator": 2, "label": "1/2"},
        {"numerator": 1, "denominator": 4, "label": "1/4"},
    ]})
    assert svg.count("<rect") == 6 and "1/2" in svg and "1/4" in svg
    single = render_visual({"type": "fraction_bar", "numerator": 3, "denominator": 8})
    assert single.count("<rect") == 8


def test_fraction_circles_side_by_side():
    svg = render_visual({"type": "fraction_circle", "circles": [
        {"numerator": 1, "denominator": 4}, {"numerator": 2, "denominator": 8},
    ]})
    assert svg.count("<path") == 12


def test_fraction_number_line_labels_ticks_as_fractions():
    svg = render_visual({"type": "number_line", "min": 0, "max": 1, "denominator": 6,
                         "highlights": ["1/2", "5/6", "7/6"]})
    assert "1/6" in svg and "5/6" in svg and ">1<" in svg
    assert svg.count("<circle") == 2  # 7/6 is off the line and skipped


def test_whole_number_line_unchanged():
    svg = render_visual({"type": "number_line", "min": 0, "max": 10, "interval": 1, "highlights": [3]})
    assert ">10<" in svg and svg.count("<circle") == 1 and "1/" not in svg


def test_fraction_number_line_mixed_number_labels():
    svg = render_visual({"type": "number_line", "min": 2, "max": 4, "denominator": 4, "highlights": ["2 1/4"]})
    assert "2 1/4" in svg and ">3<" in svg and svg.count("<circle") == 1


def test_bar_model_accepts_decimal_sizes():
    svg = render_visual({"type": "bar_model", "parts": [{"label": "2 3/5", "size": 2.6}, {"label": "1 4/5", "size": 1.8}], "total": "4 2/5"})
    assert svg.count("<rect") == 2 and "4 2/5" in svg


def test_fraction_bar_draws_whole_bars_for_mixed_numbers():
    svg = render_visual({"type": "fraction_bar", "bars": [{"numerator": 19, "denominator": 8, "label": "2 3/8"}]})
    assert svg.count("<rect") == 24  # three bars of eighths
    assert svg.count('fill="var(--t-primary, #F97316)"') == 19


def test_hundredths_grid_shades_two_groups():
    svg = render_visual({"type": "hundredths_grid", "shaded": 30, "shaded_more": 4})
    assert svg.count('fill="var(--t-primary, #F97316)"') == 30
    assert svg.count('fill="var(--t-primary-lighter, #FDBA74)"') == 4
    assert svg.count("<rect") == 101


def test_qa_verdict_blocks_on_hard_checks_only():
    advisory = {"score": 82, "approved": False, "checks": {
        "visual_consistency": {"pass": False, "notes": "bars give the comparison away"},
        "pedagogy_compliance": {"pass": False, "notes": "several stems run long"},
    }}
    assert qa_verdict_passes(advisory)
    assert not qa_verdict_passes({**advisory, "score": 79})
    assert not qa_verdict_passes({"score": 90, "checks": {"factual_accuracy": {"pass": False}}})
    assert not qa_verdict_passes({"score": 90, "checks": {"implied_visual_missing": {"pass": False}}})
    banned = {"score": 90, "checks": {"pedagogy_compliance": {"pass": False, "notes": "HARD FAIL: banned term 'percent'"}}}
    assert not qa_verdict_passes(banned)
    clean = {"score": 80, "checks": {"pedagogy_compliance": {"pass": False, "notes": "No banned terms found. Stems run long."}}}
    assert qa_verdict_passes(clean)  # a passing-sounding mention of banned terms must not block
    auto = {"score": 85, "checks": {"standards_alignment": {"pass": False}}}
    assert qa_verdict_passes(auto, strict_standards=False)
    assert not qa_verdict_passes(auto, strict_standards=True)
    assert not qa_verdict_passes({"score": "n/a"}) and not qa_verdict_passes(None)


def test_fraction_circles_can_differ_in_size():
    svg = render_visual({"type": "fraction_circle", "circles": [
        {"numerator": 1, "denominator": 2, "size": 1.3, "label": "large"},
        {"numerator": 1, "denominator": 2, "size": "small", "label": "small"},
    ]})
    assert "A65,65" in svg and "A32,32" in svg      # 50 * 1.3 and 50 * 0.65
    assert svg.count("<path") == 4 and "large" in svg and "small" in svg
    plain = render_visual({"type": "fraction_circle", "numerator": 1, "denominator": 4})
    assert "A50,50" in plain and plain.count("<path") == 4


def test_hundredths_grid_fills_by_columns_on_request():
    import re
    svg = render_visual({"type": "hundredths_grid", "shaded": 30, "fill": "columns"})
    dark = re.findall(r'<rect x="(\d+)" y="\d+" width="22" height="22" fill="var\(--t-primary, #F97316\)"', svg)
    assert len(dark) == 30 and set(dark) == {"6", "28", "50"}   # three full columns
    rows = render_visual({"type": "hundredths_grid", "shaded": 30})
    dark_rows = re.findall(r'<rect x="\d+" y="(\d+)" width="22" height="22" fill="var\(--t-primary, #F97316\)"', rows)
    assert len(dark_rows) == 30 and set(dark_rows) == {"6", "28", "50"}  # three full rows
