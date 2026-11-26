"""Read-only, class-scoped practice evidence shared by the dashboard and Lulia's model clients."""
from datetime import timedelta

from src.lms_agents.config import feature_flags
from src.lms_agents.tools.lulia_drafts import local_today


def enabled_providers(mode):
    return [p for p, modes in feature_flags.report_share_modes().items()
            if p in ("ixl", "quill") and mode in modes]


def usage_insights(cur, scope, *, for_planner=False):
    today = local_today(cur, scope[0])
    cur.execute("""SELECT provider,kind,host,COUNT(DISTINCT day) AS days FROM practice_memory_events
                   WHERE teacher_id=%s AND class_id=%s AND day BETWEEN %s AND %s
                     AND ((kind='student_plan_reviewed' AND provider=ANY(%s))
                       OR (kind IN ('report_reviewed','material_created') AND provider=ANY(%s))
                       OR (provider='site' AND kind='practice_verified'))
                   GROUP BY GROUPING SETS ((provider,kind,host),(provider))
                   HAVING COUNT(DISTINCT day)>=2 AND (GROUPING(kind)=0 OR provider<>'site')
                   ORDER BY COUNT(DISTINCT day) DESC,host""",
                (*scope, today - timedelta(days=29), today, enabled_providers("growth"), enabled_providers("lessons")))
    rows = cur.fetchall()
    days = {(r["provider"], r["kind"]): r["days"] for r in rows if r["provider"] != "site"}
    result = []
    for provider, label in (("ixl", "IXL"), ("quill", "Quill")):
        if count := days.get((provider, "student_plan_reviewed")):
            activity = f"reviewed individual {label} practice plans"
            suggestion = "Compare a new diagnostic with an earlier plan before selecting more practice."
        elif count := days.get((provider, "report_reviewed")):
            activity = f"reviewed {label} class reports"
            suggestion = ("Open a student's IXL Diagnostic Action Plan to review its recommended skills."
                          if provider == "ixl" else "Check Quill's diagnostic recommendations for a relevant activity pack.")
        elif count := days.get((provider, "material_created")):
            activity = f"started materials using {label} evidence"
            suggestion = "Use recent results to decide which practice to revisit in your next lesson."
        elif count := days.get((provider, None)):
            activity = f"used {label} evidence"
            suggestion = "Compare the practice target with a recent report before choosing the next activity."
        else:
            continue
        result.append({"provider": provider, "text": f"You {activity} with Lulia on {count} days in the past 30 days. {suggestion}"})
    for row in rows:
        if row["provider"] != "site":
            continue
        site = "one teaching site" if for_planner else row["host"]
        insight = {"provider": "site", "text":
                   f"Lulia saw a practice assignment confirmed on {site} on {row['days']} days in the past 30 days. "
                   "Review the recent practice results before deciding what to teach next."}
        if not for_planner:
            insight["host"] = site
        result.append(insight)
        if for_planner:
            break  # One representative observation, without a school-specific hostname.
    return result


def planner_context(cur, teacher_id, class_id, roster, student_ids=()):
    """Bounded instructional evidence for the teacher's active class, with roster tokens only."""
    scope = (str(teacher_id), str(class_id))
    if not feature_flags.browser_assistant_enabled():
        return {"plans": [], "insights": []}
    cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL FOR SHARE", scope)
    if not cur.fetchone():
        return {"plans": [], "insights": []}
    relevant = [str(s) for s in student_ids if str(s) in roster.by_student_id]
    plans = []
    if relevant:
        cur.execute("""SELECT p.student_id::text, p.provider, p.skill, p.evidence_kind, p.teacher_confirmed_at
                       FROM student_practice_plans p JOIN students s
                            ON s.student_id=p.student_id AND s.class_id=p.class_id AND s.active
                       WHERE p.teacher_id=%s AND p.class_id=%s AND p.provider=ANY(%s)
                            AND p.student_id=ANY(%s::uuid[]) ORDER BY p.created_at DESC,p.id LIMIT 8""",
                    (*scope, enabled_providers("growth"), relevant))
        for row in cur.fetchall():
            plans.append({"student": roster.by_student_id[row["student_id"]], "provider": row["provider"],
                          "skill": row["skill"], "evidence_kind": row["evidence_kind"],
                          "status": "teacher_reported" if row["teacher_confirmed_at"] else "prepared"})
    # Opt-out deletes the preference and cascades to all of this scope's observations.
    return {"plans": plans, "insights": usage_insights(cur, scope, for_planner=True)}
