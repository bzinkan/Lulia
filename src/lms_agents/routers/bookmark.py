"""The 🟧 Lulia bookmark's Settings card (Phase 142): which of its sites this teacher uses."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import bookmark_sites
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/bookmark", tags=["Bookmark"])


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


@router.get("/sites")
def get_sites(teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Which of IXL, HMH and OptionC this teacher has used in Lulia, so Settings names only those."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return {"sites": bookmark_sites.sites_used(cur, teacher_id)}
    finally:
        cur.close()
