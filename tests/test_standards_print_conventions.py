"""A presentation difference is evidence for planning only when the whole objective is recoverable."""
from dataclasses import replace

import pytest

from src.lms_agents.tools.standards_coverage import publication_choice, state_selection, coverage_for
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS, wording_digest


@pytest.mark.parametrize(("state", "grade", "subject", "code", "label", "text"), [
    ("GA", "3", "Social Studies", "SS3E1", "3",
     "Define and give examples of the four types of productive resources.<ul><li>Natural "
     "(land)</li><li>Human (labor)</li><li>Capital (capital goods)</li><li>Entrepreneurship (risk-taking "
     "and combining natural, human, and capital resources in an attempt to make a profit)</li></ul>"),
    ("TX", "4", "Math", "4.1", "4",
     "The student uses mathematical processes to acquire and demonstrate mathematical understanding"),
    ("WA", "6", "Science", "MS-ESS2-5", "6-8",
     "Collect data to provide evidence for how the motions and complex interactions of air masses result "
     "in changes in weather conditions. [Climate] [ESE]"),
    ("WA", "4", "Science", "4-ESS3-1", "4",
     "Obtain and combine information to describe that energy and fuels are derived from natural resources "
     "and that their uses affect the environment. [ESE]"),
    ("IA", "1", "Science", "1-PS4-2", "1",
     "Make observations to construct an evidencebased account that objects in darkness can be seen only when illuminated."),
    ("OH", "8", "Science", "8.ESS.2", "8",
     "Earth's lithosphere consists of major and minor tectonic plates that move relative to each other."),
    ("KY", "9", "Science", "HS-LS2-8", "9-12",
     "Evaluate evidence for the role of group behavior on individual and species' chances to survive and reproduce."),
    ("KY", "7", "Science", "7-PS1-6", "7",
     "Undertake a design project to construct, test, and modify a device that either releases or absorbs thermal energy.*"),
    ("NJ", "7", "Science", "MS-ESS3-5", "6-8",
     "Ask questions to clarify evidence of the factors that have caused climate change over the past century."),
    ("OR", "4", "Math", "4.OA.A.3", "4",
     "Solve multistep problems in authentic contexts using whole numbers and having whole-number answers "
     "using the four operations, including problems in which remainders must be interpreted."),
    ("TX", "3", "ELA", "3.4", "3",
     "The student reads grade-level text with fluency and comprehension. The student is expected to use "
     "appropriate fluency rate, accuracy, and prosody when reading grade-level text."),
    ("WA", "5", "Science", "5-ESS2-2", "5",
     "Describe and graph the amounts of salt water and fresh water in various reservoirs to provide evidence "
     "about the distribution of water on Earth. [ESE]"),
    ("WV", "K", "Math", "M.K.16", "K",
     'Directly compare two objects with a measurable attribute in common, to see which object has "more of" '
     'or "less of" the attribute and describe the difference.'),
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
    if code == "SS3E1":
        assert choose(other, dict(original, description=text.replace("(labor)", "(goods)"))) is None
        assert choose(other, dict(original, description=text.replace("<li>Natural (land)</li>", ""))) is None
    if code == "MS-ESS2-5":
        assert choose(other, dict(original, description=text.replace(" [Climate]", ""))) is None
        assert choose(other, dict(original, description=text.replace("result in", "results in"))) is None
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


def test_oregon_space_in_printed_number_range_cannot_change_its_value_or_choose_an_alias():
    scope = ("OR", "6", "Math")
    words = ("Determine greatest common factors and least common multiples using a variety of strategies. "
             "Apply the distributive property to express a sum of two whole numbers 1–100 with a common factor as a "
             "multiple of a sum of two whole numbers with no common factor.")
    state = dict(tier="state", state_code="OR", subject="Math", grade_level="6", code="6.NS.B.4",
                 framework_id="one", standard_id="s1", description=words)
    alias = dict(state, code="CCSS.Math.Content.6.NS.B.4", standard_id="s2", description="Prior definition.")
    assert publication_choice(*scope, [alias, state]) == state
    wrong = dict(state, description=words.replace("100", "1000"))
    assert publication_choice(*scope, [dict(alias, description=words), wrong]) is None
    assert publication_choice(*scope, [alias, dict(state, description=words.replace("–", "+"))]) is None


def test_preferred_tennessee_objective_preserves_the_strand_and_requires_its_exact_parent():
    scope = ("TN", "K", "Science")
    title = "Heredity: Inheritance and Variation of Traits"
    strand = dict(tier="state", state_code="TN", grade_level="K", subject="Science",
                  framework_id="f", domain=title, code="K.LS3", description=title, standard_id="p")
    prompt = ("Collect and analyze observational data to show that young living things are like, "
              "but not exactly like, their parents.")
    objective = dict(strand, standard_id="o", parent_id="p", code="K.LS3.1", description=prompt)
    old = dict(strand, standard_id="old", code="K.LS3.1")
    items = [strand, old, objective]
    result, conflicts, matches = state_selection(*scope, items)
    assert not conflicts and matches == ["K-LS3-1"]
    assert {row["standard_id"] for row in result} == {"p", "o"}
    for patch in ({"course_id": "other"}, {"uploaded_by": "t"}, {"framework_id": "elsewhere"},
                  {"description": "Other heading"}, {"grade_level": "1"}):
        assert not state_selection(*scope, [dict(strand, **patch), old, objective])[2]
    assert not state_selection(*scope, items + [dict(objective, standard_id="extra", code="K.LS3.2")])[2]
