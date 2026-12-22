"""Recognize a small set of duplicate public import rows without certifying their edition.

The first entry in each group is the preferred *existing* row. Require the entire
group, including full text, domain and spelling. Never construct a new code.
"""
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, source_disagreement, wording_digest


_COPIES = {
    ("WY", "4", "Math", "4.OA.B"): (
        ("Operations and Algebraic Thinking", "4.OA.B", "Develop understanding of factors and multiples."),
        ("Operations And Algebraic Thinking", "4.OA.B", "Develop understanding of factors and multiples."),
        ("Operations and Algebraic Thinking", "CCSS.Math.Content.4.OA.B", "Gain familiarity with factors and multiples."),
    ),
    ("DC", "10", "Social Studies", "10.1"): (
        ("World History and Geography II: The Industrial Revolution to the Modern World", "10.1",
         "Students analyze the emergence and effects of the Industrial Revolution in England, France, Germany, "
         "Japan, and the United States."),
        ("World History and Geography II: The Industrial Revolution to the Modern World", "10.1",
         "Students explain the causes, major events, and global consequences of the Cold War."),
    ),
    ("DC", "11", "Social Studies", "11.1"): (
        ("U.S. History and Geography II: Industrial America to the Present", "11.1",
         "Students analyze the significant events in the founding of the nation and its attempts to realize "
         "the philosophy of government described in the Declaration of Independence."),
        ("U.S. History and Geography II: Industrial America to the Present", "11.1",
         "Students analyze the economic boom and social transformation of America midcentury."),
    ),
    ("DC", "12", "Social Studies", "12.1"): (
        ("Principles of U.S. Government", "12.1",
         "Students explain the fundamental principles and moral values of the American Republic as expressed "
         "in the U.S. Constitution and other essential documents of American democracy."),
        ("Principles of U.S. Government", "12.1",
         "Students analyze the development and evolution of civil rights for women and minorities and how "
         "these advances were made possible by expanding rights under the U.S. Constitution."),
    ),
    ("DC", "9", "Social Studies", "9.1"): (
        ("World History and Geography I: Middle Ages to the Age of Revolutions", "9.1",
         "Students analyze the geographic, political, economic, social, and religious structures of the "
         "civilizations of Islam in the Middle Ages."),
        ("World History and Geography I: Middle Ages to the Age of Revolutions", "9.1",
         "Students describe the rise of English Colonial Empires."),
    ),
    ("IA", "4", "Social Studies", "SS.4.16."): (
        ("Content Anchor Standards", "SS.4.16.",
         "Determine the consequences of sharing personal information with others. (21st century skills)"),
        ("Content Anchor Standards", "SS.4.16.",
         "Measure Risk Management Tools"),
    ),
    ("ID", "1", "Math", "1.MD.A"): (
        ("Measurement and Data", "1.MD.A",
         "Measure lengths indirectly and by iterating length units."),
        ("Measurement and Data", "1.MD.A",
         "Measure lengths indirectly and by iterating (repeating) length units."),
        ("Measurement and Data", "CCSS.Math.Content.1.MD.A",
         "Measure lengths indirectly and by iterating length units."),
    ),
    ("LA", "2", "Math", "2.OA.B.2"): (
        ("Operations and Algebraic Thinking", "2.OA.B.2",
         "Fluently add and subtract within 20 using mental strategies. By the end of Grade 2, know from memory "
         "all sums of two one-digit numbers."),
        ("Operations and Algebraic Thinking", "CCSS.Math.Content.2.OA.B.2",
         "Fluently add and subtract within 20 using mental strategies. By end of Grade 2, know from memory "
         "all sums of two one-digit numbers."),
    ),
    ("LA", "6", "Math", "6.NS.B.4"): (
        ("The Number System", "6.NS.B.4",
         "Find the greatest common factor of two whole numbers less than or equal to 100 and the least common "
         "multiple of two whole numbers less than or equal to 12. Use the distributive property to express "
         "a sum of two whole numbers 1–100 with a common factor as a multiple of a sum of two whole numbers "
         "with no common factor."),
        ("The Number System", "CCSS.Math.Content.6.NS.B.4",
         "Find the greatest common factor of two whole numbers less than or equal to 100 and the least common "
         "multiple of two whole numbers less than or equal to 12. Use the distributive property to express "
         "a sum of two whole numbers 1—100 with a common factor as a multiple of a sum of two whole numbers "
         "with no common factor."),
    ),
    ("LA", "8", "Math", "8.F.A.3"): (
        ("Functions", "8.F.A.3",
         "Interpret the equation y = mx + b as defining a linear function, whose graph is a straight line; "
         "categorize functions as linear or nonlinear when given equations, graphs, or tables."),
        ("Functions", "CCSS.Math.Content.8.F.A.3",
         "Interpret the equation y = mx + b as defining a linear function, whose graph is a straight line; "
         "give examples of functions that are not linear."),
    ),
    ("MD", "1", "Math", "1.MD.A"): (
        ("Measurement & Data", "1.MD.A",
         "Measure lengths indirectly and by iterating length units."),
        ("Measurement And Data", "1.MD.A",
         "Measure lengths indirectly and by iterating length unit."),
    ),
    ("MD", "K", "Math", "K.MD.A"): (
        ("Measurement & Data", "K.MD.A",
         "Describe and compare measurable attributes."),
        ("Measurement & Data", "K.MD.A",
         "Describe and compare measureable attributes."),
    ),
    ("MI", "5", "Math", "EE.5.NBT.H.5"): (
        ("Students demonstrate increasingly complex understanding of number sense.", "EE.5.NBT.H.5",
         "The student can multiply numbers up to 5 x 5."),
        ("Students demonstrate increasingly complex understanding of number sense.", "EE.5.NBT.H.5",
         "Multiply numbers up to 5 x 5."),
    ),
    ("MO", "7", "Math", "7.GM.A"): (
        ("Geometry and Measurement", "7.GM.A",
         "Draw and describe geometric figures and describe the relationships between them."),
        ("Geometry and Measurement", "7.GM.A",
         "Draw and describe geometrical figures and describe the relationships between them."),
    ),
    ("MO", "9-12", "Math", "G.SRT.C"): (
        ("Geometry", "G.SRT.C",
         "Define trigonometric ratios, and solve problems involving right triangles."),
        ("Similarity, Right Triangles, and Trigonometry", "G.SRT.C",
         "Define trigonometric ratios, solve problems involving right triangles."),
    ),
    ("SC", "5", "Math", "5.MD.B.2"): (
        ("Measurement and Data", "CCSS.Math.Content.5.MD.B.2",
         "Make a line plot to display a data set of measurements in fractions of a unit (1/2, 1/4, 1/8). Use "
         "operations on fractions for this grade to solve problems involving information presented in line "
         "plots."),
        ("Measurement and Data", "CCSS.Math.Content.5.MD.B.2",
         "Represent and interpret data."),
    ),
}

