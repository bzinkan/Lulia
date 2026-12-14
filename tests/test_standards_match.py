"""GET /api/v1/standards/match — deterministic, deduped, teacher-useful ranking.

Uses the local catalog when available. Clean CI uses a small, synthetic
catalog in the same PostgreSQL tables and exercises the same HTTP route.

    docker compose exec api pytest tests/test_standards_match.py -q

Background (2026-11-06): the matcher used to take the first 500 rows a parallel
seq scan happened to return, so the same topic produced different codes on
every keystroke and the same code once per state framework. Print & Go's
"Ready-made for {code}" strip keys on these codes.
"""
from __future__ import annotations

from contextlib import closing
import json
import os
import re
import uuid

import httpx
import pytest

API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")

WEATHER = {"topic": "weather hazards designs", "subject": "Science", "grade": "3", "limit": 3}


def _register() -> dict:
    email = f"stdmatch_{uuid.uuid4().hex[:8]}@lulia.example"
    res = httpx.post(
        f"{API}/api/v1/auth/register",
        json={"email": email, "password": "TestPass123", "name": "Standards Teacher"},
        timeout=15,
    )
    res.raise_for_status()
    return res.json()


@pytest.fixture(scope="module")
def matcher_catalog():
    """Only change the synthetic frameworks mounted by the clean CI stack."""
    if os.environ.get("LULIA_CLEAN_DB") != "1":
        yield
        return

    from src.lms_agents.tools.db import get_connection

    with closing(get_connection()) as conn:
        with conn, conn.cursor() as cur:
            cur.execute("""UPDATE standards_frameworks SET is_active=true
                           WHERE authority='ci-standards-match'
                           RETURNING framework_id""")
            ids = [row[0] for row in cur.fetchall()]
            assert len(ids) == 4, "Mount scripts/ci_standards.sql after scripts/ci_seed.sql"
        try:
            yield
        finally:
            with conn, conn.cursor() as cur:
                cur.execute("""UPDATE standards_frameworks SET is_active=false
                               WHERE authority='ci-standards-match' AND framework_id=ANY(%s::uuid[])""", (ids,))


@pytest.fixture(scope="module")
def headers(matcher_catalog) -> dict:
    token = _register()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _match(headers: dict, **params) -> dict:
    res = httpx.get(f"{API}/api/v1/standards/match", params=params, headers=headers, timeout=90)
    res.raise_for_status()
    body = res.json()
    # Response shape is unchanged: {matches: [{code, description, ...}], method}
    assert set(body) >= {"matches", "method"}
    for m in body["matches"]:
        assert {"standard_id", "code", "description", "domain"} <= set(m), m
    return body


def _codes(body: dict) -> list[str]:
    return [m["code"] for m in body["matches"]]


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

def test_same_query_returns_identical_ordered_matches(headers):
    first = _match(headers, **WEATHER)
    assert first["matches"], first
    snapshot = json.dumps(first["matches"], sort_keys=True)
    for _ in range(3):
        again = _match(headers, **WEATHER)
        assert json.dumps(again["matches"], sort_keys=True) == snapshot
        assert again["method"] == first["method"]


def test_same_query_is_stable_with_a_state_too(headers):
    params = {"topic": "equivalent fractions", "subject": "Math", "grade": "3", "state_code": "TX", "limit": 5}
    first = _codes(_match(headers, **params))
    assert first
    assert all(_codes(_match(headers, **params)) == first for _ in range(2))


# ---------------------------------------------------------------------------
# Dedupe
# ---------------------------------------------------------------------------

def test_codes_are_distinct_and_limit_counts_codes(headers):
    # "weather" is in dozens of frameworks' copies of the same NGSS codes.
    body = _match(headers, topic="weather", subject="Science", grade="3", limit=10)
    codes = _codes(body)
    assert len(codes) == 10, codes                # limit = distinct codes, not rows
    assert len(set(codes)) == len(codes), codes
    # Verbatim copies of one standard under another code are collapsed too.
    sentences = [" ".join(m["description"].lower().split()) for m in body["matches"]]
    assert len(set(sentences)) == len(sentences), sentences


