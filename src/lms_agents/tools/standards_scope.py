"""Keep the identity of a public state objective when reading legacy imports.

A few imports put whole social studies and digital literacy strands under
Science. Use only known catalog labels and identifiers, never words in a
statement. Read-only projections leave stored IDs, private and course
selections and publication files alone.
"""
from collections import Counter, defaultdict
import re

from src.lms_agents.tools.grade_levels import grade_label, grade_span, grade_to_int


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

# In these older outlines the number or letter restarts under each parent.
# A short identifier alone is never enough evidence to suppress a row.
_LABELS = {pair: re.compile(pattern, re.I) for pair, pattern in {
    ("ME", "Science"): r"[A-G]\.",
    ("NM", "Science"): r"[1-5]\.",
    ("OK", "Science"): r"[1-5A-C]\.",
    ("CA", "Science"): r"LS[1-4]\.[A-D]",
    ("UT", "Science"): r"[A-Z]\.",
    ("DE", "Science"): r"[A-Z]\.",
    ("MD", "Science"): r"[A-Z]\.",
    ("RI", "Science"): r"\d{1,2}[A-Z]",
    ("DC", "Science"): r"\d{1,2}\.",
    ("LA", "Science"): r"\d{1,2}\.",
    ("MA", "Science"): r"\d{1,2}\.",
    ("MA", "Math"): r"MA\.4\.a",
    ("AZ", "Science"): r"Core",
    ("MI", "Math"): r"EE\.N\.CN\.2",
    ("HI", "Social Studies"): r"5:",
    ("AZ", "Math"): r"S\.MD\.3",
    ("FL", "Science"): r"SC\.8\.E\.5\.In\.1",
    ("AL", "ELA"): r"a\.",
    ("GA", "Social Studies"): r"\d{1,2}\.",
    ("MS", "Social Studies"): r"[A-Z]\.",
    ("MN", "Math"): r"[23]",
    ("TN", "ELA"): r"[a-z]\)",
}.items()}
# These old science outlines number items locally under each heading.
_SCIENCE_PARENTS = {"ME": r"\[2\]", "NM": r"(?:I{1,3}:|[A-C]\.)", "OK": r"[1-6]:"}

# Some ELA grids reserve an empty cell for the same skill across grades.
# Match the entire notice as well as its exact location in the grid.
_EMPTY_ELA = re.compile(
    r"RL\.(?:[K1-8]|9-10|11-12)\.8|L\.[K1]\.3|W\.(?:[K12]\.(?:4|10)|[K123]\.9)|RF\.[2-5]\.[12]"
)
for _state in ("IA", "KS", "LA", "MS", "OH"):
    _LABELS[_state, "ELA"] = _EMPTY_ELA


def _empty_ela_cell(key, grade, variants):
    field, label, number = key.split(".")
    low, high = grade_span(label)
    if not low <= grade_to_int(grade) <= high:
        return False
    if field == "RL":
        notices = {"not applicable to literature", "not applicable for literature"}
    elif field == "RF":
        ordinal = {"2": "second", "3": "third", "4": "fourth", "5": "fifth"}[label]
        notices = {f"not applicable {prep} {target}" for prep in ("to", "for", "in")
                   for target in (f"grade {label}", f"{ordinal} grade")}
    else:
        start = {"3": 2, "4": 3, "10": 3, "9": 4}[number]
        notices = {f"begins in grade {start}"}
    return all(r.get("grade_level") == label and r["code"].strip() == key
               and " ".join((r.get("description") or "").casefold().split()).strip(" ().") in notices
               for r in variants)


_GROUPS = {
    # Grades 7–8 also have compacted courses with overlapping indicators.
    ("SC", "Math"): re.compile(r"[K1-6]\.[A-Z]+\.\d+"),
    ("NE", "Science"): re.compile(r"SC\.[K1-8]\.\d{1,2}"),
    ("UT", "Science"): re.compile(r"[K1-8]\.\d"),
    ("UT", "Social Studies"): re.compile(r"[K1-6]\.\d"),
    ("GA", "ELA"): re.compile(r"(?:[K1-9]|1[0-2])\.[FLPT]\.[A-Z]+"),
    ("NC", "ELA"): re.compile(r"(?:RL|RI|L|RF|W|SL)\.[K1-8]"),
    ("RI", "ELA"): re.compile(r"(?:RL|RI|L|RF|W|SL)\.[K1-8]"),
    ("OR", "Science"): re.compile(r"(?:[K1-5]|MS|HS)\.(?:LS|PS|ESS|ETS)\d"),
}


# code_key normalizes typed science references to the hyphenated spelling.
_TN_BIODIVERSITY = re.compile(r"6[.-]LS4(?:[.-]\d+)?")


_SECTION_SCOPES = {("AZ", "Science"), ("MI", "Math"), ("HI", "Social Studies")}


def is_outline_label(state, subject, code):
    """Identify possible label lookups that need the full grade context."""
    if (state, subject) == ("AR", "ELA"):
        from src.lms_agents.tools.arkansas_ela_scope import is_course_code
        return is_course_code(code.strip().upper())
    if (state, subject) == ("CA", "Science") and code.strip().upper() == "7.IE.0":
        return True
    if (state, subject) == ("TN", "Science") and _TN_BIODIVERSITY.fullmatch(code.strip().upper()):
        return True
    if (state, subject) == ("OR", "Science") and re.fullmatch(r"[K1-8]\.\d+", code.strip()):
        return True
    return any(pattern and pattern.fullmatch(code.strip()) for pattern in (
        _LABELS.get((state, subject)), _GROUPS.get((state, subject))))


