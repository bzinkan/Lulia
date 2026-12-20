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


# Only documented post-secondary endpoints extend through grade 12. Historical
# imports also contain reversed labels like 1-K and 1-Pre-K. Their true grade
# span cannot be inferred from the two endpoints.
_POSTSECONDARY = r"(?:VocationalTraining|HigherEducation|Undergraduate-LowerDivision)"
_NUMBER = r"(?:[1-9]|1[0-2])"
_HIGH = r"(?:9|1[0-2])"
_RANGE = rf"(?:{_NUMBER}-{_NUMBER}|{_HIGH}-{_POSTSECONDARY})"
_HS_NAMES = ("HS", "HIGH SCHOOL", "HIGH SCHOOL (9-12)")


def grade_span(label):
    """The supported K–12 span of a catalog label, or None for a label needing review."""
    text = str(label or "").strip().replace("–", "-").replace("—", "-")
    if text.upper() in _HS_NAMES:
        return 9, 12
    if text == "K":
        return 0, 0
    if re.fullmatch(_NUMBER, text):
        return int(text), int(text)
    if re.fullmatch(rf"(?:[Kk]-{_NUMBER}|{_RANGE})", text, re.I):
        start, end = text.split("-", 1)
        low = 0 if start.upper() == "K" else int(start)
        high = int(end) if end.isdigit() else 12
        if low <= high:
            return low, high
    return None


def grade_overlap_sql(col: str, grade) -> tuple[str, list]:
    """Match exact grades, numeric bands and recognized high-school bands.

    Only pass trusted column expressions. Anchor and bound each extraction
    before casting so malformed imports cannot break an entire picker query.
    """
    gi = grade_to_int(grade)
    if gi is None or not 0 <= gi <= 12:
        return (f"{col} = %s", [str(grade)])
    parts = [
        f"{col} = %s",
        f"({col} ~* '^{_RANGE}$' "
        f"AND substring({col} from '^([0-9]{{1,2}})-')::int <= %s "
        f"AND COALESCE(substring({col} from '^[0-9]+-([0-9]{{1,2}})$')::int, 12) >= %s)",
        f"substring(upper({col}) from '^K-({_NUMBER})$')::int >= %s",
    ]
    if gi >= 9:
        parts.append(f"upper({col}) IN ('HS', 'HIGH SCHOOL', 'HIGH SCHOOL (9-12)')")
    return ("(" + " OR ".join(parts) + ")", [str(grade), gi, gi, gi])


def grade_overlap_named(col: str, grade, key: str = "gl") -> tuple[str, dict]:
    """Use the same predicate in named queries as in the teacher's grade picker."""
    sql, values = grade_overlap_sql(col, grade)
    first, rest = sql.split("%s", 1)
    params = {key: values[0]}
    if len(values) > 1:
        params[key + "i"] = values[1]
    return first + f"%({key})s" + rest.replace("%s", f"%({key}i)s"), params


def secondary_sql(col: str) -> str:
    """Upper grade labels outside a grade 9 query when browsing a whole course."""
    return (f"({col} ~* '^1[0-2](-{_POSTSECONDARY})?$' "
            f"OR {col} IN ('10-10','10-11','10-12','11-11','11-12','12-12'))")
