"""The Create page's numbers (chat-first Phase 4): what decides the next band.

Read from `assignments`, `create_threads`, `llm_usage` and `assignment_events`
for a window of days. Every number is computed on its own and comes back as
None when its query fails (a missing table on an old database must not take
the whole report down).
"""
from __future__ import annotations

import logging
from decimal import Decimal

from src.lms_agents.tools import launch_limits

log = logging.getLogger(__name__)

FRESH_FILTER = (
    "source_assignment_id IS NULL AND status IN ('generating', 'complete') "
    "AND COALESCE(output_template_id, '') <> 'slide_deck' "
    "AND COALESCE(file_paths->>'source', '') <> 'worksheet_library'"
)
EDIT_AGENTS = ("refine", "refine_key_check")
FRESH_EXCLUDED_AGENTS = ("refine", "refine_key_check", "deck", "key_check", "create_intent")


def _num(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return round(value, 4)
    return value


def compute_create_metrics(conn, days: int = 30) -> dict:
    days = max(1, min(int(days or 30), 365))
    since = f"NOW() - INTERVAL '{days} days'"
    out: dict = {"days": days}

    def scalar(name, sql, params=()):
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            row = cur.fetchone()
            out[name] = _num(row[0] if row and not isinstance(row, dict) else (next(iter(row.values())) if row else None))
        except Exception as exc:  # noqa: BLE001 - one bad metric must not sink the page
            conn.rollback()
            log.warning(f"[create_metrics] {name} failed: {exc}")
            out[name] = None
        finally:
            cur.close()

    scalar("teachers_active", f"SELECT COUNT(DISTINCT teacher_id) FROM create_threads WHERE updated_at >= {since}")
    scalar("threads", f"SELECT COUNT(*) FROM create_threads WHERE created_at >= {since}")
    scalar("fresh_drafts", f"SELECT COUNT(*) FROM assignments WHERE created_at >= {since} AND {FRESH_FILTER}")
    scalar("fresh_drafts_create",
           f"SELECT COUNT(*) FROM assignments WHERE created_at >= {since} AND {FRESH_FILTER} "
           "AND work_order->>'create_thread_id' IS NOT NULL")
    scalar("shelf_uses", f"SELECT COUNT(*) FROM assignments WHERE created_at >= {since} AND file_paths->>'source' = 'worksheet_library'")
    scalar("refines",
           f"SELECT COUNT(*) FROM assignments WHERE created_at >= {since} AND source_assignment_id IS NOT NULL "
           "AND COALESCE(output_template_id, '') <> 'slide_deck'")
    scalar("decks", f"SELECT COUNT(*) FROM assignments WHERE created_at >= {since} AND output_template_id = 'slide_deck'")

    scalar("cost_total", f"SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage WHERE created_at >= {since}")
    scalar("llm_calls", f"SELECT COUNT(*) FROM llm_usage WHERE created_at >= {since}")
    scalar("cost_per_fresh",
           "SELECT AVG(c) FROM (SELECT SUM(u.cost_usd) AS c FROM llm_usage u "
           "JOIN assignments a ON a.assignment_id = u.assignment_id "
           f"WHERE a.created_at >= {since} AND a.source_assignment_id IS NULL AND COALESCE(u.agent, '') <> ALL(%s) "
           "GROUP BY a.assignment_id) x", (list(FRESH_EXCLUDED_AGENTS),))
    scalar("cost_per_refine",
           "SELECT AVG(c) FROM (SELECT SUM(cost_usd) AS c FROM llm_usage "
           f"WHERE created_at >= {since} AND agent = ANY(%s) GROUP BY work_order_id) x", (list(EDIT_AGENTS),))
    scalar("cost_per_deck",
           "SELECT AVG(c) FROM (SELECT SUM(cost_usd) AS c FROM llm_usage "
           f"WHERE created_at >= {since} AND agent = 'deck' GROUP BY work_order_id) x")

    for name, kind in (("prints", "pdf"), ("pptx_exports", "pptx"), ("sends", "send"), ("reports", "report"), ("key_checks", "key_check")):
        scalar(name, f"SELECT COUNT(*) FROM assignment_events WHERE kind = %s AND created_at >= {since}", (kind,))
    scalar("key_checks_with_problems",
           f"SELECT COUNT(*) FROM assignment_events WHERE kind = 'key_check' AND created_at >= {since} "
           "AND COALESCE((meta->>'problems')::int, 0) > 0")

    # Signup is not in every database the same way; first Create thread -> first
    # PDF or PowerPoint is the time to first print.
    scalar("time_to_first_print_minutes_median",
           "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY mins) FROM ("
           "  SELECT EXTRACT(EPOCH FROM (MIN(e.created_at) - t.started)) / 60 AS mins"
           "  FROM (SELECT teacher_id, MIN(created_at) AS started FROM create_threads GROUP BY teacher_id) t"
           "  JOIN assignment_events e ON e.teacher_id = t.teacher_id AND e.kind IN ('pdf', 'pptx') AND e.created_at >= t.started"
           f"  WHERE t.started >= {since} GROUP BY t.teacher_id, t.started) x")
    # 7-day return: of the teachers whose first activity is at least a week old,
    # the share that was active on another day within the next seven.
    scalar("seven_day_return",
           "WITH acts AS ("
           f"  SELECT teacher_id, created_at FROM create_threads WHERE created_at >= {since}"
           "  UNION ALL"
           f"  SELECT teacher_id, created_at FROM assignment_events WHERE teacher_id IS NOT NULL AND created_at >= {since}"
           "), firsts AS (SELECT teacher_id, MIN(created_at) AS first_at FROM acts GROUP BY teacher_id) "
           "SELECT AVG(CASE WHEN later > 0 THEN 1.0 ELSE 0.0 END) FROM ("
           "  SELECT f.teacher_id, (SELECT COUNT(DISTINCT date_trunc('day', a.created_at)) FROM acts a"
           "     WHERE a.teacher_id = f.teacher_id AND a.created_at >= f.first_at + INTERVAL '1 day'"
           "       AND a.created_at <= f.first_at + INTERVAL '7 days') AS later"
           "  FROM firsts f WHERE f.first_at <= NOW() - INTERVAL '7 days') x")

    cap = launch_limits.fresh_cap()
    out["fresh_cap"] = 0 if launch_limits.billing_enabled() else cap
    out["billing_enabled"] = launch_limits.billing_enabled()
    if out["fresh_cap"]:
        scalar("teachers_at_cap_today",
               "SELECT COUNT(*) FROM (SELECT teacher_id FROM assignments "
               f"WHERE created_at >= date_trunc('day', NOW()) AND plan_id IS NULL AND {FRESH_FILTER} "
               "GROUP BY teacher_id HAVING COUNT(*) >= %s) x", (cap,))
    else:
        out["teachers_at_cap_today"] = 0

    shelf, fresh_create = out.get("shelf_uses") or 0, out.get("fresh_drafts_create") or 0
    out["shelf_hit_rate"] = round(shelf / (shelf + fresh_create), 4) if (shelf + fresh_create) else None
    roots = (out.get("fresh_drafts") or 0) + shelf
    out["refine_turns_per_artifact"] = round((out.get("refines") or 0) / roots, 4) if roots else None
    return out
