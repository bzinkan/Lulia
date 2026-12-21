"""A presentation difference is evidence for planning only when the whole objective is recoverable."""
from dataclasses import replace

import pytest

from src.lms_agents.tools.standards_coverage import publication_choice, state_selection, coverage_for
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS, wording_digest


@pytest.mark.parametrize(("state", "grade", "subject", "code", "label", "text"), [
    ("OK", "11", "ELA", "11.2.R.1", "11",
     "Summarize the main ideas and paraphrase significant parts of increasingly complex texts."),
    ("TN", "1", "Social Studies", "1.12", "1", "Use cardinal directions on a map"),
    ("TN", "9", "Social Studies", "AH.42", "9-12",
     "Identify historical turning points that affected the diffusion and influence of Islam, "
     "with emphasis on the Sunni-Shi'a division and Battle of Tours."),
    ("TX", "2", "Science", "2.1", "2",
     "The student asks questions, identifies problems, and plans and safely conducts classroom, laboratory, and field "
     "investigations to answer questions, explain phenomena, or design solutions using appropriate tools and models. "
     "The student is expected to:"),
])
def test_only_the_unique_complete_print_form_can_guide_planning(state, grade, subject, code, label, text, monkeypatch):
    name = REFERENCE[state, grade, subject]
    original = dict(tier="state", state_code=state, subject=subject, grade_level=label,
                    code=code, framework_id="one", standard_id="s1", description=text)
    other = dict(original, standard_id="s2", description="This is an unrelated earlier edition.")
    choose = lambda *rows: publication_choice(state, grade, subject, rows)
    assert choose(other, original) == choose(original, other) == original
    assert choose(other, original, dict(original, standard_id="s3")) is None
    assert choose(other, dict(original, description=text + "!")) is None
    assert choose(other, dict(original, description="Do not " + text)) is None
    assert choose(other, dict(original, framework_id="another")) is None
    assert choose(other, dict(original, course_id="unrelated")) is None
    assert choose(other, dict(original, uploaded_by="private")) is None
    assert choose(other, dict(original, grade_level="K-12")) is None
    assert choose(other, dict(original, code=code + "x")) is None
    selected, conflicts, matches = state_selection(state, grade, subject, [other, original])
    assert not conflicts and matches and selected[0]["description"] == text
    result = coverage_for(state, grade, subject, selected, source_matches=matches)
    assert result["status"] == "unverified" and result["publication"]["different_wording"]
    publication = PUBLICATIONS[name]
    assert wording_digest(text) != publication.wording[grade][code]
    with monkeypatch.context() as m:
        m.setitem(PUBLICATIONS, name, replace(publication, wording={grade: {code: wording_digest(text + "!")}}))
        assert choose(other, original) is None
    monkeypatch.setitem(SOURCE_HOLDS, name, {code})
    assert choose(other, original) is None
