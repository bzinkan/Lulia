from copy import deepcopy
import json

import pytest

from scripts import visual_feedback as vf


def ballot():
    return {"schema": "lulia-print-feedback-v1", "rubric": vf.RUBRIC, "comparisons": [
        {"resource": "Corners", "preference": "A", "reason": "private rationale", "complete": True,
         "choices": [dict(id="v2", scores=[20, 20, 15, 15, 10, 10, 10], critical="no", pages=2, viewed=[1, 0]),
                     dict(id="v1", scores=[15, 15, 12, 13, 10, 10, 10], critical="no", pages=1, viewed=[0])]}]}


KEY = {"v1": dict(task="Corners", version="original", pages=1),
       "v2": dict(task="Corners", version="revised", pages=2)}


def test_visual_returns_reverse_labels_and_exclude_comments():
    doc = ballot()
    second = deepcopy(doc)
    choice = second["comparisons"][0]
    choice["choices"].reverse()
    choice.update(preference="B", reason="private reason")
    results = vf.summarize(KEY, [doc, second])
    task = results["tasks"]["Corners"]
    assert task["preferences"] == {"revised": 2}
    assert task["versions"]["original"]["status"] == "classroom score"
    assert task["versions"]["revised"]["status"] == "featured score"
    assert "private" not in json.dumps(results)


def test_critical_defect_overrides_score_and_incomplete_ballot_never_votes():
    doc = ballot()
    choice = doc["comparisons"][0]["choices"][0]
    choice.update(critical="yes")
    task = vf.summarize(KEY, [doc])["tasks"]["Corners"]
    assert task["versions"]["revised"]["status"] == "blocked"
    choice.update(viewed=[0])
    task = vf.summarize(KEY, [doc])["tasks"]["Corners"]
    assert not task["preferences"] and task["versions"]["revised"]["status"] == "blocked"
    choice.update(critical="unsure")
    assert vf.summarize(KEY, [doc])["tasks"]["Corners"]["versions"]["revised"]["status"] == "incomplete"


@pytest.mark.parametrize("bad", [
    dict(id="unknown"), dict(id="v1"), dict(pages=1), dict(viewed=[0, 0]),
    dict(scores=[20] * 7), dict(scores=[True] * 7), dict(critical="pass"),
])
def test_malformed_or_stale_returns_fail_closed(bad):
    doc = ballot()
    doc["comparisons"][0]["choices"][0].update(bad)
    with pytest.raises(ValueError):
        vf.summarize(KEY, [doc])


def test_empty_mismatched_or_repeated_ballots_do_not_count():
    assert vf.summarize(KEY, [])["returns"] == 0
    for docs in ([ballot(), ballot()], [{**ballot(), "comparisons": []}], [{**ballot(), "rubric": []}]):
        with pytest.raises(ValueError):
            vf.summarize(KEY, docs)


def test_page_versions_change_the_key_and_cannot_include_external_content():
    import base64
    from io import BytesIO
    from PIL import Image

    def pixel(color):
        data = BytesIO()
        Image.new("RGB", (1, 1), color).save(data, "PNG")
        return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode()

    case = dict(title="Grid", prompt="</script><img src=example>", original=[pixel("white")], revised=[pixel("red")])
    page, key = vf.render([case])
    assert "original" not in page and "revised" not in page and case["prompt"] not in page
    assert len(key) == 2 and all(k in page for k in key)
    case["revised"] = [pixel("blue")]
    assert len(set(vf.render([case])[1]) & set(key)) == 1
    for unusable in (case["original"], ["https://example.test"]):
        with pytest.raises(ValueError):
            vf.render([{**case, "revised": unusable}])
