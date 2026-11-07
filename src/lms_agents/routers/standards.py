"""
Standards routes — three-tier query with priority ordering.

Tier 1 (Custom) > Tier 2 (State) > Tier 3 (National).
"""
from src.lms_agents.tools.claude_client import get_client, response_text
import json
import logging
import re
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
import psycopg2
import psycopg2.extras
import os

from src.lms_agents.tools.grade_levels import grade_overlap_sql

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.rate_limit import limiter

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
    conn=Depends(get_db),
):
    """List all standards frameworks, ordered by tier priority."""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    if tier:
        cur.execute(
            """SELECT framework_id, name, tier, state_code, authority,
                      subjects_covered, grade_range, is_active, priority
               FROM standards_frameworks
               WHERE tier = %s AND is_active = true
               ORDER BY priority ASC, name ASC""",
            (tier,),
        )
    else:
        cur.execute(
            """SELECT framework_id, name, tier, state_code, authority,
                      subjects_covered, grade_range, is_active, priority
               FROM standards_frameworks
               WHERE is_active = true
               ORDER BY priority ASC, name ASC""",
        )
    rows = cur.fetchall()
    cur.close()
    return {"frameworks": [dict(r) for r in rows]}


@router.get("/standards")
async def query_standards(
    subject: Optional[str] = Query(None, description="Filter by subject (Math, ELA, Science)"),
    grade: Optional[str] = Query(None, description="Filter by grade level (K, 1-12)"),
    framework_id: Optional[str] = Query(None, description="Filter by specific framework"),
    state_code: Optional[str] = Query(None, description="Filter by state code (OH, CA, etc.)"),
    code: Optional[str] = Query(None, description="Search by standard code (partial match)"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    conn=Depends(get_db),
):
    """
    Query standards with three-tier priority ordering.

    Results are ordered by framework priority (1=custom, 2=state, 3=national)
    so that the highest-priority standards appear first.
    """
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    conditions = ["f.is_active = true"]
    params: list = []

    if subject:
        conditions.append("s.subject ILIKE %s")
        params.append(f"%{subject}%")
    if grade:
        gsql, gparams = grade_overlap_sql("s.grade_level", grade)
        conditions.append(gsql)
        params.extend(gparams)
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
            ORDER BY f.priority ASC, s.code ASC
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
# Words teachers add to a topic that say nothing about WHICH standard it is
# ("fractions review", "weather unit", "the water cycle").
_MATCH_STOP_WORDS = frozenset({
    "the", "and", "for", "with", "about", "into", "from", "that", "this", "these",
    "those", "what", "when", "how", "why", "are", "our", "your", "their", "lesson",
    "lessons", "unit", "units", "week", "grade", "students", "student", "intro",
    "introduction", "review", "practice", "worksheet", "worksheets", "activity",
    "activities", "quiz", "test",
})
_MATCH_WEAK_SCORE = 0.15   # below this share of words hit, the keyword pass is not trusted
_MATCH_HAIKU_POOL = 80     # candidates handed to Haiku in stage 2

# One key per standard however a framework spells the code: the Common Core
# prefix is dropped (CCSS.Math.Content.3.NF.A.2 -> 3.NF.A.2) and NGSS
# performance expectations are dashed (3.ESS3.1 -> 3-ESS3-1). Mirrors
# tools.worksheet_library.candidate_codes so the matcher and the Print & Go
# library strip agree on what "the same code" means.
_CODE_KEY_SQL = (
    "upper(regexp_replace("
    r"regexp_replace(s.code, '^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?', '', 'i'), "
    r"'^(K|\d{1,2}|MS|HS|\d-\d)[.-]([A-Za-z]{2,4}\d)[.-](\d+)$', '\1-\2-\3'))"
)
# List-item nodes imported alongside the state frameworks ("[2]", "a.", "1.",
# "•") are rows in `standards` but useless as chips; they sort after real codes.
_CODE_LOOKS_REAL_SQL = (
    "((s.code ~ '[A-Za-z]' OR s.code ~ '[0-9][.:/-][0-9]') "
    "AND length(regexp_replace(s.code, '[^A-Za-z0-9]', '', 'g')) >= 2)"
)


def _match_stems(topic: str) -> list[str]:
    """Search stems for a free-text topic: lower-cased words of 3+ letters, stop
    words dropped, plurals trimmed ("hazards" -> "hazard", "boxes" -> "box",
    "stories" -> "stor") so a substring match also catches the singular.
    Falls back to the raw words when every word is a stop word."""
    words = [w for w in re.split(r"[\s,;/]+", topic.lower()) if len(w) >= 3]
    kept = [w for w in words if w not in _MATCH_STOP_WORDS] or words
    stems: list[str] = []
    for w in kept:
        stem = w
        if w.endswith("ies") and len(w) >= 7:
            stem = w[:-3]
        elif w.endswith("es") and len(w) >= 5 and w[-3] in "sxzh":
            stem = w[:-2]
        elif w.endswith("s") and not w.endswith("ss") and len(w) >= 4:
            stem = w[:-1]
        if stem not in stems:
            stems.append(stem)
    return stems


def _like_param(stem: str) -> str:
    """`%stem%` with LIKE metacharacters escaped (default `\\` escape)."""
    esc = stem.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def _description_key(description: Optional[str]) -> str:
    """Letters and digits only, so re-typed copies of one standard compare equal.
    Short strings return "" and are never treated as duplicates."""
    key = re.sub(r"[^a-z0-9]+", "", (description or "").lower())
    return key if len(key) >= 20 else ""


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

    Two-stage:
      1) Cheap keyword scoring in SQL against description + code + domain.
      2) If the best score is weak (< 0.15), call Haiku to pick from the
         top-ranked candidates.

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
    stems = _match_stems(topic)
    patterns = [_like_param(s) for s in stems]

    conditions = ["f.is_active = true"]
    where_params: list = []
    if subject:
        conditions.append("s.subject ILIKE %s")
        where_params.append(f"%{subject}%")
    if grade:
        gsql, gparams = grade_overlap_sql("s.grade_level", grade)
        conditions.append(gsql)
        where_params.extend(gparams)

    rank_params: list = []
    if state_code:
        sc = state_code.upper()
        conditions.append("(f.state_code = %s OR f.tier = 'national')")
        where_params.append(sc)
        rank_sql = "CASE WHEN f.state_code = %s THEN 0 WHEN f.tier = 'national' THEN 1 ELSE 2 END"
        rank_params.append(sc)
        # The class's own framework first, then how well the words matched.
        primary = ["framework_rank", "hits DESC"]
    else:
        rank_sql = "CASE WHEN f.tier = 'custom' THEN 0 WHEN f.tier = 'national' THEN 1 ELSE 2 END"
        # Best keyword match first; national beats an arbitrary state on ties.
        primary = ["hits DESC", "framework_rank"]

    # Which row stands for a code shared by several frameworks (same primary
    # keys, then a stable tail), and the final order of the distinct codes.
    representative_order = ", ".join(
        f"sc.{k}" for k in primary + ["state_code NULLS FIRST", "standard_id"]
    )
    final_order = ", ".join(["junk"] + primary + ["adoption DESC", "code_key", "standard_id"])
    hits_sql = " + ".join("CASE WHEN s.hay LIKE %s THEN 1 ELSE 0 END" for _ in patterns) or "0"

    def fetch(cur, *, require_hit: bool, pool_size: int) -> list[dict]:
        """Distinct codes of the filtered pool, best first. With ``require_hit``
        only rows containing at least one search word are considered — that
        keeps the pool small even when subject/grade are not given."""
        extra = list(conditions)
        params: list = [*rank_params, *patterns, *where_params]
        if require_hit:
            extra.append("s.hay LIKE ANY(%s)")
            params.append(patterns)
        elif not subject and not grade and not state_code:
            # Nothing matched and there are no class filters: offer the national
            # frameworks to Haiku rather than ranking all 1.2M rows.
            extra.append("f.tier = 'national'")
        params.append(pool_size)
        sql = f"""
            WITH pool AS (
                SELECT s.standard_id, s.code, s.description, s.domain,
                       f.framework_id, f.name AS framework_name, f.tier, f.state_code,
                       {_CODE_KEY_SQL} AS code_key,
                       {rank_sql} AS framework_rank,
                       CASE WHEN {_CODE_LOOKS_REAL_SQL} THEN 0 ELSE 1 END AS junk,
                       ({hits_sql}) AS hits
                FROM (
                    SELECT st.standard_id, st.framework_id, st.code, st.description,
                           st.domain, st.subject, st.grade_level,
                           lower(coalesce(st.description, '') || ' ' || coalesce(st.code, '')
                             || ' ' || coalesce(st.domain, '')) AS hay
                    FROM standards st
                ) s
                JOIN standards_frameworks f ON s.framework_id = f.framework_id
                WHERE {" AND ".join(extra)}
            ),
            adoption AS (
                SELECT code_key, count(DISTINCT framework_id) AS adoption
                FROM pool GROUP BY code_key
            ),
            ranked AS (
                SELECT sc.*, a.adoption,
                       row_number() OVER (
                           PARTITION BY sc.code_key ORDER BY {representative_order}
                       ) AS rn
                FROM pool sc JOIN adoption a USING (code_key)
            )
            SELECT standard_id, code, description, domain, framework_name, tier, state_code, hits
            FROM ranked
            WHERE rn = 1
            ORDER BY {final_order}
            LIMIT %s
        """
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        rows = fetch(cur, require_hit=True, pool_size=max(_MATCH_HAIKU_POOL, limit * 10)) if patterns else []
        if not rows:
            # No word of the topic appears in the pool: stage 2 picks from the
            # best-ranked codes of the pool instead.
            rows = fetch(cur, require_hit=False, pool_size=_MATCH_HAIKU_POOL)
    finally:
        cur.close()

    if not rows:
        return {"matches": [], "method": "none"}

    # A framework that adopted a standard verbatim under its own code scheme
    # would otherwise show the same sentence twice; keep the first spelling.
    seen_desc: set[str] = set()
    ordered: list[dict] = []
    for r in rows:
        dkey = _description_key(r.get("description"))
        if dkey:
            if dkey in seen_desc:
                continue
            seen_desc.add(dkey)
        ordered.append(r)

    def _public(r: dict) -> dict:
        return {
            k: r.get(k)
            for k in ("standard_id", "code", "description", "domain",
                      "framework_name", "tier", "state_code")
        }

    hits = [r for r in ordered if r["hits"] > 0]
    best = max(r["hits"] for r in hits) / max(len(stems), 1) if hits else 0.0
    if hits and best >= _MATCH_WEAK_SCORE:
        return {"matches": [_public(r) for r in hits[:limit]], "method": "keyword"}

    weak = [_public(r) for r in hits[:limit]]

    # Stage 2: Haiku fallback for fuzzy matches
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"matches": weak, "method": "keyword_weak"}

    try:
        import anthropic
        client = get_client(api_key=api_key)
        # Keyword hits first, then the best-ranked codes of the pool: a stable
        # candidate list, so Haiku sees the same choices for the same topic.
        candidates = [
            {"code": r["code"], "description": (r["description"] or "")[:160]}
            for r in ordered[:_MATCH_HAIKU_POOL]
        ]
        prompt = (
            f"Topic: {topic}\n\n"
            f"Pick the {limit} standards that best match this topic. "
            f"Return ONLY a JSON array of codes, e.g. [\"5.NBT.B.5\"].\n\n"
            f"Standards:\n" + "\n".join(f"- {c['code']}: {c['description']}" for c in candidates)
        )
        msg = client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response_text(msg).strip()
        # Extract JSON array
        match = re.search(r"\[.*?\]", text, re.DOTALL)
        if match:
            picked_codes = json.loads(match.group(0))
            by_code = {r["code"]: r for r in ordered}
            picks = [_public(by_code[c]) for c in picked_codes if c in by_code]
            return {"matches": picks[:limit], "method": "haiku"}
    except Exception as e:
        log.warning(f"[Standards] Haiku match failed: {e}")

    return {"matches": weak, "method": "keyword_weak"}


@router.get("/standards/states")
async def list_states(conn=Depends(get_db)):
    """List all states that have standards loaded — for the settings dropdown."""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        """SELECT DISTINCT state_code, name, framework_id
           FROM standards_frameworks
           WHERE tier = 'state' AND is_active = true AND state_code IS NOT NULL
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
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"standards": [], "reasoning": "AI unavailable — no API key configured."}

    import anthropic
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
            model="claude-haiku-5-5",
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
            """SELECT s.standard_id, s.code, s.description, s.grade_level, s.subject,
                      s.domain, f.name AS framework_name, f.tier, f.priority
               FROM standards s
               JOIN standards_frameworks f ON s.framework_id = f.framework_id
               WHERE f.is_active = true AND s.code ILIKE %s
               ORDER BY f.priority ASC LIMIT 3""",
            (f"%{code}%",),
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
                   ORDER BY f.priority ASC LIMIT 5""",
                (f"%{term}%", *_gparams),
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