def needs_grade_context(row):
    """Context-dependent labels must pass a full public tree check before a new match."""
    if row.get("tier") != "state" or row.get("uploaded_by") is not None or row.get("course_id"):
        return False
    state, subject = row.get("state_code"), row.get("subject")
    if (state, subject) == ("VA", "Math") and row.get("grade_level") == "9-12":
        return (row.get("code") or "").strip().casefold() in {"a)", "b)", "c)", "d)"}
    if (state, subject) == ("NJ", "Math"):
        from src.lms_agents.tools.new_jersey_math_scope import requires_context
        return requires_context(row)
    if (state, subject) in _SECTION_SCOPES or (state, subject) in {("AZ", "Math"), ("FL", "Science"), ("AL", "ELA")}:
        return is_outline_label(state, subject, row.get("code") or "")
    if (state, subject) == ("CA", "Science"):
        return (row.get("code") or "").strip().upper() == "7.IE.0"
    if (state, subject) == ("TN", "Science"):
        return bool(_TN_BIODIVERSITY.fullmatch((row.get("code") or "").strip().upper()))
    if (state, subject) in {("OR", "Science"), ("ME", "Science"), ("AR", "ELA"), ("MN", "Math"), ("MA", "Math")}:
        return is_outline_label(state, subject, row.get("code") or "")
    return False


def repeated_labels(state, grade, subject, rows, cleaned):
    """Retire repeated labels only with a complete publication or intact equivalent outlines."""
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code

    pattern = _LABELS.get((state, subject))
    grade = grade_label(grade)
    if (state, subject) in {("AZ", "Math"), ("FL", "Science"), ("AL", "ELA")}:
        from src.lms_agents.tools.standards_import_copies import redundant_label
        return redundant_label(state, grade, subject, rows, cleaned)
    if (state, subject) in _SECTION_SCOPES:
        from src.lms_agents.tools.standards_import_copies import section_labels
        return section_labels(state, grade, subject, rows, cleaned)
    if (state, subject) == ("NM", "Science") and grade not in {"K", "2", "3", "4"}:
        from src.lms_agents.tools.new_mexico_science_scope import repeated_numbers

        return repeated_numbers(grade, rows, cleaned)
    source = PUBLICATIONS.get(REFERENCE.get((state, grade, subject)))
    if not pattern or not source or not source.wording:
        return set()
    expected = source.codes[grade]
    if not expected or not expected.issubset({canonical_code(r["code"]) for r in cleaned}):
        return set()
    if (len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("tier") != "state" or r.get("uploaded_by") is not None
                   or r.get("state_code") != state or r.get("subject") != subject for r in rows)):
        return set()
    if (state, subject) == ("MA", "Math"):
        if (grade == "6" and "MA.4.A" not in expected
                and _massachusetts_suffix(rows, source.wording.get(grade, {}))):
            return {"MA.4.A"}
        return set()
    if (state, subject) == ("MN", "Math"):
        if (grade in {"2", "3"} and grade not in expected and _minnesota_label(grade, rows)
                and not any(code_key(r.get("code")) == grade and r.get("code") != grade for r in rows)):
            return {grade}
        return set()
    by_id = {str(r["standard_id"]): r for r in rows}
    labels = defaultdict(list)
    for row in rows:
        key = code_key(row["code"])
        if pattern.fullmatch(key):
            labels[key].append(row)
    omitted = set()
    for key, variants in labels.items():
        # California's repeated life science DCI labels are support material
        # within the high school band. Keep every other use of these codes.
        if (state, subject) == ("CA", "Science") and any(
                r.get("grade_level") != "9-12" or r.get("domain") != "Disciplinary Core Ideas"
                for r in variants):
            continue
        if pattern is _EMPTY_ELA and not _empty_ela_cell(key, grade, variants):
            continue
        if (state, subject) == ("ME", "Science") and key[0] in "ABCDE":
            # A. is a strand heading above A1, A2, etc. The same import
            # restarts lowercase a. under many unrelated [2] sections.
            # Keep the heading in the tree; only the parts are local labels.
            roots = [r for r in variants if r["code"] == key and not r.get("parent_id")]
            if len(roots) != 1 or not roots[0].get("standard_id"):
                continue
            root = roots[0]
            band = root.get("grade_level")
            if (band not in {"3-5", "6-8", "9-12"} or not grade_span(band)[0] <= grade_to_int(grade) <= grade_span(band)[1]
                    or any(r.get("grade_level") != band or r.get("course_id") for r in variants)
                    or not any(r.get("parent_id") == root["standard_id"] and r.get("code") == key[0] + "1"
                               and r.get("grade_level") == band for r in rows)):
                continue
            variants = [r for r in variants if r is not root]
            if (any(r["code"] != key.lower() or not r.get("standard_id") for r in variants)
                    or len({r.get("parent_id") for r in variants}) != len(variants)
                    or any(r["standard_id"] == root["standard_id"] for r in cleaned)):
                continue
        parents = {str(r.get("parent_id") or "") for r in variants}
        if subject == "Science" and state in _SCIENCE_PARENTS:
            parent_code = _SCIENCE_PARENTS[state]
            if state == "OK" and key[0].isalpha():
                parent_code = r"[1-3]\."
            if not all(re.fullmatch(parent_code, (by_id.get(p, {}).get("code") or "").strip()) for p in parents):
                continue
        if (len(parents) > 1 and "" not in parents and parents <= by_id.keys()
                and all(r.get("grade_level") == by_id[str(r["parent_id"])].get("grade_level")
                        for r in variants)):
            omitted.add(key)
    return omitted - {code_key(c) for c in expected}


