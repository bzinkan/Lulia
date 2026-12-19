"""Conservative exposure for the synthetic, standard-tier, text-only package trial.

The original ledger retains every maximum reservation. Only completed package
responses with a consistent provider receipt can replace a hold in the exposure
calculation. Keep twice the uncached price including cache write premiums
by default. Only the explicitly authorized garden unit can use 125% instead.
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


def _exposure(db, *, record):
    totals = dict.fromkeys(CAPS, 0)
    unit_buffer = _unit_buffer_active(db)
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
        if unit_buffer and charge is not None and key.split("/")[2] == _UNIT_CASE:
            charge = (5 * charge + 7) // 8
        totals[stage] += held if charge is None else charge
    if receipts:
        raise ValueError("A settled package reservation is missing from the trial ledger")
    return totals


def exposure(db: sqlite3.Connection) -> dict[str, int]:
    """Current exposure by stage, in integer microdollars. Does not write."""
    return _exposure(db, record=False)


def reserve_checked(db: sqlite3.Connection, stage: str, key: str, amount: int, available: int) -> bool:
    """Keep the original caps and respect any calibration funds already transferred."""
    return _reserve_checked(db, stage, key, amount, available, unit=False)


def reserve_unit_checked(db: sqlite3.Connection, stage: str, key: str, amount: int, available: int) -> bool:
    """Opt into the five-day unit allocation on the existing trial ledger."""
    return _reserve_checked(db, stage, key, amount, available, unit=True)


def _reserve_checked(db, stage, key, amount, available, *, unit):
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
        used = _exposure(db, record=True)
        used[stage] += amount
        transferred = sum(max(0, used[s] - cap) for s, cap in caps.items() if s != "calibration")
        if (used["calibration"] > caps["calibration"] or transferred > (_UNIT_TRANSFER if unit else 0)
                or sum(used.values()) > min(available, 100_000_000)):
            raise ValueError("Trial cap or verified promotional funds exhausted")
        db.execute("INSERT INTO costs(id, stage, reserved, result) VALUES (?, ?, ?, NULL)", (key, stage, amount))
        if unit and not active:
            # Commit the marker and first hold together. No independent balance.
            db.execute("CREATE TABLE trial_allocation (profile TEXT PRIMARY KEY NOT NULL)")
            db.execute("INSERT INTO trial_allocation(profile) VALUES (?)", (UNIT_ALLOCATION,))
    return True