# Child counts for the two DC parent groups (.1 and the truncated .10).
_DISTRICT = {"9": (8, 4), "10": (8, 5), "11": (10, 6), "12": (6, 3)}


_HIGH_SCHOOL = frozenset({"9", "10", "11", "12"})


def _band(state, grade):
    return "9-12" if state == "MO" and grade in _HIGH_SCHOOL else grade


# Arizona's old import contains Cambridge Biology section headings.
# https://www.cambridgeinternational.org/Images/557028-2022-syllabus-.pdf#page=27
# These strings (including "evergy") are the exact catalog text.
_RESPIRATION = {
    "State that respiration involves the action of enzymes in cells": ("12.1", "Respiration"),
    "State the uses of evergy in the body of humans: muscle contraction, protein synthesis, cell division, "
    "active transport, growth, the passage of nerve impulses, and the maintenance of a constant body temperature":
        ("12.1", "Respiration"),
    "Define aerobic respiration as the chemical reactions in cells that use oxygen to break down nutrient molecules "
    "to release energy": ("12.2:", "Aerobic respiration"),
    "State the word equation for aerobic respiration as glucose + oxygen = carbon dioxide + water":
        ("12.2:", "Aerobic respiration"),
}

# https://www.hawaiipublicschools.org/DOE%20Forms/Social%20Studies/SocStudiesStandards.pdf#page=43
_CIVICS = {
    "Participation and Citizenship — Understand roles, rights (personal, economic, political), and responsibilities of "
    "the Ali'i, Kahuna, Maka'ainana and Kaua classes and how they participated in civic life",
    "Participation and Citizenship — Understand roles, rights (personal, economic, political), and responsibilities of "
    "American citizens and exercise them in civic action",
}

