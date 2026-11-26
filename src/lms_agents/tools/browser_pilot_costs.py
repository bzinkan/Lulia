"""Monthly command cohorts for the pilot owner. No classroom content is exported."""
from datetime import date

from src.lms_agents.tools.credit_manager import estimate_cost
from src.lms_agents.tools.google_integration_sync import transaction


def period(month):
    start = date.fromisoformat(month + "-01")
    return start, date(start.year + (start.month == 12), start.month % 12 + 1, 1)


def tasks(month, *, teacher_id=None):
    start, end = period(month)
    with transaction() as cur:
        cur.execute("""
            WITH cohort AS (
                SELECT * FROM browser_pilot_tasks WHERE started_at >= %s::date::timestamp AT TIME ZONE 'UTC'
                  AND started_at < %s::date::timestamp AT TIME ZONE 'UTC'
                  AND (%s::uuid IS NULL OR teacher_id=%s::uuid)
            ), materials AS (
                SELECT m.* FROM cohort t JOIN browser_pilot_materials m USING(task_id)
            ), artifacts AS (
                SELECT task_id, count(*) AS n, bool_and(status='complete') AS ready,
                       bool_or(status='failed') AS failed,
                       jsonb_agg(jsonb_build_array(output_template_id,versions))
                           FILTER (WHERE status='complete' AND NOT prepared) AS completed_templates
                FROM materials GROUP BY task_id
            ), charges AS (
                SELECT m.task_id,t.teacher_id,c.transaction_id,-c.amount AS charge
                FROM materials m JOIN cohort t USING(task_id) JOIN credit_transactions_v2 c
                  ON c.teacher_id=t.teacher_id AND c.type='generation_charge'
                 AND c.reference_id=m.assignment_id::text
            ), credits AS (
                SELECT c.task_id,sum(c.charge-COALESCE(r.refund,0)) AS net FROM charges c
                LEFT JOIN LATERAL (SELECT sum(amount) AS refund FROM credit_transactions_v2
                    WHERE type='refund' AND teacher_id=c.teacher_id AND reference_id=c.transaction_id::text) r ON true GROUP BY c.task_id
            ), usage AS (
                SELECT u.browser_task_id AS task_id,count(*) AS calls,
                       sum(input_tokens+cache_read_tokens+cache_write_tokens) AS input_tokens,
                       sum(output_tokens) AS output_tokens,sum(web_search_calls) AS searches,
                       sum(tool_cost_usd) AS tool_fees,sum(CASE WHEN measured THEN cost_usd ELSE tool_cost_usd END) AS metered,
                       count(*) FILTER (WHERE NOT measured) AS unmeasured,
                       count(billed_usd) AS reconciled,sum(billed_usd) AS billed
                FROM llm_usage u JOIN cohort t ON t.task_id=u.browser_task_id AND t.teacher_id=u.teacher_id
                GROUP BY u.browser_task_id
            )
            SELECT t.task_id::text,t.teacher_id::text,t.started_at,t.kind,
                r.steps AS site_steps, r.checkpoint AS site_checkpoints,
                floor(COALESCE(timer.active_ms/1000.0+CASE WHEN timer.phase='working'
                        THEN GREATEST(0,extract(epoch FROM now()-timer.changed_at)) ELSE 0 END,
                    r.active_ms/1000.0+CASE WHEN r.state='working' THEN GREATEST(0,extract(epoch FROM now()-r.changed_at)) ELSE 0 END))::bigint AS active_seconds,
                floor(COALESCE(timer.waiting_ms/1000.0+CASE WHEN timer.phase='waiting'
                        THEN GREATEST(0,extract(epoch FROM now()-timer.changed_at)) ELSE 0 END,
                    r.waiting_ms/1000.0+CASE WHEN r.state IN ('paused','waiting') THEN GREATEST(0,extract(epoch FROM now()-r.changed_at)) ELSE 0 END))::bigint AS waiting_seconds,
                round(extract(epoch FROM (t.material_ready_at-t.material_selected_at)))::int AS generation_seconds,
                CASE WHEN t.outcome IN ('blocked','uncertain','stopped') THEN t.outcome
                     WHEN t.outcome='active' AND t.last_step='clarification' THEN 'needs_input'
                     WHEN m.failed THEN 'failed'
                     WHEN m.n>0 AND NOT m.ready THEN 'generating'
                     WHEN t.last_step IN ('make_material','make_video_worksheet','make_video_slides') AND m.ready THEN 'completed'
                     WHEN t.outcome='completed' AND t.kind IN ('make_material','make_video_worksheet','make_video_slides')
                          AND m.n IS NULL THEN 'unverified'
                     ELSE t.outcome END AS outcome,
                COALESCE(m.n,0) AS artifacts, m.completed_templates, COALESCE(c.net,0) AS credits_used,
                COALESCE(u.calls,0) AS calls, COALESCE(u.searches,0) AS web_search_calls,
                COALESCE(u.input_tokens,0) AS input_tokens, COALESCE(u.output_tokens,0) AS output_tokens,
                COALESCE(u.tool_fees,0) AS tool_fees_usd, COALESCE(u.metered,0) AS known_metered_usd,
                CASE WHEN u.calls>0 AND u.unmeasured=0 THEN u.metered
                     WHEN u.calls IS NULL AND t.refused_before_call THEN 0 END AS metered_usd,
                CASE WHEN u.calls>0 AND u.reconciled=u.calls THEN u.billed
                     WHEN u.calls IS NULL AND t.refused_before_call THEN 0 END AS actual_usd
            FROM cohort t LEFT JOIN browser_site_runs r USING(task_id) LEFT JOIN browser_task_timing timer USING(task_id)
            LEFT JOIN artifacts m USING(task_id) LEFT JOIN usage u USING(task_id)
            LEFT JOIN credits c USING(task_id) ORDER BY t.started_at,t.task_id
        """, (start, end, teacher_id, teacher_id))
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            templates = row.pop("completed_templates") or []
            row["projected_credits"] = sum(estimate_cost(template or "worksheet", versions) for template, versions in templates
                                           if template != "slide_deck")
        return rows


def calls(month):
    with transaction() as cur:
        cur.execute("""SELECT t.task_id::text,u.usage_id::text,u.provider_response_id,u.created_at,
                       u.model,u.agent,u.input_tokens,u.cache_read_tokens,u.cache_write_tokens,u.output_tokens,
                       u.web_search_calls,u.tool_cost_usd,u.measured,
                       CASE WHEN u.measured THEN u.cost_usd END AS metered_usd,u.billed_usd,
                       u.billing_reference
                       FROM llm_usage u JOIN browser_pilot_tasks t
                         ON t.task_id=u.browser_task_id AND t.teacher_id=u.teacher_id
                       WHERE t.started_at >= %s::date::timestamp AT TIME ZONE 'UTC'
                       AND t.started_at < %s::date::timestamp AT TIME ZONE 'UTC'
                       ORDER BY t.started_at,u.created_at,u.usage_id""", period(month))
        return cur.fetchall()
