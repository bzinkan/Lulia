"""The durable failure callback receives the original generation event inside a system event."""
import asyncio
from contextlib import closing, contextmanager
from importlib import import_module
from types import SimpleNamespace
from uuid import uuid4

import inngest
import pytest
from psycopg2 import connect
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.db import _db_kwargs
from tests.test_inngest_threads import _FakeStep

worker = import_module("src.lms_agents.inngest.functions.assignment_generation")


def deliver(data):
    event = inngest.Event(name="inngest/function.failed", data=data)
    step = _FakeStep()
    asyncio.run(worker._on_assignment_failure(SimpleNamespace(event=event, step=step)))
    return step.ran


def generation_event(aid, teacher):
    return {"name": "assignment/generation.requested",
            "data": {"assignment_id": aid, "work_order": {"teacher_id": teacher}}}


@pytest.fixture
def failed_run(monkeypatch):
    aid, teacher, charge = (str(uuid4()) for _ in range(3))
    # Each case has a private connection so temporary tables survive real
    # commits/rollbacks and disappear on close. No application rows are read.
    with closing(connect(**_db_kwargs())) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""CREATE TEMP TABLE teachers (teacher_id UUID PRIMARY KEY, credit_balance INT,
                       credits_purchased INT)""")
        cur.execute("""CREATE TEMP TABLE assignments (assignment_id UUID PRIMARY KEY, teacher_id UUID,
                       status TEXT, stage TEXT, file_paths JSONB, class_id UUID)""")
        cur.execute("""CREATE TEMP TABLE classes (class_id UUID PRIMARY KEY, teacher_id UUID)""")
        cur.execute("""CREATE TEMP TABLE credit_transactions_v2 (transaction_id UUID PRIMARY KEY,
                       teacher_id UUID, type TEXT, amount INT, balance_after INT, reference_type TEXT,
                       reference_id TEXT, description TEXT, metadata JSONB, created_at TIMESTAMP DEFAULT NOW())
                      """)
        cur.execute("INSERT INTO teachers VALUES (%s, 0, 3)", (teacher,))
        cur.execute("""INSERT INTO assignments VALUES (%s,%s,'generating','rendering','{}')""", (aid, teacher))
        cur.execute("""INSERT INTO credit_transactions_v2
                       (transaction_id,teacher_id,type,amount,reference_type,reference_id,metadata)
                       VALUES (%s,%s,'generation_charge',-2,'assignment',%s,'{"monthly_used":1,"purchased_used":1}')""",
                    (charge, teacher, aid))
        conn.commit()

        @contextmanager
        def transaction():
            with conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
                yield cursor

        monkeypatch.setattr(worker, "transaction", transaction)
        yield cur, aid, teacher, charge


@pytest.mark.parametrize("wrapped", [True, False], ids=["wrapped", "legacy"])
def test_failure_marks_and_refunds_once_even_on_replay(failed_run, wrapped):
    cur, aid, teacher, charge = failed_run
    event = generation_event(aid, teacher)
    payload = {"event": event, "function_id": "example-assignment-generation", "run_id": "fixture",
               "error": {"message": "Do not store this event error"}} if wrapped else event["data"]
    # Ignore a charge for another kind of resource even if its reference collides.
    cur.execute("""INSERT INTO credit_transactions_v2
                   (transaction_id,teacher_id,type,amount,reference_type,reference_id,created_at)
                   VALUES (%s,%s,'generation_charge',-3,'short_clip',%s,NOW()+interval '1 day')""",
                (str(uuid4()), teacher, aid))
    deliver(payload)
    deliver(payload)
    cur.execute("SELECT status,stage,file_paths FROM assignments")
    row = cur.fetchone()
    assert row["status"] == "failed" and row["stage"] is None
    assert row["file_paths"] == {"error": "background generation failed after retries"}
    cur.execute("SELECT credit_balance,credits_purchased FROM teachers")
    assert cur.fetchone() == {"credit_balance": 1, "credits_purchased": 4}
    cur.execute("SELECT amount,balance_after,reference_id FROM credit_transactions_v2 WHERE type='refund'")
    assert cur.fetchall() == [{"amount": 2, "balance_after": 5, "reference_id": charge}]


@pytest.mark.parametrize("complete", [True, False], ids=["completed", "other-teacher"])
def test_late_or_unowned_failure_preserves_work_and_balance(failed_run, complete):
    cur, aid, teacher, _charge = failed_run
    if complete:
        cur.execute("""UPDATE assignments SET status='complete', stage=NULL,
                       file_paths='{"student_html":"kept"}'""")
    deliver({"event": generation_event(aid, teacher if complete else str(uuid4()))})
    cur.execute("SELECT status,file_paths FROM assignments")
    assert cur.fetchone() == ({"status": "complete", "file_paths": {"student_html": "kept"}}
                              if complete else {"status": "generating", "file_paths": {}})
    cur.execute("SELECT count(*) AS n FROM credit_transactions_v2 WHERE type='refund'")
    assert cur.fetchone()["n"] == 0


def test_failure_without_reserve_stops_the_spinner(failed_run):
    cur, aid, teacher, _charge = failed_run
    cur.execute("DELETE FROM credit_transactions_v2")
    deliver({"event": generation_event(aid, teacher)})
    cur.execute("SELECT status,stage FROM assignments")
    assert cur.fetchone() == {"status": "failed", "stage": None}
    cur.execute("SELECT count(*) AS n FROM credit_transactions_v2")
    assert cur.fetchone()["n"] == 0


def test_ledger_failure_can_retry_the_entire_transition(failed_run, monkeypatch):
    cur, aid, teacher, _charge = failed_run
    payload = {"event": generation_event(aid, teacher)}
    with monkeypatch.context() as patch:
        def ledger_unavailable(*_args, **_kwargs):
            raise RuntimeError("test ledger unavailable")
        patch.setattr(worker, "refund_generation_charge", ledger_unavailable)
        with pytest.raises(RuntimeError, match="test ledger unavailable"):
            deliver(payload)
    cur.execute("SELECT status,stage FROM assignments")
    assert cur.fetchone() == {"status": "generating", "stage": "rendering"}
    deliver(payload)
    cur.execute("SELECT status FROM assignments")
    assert cur.fetchone()["status"] == "failed"
    cur.execute("SELECT count(*) AS n FROM credit_transactions_v2 WHERE type='refund'")
    assert cur.fetchone()["n"] == 1


def test_malformed_failure_never_touches_database():
    aid, teacher = str(uuid4()), str(uuid4())
    event = generation_event(aid, teacher)
    for data in ({}, {"event": None, **event["data"]}, {"event": []},
                 {"event": {**event, "name": "unrelated.event"}}, {"event": {**event, "data": []}},
                 {"event": generation_event("not-a-uuid", teacher)},
                 {"event": generation_event(aid, None)}, {"assignment_id": aid, "work_order": []}):
        assert deliver(data) == []
