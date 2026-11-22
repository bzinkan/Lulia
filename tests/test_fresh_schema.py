"""A database built from init.sql and the migrations has what the app reads."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from src.lms_agents.tools.db import get_connection

ROOT = Path(__file__).resolve().parents[1]


def _parity_columns() -> tuple:
    path = ROOT / "alembic" / "versions" / "20261122_0019_fresh_database_parity.py"
    spec = importlib.util.spec_from_file_location("parity", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.COLUMNS


def test_every_parity_column_exists():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'"
        )
        present = {(row[0], row[1]) for row in cur.fetchall()}
    finally:
        conn.close()
    missing = [f"{table}.{column}" for table, column, _ in _parity_columns() if (table, column) not in present]
    assert not missing


def test_share_links_stay_unique():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_constraint WHERE conname = 'assignments_share_slug_key'")
        assert cur.fetchone()
    finally:
        conn.close()