# The DLM family has three separately numbered elements. Michigan places
# them in grade 9. The bare dotted label is none of those three codes.
# https://www.michigan.gov/mde/-/media/Project/Websites/mde/Year/2015/10/29/DLM_Essential_Elements_Math_v4_5_2014_version.pdf#page=92
# https://www.michigan.gov/mde/-/media/Project/Websites/mde/Year/2017/05/16/Essential_Elements_MATH_document_1-15_draft_Grade_9.pdf#page=1
_MI_PARTS = {
    "EE.N-CN.2.a": "Use the commutative, associative, and distributive properties to add, subtract, and multiply whole numbers.",
    "EE.N-CN.2.b": "Solve real-world problems involving addition and subtraction of decimals, using models when needed.",
    "EE.N-CN.2.c": "Solve real-world problems involving multiplication of decimals and whole numbers, using models when needed.",
}


def _prose(row):
    return " ".join((row.get("description") or "").split())


def _parent(row, rows):
    identity = row.get("parent_id")
    parents = [r for r in rows if identity and r.get("standard_id") == identity]
    return parents[0] if len(parents) == 1 else {}


def _leaves(rows, group):
    ids = {r.get("standard_id") for r in group}
    return (len(ids) == len(group) and sum(r.get("standard_id") in ids for r in rows) == len(ids)
            and not any(r.get("parent_id") in ids for r in rows))


def section_labels(state, grade, subject, rows, cleaned):
    """Discard a known non-code only with the complete, unmodified import shape."""
    from src.lms_agents.tools.standards_match import code_key

    if (state, grade, subject) == ("AZ", "9", "Science"):
        label, domain, texts = "Core", "Respiration", _RESPIRATION
    elif (state, grade, subject) == ("HI", "4", "Social Studies"):
        label, domain, texts = "5:", "Political Science/Civics", _CIVICS
    elif state == "MI" and subject == "Math" and grade in _HIGH_SCHOOL:
        label, domain, texts = "EE.N.CN.2", None, _MI_PARTS.values()
    else:
        return set()
    key = code_key(label)
    source = PUBLICATIONS.get(REFERENCE.get((state, grade, subject)))
    if source and any(code_key(c) == key for c in source.codes[grade]):
        return set()
    group = [r for r in rows if code_key(r.get("code")) == key]
    if len(group) != len(texts) or not (framework := group[0].get("framework_id")):
        return set()

    def scoped(row, band=grade, strand=domain):
        return _public(row, framework, state, band, subject) and row.get("domain") == strand

    if (not _leaves(rows, group) or {_prose(r) for r in group} != set(texts)
            or any(r.get("code") != label or not scoped(r, "9-12" if state == "MI" else grade) for r in group)):
        return set()
    if state == "AZ":
        parents = [_parent(row, rows) for row in group]
        roots = [_parent(p, rows) for p in parents]
        if (len({p.get("standard_id") for p in parents}) != 2 or len({r.get("standard_id") for r in roots}) != 1
                or any(not scoped(p) or (p.get("code"), _prose(p)) != _RESPIRATION[_prose(row)]
                       for row, p in zip(group, parents))
                or any(not scoped(r) or r.get("parent_id") or r.get("code") != "12" or _prose(r) != domain for r in roots)):
            return set()
    elif state == "HI":
        # The two legacy headings share a strand. Require the surviving
        # benchmark in that very strand, even though its topic is under 4:.
        targets = [r for r in rows if code_key(r.get("code")) == "SS.4.5.1"]
        if len(targets) != 1:
            return set()
        target = targets[0]
        topic = _parent(target, rows)
        section = _parent(topic, rows)
        root = _parent(section, rows)
        if (not all(scoped(r) for r in (target, topic, section, root)) or root.get("parent_id")
                or root["code"] != "[0]" or _prose(root) != domain or section["code"] != "4:"
                or topic["code"] != "[2]" or _prose(topic) != "Civic Participation"
                or target["code"] != "SS.4.5.1" or target["standard_id"] not in {r["standard_id"] for r in cleaned}
                or _prose(target) != "Describe the roles, rights, and responsibilities of each class in pre-contact Hawaii"
                or any(r.get("parent_id") != root["standard_id"] for r in group)):
            return set()
    else:
        # Do not propagate the grade 9 elements to grades 10–12. None of
        # the three unsuffixed rows can identify an individual standard.
        if any(r.get("parent_id") for r in group):
            return set()
        if grade == "9":
            strand = "Students demonstrate increasingly complex understanding of number sense."
            parts = [r for r in rows if r.get("code") in _MI_PARTS]
            if (len(parts) != 3 or {r["code"]: _prose(r) for r in parts} != _MI_PARTS
                    or not _leaves(rows, parts) or not all(scoped(r, grade, strand) for r in parts)
                    or len({r.get("parent_id") for r in parts}) != 1
                    or not {r["standard_id"] for r in parts} <= {r["standard_id"] for r in cleaned}):
                return set()
            parent = _parent(parts[0], rows)
            if not scoped(parent, grade, strand) or parent["code"] != "[1]" or _prose(parent) != "Number and Quantity":
                return set()
    return {key}


