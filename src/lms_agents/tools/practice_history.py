"""Read-only, class-scoped practice evidence shared by the dashboard and Lulia's model clients."""
from datetime import timedelta

from src.lms_agents.config import feature_flags
from src.lms_agents.tools.lulia_drafts import local_today


def enabled_providers(mode):
    return [p for p, modes in feature_flags.report_share_modes().items()
            if p in ("ixl", "quill") and mode in modes]


def class_growth_context(cur, teacher_id, class_id, report_id):
    """A bounded class summary for follow-up material; named learners and their scores stay out."""
    if (not feature_flags.browser_assistant_enabled(teacher_id, cur=cur) or "ixl" not in enabled_providers("growth")
            or "ixl" not in feature_flags.browser_report_providers()):
        return None
    cur.execute("""SELECT r.subject,r.grade,r.date_from,r.date_to,r.target,r.skills
                   FROM class_growth_reports r JOIN classes c ON c.class_id=r.class_id AND c.teacher_id=r.teacher_id
                   WHERE r.id=%s AND r.teacher_id=%s AND r.class_id=%s AND c.archived_at IS NULL""",
                (str(report_id), str(teacher_id), str(class_id)))
    row = cur.fetchone()
    if not row:
        return None
    # Use the same minimum recorded-learner count as the single class fact workflow.
    covered = [s for s in row["skills"] if s["scored"] >= 5]
    covered.sort(key=lambda s: (-s["below"], -s["scored"], s["skill"]))
    return {"provider": "ixl", "subject": row["subject"], "grade": row["grade"],
            "date_from": row["date_from"].isoformat(), "date_to": row["date_to"].isoformat(),
            "target": row["target"], "skills": covered[:12]}


def usage_insights(cur, scope, *, for_planner=False):
    today = local_today(cur, scope[0])
    growth = enabled_providers("growth")
    lessons = enabled_providers("lessons")
    report_sources = sorted(set(lessons) | ({"ixl"} if "ixl" in growth else set()))
    cur.execute("""SELECT provider,kind,host,COUNT(DISTINCT day) AS days FROM practice_memory_events
                   WHERE teacher_id=%s AND class_id=%s AND day BETWEEN %s AND %s
                     AND ((kind='student_plan_reviewed' AND provider=ANY(%s))
                       OR (kind='report_reviewed' AND provider=ANY(%s))
                       OR (kind='material_created' AND provider=ANY(%s))
                       OR (provider='site' AND kind='practice_verified'))
                   GROUP BY GROUPING SETS ((provider,kind,host),(provider))
                   HAVING COUNT(DISTINCT day)>=2 AND (GROUPING(kind)=0 OR provider<>'site')
                   ORDER BY COUNT(DISTINCT day) DESC,host""",
                (*scope, today - timedelta(days=29), today, growth, report_sources, lessons))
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


def site_work_context(cur, scope, run_id=None):
    """Only confirmed and read-only results supply instructional evidence for later model calls."""
    if not feature_flags.browser_assistant_enabled(scope[0], cur=cur):
        return []
    query = """SELECT status,summary,recommendation FROM site_work_results WHERE teacher_id=%s AND class_id=%s
               AND status IN ('complete','verified')"""
    args = scope
    if run_id is not None:
        query += " AND run_id=%s"
        args = (*args, str(run_id))
    cur.execute(query + " ORDER BY created_at DESC,run_id LIMIT 3", args)
    return [dict(row) for row in cur.fetchall()]


def planner_context(cur, teacher_id, class_id, roster, student_ids=()):
    """Bounded instructional evidence for the teacher's active class, with roster tokens only."""
    scope = (str(teacher_id), str(class_id))
    if not feature_flags.browser_assistant_enabled(teacher_id, cur=cur):
        return {"plans": [], "insights": []}
    cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL FOR SHARE", scope)
    if not cur.fetchone():
        return {"plans": [], "insights": []}
    relevant = [str(s) for s in student_ids if str(s) in roster.by_student_id]
    plans = []
    if relevant:
        cur.execute("""SELECT p.student_id::text, p.provider, p.skill, p.evidence_kind, p.teacher_confirmed_at, p.created_at
                       FROM student_practice_plans p JOIN students s
                            ON s.student_id=p.student_id AND s.class_id=p.class_id AND s.active
                       WHERE p.teacher_id=%s AND p.class_id=%s AND p.provider=ANY(%s)
                            AND p.student_id=ANY(%s::uuid[]) ORDER BY p.created_at DESC,p.id LIMIT 8""",
                    (*scope, enabled_providers("growth"), relevant))
        for row in cur.fetchall():
            plans.append((row["created_at"], {
                "student": roster.by_student_id[row["student_id"]], "provider": row["provider"],
                "skill": row["skill"], "evidence_kind": row["evidence_kind"],
                "status": "teacher_reported" if row["teacher_confirmed_at"] else "prepared"}))
        if "ixl" in enabled_providers("growth"):
            # Edited goals can mention an individual assessment result. Keep their text in the teacher's report.
            cur.execute("""SELECT m.student_id::text,m.skill,r.created_at,r.date_to
                           FROM class_growth_members m JOIN class_growth_reports r ON m.report_id=r.id
                           JOIN students s ON s.student_id=m.student_id AND s.class_id=r.class_id AND s.active
                           WHERE r.teacher_id=%s AND r.class_id=%s AND m.student_id=ANY(%s::uuid[])
                             AND m.status='reviewed' AND m.goal IS NOT NULL
                           ORDER BY r.created_at DESC,r.id LIMIT 8""", (*scope, relevant))
            for row in cur.fetchall():
                plans.append((row["created_at"], {
                    "student": roster.by_student_id[row["student_id"]], "provider": "ixl", "skill": row["skill"],
                    "evidence_kind": "class_growth_report", "status": "prepared",
                    "period_end": row["date_to"].isoformat()}))
        plans.sort(key=lambda pair: pair[0], reverse=True)
    # Opt-out deletes the preference and cascades to all of this scope's observations.
    context = {"plans": [plan for _, plan in plans[:8]], "insights": usage_insights(cur, scope, for_planner=True)}
    if history := site_work_context(cur, scope):
        context["site_work"] = history
    return context
