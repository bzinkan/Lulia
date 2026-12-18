"""
Band-aware grade-level matching for the standards table.

Standards encode grade as messy labels: exact single grades ('11'), numeric
ranges ('9-12', '11-12', '9-10'), and word-capped ranges where the high end is a
post-secondary token ('9-VocationalTraining', '10-HigherEducation',
'11-Undergraduate-LowerDivision'). High-school standards are OVERWHELMINGLY
band-labeled — `grade_level = '9-12'` alone is ~315k rows, vs ~19k tagged a bare
'11' — so a naive `grade_level = '11'` match misses almost the entire high-school
catalog. That made HS standards invisible in the picker and caused HS generation
to fall through to the wrong standards.

`grade_overlap_sql` builds a SQL condition that matches a requested grade against
the exact label PLUS any range whose span includes it. K-led bands include the numbered grades they name.
Named high-school bands include grades 9–12.
"""
import re


def grade_to_int(grade) -> int | None:
    """K -> 0, Pre-K -> -1, '11'/'9-12' -> 11/9 (leading number), else None."""
    t = str(grade).strip().upper()
    if not t:
        return None
    if t == "K":
        return 0
    if t.startswith("PRE"):
        return -1
    m = re.match(r"(\d{1,2})", t)
    return int(m.group(1)) if m else None


def grade_label(value) -> str | None:
    """A grade as the standards table writes it: "5" from "Grade 5", "5th" or 5, "6-8" from "Grades 6 to 8", "K" from
    "Kindergarten". Anything else stays as it was written."""
    text = " ".join(str(value).split()) if value is not None else ""
    if not text:
        return None
    if re.fullmatch(r"k|kindergarten|grade k", text, re.I):
        return "K"
    span = re.fullmatch(r"(?:grades?\s*)?(K|\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})", text, re.I)
    if span:
        return f"{span.group(1).upper()}-{span.group(2)}"
    one = re.fullmatch(r"(?:grade\s*)?(\d{1,2})(?:st|nd|rd|th)?(?:\s*grade)?", text, re.I)
    return str(int(one.group(1))) if one else text


def grade_overlap_sql(col: str, grade) -> tuple[str, list]:
    """Return (sql_condition, params) matching ``col`` (a grade_level column) to a
    requested grade, band-aware.

    Matches: the exact label; numeric ranges ``A-B`` where ``A <= grade <= B``;
    and word-capped ranges ``A-Word`` (e.g. '9-VocationalTraining'), treated as
    ``A..12``. ``col`` is inlined as a trusted identifier — never pass user input.
    """
    gi = grade_to_int(grade)
    if gi is None:
        # Non-numeric / unknown request grade — fall back to exact match.
        return (f"{col} = %s", [str(grade)])
    parts = [f"{col} = %s"]
    params: list = [str(grade)]
    # Numeric range overlap: low <= grade <= (numeric high, or 12 for word-high).
    parts.append(
        f"(position('-' in {col}) > 0 "
        f"AND substring({col} from '^[0-9]+') IS NOT NULL "
        f"AND substring({col} from '^([0-9]+)')::int <= %s "
        f"AND COALESCE(substring({col} from '^[0-9]+-([0-9]+)')::int, 12) >= %s)"
    )
    params += [gi, gi]
    if 0 <= gi <= 12:
        parts.append(f"substring(upper({col}) from '^K-([0-9]+)$')::int >= %s")
        params.append(gi)
    if 9 <= gi <= 12:
        parts.append(f"upper({col}) IN ('HS', 'HIGH SCHOOL', 'HIGH SCHOOL (9-12)')")
    return ("(" + " OR ".join(parts) + ")", params)


def grade_overlap_named(col: str, grade, key: str = "gl") -> tuple[str, dict]:
    """Named-parameter variant of :func:`grade_overlap_sql`, for queries that use
    psycopg2 named params (``%(name)s``). Returns (sql_condition, params_dict)
    using keys ``<key>`` (text) and ``<key>i`` (int)."""
    gi = grade_to_int(grade)
    if gi is None:
        return (f"{col} = %({key})s", {key: str(grade)})
    sql = (
        f"({col} = %({key})s OR (position('-' in {col}) > 0 "
        f"AND substring({col} from '^[0-9]+') IS NOT NULL "
        f"AND substring({col} from '^([0-9]+)')::int <= %({key}i)s "
        f"AND COALESCE(substring({col} from '^[0-9]+-([0-9]+)')::int, 12) >= %({key}i)s)"
    )
    params = {key: str(grade), f"{key}i": gi}
    if 0 <= gi <= 12:
        sql += f" OR substring(upper({col}) from '^K-([0-9]+)$')::int >= %({key}i)s"
    if 9 <= gi <= 12:
        sql += f" OR upper({col}) IN ('HS', 'HIGH SCHOOL', 'HIGH SCHOOL (9-12)')"
    sql += ")"
    return (sql, params)