# Only the two Michigan geometry pairs below differ by import punctuation.
# See page 2 of the grade 9 publication above and page 2 of grade 10.
# https://www.michigan.gov/mde/-/media/Project/Websites/mde/Year/2017/05/16/Essential_Elements_MATH_document_1-15_draft_Grade_10.pdf#page=2
_MI_GEOMETRY = {
    ("MI", "9", "Math", "EE.G-GPE.7"): (
        "Geometry - Expressing Geometric Properties with Equations",
        "Find perimeters and areas of squares and rectangles to solve real-world problems.",
        "Find perimeters and areas of squares and rectangles to solve real world problems.",
    ),
    ("MI", "10", "Math", "EE.G-GMD.4"): (
        "Geometry - Geometric Measurement and Dimension",
        ": Identify the shapes of two-dimensional cross-sections of three-dimensional objects.",
        "Identify the shapes of two dimensional cross-sections of three dimensional objects.",
    ),
}


def _geometry_copy(grade, key, group, rows, expected):
    if len(group) != 2 or not _leaves(rows, group) or not (framework := group[0].get("framework_id")):
        return None
    band_domain, specific, general = expected
    grade_domain = "Students demonstrate increasingly complex spatial reasoning and understanding of geometric principles."
    copies = {r.get("grade_level"): r for r in group}
    if copies.keys() != {grade, "9-12"}:
        return None
    for band, domain, text, label, title in ((grade, grade_domain, specific, "[1]", "Geometry"),
                                             ("9-12", band_domain, general, "[0]", band_domain)):
        row = copies[band]
        parent = _parent(row, rows)
        if (not all(_public(r, framework, "MI", band, "Math") and " ".join((r.get("domain") or "").split()) == domain
                    for r in (row, parent))
                or row["code"] != key or _prose(row) != text or parent["code"] != label or _prose(parent) != title):
            return None
    # Use the grade-specific copy except where the separator became part of the text.
    return str(copies["9-12" if specific.startswith(":") else grade]["standard_id"])


# The Washington import gave the parent its first child's code. This
# describes an imported hierarchy, never a match to the current edition.
# See docs/standards/washington-grade-3-science.md for the draft crosswalk.
_WA_ESE = ("WA", "3", "Science", "3.ESE.1-1")
# Exact wording fingerprints identify the nodes without relying on row
# order, persisted IDs, or a shared phrase in the priority and its leaves.
_WA_OUTLINE = (
    # code, index of parent, wording_digest in the unverified state import
    ("[0]", None, "39c22bf5239532fdcc6797c7258290bcf27a92fe48e11de2d0d1b17aabbee258"),
    ("[1]", 0, "1abb45486078e01b8ed0c3ee7fa77ad1c0fae35ffa5c2461eb8998fbcd53c712"),
    ("3.ESE.1-1", 1, "633445df040ee96d78962260b3970af7b71ec333386ab368d100448e31bd2397"),
    ("3.ESE.1-1", 2, "88fcb8125f4ad66e0bb52d541e21dad640f3d0ff52e5e9eb988b478431acfaef"),
    ("3.ESE.1-2", 2, "a64be324586d024332a7a91cdb7196c372fbd8ff5cd232781d9343cf312a5963"),
    ("3.ESE.1-3", 2, "5f91ef6af44fe403a384081340fe02eb5ca3761ca8bb9c8f0ad5b1cc186cd47c"),
)