def published_science_leaf(parent, child, siblings):
    """The Tennessee science outline nests a printed objective beneath its strand.

    Only a preferred leaf that accounts for the full published group on its
    own may pass the part filter. Keep all existing grade and ancestry checks.
    """
    from src.lms_agents.tools.standards_sources import (
        PUBLICATIONS, REFERENCE, source_disagreement, wording_digest,
    )

    grade = child.get("grade_level")
    code = child.get("code") or ""
    prefix = parent.get("code") or ""
    if (not re.fullmatch(r"[K1-8]\.(?:LS|PS|ESS|ETS)\d", prefix)
            or not code.startswith(prefix + ".") or len(siblings) != 1
            or not child.get("framework_id") or not child.get("standard_id")
            or not parent.get("standard_id") or parent["standard_id"] == child["standard_id"]
            or str(child.get("parent_id")) != str(parent["standard_id"])
            or not parent.get("description") or child.get("domain") != parent["description"]
            or any(row.get("tier") != "state" or row.get("state_code") != "TN"
                   or row.get("subject") != "Science" or row.get("grade_level") != grade
                   or row.get("framework_id") != child["framework_id"] or row.get("course_id")
                   or row.get("uploaded_by") is not None or source_disagreement(row)
                   for row in (parent, child))):
        return False
    name = REFERENCE.get(("TN", grade, "Science"))
    if name != "tn-science-2022":
        return False
    published = (PUBLICATIONS[name].wording or {}).get(grade, {})
    return (prefix not in published and {k for k in published if k.startswith(prefix + ".")} == {code}
            and published[code] == wording_digest(child.get("description")))


def _published_children(state, grade, subject, rows):
    """Recognize a group heading only when its numbered children are printed objectives."""
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, canonical_code

    pattern = _GROUPS.get((state, subject))
    grade = grade_label(grade)
    source = PUBLICATIONS.get(REFERENCE.get((state, grade, subject)))
    if not pattern or not source:
        return rows
    codes = source.codes[grade]
    children = defaultdict(list)
    for row in rows:
        if row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
    output = []
    for parent in rows:
        code = (parent.get("code") or "").strip()
        members = children.get(str(parent.get("standard_id")))
        # For South Carolina require the complete linked set in the
        # printed grade. Partial or duplicated imports stay unchanged.
        if (members and (state, subject) == ("SC", "Math") and pattern.fullmatch(code)
                and (grade != parent.get("grade_level") or parent.get("course_id")
                     or any(c.get("course_id") for c in members)
                     or sorted(c.get("code") or "" for c in members)
                     != sorted(k for k in codes if k.startswith(code + ".")))):
            output.append(parent)
            continue
        if (members and pattern.fullmatch(code) and canonical_code(code) not in codes
                and parent.get("tier") == "state" and parent.get("state_code") == state
                and parent.get("subject") == subject and parent.get("framework_id")
                and parent.get("uploaded_by") is None
                and all(all(c.get(field) == parent.get(field) for field in _SCOPE)
                        and canonical_code(c["code"]) in codes and c.get("description")
                        and re.fullmatch(re.escape(code) + r"\.\d+", c["code"].strip()) for c in members)):
            # Keep the ancestor in the tree so the cleaner still checks its
            # support status and its children retain their strand and topic.
            parent = {**parent, "code": ""}
        output.append(parent)
    return output


# These imports combine Science with other courses. Require the observed
# grade, identifier and strand together. Data analysis and problem solving
# alone are valid science topics.
_AR_COMPUTING = {
    "computational thinking and problem solving": {"1", "2"},
    "students will analyze problem-solving strategies.": {"1"},
    "data and information": {"3", "4"},
    "algorithms and programs": {"5", "6"},
    "computers and communications": {"7", "8", "9"},
    "community, global, and ethical impacts": {"10"},
}
_OK_COMPUTING = {
    "AP": (r"A|C|M|V|PD", {"algorithms & programming", "algorithms and programming", "algorithms & programming (ap)"}),
    "DA": (r"A|CVT|IM|S", {"data analysis", "data analysis (da)"}),
    "NI": (r"C|CY|NCO", {"network & the internet", "networks & the internet", "networks & the internet (ni)"}),
}


# Virginia's historical Science import also contains the numbered civics
# outline, history skills by grade, and a computer science elective.
_VA_HISTORY = dict(zip(("K", *map(str, range(1, 13))),
                       ("K", "1", "2", "3", "VS", "USI", "USII", "CE", "WG", "WHI", "WHII", "VUS", "GOVT")))
