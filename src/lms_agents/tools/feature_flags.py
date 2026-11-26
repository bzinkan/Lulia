"""
Feature Flags — controls feature availability per teacher, tier, and rollout percentage.

Check order: teacher override → tier requirement → rollout % → default.
"""
import hashlib
import logging
import os
from contextlib import closing
from psycopg2.extras import RealDictCursor
from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)


def _teacher_override(cur, teacher_id: str, flag_key: str) -> bool | None:
    cur.execute(
        "SELECT enabled FROM teacher_feature_overrides WHERE teacher_id = %s::uuid AND flag_key = %s",
        (teacher_id, flag_key),
    )
    override = cur.fetchone()
    return override["enabled"] if override else None


def teacher_override_enabled(teacher_id: str, flag_key: str, *, cur=None) -> bool:
    """Pilot enrollment requires an explicit grant, independent of public rollout defaults."""
    if cur is not None:
        return _teacher_override(cur, teacher_id, flag_key) is True
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        return _teacher_override(cursor, teacher_id, flag_key) is True


def is_feature_enabled(teacher_id: str, flag_key: str) -> bool:
    """Check if a feature is enabled for a specific teacher."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    override = _teacher_override(cur, teacher_id, flag_key)
    if override is not None:
        cur.close(); conn.close()
        return override

    # 2. Get flag config
    cur.execute("SELECT * FROM feature_flags WHERE key = %s", (flag_key,))
    flag = cur.fetchone()
    if not flag:
        cur.close(); conn.close()
        return False

    # 3. Check tier requirement
    if flag.get("tier_required"):
        cur.execute(
            "SELECT COALESCE((SELECT tier FROM credit_accounts WHERE teacher_id = %s::uuid), 'basic') as tier",
            (teacher_id,),
        )
        tier = cur.fetchone()["tier"]
        tier_order = {"basic": 0, "plus": 1, "premium": 2, "max": 3}
        required_level = tier_order.get(flag["tier_required"], 0)
        teacher_level = tier_order.get(tier, 0)
        if teacher_level < required_level:
            cur.close(); conn.close()
            return False

    # 4. Check rollout percentage
    rollout = flag.get("rollout_percentage", 100)
    if rollout < 100:
        # Deterministic: same teacher always gets same result for same flag
        hash_val = int(hashlib.md5(f"{teacher_id}:{flag_key}".encode()).hexdigest()[:8], 16)
        if (hash_val % 100) >= rollout:
            cur.close(); conn.close()
            return False

    cur.close(); conn.close()
    return flag.get("default_enabled", False)


def get_teacher_features(teacher_id: str) -> dict[str, bool]:
    """Return all features and whether they're enabled for this teacher."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT key FROM feature_flags")
    flags = [r["key"] for r in cur.fetchall()]
    cur.close(); conn.close()

    return {key: is_feature_enabled(teacher_id, key) for key in flags}
