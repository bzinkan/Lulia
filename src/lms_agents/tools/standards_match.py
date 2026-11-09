"""
Topic -> standards matcher shared by ``GET /standards/match`` and the
Assignment Crew's Curriculum Agent.

Two stages, deterministic:
  1. Keyword scoring in SQL over description + code + domain, one entry per
     code (frameworks' re-spellings of a standard collapse into one row).
  2. If the best keyword score is weak, Haiku picks from the ranked pool.

``match_topic()`` returns ``{"matches": [...], "method": ...}`` where each match
carries standard_id, code, description, domain, grade_level, subject,
framework_name, tier, state_code and hits. Callers decide what to expose.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Optional

from src.lms_agents.tools.grade_levels import grade_overlap_sql

log = logging.getLogger(__name__)

MATCH_STOP_WORDS = frozenset({
    "the", "and", "for", "with", "about", "into", "from", "that", "this", "these",
    "those", "what", "when", "how", "why", "are", "our", "your", "their", "lesson",
    "lessons", "unit", "units", "week", "grade", "students", "student", "intro",
    "introduction", "review", "practice", "worksheet", "worksheets", "activity",
    "activities", "quiz", "test",
})
MATCH_WEAK_SCORE = 0.15   # below this share of words hit, the keyword pass is not trusted
MATCH_HAIKU_POOL = 80     # candidates handed to Haiku in stage 2

# Python twin of CODE_KEY_SQL below, so a code spelled by the content JSON
# (4.NF.A.2) finds the row a framework spells with a prefix (CCSS.Math.Content.4.NF.A.2).
_CODE_PREFIX_RE = re.compile(r"^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?", re.IGNORECASE)
_NGSS_RE = re.compile(r"^(K|\d{1,2}|MS|HS|\d-\d)[.-]([A-Za-z]{2,4}\d)[.-](\d+)$")


def code_key(code: str) -> str:
    c = _CODE_PREFIX_RE.sub("", str(code or "").strip())
    c = _NGSS_RE.sub(r"\1-\2-\3", c)
    return c.upper()


def lookup_standard_descriptions(cur: Any, codes: list[str]) -> dict[str, str]:
    """{code as given: description} for the codes given, matched on the code key
    so spellings with or without the Common Core prefix agree. When several
    frameworks carry the same code the shortest description wins. Pass
    ``cur=None`` to open (and close) a connection here."""
    wanted = [str(c).strip() for c in codes or [] if c and str(c).strip()]
    if not wanted:
        return {}
    by_key: dict[str, list[str]] = {}
    for c in wanted:
        by_key.setdefault(code_key(c), []).append(c)
    sql = (
        f"SELECT {CODE_KEY_SQL} AS code_key, s.description FROM standards s "
        f"WHERE {CODE_KEY_SQL} = ANY(%s) AND s.description IS NOT NULL AND s.description <> '' "
        "ORDER BY 1, length(s.description)"
    )
    own = cur is None
    conn = None
    if own:
        from src.lms_agents.tools.db import get_connection
        conn = get_connection()
        cur = conn.cursor()
    try:
        cur.execute(sql, (list(by_key),))
        rows = cur.fetchall()
    finally:
        if own:
            cur.close()
            conn.close()
    out: dict[str, str] = {}
    for row in rows:
        key, desc = (row["code_key"], row["description"]) if isinstance(row, dict) else (row[0], row[1])
        for spelled in by_key.get(key, []):
            out.setdefault(spelled, str(desc).strip())
    return out

# One key per standard however a framework spells the code: the Common Core
# prefix is dropped (CCSS.Math.Content.3.NF.A.2 -> 3.NF.A.2) and NGSS
# performance expectations are dashed (3.ESS3.1 -> 3-ESS3-1). Mirrors
# tools.worksheet_library.candidate_codes so the matcher and the Print & Go
# library strip agree on what "the same code" means.
CODE_KEY_SQL = (
    "upper(regexp_replace("
    r"regexp_replace(s.code, '^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?', '', 'i'), "
    r"'^(K|\d{1,2}|MS|HS|\d-\d)[.-]([A-Za-z]{2,4}\d)[.-](\d+)$', '\1-\2-\3'))"
)
# List-item nodes imported alongside the state frameworks ("[2]", "a.", "1.",
# "•") are rows in `standards` but useless as chips; they sort after real codes.
CODE_LOOKS_REAL_SQL = (
    "((s.code ~ '[A-Za-z]' OR s.code ~ '[0-9][.:/-][0-9]') "
    "AND length(regexp_replace(s.code, '[^A-Za-z0-9]', '', 'g')) >= 2)"
)

MATCH_COLUMNS = ("standard_id", "code", "description", "domain", "grade_level", "subject",
                 "framework_name", "tier", "state_code")


def match_stems(topic: str) -> list[str]:
    """Search stems for a free-text topic: lower-cased words of 3+ letters, stop
    words dropped, plurals trimmed ("hazards" -> "hazard", "boxes" -> "box",
    "stories" -> "stor") so a substring match also catches the singular.
    Falls back to the raw words when every word is a stop word."""
    words = [w for w in re.split(r"[\s,;/]+", topic.lower()) if len(w) >= 3]
    kept = [w for w in words if w not in MATCH_STOP_WORDS] or words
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


def like_param(stem: str) -> str:
    """`%stem%` with LIKE metacharacters escaped (default `\\` escape)."""
    esc = stem.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def description_key(description: Optional[str]) -> str:
    """Letters and digits only, so re-typed copies of one standard compare equal.
    Short strings return "" and are never treated as duplicates."""
    key = re.sub(r"[^a-z0-9]+", "", (description or "").lower())
    return key if len(key) >= 20 else ""


# `standards.subject` uses four core names. Classes and work orders say
# "Mathematics", "English Language Arts", "Social Studies"...; "Mathematics"
# ILIKE-matched nothing, so every class with that subject got no codes.
STANDARDS_SUBJECTS = {"math": "Math", "ela": "ELA", "science": "Science", "social": "Social Studies"}


def standards_subject(subject: Optional[str]) -> Optional[str]:
    """The `standards.subject` value for a class/work-order subject, or the
    text as given when it is not one of the four core subjects."""
    if not subject:
        return None
    from src.lms_agents.tools.pedagogy_director import _normalize_subject
    canon = _normalize_subject(subject)
    return STANDARDS_SUBJECTS.get(canon, subject)


def rank_topic_candidates(
    cur: Any,
    topic: str,
    *,
    subject: Optional[str] = None,
    grade: Optional[str] = None,
    state_code: Optional[str] = None,
    teacher_id: Optional[str] = None,
    limit: int = 3,
) -> tuple[list[str], list[dict]]:
    """Stage 1. Returns ``(stems, ordered_rows)``: distinct codes of the filtered
    pool, best first, de-duplicated by description, each row with ``hits``.

    Ranking without ``state_code``: keyword hits, then national frameworks
    before states, then codes carried by more frameworks first, then code text.
    With ``state_code``: only that state's frameworks plus national ones (plus
    the teacher's own custom frameworks when ``teacher_id`` is given, ranked
    first), the state's rows before national ones.

    ``teacher_id`` also hides other teachers' custom frameworks; the route does
    not pass it, so its results are unchanged.
    """
    stems = match_stems(topic)
    patterns = [like_param(s) for s in stems]

    conditions = ["f.is_active = true"]
    where_params: list = []
    subject = standards_subject(subject)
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
        if teacher_id:
            conditions.append(
                "(f.state_code = %s OR f.tier = 'national' "
                "OR (f.tier = 'custom' AND f.uploaded_by = %s::uuid))"
            )
            where_params.extend([sc, teacher_id])
            rank_sql = ("CASE WHEN f.tier = 'custom' AND f.uploaded_by = %s::uuid THEN 0 "
                        "WHEN f.state_code = %s THEN 1 WHEN f.tier = 'national' THEN 2 ELSE 3 END")
            rank_params.extend([teacher_id, sc])
        else:
            conditions.append("(f.state_code = %s OR f.tier = 'national')")
            where_params.append(sc)
            rank_sql = "CASE WHEN f.state_code = %s THEN 0 WHEN f.tier = 'national' THEN 1 ELSE 2 END"
            rank_params.append(sc)
        # The class's own framework first, then how well the words matched.
        primary = ["framework_rank", "hits DESC"]
    else:
        if teacher_id:
            conditions.append("(f.tier <> 'custom' OR f.uploaded_by = %s::uuid)")
            where_params.append(teacher_id)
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

    def fetch(*, require_hit: bool, pool_size: int) -> list[dict]:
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
                SELECT s.standard_id, s.code, s.description, s.domain, s.grade_level, s.subject,
                       f.framework_id, f.name AS framework_name, f.tier, f.state_code,
                       {CODE_KEY_SQL} AS code_key,
                       {rank_sql} AS framework_rank,
                       CASE WHEN {CODE_LOOKS_REAL_SQL} THEN 0 ELSE 1 END AS junk,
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
            SELECT standard_id, code, description, domain, grade_level, subject,
                   framework_name, tier, state_code, hits
            FROM ranked
            WHERE rn = 1
            ORDER BY {final_order}
            LIMIT %s
        """
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    rows = fetch(require_hit=True, pool_size=max(MATCH_HAIKU_POOL, limit * 10)) if patterns else []
    if not rows:
        # No word of the topic appears in the pool: stage 2 picks from the
        # best-ranked codes of the pool instead.
        rows = fetch(require_hit=False, pool_size=MATCH_HAIKU_POOL)

    # A framework that adopted a standard verbatim under its own code scheme
    # would otherwise show the same sentence twice; keep the first spelling.
    seen_desc: set[str] = set()
    ordered: list[dict] = []
    for r in rows:
        dkey = description_key(r.get("description"))
        if dkey:
            if dkey in seen_desc:
                continue
            seen_desc.add(dkey)
        ordered.append(r)
    return stems, ordered