_VA_CIVICS = {
    name: str(number) for number, name in enumerate((
        "citizenship", "government of the people, by the people, for the people", "the constitution",
        "legislative branch", "executive branch", "judicial branch", "checks & balances", "political parties",
        "voting & elections", "public policy & media", "federalism", "state government", "local government",
        "econ 101: structure, operations of us econonmy", "econ 102: business, bank & trade",
        "econ 103: role of govt in us economy", "personal finance",
    ), 1)
}
_VA_GOVERNMENT = {
    "foundations of american constitutional government": r"[1-5]",
    "elections": r"[6-9]",
    "state and local government": r"1[0-3]",
    "the role of the government in the economy": "14",
}


def _virginia_other_subject(grade, code, domain):
    if domain == "skills" and grade in _VA_HISTORY:
        suffix = "i" if grade in {"K", "1", "2", "3", "4", "5", "6", "7"} else "j"
        return bool(re.fullmatch(rf"S\.{_VA_HISTORY[grade]}(?:\.[a-{suffix}])?", code))
    if grade == "7-8" and domain in _VA_CIVICS:
        # Public Policy's parent was imported as 1, its children as 10a and 10b.
        if domain == "public policy & media":
            return code in {"1", "10a", "10b"}
        return bool(re.fullmatch(_VA_CIVICS[domain] + r"[a-f]?", code))
    if grade == "6-8":
        if domain == "6, 9, and 18-week module":
            return bool(re.fullmatch(r"MSCSE\.(?:[1-9]|1\d|2[01])", code))
        if domain == "36-week module":
            return bool(re.fullmatch(r"MSCSE\.2(?:2(?:\.[a-c])?|[3-6])", code))
    if grade == "12" and domain in _VA_GOVERNMENT:
        return bool(re.fullmatch(rf"GOVT\.{_VA_GOVERNMENT[domain]}(?:\.[a-h])?", code))
    if grade == "9-12" and domain == "world history & geography to 1500":
        return code in {"WHI", "WHI.C", "WHI.CC", "WHI.CE", "WHI.G", "WHI.HO", "WHI.PCC", "WHI.RI"}
    return False


def _other_course(state, grade, code, domain):
    if state == "MI" and grade == "9-12" and domain == "career ready skills":
        return bool(re.fullmatch(r"A|[1-9]|1[0-2]", code))
    if state == "AR" and grade == "9-12":
        match = re.fullmatch(r"CSL[1-4]\.(\d+)\.\d+", code)
        return bool(match and match[1] in _AR_COMPUTING.get(domain, ()))
    if state == "OK":
        # Grade 7 has a parallel import with literal T suffixes. Dropping
        # just the headings would promote its children as science objectives.
        if grade == "7":
            if domain == "data analysis" and code in {"7.DAT", "7.DA.CVTT", "7.DA.S.1T"}:
                return True
            if domain == "algorithms & programming" and re.fullmatch(r"7\.AP\.PD\.[1-5]T", code):
                return True
        match = re.fullmatch(
            r"([K1-8]|L[12])\.(AP|DA|NI)(?:\.([A-Z]{1,3})(?:\.0?[1-7])?)?", code)
        if not match or grade != {"L1": "9-10", "L2": "11-12"}.get(match[1], match[1]):
            return False
        if domain == "program development":
            return match.groups() == ("L1", "AP", "PD")
        parts, strands = _OK_COMPUTING[match[2]]
        return domain in strands and (not match[3] or bool(re.fullmatch(parts, match[3])))
    return False


def oklahoma_ela_grade(row):
    """Identify the printed grade on a literal objective in the public 6–12 import."""
    if (row.get("state_code") != "OK" or row.get("subject") != "ELA"
            or row.get("tier") != "state" or row.get("uploaded_by") is not None
            or row.get("course_id") or row.get("grade_level") != "6-12"):
        return None
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

    code = row.get("code") or ""
    grade = code.partition(".")[0]
    name = REFERENCE.get(("OK", grade, "ELA"))
    if name != "ok-ela-2021" or grade not in {"6", "7", "8", "9", "10", "11", "12"}:
        return None
    source = PUBLICATIONS[name]
    if source.wording and [g for g, codes in source.wording.items() if code in codes] == [grade]:
        return grade
    return None


_HISTORY_TITLES = {
    ("CA", "K"): "learning and working now and long ago",
    ("CA", "1"): "a child's place in time and space",
    ("CA", "2"): "people who make a difference",
    ("CA", "3"): "continuity and change",
    ("MA", "K"): "kindergarten: many roles in living learning and working together",
}


# The 2019 North Dakota computing strands were also imported under Science.
# Both the grade-specific identifier and the corresponding domain must agree.
_ND_DIGITAL = {
    "A": "access", "C": "create", "DCA": "data creation & analysis", "DD": "development & design",
    "DI": "digital identity", "E": "evaluate", "HS": "hardware & software", "IC": "impacts of computing",
    "IP": "intellectual property", "NI": "networks & internet", "PSA": "problem solving & algorithms",
    "RU": "responsible use", "SE": "safety & ethics", "SI": "social interactions", "T": "troubleshooting",
}


