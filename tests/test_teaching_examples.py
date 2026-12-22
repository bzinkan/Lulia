from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from src.lms_agents.config.teaching_cases import CASES
from src.lms_agents.tools import pedagogy_director, teaching_examples as library
from src.lms_agents.tools.learning_design import _METHODS

BANDS = {"k2": "K", "g35": "4", "g68": "7", "g912": "11"}
SUBJECTS = dict(math="Math", ela="ELA", science="Science", social="Social Studies", computing="Computer Science",
                languages="Spanish", arts="Visual Arts", music="Music", pe="Physical Education",
                drama="Drama", business="Business", health="Health")
ORDER = {"grade_level": "7", "subject": "Math", "output_template_id": "worksheet", "topic": "Compare unit rates"}


def _fixture_review(packet):
    return library.Review(True, "test-only", date.today(), packet["content_sha256"], "Synthetic test approval.")


@pytest.fixture(autouse=True)
def _isolated_review_registry(monkeypatch):
    # Real decisions stay in source. Synthetic approvals never depend on them.
    monkeypatch.setattr(library, "_HUMAN_REVIEWS", {})
    monkeypatch.setenv("LULIA_TEACHING_EXAMPLES_ENABLED", "1")


def test_all_draft_packets_have_distinct_grounded_assessments():
    assert set(CASES) == {(family, band) for family in _METHODS for band in BANDS}
    for field in ("task", "criteria", "weak_response", "assessment"):
        values = {getattr(case, field) for case in CASES.values()}
        assert all(values) and len(values) == 48
    for family, band in CASES:
        packet = library.review_packet(family, band)
        assert packet["anchor"] == _METHODS[family][-1][list(BANDS).index(band)]
        assert packet["formats"] and packet["topics"] and packet["content_sha256"]
        assert packet["reviewed"] is False


@pytest.mark.parametrize("family,band", list(CASES))
def test_exact_context_and_human_review_are_both_required(family, band, monkeypatch):
    packet = library.review_packet(family, band)
    order = {"subject": SUBJECTS[family], "grade_level": BANDS[band],
             "output_template_id": packet["formats"][0], "topic": packet["topics"][0]}
    assert not library.reviewed_example({**order, "reviewed": True, "reviewer_id": "spoof"})
    monkeypatch.setitem(library._HUMAN_REVIEWS, packet["id"], _fixture_review(packet))
    result = library.reviewed_example(order)
    assert result["id"] == packet["id"] and result["criteria"] == packet["criteria"]
    assert "weak_response" not in result and "reviewer_id" not in result
    for changes in ({"grade_level": ""}, {"grade_level": "13"}, {"topic": "unrelated"},
                    {"output_template_id": "video"}, {"shape_reference": True}, {"browser_material": True}):
        assert not library.reviewed_example({**order, **changes})
    if family == "languages":
        assert not library.reviewed_example({**order, "subject": "French"})


def test_invalid_or_stale_review_cannot_authorize_a_case(monkeypatch):
    packet = library.review_packet("math", "g68")
    review = _fixture_review(packet)
    for invalid in ({"reviewed": True}, replace(review, reviewed=1), replace(review, reviewed=False),
                    replace(review, rationale=" "), replace(review, reviewed_on=date.today() + timedelta(days=1)),
                    replace(review, reviewer_id=""), replace(review, content_sha256="invalid")):
        monkeypatch.setitem(library._HUMAN_REVIEWS, packet["id"], invalid)
        assert not library.reviewed_example(ORDER)
    monkeypatch.setitem(library._HUMAN_REVIEWS, packet["id"], review)
    assert library.reviewed_example(ORDER)
    assert not library.reviewed_example({**ORDER, "grade_level": 5})
    assert not library.reviewed_example({**ORDER, "topic": "community rates"})
    assert not library.reviewed_example({**ORDER, "subject": "Science"})
    monkeypatch.setitem(CASES, ("math", "g68"), replace(CASES["math", "g68"], criteria="Changed after approval"))
    assert not library.reviewed_example(ORDER)


def test_live_brief_never_sends_draft_anchor_or_weak_response(monkeypatch):
    seen = {}
    packet = library.review_packet("math", "g68")

    def reply(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"pedagogy_notes":"test"}')])

    client = SimpleNamespace(messages=SimpleNamespace(create=reply))
    brief = pedagogy_director.generate_brief(ORDER, {}, client=client)
    assert "example" not in brief["_instructional_design"]
    assert packet["anchor"] not in str(seen) and packet["task"] not in str(seen)
    monkeypatch.setitem(library._HUMAN_REVIEWS, packet["id"], _fixture_review(packet))
    reviewed = pedagogy_director.generate_brief(ORDER, {}, client=client)
    assert reviewed["_teaching_example_id"] == packet["id"]
    assert packet["task"] in seen["messages"][0]["content"] and packet["task"] not in str(seen["system"])
    assert packet["weak_response"] not in str(seen)
