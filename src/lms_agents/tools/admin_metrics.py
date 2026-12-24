"""The numbers on the Super Admin pages, read from what Lulia already stores.

"Active" means the teacher used Lulia (`teachers.last_active_at`), and a sheet counts once
it is finished, so a prepared draft nobody kept (decision 42) is not counted. Papers count
once a teacher has approved them (decision 40). No query here returns a student's name.
A Super Admin account is the owner, not a teacher: it is left out of the teacher and
classroom numbers, while what it spends on AI stays in the money totals.
"""
from __future__ import annotations

import math
import os

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.admin_auth import get_super_admin_emails
from src.lms_agents.tools.signup_access import SYSTEM_TEACHER, signups_are_open

FIXED_AWS_MONTHLY_ESTIMATE = 175

# The same failure with a different id or number is one kind of problem.
_FINGERPRINT = r"""left(regexp_replace(
                           regexp_replace(message, '[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}', '#', 'g'),
                           '\d+', '#', 'g'), 160)"""


def _money(value) -> float:
    return round(float(value or 0), 4)


def teachers_only(alias: str = "t") -> tuple[str, list]:
    """The condition for a real teacher: not the system row and not a Super Admin account."""
    return (
        f"{alias}.teacher_id <> %s::uuid AND lower({alias}.email) <> ALL(%s::text[])",
        [SYSTEM_TEACHER, get_super_admin_emails()],
    )


def _not_an_owners(assignment: str = "a") -> tuple[str, list]:
    """Keeps a row unless a Super Admin made it. A row with no teacher is kept."""
    return (
        f"""NOT EXISTS (SELECT 1 FROM teachers owner_account
                         WHERE owner_account.teacher_id = {assignment}.teacher_id
                           AND lower(owner_account.email) = ANY(%s::text[]))""",
        [get_super_admin_emails()],
    )


def today_snapshot(conn) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    only_teachers, teacher_params = teachers_only()
    not_owners, owner_params = _not_an_owners()
    cur.execute(
        f"""SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE t.created_at > NOW() - INTERVAL '7 days') AS new_7d,
                  COUNT(*) FILTER (WHERE t.last_active_at > NOW() - INTERVAL '24 hours') AS active_24h,
                  COUNT(*) FILTER (WHERE t.last_active_at > NOW() - INTERVAL '7 days') AS active_7d,
                  COUNT(*) FILTER (WHERE t.account_status = 'suspended') AS suspended,
                  COUNT(*) FILTER (WHERE EXISTS (
                      SELECT 1 FROM assignments a WHERE a.teacher_id = t.teacher_id AND a.status = 'complete'
                  )) AS made_a_sheet
             FROM teachers t WHERE {only_teachers}""",
        teacher_params,
    )
    teachers = dict(cur.fetchone())

    cur.execute("SELECT COUNT(*) AS waiting FROM signup_requests WHERE status = 'pending'")
    waiting = cur.fetchone()["waiting"]

    cur.execute(
        f"""SELECT COUNT(*) FILTER (WHERE a.created_at > NOW() - INTERVAL '24 hours') AS sheets_24h,
                   COUNT(*) FILTER (WHERE a.created_at > NOW() - INTERVAL '7 days') AS sheets_7d
              FROM assignments a WHERE a.status = 'complete' AND {not_owners}""",
        owner_params,
    )
    sheets = dict(cur.fetchone())

    cur.execute(
        f"""SELECT COUNT(*) FILTER (WHERE s.approved_at > NOW() - INTERVAL '7 days') AS approved_7d,
                   COUNT(*) FILTER (WHERE s.approved_at IS NULL AND s.status IN ('graded', 'needs_review')) AS waiting_review
              FROM submissions s LEFT JOIN assignments a ON a.assignment_id = s.assignment_id
             WHERE {not_owners}""",
        owner_params,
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
    cur.execute("SELECT COUNT(*) AS n FROM support_tickets WHERE category = 'feedback' AND status = 'open'")
    feedback_waiting = cur.fetchone()["n"]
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
        "feedback_waiting": feedback_waiting,
    }


def _allowance(known_spend: float, unmeasured: int) -> dict:
    """Calendar-month estimate only. No billing portal or shared-account access."""
    try:
        limit = float(os.environ.get("OPENAI_ALLOWANCE_USD", "500"))
        if not math.isfinite(limit) or limit < 0:
            limit = None
    except ValueError:
        limit = None
    return {
        "allowance_usd": limit,
        "estimated_remaining_usd": (None if unmeasured or limit is None else
                                    round(max(0, limit - known_spend), 2)),
        "known_usd": round(known_spend, 6),
        "unmeasured": unmeasured,
    }


