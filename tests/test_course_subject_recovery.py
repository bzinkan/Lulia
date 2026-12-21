"""Studio courses must honor the subject corrections without rewriting saved IDs."""
import pytest

from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.standards_sources import SOURCE_HOLDS
from tests.test_course_standards import catalog  # noqa: F401 - two sections of a real test course
from tests.test_print_for_class import _sql


_CASES = [
    ("CA", "10.6", "Students analyze the effects of the First World War."),
    ("IL", "SS.9-12.CV.10", "Explain the role of compromise and deliberation in the legislative process."),
    ("OR", "HS.C.CE.17", "Explain how active citizens and political or social movements can affect the "
                        "lawmaking process locally, nationally, and internationally."),
]


def _set_up(catalog, state, code, text, subject):
    client, (owner, _), (first, second), (candidate, science, middle) = catalog
    headers = {"Authorization": "Bearer " + make_token(owner, owner + "@example.com")}
    _sql("UPDATE teachers SET state_code=%s WHERE teacher_id=%s", state, owner)
    _sql("UPDATE teacher_courses SET name='Civics', subject=%s WHERE teacher_id=%s", subject, owner)
    _sql("UPDATE classes SET subject=%s WHERE teacher_id=%s", subject, owner)
    _sql("""UPDATE standards_frameworks SET state_code=%s WHERE framework_id=(
            SELECT framework_id FROM standards WHERE standard_id=%s)""", state, candidate)
    _sql("""UPDATE standards SET code=%s, subject='Science', domain='Civics', description=%s
            WHERE standard_id IN (%s,%s)""", code, text, candidate, middle)
    _sql("""UPDATE standards SET subject='Science', code='HS-LS1-1', domain='Life Science',
            description='Trace cellular processes.' WHERE standard_id=%s""", science)

    if state == "CA":
        _sql("UPDATE standards SET grade_level='10' WHERE standard_id=%s", candidate)
    if state == "MA":
        _sql("UPDATE standards SET domain='High School World History II' WHERE standard_id=%s", candidate)

    def get(section=first):
        response = client.get(f"/api/v1/classes/{section}/course-standards",
                              params={"include_available": True}, headers=headers)
        assert response.status_code == 200
        return response.json()

    def put(*ids):
        return client.put(f"/api/v1/classes/{first}/course-standards", headers=headers,
                          json={"standard_ids": list(ids)})

    return get, put, second, candidate, science, middle


@pytest.mark.parametrize("state,code,text", _CASES)
def test_social_course_reads_only_proven_high_school_copies(catalog, state, code, text, monkeypatch):
    get, put, second, candidate, science, middle = _set_up(catalog, state, code, text, "Social Studies")
    options = {s["standard_id"]: s for s in get()["available_standards"]}
    assert options[candidate]["subject"] == "Social Studies"
    assert science not in options and middle not in options
    assert put(science).status_code == put(middle).status_code == 422
    with monkeypatch.context() as m:
        publication = {"CA": "ca-history", "IL": "il-social-2025", "OR": "or-social-2024"}[state]
        m.setitem(SOURCE_HOLDS, publication, {"HSS-" + code if state == "CA" else code})
        assert put(candidate).status_code == 422
    _sql("UPDATE standards SET description='An older objective.' WHERE standard_id=%s", candidate)
    assert put(candidate).status_code == 422
    _sql("UPDATE standards SET description=%s WHERE standard_id=%s", text, candidate)
    assert put(candidate).status_code == 200
    saved, = get(second)["standards"]
    assert (saved["standard_id"], saved["subject"]) == (candidate, "Social Studies")


@pytest.mark.parametrize("state,code,text", _CASES + [("MA", "WHII.3", "Evaluate the historical evidence.")])
def test_science_course_retains_prior_choices_until_removed(catalog, state, code, text):
    get, put, second, candidate, science, _ = _set_up(catalog, state, code, text, "Science")
    assert put(candidate).status_code == 422
    assert put(science).status_code == 200
    _sql("UPDATE course_standard_selections SET standard_ids=ARRAY[%s::uuid] WHERE course_id=%s",
         candidate, get()["course_id"])
    saved = get(second)
    assert [r["standard_id"] for r in saved["standards"]] == [candidate]
    assert candidate not in saved["suggested_standard_ids"]
    assert put(candidate, science).status_code == 200
    assert put(science).status_code == 200
    assert put(candidate).status_code == 422
    assert candidate not in {s["standard_id"] for s in get()["available_standards"]}


def test_new_projected_code_cannot_override_different_native_wording(catalog):
    state, code, text = _CASES[1]
    get, put, _, candidate, science, _ = _set_up(catalog, state, code, text, "Social Studies")
    _sql("""UPDATE standards SET subject='Social Studies', domain='Civics',
            grade_level='9-12', code=%s, description='A different objective.' WHERE standard_id=%s""",
         code, science)
    available = {s["standard_id"] for s in get()["available_standards"]}
    assert not available.intersection({candidate, science})
    assert put(candidate).status_code == put(science).status_code == 422
