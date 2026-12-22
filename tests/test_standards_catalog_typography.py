"""A few import layouts repeat the same words under two printed strand titles."""
import pytest

from src.lms_agents.tools.standards_coverage import coverage_for, same_public_prose, state_selection


@pytest.mark.parametrize(("state", "grade", "subject", "code", "strand", "alternative", "a", "b"), [
    ("IA", "7", "Science", "MS-ESS1-4",
     "Earth's Place in the Universe", "Earth and Space Sciences",
     "Construct a scientific explanation based on evidence from rock strata for how the geologic time "
     "scale is used to organize Earth's 4.6-billion-year-old history.",
     "Construct a scientific explanation based on evidence from rock strata for how the geologic time "
     "scale is used to organize Earth’s 4.6-billion-year-old history."),
    ("ID", "5", "Science", "ESS3-5-1",
     "Earth and Space Sciences", "Earth and Space Sciences",
     "Support Obtain and combine information about ways individual communities use science ideas to "
     "protect the Earth's resources and environment.",
     "Support, obtain and combine information about ways individual communities use science ideas to "
     "protect the Earth's resources and environment."),
    ("ID", "K", "Social Studies", "K.SS.4.2.3",
     "Civics and Government", "Social Studies",
     "Describe holidays and tell why they are commemorated in the United States, such as Thanksgiving, "
     "Martin Luther King, Jr. Day, Independence Day, and Presidents' Day.",
     "Describe holidays, and tell why they are commemorated in the United States, such as Thanksgiving, "
     "Martin Luther King, Jr. Day, Independence Day, and Presidents' Day."),
    ("KY", "6", "Social Studies", "6.H.CH.1",
     "Grade 6 (Development of Civilizations)", "Grade 6: Development of Civilizations",
     "Describe how River Valley Civilizations transitioned to empires between 3500 BCE-600 CE.",
     "Describe how River Valley Civilizations transitioned to empires between 3500 BCE – 600 CE."),
    ("MD", "2", "Math", "2.OA.B",
     "Operations & Algebraic Thinking", "Operations And Algebraic Thinking",
     "Add and subtract within 20",
     "Add and subtract within 20."),
    ("WY", "3", "Math", "3.NF.F",
     "Number and Operations – Fractions", "Number And Operations - Fractions",
     "Develop understanding of fractions as numbers. (Limited to denominators 2, 3, 4, 6, and 8) *use "
     "horizontal fractions",
     "Develop understanding of fractions as numbers. (Limited to denominators 2, 3, 4, 6, and 8) *use "
     "horizontal fractions."),
])
def test_only_the_observed_two_public_copies_agree(monkeypatch, state, grade, subject, code, strand, alternative, a, b):
    first = dict(state_code=state, grade_level=grade, subject=subject, code=code, tier="state",
                 domain=strand, description=a, framework_id="frame", standard_id="one")
    second = dict(first, standard_id="two", description=b, domain=alternative)
    if state == "IA":
        second["code"] += "\u00a0"

    for pair in ([first, second], [second, first]):
        assert same_public_prose(pair)
        kept, conflicts, choices = state_selection(state, grade, subject, pair)
        assert not conflicts and not choices and len(kept) == 1
        assert kept[0]["description"] in (a, b)
        if code == "ESS3-5-1":
            from unittest.mock import Mock
            from src.lms_agents.tools.standards_match import resolve_standard_rows
            cur = Mock()
            cur.fetchall.return_value = pair
            found = resolve_standard_rows(cur, [code], teacher_id="teacher", state_code=state,
                                          grade=grade, subject=subject)
            assert kept[0]["description"] == found[code]["description"] == b
        assert coverage_for(state, grade, subject, kept)["status"] == "unverified"
    for change in ({"grade_level": "K-12"}, {"subject": "ELA"}, {"state_code": "MN"}, {"course_id": "class"},
                   {"tier": "custom"}, {"uploaded_by": "other"}, {"framework_id": "other"}, {"domain": "Other"},
                   {"description": b + "!"}, {"code": code + "A"}, {"standard_id": "one"}):
        assert not same_public_prose([first, dict(second, **change)])
    assert not same_public_prose([first, second, dict(first, standard_id="three")])
    assert not same_public_prose([dict(first, description="No " + a), dict(second, description="No " + b)])

    # A later source hold overrides an otherwise familiar pair.
    monkeypatch.setattr("src.lms_agents.tools.standards_sources.source_disagreement",
                        lambda row: row["standard_id"] == "two")
    assert not same_public_prose([first, second])