def _washington_science_leaf(rows):
    from src.lms_agents.tools.standards_match import code_key

    edition = REFERENCE.get(_WA_ESE[:3])
    source = PUBLICATIONS.get(edition)
    if (edition != "wa-ngss-2013" or not source or source.state != "WA" or source.subject != "Science"
            or not source.codes.get("3") or "WA.3.ESE.1" in source.codes["3"]):
        return None
    domain = "Environmental and Sustainability Education"
    outline = [r for r in rows if r.get("domain") == domain]
    if len(outline) != len(_WA_OUTLINE) or not (framework := outline[0].get("framework_id")):
        return None
    by_text = {wording_digest(r.get("description")): r for r in outline}
    ids = [by_text.get(digest, {}).get("standard_id") for _, _, digest in _WA_OUTLINE]
    if not all(ids) or len(set(ids)) != len(ids):
        return None
    for code, parent, digest in _WA_OUTLINE:
        node = by_text[digest]
        if (not _public(node, framework, "WA", "3", "Science") or node.get("code") != code
                or node.get("parent_id") != (None if parent is None else ids[parent])
                or code in source.codes["3"]):
            return None
    # A different domain must not mask another copy, a new child, or a
    # corrected priority. Rerun normal reconciliation if the tree changes.
    for row in rows:
        if row.get("domain") != domain and (row.get("standard_id") in ids or row.get("parent_id") in ids
                                            or code_key(row.get("code")).startswith(("3.ESE.", "WA.3.ESE."))):
            return None
    return str(ids[3])


def _legacy_group(state, grade, subject, key):
    if subject != "Social Studies":
        return False
    return ((state == "IA" and grade in _HIGH_SCHOOL and key == _ECON_CODE.upper())
            or (state, grade, key) == ("TX", "7", "SS.7.7"))


def import_context(state, grade, subject, key):
    return ((state, grade, subject, key) == _WA_ESE
            or (state, grade, subject, key) in _MI_GEOMETRY
            or _legacy_group(state, grade, subject, key)
            or (state, _band(state, grade), subject, key) in _COPIES)


def _public(row, framework, state, grade, subject):
    return (row.get("framework_id") == framework and row.get("tier") == "state"
            and row.get("state_code") == state and row.get("grade_level") == grade
            and row.get("subject") == subject and row.get("uploaded_by") is None
            and row.get("teacher_id") is None and row.get("is_active", True) is True
            and not row.get("course_id") and row.get("standard_id") and not source_disagreement(row))


# Some public imports repeat a short label on two existing objectives. Never
# resolve the label to either of them. Omit it from the selectable outline
# only while both complete copies still survive in that same outline.
# Each pair gives the local label's parent, the full code's parent, the
# full code and the exact statement. Alabama teaches the parts under the
# full parent, so that parent must be selectable.
_ALIASES = {
    # https://www.alabamaachieves.org/wp-content/uploads/2021/02/ELA-Textbook-Review-Form-ELA-Grade-9.pdf#page=30
    ("AL", "9", "ELA"): ("a.", "Language Standards", "Language Standards", (
        ("L.9-10.1", "L.9.36", "L.9.36.a", "Apply rules of subject-verb agreement when the subject has compound "
         "parts joined by or with the second element as singular or plural."),
        ("L.9-10.2", "L.9.37", "L.9.37.a", "Use commas correctly with non-essential appositives."),
    )),
    # The two imported Common Core clusters have distinct .3 and .4 leaves
    # https://www.thecorestandards.org/Math/Content/HSS/MD/
    ("AZ", "9-12", "Math"): ("S.MD.3", "Using Probability to Make Decisions", "Using Probability to Make Decisions", (
        ("CCSS.Math.Content.HSS-MD.A", "CCSS.Math.Content.HSS-MD.A", "S.MD.A.3",
         "(+) Develop a probability distribution for a random variable defined for a sample space in which "
         "theoretical probabilities can be calculated; find the expected value."),
        ("CCSS.Math.Content.HSS-MD.A", "CCSS.Math.Content.HSS-MD.A", "S.MD.A.4",
         "(+) Develop a probability distribution for a random variable defined for a sample space in which "
         "probabilities are assigned empirically; find the expected value."),
    )),
    # Two Independent access-point outlines in the imported copy. Do not
    # attribute either spelling to a checked Florida publication.
    ("FL", "8", "Science"): ("SC.8.E.5.In.1", "Earth and Space Science", "Earth in Space and Time", (
        ("[2]", "[2]", "SC.8.E.5.In.a", "Compare the distances of the Moon, the Sun, and other stars from the Earth."),
        ("[2]", "[2]", "SC.8.E.5.In.m", "Identify effects of space research and exploration on Florida's economy."),
    )),
}


