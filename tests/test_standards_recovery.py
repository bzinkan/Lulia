"""Evidence-bound repairs must agree across the audit, picker, search and saved row IDs."""
import asyncio
from contextlib import closing
from uuid import uuid4

import pytest

from scripts import audit_standards as audit
from src.lms_agents.tools.standards_coverage import conflicting_codes, publication_choice
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_recovery import public_grade


def fixture(**changes):
    return {"state_code": "WI", "subject": "Science", "grade_level": "1-K",
            "code": "SCI.ESS1.A.1", "tier": "state", "domain": "Space",
            "description": "Patterns of movement of the sun, moon, and stars, as seen from Earth, "
                           "can be observed, described, and predicted.",
            "framework_name": "Historical import", "framework_id": str(uuid4()),
            "standard_id": str(uuid4()), **changes}


@pytest.mark.parametrize("change", [
    {"uploaded_by": "private"}, {"tier": "national"}, {"course_id": "other"}, {"tier": "custom"},
    {"grade_level": "1-Pre-K"}, {"framework_id": None}, {"standard_id": None}, {"description": "Edited."},
    {"code": "SCI.ESS1.A.2"}, {"state_code": "WY"}, {"subject": "ELA"},
])
def test_no_grade_inferred_from_a_reversed_label(change):
    row = fixture(**change)
    assert public_grade(row) is row


def test_only_printed_grades_are_recovered_without_approving_or_touching_the_import(monkeypatch):
    from src.lms_agents.tools.standards_sources import SOURCE_HOLDS

    row = fixture()
    assert public_grade(row) == dict(row, grade_level="1")
    assert row["grade_level"] == "1-K"
    report = audit.inventory([row], {})
    available = [c for c in report["cells"] if c["count"]]
    assert [(c["key"], c["status"]) for c in available] == [("WI/1/Science", "unverified")]
    monkeypatch.setitem(SOURCE_HOLDS, "wi-science-2017", {row["code"]})
    assert public_grade(row) is row


def test_wyoming_needs_the_right_band_and_one_exact_wording_match():
    row = fixture(state_code="WY", subject="Social Studies", grade_level="6-8", code="SS8.3.1",
                  description="Identify and apply basic economic concepts (e.g., supply, demand, production, "
                              "exchange and consumption, labor, wages, scarcity, prices, incentives, competition, and profits).")
    old = dict(row, standard_id="old", grade_level="5-8", description="Another meaning.")

    def choose(*rows):
        return publication_choice("WY", "7", "Social Studies", rows)

    assert choose(old, row) == choose(row, old) == row
    assert choose(old, row, dict(row, standard_id="copy")) is None
    assert choose(dict(old, description=row["description"]), dict(row, description="Stale.")) is None
    for changes in ({"framework_id": "other"}, {"subject": "Math"}, {"grade_level": "7"},
                    {"course_id": "other"}, {"code": "SS8.3.2"}, {"description": "Changed."}):
        assert choose(old, dict(row, **changes)) is None


def test_only_terminal_full_stop_on_identical_public_prose_can_agree():
    row = fixture(grade_level="1")
    copy = dict(row, standard_id="copy", description=row["description"][:-1])
    assert not conflicting_codes([row], [row, copy])
    for changes in ({"tier": "custom"}, {"domain": "Other"}, {"state_code": "WY"},
                    {"uploaded_by": "owner"}, {"framework_id": "changed"}, {"grade_level": "1-2"},
                    {"description": copy["description"].replace("sun", "star")}):
        assert conflicting_codes([row], [row, dict(copy, **changes)])
    for text in ("Round the number to 2.5", "Label the sides of triangle ABC", "Write a word!", "Look here"):
        assert conflicting_codes([row], [dict(row, description=text), dict(copy, description=text + ".")])


_EARLY_SOCIAL = {
    "AK": ("SS.K.1.12.1", "By the end of K: With support, explain the difference between needs and wants.",
           "needs", "K"),
    "DE": ("C.1.K-3.b", "Students will understand that positions of authority carry responsibilities and "
           "should be respected.", "authority", "K-3"),
    "NH": ("SS:CV:2:1.1", "Compare the rules to the classroom and school to the rules of the United States "
           "system of government. (Themes: A: Conflict and Cooperation, B: Civic Ideals, Practices, and "
           "Engagement, H: Individualism, Equality and Authority)", "government", "K-2"),
}


