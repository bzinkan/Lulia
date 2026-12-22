"""
Topic -> standards matcher shared by ``GET /standards/match``, the Create page
and the Assignment Crew's Curriculum Agent.

Stages, in order, each only when the one before found nothing that FITS:
  1. Keyword scoring in SQL over description + code + domain, one entry per
     code (frameworks' re-spellings of a standard collapse into one row). A
     row fits when it carries the topic, not one of its words: both words of a
     two-word topic, at least half of a longer one, or two of its words side
     by side (``topic_fits``). "water cycle" does not fit a comet model that
     happens to use water.
  2. Haiku judges the same pool and may answer that nothing fits.
  3. The same search one grade down, one grade up, then in the national
     frameworks (Common Core, and NGSS codes as the state sets carry them).
  4. Nothing: no codes, and a ``fallback`` note saying so. A poor code is
     worse than none, because the writer follows codes off the topic.

``match_topic()`` returns ``{"matches": [...], "method": ..., "fallback": ...}``
where each match carries standard_id, code, description, domain, grade_level,
subject, framework_name, tier, state_code and hits, and ``fallback`` is None
when the first scope fit (see ``fallback_note`` for the sentence a teacher
reads). Callers decide what to expose. Same input, same output: the SQL orders
totally and Haiku verdicts are memoized per prompt.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import json
import logging
import math
import os
import re
from typing import Any, Optional

from src.lms_agents.tools.standards_recovery import has_social_import, public_grade, social_copy
from src.lms_agents.tools.grade_levels import grade_overlap_sql, grade_to_int
from src.lms_agents.tools.standards_switch import CURRENT_SQL, visible_at, visible_sql

log = logging.getLogger(__name__)

MATCH_STOP_WORDS = frozenset({
    "the", "and", "for", "with", "about", "into", "from", "that", "this", "these",
    "those", "what", "when", "how", "why", "are", "our", "your", "their", "lesson",
    "lessons", "unit", "units", "week", "grade", "students", "student", "intro",
    "introduction", "review", "practice", "worksheet", "worksheets", "activity",
    "activities", "quiz", "test",
    # Grade and subject words say where to look, not what about: "science" is in
    # the domain of every science row, so it would count as a hit on all of them.
    "kindergarten", "math", "maths", "mathematics", "science", "ela",
})
_GRADE_WORD_RE = re.compile(r"^\d{1,2}(?:st|nd|rd|th)$")
MATCH_HAIKU_POOL = 80     # candidates handed to Haiku in stage 2
# NGSS performance expectations as code_key spells them (3-ESS3-1, MS-LS1-6).
# NGSS is not a framework of its own in the table: ~30 state sets carry its codes.
NGSS_KEY_RE = r"^(K|[0-9]{1,2}|MS|HS)-(PS|LS|ESS|ETS)[0-9]-[0-9]+$"

# Python twin of CODE_KEY_SQL below, so a code spelled by the content JSON
# (4.NF.A.2) finds the row a framework spells with a prefix (CCSS.Math.Content.4.NF.A.2).
_CODE_PREFIX_RE = re.compile(r"^CCSS\.(Math\.Content\.|ELA-Literacy\.|Math\.|ELA\.)?", re.IGNORECASE)
_NGSS_RE = re.compile(r"^(K|\d{1,2}|MS|HS|\d-\d)[.-]([A-Za-z]{2,4}\d)[.-](\d+)$")


def code_key(code: str) -> str:
    c = _CODE_PREFIX_RE.sub("", str(code or "").strip())
    c = _NGSS_RE.sub(r"\1-\2-\3", c)
    return c.upper()


def resolve_standard_rows(
    cur: Any, codes, *, teacher_id, state_code, grade, subject, allow_other_grade=False, disputed=None,
    publication_winners=None,
) -> dict[str, dict]:
    """Resolve printed codes only inside the applicable frameworks.

    IDs already selected by a teacher take precedence at the call site. Legacy rows
    often have only a code. Never guess between conflicting editions at one tier.
    Topic search may request the exact publication winner by search key even
    when the SQL representative used another spelling. Typed codes stay literal.
    """
    from src.lms_agents.tools.curriculum_units import grade_fits
    from src.lms_agents.tools.grade_levels import grade_label, grade_span

    wanted = {str(c).strip(): code_key(c) for c in codes or [] if c and str(c).strip()}
    if not wanted:
        return {}
    discipline = standards_subject(subject)
    scope = (state_code or "").strip().upper() or None
    recover_social = has_social_import(scope, grade, discipline)
    extra = "OR (f.tier = 'state' AND s.subject = 'Science')" if recover_social else ""
    cur.execute(
        f"""SELECT s.standard_id::text, s.framework_id::text, s.code, s.description, s.grade_level,
                   s.subject, s.domain, s.catalog_grades, f.name AS framework_name, f.tier, f.state_code
              FROM standards s JOIN standards_frameworks f ON f.framework_id = s.framework_id
             WHERE {CODE_KEY_SQL} = ANY(%s) AND {CURRENT_SQL}
               AND ((f.uploaded_by IS NULL AND (f.tier = 'national' OR (f.tier = 'state' AND f.state_code = %s)))
                    OR (f.tier = 'custom' AND f.uploaded_by = %s::uuid))
               AND btrim(s.description) <> ''
               AND (%s::text IS NULL OR lower(s.subject) = lower(%s) {extra}
                    OR (f.tier = 'custom' AND coalesce(s.subject, '') = ''))""",
        (sorted(set(wanted.values())), scope, teacher_id, discipline, discipline),
    )
    buckets = {}
    for row in cur.fetchall():
        if isinstance(row, dict):
            row = dict(row)
        else:
            row = dict(zip((field[0] for field in cur.description), row))
        if recover_social and row["tier"] == "state" and row["subject"] == "Science":
            if not (row := social_copy(row)):
                continue
        row = public_grade(row)
        label = row.get("grade_level")
        if row["tier"] == "custom":
            label = grade_label(label)
        elif grade and grade_span(label) is None and label != grade:
            # A malformed range is not evidence for a borrowed grade either.
            continue
        fit = (not grade or (not label and row["tier"] == "custom")
               or (label and grade_fits(label, grade_label(grade))))
        if row.get("catalog_grades") == 0 or (fit and grade and not visible_at(row, grade)):
            continue
        row.pop("catalog_grades", None)
        if not fit and not allow_other_grade:
            continue
        rank = (not fit, {"custom": 0, "state": 1, "national": 2}[row["tier"]])
        buckets.setdefault(code_key(row["code"]), {}).setdefault(rank, []).append(row)

    from src.lms_agents.tools.standards_coverage import (
        prefer_catalog_punctuation, publication_choice, same_public_prose, state_selection,
    )
    from src.lms_agents.tools.new_jersey_math_scope import cluster_lookup
    from src.lms_agents.tools.standards_import_copies import import_context
    from src.lms_agents.tools.standards_scope import needs_grade_context
    from src.lms_agents.tools.standards_scope import excluded_reason, is_outline_label, outline_patterns, projected_objectives
    from src.lms_agents.tools.standards_sources import canonical_code, source_disagreement

    resolved = {}
    eligible = None
    patterns = outline_patterns(scope, grade, discipline)
    outline = None
    for spelled, key in wanted.items():
        if ranks := buckets.get(key):
            # Rank before excluding misfiled rows. A blocked state code
            # must not fall through to a same-named national standard.
            best = min(ranks)
            candidates = [r for r in ranks[best] if not excluded_reason(r, grade)]
            if ((best != (False, 1) or not grade or not discipline or not scope)
                    and any(needs_grade_context(r) for r in candidates)):
                candidates = []
            imported = len(candidates) > 1 and import_context(scope, grade_label(grade), discipline, key)
            literal = imported or (scope == "LA" and discipline == "Math" and patterns)
            if (candidates and best == (False, 1) and grade
                    and (is_outline_label(scope, discipline, key)
                         or imported
                         or (scope == "VA" and discipline == "Math" and grade_label(grade) in {"9", "10", "11", "12"}
                             and key in {"A)", "B)", "C)", "D)"})
                         or (scope == "NJ" and discipline == "Math" and cluster_lookup(grade_label(grade), key))
                         or any(p.fullmatch(r["code"].strip()) for r in candidates for p in patterns or ()))):
                if outline is None:
                    outline = projected_objectives(cur, scope, grade, discipline)
                candidates = [{**r, "description": outline[r["standard_id"]]["description"]} for r in candidates
                              if r["standard_id"] in outline
                              and (not literal or r["code"].strip().upper() == spelled.upper())]
            # Agreement among local copies cannot resolve disagreeing agency publications.
            # A typed state code on hold must not resolve through a prefixed
            # search alias. A literal import, national or custom choice retains
            # its own provenance and still passes through the ordinary checks.
            if not candidates or any(source_disagreement(r) or
                                     (r["code"] != spelled and source_disagreement({**r, "code": spelled}))
                                     for r in candidates):
                if disputed is not None:
                    disputed.add(key)
                continue
            # Identical text in overlapping bands of a single framework agrees
            # for this grade. Retain the band when borrowing or outside a grade.
            identities = {(r.get("framework_id"), r.get("grade_level") if not grade or min(ranks)[0] else None, r.get("subject"),
                           " ".join(r["description"].split())) for r in candidates}
            if len(identities) == 1 or same_public_prose(candidates):
                resolved[spelled] = min(candidates, key=lambda r: (
                    not prefer_catalog_punctuation(r), str(r.get("standard_id")),
                ))
                continue
            from src.lms_agents.tools.standards_leaf_copies import printed_copies
            choice = publication_choice(scope, grade, discipline, candidates)
            copies = [] if choice else printed_copies(scope, grade, discipline, candidates)
            if choice or copies:
                # Check the same parent/strand exclusions as the class picker.
                if eligible is None:
                    from src.lms_agents.tools.curriculum_units import _fetch_rows
                    full = _fetch_rows(cur, grade_label(grade), discipline,
                                       "f.tier = 'state' AND f.state_code = %s", (scope,))
                    kept, _, matches = state_selection(scope, grade, discipline, full)
                    eligible = {r["standard_id"] for r in kept if code_key(r["code"]) in matches}
                if copies:
                    choice = next((r for r in copies if str(r["standard_id"]) in eligible), None)
                if choice and choice["standard_id"] in eligible:
                    if publication_winners is not None:
                        publication_winners[key] = choice
                    if (canonical_code(choice["code"]) == canonical_code(spelled)
                            or len({r["code"] for r in candidates}) == 1):
                        resolved[spelled] = choice
                        continue
            if disputed is not None:
                disputed.add(key)
    return resolved


def lookup_standard_descriptions(cur: Any, codes: list[str], *, teacher_id=None, class_id=None,
                                 grade=None, subject=None) -> dict[str, str]:
    """Look up legacy codes for an authenticated teacher. Without an owner only national rows qualify."""
    if not codes or (class_id and not teacher_id):
        return {}
    if cur is None:
        from contextlib import closing
        from psycopg2.extras import RealDictCursor
        from src.lms_agents.tools.db import get_connection
        with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
            return lookup_standard_descriptions(cursor, codes, teacher_id=teacher_id, class_id=class_id,
                                                grade=grade, subject=subject)
    state = None
    if teacher_id:
        cur.execute(
            """SELECT t.state_code, c.grade_level, c.subject, c.course_id
                 FROM teachers t LEFT JOIN classes c ON c.teacher_id = t.teacher_id AND c.class_id = %s::uuid
                WHERE t.teacher_id = %s::uuid AND (%s::uuid IS NULL OR c.class_id IS NOT NULL)""",
            (class_id, teacher_id, class_id),
        )
        context = cur.fetchone()
        if not context:
            return {}
        state = context["state_code"]
        grade = context["grade_level"] or grade
        subject = context["subject"] or subject
        if context["course_id"]:
            from src.lms_agents.tools.course_standards import course_catalog
            catalog = course_catalog(cur, teacher_id, class_id)
            if catalog is not None:
                selected = {code_key(s["code"]): s["description"] for s in catalog["standards"]}
                return {c: selected[code_key(c)] for c in codes if code_key(c) in selected}
    rows = resolve_standard_rows(cur, codes, teacher_id=teacher_id, state_code=state, grade=grade, subject=subject)
    return {code: row["description"].strip() for code, row in rows.items()}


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
    kept = [w for w in words if w not in MATCH_STOP_WORDS and not _GRADE_WORD_RE.match(w)] or words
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
# State and national standards, and only the signed-in teacher's own uploads. Takes one teacher_id.
OWN_STANDARDS_SQL = ("((f.tier IN ('state', 'national') AND f.uploaded_by IS NULL) "
                     "OR (f.tier = 'custom' AND f.uploaded_by = %s::uuid))")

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
    national_only: bool = False,
) -> tuple[list[str], list[dict]]:
    """Stage 1. Returns ``(stems, ordered_rows)``: distinct codes of the filtered
    pool, best first, de-duplicated by description, each row with ``hits``.

    Ranking without ``state_code``: keyword hits, then national frameworks
    before states, then codes carried by more frameworks first, then code text.
    With ``state_code``: only that state's frameworks plus national ones (plus
    the teacher's own custom frameworks when ``teacher_id`` is given, ranked
    first), the state's rows before national ones.

    ``national_only`` (the fallback scope) searches the national frameworks plus
    NGSS-coded rows of any state set, ranked like the no-state case;
    ``state_code`` is ignored.

    Without a teacher identity, the candidate pool contains only public frameworks.
    """
    stems = match_stems(topic)
    patterns = [like_param(s) for s in stems]

    conditions = [CURRENT_SQL, "(f.tier = 'custom' OR f.uploaded_by IS NULL)", visible_sql(grade)]
    where_params: list = []
    subject = standards_subject(subject)
    if subject:
        conditions.append("lower(s.subject) = lower(%s)")
        where_params.append(subject)
    if grade:
        gsql, gparams = grade_overlap_sql("s.grade_level", grade)
        conditions.append(gsql)
        where_params.extend(gparams)

    rank_params: list = []
    if national_only:
        conditions.append(f"(f.tier = 'national' OR (f.tier = 'state' AND {CODE_KEY_SQL} ~ %s))")
        where_params.append(NGSS_KEY_RE)
        rank_sql = "CASE WHEN f.tier = 'national' THEN 0 ELSE 1 END"
        primary = ["hits DESC", "framework_rank"]
        state_code = None
    elif state_code:
        sc = state_code.upper()
        if teacher_id:
            conditions.append(
                "((f.tier = 'state' AND f.state_code = %s) OR f.tier = 'national' "
                "OR (f.tier = 'custom' AND f.uploaded_by = %s::uuid))"
            )
            where_params.extend([sc, teacher_id])
            rank_sql = ("CASE WHEN f.tier = 'custom' AND f.uploaded_by = %s::uuid THEN 0 "
                        "WHEN f.state_code = %s THEN 1 WHEN f.tier = 'national' THEN 2 ELSE 3 END")
            rank_params.extend([teacher_id, sc])
        else:
            conditions.append("((f.tier = 'state' AND f.state_code = %s) OR f.tier = 'national')")
            where_params.append(sc)
            rank_sql = "CASE WHEN f.state_code = %s THEN 0 WHEN f.tier = 'national' THEN 1 ELSE 2 END"
            rank_params.append(sc)
        # The class's own framework first, then how well the words matched.
        primary = ["framework_rank", "hits DESC"]
    else:
        if teacher_id:
            conditions.append(OWN_STANDARDS_SQL)
            where_params.append(teacher_id)
        else:
            conditions.append("f.tier IN ('state', 'national')")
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
                           st.domain, st.subject, st.grade_level, st.catalog_grades,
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
        from src.lms_agents.tools.standards_scope import excluded_reason, needs_grade_context
        from src.lms_agents.tools.standards_sources import source_disagreement
        # Searches without a full class scope do not pass through resolve_standard_rows.
        return [dict(r) for r in cur.fetchall() if not excluded_reason(r, grade) and not source_disagreement(r)
                and ((state_code and grade and subject) or not needs_grade_context(r))]

    rows = fetch(require_hit=True, pool_size=max(MATCH_HAIKU_POOL, limit * 10)) if patterns else []
    from src.lms_agents.tools.standards_scope import projected_hits
    if extra_hits := projected_hits(cur, state_code, grade, subject, stems):
        # A label can win SQL's tie before domain/parent context is known.
        # Restore the matching objective, keeping the teacher's own rows first.
        pooled = {code_key(r["code"]): r for r in rows}
        for item in extra_hits:
            key = code_key(item["code"])
            if pooled.get(key, {}).get("tier") != "custom":
                pooled[key] = item
        priority = {"custom": 0, "state": 1, "national": 2}
        rows = sorted(pooled.values(), key=lambda r: (not code_looks_real(r["code"]),
                      priority[r["tier"]], -r["hits"]))[:max(MATCH_HAIKU_POOL, limit * 10)]
    if not rows:
        # No word of the topic appears in the pool: stage 2 picks from the
        # best-ranked codes of the pool instead.
        rows = fetch(require_hit=False, pool_size=MATCH_HAIKU_POOL)

    if rows and state_code and grade and subject:
        # A keyword hit can find only one side of a conflict. Check the whole
        # class scope before sending candidates to the writer or returning hits.
        winners = {}
        resolved = resolve_standard_rows(cur, [r["code"] for r in rows], teacher_id=teacher_id,
                                         state_code=state_code, grade=grade, subject=subject,
                                         publication_winners=winners)
        accepted = []
        for row in rows:
            if winner := winners.get(code_key(row["code"])):
                # An alias may have won the SQL tie. Score only the actual
                # published row, never transfer a hit from the rejected text.
                hay = _hay(winner)
                hits = sum(stem in hay for stem in stems)
                if hits or not row["hits"]:
                    accepted.append({k: winner.get(k) if k != "hits" else hits for k in row})
            elif ((match := resolved.get(row["code"])) and match["tier"] == row["tier"]
                  and str(row["standard_id"]) == str(match["standard_id"])):
                accepted.append({**row, "description": match["description"]})
            elif (match and match["tier"] == row["tier"]
                  and " ".join((row.get("description") or "").split()) == " ".join(match["description"].split())):
                accepted.append(row)
        rows = accepted
        if subject == "Math":
            from src.lms_agents.tools.curriculum_units import _STATE_MATH_CLUSTER, _fetch_rows, clean_standards

            possible = {r["code"] for r in rows if r["tier"] == "state" and _STATE_MATH_CLUSTER.fullmatch(r["code"])}
            if possible:
                raw = _fetch_rows(cur, grade, subject, "f.tier = 'state' AND f.state_code = %s", (state_code.upper(),))
                headings = possible - {r["code"] for r in clean_standards(raw, subject)}
                rows = [r for r in rows if r["tier"] != "state" or r["code"] not in headings]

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


def _hay(row: dict) -> str:
    """The row's searchable text as the SQL builds it, whitespace collapsed so a
    phrase broken across lines in the imported description still reads as one."""
    text = " ".join(str(row.get(k) or "") for k in ("description", "code", "domain"))
    return re.sub(r"\s+", " ", text.lower())


def _stem_regex(stem: str) -> str:
    """A stem as a word, not a substring: it starts a word ("cycle" is not in
    "recycle") and may run on ("hazard" -> "hazards", "measure" ->
    "measurement"); a stem ending in e also takes -ing / -ed ("cycling")."""
    alts = [re.escape(stem) + r"\w*"]
    if len(stem) >= 4 and stem.endswith("e"):
        alts.append(re.escape(stem[:-1]) + r"(?:ing|ings|ed)\b")
    return r"\b(?:" + "|".join(alts) + ")"


def code_looks_real(code: Optional[str]) -> bool:
    """Python twin of CODE_LOOKS_REAL_SQL: "[2]", "a." and "1." are list items."""
    c = str(code or "")
    return bool((re.search(r"[A-Za-z]", c) or re.search(r"[0-9][.:/-][0-9]", c))
                and len(re.sub(r"[^A-Za-z0-9]", "", c)) >= 2)


def topic_fits(row: dict, stems: list[str]) -> bool:
    """Does this row carry the topic, not just one of its words?

    One-word topic: the word. Two words: both ("water cycle" needs water AND
    cycle, so a comet model made of muddy water does not fit). Longer topics:
    at least half the words and never fewer than two, or any two consecutive
    words side by side in the text ("like denominators" inside a five-word
    request). Words count only at a word start (``_stem_regex``), and a
    list-item code ("[1]") never fits. Pure function of the row and the stems,
    so it keeps the matcher deterministic; the SQL ``hits`` still rank."""
    n = len(stems)
    if not n or not code_looks_real(row.get("code")):
        return False
    hay = _hay(row)
    patterns = [_stem_regex(s) for s in stems]
    hits = sum(1 for p in patterns if re.search(p, hay))
    need = n if n <= 2 else max(2, math.ceil(n / 2))
    if hits >= need:
        return True
    return any(re.search(a + r"\W+" + b, hay) for a, b in zip(patterns, patterns[1:]))


def fitting_rows(rows: list[dict], stems: list[str]) -> list[dict]:
    return [r for r in rows if topic_fits(r, stems)]


def adjacent_grades(grade: Optional[str]) -> list[str]:
    """One grade down, then one grade up, for a single grade (K-12); [] for bands."""
    g = str(grade or "").strip().upper()
    if not re.fullmatch(r"K|\d{1,2}", g):
        return []
    gi = grade_to_int(g)
    return ["K" if n == 0 else str(n) for n in (gi - 1, gi + 1) if 0 <= n <= 12]


STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "the District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def grade_phrase(grade: Optional[str]) -> str:
    """"K" -> "kindergarten", "5" -> "5th grade", "9-12" -> "grade 9-12"."""
    g = str(grade or "").strip()
    if g.upper() == "K":
        return "kindergarten"
    if g.isdigit():
        n = int(g)
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix} grade"
    return f"grade {g}" if g else ""


def fallback_note(fallback: Optional[dict], topic: Optional[str] = None) -> Optional[str]:
    """The sentence a teacher reads when the first scope had no fitting standard:
    "I found no Ohio 5th grade standard on the water cycle, so the sheet carries
    no standard code." Worded as what the matcher found, not as a fact about the
    state: a standard phrased in other words can still exist. None when the
    first scope fit."""
    if not fallback:
        return None
    topic = (topic or fallback.get("topic") or "this topic").strip()
    sc = (fallback.get("state_code") or "").upper()
    where = STATE_NAMES.get(sc, sc) if sc else ""
    gp = grade_phrase(fallback.get("grade"))
    scope = " ".join(x for x in (where, gp) if x)
    lead = f"I found no {scope + ' ' if scope else ''}standard on {topic}"
    used = fallback.get("used")
    if used == "adjacent_grade":
        owner = f"{where} " if where else ""
        return f"{lead}, so these are {owner}{grade_phrase(fallback.get('used_grade'))} codes."
    if used == "national":
        label = fallback.get("framework") or "national"
        return f"{lead}, so these are {label} {gp + ' ' if gp else ''}codes."
    return f"{lead}, so the sheet carries no standard code."


def _framework_label(rows: list[dict]) -> str:
    kinds = {"Common Core" if r.get("tier") == "national" else "NGSS" for r in rows}
    return " and ".join(sorted(kinds))


def state_is_loaded(cur: Any, state_code: Optional[str]) -> Optional[bool]:
    """Whether Lulia has any standards of this state. None when it cannot tell (no state, or the question
    failed): only a plain False may be told to a teacher as "Lulia doesn't have your state's standards"."""
    sc = (state_code or "").strip().upper()
    if not sc or cur is None:
        return None
    try:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM standards_frameworks f "
            "WHERE tier = 'state' AND state_code = %s AND is_active = true AND f.uploaded_by IS NULL "
            "AND EXISTS (SELECT 1 FROM standards s WHERE s.framework_id = f.framework_id)) AS loaded",
            (sc,),
        )
        row = cur.fetchone()
    except Exception as exc:  # noqa: BLE001 - a note is never worth a failed turn
        log.warning(f"[Standards] could not tell whether {sc} is loaded: {type(exc).__name__}")
        return None
    if row is None:
        return None
    value = row.get("loaded") if isinstance(row, dict) else row[0]
    return value if isinstance(value, bool) else None


def missing_state_note(state_code: Optional[str], matches: Optional[list[dict]] = None,
                       fallback: Optional[dict] = None) -> Optional[str]:
    """What a teacher in a state Lulia does not have is told about a topic's codes: whose codes these are
    ("Lulia doesn't have Texas standards yet, so these are Common Core codes."), or that there are none.
    A fact about Lulia, never about the state. None when every code is from the teacher's own uploaded
    standards: those outrank a state's, so the state's absence changed nothing."""
    sc = (state_code or "").strip().upper()
    lead = f"Lulia doesn't have {STATE_NAMES.get(sc, sc)} standards yet"
    if not matches:
        return f"{lead}, so no standard is attached."
    borrowed = [m for m in matches if m.get("tier") != "custom"]
    if not borrowed:
        return None
    label = _framework_label(borrowed)
    if (fallback or {}).get("used") == "adjacent_grade":
        label += f" {grade_phrase(fallback.get('used_grade'))}"
    return f"{lead}, so these are {label} codes."


# Haiku verdicts by prompt. The model has no temperature knob (Haiku 5.5 rejects
# a non-default value), so the same prompt answers from here after its first
# call: one topic in one scope gets one answer for the life of the process.
_HAIKU_MEMO: dict[str, tuple[str, ...]] = {}
_HAIKU_MEMO_MAX = 512


def _haiku_pick(topic: str, ordered: list[dict], limit: int) -> list[dict]:
    """Stage 2: Haiku picks the codes of the pool that teach the topic, and may
    pick none. [] when no key, on any error, or when nothing fits."""
    from src.lms_agents.tools.claude_client import llm_api_key

    api_key = llm_api_key("openai")
    if not api_key:
        return []
    candidates = ordered[:MATCH_HAIKU_POOL]
    prompt = (
        f"Topic: {topic}\n\n"
        f"Pick at most {limit} of the standards below that teach this topic itself. "
        "A standard that only shares a word with the topic does not count: a comet "
        "model that uses water is not the water cycle. If none of them teaches the "
        "topic, return []. Return ONLY a JSON array of codes, e.g. [\"5.NBT.B.5\"] or [].\n\n"
        "Standards:\n"
        + "\n".join(f"- {r['code']}: {(r.get('description') or '')[:160]}" for r in candidates)
    )
    codes = _HAIKU_MEMO.get(prompt)
    if codes is None:
        try:
            from src.lms_agents.tools.claude_client import get_client, response_text
            client = get_client(provider="openai", api_key=api_key)
            msg = client.messages.create(
                model=model_for("fast"),
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response_text(msg)
            start, end = text.find("["), text.rfind("]")
            if start < 0 or end < start:
                return []
            parsed = json.loads(text[start:end + 1])
            if not isinstance(parsed, list):
                return []
            codes = tuple(str(c) for c in parsed if isinstance(c, (str, int)))
        except Exception as e:  # noqa: BLE001 - stage 2 is a bonus; the fallbacks still run
            log.warning(f"[Standards] OpenAI match failed: {type(e).__name__}")
            return []
        if len(_HAIKU_MEMO) >= _HAIKU_MEMO_MAX:
            _HAIKU_MEMO.clear()
        _HAIKU_MEMO[prompt] = codes
    by_code = {r["code"]: r for r in candidates}
    picks: list[dict] = []
    for c in codes:
        row = by_code.get(c)
        if row is not None and row not in picks and code_looks_real(row.get("code")):
            picks.append(row)
    return picks[:limit]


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
    fallback: bool = True,
) -> dict:
    """All stages (see the module docstring). Returns ``{"matches", "method",
    "fallback"}``: ``method`` is keyword, haiku or none; ``fallback`` is None
    when the requested scope (state + national at the grade) had a fitting
    code, else ``{"reason": "no_fit", "topic", "state_code", "grade", "subject",
    "used": None | "adjacent_grade" | "national", "used_grade", "framework"}``
    describing what the matches are instead (``fallback_note`` words it).
    ``fallback=False`` stops after the requested scope."""
    stems, ordered = rank_topic_candidates(
        cur, topic, subject=subject, grade=grade, state_code=state_code,
        teacher_id=teacher_id, limit=limit,
    )
    fit = fitting_rows(ordered, stems)
    if fit:
        return {"matches": fit[:limit], "method": "keyword", "fallback": None}

    # Stage 2: Haiku reads the same pool and may say nothing fits. Rows that
    # only share a word with the topic are never handed over as matches.
    if use_haiku and ordered:
        picks = _haiku_pick(topic, ordered, limit)
        if picks:
            return {"matches": picks, "method": "haiku", "fallback": None}

    note = {
        "reason": "no_fit", "topic": (topic or "").strip(),
        "state_code": (state_code or "").upper() or None, "grade": grade, "subject": subject,
        "used": None, "used_grade": None, "framework": None,
    }
    if fallback:
        # Stage 3: the same state one grade down, one grade up, then the national
        # frameworks at the grade. Keyword fit only, so these stay deterministic.
        scopes: list[tuple[str, dict]] = [
            ("adjacent_grade", {"grade": g, "state_code": state_code}) for g in adjacent_grades(grade)
        ]
        if state_code:
            scopes.append(("national", {"grade": grade, "national_only": True}))
        for used, scope in scopes:
            fb_stems, rows = rank_topic_candidates(
                cur, topic, subject=subject, teacher_id=teacher_id, limit=limit, **scope,
            )
            fit = fitting_rows(rows, fb_stems)
            if cur is not None and fit and state_code and grade and subject:
                # Do not reintroduce a disputed local code by borrowing the
                # same code from a nearby grade or a national NGSS result.
                blocked, winners = set(), {}
                resolve_standard_rows(cur, [r["code"] for r in fit], teacher_id=teacher_id,
                                      state_code=state_code, grade=grade, subject=subject, disputed=blocked,
                                      publication_winners=winners)
                blocked.update(winners)
                fit = [r for r in fit if code_key(r["code"]) not in blocked]
            if fit:
                matches = fit[:limit]
                note["used"] = used
                if used == "adjacent_grade":
                    note["used_grade"] = scope["grade"]
                else:
                    note["framework"] = _framework_label(matches)
                return {"matches": matches, "method": "keyword", "fallback": note}
    return {"matches": [], "method": "none", "fallback": note}