def redundant_label(state, grade, subject, rows, cleaned):
    from src.lms_agents.tools.standards_match import code_key

    band = "9-12" if state == "AZ" and grade in _HIGH_SCHOOL else grade
    spec = _ALIASES.get((state, band, subject))
    if not spec:
        return set()
    alias, old_domain, domain, pairs = spec
    key = code_key(alias)
    variants = [r for r in rows if code_key(r.get("code")) == key]
    if len(variants) != 2 or not (framework := variants[0].get("framework_id")):
        return set()
    source = PUBLICATIONS.get(REFERENCE.get((state, grade, subject)))
    if source and any(code_key(c) == key for c in source.codes[grade]):
        return set()
    visible = {r["standard_id"] for r in cleaned}
    branches = [set(), set()]
    leaves = set()
    for local, parent, full, wording in pairs:
        old_text = wording.replace("Florida's", "Florida’s")
        copies = [r for r in variants if r.get("description") == old_text and r.get("code") == alias]
        complete = [r for r in rows if code_key(r.get("code")) == code_key(full)]
        if (len(copies) != 1 or len(complete) != 1 or complete[0].get("code") != full
                or complete[0].get("description") != wording):
            return set()
        titles = []
        for branch, leaf, label, strand in ((branches[0], copies[0], local, old_domain),
                                            (branches[1], complete[0], parent, domain)):
            linked = [r for r in rows if r.get("standard_id") == leaf.get("parent_id")]
            if (len(linked) != 1 or linked[0].get("code") != label
                    or any(not _public(r, framework, state, band, subject) or r.get("domain") != strand
                           for r in (linked[0], leaf))):
                return set()
            branch.add(leaf["parent_id"])
            titles.append(linked[0].get("description"))
            leaves.add(leaf["standard_id"])
        title, full_title = titles
        if (not title or title.replace("standard English", "Standard English") != full_title
                or (state == "FL" and title != "Independent")
                or (state == "AZ" and title != "Calculate expected values and use them to solve problems")
                or (complete[0]["parent_id"] if state == "AL" else complete[0]["standard_id"]) not in visible):
            return set()
    # The Arizona and Florida copies must each form a pair of siblings,
    # while Alabama's two letters restart under different parents.
    parent_count = 2 if state == "AL" else 1
    ids = leaves | branches[0] | branches[1]
    if (any(len(branch) != parent_count for branch in branches) or len(ids) != 4 + 2 * parent_count
            or sum(r.get("standard_id") in ids for r in rows) != len(ids)
            or any(r.get("parent_id") in leaves for r in rows)):
        return set()
    return {key}


# Historical import only. The agency assigns the two outcomes to .22
# and .23 in both card sets. Never create .23 or move a saved ID.
# https://educate.iowa.gov/media/5838/download?inline=#page=6
# https://educate.iowa.gov/media/5824/download?inline=#page=4
_ECON_CODE = "SS-Econ.9-12.22."


def _iowa_economics(rows, group):
    from src.lms_agents.tools.standards_match import code_key

    if len(group) != 2 or not (framework := group[0].get("framework_id")):
        return None
    by_text = {" ".join((r.get("description") or "").split()): r for r in group}
    task = "Explain the role of specialization in trade."
    if set(by_text) != {task, "Explain how globalization has impacted various aspects of economic growth, labor "
                        "markets, and rights of citizens, the environment, and resource and income distribution "
                        "in different nations."}:
        return None
    parents = [r for r in rows if r.get("standard_id") == group[0].get("parent_id")]
    if len(parents) != 1:
        return None
    parent = parents[0]
    if (parent.get("code") != "E" or " ".join((parent.get("description") or "").split()) != "Assess the Global Economy"
            or any(not _public(r, framework, "IA", "9-12", "Social Studies")
                   or r.get("domain") != "9-12 Economics" for r in [parent, *group])
            or any(r.get("code") != _ECON_CODE or r.get("parent_id") != parent["standard_id"] for r in group)):
        return None
    ids = {r["standard_id"] for r in group}
    if (len(ids) != 2 or parent["standard_id"] in ids
            or sum(r.get("standard_id") in ids for r in rows) != 2):
        return None
    for row in rows:
        if row.get("parent_id") in ids or (row.get("parent_id") == parent["standard_id"]
                                           and row.get("standard_id") not in ids):
            return None
        if row.get("standard_id") not in ids and code_key(row.get("code")).rstrip(".") in {
                "SS-ECON.9-12.22", "SS-ECON.9-12.23"}:
            return None
    return str(by_text[task]["standard_id"])