def _nd_computing(grade, code, domain):
    match = re.fullmatch(r"(K|[1-9]|1[0-2])\.([A-Z]{1,3})(?:\.\d+)?", code)
    if not match or match[1] != grade or match[2] not in _ND_DIGITAL:
        return False
    strand = match[2]
    # A few grade headings have a displaced colon or omit the label entirely.
    return (domain.startswith(_ND_DIGITAL[strand] + ":")
            or (strand == "E" and domain.startswith("information sources can be evaluated for accuracy, currency,"))
            or (strand == "NI" and domain.startswith("networks & internet networks: link "))
            or (strand == "RU" and domain.startswith("responsible: use respect and dignity ")))


def _minnesota_label(grade, rows):
    """One bare number labels both a strand and a subsection, never a benchmark."""
    headings = {"1": "Data Analysis", "2": "Spatial Reasoning", "3": "Patterns and Relationships"}
    roots = [r for r in rows if r.get("code") == grade and not r.get("parent_id")]
    sections = [r for r in rows if r.get("code") == grade and r.get("parent_id")]
    if len(roots) != 1 or len(sections) != 1:
        return False
    root, section = roots[0], sections[0]
    by_id = {r.get("standard_id"): r for r in rows}
    parent = by_id.get(section.get("parent_id"))
    if (not parent or not root.get("standard_id") or not section.get("standard_id")
            or len(by_id) != len(rows) or parent.get("parent_id")
            or any(r.get("grade_level") != grade or r.get("course_id") or r.get("teacher_id")
                   or r.get("is_active", True) is not True for r in (root, parent, section))
            or any(r.get("description") != headings[k] or r.get("domain") != headings[k]
                   or r.get("code") != k for r, k in ((root, grade), (parent, str(int(grade) - 1))))
            or section.get("domain") != parent.get("domain")):
        return False
    # Require the entire subsection and its separately coded child objectives.
    children = [r for r in rows if r.get("parent_id") == section["standard_id"]]
    prefix = f"{grade}.{parent['code']}.{grade}."
    return (sorted(r.get("code") or "" for r in children) == [prefix + str(i) for i in range(1, 2 if grade == "2" else 5)]
            and all(r.get("grade_level") == grade and r.get("description") and not r.get("course_id")
                    and r.get("domain") == section["domain"] for r in children)
            and sorted(r.get("code") or "" for r in rows if r.get("parent_id") == root["standard_id"])
            == (["3", "4"] if grade == "2" else ["5", "6", "7"]))


def _public_parts(rows, state, subject):
    from src.lms_agents.tools.standards_sources import source_disagreement

    return (len({r.get("framework_id") for r in rows}) == 1
            and len({r.get("standard_id") for r in rows}) == len(rows)
            and all(r.get("tier") == "state" and r.get("state_code") == state and r.get("grade_level") == "6"
                    and r.get("subject") == subject and r.get("framework_id") and r.get("standard_id")
                    and r.get("uploaded_by") is None and r.get("teacher_id") is None and not r.get("course_id")
                    and r.get("is_active", True) is True and (r.get("description") or "").strip()
                    and not source_disagreement(r) for r in rows))


def _california_investigation(rows):
    """The old grade 6 import numbers 7a–h from zero and repeats 7.IE.0 on the heading.

    Grade six, Investigation and Experimentation 7(a), “Develop a hypothesis.”
    https://www.cde.ca.gov/be/st/Ss/documents/sciencestnd.pdf#page=30
    This identifies the imported child only. It gives no current edition credit.
    """
    from src.lms_agents.tools.standards_match import code_key

    parts = [r for r in rows if code_key(r.get("code")).startswith("7.IE.")]
    if len(parts) != 9 or not _public_parts(parts, "CA", "Science"):
        return rows
    roots = [r for r in parts if not r.get("parent_id")]
    if len(roots) != 1 or roots[0]["code"] != "7.IE.0":
        return rows
    root = roots[0]
    heading = ("Investigation and Experimentation: Scientific progress is made by asking meaningful questions and "
               "conducting careful investigations. As a basis for understanding this concept and addressing the "
               "content in the other three strands, students should develop their own questions and perform "
               "investigations. Students will:")
    children = [r for r in parts if r is not root]
    if (" ".join(root["description"].split()) != heading or root.get("domain") != root["description"][:255]
            or sorted(r["code"] for r in children) != [f"7.IE.{i}" for i in range(8)]
            or any(r.get("parent_id") != root["standard_id"] or r.get("domain") != root["domain"]
                   or (r["code"] == "7.IE.0" and r["description"] != "Develop a hypothesis.") for r in children)):
        return rows
    ids = {r["standard_id"] for r in parts}
    if any(r.get("parent_id") in ids and r not in children for r in rows):
        return rows
    return [dict(r, code="") if r is root else r for r in rows]


