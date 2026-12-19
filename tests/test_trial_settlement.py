"""Offline controls for repeated package trials. All balances are microdollars."""
from copy import deepcopy
import json
import sqlite3

import pytest

from scripts import ab_model_trial as trial
from scripts import trial_settlement as guard


@pytest.fixture
def db():
    connection = trial.open_ledger(":memory:")
    try:
        yield connection
    finally:
        connection.close()


BALANCE = 100_000_000
CAP = trial.CAPS["checking"]
IDENTIFIER = "checking/gpt-6.2-sol/pack-test/" + "a" * 64
RESPONSE = {
    "status": "completed", "case": "pack-test", "prompt_sha256": "a" * 64,
    "model": "gpt-6.2-sol", "resolved_model": "gpt-6.2-sol", "output": "fictional",
    "input": 101, "output_tokens": 20, "reasoning": 7, "cached": 10, "writes": 5, "long_writes": 2,
    "usage": {"input_tokens": 101, "output_tokens": 20, "total_tokens": 121,
              "input_tokens_details": {"cached_tokens": 10, "cache_write_tokens": 5,
                                       "cache_write_tokens_details": {"ttl_12h_tokens": 2, "ttl_30m_tokens": 3}},
              "output_tokens_details": {"reasoning_tokens": 7}},
}
# Two times the uncached price including both cache write premiums.
BUFFERED = 2 * (96 * 2 + 20 * 10) + 15 + 20


def prior(db, data=RESPONSE, key=IDENTIFIER):
    assert trial.reserve(db, "checking", key, CAP, BALANCE)
    with db:
        db.execute("UPDATE costs SET result=? WHERE id=?", (json.dumps(data), key))


def test_read_only_exposure_keeps_original_evidence_and_ignores_discounts(db):
    prior(db, {**RESPONSE, "estimated_usd": 0.000001, "resolved_model": "gpt-6.2-sol-2026-12-01"})
    db.execute("PRAGMA query_only=ON")
    assert guard.exposure(db) == dict.fromkeys(trial.CAPS, 0) | {"checking": BUFFERED}
    assert db.execute("SELECT sum(reserved) FROM costs").fetchone() == (CAP,)


def test_only_verified_package_responses_release_excess_holds(db):
    prior(db)
    before = db.execute("SELECT * FROM costs").fetchone()
    assert not guard.reserve_checked(db, "checking", IDENTIFIER, 100, BALANCE)
    assert guard.reserve_checked(db, "checking", "pending", CAP - BUFFERED, BALANCE)
    assert not guard.reserve_checked(db, "checking", "pending", 1, BALANCE)
    assert guard.exposure(db)["checking"] == CAP
    assert db.execute("SELECT * FROM costs WHERE id=?", (IDENTIFIER,)).fetchone() == before
    assert db.execute("SELECT id, liability FROM package_settlements").fetchall() == [(IDENTIFIER, BUFFERED)]
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_checked(db, "checking", "overflow", 1, BALANCE)
    assert not db.execute("SELECT 1 FROM costs WHERE id='overflow'").fetchone()


def test_balance_and_other_stage_holds_are_enforced(db):
    prior(db)
    assert guard.reserve_checked(db, "visual", "in-flight", 150, BUFFERED + 150)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_checked(db, "writing", "over-grant", 1, BUFFERED + 150)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_checked(db, "visual", "over-stage", trial.CAPS["visual"] - 149, BALANCE)
    assert guard.exposure(db)["visual"] == 150


@pytest.mark.parametrize("change", [
    {"status": "incomplete"}, {"status": "unknown"}, {"error": "timeout"}, {"http_status": 403},
    {"resolved_model": "gpt-6.2-sol-pro"}, {"model": "unpriced"}, {"usage": None}, {"output": " "},
    {"case": "pack-other"}, {"prompt_sha256": "b" * 64}, {"service_tier": "priority"},
    {"input": 105}, {"reasoning": False}, {"cached": -1}, {"writes": None}, {"long_writes": 7},
    {"usage": {**RESPONSE["usage"], "total_tokens": 122}},
])
def test_missing_inconsistent_or_unsupported_receipt_retains_entire_hold(db, change):
    prior(db, {**RESPONSE, **change})
    assert guard.exposure(db)["checking"] == CAP
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_checked(db, "checking", "more", 1, BALANCE)