def match_topic(
    cur: Any,
    topic: str,
    *,
    subject: Optional[str] = None,
    grade: Optional[str] = None,
    state_code: Optional[str] = None,
    teacher_id: Optional[str] = None,
    limit: int = 3,
    use_haiku: bool = True,
) -> dict:
    """Both stages. ``method`` is one of keyword, haiku, keyword_weak, none."""
    stems, ordered = rank_topic_candidates(
        cur, topic, subject=subject, grade=grade, state_code=state_code,
        teacher_id=teacher_id, limit=limit,
    )
    if not ordered:
        return {"matches": [], "method": "none"}

    hits = [r for r in ordered if r["hits"] > 0]
    best = max(r["hits"] for r in hits) / max(len(stems), 1) if hits else 0.0
    if hits and best >= MATCH_WEAK_SCORE:
        return {"matches": hits[:limit], "method": "keyword"}

    weak = hits[:limit]

    # Stage 2: Haiku fallback for fuzzy matches
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not use_haiku or not api_key:
        return {"matches": weak, "method": "keyword_weak"}

    try:
        from src.lms_agents.tools.claude_client import get_client, response_text
        client = get_client(api_key=api_key)
        # Keyword hits first, then the best-ranked codes of the pool: a stable
        # candidate list, so Haiku sees the same choices for the same topic.
        candidates = [
            {"code": r["code"], "description": (r["description"] or "")[:160]}
            for r in ordered[:MATCH_HAIKU_POOL]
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
        match = re.search(r"\[.*?\]", text, re.DOTALL)
        if match:
            picked_codes = json.loads(match.group(0))
            by_code = {r["code"]: r for r in ordered}
            picks = [by_code[c] for c in picked_codes if c in by_code]
            return {"matches": picks[:limit], "method": "haiku"}
    except Exception as e:
        log.warning(f"[Standards] Haiku match failed: {e}")

    return {"matches": weak, "method": "keyword_weak"}