def test_alaska_import_is_partial_unchecked_and_yields_to_a_collected_edition(monkeypatch):
    from collections import Counter
    from src.lms_agents.tools.alaska_import import _EVIDENCE
    from src.lms_agents.tools.standards_sources import REFERENCE

    assert Counter(code.split(".")[1] for code in _EVIDENCE) == {"K": 32, "1": 32, "2": 33}
    assert not {"SS.1.2.16.1", "SS.2.1.6.1", "SS.2.1.8.1"}.intersection(_EVIDENCE)
    assert all(22 <= page <= 40 for page, _ in _EVIDENCE.values())
    code, text, _, _ = _EARLY_SOCIAL["AK"]
    row = fixture(state_code="AK", subject="Social Studies", code=code, description=text)
    assert public_grade(row) == dict(row, grade_level="K")
    cells = [item for item in audit.inventory([row], {})["cells"] if item["count"]]
    assert [(item["key"], item["status"]) for item in cells] == [("AK/K/Social Studies", "unverified")]
    for change in ({"description": text.replace("K:", "1:")}, {"description": text[:-1]},
                   {"code": "SS.2.1.6.1"}, {"grade_level": "1-Pre-K"}, {"subject": "Science"},
                   {"uploaded_by": "teacher"}, {"tier": "custom"}, {"state_code": "DE"}):
        candidate = dict(row, **change)
        assert public_grade(candidate) is candidate
    monkeypatch.setitem(REFERENCE, ("AK", "1", "Social Studies"), "replacement")
    assert public_grade(row) is row


@pytest.mark.parametrize("state", ["DE", "NH"])
def test_banded_public_alias_requires_full_agreement(state, monkeypatch):
    from src.lms_agents.tools.standards_sources import SOURCE_HOLDS

    code, text, _, span = _EARLY_SOCIAL[state]
    row = fixture(state_code=state, subject="Social Studies", code=code, description=text)
    assert public_grade(row) == dict(row, grade_level=span)
    for changes in ({"code": "K-3b:"}, {"description": text + " (extra)"}, {"grade_level": "1-Pre-K"},
                    {"uploaded_by": "private"}, {"course_id": "other"}, {"tier": "custom"},
                    {"description": text.replace("authority", "law").replace("Equality", "Equity")}):
        changed = dict(row, **changes)
        assert public_grade(changed) is changed
    if state == "DE":
        monkeypatch.setitem(SOURCE_HOLDS, "de-social-2018", {"CIVICS.1.K-3B"})
    else:
        monkeypatch.setitem(SOURCE_HOLDS, "nh-social-2006", {code})
    assert public_grade(row) is row


@pytest.mark.parametrize("state,grades", [("WI", "1"), ("DE", "K123"), ("NH", "K12"), ("AK", "K")])
def test_public_picker_and_lookup_recheck_grade_before_pagination(state, grades):
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.routers.standards import query_standards
    from src.lms_agents.tools.create_catalog import browse_rows
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.standards_scope import projected_hits

    if state == "WI":
        good, topic = fixture(), "movement"
    else:
        code, text, topic, _ = _EARLY_SOCIAL[state]
        good = fixture(state_code=state, subject="Social Studies", code=code, description=text)
    subject = good["subject"]
    wrong = dict(good, standard_id=str(uuid4()), description="Wrong wording.")
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
            VALUES (%(framework_id)s, %(framework_name)s, %(tier)s, %(state_code)s, true, 2)""", good)
        for row in (good, wrong):
            cur.execute("""INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject)
                VALUES (%(standard_id)s, %(framework_id)s, %(code)s, %(description)s, %(grade_level)s, %(subject)s)""", row)
        teacher = str(uuid4())
        for grade in ("K", "1", "2", "3", "4"):
            expected = [good["standard_id"]] if grade in grades else []
            for curriculum in (False, True):
                result = asyncio.run(query_standards(
                    state_code=state, grade=grade, subject=subject, tier="state", curriculum_view=curriculum,
                    framework_id=None, code=None, search=None, limit=1, offset=0, teacher_id=teacher, conn=conn))
                assert result["total"] == len(expected)
                assert [str(r["standard_id"]) for r in result["standards"]] == expected
            assert [r["standard_id"] for r in browse_rows(cur, state, grade, subject)[-1]] == expected
            hits = projected_hits(cur, state, grade, subject, [topic])
            assert [r["standard_id"] for r in hits] == expected
            typed = resolve_standard_rows(cur, [good["code"]], teacher_id=teacher, state_code=state,
                                          grade=grade, subject=subject)
            assert [r["standard_id"] for r in typed.values()] == expected
        cur.execute("SELECT DISTINCT grade_level FROM standards")
        assert cur.fetchall() == [{"grade_level": "1-K"}]