# Texas' legacy grade 7 culture group was also duplicated in its
# entirety on the history heading. Check the two complete subtrees.
# See 2018 revision table, pp. 10 and 13, including prior numbering.
# https://tea.texas.gov/curriculum-and-instruction/curriculum-standards/teks-review/113b-11-16-2018.pdf
def _texas_history(rows):
    from src.lms_agents.tools.standards_match import code_key

    parts = [r for r in rows if code_key(r.get("code")).startswith(("SS.7.7", "SS.7.19"))]
    if len(parts) != 17 or not (framework := parts[0].get("framework_id")):
        return None
    ids = {r.get("standard_id") for r in parts}
    if (len(ids) != len(parts) or sum(r.get("standard_id") in ids for r in rows) != len(ids)
            or any(not _public(r, framework, "TX", "7", "Social Studies")
                   or r.get("domain") is not None for r in parts)):
        return None
    leaf_ids = {r["standard_id"] for r in parts if r.get("parent_id")}
    if any(r.get("parent_id") in leaf_ids for r in rows):
        return None
    history = "History. The student understands how individuals, events, and issues shaped the history of Texas "
    history += "during the 20th and early 21st centuries. The student is expected to:"
    culture = "Culture. The student understands the concept of diversity within unity in Texas. The student is expected to:"
    groups = {}
    for root in parts:
        if root.get("parent_id"):
            continue
        k = root["code"], root.get("description")
        if k in groups:
            return None
        children = [r for r in rows if r.get("parent_id") == root["standard_id"]]
        expected = "abcdef" if k == ("SS.7.7", history) else "abcd"
        if sorted(r.get("code") or "" for r in children) != [root["code"] + letter for letter in expected]:
            return None
        groups[k] = root, {r["code"][-1]: r.get("description") for r in children}
    if set(groups) != {("SS.7.7", history), ("SS.7.7", culture), ("SS.7.19", culture)}:
        return None
    copy = groups["SS.7.7", culture][1]
    root, items = groups["SS.7.7", history]
    if (copy != groups["SS.7.19", culture][1] or not all(copy.values()) or not all(items.values())
            or set(copy.values()) & set(items.values())):
        return None
    return str(root["standard_id"])


def _district_children(rows, grade, pair, framework):
    # Only complete, disjoint sequences can distinguish a parent from its
    # truncated neighbor. A simple prefix match would also admit .11 or .100.
    for parent, segment, count in zip(pair, ("1", "10"), _DISTRICT[grade]):
        prefix = f"{grade}.{segment}."
        expected = {prefix + str(i) for i in range(1, count + 1)}
        children = [r for r in rows if r.get("parent_id") == parent["standard_id"]
                    or (r.get("code") or "").startswith(prefix)]
        if len(children) != count or {r.get("code") for r in children} != expected:
            return False
        if len({r.get("standard_id") for r in children + list(pair)}) != count + 2:
            return False
        if any(r.get("parent_id") != parent["standard_id"] or not (r.get("description") or "").strip()
               or not _public(r, framework, "DC", grade, "Social Studies") for r in children):
            return False
    return True


def _louisiana_excerpt(grade, pair, rows):
    """Require both observed import leaves and the exact objective in the pinned edition.

    Only the literal state row is eligible. The alternate grade 8 row, for example,
    asks for examples instead of classification. Do not give either row publication
    credit or modify its display text to include material missing from the import.
    """
    winner, alias = pair
    code = winner["code"]
    name = REFERENCE.get(("LA", grade, "Math"))
    source = PUBLICATIONS.get(name)
    if (name != "la-math-2017" or not source or not source.wording
            or source.sha256 != "83926290fbde08fa100cca72a879eb725aa31cfd9606450e3762c944d7697e04"
            or (source.state, source.subject, source.edition) != ("LA", "Math", "December 2017 update")
            or {g for g, codes in source.codes.items() if code in codes} != {grade}):
        return False
    leaf_ids = {winner["standard_id"], alias["standard_id"]}
    for child in pair:
        parents = [r for r in rows if r.get("standard_id") == child.get("parent_id")]
        if (len(parents) != 1 or parents[0].get("code") != child["code"].rsplit(".", 1)[0]
                or not (parents[0].get("description") or "").strip()
                or parents[0].get("domain") != child.get("domain")
                or not _public(parents[0], child["framework_id"], "LA", grade, "Math")):
            return False
    if any(r.get("parent_id") in leaf_ids for r in rows):
        return False

    # PDF pp. 15, 31 and 41. Reconstruct only the cross-reference or
    # worked example for comparison. Never accept a general prefix match.
    text = " ".join(winner["description"].split())
    if code == "2.OA.B.2":
        text = text.replace("mental strategies.", "mental strategies.[2]")
        text += " [2] See standard 1.OA.6 for a list of mental strategies."
    elif code == "6.NS.B.4":
        text += " For example, express 36 + 8 as 4 (9 + 2)."
    elif code == "8.F.A.3":
        text += (" For example, the function A = s^(2) giving the area of a square as a function of its side length "
                 "is not linear because its graph contains the points (1,1), (2,4) and (3,9), which are not "
                 "on a straight line.")
    else:
        return False
    return wording_digest(text) == source.wording.get(grade, {}).get(code)