def _massachusetts_suffix(rows, published):
    """MA.4.a restarts under both 6.NS.4 and 6.SP.4. Keep the fully qualified codes."""
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import wording_digest

    expected = {"6.NS.4", "6.SP.4", "6.NS.B.4", "6.SP.B.4", "6.SP.B.4.a"}
    codes = {k.upper() for k in expected} | {"MA.4.A"}
    group = [r for r in rows if code_key(r.get("code")) in codes]
    if len(group) != 7 or not _public_parts(group, "MA", "Math"):
        return False
    full = {r["code"]: r for r in group if r["code"] != "MA.4.a"}
    if full.keys() != expected:
        return False
    circle = "Read and interpret circle graphs."
    tasks = {"6.SP.4": ("Statistics and Probability", circle),
             "6.NS.4": ("The Number System", "Apply number theory concepts, including prime factorization and "
                        "relatively prime numbers, to the solution of problems.")}
    for code, (domain, task) in tasks.items():
        children = [r for r in rows if r.get("parent_id") == full[code]["standard_id"]]
        if (len(children) != 1 or children[0].get("code") != "MA.4.a"
                or children[0].get("description") != task or children[0].get("domain") != domain
                or full[code].get("domain") != domain):
            return False
    sp, ns, child = full["6.SP.B.4"], full["6.NS.B.4"], full["6.SP.B.4.a"]
    return (child.get("parent_id") == sp["standard_id"] and child["description"] == circle
            and published.get("6.SP.B.4") == wording_digest(sp["description"] + " a. " + circle)
            and published.get("6.NS.B.4") == wording_digest(ns["description"]))


def _tennessee_biodiversity(rows):
    """Expose the sole published 6.LS4 child only for the complete three-outline import."""
    from src.lms_agents.tools.standards_sources import source_disagreement

    group = [r for r in rows if _TN_BIODIVERSITY.fullmatch((r.get("code") or "").strip().upper())]
    if (len(group) != 13 or len({r.get("standard_id") for r in group}) != 13
            or len({r.get("framework_id") for r in rows}) != 1
            or any(r.get("tier") != "state" or r.get("state_code") != "TN" or r.get("grade_level") != "6"
                   or r.get("subject") != "Science" or not r.get("standard_id") or not r.get("framework_id")
                   or r.get("uploaded_by") is not None or r.get("teacher_id") is not None
                   or r.get("course_id") or r.get("is_active", True) is not True or source_disagreement(r)
                   for r in group)):
        return rows
    parents = {r["standard_id"]: r for r in group if r.get("code") == "6.LS4" and not r.get("parent_id")}
    strands = {}
    bio = "Biological Change: Unity and Diversity"
    for identity, parent in parents.items():
        children = [r for r in rows if r.get("parent_id") == identity]
        if (not children or parent.get("description") != parent.get("domain")
                or sorted(c.get("code") or "" for c in children) != [f"6.LS4.{i+1}" for i in range(len(children))]
                or any(c not in group or c.get("domain") != parent.get("domain") for c in children)):
            return rows
        strands[len(children)] = (parent, children)
    if (len(parents) != 3 or strands.keys() != {1, 2, 7} or strands[7][0]["domain"] != "Earth’s Systems"
            or any(strands[i][0]["domain"] != bio for i in (1, 2))):
        return rows
    parent, children = strands[1]
    if not published_science_leaf(parent, children[0], children):
        return rows
    leaves = {r["standard_id"] for r in group} - parents.keys()
    if any(r.get("parent_id") in leaves for r in rows):
        return rows
    # Keep the correct strand as context, with no selectable heading. The
    # competing documents are left untouched in storage and saved references.
    return [({**r, "code": ""} if r is parent else r) for r in rows
            if r not in group or r is parent or r is children[0]]


def excluded_reason(row, grade=None):
    if row.get("tier") != "state" or row.get("uploaded_by") is not None or not row.get("state_code"):
        return None
    code = (row.get("code") or "").strip()
    if code in _UNCODED:
        return "uncoded_markers"
    state = row["state_code"]
    if grade and state == "OK" and (printed := oklahoma_ela_grade(row)) and printed != grade_label(grade):
        return "other_grade_rows"
    if row.get("subject") != "Science":
        return None
    domain = " ".join((row.get("domain") or "").casefold().split())
    grade_key = row.get("grade_level")
    if (not row.get("course_id") and _HISTORY_TITLES.get((state, grade_key)) == domain
            and (state == "CA" and re.fullmatch(rf"{grade_key}(?:\.\d+)+", code)
                 or state == "MA" and re.fullmatch(r"K\.T[1-4]\.\d+(?:\.[a-d])?", code))):
        return "other_subject_rows"
    if state == "VA" and not row.get("course_id") and _virginia_other_subject(row.get("grade_level"), code, domain):
        return "other_subject_rows"
    if state == "WI" and not row.get("course_id"):
        from src.lms_agents.tools.wisconsin_science_scope import other_subject
        if other_subject(row.get("grade_level"), code, domain):
            return "other_subject_rows"
    if _other_course(state, row.get("grade_level"), code, domain):
        return "other_subject_rows"
    if (state == "VT" and code.startswith("H&SS") and domain in {
            "civics, government and society", "physical and cultural geography", "history", "inquiry", "economics"}):
        return "other_subject_rows"
    if (state == "ND" and not row.get("course_id") and not row.get("teacher_id")
            and _nd_computing(grade_key, code, domain)):
        return "other_subject_rows"
    if (state == "MO" and (_COMPUTING.fullmatch(domain) or domain == "networks & the internet")
            and re.fullmatch(r"(?:[K1-8]|3-5|6-8|9-12)\.(?:AP|CS|DA|IC|NI)\.[A-Z]+\.\d{2}", code)):
        return "other_subject_rows"
    if state in {"MD", "WA"} and (_COMPUTING.fullmatch(domain) or domain == "data analysis"):
        return "other_subject_rows"
    if state not in _STRANDS:
        return None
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


