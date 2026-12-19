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


GARDEN_ID = IDENTIFIER.replace("pack-test", "pack-AU19")
GARDEN = {**RESPONSE, "case": "pack-AU19"}
# 96 regular inputs, 3 short writes, 2 long writes and 20 output tokens
# cost 409.5 microdollars at full price. 125% is 511.875, rounded up.
GARDEN_BUFFERED = 512


def garden(db, data=GARDEN, key=GARDEN_ID, hold=1_000):
    assert guard.reserve_unit_checked(db, "checking", key, hold, BALANCE)
    with db:
        db.execute("UPDATE costs SET result=? WHERE id=?", (json.dumps(data), key))


def test_unit_buffer_is_explicit_persistent_exact_and_preserves_existing_receipts(db):
    prior(db)
    garden(db)
    garden(db, {**GARDEN, "case": "pack-AU19-extra"}, GARDEN_ID.replace("AU19", "AU19-extra"))
    assert guard.reserve_unit_checked(db, "visual", "pending", 17, BALANCE)
    before = db.execute("SELECT * FROM costs ORDER BY id").fetchall()
    original = db.execute("SELECT * FROM package_settlements ORDER BY id").fetchall()
    assert len(original) == 3
    assert guard.exposure(db)["checking"] == 3 * BUFFERED
    guard.authorize_unit_buffer(db)
    guard.authorize_unit_buffer(db)
    assert db.execute("SELECT * FROM costs ORDER BY id").fetchall() == before
    assert db.execute("SELECT * FROM package_settlements ORDER BY id").fetchall() == original
    db.execute("PRAGMA query_only=ON")
    assert guard.exposure(db)["checking"] == 2 * BUFFERED + GARDEN_BUFFERED
    assert guard.exposure(db)["visual"] == 17


@pytest.mark.parametrize("change", [
    {"status": "incomplete"}, {"usage": None}, {"input": 999}, {"output": ""},
    {"status": "failed"}, {"service_tier": "priority"}, {"error": "timeout"},
])
def test_unit_buffer_cannot_reduce_incomplete_unverified_or_pending_holds(db, change):
    garden(db)
    guard.authorize_unit_buffer(db)
    other = "b" * 64
    garden(db, {**GARDEN, "prompt_sha256": other, **change}, GARDEN_ID[:-64] + other)
    assert guard.reserve_unit_checked(db, "checking", "pending", 20, BALANCE)
    assert guard.exposure(db)["checking"] == GARDEN_BUFFERED + 1_000 + 20


