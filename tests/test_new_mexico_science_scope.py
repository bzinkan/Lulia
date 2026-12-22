"""Bounded NM legacy label checks. Printed IDs and stored rows stay separate."""

from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools import new_mexico_science_scope as nm
from src.lms_agents.tools.curriculum_units import clean_standards, standard_details
from src.lms_agents.tools.standards_coverage import conflicting_codes, coverage_for, state_selection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest
from tests.test_public_outlines import child, row


def _fixture(monkeypatch, grade="1"):
    label = grade if grade in nm._LENGTHS else "9-12"
    fields = dict(grade_level=label, state_code="NM", framework_name="New Mexico Learning Standards")
    roots = {}
    items = []
    for path, length in zip(nm._BRANCHES, nm._LENGTHS[label], strict=True):
        for i, code in enumerate(path, 1):
            if path[:i] not in roots:
                if i == 1:
                    domain = nm._DOMAINS[code]
                    node = row(code, domain, domain=domain, **fields)
                else:
                    node = child(roots[path[:i - 1]], code, "Heading.")
                roots[path[:i]] = node
                items.append(node)
        parent = roots[path]
        if label == "6" and path[1] == "III:":
            parent = child(parent, "[3]", "Subheading.")
            items.append(parent)
        for n in range(1, length + 1):
            items.append(child(parent, f"{n}.", f"Observation {len(items)}."))
    name = REFERENCE["NM", grade, "Science"]
    source = PUBLICATIONS[name]
    core = row("MS-ESS3-3", "National expectation.", **fields)
    index = {core["code"]: wording_digest(core["description"])}
    for code in source.codes[grade]:
        if code.endswith(" NM"):
            local = code.removesuffix(" NM") + ".NM"
            band, title = nm._ADDITIONS[local]
            parent = row("[0]", title, domain=title, **{**fields, "grade_level": band})
            addition = child(parent, local, f"State addition for {local}.")
            items.extend([parent, addition])
            index[code] = wording_digest(addition["description"])
    monkeypatch.setitem(PUBLICATIONS, name, replace(source, codes={grade: frozenset(index)}, wording={grade: index}))
    return [core, *items]


@pytest.mark.parametrize("grade,number", [("1", 4), ("5", 5), ("6", 4), ("7", 7), ("8", 8), ("10", 15)])
def test_only_already_disputed_local_numbers_are_separated(monkeypatch, grade, number):
    rows = _fixture(monkeypatch, grade)
    original = deepcopy(rows)
    prior = clean_standards(rows, "Science")
    disputes = set(conflicting_codes(prior, rows))
    assert disputes == {f"{i}." for i in range(1, number + 1)}
    counts = {}
    selected, blocked, matched = state_selection("NM", grade, "Science", rows, counts=counts)
    assert not blocked and not matched and counts["legacy_labels"] == number
    assert selected == [r for r in prior if r["code"] not in disputes]
    assert rows == original
    review = coverage_for("NM", grade, "Science", selected, receipts={})
    assert review["status"] == "unverified"
    assert any(code.endswith(" NM") for code in review["publication"]["missing"])
    assert any(r["code"].endswith(".NM") for r in selected)
    disputed = [r for r in rows if r["code"] == "1."]
    assert not standard_details(["1."], "NM", grade, "Science", course={"standards": disputed})
    choice = standard_details(["1."], "NM", grade, "Science", course={"standards": disputed[:1]})
    assert choice["1."]["standard_id"] == disputed[0]["standard_id"]


def _separated(rows):
    return nm.repeated_numbers("1", rows, clean_standards(rows, "Science"))


@pytest.mark.parametrize("change", [
    {"grade_level": "2"}, {"framework_name": "Other edition"}, {"state_code": "CO"},
    {"framework_id": "different"}, {"uploaded_by": "teacher"}, {"tier": "custom"},
    {"subject": "ELA"}, {"course_id": "saved"}, {"domain": "Unrelated"},
    {"parent_id": None}, {"code": "CCSS.1."}, {"description": ""},
])
def test_require_every_link_and_exact_scope(monkeypatch, change):
    rows = _fixture(monkeypatch)
    next(r for r in rows if r["code"] == "1.").update(change)
    assert not _separated(rows)


def test_partial_sequences_extras_and_duplicates_stay_disputed(monkeypatch):
    rows = _fixture(monkeypatch)
    first = next(r for r in rows if r["code"] == "1.")
    assert not _separated([r for r in rows if r is not first])
    assert not _separated([*rows, first])
    assert not _separated([*rows, dict(first, standard_id="extra")])
    assert not _separated([*rows, child(first, "a.", "An additional requirement.")])
    assert not _separated(rows[1:])


def test_missing_or_ambiguous_state_additions_do_not_count_as_evidence(monkeypatch):
    rows = _fixture(monkeypatch)
    local = rows[-1]
    assert not _separated(rows[:-1])
    for change in (dict(description="Almost identical."), dict(code="1-SS-1"), dict(grade_level="1")):
        assert not _separated(rows[:-1] + [dict(local, **change)])
    assert not _separated([*rows, dict(local, standard_id="copy")])
    name = REFERENCE["NM", "1", "Science"]
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], companion_sha256=None))
    assert not _separated(rows)