_LA_SPLIT = frozenset({
    "K.CC.B.4", "K.CC.B.5", "K.NBT.A.1", "1.NBT.B.2", "1.NBT.C.4",
    "3.MD.A.1", "3.MD.C.7", "3.NF.A.2", "4.MD.C.5", "5.NBT.A.3",
    "6.NS.C.6", "6.SP.B.5", "7.NS.A.2", "8.EE.C.7", "8.G.A.1",
})


def _louisiana_parts(grade, rows, children, counts):
    """Restore lettered parts only if the entire objective matches the state document."""
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, source_disagreement, wording_digest

    name = REFERENCE.get(("LA", grade, "Math"))
    if name != "la-math-2017":
        return rows
    expected = PUBLICATIONS[name].wording.get(grade, {})
    keys = Counter(r.get("code") for r in rows)
    ids = Counter(str(r.get("standard_id")) for r in rows)

    def eligible(r):
        return (r.get("state_code") == "LA" and r.get("subject") == "Math" and r.get("grade_level") == grade
                and r.get("tier") == "state" and r.get("uploaded_by") is None and not r.get("course_id")
                and r.get("framework_id") and r.get("standard_id") and ids[str(r["standard_id"])] == 1
                and keys[r.get("code")] == 1 and (r.get("description") or "").strip()
                and not source_disagreement(r))

    def project(parent):
        key = parent.get("code")
        parts = children.get(str(parent.get("standard_id")))
        if key not in _LA_SPLIT or not parts or not eligible(parent):
            return parent
        if any(not eligible(p) or p.get("framework_id") != parent["framework_id"]
               or str(p.get("standard_id")) in children
               or not re.fullmatch(re.escape(key) + r"\.[a-z]", p.get("code") or "") for p in parts):
            return parent
        pieces = [parent["description"]]
        for part in sorted(parts, key=lambda r: r["code"]):
            pieces.extend((part["code"][-1] + ".", part["description"]))
        full = " ".join(" ".join(pieces).split())
        if key == "K.CC.B.5":
            full = full.replace('"How many?"', '“How many?”')
        elif key == "1.NBT.B.2":
            full = full.replace('"ten."', '“ten.”')
        elif key == "3.NF.A.2":
            full = full.replace("fraction 1/b on a", "fraction 1/ b on a")
        if wording_digest(full) != expected.get(key):
            return parent
        if counts is not None:
            counts["attached_parts"] = counts.get("attached_parts", 0) + len(parts)
            counts["outlined_objectives"] = counts.get("outlined_objectives", 0) + 1
        return {**parent, "description": full}

    return [project(r) for r in rows]


def outline_patterns(state, grade, subject):
    patterns = _OUTLINES.get((state, subject))
    grade = grade_label(grade)
    if state == "LA" and subject == "Math" and grade:
        parents = [re.escape(k) for k in sorted(_LA_SPLIT) if k.startswith(grade + ".")]
        if parents:
            pattern = "(?:" + "|".join(parents) + ")"
            return re.compile(pattern), re.compile(pattern + r"\.[a-z]")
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
    from src.lms_agents.tools.standards_recovery import has_early_import, has_social_import

    if not (state and grade and subject and stems and
            (has_early_import(state, grade, subject) or has_social_import(state, grade, subject)
             or outline_patterns(state, grade, subject) or (subject == "Science" and state in _STRANDS))):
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


def _virginia_math_markers(grade, rows, counts):
    """Keep unresolved parts in their trees, never promote a reused letter to a grade objective.

    Unique parents have already absorbed their parts. Some archived outlines
    also contain a second version of the numbered parent. Keep both versions
    and any dispute between them. No edition or composite code is inferred.
    """
    from src.lms_agents.tools.curriculum_units import clean_standards, _SUPPORT_HEADING, _one_line
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_sources import REFERENCE

    if (("VA", grade, "Math") in REFERENCE or len({r.get("framework_id") for r in rows}) != 1
            or any(not r.get("framework_id") or r.get("tier") != "state" or r.get("uploaded_by") is not None
                   or r.get("course_id") or r.get("state_code") != "VA" or r.get("subject") != "Math" for r in rows)):
        return rows
    ids = {str(r["standard_id"]): r for r in rows if r.get("standard_id")}
    if len(ids) != len(rows):
        return rows
    groups = defaultdict(list)
    siblings = defaultdict(list)
    for row in rows:
        key = code_key(row.get("code"))
        if re.fullmatch(r"[A-E]\)", key):
            groups[key].append(row)
        if row.get("parent_id"):
            siblings[str(row["parent_id"])].append(row)
    if not any(len(group) > 1 for group in groups.values()):
        return rows

    before = clean_standards(rows, "Math")
    visible = {r["code"] for r in before if r.get("grade_level") == grade}
    proven = {}
    for parent_id, parts in siblings.items():
        parent = ids.get(parent_id)
        if (not parent or parent.get("grade_level") != grade or parent.get("code") not in visible
                or not re.fullmatch(rf"{grade}\.\d+", parent["code"]) or not _one_line(parent.get("description"))
                or not 2 <= len(parts) <= 5):
            continue
        if ({p.get("code") for p in parts} != {letter + ")" for letter in "abcde"[:len(parts)]}
                or any(p.get("grade_level") != grade or p.get("domain") != parent.get("domain")
                       or str(p["standard_id"]) in siblings or not _one_line(p.get("description"))
                       or _SUPPORT_HEADING.match(_one_line(p["description"])) for p in parts)):
            continue
        proven[parent_id] = parent["code"]

    hidden = set()
    for key, group in groups.items():
        parents = {proven.get(str(r.get("parent_id"))) for r in group}
        if None not in parents and len(parents) > 1:
            hidden.add(key)
    # Blank only the list marker on a temporary copy. Removing the entire row
    # could make an incomplete heading look like a standalone standard.
    if not hidden:
        return rows
    projected = [{**r, "code": ""} if code_key(r.get("code")) in hidden else r for r in rows]
    if clean_standards(projected, "Math") != [r for r in before if code_key(r["code"]) not in hidden]:
        return rows
    if counts is not None:
        counts["uncoded_markers"] = counts.get("uncoded_markers", 0) + sum(len(groups[k]) for k in hidden)
    return projected


