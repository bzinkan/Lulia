"""The numbers on the Super Admin pages, read from what Lulia already stores.

"Active" means the teacher used Lulia (`teachers.last_active_at`), and a sheet counts once
it is finished, so a prepared draft nobody kept (decision 42) is not counted. Papers count
once a teacher has approved them (decision 40). No query here returns a student's name.
"""
from __future__ import annotations

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.signup_access import SYSTEM_TEACHER, signups_are_open

FIXED_AWS_MONTHLY_ESTIMATE = 175

# The same failure with a different id or number is one kind of problem.
_FINGERPRINT = r"""left(regexp_replace(
                           regexp_replace(message, '[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}', '#', 'g'),
                           '\d+', '#', 'g'), 160)"""


def _money(value) -> float:
    return round(float(value or 0), 4)


def today_snapshot(conn) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE t.created_at > NOW() - INTERVAL '7 days') AS new_7d,
                  COUNT(*) FILTER (WHERE t.last_active_at > NOW() - INTERVAL '24 hours') AS active_24h,
                  COUNT(*) FILTER (WHERE t.last_active_at > NOW() - INTERVAL '7 days') AS active_7d,
                  COUNT(*) FILTER (WHERE t.account_status = 'suspended') AS suspended,
                  COUNT(*) FILTER (WHERE EXISTS (
                      SELECT 1 FROM assignments a WHERE a.teacher_id = t.teacher_id AND a.status = 'complete'
                  )) AS made_a_sheet
             FROM teachers t WHERE t.teacher_id <> %s::uuid""",
        (SYSTEM_TEACHER,),
    )
    teachers = dict(cur.fetchone())

    cur.execute("SELECT COUNT(*) AS waiting FROM signup_requests WHERE status = 'pending'")
    waiting = cur.fetchone()["waiting"]

    cur.execute(
        """SELECT COUNT(*) FILTER (WHERE created_at > NOW() - INTERVAL '24 hours') AS sheets_24h,
                  COUNT(*) FILTER (WHERE created_at > NOW() - INTERVAL '7 days') AS sheets_7d
             FROM assignments WHERE status = 'complete'"""
    )
    sheets = dict(cur.fetchone())

    cur.execute(
        """SELECT COUNT(*) FILTER (WHERE approved_at > NOW() - INTERVAL '7 days') AS approved_7d,
                  COUNT(*) FILTER (WHERE approved_at IS NULL AND status IN ('graded', 'needs_review')) AS waiting_review
             FROM submissions"""
    )
    papers = dict(cur.fetchone())

    cur.execute(
        """SELECT COALESCE(SUM(cost_usd) FILTER (WHERE created_at > NOW() - INTERVAL '24 hours'), 0) AS spend_24h,
                  COALESCE(SUM(cost_usd) FILTER (WHERE created_at > date_trunc('month', NOW())), 0) AS spend_month
             FROM llm_usage"""
    )
    spend = cur.fetchone()

    cur.execute(
        f"""SELECT COUNT(*) AS errors_24h,
                   COUNT(DISTINCT (error_type, {_FINGERPRINT})) AS kinds_24h
              FROM system_errors WHERE created_at > NOW() - INTERVAL '24 hours'"""
    )
    errors = dict(cur.fetchone())
    signups_open = signups_are_open(cur)
    cur.close()
    return {
        "teachers": teachers,
        "signups_waiting": waiting,
        "signups_open": signups_open,
        "sheets": sheets,
        "papers": papers,
        "ai_spend_24h": _money(spend["spend_24h"]),
        "ai_spend_month": _money(spend["spend_month"]),
        "errors": errors,
    }


def cost_summary(conn) -> dict:
    """What the AI calls actually cost, from `llm_usage`. AWS is a fixed estimate."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT COALESCE(SUM(cost_usd), 0) AS total, COUNT(*) AS calls
             FROM llm_usage WHERE created_at > date_trunc('month', NOW())"""
    )
    month = cur.fetchone()
    cur.execute(
        """SELECT COALESCE(model, 'unknown') AS model, COUNT(*) AS calls, COALESCE(SUM(cost_usd), 0) AS cost
             FROM llm_usage WHERE created_at > date_trunc('month', NOW())
            GROUP BY 1 ORDER BY 3 DESC LIMIT 8"""
    )
    by_model = [{"model": r["model"], "calls": r["calls"], "cost": _money(r["cost"])} for r in cur.fetchall()]
    cur.execute(
        """SELECT t.teacher_id, t.name, t.email, COALESCE(SUM(u.cost_usd), 0) AS cost, COUNT(*) AS calls
             FROM llm_usage u JOIN teachers t ON t.teacher_id = u.teacher_id
            WHERE u.created_at > date_trunc('month', NOW())
            GROUP BY t.teacher_id, t.name, t.email ORDER BY cost DESC LIMIT 10"""
    )
    top = [{**dict(r), "teacher_id": str(r["teacher_id"]), "cost": _money(r["cost"])} for r in cur.fetchall()]
    cur.execute(
        """SELECT COUNT(*) AS sheets FROM assignments
            WHERE status = 'complete' AND created_at > date_trunc('month', NOW())"""
    )
    sheets = cur.fetchone()["sheets"]
    cur.close()
    ai_total = _money(month["total"])
    return {
        "ai_cost_month": ai_total,
        "ai_calls_month": month["calls"],
        "sheets_month": sheets,
        "ai_cost_per_sheet": round(ai_total / sheets, 4) if sheets else None,
        "aws_monthly_estimate": FIXED_AWS_MONTHLY_ESTIMATE,
        "by_model": by_model,
        "top_teachers": top,
    }


def error_groups(conn, hours: int = 168, limit: int = 40) -> list[dict]:
    """The same failure counted once: ids and numbers are masked before grouping."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        f"""WITH masked AS (
                SELECT error_type, severity, message, created_at,
                       {_FINGERPRINT} AS fingerprint
                  FROM system_errors
                 WHERE created_at > NOW() - make_interval(hours => %s)
            )
            SELECT error_type, fingerprint, MAX(severity) AS severity, COUNT(*) AS occurrences,
                   MIN(created_at) AS first_seen, MAX(created_at) AS last_seen,
                   (ARRAY_AGG(message ORDER BY created_at DESC))[1] AS latest_message
              FROM masked
             GROUP BY error_type, fingerprint
             ORDER BY MAX(created_at) DESC
             LIMIT %s""",
        (hours, limit),
    )
    groups = [dict(r) for r in cur.fetchall()]
    cur.close()
    return groups
