"""Teacher wallet behavior at material generation, publication and reuse boundaries."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.inngest.functions.assignment_generation import check_funds_for
from src.lms_agents.routers import billing, credits
from src.lms_agents.tools import credit_manager as wallet, lulia_drafts
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def teacher(monkeypatch):
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    monkeypatch.delenv("CREDITS_ENFORCED", raising=False)
    tid = str(uuid4())
    with closing(get_connection()) as conn:
        with conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO teachers (teacher_id,email,name,tier,credit_balance,credits_purchased)
                           VALUES (%s,%s,'Wallet test','free',1,1)""", (tid, f"{tid}@test.local"))
        try:
            yield tid
        finally:
            with conn, conn.cursor() as cur:
                cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (tid,))
                cur.execute("DELETE FROM teachers WHERE teacher_id=%s", (tid,))


def publish(work, aid=None, *, generated=True):
    return crew._store_assignment(work, {"title": "Wallet test"}, {}, {}, {}, assignment_id=aid, generated=generated)


def test_concurrent_publish_replay_and_billing_views(teacher):
    work = {"teacher_id": teacher, "output_template_id": "teacher_guide"}
    aid = crew.create_pending_assignment(work)
    assert check_funds_for(work, aid) == {}
    assert wallet.get_balance(teacher) == 2
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lambda _: publish(work, aid), range(2))) == [aid, aid]
    assert check_funds_for(work, aid) == {"terminal_status": "complete"}
    assert wallet.get_balance(teacher) == 0
    with closing(get_connection()) as conn:
        ledger = asyncio.run(billing.credit_transactions(teacher, conn))["transactions"]
        assert [row["amount"] for row in ledger] == [-2]
        assert set(ledger[0]) == {"amount", "type", "balance_after", "created_at"}
        with conn.cursor() as cur:
            cur.execute("SELECT reference_id, metadata FROM credit_transactions_v2 WHERE teacher_id=%s", (teacher,))
            assert cur.fetchall() == [(aid, {"monthly_used": 1, "purchased_used": 1})]
        assert asyncio.run(billing.billing_status(teacher, conn))["credits_remaining"] == 0
    quote = credits.credit_check(credits.CreditQuote(template_id="worksheet", accommodation_count=1), teacher)
    assert (quote["balance"], quote["cost"], quote["sufficient"], quote["enforced"]) == (0, 2, False, True)
    # A saved student-facing rendering can still be stored with an empty wallet.
    assert publish({**work, "source_assignment_id": aid}, generated=False)
    crew.mark_assignment_failed(aid, "late event")
    assert wallet.get_balance(teacher) == 0


def test_two_materials_compete_for_one_balance_and_failed_storage_rolls_back(teacher):
    work = {"teacher_id": teacher, "output_template_id": "teacher_guide"}
    aid = crew.create_pending_assignment(work)
    with pytest.raises(Exception, match="null value"):
        crew._store_assignment(work, {"title": None}, {}, {}, {}, assignment_id=aid, generated=True)
    assert wallet.get_balance(teacher) == 2
    other = crew.create_pending_assignment(work)
    def finish(item):
        try:
            return publish(work, item)
        except wallet.InsufficientCredits as exc:
            assert (exc.cost, exc.balance) == (2, 0)
            return None
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(finish, [aid, other]))
    assert results.count(None) == 1
    assert wallet.get_balance(teacher) == 0


def test_prepared_drafts_charge_on_first_keep(teacher, monkeypatch):
    monkeypatch.setattr(crew, "record_made", lambda *_args: None)
    work = {"teacher_id": teacher, "output_template_id": "teacher_guide", "prepared": True}
    aid = crew.create_pending_assignment(work)
    publish(work, aid)
    assert wallet.get_balance(teacher) == 2
    with closing(get_connection()) as conn:
        assert lulia_drafts.keep(conn, teacher, aid)
        assert not lulia_drafts.keep(conn, teacher, aid)
        assert wallet.get_balance(teacher) == 0
        second = crew.create_pending_assignment(work)
        publish(work, second)
        with pytest.raises(wallet.InsufficientCredits):
            lulia_drafts.keep(conn, teacher, second)
        with conn, conn.cursor() as cur:
            cur.execute("SELECT status FROM assignments WHERE assignment_id=%s", (second,))
            assert cur.fetchone()[0] == "prepared"

def test_accommodation_bundle_rolls_back_together(teacher, monkeypatch):
    from src.lms_agents.tools import accommodation_engine

    work = {"teacher_id": teacher, "output_template_id": "worksheet", "accommodation_versions": ["large_print"]}
    aid = crew.create_pending_assignment(work)
    monkeypatch.setattr(accommodation_engine, "get_profile", lambda *_args: {"name": "Large print"})
    monkeypatch.setattr(accommodation_engine, "apply_modifications", lambda content, *_args: content)
    monkeypatch.setattr(crew, "render_python_view", lambda *_args: "<article>Worksheet</article>")
    monkeypatch.setattr(crew, "record_made", lambda *_args: None)
    def finish():
        return crew.finalize_assignment(work, {}, {"title": "Worksheet", "questions": []}, {}, {}, {}, aid)

    store = crew._store_assignment
    def fail_variant(order, *args, **kwargs):
        if order.get("work_order_id", "").startswith("ACCOM-"):
            raise RuntimeError("variant failed")
        return store(order, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(crew, "_store_assignment", fail_variant)
        with pytest.raises(RuntimeError, match="variant failed"):
            finish()
    assert wallet.get_balance(teacher) == 2
    assert check_funds_for(work, aid) == {}
    result = finish()
    assert len(result["accommodation_versions"]) == 1
    assert wallet.get_balance(teacher) == 0
    finish()
    with closing(get_connection()) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM assignments WHERE teacher_id=%s", (teacher,))
        assert cur.fetchone()[0] == 2
