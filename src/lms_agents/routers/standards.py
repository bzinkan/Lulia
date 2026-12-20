"""
Standards routes — three-tier query with priority ordering.

Tier 1 (Custom) > Tier 2 (State) > Tier 3 (National).
"""
from src.lms_agents.tools.model_roles import model_for
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
import json
import logging
import re
from uuid import UUID
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import psycopg2
import psycopg2.extras
import os

from src.lms_agents.tools.create_catalog import grade_filter
from src.lms_agents.tools.grade_levels import grade_overlap_sql

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.standards_match import OWN_STANDARDS_SQL, standards_subject

log = logging.getLogger(__name__)
router = APIRouter(tags=["Standards"])


def get_db():
    """Yield a pooled database connection (see tools/db.py)."""
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


@router.get("/standards/frameworks")
async def list_frameworks(
    tier: Optional[str] = Query(None, description="Filter by tier: custom, state, national"),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """The standards frameworks this teacher can use, ordered by tier priority: never another teacher's uploads."""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        f"""SELECT f.framework_id, f.name, f.tier, f.state_code, f.authority,
                   f.subjects_covered, f.grade_range, f.is_active, f.priority
            FROM standards_frameworks f
            WHERE f.is_active = true AND {OWN_STANDARDS_SQL} AND (%s::text IS NULL OR f.tier = %s)
            ORDER BY f.priority ASC, f.name ASC""",
        (teacher_id, tier, tier),
    )
    rows = cur.fetchall()
    cur.close()
    return {"frameworks": [dict(r) for r in rows]}


