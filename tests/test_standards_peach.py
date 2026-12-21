"""Offline synthetic CASE hierarchy, course and code checks."""
import pytest

from scripts import standards_peach as ga


def _entry(kind, code, text="Investigate.", level=ga._LEVELS):
    return dict(CFItemType=kind, humanCodingScheme=code, educationLevel=level, fullStatement=text)


def _package(monkeypatch, subject, course, prefix, codes):
    monkeypatch.setitem(ga._COURSES, subject, {course: (prefix, len(codes))})
    kind, title = ga._SECTIONS[subject]
    items = {"folder": _entry(kind, "", title), "course": _entry("Course", course)}
    parents = {"folder": "document", "course": "folder"}
    for code in codes:
        items[code] = _entry("Content Standard", code)
        parents[code] = "course"
    return items, parents


def _read(subject, items, parents):
    return list(ga.georgia_high_school(subject, {"identifier": "document"}, items, parents))


def test_math_excludes_enhanced_sequences_practice_and_nested_geometry_item(monkeypatch):
    items, parents = _package(monkeypatch, "Math", "27.08210", "G", ["G.MM.1"])
    items.update({"other": _entry("Course", "27.09110"), "practice": _entry("Content Standard", "G.MP"),
                  "child": _entry("Content Standard", "G.MM.1.4"), "copy": _entry("Content Standard", "G.MM.1")})
    parents.update(other="folder", practice="course", child="G.MM.1", copy="other")
    assert _read("Math", items, parents) == [(("9", "10", "11", "12"), "G.MM.1", "Investigate.")]
    parents["child"] = "course"
    with pytest.raises(ValueError, match="inventory"):
        _read("Math", items, parents)


@pytest.mark.parametrize("fault", ["root", "parent", "level", "course", "empty", "duplicate", "gap", "wrong_prefix"])
def test_incomplete_or_inconsistent_science_course_is_rejected(monkeypatch, fault):
    items, parents = _package(monkeypatch, "Science", "26.01200", "SB", ["SB1", "SB2"])
    items["prior"] = _entry("Deprecated", "SB1")
    parents["prior"] = "course"
    assert [code for _, code, _ in _read("Science", items, parents)] == ["SB1", "SB2"]
    if fault == "root":
        parents["folder"] = "other"
    elif fault == "parent":
        parents.pop("SB2")
    elif fault in {"course", "level"}:
        items["course" if fault == "course" else "SB2"]["educationLevel"] = ["08"]
    elif fault == "empty":
        items["SB2"]["fullStatement"] = ""
    else:
        items["SB2"]["humanCodingScheme"] = {"duplicate": "SB1", "gap": "SB3", "wrong_prefix": "SC2"}[fault]
    with pytest.raises(ValueError):
        _read("Science", items, parents)


def test_only_named_current_economics_domain_can_supply_missing_levels(monkeypatch):
    codes = [f"SSE{s}{n}" for s, k in [("F", 4), ("PF", 10), ("MI", 3), ("IN", 2), ("MA", 3)]
             for n in range(1, k + 1)]
    items, parents = _package(monkeypatch, "Social Studies", "45.06100", "SSE", codes)
    items["domain"] = _entry("Domain", "", "Fundamentals of Economic Decision-Making")
    parents["domain"] = "course"
    for code in ("SSEF2", "SSEF3", "SSEF4"):
        del items[code]["educationLevel"]
        parents[code] = "domain"
    assert len(_read("Social Studies", items, parents)) == 22
    for key, change in [("domain", {"educationLevel": ["08"]}), ("domain", {"fullStatement": "Other"}),
                        ("SSEF3", {"educationLevel": ["09"]}), ("SSEF1", {"educationLevel": None})]:
        with pytest.raises(ValueError, match="level"):
            _read("Social Studies", {**items, key: {**items[key], **change}}, parents)


def test_sports_preserves_the_case_identifier_without_inventing_a_digit(monkeypatch):
    codes = ["SSSUSSl", *(f"SSSUSS{i}" for i in range(2, 8))]
    items, parents = _package(monkeypatch, "Social Studies", "45.01900", "SSSUSS", codes)
    assert _read("Social Studies", items, parents)[0][1] == "SSSUSSl"
    items["SSSUSSl"]["humanCodingScheme"] = "SSSUSS1"
    with pytest.raises(ValueError, match="inventory"):
        _read("Social Studies", items, parents)