def test_authorization_requires_original_unit_transfer_and_preserves_grant_limit(db):
    with pytest.raises(ValueError, match="unit allocation"):
        guard.authorize_unit_buffer(db)
    garden(db)
    guard.authorize_unit_buffer(db)
    assert not guard.reserve_unit_checked(db, "checking", GARDEN_ID, 1_000, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "checking", "new", 100, GARDEN_BUFFERED + 99)
    assert guard.reserve_unit_checked(db, "checking", "new", 100, GARDEN_BUFFERED + 100)
    assert guard.reserve_unit_checked(db, "checking", "remaining", CAP + 9_500_000 - GARDEN_BUFFERED - 100, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", "over", trial.CAPS["writing"] + 1, BALANCE)


def test_second_broker_sees_full_hold_until_new_response_is_verified():
    uri = "file:unit_buffer_guard?mode=memory&cache=shared"
    first = sqlite3.connect(uri, uri=True)
    second = sqlite3.connect(uri, uri=True)
    try:
        first.execute("CREATE TABLE costs (id TEXT PRIMARY KEY, stage TEXT, reserved INTEGER, result TEXT)")
        garden(first)
        guard.authorize_unit_buffer(first)
        digest = "c" * 64
        key = GARDEN_ID[:-64] + digest
        limit = GARDEN_BUFFERED + 1_000
        assert guard.reserve_unit_checked(second, "checking", key, 1_000, limit)
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_unit_checked(first, "checking", "next", 1, limit)
        with second:
            raw = json.dumps({**GARDEN, "prompt_sha256": digest})
            second.execute("UPDATE costs SET result=? WHERE id=?", (raw, key))
        assert guard.exposure(first)["checking"] == GARDEN_BUFFERED * 2
        assert guard.reserve_unit_checked(first, "checking", "next", 1_000 - GARDEN_BUFFERED, limit)
        assert second.execute("SELECT liability FROM package_settlements WHERE id=?", (key,)).fetchone() == (BUFFERED,)
        assert guard.exposure(second)["checking"] == limit
    finally:
        first.close()
        second.close()


@pytest.mark.parametrize("sql", [
    "UPDATE costs SET result='{}' WHERE id=?", "DELETE FROM costs WHERE id=?",
    "UPDATE package_settlements SET liability=512 WHERE id=?",
    "UPDATE package_settlements SET result_digest='changed' WHERE id=?",
])
def test_newly_settled_receipt_is_frozen_at_authorization(db, sql):
    garden(db)
    guard.authorize_unit_buffer(db)
    with db:
        db.execute(sql, (GARDEN_ID,))
    with pytest.raises(ValueError, match="settled"):
        guard.reserve_unit_checked(db, "checking", "next", 1, BALANCE)


def test_changed_receipt_denies_buffer_activation_atomically(db):
    garden(db)
    assert guard.reserve_unit_checked(db, "checking", "another", 10, BALANCE)
    with db:
        db.execute("UPDATE costs SET result='{}' WHERE id=?", (GARDEN_ID,))
    with pytest.raises(ValueError, match="settled"):
        guard.authorize_unit_buffer(db)
    assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_unit_buffer'").fetchone()


@pytest.mark.parametrize("sql", [
    "DELETE FROM trial_unit_buffer", "UPDATE trial_unit_buffer SET profile='unknown'",
    "DELETE FROM trial_allocation",
])
def test_unit_buffer_marker_requires_known_policy_and_unit_allocation(db, sql):
    garden(db)
    guard.authorize_unit_buffer(db)
    with db:
        db.execute(sql)
    with pytest.raises(ValueError, match="Unknown trial"):
        guard.exposure(db)
    with pytest.raises(ValueError, match="Unknown trial"):
        guard.authorize_unit_buffer(db)


# The earlier package cohort has its own explicit opt-in. All test receipts
# below are synthetic, including their prompt IDs and reported token counts.
FIELD = "writing/gpt-6.2-astra/pack-Field19/" + "f" * 64
PREVIOUS = IDENTIFIER.replace("pack-test", "pack-G5")[:-64]
EARLIER = BUFFERED + 80_000
EARLIER_ADJUSTED = (EARLIER * 5 + 7) // 8


def earlier(db, count=429, extra=20_000):
    garden(db)
    rows = []
    for number in range(count):
        digest = f"{number:064x}"
        data = deepcopy(RESPONSE)
        data.update(case="pack-G5", prompt_sha256=digest, input=101 + extra)
        data["usage"].update(input_tokens=101 + extra, total_tokens=121 + extra)
        rows.append((PREVIOUS + digest, "checking", 100_000, json.dumps(data)))
    with db:
        db.executemany("INSERT INTO costs(id,stage,reserved,result) VALUES (?,?,?,?)", rows)
    guard.authorize_unit_buffer(db)


def freeze(db):
    earlier(db)
    digest = guard.prior_package_digest(db)
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    return digest


def test_prior_package_review_is_explicit_idempotent_and_read_only(db):
    earlier(db)
    with db:
        db.execute("INSERT INTO costs VALUES (?,?,?,NULL)", (PREVIOUS + "b" * 64, "checking", 9_000))
        db.execute("INSERT INTO costs VALUES (?,?,?,?)", (PREVIOUS + "c" * 64, "checking", 8_000, "{}"))
    before = db.execute("SELECT * FROM costs ORDER BY id").fetchall()
    settlements = db.execute("SELECT * FROM package_settlements ORDER BY id").fetchall()
    db.execute("PRAGMA query_only=ON")
    digest = guard.prior_package_digest(db)
    assert guard.exposure(db)["checking"] == EARLIER * 429 + GARDEN_BUFFERED + 17_000
    db.execute("PRAGMA query_only=OFF")
    with pytest.raises(ValueError, match="fingerprint"):
        guard.authorize_prior_package_buffer(db, expected_digest="0" * 64)
    assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_prior_buffer'").fetchone()
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    assert guard.exposure(db)["checking"] == EARLIER_ADJUSTED * 429 + GARDEN_BUFFERED + 17_000
    assert db.execute("SELECT * FROM costs ORDER BY id").fetchall() == before
    assert db.execute("SELECT * FROM package_settlements ORDER BY id").fetchall() == settlements
    # A receipt that arrives after the snapshot keeps 2x, even for the garden.
    with db:
        data = dict(RESPONSE, case="pack-G5", prompt_sha256="b" * 64)
        db.execute("UPDATE costs SET result=? WHERE id=?", (json.dumps(data), PREVIOUS + "b" * 64))
    garden(db, dict(GARDEN, prompt_sha256="d" * 64), GARDEN_ID[:-64] + "d" * 64)
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    assert guard.exposure(db)["checking"] == EARLIER_ADJUSTED * 429 + GARDEN_BUFFERED + 8_000 + 2 * BUFFERED


@pytest.mark.parametrize("count", [428, 430])
def test_prior_cohort_requires_exactly_429_previously_verified_receipts(db, count):
    earlier(db, count)
    with pytest.raises(ValueError, match="unexpected"):
        guard.prior_package_digest(db)


def test_prior_approval_is_atomic_when_a_hold_changes_after_review(db):
    earlier(db)
    digest = guard.prior_package_digest(db)
    with db:
        db.execute("UPDATE costs SET reserved=90000 WHERE id=?", (PREVIOUS + "0" * 64,))
    with pytest.raises(ValueError, match="fingerprint"):
        guard.authorize_prior_package_buffer(db, expected_digest=digest)
    assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_prior_buffer'").fetchone()


@pytest.mark.parametrize("sql", [
    "UPDATE costs SET reserved=1 WHERE id LIKE '%pack-G5%'",
    "UPDATE costs SET result='{}' WHERE id LIKE '%pack-G5%'",
    "DELETE FROM costs WHERE id LIKE '%pack-G5%'",
    "UPDATE package_settlements SET liability=1 WHERE id LIKE '%pack-G5%'",
    "DELETE FROM package_settlements WHERE id LIKE '%pack-G5%'",
    "DELETE FROM trial_unit_buffer", "DELETE FROM trial_prior_buffer",
    "UPDATE trial_prior_buffer SET ids='[]'", "UPDATE trial_prior_buffer SET digest='changed'",
    "UPDATE trial_prior_buffer SET profile='changed'", "UPDATE trial_prior_buffer SET ids='{}'",
])
def test_damaged_prior_evidence_blocks_the_next_dispatch(db, sql):
    digest = freeze(db)
    with db:
        db.execute(sql)
    with pytest.raises(ValueError):
        guard.reserve_unit_checked(db, "writing", FIELD, 1, BALANCE)
    with pytest.raises(ValueError):
        guard.authorize_prior_package_buffer(db, expected_digest=digest)
    assert db.execute("SELECT 1 FROM costs WHERE id=?", (FIELD,)).fetchone() is None


def test_field_requires_separate_approval_before_the_first_field_hold(db):
    earlier(db)
    digest = guard.prior_package_digest(db)
    with pytest.raises(ValueError, match="approved"):
        guard.authorize_field_transfer(db, expected_digest=digest)
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    with pytest.raises(ValueError, match="approved"):
        guard.authorize_field_transfer(db, expected_digest="wrong")
    assert guard.reserve_unit_checked(db, "writing", FIELD, 500, BALANCE)
    with pytest.raises(ValueError, match="retroactively"):
        guard.authorize_field_transfer(db, expected_digest=digest)
    assert guard.field_transfer_used(db) == 0


def field_ready(db):
    digest = freeze(db)
    # Previous writing holds already use the entire shared calibration transfer.
    assert guard.reserve_unit_checked(db, "writing", "older", trial.CAPS["writing"] + 9_500_000, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", FIELD, 1, BALANCE)
    guard.authorize_field_transfer(db, expected_digest=digest)
    return digest


def test_field_transfer_is_dynamic_case_specific_and_never_expands_grant(db):
    digest = field_ready(db)
    baseline = guard.exposure(db)
    assert guard.field_transfer_used(db) == 0
    for key in ("other", FIELD.replace("Field19", "Field190"), FIELD[:-1], FIELD.replace("astra", "sol")):
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_unit_checked(db, "writing", key, 1, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", FIELD, 12_000_001, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", FIELD, 12_000_000, sum(baseline.values()) + 11_999_999)
    assert guard.reserve_unit_checked(db, "writing", FIELD, 12_000_000, BALANCE)
    guard.authorize_field_transfer(db, expected_digest=digest)
    assert guard.field_transfer_used(db) == 12_000_000
    assert guard.exposure(db)["writing"] == baseline["writing"] + 12_000_000
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "checking", "conflict", CAP - baseline["checking"] - 11_999_999, BALANCE)
    with db:
        data = dict(RESPONSE, case="pack-Field19", model="gpt-6.2-astra", resolved_model="gpt-6.2-astra",
                    prompt_sha256="f" * 64)
        db.execute("UPDATE costs SET result=? WHERE id=?", (json.dumps(data), FIELD))
    # Fresh Astra receipts keep 2x, and unused transfer immediately returns to checking.
    assert guard.field_transfer_used(db) == BUFFERED * 4
    assert guard.reserve_unit_checked(db, "checking", "conflict", CAP - baseline["checking"] - BUFFERED * 4, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "checking", "one-too-many", 1, BALANCE)


def test_existing_checking_holds_cannot_be_spent_twice(db):
    field_ready(db)
    assert guard.reserve_unit_checked(db, "checking", "other", CAP - guard.exposure(db)["checking"] - 400, BALANCE)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", FIELD, 401, BALANCE)
    assert guard.reserve_unit_checked(db, "writing", FIELD, 400, BALANCE)
    assert guard.field_transfer_used(db) == 400


def test_field_cannot_borrow_more_than_actual_prior_checking_release(db):
    earlier(db, extra=0)
    digest = guard.prior_package_digest(db)
    guard.authorize_prior_package_buffer(db, expected_digest=digest)
    guard.authorize_field_transfer(db, expected_digest=digest)
    assert guard.reserve_unit_checked(db, "writing", "older", trial.CAPS["writing"] + 9_500_000, BALANCE)
    released = 429 * (BUFFERED - GARDEN_BUFFERED)
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_unit_checked(db, "writing", FIELD, released + 1, BALANCE)
    assert guard.reserve_unit_checked(db, "writing", FIELD, released, BALANCE)
    assert guard.field_transfer_used(db) == released


@pytest.mark.parametrize("sql", [
    "DELETE FROM trial_field_transfer", "UPDATE trial_field_transfer SET digest='changed'",
    "UPDATE trial_field_transfer SET profile='changed'", "DROP TABLE trial_prior_buffer",
])
def test_field_marker_is_bound_to_previous_approval(db, sql):
    field_ready(db)
    with db:
        db.execute(sql)
    with pytest.raises(ValueError, match="field transfer"):
        guard.reserve_unit_checked(db, "writing", FIELD, 1, BALANCE)


CHECK = "checking/gpt-6.2-sol/pack-Field19/" + "d" * 64


def test_retest_uses_only_needed_visual_headroom_across_both_stages(db):
    field_ready(db)
    assert guard.reserve_field_retest(db, "writing", FIELD, 12_000_000, BALANCE)
    assert guard.field_visual_used(db) == 0
    left = CAP - guard.exposure(db)["checking"] - 12_000_000
    assert guard.reserve_field_retest(db, "checking", CHECK, left + 2_000_000, BALANCE)
    assert guard.field_visual_used(db) == 2_000_000
    assert guard.reserve_field_retest(db, "writing", FIELD[:-1] + "a", 4_000_000, BALANCE)
    assert guard.field_visual_used(db) == 6_000_000
    assert not guard.reserve_field_retest(db, "writing", FIELD, 1, BALANCE)
    for stage, key in (("writing", FIELD), ("checking", CHECK)):
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_field_retest(db, stage, key[:-1] + "b", 1, BALANCE)


def test_field_retest_requires_identity_and_preserves_unverified_holds(db):
    with pytest.raises(ValueError, match="verified field transfer"):
        guard.reserve_field_retest(db, "writing", FIELD, 1, BALANCE)
    field_ready(db)
    assert guard.reserve_unit_checked(db, "visual", "image-pending", 19_999_950, BALANCE)
    before = sum(guard.exposure(db).values())
    for stage, key in (("visual", FIELD), ("checking", FIELD), ("writing", CHECK),
                       ("writing", FIELD.replace("Field19", "AU19")), ("checking", CHECK + "x")):
        with pytest.raises(ValueError, match="approved"):
            guard.reserve_field_retest(db, stage, key, 1, BALANCE)
    for amount, balance in ((12_000_051, BALANCE), (12_000_050, before + 12_000_049)):
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_field_retest(db, "writing", FIELD, amount, balance)
    assert guard.reserve_field_retest(db, "writing", FIELD, 12_000_050, BALANCE)
    assert guard.field_visual_used(db) == 50
    assert guard.exposure(db)["visual"] == 19_999_950


def _field_receipt(stage, n):
    model = {"writing": "gpt-6.2-astra", "checking": "gpt-6.2-sol", "visual": "gpt-6.3-astra"}[stage]
    digest = f"{n:064x}"
    key = f"{stage}/{model}/pack-Field19/{digest}"
    raw = json.dumps({**RESPONSE, "case": "pack-Field19", "model": model,
                      "resolved_model": model, "prompt_sha256": digest})
    return key, stage, 10_000, raw


def _reviewed_field(db, monkeypatch):
    """Build the synthetic equivalent of the 201 reviewed calls plus one unknown hold."""
    import hashlib

    field_ready(db)
    rows = [_field_receipt(stage, n + 1) for n, stage in enumerate(
        ["visual"] + ["writing"] * 112 + ["checking"] * 87 + ["writing"])]
    assert len(rows) == guard._RETEST_COUNT == 201
    receipts = sorted((key, stage, hold, hashlib.sha256(raw.encode()).hexdigest(),
                       BUFFERED if stage == "checking" else BUFFERED * 4)
                      for key, stage, hold, raw in rows)
    expected = hashlib.sha256(json.dumps(receipts, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setattr(guard, "_RETEST_DIGEST", expected)
    with db:
        db.executemany("INSERT INTO costs VALUES (?,?,?,?)", rows[:-1])
        db.execute("INSERT INTO costs VALUES (?,?,?,?)", (FIELD, "writing", 44_000, '{"http_status":503}'))
        guard._exposure(db, record=True)
        # The latest completed response may not have a settlement yet.
        db.execute("INSERT INTO costs VALUES (?,?,?,?)", rows[-1])
    return rows, receipts


def _activated(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='trial_retest_buffer'").fetchone())


def test_conditional_buffer_exact_boundary_and_no_reuse_for_new_responses(db, monkeypatch):
    rows, receipts = _reviewed_field(db, monkeypatch)
    before = guard.exposure(db)
    extra = 18_000_000 - 44_000 - 113 * 4 * BUFFERED
    later, _, hold, raw = _field_receipt("checking", 0)  # sorts before the reviewed checks
    assert guard.reserve_field_retest(db, "checking", later, hold, BALANCE)
    with db:
        db.execute("UPDATE costs SET result=? WHERE id=?", (raw, later))
    assert guard.reserve_field_retest(db, "writing", FIELD[:-1] + "1", extra, BALANCE)
    assert guard.field_visual_used(db) == 6_000_000
    assert not guard.reserve_field_retest(db, "writing", FIELD, 1, BALANCE)
    assert not _activated(db)
    for ordinary in (guard.reserve_checked, guard.reserve_unit_checked):
        with pytest.raises(ValueError, match="exhausted"):
            ordinary(db, "writing", FIELD[:-1] + "2", 1, BALANCE)
        assert not _activated(db)

    fresh, _, hold, raw = _field_receipt("writing", 0)
    assert guard.reserve_field_retest(db, "writing", fresh, hold, BALANCE)
    assert _activated(db)
    assert guard._reviewed_field_ids(db) == {row[0] for row in rows}
    after = guard.exposure(db)
    # Only the frozen 201 change. A later completed check costs 2x. A new
    # unanswered request and the original HTTP 503 retain their maximum holds.
    for stage in ("writing", "checking", "visual"):
        saved = sum(cost - (5 * cost + 7) // 8 for _, kind, _, _, cost in receipts if kind == stage)
        added = {"writing": extra + hold, "checking": BUFFERED, "visual": 0}[stage]
        assert after[stage] == before[stage] - saved + added
    assert guard.field_transfer_used(db) == 12_000_000
    assert 0 < guard.field_visual_used(db) < 6_000_000
    with db:
        db.execute("UPDATE costs SET result=? WHERE id=?", (raw, fresh))
    assert guard.exposure(db)["writing"] == after["writing"] - hold + 4 * BUFFERED
    assert guard.reserve_field_retest(db, "checking", CHECK, 1, BALANCE)
    assert db.execute("SELECT liability FROM package_settlements WHERE id=?", (fresh,)).fetchone() == (4 * BUFFERED,)
    assert all(db.execute("SELECT * FROM costs WHERE id=?", (row[0],)).fetchone() == row for row in rows)


def test_conditional_buffer_commits_only_with_a_fitting_retest(db, monkeypatch):
    rows, _ = _reviewed_field(db, monkeypatch)
    before = guard.exposure(db)
    maximum = 18_000_000 - 44_000 - 113 * ((5 * 4 * BUFFERED + 7) // 8)
    key = FIELD[:-1] + "8"
    for amount, available in ((maximum + 1, 5 * BALANCE), (maximum, 1)):
        with pytest.raises(ValueError, match="exhausted"):
            guard.reserve_field_retest(db, "writing", key, amount, available)
        assert not _activated(db)
        assert not db.execute("SELECT 1 FROM costs WHERE id=?", (key,)).fetchone()
        assert not db.execute("SELECT 1 FROM package_settlements WHERE id=?", (rows[-1][0],)).fetchone()
        assert guard.exposure(db) == before
    assert guard.reserve_field_retest(db, "writing", key, maximum, BALANCE)
    assert _activated(db) and guard.field_visual_used(db) == 6_000_000
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_field_retest(db, "writing", key[:-1] + "9", 1, 5 * BALANCE)


@pytest.mark.parametrize("change", [
    "UPDATE costs SET reserved=reserved+1 WHERE id=?",
    "UPDATE costs SET result=result||' ' WHERE id=?",
    "DELETE FROM costs WHERE id=?",
])
def test_conditional_buffer_requires_the_exact_reviewed_tail(db, monkeypatch, change):
    rows, _ = _reviewed_field(db, monkeypatch)
    with db:
        db.execute(change, (rows[-1][0],))
        db.execute("INSERT INTO costs VALUES (?,?,?,?)", _field_receipt("writing", 202))
    with pytest.raises(ValueError, match="exhausted"):
        guard.reserve_field_retest(db, "writing", FIELD[:-1] + "3", 17_650_000, BALANCE)
    assert not _activated(db)


@pytest.mark.parametrize("change", [
    "UPDATE trial_retest_buffer SET digest='other'", "DELETE FROM trial_retest_buffer",
    "UPDATE costs SET reserved=1 WHERE id LIKE 'visual/%/pack-Field19/%'",
    "DELETE FROM package_settlements WHERE id LIKE 'visual/%/pack-Field19/%'",
])
def test_conditional_buffer_revalidates_snapshot_after_activation(db, monkeypatch, change):
    _reviewed_field(db, monkeypatch)
    assert guard.reserve_field_retest(db, "writing", FIELD[:-1] + "5", 17_650_000, BALANCE)
    with db:
        db.execute(change)
    with pytest.raises(ValueError, match="field retest"):
        guard.exposure(db)
    with pytest.raises(ValueError, match="field retest"):
        guard.reserve_field_retest(db, "checking", CHECK, 1, BALANCE)