def test_dot_and_dash_spellings_collapse(headers):
    # New York / Oklahoma write 3.ESS3.1 for the NGSS code 3-ESS3-1: one chip.
    codes = _codes(_match(headers, **{**WEATHER, "limit": 10}))
    assert "3-ESS3-1" in codes
    assert "3.ESS3.1" not in codes


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------

def test_ngss_code_wins_for_weather_hazards_without_a_state(headers):
    body = _match(headers, **WEATHER)
    codes = _codes(body)
    assert body["method"] == "keyword"
    assert "3-ESS3-1" in codes[:3], codes
    # All three words hit the NGSS text and ~30 frameworks carry the code, so
    # it beats every single-state variant.
    assert codes[0] == "3-ESS3-1", codes


def test_national_framework_wins_ties_when_no_state(headers):
    body = _match(headers, topic="equivalent fractions", subject="Math", grade="3", limit=3)
    top = body["matches"][0]
    assert top["tier"] == "national", top
    assert top["code"].endswith("3.NF.A.3a"), top


def test_state_rows_come_first_when_state_code_given(headers):
    body = _match(headers, topic="equivalent fractions", subject="Math", grade="3", state_code="TX", limit=5)
    matches = body["matches"]
    assert matches
    # The class's own framework is the default: its codes lead, national fills after.
    first_national = next((i for i, m in enumerate(matches) if m["tier"] == "national"), len(matches))
    if os.environ.get("LULIA_CLEAN_DB") == "1":
        assert first_national == 2 and len(matches) == 5, matches
    assert all(m["state_code"] == "TX" for m in matches[:first_national]), matches
    assert all(m["tier"] == "national" for m in matches[first_national:]), matches
    assert _codes(body)[:2] == ["3.3.F", "3.3.G"], _codes(body)   # both words hit, code order breaks the tie


def test_state_keeps_its_own_spelling(headers):
    # Tennessee writes the NGSS code with dots; a TN class sees TN's spelling, not 3-ESS3-1.
    body = _match(headers, topic="natural hazards", subject="Science", grade="3", state_code="TN", limit=3)
    assert _codes(body)[0] == "3.ESS3.1", _codes(body)
    assert all(m["state_code"] == "TN" for m in body["matches"]), body["matches"]


def test_national_fills_when_the_state_has_nothing(headers):
    body = _match(headers, topic="equivalent fractions", subject="Math", grade="3", state_code="ZZ", limit=3)
    assert body["matches"]
    assert all(m["tier"] == "national" for m in body["matches"]), body["matches"]


def test_list_item_nodes_are_not_offered_as_codes(headers):
    # State imports include bullet nodes coded "[2]", "a.", "1." — never useful chips.
    for params in (WEATHER, {**WEATHER, "limit": 10}, {"topic": "weather", "subject": "Science", "grade": "3", "limit": 10}):
        for code in _codes(_match(headers, **params)):
            assert code not in {"a.", "[2]", "1."}, code
            assert re.search(r"[A-Za-z]", code) or re.search(r"\d[.:/-]\d", code), code


def test_unfiltered_query_still_answers(headers):
    # No class context at all: the pool is the whole table, bounded by the keyword filter.
    body = _match(headers, topic="equivalent fractions", limit=3)
    assert body["method"] in ("keyword", "keyword_weak", "haiku")
    codes = _codes(body)
    assert codes and len(set(codes)) == len(codes)


# ---------------------------------------------------------------------------
# Stemming (pure function)
# ---------------------------------------------------------------------------

def test_match_stems():
    from src.lms_agents.routers.standards import _match_stems

    assert _match_stems("the weather hazards designs") == ["weather", "hazard", "design"]
    assert _match_stems("Fractions review") == ["fraction"]
    assert _match_stems("boxes, classes & stories") == ["box", "class", "stor"]
    assert _match_stems("glass gas") == ["glass", "gas"]            # not plurals
    assert _match_stems("the lesson") == ["the", "lesson"]          # all stop words -> raw words
    assert _match_stems("to a") == []                               # nothing searchable