def _oregon_social_child(row, grade, by_id):
    """Some K–8 social studies outlines share both a subject and a code with science."""
    if (row.get("tier") != "state" or row.get("uploaded_by") is not None or row.get("course_id")
            or row.get("state_code") != "OR" or row.get("subject") != "Science"
            or not row.get("framework_id") or row.get("grade_level") != grade
            or not re.fullmatch(r"[K1-8]", grade or "")
            or not re.fullmatch(rf"{grade}\.\d+", row.get("code") or "")):
        return False
    parent = by_id.get(row.get("parent_id"))
    if (not parent or parent.get("course_id") or not row.get("parent_id")
            or any(parent.get(k) != row.get(k) for k in (*_SCOPE, "domain"))):
        return False
    domain = row.get("domain")
    if parent.get("code") == "[1]" and domain == "Grade Level Standards":
        return parent.get("description") in {
            "Historical Knowledge", "Historical Thinking", "Geography",
            "Civics and Government", "Economics/Financial Literacy", "Social Science Analysis",
        }
    return (grade == "7" and parent.get("code") == "[0]" and parent.get("description") == domain
            and domain in {"Civics and Government—Eastern Hemisphere", "Economics—Eastern Hemisphere",
                           "Geography—Eastern Hemisphere", "Historical Knowledge"})


def prepare_state_rows(state, grade, subject, rows, counts=None):
    """Preserve markers in context only for complete, unambiguous sibling sets."""
    from src.lms_agents.tools.standards_match import code_key

    patterns = outline_patterns(state, grade, subject)
    children = defaultdict(list)
    oregon = {r.get("standard_id"): r for r in rows} if (state, subject) == ("OR", "Science") else {}
    kept = []
    for row in rows:
        # Retain the original child links for the completeness check, even
        # when one of the entries itself cannot be used as a standard.
        if patterns and row.get("parent_id"):
            children[str(row["parent_id"])].append(row)
        reason = excluded_reason(row, grade) if row.get("state_code") == state and row.get("subject") == subject else None
        if not reason and oregon and _oregon_social_child(row, grade_label(grade), oregon):
            reason = "other_subject_rows"
        if reason:
            if counts is not None:
                counts[reason] = counts.get(reason, 0) + 1
            if row.get("parent_id"):
                # Preserve the link for heading detection. Removing every
                # child could turn its section heading into a new objective.
                kept.append({**row, "code": ""})
        else:
            kept.append(row)
    if subject == "ELA":
        from src.lms_agents.tools.standards_literacy_scope import core_ela_rows
        kept = core_ela_rows(state, grade, kept, counts)
        if state == "AR":
            from src.lms_agents.tools.arkansas_ela_scope import core_rows
            kept = core_rows(grade, kept, counts)
    if (state, subject) == ("VA", "Math") and not patterns:
        from src.lms_agents.tools.virginia_math_scope import secondary_rows
        kept = secondary_rows(grade, kept, counts)
    if (state, grade_label(grade), subject) == ("CA", "6", "Science"):
        kept = _california_investigation(kept)
    if (state, grade_label(grade), subject) == ("TN", "6", "Science"):
        kept = _tennessee_biodiversity(kept)
    if (state, subject) == ("IA", "Science"):
        from src.lms_agents.tools.iowa_science_scope import core_rows as iowa_core_rows
        kept = iowa_core_rows(grade, kept, counts)
    if (state, subject) == ("WI", "Science"):
        from src.lms_agents.tools.wisconsin_science_scope import core_rows as wisconsin_core_rows
        kept = wisconsin_core_rows(grade, kept, counts)
    if (state, subject) == ("WI", "Math"):
        from src.lms_agents.tools.wisconsin_math_scope import core_rows as wisconsin_math_rows
        kept = wisconsin_math_rows(grade, kept, counts)
    if (state, subject) == ("NJ", "Math"):
        from src.lms_agents.tools.new_jersey_math_scope import project_clusters
        return project_clusters(grade_label(grade), kept, counts)
    if (state, subject) == ("LA", "Math") and patterns:
        return _louisiana_parts(grade_label(grade), kept, children, counts)
    if not patterns or not children:
        return _published_children(state, grade, subject, kept)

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
    projected = [merged.get(str(r.get("standard_id")), r) for r in kept if str(r.get("standard_id")) not in attached]
    if (state, subject) == ("VA", "Math"):
        return _virginia_math_markers(grade_label(grade), projected, counts)
    return projected