def cost_summary(conn) -> dict:
    """Owner-only rollup. Reconciled charges take precedence over token estimates."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """WITH usage AS (
              SELECT *, COALESCE(billed_usd, CASE WHEN measured THEN cost_usd END) AS charge
                FROM llm_usage WHERE created_at >= date_trunc('month', NOW())
           )
           SELECT COALESCE(model, 'unknown') AS model, COUNT(*) AS calls,
                  COALESCE(SUM(charge), 0) AS cost, COUNT(*) - COUNT(charge) AS unmeasured,
                  SUM(cache_read_tokens) AS reads, SUM(cache_write_tokens) AS writes,
                  SUM(cache_write_12h_tokens) AS long_writes, SUM(reasoning_tokens) AS reasoning,
                  SUM(retries) AS retries, COUNT(*) FILTER (WHERE outcome = 'failed') AS failed,
                  COUNT(*) FILTER (WHERE operation = 'image_generate') AS generations,
                  COUNT(*) FILTER (WHERE operation = 'image_edit') AS edits,
                  COUNT(*) FILTER (WHERE outcome = 'rejected') AS rejected,
                  COALESCE(SUM(charge) FILTER (WHERE operation = 'verification'), 0) AS verification_cost,
                  COALESCE(SUM(charge) FILTER (WHERE operation = 'image_generate'), 0) AS generation_cost,
                  COALESCE(SUM(charge) FILTER (WHERE operation = 'image_edit'), 0) AS edit_cost,
                  COALESCE(SUM(charge) FILTER (WHERE outcome = 'rejected'), 0) AS rejected_cost
             FROM usage GROUP BY 1 ORDER BY 3 DESC"""
    )
    by_model = [{k: (round(float(v), 8) if k.endswith("cost") else v) for k, v in row.items()}
                for row in cur.fetchall()]
    ai_total = _money(sum(row["cost"] for row in by_model))
    openai = [row for row in by_model if row["model"].startswith("gpt-")]
    allowance = _allowance(sum(row["cost"] for row in openai), sum(row["unmeasured"] for row in openai))
    # Count a resource once even with repeated exports. Cost includes linked
    # work that never reached export. Never join usage to individual events.
    cur.execute(
        """WITH resources AS (
              SELECT assignment_id, SUM(COALESCE(billed_usd, cost_usd)) AS spend,
                     BOOL_OR(NOT measured AND billed_usd IS NULL) AS unknown
                FROM llm_usage
               WHERE created_at >= date_trunc('month', NOW()) AND assignment_id IS NOT NULL
                 AND model LIKE 'gpt-%'
               GROUP BY assignment_id
           )
           SELECT COALESCE(SUM(spend), 0) AS spend, BOOL_OR(unknown) AS unknown,
                  COUNT(*) FILTER (WHERE a.status = 'complete' AND EXISTS (
                      SELECT 1 FROM assignment_events e
                       WHERE e.assignment_id = resources.assignment_id
                         AND e.teacher_id = a.teacher_id
                         AND e.created_at >= date_trunc('month', NOW())
                         AND e.kind IN ('pdf','pptx','docx','send','google_form','drive_save','student_slides')
                  )) AS used
             FROM resources LEFT JOIN assignments a USING (assignment_id)"""
    )
    resources = cur.fetchone()
    allowance["used_resources"] = resources["used"]
    allowance["cost_per_used"] = (round(float(resources["spend"]) / resources["used"], 6)
                                  if resources["used"] and not resources["unknown"] else None)
    only_teachers, teacher_params = teachers_only()
    cur.execute(
        f"""SELECT t.teacher_id, t.name, t.email, COALESCE(SUM(COALESCE(u.billed_usd, CASE WHEN u.measured THEN u.cost_usd END)), 0) AS cost, COUNT(*) AS calls
              FROM llm_usage u JOIN teachers t ON t.teacher_id = u.teacher_id
             WHERE u.created_at > date_trunc('month', NOW()) AND {only_teachers}
             GROUP BY t.teacher_id, t.name, t.email ORDER BY cost DESC LIMIT 10""",
        teacher_params,
    )
    top = [{**dict(r), "teacher_id": str(r["teacher_id"]), "cost": _money(r["cost"])} for r in cur.fetchall()]
    cur.execute(
        """SELECT COUNT(*) AS sheets FROM assignments
            WHERE status = 'complete' AND created_at > date_trunc('month', NOW())"""
    )
    sheets = cur.fetchone()["sheets"]
    cur.close()
    return {
        "ai_cost_month": ai_total,
        "ai_calls_month": sum(row["calls"] for row in by_model),
        "unmeasured": sum(row["unmeasured"] for row in by_model),
        "openai": allowance,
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
