"""Conservative exposure for the synthetic, standard-tier, text-only package trial.

The original ledger retains every maximum reservation. Only completed package
responses with a consistent provider receipt can replace a hold in the exposure
calculation. Keep twice the uncached price including cache write premiums
by default. A separate opt-in can freeze the 125% garden policy and extend it
to an explicitly reviewed snapshot of prior package responses.
Verify the linked project and promotional balance before running a trial.
Never infer an account balance from this local spending limit.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3

from scripts.ab_model_trial import CAPS, UNIT_ALLOCATION, unit_allocation_active
from src.lms_agents.config.pricing import llm_price_per_mtok

# One shared transfer from calibration for the five-day unit, in microdollars.
# A table-based lesson may need no image jobs. Only the transferred amount
# can follow the unit's actual mix of writing, visual and independent review.
_UNIT_TRANSFER = 9_500_000
_UNIT_CASE = "pack-AU19"
_BUFFER_PROFILE = f"{_UNIT_CASE}-125pct-v1"
_PRIOR_PROFILE = "prior-packages-125pct-v1"
_PRIOR_CASES = {"pack-G5", "pack-T5", "pack-R5", "pack-L22", "pack-B8", "pack-PS19"}
_PRIOR_COUNT = 429
_FIELD_PROFILE = "pack-Field19-writing-v1"
# This digest covers only the original 201 verified playground receipts, including
# the last completed response awaiting settlement. Never learn it from a live run.
_RETEST_COUNT = 201
_RETEST_DIGEST = "930fbfc4e434dd2a260f1e29192ebb10f672a45f8f9c40758cfe6436def2fada"
_RETEST_PROFILE = "pack-Field19-125pct-v1"
_FIELD_LIMIT = 12_000_000
_FIELD_VISUAL_LIMIT = 6_000_000
_FIELD_CHECK = re.compile(r"checking/gpt-6\.2-sol/pack-Field19/[a-f0-9]{64}")
_FIELD_WRITE = re.compile(r"writing/gpt-6\.2-astra/pack-Field19/[a-f0-9]{64}")

# The package broker uses standard text pricing, no tools or service-tier premium.
# A change to the price table requires an explicit review of historical costs.
_RATES = {"gpt-6.2-astra": (8, 40), "gpt-6.3-astra": (8, 40), "gpt-6.2-sol": (2, 10)}


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Missing or invalid token count")
    return value


def _charge(key, stage, result):
    """Return buffered microdollars, or None to keep a request's entire hold."""
    if not result or "/pack-" not in key:
        return None
    try:
        data = json.loads(result)
        model, case, digest = data["model"], data["case"], data["prompt_sha256"]
        if (data["status"] != "completed" or data.get("error") or data.get("http_status")
                or not isinstance(data["output"], str) or not data["output"].strip()
                or data.get("service_tier", "default") != "default"
                or model not in _RATES or llm_price_per_mtok(model) != _RATES[model]
                or not re.fullmatch(re.escape(model) + r"(?:-\d{4}-\d{2}-\d{2})?", data["resolved_model"])
                or not re.fullmatch(r"pack-[\w.-]+", case) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or key != f"{stage}/{model}/{case}/{digest}"):
            return None

        usage = data["usage"]
        details = usage["input_tokens_details"]
        ttl = details["cache_write_tokens_details"]
        incoming = _count(usage["input_tokens"])
        outgoing = _count(usage["output_tokens"])
        cached = _count(details["cached_tokens"])
        writes = _count(details["cache_write_tokens"])
        long = _count(ttl["ttl_12h_tokens"])
        reasoning = _count(usage["output_tokens_details"]["reasoning_tokens"])
        if (not 0 < incoming <= 272_000 or not outgoing or reasoning > outgoing
                or incoming + outgoing != _count(usage["total_tokens"])
                or cached + writes > incoming or long + _count(ttl["ttl_30m_tokens"]) != writes
                or (incoming, outgoing, cached, writes, long, reasoning) != tuple(
                    _count(data[k]) for k in ("input", "output_tokens", "cached", "writes", "long_writes", "reasoning"))):
            return None

        # Provider input includes cache reads and writes. Price reads as ordinary
        # input, 30-minute writes at 1.25x and 12-hour writes at 2.5x. Output
        # already includes reasoning. Round the doubled total up to a microdollar.
        price_in, price_out = _RATES[model]
        quarters = (4 * incoming + (writes - long) + 6 * long) * price_in + 4 * outgoing * price_out
        return (quarters + 1) // 2
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def _unit_buffer_active(db: sqlite3.Connection) -> bool:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_unit_buffer'").fetchone():
        return False
    if (not unit_allocation_active(db)
            or [row[0] for row in db.execute("SELECT profile FROM trial_unit_buffer")] != [_BUFFER_PROFILE]):
        raise ValueError("Unknown trial buffer. Review the unit allocation and ledger.")
    return True


