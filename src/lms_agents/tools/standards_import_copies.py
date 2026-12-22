"""Recognize a small set of duplicate public import rows without certifying their edition.

The first entry in each group is the preferred *existing* row. Require the entire
group, including full text, domain and spelling. Never construct a new code.
"""
from src.lms_agents.tools.standards_sources import source_disagreement


_COPIES = {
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


def _band(state, grade):
    return "9-12" if state == "MO" and grade in _DISTRICT else grade


def import_context(state, grade, subject, key):
    return (state, _band(state, grade), subject, key) in _COPIES


def _public(row, framework, state, grade, subject):
    return (row.get("framework_id") == framework and row.get("tier") == "state"
            and row.get("state_code") == state and row.get("grade_level") == grade
            and row.get("subject") == subject and row.get("uploaded_by") is None
            and not row.get("course_id") and row.get("standard_id") and not source_disagreement(row))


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
    if state == "DC" and not _district_children(rows, band, ordered, framework):
        return None
    return str(winner["standard_id"])


def import_choices(state, grade, subject, rows, conflicts):
    """Return row IDs for the existing classroom cleaner to check for eligibility."""
    from src.lms_agents.tools.standards_match import code_key

    band = _band(state, grade)
    choices = {}
    for key in conflicts:
        expected = _COPIES.get((state, band, subject, key))
        if not expected:
            continue
        group = [r for r in rows if code_key(r.get("code")) == key]
        if group and (choice := _choice(state, band, subject, expected, group, rows)):
            choices[key] = choice
    return choices