def test_consistency_checks_prevent_releasing_impossible_usage(db):
    data = deepcopy(RESPONSE)
    data["cached"] = data["usage"]["input_tokens_details"]["cached_tokens"] = 100
    prior(db, data)
    assert guard.exposure(db)["checking"] == CAP


def test_no_change_to_unrelated_trials_or_damaged_results(db):
    prior(db, key=IDENTIFIER.replace("pack-test", "legacy"))
    assert guard.exposure(db)["checking"] == CAP
    with db:
        db.execute("UPDATE costs SET id=?, result='broken json'", (IDENTIFIER,))
    assert guard.exposure(db)["checking"] == CAP


def test_unreviewed_price_changes_cannot_release_holds(db, monkeypatch):
    prior(db)
    monkeypatch.setattr(guard, "llm_price_per_mtok", lambda _: (1, 3))
    assert guard.exposure(db)["checking"] == CAP


@pytest.mark.parametrize("change", ["UPDATE costs SET result='{}' WHERE id=?", "DELETE FROM costs WHERE id=?"])
def test_changed_audit_evidence_stops_the_next_dispatch(db, change):
    prior(db)
    assert guard.reserve_checked(db, "checking", "accepted", 100, BALANCE)
    with db:
        db.execute(change, (IDENTIFIER,))
    with pytest.raises(ValueError, match="settled"):
        guard.reserve_checked(db, "checking", "refuse", 100, BALANCE)


@pytest.mark.parametrize("amount,available", [(0, 5), (True, 10), (1.3, 10), (1, 0), (1, False)])
def test_amounts_must_be_positive_integer_microdollars(db, amount, available):
    with pytest.raises(ValueError):
        guard.reserve_checked(db, "checking", "invalid", amount, available)


def test_a_second_broker_sees_the_pending_reservation():
    uri = "file:trial_guard?mode=memory&cache=shared"
    first = sqlite3.connect(uri, uri=True)
    second = sqlite3.connect(uri, uri=True)
    try:
        first.execute("CREATE TABLE costs (id TEXT PRIMARY KEY, stage TEXT, reserved INTEGER, result TEXT)")
        assert guard.reserve_checked(first, "checking", "a", CAP, BALANCE)
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_checked(second, "checking", "b", 1, BALANCE)
    finally:
        first.close()
        second.close()


UNIT_LIMITS = {"calibration": 500_000, "writing": 31_750_000, "visual": 20_750_000, "checking": 47_000_000}


def test_unit_opt_in_reallocates_only_unused_calibration_with_no_new_funds(db):
    prior(db)
    assert guard.reserve_checked(db, "writing", "old", trial.CAPS["writing"], BALANCE)
    assert guard.reserve_checked(db, "calibration", "access", UNIT_LIMITS["calibration"], BALANCE)
    assert guard.reserve_checked(db, "visual", "layout", trial.CAPS["visual"], BALANCE)
    assert guard.reserve_checked(db, "checking", "held", CAP - BUFFERED, BALANCE)
    old = db.execute("SELECT * FROM costs ORDER BY id").fetchall()
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_checked(db, "writing", "unit", 1, BALANCE)
    for stage, extra in (("writing", 6_750_000), ("visual", 750_000), ("checking", 2_000_000)):
        assert guard.reserve_unit_checked(db, stage, "unit-" + stage, extra, BALANCE)
    for stage in UNIT_LIMITS:
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_unit_checked(db, stage, "over-" + stage, 1, BALANCE * 5)
    assert guard.exposure(db) == UNIT_LIMITS
    assert sum(guard.exposure(db).values()) == BALANCE
    assert db.execute("SELECT * FROM costs WHERE id NOT LIKE 'unit-%' ORDER BY id").fetchall() == old
    assert db.execute("SELECT id, liability FROM package_settlements").fetchall() == [(IDENTIFIER, BUFFERED)]
    assert trial.CAPS == {"calibration": 10_000_000, "writing": 25_000_000, "visual": 20_000_000, "checking": CAP}