def authorize_unit_buffer(db: sqlite3.Connection) -> None:
    """Persist the approved garden-unit policy. Never rewrite a reservation or an existing receipt."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not unit_allocation_active(db):
            raise ValueError("The garden trial requires the existing unit allocation.")
        # Freeze all verified results, including the final response since the last
        # reservation. A changed receipt must roll back the whole opt-in.
        _exposure(db, record=True)
        if not _unit_buffer_active(db):
            db.execute("CREATE TABLE trial_unit_buffer (profile TEXT PRIMARY KEY NOT NULL)")
            db.execute("INSERT INTO trial_unit_buffer(profile) VALUES (?)", (_BUFFER_PROFILE,))


def _package_snapshot(db, membership=None):
    """Bind IDs, original holds, receipt hashes and immutable 2x liabilities together."""
    records = []
    prior_count = 0
    selected = set(membership) if membership is not None else None
    for row in db.execute("""SELECT c.id, c.stage, c.reserved, p.result_digest, p.liability
                             FROM costs c JOIN package_settlements p ON c.id=p.id ORDER BY c.id"""):
        key = row[0]
        if selected is not None and key not in selected:
            continue
        parts = key.split("/") if isinstance(key, str) else []
        if len(parts) != 4:
            raise ValueError("Invalid settled package ID")
        if parts[2] in _PRIOR_CASES:
            prior_count += 1
        elif parts[2] != _UNIT_CASE:
            continue
        records.append(tuple(row))
    ids = [r[0] for r in records]
    if prior_count != _PRIOR_COUNT or (membership is not None and ids != membership):
        raise ValueError("Missing or unexpected prior package receipts")
    digest = hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()
    return digest, ids


def _prior_buffer(db, unit_buffer):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_prior_buffer'").fetchone():
        return None
    marker = db.execute("SELECT profile, digest, ids FROM trial_prior_buffer").fetchall()
    if not unit_buffer or len(marker) != 1 or marker[0][0] != _PRIOR_PROFILE:
        raise ValueError("Unknown prior package buffer. Review the ledger.")
    _, expected, raw = marker[0]
    ids = json.loads(raw) if isinstance(raw, str) else None
    if not isinstance(ids, list) or not all(isinstance(k, str) for k in ids):
        raise ValueError("Invalid prior package receipt list")
    digest, _ = _package_snapshot(db, ids)
    if digest != expected:
        raise ValueError("A frozen prior package receipt changed. Review the ledger.")
    return digest, set(ids)


def prior_package_digest(db: sqlite3.Connection) -> str:
    """Read-only fingerprint for independent review before authorizing the one-time extension."""
    if not _unit_buffer_active(db):
        raise ValueError("The prior package buffer requires the original garden unit buffer.")
    # Validate every receipt against raw results, including any not in the snapshot.
    exposure(db)
    frozen = _prior_buffer(db, True)
    return frozen[0] if frozen else _package_snapshot(db)[0]


def authorize_prior_package_buffer(db: sqlite3.Connection, *, expected_digest: str) -> None:
    """Freeze previously settled calls only. All subsequent calls keep the default 2x buffer."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not isinstance(expected_digest, str) or expected_digest != prior_package_digest(db):
            raise ValueError("Prior package review fingerprint mismatch")
        if _prior_buffer(db, True):
            return
        _, ids = _package_snapshot(db)
        db.execute("""CREATE TABLE trial_prior_buffer (
                   profile TEXT PRIMARY KEY NOT NULL, digest TEXT NOT NULL, ids TEXT NOT NULL)""")
        db.execute("INSERT INTO trial_prior_buffer VALUES (?, ?, ?)",
                   (_PRIOR_PROFILE, expected_digest, json.dumps(ids)))


def _field_enabled(db, frozen):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_field_transfer'").fetchone():
        return False
    rows = db.execute("SELECT profile, digest FROM trial_field_transfer").fetchall()
    if not frozen or len(rows) != 1 or tuple(rows[0]) != (_FIELD_PROFILE, frozen[0]):
        raise ValueError("Unknown field transfer or missing prior receipt approval")
    return True


