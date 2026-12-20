"""Keep the identity of a public state objective when reading legacy imports.

A few imports put whole social studies and digital literacy strands under
Science. Use only known catalog labels and identifiers, never words in a
statement. Read-only projections leave stored IDs, private and course
selections and publication files alone.
"""
from collections import Counter, defaultdict
import re

from src.lms_agents.tools.grade_levels import grade_label


# Match the complete strand name except where an agency appends a topic.
_SOCIAL = re.compile(
    r"(?:civics(?: and (?:government|economics))?|economics(?: and financial literacy)?|geography|history)"
    r"(?: standards)?|social science analysis|historical thinking|historical knowledge \(focus: .*"
    r"|history \(local, state, national, and world\)|financial literacy|multicultural studies"
)
_COMPUTING = re.compile(
    r"(?:concept: )?(?:algorithms (?:and|&) programming|computing systems|impacts of computing|"
    r"networks? and the internet|networking and the internet|data (?:and|&) analysis)(?: \([a-z]{2}\))?"
    r"|cybersecurity|digital citizenship|computing and society|digital tools and collaboration"
)
_STRANDS = {state: re.compile(terms) for state, terms in {
    "VA": r"virginia studies|virginia and united states (?:government|history)|world geography|"
          r"introduction to history and social science: .*|united states history(?:: | to ).*|"
          r"world history and geography(?:: | to ).*|american constitutional government|the political process",
    "CA": r"historical and social sciences analysis skills|principles of american democracy and economics|"
          r"(?:united states history and geography|world history and geography|world history, culture, and geography): .*|"
          r"california: a changing state",
    "AZ": r"social studies and essential resources: ela connections",
    "IL": r"(?:kindergarten|[1-8](?:st|nd|rd|th) grade|high school) ilsss(?: - .*)?|economics/ financial literacy|"
          r"understand (?:political|economic|social) systems, .*",
    "MA": r"high school (?:world|united states) history .*|history and social science and the standards for literacy .*|"
          r"standards for history and social science practice|united states government and politics|"
          r"grade [67]: world geography and ancient civilizations i+|grade 8: united states and massachusetts government and civics.*|"
          r"grade 5: united states history to the civil war and the modern civil rights movement|"
          r"grade 4: north american geography, history, and peoples|personal financial literacy",
    "OR": r"civics and government",
    "AL": r"citizen of a digital culture|computational thinker|computing analyst|technology operations and concepts",
    "GA": r"digital citizen|digital awareness|computational thinker",
}.items()}
_UNCODED = frozenset({"•", "·", "–", "—", "-", "*", "●"})


def excluded_reason(row):
    if row.get("tier") != "state" or row.get("uploaded_by") is not None or not row.get("state_code"):
        return None
    code = (row.get("code") or "").strip()
    if code in _UNCODED:
        return "uncoded_markers"
    state = row["state_code"]
    if row.get("subject") != "Science" or state not in _STRANDS:
        return None
    domain = " ".join((row.get("domain") or "").casefold().split())
    if ((_SOCIAL.fullmatch(domain) and state in {"VA", "CA", "AZ", "OR", "MA", "IL"})
            or _COMPUTING.fullmatch(domain) or _STRANDS[state].fullmatch(domain)
            or (state == "VA" and re.match(r"^(?:VS|USI|USII|CE|WG|WHI|WHII|VUS|GOV)\.\d", code))
            or (state == "IL" and code.startswith("SS."))):
        return "other_subject_rows"
    return None


# Only the observed outlines with a grade-qualified parent. Do not infer a
# composite code from indentation, e.g. a bare "a)" has no statewide meaning.
_OUTLINES = {
    ("CT", "Science"): (r"{}\.\d+", r"\d+\."),
    ("DC", "Science"): (r"{}\.\d+\.", r"\d+\."),
    ("TX", "Math"): (r"\({}\.\d+\)", r"\([A-Z]\)"),
    ("VA", "Math"): (r"{}\.\d+", r"[a-z]\)"),
}
_SCOPE = ("grade_level", "subject", "state_code", "framework_id", "tier", "uploaded_by")


def outline_patterns(state, grade, subject):
    patterns = _OUTLINES.get((state, subject))
    grade = grade_label(grade)
    if patterns and grade and re.fullmatch(r"K|[1-8]", grade):
        return re.compile(patterns[0].format(grade)), re.compile(patterns[1])
    return None


