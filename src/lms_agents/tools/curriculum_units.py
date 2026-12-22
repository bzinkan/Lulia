"""A state's standards the way a teacher would teach them, with no model call.

The standards table holds more than a class's standards. A grade and subject can
also carry the alternate-assessment ladders ("Complexity a", "Learning Progression"),
placeholder rows whose code is only a tree position (``[1]``), headings, computer
science filed under Science, grades 6-8 literacy, and two or three copies of the same
standard from different editions. ``clean_standards`` keeps one row per real standard
and ``group_units`` groups them by the state's own topics, which is what the unit
picker offers and what a generated curriculum is built from.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Iterable, Optional

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.grade_levels import grade_label, grade_overlap_sql, grade_span, grade_to_int, secondary_sql
from src.lms_agents.tools.standards_match import STANDARDS_SUBJECTS, STATE_NAMES, standards_subject, state_is_loaded

_PLACEHOLDER_CODE = re.compile(r"^\[\d+\]$")
_SUPPORT_HEADING = re.compile(r"^(complexity\s+[a-z]\b|learning progressions?\b|engagement statements?\b)", re.I)
_LEARNING_PROGRESSION_CODE = re.compile(r"\.lp\.", re.I)
_PRACTICE_CODE = re.compile(r"^(CCSS\.Math\.Practice|MP\.)", re.I)
_COMMON_CORE_CLUSTER = re.compile(r"^CCSS\.Math\.Content\..*\.[A-Z]$")
_STATE_MATH_CLUSTER = re.compile(r"(?:M\.)?(K|[1-8])\.(?:CC|OA|NBT|NF|MD|G|RP|NS|EE|SP|F)\.[A-Z]")
# Common Core's reading and writing standards for science, history and technical subjects. They are filed
# under Science and Social Studies, and they are not what those classes teach.
_COMMON_CORE_LITERACY = re.compile(r"^CCSS\.ELA-Literacy\.(RST|RH|WHST)\.", re.I)
_PRACTICE_DOMAIN = re.compile(r"mathematical practice|nature of science|engineering practices", re.I)
_LITERACY_DOMAIN = re.compile(
    r"literacy|^reading standards|^writing standards|^history/social studies$|^science (and|&) technical subjects$",
    re.I,
)
_COMPUTING_DOMAIN = re.compile(
    r"computing|computer|artificial intelligence|algorithmic thinking|networks and the internet|^data and analysis$",
    re.I,
)
# Anchor standards are not a grade's own, and literacy in history or science belongs to
# those teachers, so neither is a unit of an ELA class.
_ELA_NOT_A_UNIT = re.compile(r"college and career readiness|literacy in", re.I)
# Science names its units one level under the strand ("Matter and Motion"). In math and
# ELA that level is a cluster sentence, and in social studies a topic of one or two
# standards, so the units of those subjects are the strands.
_SUBJECTS_WITH_NAMED_TOPICS = {"Science"}
_TITLE_MAX_WORDS = 8
_STRAND_FILLER = {"and", "for", "in", "of", "the", "standard", "standards"}
# Above this a grade band spans several courses, as high school does, and one year of
# units from all of them would mean nothing.
MAX_FULL_YEAR_STANDARDS = 120

# These high school catalogs can mix courses even below the size limit,
# especially when only part of a state list has been imported. The first
# group identifies the course, not a strand within that course.
_COURSE_CODE = {
    ("GA", "Science"): re.compile(r"(S[A-Z]+)\d+"),
    ("GA", "Math"): re.compile(r"([A-Z]+)\.[A-Z]+\.\d+"),
    ("GA", "Social Studies"): re.compile(r"(SSPFL|SSSOC|SSP|SSE|SSCG|SSUSH|SSWG|SSWH|SSSUSS|SSINSS)[A-Z]*(?:\d+|L)"),
    ("WV", "Science"): re.compile(r"S\.([A-Z]+)\.\d+"),
    ("WV", "Math"): re.compile(r"M\.(A1HS|GHS|A2HS|4HSTP|ASHS|TMS|AMM|C|FAM|QR|PS|IMA)\.\d+"),
    ("WV", "Social Studies"): re.compile(r"SS\.([A-Z]+)\.\d+"),
}


def _spans_courses(state, grade, subject, standards):
    pattern = _COURSE_CODE.get((state, subject))
    span = grade_span(grade_label(grade))
    if not pattern or not span or span[0] < 9:
        return False
    courses = {match[1] for row in standards
               if row.get("tier") == "state" and row.get("state_code") == state
               and (match := pattern.fullmatch(row["code"].upper()))}
    return len(courses) > 1


def is_real_code(code: Optional[str]) -> bool:
    return bool(code and code.strip()) and not _PLACEHOLDER_CODE.match(code.strip())


def _one_line(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _extends(code: str, parent_code: str) -> bool:
    """True when ``code`` is a lettered or numbered part of ``parent_code`` (6.RP.3.a of 6.RP.3)."""
    if code.startswith(parent_code + "."):
        return True
    return code.startswith(parent_code) and len(code) == len(parent_code) + 1 and code[-1].isalpha()


def _looks_like_title(text: str) -> bool:
    return bool(text) and not text.endswith((".", ":", "?")) and len(text.split()) <= _TITLE_MAX_WORDS


def _off_subject(domain: str, code: str, subject: str) -> bool:
    if _PRACTICE_CODE.match(code) or _PRACTICE_DOMAIN.search(domain):
        return True
    if subject == "ELA":
        return bool(_ELA_NOT_A_UNIT.search(domain))
    if _LITERACY_DOMAIN.search(domain) or _COMMON_CORE_LITERACY.match(code):
        return True
    return subject == "Science" and bool(_COMPUTING_DOMAIN.search(domain))


def _natural_key(code: str) -> list:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", code)]


def _strand_key(strand: str) -> str:
    """One key for spellings of a strand ("Ratio and ..." / "Ratios and ...", any dash)."""
    words = [w for w in re.findall(r"[a-z0-9]+", strand.lower()) if w not in _STRAND_FILLER]
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def clean_standards(rows: Iterable[dict], subject: str, *, include_parts: bool = False, preferred_ids: set[str] | None = None) -> list[dict]:
    """One row per real standard, each with its strand and, where the state names one, its topic."""
    from src.lms_agents.tools.new_jersey_math_scope import is_projected_data_literacy

    rows = [dict(r) for r in rows]
    by_id = {str(r["standard_id"]): r for r in rows}
    from src.lms_agents.tools.standards_coverage import prefer_catalog_punctuation

    children: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)

    def lineage(row: dict) -> list[dict]:
        chain, seen = [], set()
        parent = row.get("parent_id")
        while parent and str(parent) in by_id and str(parent) not in seen:
            seen.add(str(parent))
            ancestor = by_id[str(parent)]
            chain.append(ancestor)
            parent = ancestor.get("parent_id")
        return chain

    def is_support(row: dict) -> bool:
        return bool(_SUPPORT_HEADING.match(_one_line(row.get("description"))))

    # Some state imports omit the CCSS prefix on a math cluster. Use the
    # actual parent-child links, never a code pattern alone, to distinguish
    # an organizing heading from a standard with lettered subparts.
    clusters = set()
    if subject == "Math":
        from src.lms_agents.tools.minnesota_math_scope import benchmark_parents
        from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code

        if not include_parts and any(r.get("state_code") == "MN" for r in rows):
            clusters.update(benchmark_parents(rows))

        for parent_id, members in children.items():
            parent = by_id.get(parent_id)
            if (not parent or parent.get("tier") != "state" or parent.get("uploaded_by")
                    or not parent.get("framework_id") or not parent.get("state_code")
                    or parent.get("subject") != "Math" or is_support(parent)):
                continue
            code = (parent.get("code") or "").strip()
            match = _STATE_MATH_CLUSTER.fullmatch(code)
            if not match or grade_label(parent.get("grade_level")) != match.group(1):
                continue
            # States also use domain letters for assessable requirements.
            # Change hierarchy only where the state publication identifies the
            # children as standards and does not list their parent.
            grade = match.group(1)
            source = PUBLICATIONS.get(REFERENCE.get((parent["state_code"], grade, subject)))
            codes = source.codes.get(grade, ()) if source else ()
            if not codes or canonical_code(code) in codes:
                continue
            scope = ("framework_id", "grade_level", "subject", "tier", "state_code", "uploaded_by")
            if all(not is_support(c) and _one_line(c.get("description"))
                   and canonical_code(c.get("code")) in codes
                   and re.fullmatch(re.escape(code) + r"\.\d+", (c.get("code") or "").strip())
                   and all(c.get(k) == parent.get(k) for k in scope) for c in members):
                clusters.add(parent_id)

    best: dict[str, tuple[tuple, dict]] = {}
    for row in rows:
        code = (row.get("code") or "").strip()
        if (
            not _one_line(row.get("description"))
            or not is_real_code(code)
            or _LEARNING_PROGRESSION_CODE.search(code)
            or _COMMON_CORE_CLUSTER.match(code)
            or str(row["standard_id"]) in clusters
        ):
            continue
        chain = lineage(row)
        if is_support(row) or any(is_support(a) for a in chain):
            continue
        strand = _one_line(row.get("domain")) or _one_line(chain[-1].get("description") if chain else "")
        if _off_subject(strand, code, subject) and not (subject == "Math" and is_projected_data_literacy(row)):
            continue

        kept_children = [c for c in children.get(str(row["standard_id"]), []) if not is_support(c)]
        if any(not _extends((c.get("code") or "").strip(), code) for c in kept_children):
            continue  # a heading such as PS or 6.RP.A
        parent = chain[0] if chain else None
        parent_code = (parent.get("code") or "").strip() if parent else ""
        common_core_spelling = False
        if not include_parts and is_real_code(parent_code) and _extends(code, parent_code):
            # Common Core codes a standard after its cluster (…4.NF.A.1 under …4.NF.A). The cluster is a
            # heading and is dropped above, so what sits under it is a standard, never a part of one.
            common_core_spelling = bool(_COMMON_CORE_CLUSTER.match(parent_code))
            standalone = False
            if (subject == "Science" and row.get("state_code") == "TN" and not children.get(str(row["standard_id"]))
                    and preferred_ids and str(row["standard_id"]) in preferred_ids):
                from src.lms_agents.tools.standards_scope import published_science_leaf
                standalone = published_science_leaf(parent, row, children[str(parent["standard_id"])])
            if not standalone and not common_core_spelling and str(parent["standard_id"]) not in clusters:
                continue  # a lettered part, taught with its standard

        topic = ""
        if subject in _SUBJECTS_WITH_NAMED_TOPICS:
            for ancestor in chain[:-1]:
                text = _one_line(ancestor.get("description"))
                if not is_real_code(ancestor.get("code")) and _looks_like_title(text):
                    topic = text
                    break

        has_ladder = any(is_support(c) for c in children.get(str(row["standard_id"]), []))
        rank = (str(row["standard_id"]) in (preferred_ids or ()), bool(topic), not has_ladder,
                prefer_catalog_punctuation(row))
        if code not in best or rank > best[code][0]:
            best[code] = (rank, {
                "code": code,
                "standard_id": str(row["standard_id"]),
                "framework_id": str(row["framework_id"]) if row.get("framework_id") else None,
                "state_code": row.get("state_code"),
                "description": _one_line(row.get("description")),
                "strand": strand,
                "topic": topic,
                "grade_level": row.get("grade_level"),
                "subject": row.get("subject"),
                "framework_name": row.get("framework_name"),
                "tier": row.get("tier"),
                "_common_core_spelling": common_core_spelling,
            })

    standards = [entry for _, entry in best.values()]
    # Many states' sets, Ohio's among them, hold their math twice: spelled the state's way (4.NF.1) and Common
    # Core's way (CCSS.Math.Content.4.NF.A.1). Where both are there the state's own spelling is the list, as it
    # always was. Common Core's spelling is the list only where it is all there is: Common Core itself, and the
    # states that adopted it under its own codes. Before, those lists came out empty.
    second_copy = [s for s in standards if s.pop("_common_core_spelling")]
    if len(second_copy) < len(standards):
        dropped = {id(s) for s in second_copy}
        standards = [s for s in standards if id(s) not in dropped]
    # A standard whose best copy has no topic joins the topic the rest of its strand uses,
    # when there is only one.
    topics_by_strand: dict[str, set[str]] = defaultdict(set)
    for standard in standards:
        if standard["topic"]:
            topics_by_strand[_strand_key(standard["strand"])].add(standard["topic"])
    for standard in standards:
        options = topics_by_strand.get(_strand_key(standard["strand"]), set())
        if not standard["topic"] and len(options) == 1:
            standard["topic"] = next(iter(options))
    return sorted(standards, key=lambda s: _natural_key(s["code"]))


def group_units(standards: list[dict]) -> list[dict]:
    """The state's own topics, each with its standards, in a stable order."""
    spellings: dict[str, Counter] = defaultdict(Counter)
    for standard in standards:
        spellings[_strand_key(standard["strand"])][standard["strand"]] += 1

    groups: dict[str, dict] = {}
    for standard in standards:
        key = _strand_key(standard["strand"])
        strand = sorted(spellings[key].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        name = standard["topic"] or strand
        unit_id = _slug(f"{key} {standard['topic']}" if standard["topic"] else key)
        unit = groups.setdefault(unit_id, {
            "unit_id": unit_id,
            "name": name,
            "strand": strand if standard["topic"] else "",
            "standards": [],
        })
        standard["unit_id"] = unit_id
        unit["standards"].append(standard)

    units = sorted(groups.values(), key=lambda u: (u["strand"].lower(), u["name"].lower()))
    for unit in units:
        unit["standards_count"] = len(unit["standards"])
    return units


def _fetch_rows(cur: Any, grade_level: str, subject: str, where: str, params: tuple, *, high_school: bool = False) -> list[dict]:
    from src.lms_agents.tools.standards_recovery import has_early_import, has_social_import, public_grade, social_copy

    from src.lms_agents.tools.standards_switch import CURRENT_SQL, visible_sql

    grade_col = "translate(trim(s.grade_level), '–—', '--')"
    grade_sql, grade_params = grade_overlap_sql(grade_col, grade_label(grade_level) or grade_level)
    if high_school:
        # Any section of a course sees the whole secondary band, including explicitly named HS bands.
        grade_sql = f"({grade_sql} OR {secondary_sql(grade_col)})"
    canonical = standards_subject(subject) or subject
    recover = not high_school and len(params) == 1 and has_early_import(params[0], grade_level, canonical)
    if recover:
        grade_sql = f"({grade_sql} OR s.grade_level = '1-K')"
    if high_school or canonical in STANDARDS_SUBJECTS.values():
        subject_sql, subject_param = "s.subject = %s", canonical
    else:
        subject_sql, subject_param = "s.subject ILIKE %s", f"%{subject}%"
    from_science = not high_school and len(params) == 1 and has_social_import(params[0], grade_level, canonical)
    if from_science:
        subject_sql = f"({subject_sql} OR s.subject = 'Science')"
    visible = visible_sql(grade_level, high_school=high_school)
    # Studio retains specific prior selections. Do not offer the other retired
    # entries, or issue a new suggestion for a retired ID.
    history = " OR f.superseded_by IS NOT NULL" if high_school else ""
    cur.execute(
        f"""SELECT s.standard_id, s.parent_id, s.code, s.description, s.grade_level, s.subject,
                   s.domain, s.framework_id, f.state_code, f.name AS framework_name, f.tier,
                   NOT {visible} AS previous_edition
              FROM standards s
              JOIN standards_frameworks f ON f.framework_id = s.framework_id
             WHERE {CURRENT_SQL} AND (f.tier = 'custom' OR f.uploaded_by IS NULL)
               AND {where} AND {grade_sql} AND {subject_sql} AND ({visible}{history})
             ORDER BY s.code, s.standard_id""",
        (*params, *grade_params, subject_param),
    )
    rows = [dict(r) if isinstance(r, dict) else dict(zip((field[0] for field in cur.description), r))
            for r in cur.fetchall()]
    if from_science:
        projected = (row if row["subject"] == canonical else social_copy(row) for row in rows)
        return [row for row in projected if row is not None]
    if not recover:
        return rows
    return [item for item in map(public_grade, rows) if grade_fits(item["grade_level"], grade_label(grade_level))]


def grade_fits(label: Optional[str], grade: Optional[str]) -> bool:
    """Whether a standard's grade label ("6", "6-8", "K-2") includes the class's grade."""
    if not label or not grade:
        return True
    span = grade_span(label)
    if span is None:
        return str(label).strip().upper() == str(grade).strip().upper()
    wanted = grade_to_int(grade)
    if wanted is None:
        return grade_span(grade) == span
    return span[0] <= wanted <= span[1]


def standard_details(
    codes: Iterable[str],
    state_code: Optional[str],
    grade_level: Optional[str],
    subject: Optional[str],
    teacher_id: Optional[str] = None,
    *,
    course: Optional[dict] = None,
) -> dict[str, dict]:
    """Resolve calendar spellings against the course selection before searching the teacher's lists."""
    from contextlib import closing
    from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows

    wanted = {code for code in codes if is_real_code(code)}
    if not wanted:
        return {}
    chosen = defaultdict(list)
    for row in (course or {}).get("standards", []):
        chosen[code_key(row["code"])].append(row)
    found = {}
    for code in list(wanted):
        if matches := chosen.get(code_key(code)):
            # Never replace an ambiguous course choice with a different state's or tier's row.
            wanted.remove(code)
            candidates = [r for r in matches if r["code"] == code] or matches
            if len(candidates) == 1:
                found[code] = candidates[0]
    if wanted:
        with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            found.update(resolve_standard_rows(
                cur, wanted, teacher_id=teacher_id, state_code=state_code, grade=grade_level,
                subject=subject, allow_other_grade=True,
            ))
    return {code: {**row, "code": code, "description": _one_line(row["description"]),
                   **({"catalog_code": row["code"]} if row["code"] != code else {})}
            for code, row in found.items()}


def standard_wordings(
    codes: Iterable[str],
    state_code: Optional[str],
    grade_level: Optional[str],
    subject: Optional[str],
    teacher_id: Optional[str] = None,
) -> dict[str, str]:
    """The text of each code."""
    details = standard_details(codes, state_code, grade_level, subject, teacher_id)
    return {code: detail["description"] for code, detail in details.items()}


def load_state_units(state_code: str, grade_level: str, subject: str, *, for_review: bool = False) -> dict:
    """The units a teacher can choose from. A state that is not loaded falls back to Common Core and says so."""
    canonical = standards_subject(subject) or subject
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        from src.lms_agents.tools.standards_coverage import state_selection
        from src.lms_agents.tools.standards_match import code_key
        from src.lms_agents.tools.standards_sources import source_disagreement
        raw = _fetch_rows(cur, grade_level, subject, "f.tier = 'state' AND f.state_code = %s", (state_code,))
        counts = {}
        standards, conflicts, matches = state_selection(state_code, grade_level, canonical, raw, counts=counts)
        note = None
        is_fallback = False
        # Keep agency differences separate from local duplicates on the review shelf.
        # Planning must also block a single disputed entry and any borrowed copy.
        if not for_review:
            held = {code_key(s["code"]) for s in standards if source_disagreement(s)}
            conflicts = sorted(set(conflicts) | held)
        if conflicts and not for_review:
            blocked = set(conflicts)
            standards = [s for s in standards if code_key(s["code"]) not in blocked]
            note = "Some state codes have conflicting wording or editions. Review them in Curriculum before using them."
        elif not standards and counts:
            note = "No usable state codes remain for this class. Review the source before planning."
        elif not standards:
            # Two different things: Lulia has none of this state's standards, or it has the state and
            # found nothing for this grade and subject. Only the first is said about the whole state.
            missing = state_is_loaded(cur, state_code) is False
            standards = clean_standards(
                _fetch_rows(cur, grade_level, subject, "f.tier = 'national'", ()), canonical
            )
            name = STATE_NAMES.get(str(state_code or "").upper(), state_code)
            if standards:
                is_fallback = True
                scope = "standards" if missing else "standards for this class"
                note = f"Lulia doesn't have {name} {scope} yet, so these come from Common Core."
            elif missing:
                note = (f"Lulia doesn't have {name} standards yet, and Common Core has none for {canonical}, "
                        "so there are no standards to list for this class. "
                        "Create still makes materials for it from your topic and the grade.")
    finally:
        cur.close()
        conn.close()

    notices = [note] if note else []
    if counts.get("other_subject_rows"):
        notices.append("Entries labeled for another subject are excluded.")
    if counts.get("uncoded_markers"):
        notices.append("Bullets without a standard code are excluded.")
    if counts.get("legacy_labels"):
        notices.append("Repeated list labels absent from the published grade standards are excluded.")
    if counts.get("wisconsin_math_placeholders"):
        notices.append("The math list skips numbered entries marked “Not applicable.”")
    if counts.get("wisconsin_math_parent_links"):
        notices.append("M.6.NS.A.1 and M.6.NS.B.2 appear under their published groups.")
    if counts.get("alternate_ladders"):
        notices.append("Alternate assessment levels that share a code are separate from this core science list.")
    if counts.get("attached_parts"):
        notices.append("Numbered or lettered details appear under their parent codes.")
    return {
        "state_code": state_code,
        "grade_level": grade_level,
        "subject": canonical,
        "framework_name": standards[0]["framework_name"] if standards else None,
        "is_fallback": is_fallback,
        "conflicting_codes": conflicts,
        "source_matches": matches,
        "note": " ".join(notices) or None,
        "full_year_available": (0 < len(standards) <= MAX_FULL_YEAR_STANDARDS
                                and not _spans_courses(state_code, grade_level, canonical, standards)),
        "standards": standards,
        "units": group_units(standards),
    }
