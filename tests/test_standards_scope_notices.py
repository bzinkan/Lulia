"""Only public slots without an independently published code can be list labels."""
import pytest

from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_scope import is_outline_label
from tests.test_public_outlines import child, row
from tests.test_publication_aliases import _publish


@pytest.mark.parametrize("state,grade,band,code,first,second", [
    ("IA", "1", "1", "W.1.10", ". (Begins in grade 3)", "Begins in grade 3"),
    ("LA", "9", "9-10", "RL.9-10.8", "Not applicable to literature", "Not applicable to literature."),
    ("KS", "3", "3", "RF.3.2", "Not applicable for third grade.", "Not applicable to Grade 3."),
    ("MS", "4", "4", "RF.4.1", "Not applicable in Grade 4", "Not applicable in grade 4."),
    ("OH", "1", "1", "L.1.3", "(Begins in grade 2)", "Begins in grade 2"),
])
def test_ela_empty_slots_require_both_notices_and_the_exact_printed_list(
        monkeypatch, state, grade, band, code, first, second):
    scope = state, grade, "ELA"
    fields = dict(grade_level=band, state_code=state, subject="ELA")
    printed = row(f"RL.{band}.1", "Read.", **fields)
    a, b = (row("[1]", name, **fields) for name in ("First", "Second"))
    notice = child(b, code, second)
    group = [printed, a, b, child(a, code, first)]
    _publish(monkeypatch, *scope, {printed["code"]: "Read."})
    counts = {}
    kept, blocked, chosen = state_selection(*scope, [*group, notice], counts=counts)
    assert [r["code"] for r in kept] == [printed["code"]]
    assert counts["legacy_label_keys"] == [code]
    assert not blocked and not chosen and is_outline_label(state, "ELA", code)
    for change in (dict(description=second + " Use evidence."), dict(description="Begins in grade 1"),
                   dict(description="Not applicable to grade 5."), dict(grade_level="K"),
                   dict(parent_id=a["standard_id"]), dict(uploaded_by="teacher"), dict(tier="custom"),
                   dict(framework_id="other")):
        assert state_selection(*scope, [*group, dict(notice, **change)])[1] == [code]
    assert state_selection(*scope, [*group[1:], notice])[1] == [code]
    _publish(monkeypatch, *scope, {printed["code"]: "Read.", code: "A separate requirement."})
    assert state_selection(*scope, [*group, notice])[1] == [code]


@pytest.mark.parametrize("state,grade,band,parent,marker", [
    ("ME", "6", "6-8", "[2]", "F."),
    ("NM", "2", "2", "II:", "2."),
    ("OK", "5", "5", "3:", "1."),
    ("OK", "5", "5", "2.", "B."),
])
def test_numbering_restarts_under_known_legacy_science_headings(monkeypatch, state, grade, band, parent, marker):
    scope = state, grade, "Science"
    fields = dict(grade_level=band, state_code=state)
    printed = row("5-LS1-1", "Observe.", **fields)
    a, b = (row(parent, name, **fields) for name in ("Weather", "Plants"))
    raw = [printed, a, b, child(a, marker, "Record rainfall."), child(b, marker, "Compare leaves.")]
    _publish(monkeypatch, *scope, {printed["code"]: "Observe."})
    selected, blocked, chosen = state_selection(*scope, raw)
    assert [r["code"] for r in selected] == [printed["code"]]
    assert not blocked and not chosen and is_outline_label(state, "Science", marker)
    assert state_selection(*scope, raw[1:])[1] == [marker]
    assert state_selection(*scope, [printed, a, dict(b, code="[7]"), *raw[3:]])[1] == [marker]