class FrameworkChange(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    active: Optional[bool] = None


@router.patch("/standards/frameworks/{framework_id}")
def change_own_framework(framework_id: UUID, body: FrameworkChange, teacher_id: str = Depends(require_teacher)):
    """Rename, remove or bring back standards the teacher uploaded. Nothing is deleted."""
    from src.lms_agents.tools.standards_shelf import change_framework
    try:
        return change_framework(teacher_id, str(framework_id), name=body.name, active=body.active)
    except LookupError as e:
        return JSONResponse({"error": str(e)}, status_code=404)


@router.get("/standards")
async def query_standards(
    subject: Optional[str] = Query(None, description="Filter by subject (Math, ELA, Science)"),
    grade: Optional[str] = Query(None, description="Filter by grade level (K, 1-12)"),
    framework_id: Optional[str] = Query(None, description="Filter by specific framework"),
    state_code: Optional[str] = Query(None, description="Filter by state code (OH, CA, etc.)"),
    code: Optional[str] = Query(None, description="Search by standard code (partial match)"),
    tier: Optional[Literal["state", "custom", "national"]] = None,
    curriculum_view: bool = False,
    search: Optional[str] = Query(None, max_length=160),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    Query standards with three-tier priority ordering.

    Results are ordered by framework priority (1=custom, 2=state, 3=national)
    so that the highest-priority standards appear first. Custom standards are the
    signed-in teacher's own.
    """
    if curriculum_view:
        from src.lms_agents.tools.curriculum_units import _fetch_rows, clean_standards
        from src.lms_agents.tools.grade_levels import grade_label
        from src.lms_agents.tools.standards_coverage import classroom_coverage, conflicting_codes
        from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS, code_key

        state = (state_code or "").strip().upper()
        grade = grade_label(grade)
        discipline = standards_subject(subject)
        if tier != "state" or state not in STATE_NAMES or not grade or not discipline or framework_id or code:
            return JSONResponse({"error": "Choose one state, grade and subject."}, status_code=422)
        if discipline in STANDARDS_SUBJECTS.values():
            # Evaluate the complete list shown in Curriculum before applying the
            # teacher's search. A page of eight results cannot certify an edition.
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                rows = _fetch_rows(cur, grade, discipline,
                                   "f.tier = 'state' AND f.state_code = %s AND f.uploaded_by IS NULL", (state,))
            items = clean_standards(rows, discipline)
            conflicts = conflicting_codes(items, rows)
            review = classroom_coverage(state, grade, discipline, items, conflicts=conflicts)
            blocked = set(conflicts)
            term = (search or "").strip().casefold()
            hits = [r for r in items if code_key(r["code"]) not in blocked
                    and (term in r["code"].casefold() or term in r["description"].casefold())]
            return {"standards": [{**r, "domain": r["strand"]} for r in hits[offset:offset + limit]],
                    "total": len(hits), "offset": offset, "limit": limit, "coverage": review}

    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    conditions = ["f.is_active = true", OWN_STANDARDS_SQL]
    params: list = [teacher_id]

    if subject:
        conditions.append("s.subject ILIKE %s")
        params.append(standards_subject(subject) if tier == "state" else f"%{subject}%")
    if grade:
        gsql, gparams = grade_filter(grade) if tier == "state" else grade_overlap_sql("s.grade_level", grade)
        conditions.append(gsql)
        params.extend(gparams)
    if tier:
        conditions.append("f.tier = %s")
        params.append(tier)
    if search and search.strip():
        conditions.append("(s.code ILIKE %s OR s.description ILIKE %s)")
        term = like_param(search.strip())
        params.extend([term, term])
    if framework_id:
        conditions.append("s.framework_id = %s::uuid")
        params.append(framework_id)
    if state_code:
        conditions.append("f.state_code = %s")
        params.append(state_code.upper())
    if code:
        conditions.append("s.code ILIKE %s")
        params.append(f"%{code}%")

    where = " AND ".join(conditions)
    params.extend([limit, offset])

    cur.execute(
        f"""SELECT s.standard_id, s.code, s.description, s.grade_level,
                   s.subject, s.domain, s.cluster, s.cognitive_level,
                   f.framework_id, f.name AS framework_name,
                   f.tier, f.state_code, f.priority
            FROM standards s
            JOIN standards_frameworks f ON s.framework_id = f.framework_id
            WHERE {where}
            ORDER BY f.priority ASC, s.code ASC, f.framework_id, s.standard_id
            LIMIT %s OFFSET %s""",
        params,
    )
    rows = cur.fetchall()

    # Get total count for pagination
    cur.execute(
        f"""SELECT COUNT(*)
            FROM standards s
            JOIN standards_frameworks f ON s.framework_id = f.framework_id
            WHERE {where}""",
        params[:-2],  # exclude limit/offset
    )
    total = cur.fetchone()["count"]
    cur.close()

    return {
        "standards": [dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ---------------------------------------------------------------------------
# /standards/match — deterministic keyword matcher
# ---------------------------------------------------------------------------
# The matcher itself (stop words, stemming, SQL ranking, Haiku stage) lives in
# tools/standards_match.py so the Assignment Crew can use the same ranking.
from src.lms_agents.tools.standards_match import (  # noqa: E402
    match_stems, like_param, description_key, match_topic, fallback_note,
)

# Kept under the old private names: tests import them from here.
_match_stems = match_stems
_like_param = like_param
_description_key = description_key


@router.get("/standards/match")
# Debounced on the client but called as the teacher types — still cheap in
# the hot path (stage 1) but stage 2 calls Haiku. 120/min absorbs normal
# typing bursts and keeps a loop from running away. Stage 2 is a paid call,
# so the route also requires a signed-in teacher — resolved before the DB
# dependency so an anonymous caller is rejected without touching the pool.
@limiter.limit("120/minute")
async def match_standards(
    request: Request,
    teacher_id: str = Depends(require_teacher),
    topic: str = Query(..., min_length=2, description="Free-text topic to match"),
    subject: Optional[str] = Query(None),
    grade: Optional[str] = Query(None),
    state_code: Optional[str] = Query(None),
    limit: int = Query(3, ge=1, le=10),
    conn=Depends(get_db),
):
    """
    Match a free-text topic against the filtered standards pool.

    Staged (tools/standards_match.py):
      1) Cheap keyword scoring in SQL against description + code + domain;
         only rows that carry the topic (not one of its words) are returned.
      2) If none does, Haiku judges the pool and may answer that none fits.
      3) Then one grade down / up, then national codes; else no matches and
         a ``note`` saying so.

    Deterministic: identical parameters always return identical ``matches``
    in the same order. Every code appears once — ``limit`` counts distinct
    codes — and frameworks' re-spellings of one standard (``3.ESS3.1`` /
    ``3-ESS3-1``, ``CCSS.Math.Content.3.NF.A.2`` / ``3.NF.A.2``, or the same
    sentence under another state's code) collapse into a single entry.

    Ranking without ``state_code``: keyword hits, then national frameworks
    before states, then codes carried by more frameworks first (so the NGSS
    spelling ``3-ESS3-1`` beats a single state's variant), then code text.
    With ``state_code``: only that state's frameworks plus national ones are
    searched, the state's rows always come first (its codes are the class's
    default framework), national rows fill in only after them.

    Used by Print & Go to auto-suggest standards as the teacher types a topic.
    """
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        result = match_topic(
            cur, topic, subject=subject, grade=grade, state_code=state_code, limit=limit,
        )
    finally:
        cur.close()

    def _public(r: dict) -> dict:
        return {
            k: r.get(k)
            for k in ("standard_id", "code", "description", "domain",
                      "framework_name", "tier", "state_code")
        }

    # `fallback` / `note`: set when no code at this grade (in this state) fits
    # the topic; the matches are then the adjacent grade's, national ones, or none.
    return {
        "matches": [_public(r) for r in result["matches"]],
        "method": result["method"],
        "fallback": result.get("fallback"),
        "note": fallback_note(result.get("fallback"), topic),
    }


@router.get("/standards/states")
async def list_states(conn=Depends(get_db)):
    """List all states that have standards loaded — for the settings dropdown."""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """SELECT DISTINCT state_code, name, framework_id
           FROM standards_frameworks f
           WHERE tier = 'state' AND is_active = true AND state_code IS NOT NULL AND f.uploaded_by IS NULL
             AND EXISTS (SELECT 1 FROM standards s WHERE s.framework_id = f.framework_id)
           ORDER BY state_code ASC""",
    )
    rows = cur.fetchall()
    cur.close()
    return {"states": [dict(r) for r in rows]}


@router.get("/standards/retrieve")
async def retrieve_aligned_content(
    code: str = Query(..., description="Standard code to retrieve content for"),
    grade: str = Query(None, description="Grade level (K, 1-12) for filtering"),
    subject: str = Query(None, description="Subject filter"),
    top_k: int = Query(10, ge=1, le=50, description="Max results"),
):
    """Retrieve content chunks aligned to a specific standard."""
    from src.lms_agents.tools.standards_alignment import (
        retrieve_for_standard,
        retrieve_for_teaching_assignment,
        _grade_to_band,
    )

    try:
        if grade:
            results = retrieve_for_teaching_assignment(
                standard_codes=[code],
                grade=grade,
                subject=subject or "",
                top_k=top_k,
            )
        else:
            results = retrieve_for_standard(
                standard_code=code,
                grade_band=None,
                subject=subject,
                top_k=top_k,
            )

        # Serialize UUIDs and other non-JSON types
        for r in results:
            for k, v in r.items():
                if hasattr(v, "hex"):  # UUID
                    r[k] = str(v)

        return {"results": results, "count": len(results), "code": code}
    except Exception as e:
        log.warning(f"[Standards] Retrieval failed: {e}")
        return {"results": [], "count": 0, "code": code, "error": str(e)}


class SuggestStandardsRequest(BaseModel):
    description: str = ""
    subject: str = "Mathematics"
    grade: str = "4"
    worksheet_content: list[dict] = []


@router.post("/standards/suggest")
# Always hits Haiku — no local fallback — so cap more aggressively than
# /match. 30/min is a comfortable headroom for interactive use. Requires a
# signed-in teacher for the same reason: every call costs money.
@limiter.limit("30/minute")
async def suggest_standards(
    request: Request,
    req: SuggestStandardsRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    AI-powered standards suggestion. Accepts either:
    - A text description of what the teacher is teaching
    - The worksheet components (we extract question/instruction text)
    Uses Claude Haiku to identify likely standard codes, then matches against the DB.
    """
    # Build context from worksheet content and/or description
    content_texts = []
    if req.description:
        content_texts.append(f"Teacher description: {req.description}")
    for comp in req.worksheet_content:
        for key in ("question", "text", "html", "sentence", "statement", "problem"):
            val = comp.get("config", comp).get(key, "")
            if val and len(val) > 3:
                content_texts.append(val)

    if not content_texts:
        return {"standards": [], "reasoning": "No content provided to analyze."}

    combined = "\n".join(content_texts[:20])  # Cap to avoid huge prompts

    # Ask Claude to identify standards
    api_key = llm_api_key()
    if not api_key:
        return {"standards": [], "reasoning": "AI unavailable — no API key configured."}

    client = get_client(api_key=api_key)

    prompt = f"""You are an expert curriculum standards specialist. Analyze the following worksheet content and identify the most relevant educational standards.

Subject: {req.subject}
Grade Level: {req.grade}

Worksheet content:
{combined}

Return a JSON object with:
- "codes": array of 3-8 standard codes that best match (e.g. ["4.NF.1", "4.NF.2", "CCSS.MATH.CONTENT.4.NF.A.1"])
- "search_terms": array of 2-4 keyword phrases to search a standards database (e.g. ["equivalent fractions", "number line fractions"])
- "reasoning": one sentence explaining why these standards apply

Return ONLY the JSON object."""

    try:
        resp = client.messages.create(
            model=model_for("fast"),
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response_text(resp).strip()
        # Parse JSON from response
        import re
        text = re.sub(r"^```(?:json)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
        ai_result = json.loads(text)
    except Exception as e:
        log.warning(f"[Standards] AI suggestion failed: {e}")
        return {"standards": [], "reasoning": f"AI analysis failed: {e}"}

    codes = ai_result.get("codes", [])
    search_terms = ai_result.get("search_terms", [])
    reasoning = ai_result.get("reasoning", "")

    # Search DB for matching standards
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    matched = []

    # First: try exact code matches
    for code in codes:
        cur.execute(
            f"""SELECT s.standard_id, s.code, s.description, s.grade_level, s.subject,
                      s.domain, f.name AS framework_name, f.tier, f.priority
               FROM standards s
               JOIN standards_frameworks f ON s.framework_id = f.framework_id
               WHERE f.is_active = true AND s.code ILIKE %s AND {OWN_STANDARDS_SQL}
               ORDER BY f.priority ASC LIMIT 3""",
            (f"%{code}%", teacher_id),
        )
        matched.extend([dict(r) for r in cur.fetchall()])

    # Then: keyword search if we need more results
    if len(matched) < 3:
        _gsql, _gparams = grade_overlap_sql("s.grade_level", req.grade)
        for term in search_terms:
            cur.execute(
                f"""SELECT s.standard_id, s.code, s.description, s.grade_level, s.subject,
                          s.domain, f.name AS framework_name, f.tier, f.priority
                   FROM standards s
                   JOIN standards_frameworks f ON s.framework_id = f.framework_id
                   WHERE f.is_active = true
                     AND s.description ILIKE %s
                     AND {_gsql}
                     AND {OWN_STANDARDS_SQL}
                   ORDER BY f.priority ASC LIMIT 5""",
                (f"%{term}%", *_gparams, teacher_id),
            )
            matched.extend([dict(r) for r in cur.fetchall()])

    cur.close()

    # Deduplicate by standard_id
    seen = set()
    unique = []
    for s in matched:
        sid = s["standard_id"]
        if sid not in seen:
            seen.add(sid)
            unique.append(s)

    return {
        "standards": unique[:10],
        "reasoning": reasoning,
        "ai_codes": codes,
    }
