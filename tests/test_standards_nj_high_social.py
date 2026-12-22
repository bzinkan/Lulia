"""Both NJ layouts must agree before a high school list may be staged for review."""
from dataclasses import replace

import pytest

from scripts import standards_nj_high_social as nj
from src.lms_agents.tools.standards_coverage import classroom_coverage, publication_choice
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, SOURCE_DISAGREEMENTS, SOURCE_HOLDS, source_disagreement, wording_digest,
)

NAME = "nj-social-2020"


def test_nj_page_continuation_and_inline_bullet():
    pages = [
        [(80, "Core idea"), (296, "\u2022 6.3.12.HistoryCA.12: Describe a local issue")],
        [(448, "Performance Expectations"), (315, "and offer solutions."),
         (297, "\u2022"), (315, "6.3.12.CivicsPD.1: Make a plan.")],
    ]
    rows = list(nj._section(pages, "6.3.", 96))
    assert rows == [
        ("6.3.12.HistoryCA.12", "Describe a local issue and offer solutions.", 96),
        ("6.3.12.CivicsPD.1", "Make a plan.", 97),
    ]
    with pytest.raises(ValueError, match="Wrong"):
        list(nj._section(pages, "6.2.", 96))
    with pytest.raises(ValueError, match="Unrecognized"):
        list(nj._section([[(315, "6.3.12.HistoryCA Missing code.")]], "6.3.", 96))


def test_both_layouts_required_even_for_the_second_printing():
    code = "6.1.12.EconEM.5.a"
    primary = [(code, "First.", 58), (code, "Second.", 59)]
    companion = [(code, "First.", 72), (code, "Second.", 73)]
    assert list(nj._compare(primary, companion))[-1] == (code, "Second.", 59, 73)
    with pytest.raises(ValueError, match="disagree"):
        list(nj._compare(primary, [companion[0], (code, "Another.", 73)]))
    with pytest.raises(ValueError):
        list(nj._compare(primary, companion[:1]))


def test_nj_companion_integrity(monkeypatch):
    from hashlib import sha256

    pub = PUBLICATIONS[NAME]
    assert pub.companion_sha256 and pub.guidance.endswith("_by_GradeBand.pdf")
    monkeypatch.setitem(PUBLICATIONS, NAME, replace(pub, sha256=sha256(b"primary").hexdigest()))
    for companion in (None, b"changed"):
        with pytest.raises(ValueError, match="both"):
            nj.high_school_evidence(b"primary", companion)


def test_nj_never_loses_second_reading_or_hold(monkeypatch):
    code = "6.1.12.EconEM.5.a"
    expected = {code: ((58, 72, wording_digest("First.")), (59, 73, wording_digest("Second.")))}
    monkeypatch.setattr(nj, "_DISPUTES", expected)
    rows = [(code, "First.", 58, 72), (code, "Second.", 59, 73)]
    assert nj._index(rows) == {code: "First."}
    for invalid in (rows[:1], rows + [rows[1]], [rows[0], (code, "Other.", 59, 73)]):
        with pytest.raises(ValueError, match="duplicate wording"):
            nj._index(invalid)
    monkeypatch.setitem(SOURCE_DISAGREEMENTS, NAME, set())
    with pytest.raises(ValueError, match="source holds"):
        nj._index(rows)


@pytest.mark.parametrize("grade", ["9", "10", "11", "12"])
def test_nj_both_collisions_block_every_high_school_list(grade):
    pub = PUBLICATIONS[NAME]
    scope = "NJ", grade, "Social Studies"
    disputed = {"6.1.12.ECONEM.5.A", "6.2.12.ECONGE.1.A"}
    assert set(nj._DISPUTES) == {"6.1.12.EconEM.5.a", "6.2.12.EconGE.1.a"}
    assert disputed == SOURCE_DISAGREEMENTS[NAME] == SOURCE_HOLDS[NAME]
    assert len(pub.codes[grade]) == 264
    assert disputed | {"6.1.12.ECONNE.13.B", "6.1.12.ECONNE.13.C"} <= pub.codes[grade]
    assert disputed.isdisjoint(pub.codes["8"])
    for code in nj._DISPUTES:
        row = dict(standard_id="one", framework_id="edition", grade_level="9-12", code=code, tier="state",
                   description="Compare two accounts.", state_code="NJ", subject="Social Studies")
        assert source_disagreement(row)
        assert not source_disagreement({**row, "uploaded_by": "teacher"})
        assert not source_disagreement({**row, "state_code": "OH"})
        assert not source_disagreement({**row, "subject": "ELA"})
        assert publication_choice(*scope, [row, {**row, "standard_id": "two"}]) is None
        review = classroom_coverage(*scope, [row])
        assert review["status"] == "unverified" and review["code_checks"] == {code: "sources"}
        assert set(review["publication"]["source_disagreements"]) == disputed


def _trees(monkeypatch):
    code = "6.1.12.EconNE.13.b"
    primary, other = "Compare economic policies.", "Describe social legislation."
    pub = PUBLICATIONS[NAME]
    wording = {**pub.wording, "9": {code.upper(): wording_digest(primary),
                                    "6.1.12.ECONNE.13.C": wording_digest(other)}}
    monkeypatch.setitem(PUBLICATIONS, NAME, replace(pub, wording=wording))
    domain = "U.S. History: America in the World"
    era = "Era 13 - Postwar United States: Civil Rights and Social Change (1945 to early 1970s)"
    rows = []
    for n in ("1", "2"):
        for key, parent, label, text in [
            ("root", None, "6.1", domain), ("era", "root", "[1]", era),
            ("primary", "era", code, primary), ("other", "era", code, other),
        ]:
            rows.append(dict(standard_id=key + n, parent_id=parent + n if parent else None,
                             state_code="NJ", grade_level="9-12", subject="Social Studies",
                             framework_id="legacy", tier="state", domain=domain, code=label, description=text))
    return rows


def test_nj_only_existing_exact_leaf_is_recovered(monkeypatch):
    from src.lms_agents.tools.standards_coverage import state_selection

    scope = "NJ", "9", "Social Studies"
    rows = _trees(monkeypatch)
    for order in (rows, list(reversed(rows))):
        selected, conflicts, matches = state_selection(*scope, order)
        assert matches == ["6.1.12.ECONNE.13.B"] and not conflicts
        assert [r["standard_id"] for r in selected if r["code"].endswith(".b")] == ["primary1"]
        assert not any(r["code"].endswith(".c") for r in selected)
        assert classroom_coverage(*scope, selected, source_matches=matches)["status"] == "unverified"


@pytest.mark.parametrize("index,change", [
    (0, {"code": "6.2"}), (1, {"description": "Another era"}),
    (3, {"parent_id": "era2"}), (4, {"framework_id": "different"}),
    (5, {"uploaded_by": "teacher"}), (6, {"grade_level": "10-12"}),
    (7, {"description": "Other wording."}), (7, {"course_id": "other"}),
    (7, {"standard_id": "primary1"}), (7, {"state_code": "NY"}),
])
def test_nj_no_recovery_after_scope_or_tree_drift(monkeypatch, index, change):
    from src.lms_agents.tools.standards_leaf_copies import repeated_leaf_choices

    rows = _trees(monkeypatch)
    rows[index].update(change)
    group = [rows[i] for i in (2, 3, 6, 7)]
    assert not repeated_leaf_choices("NJ", "9", "Social Studies", rows, {"6.1.12.ECONNE.13.B": group})