def projected_objectives(cur, state, grade, subject):
    """Read eligible public objectives by ID for outlines and mixed-subject imports."""
    from src.lms_agents.tools.curriculum_units import _fetch_rows
    from src.lms_agents.tools.standards_coverage import state_selection
    from src.lms_agents.tools.standards_match import code_key

    raw = _fetch_rows(cur, grade_label(grade), subject, "f.tier = 'state' AND f.state_code = %s", (state,))
    kept, conflicts, _ = state_selection(state, grade, subject, raw)
    patterns = outline_patterns(state, grade, subject)
    return {r["standard_id"]: r for r in kept if code_key(r["code"]) not in conflicts
            and not (patterns and patterns[1].fullmatch(r["code"]))}


def approved_outline(cur, row, ref):
    """Rebuild a selected outline when the approved text extends the stored parent."""
    state, grade, subject = row.get("state_code"), row.get("grade_level"), row.get("subject")
    patterns = outline_patterns(state, grade, subject)
    if (not patterns or row.get("tier") != "state" or not patterns[0].fullmatch(row["code"])
            or ref.get("state_code") != state or ref.get("grade_level") != grade or ref.get("subject") != subject):
        return None
    found = projected_objectives(cur, state, grade, subject).get(str(row["standard_id"]))
    if (found and found["framework_id"] == str(row["framework_id"]) and found["code"] == row["code"]
            and found["description"] == " ".join(ref["description"].split())):
        return {**row, "description": found["description"]}
    return None


def projected_hits(cur, state, grade, subject, stems):
    """Search child text under the real parent, even when SQL saw only a list marker."""
    state = (state or "").upper()
    if not (state and grade and subject and stems and
            (outline_patterns(state, grade, subject) or (subject == "Science" and state in _STRANDS))):
        return []
    from src.lms_agents.tools.standards_match import _hay

    hits = []
    for row in projected_objectives(cur, state, grade, subject).values():
        item = {k: row[k] for k in ("standard_id", "code", "description", "grade_level", "subject",
                                    "framework_name", "tier", "state_code")}
        item["domain"] = row["strand"]
        hay = _hay(item)
        item["hits"] = sum(stem in hay for stem in stems)
        if item["hits"]:
            hits.append(item)
    return hits


def prepare_state_rows(state, grade, subject, rows, counts=None):
    """Preserve markers in context only for complete, unambiguous sibling sets."""
    from src.lms_agents.tools.standards_match import code_key

    patterns = outline_patterns(state, grade, subject)
    children = defaultdict(list)
    kept = []
    for row in rows:
        # Retain the original child links for the completeness check, even
        # when one of the entries itself cannot be used as a standard.
        if patterns and row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
        reason = excluded_reason(row) if row.get("state_code") == state and row.get("subject") == subject else None
        if reason:
            if counts is not None:
                counts[reason] = counts.get(reason, 0) + 1
            if reason == "uncoded_markers" and row.get("parent_id"):
                # Preserve the link for heading detection. Removing every
                # bullet could turn its section heading into a new objective.
                kept.append({**row, "code": ""})
        else:
            kept.append(row)
    if not patterns or not children:
        return kept

    from src.lms_agents.tools.curriculum_units import _SUPPORT_HEADING, _natural_key, _one_line
    parent_pattern, marker_pattern = patterns
    keys = Counter(code_key(r.get("code")) for r in kept)
    merged, attached = {}, set()
    for row in kept:
        identity = str(row.get("standard_id") or "")
        members = children.get(identity)
        code = (row.get("code") or "").strip()
        if (not members or not identity or not row.get("framework_id") or row.get("tier") != "state"
                or row.get("uploaded_by") is not None or row.get("state_code") != state
                or row.get("subject") != subject or grade_label(row.get("grade_level")) != grade_label(grade)
                or not parent_pattern.fullmatch(code) or keys[code_key(code)] != 1
                or not _one_line(row.get("description"))):
            continue
        labels = [(c.get("code") or "").strip() for c in members]
        if (len(set(labels)) != len(members) or not all(marker_pattern.fullmatch(c) for c in labels)
                or len({str(c.get("standard_id")) for c in members}) != len(members)
                or any(not c.get("standard_id") or str(c["standard_id"]) in children
                       or any(c.get(k) != row.get(k) for k in _SCOPE)
                       or excluded_reason(c) or not _one_line(c.get("description"))
                       or _SUPPORT_HEADING.match(_one_line(c["description"])) for c in members)):
            continue
        details = " ".join(f"{c['code'].strip()} {_one_line(c['description'])}"
                           for c in sorted(members, key=lambda c: _natural_key(c["code"].strip())))
        merged[identity] = {**row, "description": f"{_one_line(row['description'])} {details}"}
        attached.update(str(c["standard_id"]) for c in members)
    if counts is not None and attached:
        counts["attached_parts"] = len(attached)
        counts["outlined_objectives"] = len(merged)
    return [merged.get(str(r.get("standard_id")), r) for r in kept if str(r.get("standard_id")) not in attached]
