"""A recovered public code can be used before it appears in the class calendar."""
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import class_standards, curriculum_units
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_sources import SOURCE_HOLDS
from tests.test_standards_social_recovery import social


@pytest.mark.parametrize("state", ["IL", "OR"])
def test_unscheduled_recovered_standard_can_be_opened_and_marked_only_in_scope(state, monkeypatch):
    good = social(state)
    code = good["code"]
    teacher, class_id = str(uuid4()), str(uuid4())
    info = dict(teacher_id=teacher, state_code=state, grade_level="1", subject="Social Studies")

    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE class_standards_taught (LIKE public.class_standards_taught INCLUDING ALL) ON COMMIT DROP")
        cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
            VALUES (%(framework_id)s, %(framework_name)s, %(tier)s, %(state_code)s, true, 2)""", good)
        cur.execute("""INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject, domain)
            VALUES (%(standard_id)s, %(framework_id)s, %(code)s, %(description)s, %(grade_level)s, %(subject)s, %(domain)s)""", good)

        # Keep all three entry points on this session's temporary catalog and taught marks.
        shared = SimpleNamespace(cursor=conn.cursor, close=lambda: None, commit=lambda: None, rollback=lambda: None)
        monkeypatch.setattr(class_standards, "get_connection", lambda: shared)
        monkeypatch.setattr(curriculum_units, "get_connection", lambda: shared)
        monkeypatch.setattr(class_standards, "_class_info", lambda *_: info)
        monkeypatch.setattr(class_standards, "auto_advance_position", lambda *_: None)

        ref = class_standards.class_standard(class_id, code)
        assert ref and ref["standard_id"] == good["standard_id"] and ref["subject"] == "Social Studies"
        assert class_standards.standard_detail(class_id, code)["description"] == good["description"]
        assert class_standards.set_standard_taught(class_id, teacher, code, True)["taught"]
        assert class_standards.standard_detail(class_id, code)["taught"]
        assert not class_standards.set_standard_taught(class_id, teacher, code, False)["taught"]

        for changes in (dict(state_code="UT"), dict(grade_level="2"), dict(subject="ELA")):
            assert not class_standards._known(cur, class_id, {**info, **changes}, code)
        assert not class_standards._known(cur, class_id, info, code + ".invented")
        source = {"IL": "il-social-2025", "OR": "or-social-2024"}[state]
        with monkeypatch.context() as patch:
            patch.setitem(SOURCE_HOLDS, source, {code})
            assert class_standards.standard_detail(class_id, code) is None

        cur.execute("UPDATE standards_frameworks SET is_active = false")
        assert not class_standards._known(cur, class_id, info, code)
        cur.execute("UPDATE standards_frameworks SET is_active = true, uploaded_by = %s", (str(uuid4()),))
        assert not class_standards._known(cur, class_id, info, code)
        cur.execute("UPDATE standards_frameworks SET tier = 'custom'")
        cur.execute("UPDATE standards SET subject = 'Social Studies'")
        assert not class_standards._known(cur, class_id, info, code)
        cur.execute("UPDATE standards_frameworks SET uploaded_by = %s", (teacher,))
        assert class_standards._known(cur, class_id, info, code)
        cur.execute("UPDATE standards_frameworks SET uploaded_by = NULL, tier = 'state'")
        cur.execute("UPDATE standards SET subject = 'Science'")
        cur.execute("UPDATE standards SET description = 'Changed.'")
        assert class_standards.class_standard(class_id, code) is None
        with pytest.raises(LookupError):
            class_standards.set_standard_taught(class_id, teacher, code, True)
