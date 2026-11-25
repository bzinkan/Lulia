"""Exercise the real history query, including a page boundary at identical timestamps."""
import asyncio
from uuid import uuid4

import pytest
from fastapi import HTTPException

from src.lms_agents.routers.create import list_threads
from src.lms_agents.tools.db import get_connection


def test_history_finds_older_threads_without_crossing_class_or_teacher_boundaries():
    conn = get_connection()
    owner, other, math, science = [str(uuid4()) for _ in range(4)]
    try:
        with conn.cursor() as cur:
            for teacher in [owner, other]:
                cur.execute("INSERT INTO teachers (teacher_id, name, email) VALUES (%s, 'Teacher', %s)",
                            (teacher, f"{teacher}@example.test"))
            for cid, name in [(math, "Math"), (science, "Science")]:
                cur.execute("INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year) "
                            "VALUES (%s, %s, %s, %s, '5', '2026')", (cid, owner, name, name))
            cur.execute("""
                INSERT INTO create_threads (teacher_id, class_id, title, updated_at)
                SELECT %s, %s, 'Practice ' || n, '2026-11-20' FROM generate_series(1, 23) n
            """, (owner, math))
            for teacher, cid, title, context in [
                (owner, math, "Compare 25% of a set", "{}"),
                (owner, science, "Compare 25% of a set", "{}"),
                (owner, None, "Before class setup", "{}"),
                (owner, math, "Prepared only", '{"prepared":true}'),
                (other, None, "Another teacher", "{}"),
            ]:
                cur.execute("INSERT INTO create_threads (teacher_id, class_id, title, context, updated_at) "
                            "VALUES (%s, %s, %s, %s::jsonb, '2026-09-01')", (teacher, cid, title, context))

        def page(**params):
            return asyncio.run(list_threads(owner, conn, **params))

        assert len(page()["threads"]) == 20
        rows = []
        cursor = None
        while True:
            batch = page(class_id=math, limit=5, cursor=cursor)
            rows.extend(batch["threads"])
            cursor = batch["next_cursor"]
            if cursor is None:
                break
            assert len(rows) < 25
        assert len({r["thread_id"] for r in rows}) == len(rows) == 24
        assert all(r["class_name"] == "Math" for r in rows)
        assert rows[-1]["title"] == "Compare 25% of a set"
        assert len(page(q="25%")["threads"]) == 2
        assert len(page(q="COMPARE", class_id=science)["threads"]) == 1
        assert page(q="another teacher")["threads"] == []
        assert page(q="prepared")["threads"] == []
        unfiled, = page(class_id="none")["threads"]
        assert unfiled["title"] == "Before class setup" and unfiled["artifact_count"] == 0
        for kwargs in [{"cursor": "not-a-cursor"}, {"class_id": "invalid"}]:
            with pytest.raises(HTTPException) as exc:
                page(**kwargs)
            assert exc.value.status_code == 422
    finally:
        conn.rollback()
        conn.close()