def test_unused_stage_caps_never_increase_the_unit_transfer(db):
    assert guard.reserve_unit_checked(db, "writing", "text", 33_000_000, BALANCE)
    assert guard.reserve_unit_checked(db, "checking", "qa", 46_500_000, BALANCE)
    # No images, no calibration usage. Neither remainder can extend the transfer.
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", "more", 1, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "checking", "other", 1, BALANCE)
    assert guard.reserve_unit_checked(db, "visual", "pictures", 20_000_000, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "visual", "extra", 1, BALANCE)


def test_declined_or_duplicate_unit_request_does_not_switch_the_ledger(db):
    prior(db)
    assert not guard.reserve_unit_checked(db, "checking", IDENTIFIER, 1, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", "new", 1, BUFFERED)
    assert trial.reserve(db, "calibration", "still-legacy", 500_001, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", "new", 1, BALANCE)
    assert guard.reserve_checked(db, "calibration", "legacy", 9_499_999, BALANCE)
    assert not db.execute("SELECT 1 FROM costs WHERE id='new'").fetchone()


def test_other_brokers_cannot_reuse_transferred_funds_or_borrow_unit_limits():
    uri = "file:unit_guard?mode=memory&cache=shared"
    first = sqlite3.connect(uri, uri=True)
    second = sqlite3.connect(uri, uri=True)
    try:
        first.execute("CREATE TABLE costs (id TEXT PRIMARY KEY, stage TEXT, reserved INTEGER, result TEXT)")
        assert guard.reserve_unit_checked(first, "writing", "unit", 1, BALANCE)
        assert not trial.reserve(second, "writing", "unit", 1, BALANCE)
        assert not guard.reserve_checked(second, "writing", "unit", 1, BALANCE)
        with pytest.raises(ValueError, match="unit"):
            trial.reserve(second, "calibration", "old-broker", 500_001, BALANCE)
        assert guard.reserve_checked(second, "calibration", "within-both", 500_000, BALANCE)
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_checked(second, "calibration", "extra", 1, BALANCE)
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_checked(second, "writing", "old-limit", trial.CAPS["writing"], BALANCE)
        assert guard.reserve_unit_checked(first, "writing", "new-limit", trial.CAPS["writing"], BALANCE)
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_checked(second, "visual", "other-stage", 1, BALANCE)
    finally:
        first.close()
        second.close()


def test_unit_reservations_still_require_intact_receipts_and_promotional_funds(db):
    prior(db)
    assert guard.reserve_unit_checked(db, "visual", "unit", 1, BUFFERED + 1)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "checking", "another", 1, BUFFERED + 1)
    with db:
        db.execute("UPDATE costs SET result='{}' WHERE id=?", (IDENTIFIER,))
    with pytest.raises(ValueError, match="receipt changed"):
        guard.reserve_unit_checked(db, "checking", "another", 1, BALANCE)


@pytest.mark.parametrize("change", ["DELETE FROM trial_allocation", "UPDATE trial_allocation SET profile='unknown'"])
def test_unrecognized_allocation_cannot_reopen_calibration(db, change):
    assert guard.reserve_unit_checked(db, "writing", "first", 1, BALANCE)
    with db:
        db.execute(change)
    for reserve in (trial.reserve, guard.reserve_checked, guard.reserve_unit_checked):
        with pytest.raises(ValueError, match="Unknown trial allocation"):
            reserve(db, "calibration", "next", 1, BALANCE)
    assert db.execute("SELECT id FROM costs").fetchall() == [("first",)]