def authorize_field_transfer(db: sqlite3.Connection, *, expected_digest: str) -> None:
    """Allow only new Field19 writing to borrow up to $12 of released prior checking exposure."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        frozen = _prior_buffer(db, _unit_buffer_active(db))
        if not frozen or expected_digest != frozen[0]:
            raise ValueError("Field transfer requires the approved prior receipt fingerprint")
        exposure(db)
        if _field_enabled(db, frozen):
            return
        if db.execute("SELECT 1 FROM costs WHERE id LIKE '%/pack-Field19/%'").fetchone():
            raise ValueError("Cannot retroactively transfer funds to existing field reservations")
        db.execute("CREATE TABLE trial_field_transfer (profile TEXT PRIMARY KEY NOT NULL, digest TEXT NOT NULL)")
        db.execute("INSERT INTO trial_field_transfer VALUES (?, ?)", (_FIELD_PROFILE, expected_digest))


def _field_amount(used, field_writing, released):
    # Never spend the same headroom twice. Only subtract from genuinely unused
    # checking capacity. The shared $9.50 transfer is accounted for separately.
    return min(field_writing, released, _FIELD_LIMIT,
               max(0, used["writing"] - CAPS["writing"]),
               max(0, CAPS["checking"] - used["checking"]))


def _reviewed_field_ids(db):
    """Append order finds candidates only. Authenticate every ID, hold and receipt before use."""
    candidates = db.execute(
        """SELECT c.id, c.stage, c.reserved, p.result_digest, p.liability
           FROM package_settlements p JOIN costs c ON c.id=p.id
           WHERE c.id GLOB '*/pack-Field19/*' ORDER BY p.rowid LIMIT ?""", (_RETEST_COUNT,))
    rows = sorted(tuple(row) for row in candidates)
    digest = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
    if len(rows) != _RETEST_COUNT or digest != _RETEST_DIGEST:
        return frozenset()
    return frozenset(row[0] for row in rows)


def _retest_buffer(db, field_enabled):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_retest_buffer'").fetchone():
        return frozenset()
    marker = db.execute("SELECT profile, digest FROM trial_retest_buffer").fetchall()
    if not field_enabled or [tuple(row) for row in marker] != [(_RETEST_PROFILE, _RETEST_DIGEST)]:
        raise ValueError("Invalid field retest approval")
    ids = _reviewed_field_ids(db)
    if not ids:
        raise ValueError("The reviewed field retest snapshot changed")
    return ids


def _exposure(db, *, record, allow_retest_buffer=True):
    totals = dict.fromkeys(CAPS, 0)
    unit_buffer = _unit_buffer_active(db)
    frozen = _prior_buffer(db, unit_buffer)
    field_enabled = _field_enabled(db, frozen)
    reviewed = _retest_buffer(db, field_enabled)
    field_writing = released = 0
    receipts = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='package_settlements'").fetchone():
        receipts = {key: (digest, liability) for key, digest, liability in
                    db.execute("SELECT id, result_digest, liability FROM package_settlements")}
    for key, stage, held, raw in db.execute("SELECT id, stage, reserved, result FROM costs"):
        if not isinstance(key, str) or stage not in CAPS or type(held) is not int or held <= 0:
            raise ValueError("Invalid reservation in trial ledger")
        charge = _charge(key, stage, raw) if isinstance(raw, str) else None
        receipt = (hashlib.sha256(raw.encode()).hexdigest(), charge) if charge is not None else None
        previous = receipts.pop(key, None)
        if previous is not None and previous != receipt:
            raise ValueError("A previously settled package receipt changed. Review the ledger.")
        if record and receipt and not previous:
            db.execute("INSERT INTO package_settlements(id, result_digest, liability) VALUES (?, ?, ?)",
                       (key, *receipt))
        # Keep the receipt's original 2x liability immutable. _charge verifies
        # the exact stage/model/case/digest key before any adjustment. Use 5/8
        # of that 2x amount for a 125% hold, rounding each response upward.
        earlier = key in frozen[1] if frozen else (charge is not None and key.split("/")[2] == _UNIT_CASE)
        if unit_buffer and charge is not None and (earlier or (allow_retest_buffer and key in reviewed)):
            adjusted = (5 * charge + 7) // 8
            if field_enabled and stage == "checking" and key.split("/")[2] in _PRIOR_CASES:
                released += charge - adjusted
            charge = adjusted
        cost = held if charge is None else charge
        totals[stage] += cost
        if field_enabled and stage == "writing" and _FIELD_WRITE.fullmatch(key):
            field_writing += cost
    if receipts:
        raise ValueError("A settled package reservation is missing from the trial ledger")
    return totals, field_writing, released


def exposure(db: sqlite3.Connection) -> dict[str, int]:
    """Current exposure by stage, in integer microdollars. Does not write."""
    return _exposure(db, record=False)[0]


def field_transfer_used(db: sqlite3.Connection) -> int:
    """Read-only amount currently borrowed from checking, in microdollars."""
    return _field_amount(*_exposure(db, record=False))


def reserve_checked(db: sqlite3.Connection, stage: str, key: str, amount: int, available: int) -> bool:
    """Keep the original caps and respect any calibration funds already transferred."""
    return _reserve_checked(db, stage, key, amount, available, unit=False)


def reserve_unit_checked(db: sqlite3.Connection, stage: str, key: str, amount: int, available: int) -> bool:
    """Opt into the five-day unit allocation on the existing trial ledger."""
    return _reserve_checked(db, stage, key, amount, available, unit=True)


def reserve_field_retest(db, stage, key, amount, available):
    """Use the frozen 125% reserve only when the ordinary field limits would refuse this hold."""
    pattern = {"writing": _FIELD_WRITE, "checking": _FIELD_CHECK}.get(stage)
    if not pattern or not isinstance(key, str) or not pattern.fullmatch(key):
        raise ValueError("Not an approved field retest request")
    return _reserve_checked(db, stage, key, amount, available, unit=True, retest=True)


def _visual_amount(used, borrowed):
    # The original $9.50 calibration allocation is shared. Only additional
    # writing and checking exposure can draw on the unused visual allocation.
    return max(0, max(0, used["writing"] - CAPS["writing"] - borrowed)
               + max(0, used["checking"] - CAPS["checking"] + borrowed) - _UNIT_TRANSFER)


def field_visual_used(db):
    """Current incremental visual allocation, including pending maximum holds."""
    used, writing, released = _exposure(db, record=False)
    return _visual_amount(used, _field_amount(used, writing, released)) if released else 0


class _LimitReached(ValueError):
    """Only a budget refusal can trigger the conditional second check."""


def _check_limits(current, caps, stage, key, amount, available, *, unit, retest):
    used, field_writing, released = current
    used[stage] += amount
    if retest and not released:
        raise ValueError("Field retest requires the verified field transfer")
    if unit and released:
        if stage == "writing" and _FIELD_WRITE.fullmatch(key):
            field_writing += amount
        shift = _field_amount(used, field_writing, released)
        caps = caps | {"writing": CAPS["writing"] + shift, "checking": CAPS["checking"] - shift}
        if retest:
            extra = _visual_amount(used, shift)
            if extra > min(_FIELD_VISUAL_LIMIT, max(0, CAPS["visual"] - used["visual"])):
                raise _LimitReached("Unused visual allowance exhausted")
            caps = caps | {"visual": CAPS["visual"] - extra}
    transferred = sum(max(0, used[s] - cap) for s, cap in caps.items() if s != "calibration")
    if retest:
        transferred -= extra
    if (used["calibration"] > caps["calibration"] or transferred > (_UNIT_TRANSFER if unit else 0)
            or sum(used.values()) > min(available, 100_000_000)):
        raise _LimitReached("Trial cap or verified promotional funds exhausted")


def _reserve_checked(db, stage, key, amount, available, *, unit, retest=False):
    """Commit the maximum before dispatch. A duplicate must never dispatch again."""
    if (stage not in CAPS or not isinstance(key, str) or not key.strip() or
            type(amount) is not int or amount <= 0 or type(available) is not int or available <= 0):
        raise ValueError("Invalid stage, id, cost or promotional balance")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM costs WHERE id=?", (key,)).fetchone():
            return False
        active = unit_allocation_active(db)
        caps = CAPS
        if unit or active:
            caps = CAPS | {"calibration": CAPS["calibration"] - _UNIT_TRANSFER}
        db.execute("""CREATE TABLE IF NOT EXISTS package_settlements (
                   id TEXT PRIMARY KEY, result_digest TEXT NOT NULL, liability INTEGER NOT NULL)""")
        # Freeze the latest completed receipt at its original double liability
        # before checking the reviewed cohort. Never rewrite costs or receipts.
        current = _exposure(db, record=True, allow_retest_buffer=retest)
        try:
            _check_limits(current, caps, stage, key, amount, available, unit=unit, retest=retest)
        except _LimitReached:
            if not retest or _retest_buffer(db, True) or not _reviewed_field_ids(db):
                raise
            # Only this retest can activate the extension. A second refusal,
            # duplicate or failed insert must leave no new policy or hold.
            db.execute("CREATE TABLE trial_retest_buffer (profile TEXT PRIMARY KEY NOT NULL, digest TEXT NOT NULL)")
            db.execute("INSERT INTO trial_retest_buffer VALUES (?, ?)", (_RETEST_PROFILE, _RETEST_DIGEST))
            _check_limits(_exposure(db, record=False), caps, stage, key, amount, available, unit=unit, retest=retest)
        db.execute("INSERT INTO costs(id, stage, reserved, result) VALUES (?, ?, ?, NULL)", (key, stage, amount))
        if unit and not active:
            # Commit the marker and first hold together. No independent balance.
            db.execute("CREATE TABLE trial_allocation (profile TEXT PRIMARY KEY NOT NULL)")
            db.execute("INSERT INTO trial_allocation(profile) VALUES (?)", (UNIT_ALLOCATION,))
    return True