def _wyoming_copies(ordered, rows, framework):
    """Require two matching local trees, with one assessment ladder and a separate CCSS alias."""
    def children(parent):
        return [r for r in rows if r.get("parent_id") == parent["standard_id"]]

    def scoped(row):
        return _public(row, framework, "WY", "4", "Math") and bool((row.get("description") or "").strip())

    copies = []
    for i, heading in enumerate(ordered):
        strand = [r for r in rows if r.get("standard_id") == heading.get("parent_id")]
        if (len(strand) != 1 or not scoped(strand[0]) or strand[0].get("code") != "[0]"
                or strand[0]["description"] != heading["domain"] or strand[0]["domain"] != heading["domain"]):
            return False
        nodes = children(heading)
        expected = [heading["code"] + ".4"]
        if i == 1:
            expected.extend("4.OA.B.4." + suffix for suffix in ("Ad", "Ba", "BeB", "P"))
        if (sorted(n.get("code") or "" for n in nodes) != expected
                or any(not scoped(n) or n.get("domain") != heading["domain"] for n in nodes)):
            return False
        objective = next(n for n in nodes if n["code"] == expected[0])
        parts = children(objective)
        if i == 2:
            return not parts and copies[0] == copies[1]
        if (sorted(n.get("code") or "" for n in parts) != ["4.OA.B.4." + s for s in "ABCD"]
                or any(not scoped(n) or n.get("domain") != heading["domain"] or children(n) for n in parts)):
            return False
        copies.append({n["code"]: n["description"] for n in [objective, *parts]})
    return False


def _choice(state, band, subject, expected, group, rows):
    framework = group[0].get("framework_id")
    if not framework or len(group) != len(expected) or len({r.get("standard_id") for r in group}) != len(group):
        return None
    if not all(_public(r, framework, state, band, subject) for r in group):
        return None
    by_copy = {(" ".join((r.get("domain") or "").split()), r["code"],
                " ".join((r.get("description") or "").split())): r for r in group}
    if set(by_copy) != set(expected):
        return None
    ordered = [by_copy[copy] for copy in expected]
    winner, other = ordered[:2]
    if state in {"IA", "SC", "MI"}:
        # A bare heading is repeated on the actual objective. Check the tree,
        # including the direction of the link and the absence of sub-items.
        if (winner.get("parent_id") != other["standard_id"]
                or any(r.get("parent_id") == winner["standard_id"] for r in rows)):
            return None
    if state == "WY" and not _wyoming_copies(ordered, rows, framework):
        return None
    if state == "LA" and not _louisiana_excerpt(band, ordered, rows):
        return None
    if state == "DC" and not _district_children(rows, band, ordered, framework):
        return None
    return str(winner["standard_id"])


def import_choices(state, grade, subject, rows, conflicts):
    """Return row IDs for the existing classroom cleaner to check for eligibility."""
    from src.lms_agents.tools.standards_match import code_key

    band = _band(state, grade)
    choices = {}
    for key in conflicts:
        if (state, grade, subject, key) == _WA_ESE:
            if choice := _washington_science_leaf(rows):
                choices[key] = choice
            continue
        if geometry := _MI_GEOMETRY.get((state, grade, subject, key)):
            group = [r for r in rows if code_key(r.get("code")) == key]
            if choice := _geometry_copy(grade, key, group, rows, geometry):
                choices[key] = choice
            continue
        if _legacy_group(state, grade, subject, key):
            group = [r for r in rows if code_key(r.get("code")) == key]
            choice = _iowa_economics(rows, group) if state == "IA" else _texas_history(rows)
            if choice:
                choices[key] = choice
            continue
        expected = _COPIES.get((state, band, subject, key))
        if not expected:
            continue
        group = [r for r in rows if code_key(r.get("code")) == key]
        if group and (choice := _choice(state, band, subject, expected, group, rows)):
            choices[key] = choice
    return choices
