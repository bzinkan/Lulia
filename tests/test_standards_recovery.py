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


def test_public_picker_and_lookup_recheck_grade_before_pagination():
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.routers.standards import query_standards
    from src.lms_agents.tools.create_catalog import browse_rows
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.standards_scope import projected_hits

    good = fixture()
    wrong = fixture(description="Wrong wording.", framework_id=good["framework_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
            VALUES (%(framework_id)s, %(framework_name)s, %(tier)s, %(state_code)s, true, 2)""", good)
        for row in (good, wrong):
            cur.execute("""INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject)
                VALUES (%(standard_id)s, %(framework_id)s, %(code)s, %(description)s, %(grade_level)s, %(subject)s)""", row)
        teacher = str(uuid4())
        for grade in ("K", "1", "2", "3"):
            expected = [good["standard_id"]] if grade == "1" else []
            for curriculum in (False, True):
                result = asyncio.run(query_standards(
                    state_code="WI", grade=grade, subject="Science", tier="state", curriculum_view=curriculum,
                    framework_id=None, code=None, search=None, limit=1, offset=0, teacher_id=teacher, conn=conn))
                assert result["total"] == len(expected)
                assert [str(r["standard_id"]) for r in result["standards"]] == expected
            assert [r["standard_id"] for r in browse_rows(cur, "WI", grade, "Science")[-1]] == expected
            hits = projected_hits(cur, "WI", grade, "Science", ["movement"])
            assert [r["standard_id"] for r in hits] == expected
            typed = resolve_standard_rows(cur, [good["code"]], teacher_id=teacher, state_code="WI",
                                          grade=grade, subject="Science")
            assert [r["standard_id"] for r in typed.values()] == expected
        cur.execute("SELECT DISTINCT grade_level FROM standards")
        assert cur.fetchall() == [{"grade_level": "1-K"}]
