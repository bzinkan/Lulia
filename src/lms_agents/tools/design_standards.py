"""Resolve standards in Design Studio and the interactive suggestion endpoint."""

from fastapi import HTTPException
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.course_standards import course_catalog
from src.lms_agents.tools.grade_levels import grade_label, grade_span
from src.lms_agents.tools.standards_match import code_key, rank_topic_candidates, resolve_standard_rows
from src.lms_agents.tools.topic_standards import match as match_catalog


def design_standards(req, teacher_id: str, conn) -> list[dict]:
    """Use one closed list for suggestions, the prompt and the returned metadata."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """SELECT t.state_code, c.grade_level, c.subject, c.course_id
                 FROM teachers t LEFT JOIN classes c ON c.teacher_id = t.teacher_id AND c.class_id = %s::uuid
                WHERE t.teacher_id = %s::uuid AND (%s::uuid IS NULL OR c.class_id IS NOT NULL)""",
            (req.class_id, teacher_id, req.class_id),
        )
        context = cur.fetchone()
        if not context:
            raise HTTPException(status_code=404, detail="Class or teacher not found")
        course = course_catalog(cur, teacher_id, req.class_id) if context["course_id"] else None
        req.grade = grade_label(context["grade_level"] or req.grade) or ""
        req.subject = ((course or {}).get("subject") or context["subject"] or req.subject).strip()
        if not req.subject or not grade_span(req.grade):
            return []
        scope = dict(teacher_id=teacher_id, state_code=(context["state_code"] or "").strip().upper() or None,
                     grade=req.grade, subject=req.subject)
        codes = [c.strip() for c in req.standards if c.strip()]
        if course is not None:
            # An unmapped course has an empty scope. Explicit selections identify
            # the intended edition even when two active lists share a code.
            rows = course["standards"]
            if course["source"] != "teacher":
                resolved = resolve_standard_rows(cur, [r["code"] for r in rows], **scope)
                rows = [r for r in rows if resolved.get(r["code"], {}).get("standard_id") == r["standard_id"]]
        else:
            if not req.standards:
                _, candidates = rank_topic_candidates(cur, req.topic, **scope)
                codes = [r["code"] for r in candidates]
            # Ranking only finds candidates. Resolve their complete code groups
            # before the model sees them, including when no state is configured.
            rows = list(resolve_standard_rows(cur, codes, **scope).values())

        grouped = {}
        for row in rows:
            grouped.setdefault(code_key(row["code"]), {})[row["standard_id"]] = row
        unique = {key: next(iter(group.values())) for key, group in grouped.items() if len(group) == 1}
        if req.standards:
            wanted = dict.fromkeys(code_key(c) for c in req.standards)
            return [{**unique[key], "domain": unique[key].get("domain") or unique[key].get("strand")}
                    for key in wanted if key in unique]

        selected = match_catalog(req.topic, candidates=list(unique.values()), **scope)["matches"]
        if not selected:
            return []
        cur.execute("SELECT framework_id::text, priority FROM standards_frameworks WHERE framework_id = ANY(%s::uuid[])",
                    ([r["framework_id"] for r in selected],))
        priorities = {r["framework_id"]: r["priority"] for r in cur.fetchall()}
        return [{**row, "domain": row.get("domain") or row.get("strand"),
                 "priority": priorities.get(row["framework_id"])} for row in selected]
