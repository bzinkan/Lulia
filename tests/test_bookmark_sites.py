"""Phase 142: Settings names only the bookmark's sites a teacher uses.

Pure tests run anywhere; the API tests need the running stack (they skip without it).
Run: docker compose exec api pytest tests/test_bookmark_sites.py -v
"""
from __future__ import annotations

import httpx
import pytest

from src.lms_agents.tools import bookmark_sites


class _Cursor:
    def __init__(self, row):
        self.row, self.sql, self.params = row, "", None

    def execute(self, sql, params=None):
        self.sql, self.params = sql, params

    def fetchone(self):
        return self.row


def test_each_site_comes_from_what_the_teacher_already_did():
    cur = _Cursor({"ixl": True, "hmh": None, "optionc": False})
    assert bookmark_sites.sites_used(cur, "t-1") == {"ixl": True, "hmh": False, "optionc": False}
    assert cur.params == {"t": "t-1"}
    for source in ("practice_sites", "gradebook_columns", "ixl_rule", "class_textbook_lessons", "class_textbook_pages",
                   "school_gradebook_classes", "'optionc'", "source->>'site' = 'OptionC'", '"hmhed"', '"ixl"'):
        assert source in cur.sql
    # every lookup is this teacher's own
    assert cur.sql.count("teacher_id = %(t)s::uuid") == 8


def test_a_plain_row_and_no_row_both_read():
    assert bookmark_sites.sites_used(_Cursor((False, True, True)), "t") == {"ixl": False, "hmh": True, "optionc": True}
    assert bookmark_sites.sites_used(_Cursor(None), "t") == {"ixl": False, "hmh": False, "optionc": False}


@pytest.fixture(scope="module")
def teachers():
    from tests.test_scan_batches import _new_class, _register
    try:
        a, b = _register("marka"), _register("markb")
    except httpx.HTTPError:
        pytest.skip("the API is not running")
    return a, b, _new_class(a)


def _api():
    from tests.test_scan_batches import API
    return f"{API}/api/v1"


def _sites(t):
    from tests.test_scan_batches import _auth
    r = httpx.get(f"{_api()}/bookmark/sites", headers=_auth(t), timeout=15)
    r.raise_for_status()
    return r.json()["sites"]


def test_a_new_teacher_uses_none_and_each_choice_shows_only_for_its_teacher(teachers):
    from tests.test_scan_batches import _auth
    a, b, cid = teachers
    assert _sites(a) == {"ixl": False, "hmh": False, "optionc": False}

    r = httpx.put(f"{_api()}/next-week/practice-sites", headers=_auth(a), timeout=15, json={"sites": [{"id": "ixl"}]})
    r.raise_for_status()
    assert _sites(a) == {"ixl": True, "hmh": False, "optionc": False}

    r = httpx.put(f"{_api()}/next-week/practice-sites", headers=_auth(a), timeout=15,
                  json={"sites": [{"id": "ixl"}, {"id": "hmhed"}]})
    r.raise_for_status()
    assert _sites(a) == {"ixl": True, "hmh": True, "optionc": False}

    r = httpx.put(f"{_api()}/gradebook/classes/{cid}/school", headers=_auth(a), timeout=15, json={"system": "optionc"})
    r.raise_for_status()
    assert _sites(a) == {"ixl": True, "hmh": True, "optionc": True}

    assert _sites(b) == {"ixl": False, "hmh": False, "optionc": False}

