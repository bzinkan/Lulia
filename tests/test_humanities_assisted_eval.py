import pytest

from scripts.evaluate_writing_rubrics import compare
from src.lms_agents.tools.humanities_rubrics import build_rubric


def sample():
    scores = {row["id"]: 2 for row in build_rubric("essay_planner")["criteria"]}
    return {"rubric":"essay_planner", "teacher":scores, "second_teacher":{**scores, "claim":1},
            "blinded_independent":True, "suggested":{**scores, "claim":3}, "abstained":["reasoning"],
            "high_confidence":["claim","evidence"], "support_review":{"claim":"unsupported", "evidence":"supported"}}


def test_independent_baseline_and_reviewed_high_confidence_awards():
    row = sample()
    del row["suggested"]["reasoning"]
    report = compare([row])
    teacher = report["overall"]["teacher_vs_teacher"]
    model = report["overall"]["suggestion_vs_teacher"]
    assert teacher["exact_agreement"] == 0.8 and teacher["coverage"] == 1.0
    assert model["exact_agreement"] == 0.75 and model["coverage"] == 0.8
    assert model["overawards"] == 1 and teacher["underawards"] == 1
    assert report["high_confidence_awards"] == {"supported":1, "unsupported":1, "unresolved":0}
    assert report["criteria"]["essay_planner/english/claim"]["high_confidence_awards"]["unsupported"] == 1


@pytest.mark.parametrize("change", [
    {"blinded_independent":False}, {"second_teacher":{}}, {"support_review":{}},
    {"high_confidence":["reasoning"]}, {"student_name":"Student"}, {"suggested":{}},
])
def test_unblinded_incomplete_and_unreviewed_rows_fail(change):
    with pytest.raises(ValueError):
        compare([{**sample(), **change}])
