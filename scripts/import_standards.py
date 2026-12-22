"""
Lulia — Standards Importer
Downloads standards from the Common Standards Project API and loads them
into the three-tier standards_frameworks + standards tables.

Usage:
    # Inside the api container:
    python scripts/import_standards.py --national          # Tier 3: Common Core
    python scripts/import_standards.py --state OH          # Tier 2: single state
    python scripts/import_standards.py --all-states        # Tier 2: all 50 states + DC
    python scripts/import_standards.py --national --all-states  # Everything

New state imports are inactive candidates. Use --edition to stage a replacement
without altering an earlier version. See docs/STANDARDS_REVIEW.md for review.
"""

import argparse
import logging
import os
import re
import sys
import time
from uuid import uuid4

import httpx
import psycopg2
from psycopg2.extras import Json, execute_values

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [import] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

API_BASE = "https://api.commonstandardsproject.com/api/v1"
REQUEST_DELAY = 0.5  # seconds between API calls to be polite

# US states + DC — used to filter the jurisdictions list
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}

# Reverse lookup: title -> state code
STATE_BY_TITLE = {v: k for k, v in US_STATES.items()}

# Known national framework jurisdiction IDs
NATIONAL_JURISDICTIONS = {
    "Common Core State Standards": {
        "jurisdiction_id": "67810E9EF6944F9383DCC602A3484C23",
        "authority": "CCSSO / NGA",
        "tier": "national",
        "priority": 3,
    },
}

# Subject normalization map
SUBJECT_MAP = {
    "Math": "Math",
    "Mathematics": "Math",
    "Common Core Mathematics": "Math",
    "ELA": "ELA",
    "English Language Arts": "ELA",
    "Common Core English/Language Arts": "ELA",
    "English Language Arts & Literacy": "ELA",
    "ELA & Literacy": "ELA",
    "Science": "Science",
    "Social Studies": "Social Studies",
    "History": "Social Studies",
}


def normalize_subject(raw: str) -> str:
    """Match complete source labels. Computer Science and History of Art are distinct courses."""
    label = " ".join(str(raw or "Unknown").split())
    for pattern, canonical in SUBJECT_MAP.items():
        if pattern.casefold() == label.casefold():
            return canonical
    return label


def _levels(values):
    # A single label sometimes arrives in place of an array. Iterating "10"
    # as two levels would silently assign a high-school standard to grades K–1.
    if isinstance(values, (str, int)):
        values = [values]
    return {str(v).strip() for v in values or [] if v is not None and str(v).strip()}


def normalize_grade(education_levels: list[str] | int | str | None) -> str | None:
    """Only turn contiguous, explicit K–12 labels into a grade band."""
    levels = _levels(education_levels)
    if not levels:
        return None
    grades = set()
    for value in levels:
        match = re.fullmatch(
            r"(?:grades?\s*)?(k(?:g|indergarten)?|\d{1,2})(?:\s*(?:[-–—]|to)\s*(\d{1,2}))?",
            value, re.IGNORECASE)
        if not match:
            if len(levels) == 1 and re.fullmatch(
                    r"(?:9|10|11|12)-(?:VocationalTraining|HigherEducation|Undergraduate-LowerDivision)", value):
                return value
            # Keep unsupported labels visible, without inventing a numeric range.
            return ("Levels " + ", ".join(sorted(levels)) if len(levels) > 1
                    else "Level " + value if re.match(r"^\d+[-–—]", value) else value)
        low = int(match[1]) if match[1].isdigit() else 0
        high = int(match[2]) if match[2] else low
        if not 0 <= low <= high <= 12:
            return "Levels " + ", ".join(sorted(levels))
        grades.update(range(low, high + 1))
    ordered = sorted(grades)
    labels = [str(n) if n else "K" for n in ordered]
    if len(labels) == 1:
        return labels[0]
    if ordered[-1] - ordered[0] + 1 != len(ordered):
        return ", ".join(labels)
    return f"{labels[0]}-{labels[-1]}"


def get_db_connection():
    """Connect to PostgreSQL using env vars."""
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ.get("DB_NAME", "lulia"),
        user=os.environ.get("DB_USER", "lulia"),
        password=os.environ.get("DB_PASSWORD", "devpassword"),
    )


def api_get(client: httpx.Client, path: str, params: dict | None = None) -> dict:
    """Make a GET request to the Common Standards Project API."""
    url = f"{API_BASE}{path}"
    headers = {}
    api_key = os.environ.get("COMMON_STANDARDS_API_KEY")
    if api_key:
        headers["Api-Key"] = api_key
    resp = client.get(url, params=params or {}, headers=headers, timeout=30)
    resp.raise_for_status()
    time.sleep(REQUEST_DELAY)
    return resp.json()


def fetch_jurisdictions(client: httpx.Client) -> list[dict]:
    """Fetch all jurisdictions from the API."""
    log.info("Fetching jurisdictions list...")
    data = api_get(client, "/jurisdictions")
    return data.get("data", [])


def fetch_jurisdiction_detail(client: httpx.Client, jur_id: str) -> dict:
    """Fetch a jurisdiction with its standard sets."""
    data = api_get(client, f"/jurisdictions/{jur_id}")
    return data.get("data", {})


def fetch_standard_set(client: httpx.Client, set_id: str) -> dict:
    """Fetch a full standard set with all individual standards."""
    data = api_get(client, f"/standard_sets/{set_id}")
    return data.get("data", {})


def upsert_framework(
    cur, name: str, tier: str, state_code: str | None,
    authority: str | None, subjects: list[str],
    grade_range: str | None, priority: int,
    uploaded_by=None,
) -> str:
    """Insert a framework if it doesn't exist, return its ID."""
    # Serialize concurrent attempts for the same edition. The catalog predates
    # uniqueness constraints and must not silently pick a duplicate framework.
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{tier}/{state_code}/{name}",))
    cur.execute(
        """SELECT framework_id FROM standards_frameworks
           WHERE name = %s AND tier = %s AND COALESCE(state_code, '') = COALESCE(%s, '')""",
        (name, tier, state_code),
    )
    existing = cur.fetchall()
    if len(existing) > 1:
        raise ValueError(f"Duplicate framework editions for {name}. Review the catalog before importing.")
    if existing:
        if tier == "state":
            raise ValueError(f"{name} exists. Keep it intact and stage a distinct --edition.")
        return str(existing[0][0])

    framework_id = str(uuid4())
    cur.execute(
        """INSERT INTO standards_frameworks
           (framework_id, name, tier, state_code, authority, subjects_covered,
            grade_range, is_active, priority, uploaded_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           RETURNING framework_id""",
        (framework_id, name, tier, state_code, authority, Json(subjects),
         grade_range, tier != "state", priority, uploaded_by),
    )
    result = cur.fetchone()
    if result:
        log.info(f"  Created framework: {name} ({tier}, priority={priority})")
        return str(result[0])
    return framework_id


def load_standard_set(
    cur, client: httpx.Client, set_meta: dict,
    framework_id: str, subject: str, grade: str | None,
) -> int:
    """Fetch and load a single standard set into the standards table. Returns count loaded."""
    set_id = set_meta["id"]
    log.info(f"    Fetching standard set: {set_meta.get('title', set_id)} ({subject})")

    set_data = fetch_standard_set(client, set_id)
    if set_data.get("id", set_id) != set_id:
        raise ValueError(f"Wrong source set for {set_id}")

    standards_dict = set_data.get("standards", {})
    if not standards_dict:
        raise ValueError(f"Empty standard set {set_id}")

    # First pass: build id_map only for standards that survive the description filter.
    # The Common Standards Project data sometimes has empty-description "container"
    # entries that we skip — but some of their children reference them as parents via
    # CSP's internal parentId. If we map those skipped parents to UUIDs that never get
    # inserted, the children will fail with a FK violation on standards_parent_id_fkey.
    # Only map parents that we're actually going to insert.
    id_map: dict[str, str] = {}
    standards_list = []

    for csp_id, std in standards_dict.items():
        if not (std.get("description") or "").strip():
            continue  # skip empty-description containers so they don't end up in id_map
        our_id = str(uuid4())
        id_map[csp_id] = our_id
        standards_list.append((csp_id, our_id, std))

    # Sort by depth FIRST, then position. Depth-first ordering guarantees that
    # parents (depth 0) are inserted before their children (depth 1+) within the
    # same execute_values batch — without this, Postgres enforces the parent_id
    # FK row-by-row during insert and a child appearing before its parent fails
    # with standards_parent_id_fkey. Caught after the first fix on MA/NJ/NY/RI
    # when AZ and ID hit the same error (different ordering inside those sets).
    standards_list.sort(
        key=lambda x: (x[2].get("depth", 0), x[2].get("position", 0))
    )

    # Track domain inheritance as we iterate. Because standards_list is sorted by
    # (depth, position), parents are always processed before their children — so
    # the parent's domain is already in domain_by_csp_id by the time a child looks
    # it up. This prevents the "93% NULL domain" bug that required a separate
    # backfill pass (see scripts/backfill_standards_domain.py for the historical fix).
    domain_by_csp_id: dict[str, str] = {}

    rows = []
    for csp_id, our_id, std in standards_list:
        code = (
            std.get("statementNotation")
            or std.get("altStatementNotation")
            or std.get("listId")
            or f"[{std.get('depth', 0)}]"
        )
        description = std.get("description", "").strip()
        if not description:
            continue  # defensive — already filtered above, keep in case upstream changes

        # Parent lookup: only resolve if the parent survived the filter AND is in our
        # id_map. Parents outside this set (cross-set references) and filtered-out
        # parents both fall through to None, which is safe (the FK permits NULL).
        parent_csp_id = std.get("parentId")
        parent_id = id_map.get(parent_csp_id) if parent_csp_id else None

        cluster = None
        depth = std.get("depth", 0)
        label = (std.get("statementLabel") or "").lower()

        # Determine this node's OWN domain (only depth-0 nodes or "domain"-labeled).
        own_domain = None
        if depth == 0 or "domain" in label:
            own_domain = description[:255]

        # Inherit from parent if this node doesn't have its own domain.
        # Cross-set parent references (parent in different standard_set) won't be in
        # domain_by_csp_id and fall through to None — those become orphans whose
        # subtrees stay NULL until a backfill or Haiku classifier touches them.
        domain = own_domain or (domain_by_csp_id.get(parent_csp_id) if parent_csp_id else None)

        # Remember the resolved domain so descendants in this set can inherit it.
        if domain:
            domain_by_csp_id[csp_id] = domain

        # Cluster: only set on depth-1 nodes, no inheritance (matches original behavior).
        if depth == 1 or "cluster" in label:
            cluster = description[:255]

        # Determine cognitive level from label
        cognitive_level = None
        if "standard" in label:
            cognitive_level = "Apply"

        std_grade = (normalize_grade(std.get("educationLevels") or [])
                     or normalize_grade(set_data.get("educationLevels") or []) or grade)

        rows.append((
            our_id, framework_id, parent_id, code, description,
            std_grade, subject, domain, cluster, cognitive_level,
        ))

    if not rows:
        raise ValueError(f"No usable standards in set {set_id}")

    execute_values(
        cur,
        """INSERT INTO standards
           (standard_id, framework_id, parent_id, code, description,
            grade_level, subject, domain, cluster, cognitive_level)
           VALUES %s""",
        rows,
    )
    return len(rows)


def import_jurisdiction(
    cur, client: httpx.Client, jur_id: str, jur_title: str,
    tier: str, state_code: str | None, authority: str | None, priority: int,
):
    """Import all standard sets from a jurisdiction."""
    log.info(f"Importing jurisdiction: {jur_title} (tier={tier})")

    detail = fetch_jurisdiction_detail(client, jur_id)
    standard_sets = detail.get("standardSets", [])

    if not standard_sets:
        raise ValueError(f"No standard sets found for {jur_title}")
    if len({item["id"] for item in standard_sets}) != len(standard_sets):
        raise ValueError(f"Duplicate source set in {jur_title}")

    # Group sets by subject to build the framework
    subject_sets: dict[str, list] = {}
    for ss in standard_sets:
        raw_subject = ss.get("subject", "Unknown")
        subject = normalize_subject(raw_subject)
        subject_sets.setdefault(subject, []).append(ss)

    all_subjects = list(subject_sets.keys())

    # Compute grade range from all sets
    all_grades = set()
    for ss in standard_sets:
        all_grades.update(_levels(ss.get("educationLevels")))
    grade_range = normalize_grade(list(all_grades))

    framework_id = upsert_framework(
        cur, jur_title, tier, state_code, authority,
        all_subjects, grade_range, priority,
    )

    # Check if this framework already has standards loaded
    cur.execute(
        "SELECT COUNT(*) FROM standards WHERE framework_id = %s",
        (framework_id,),
    )
    existing_count = cur.fetchone()[0]
    if existing_count > 0:
        log.info(f"  Framework already has {existing_count} standards, skipping")
        return

    total = 0
    for subject, sets in subject_sets.items():
        for ss in sets:
            grade = normalize_grade(ss.get("educationLevels", []))
            count = load_standard_set(cur, client, ss, framework_id, subject, grade)
            total += count

    cur.execute("SELECT COUNT(*) FROM standards WHERE framework_id = %s", (framework_id,))
    if cur.fetchone()[0] != total or not total:
        raise ValueError(f"Incomplete import for {jur_title}")
    log.info("Loaded %d standards for %s, framework %s (%s)", total, jur_title, framework_id,
             "inactive pending review" if tier == "state" else "national")


def import_national(cur, client: httpx.Client):
    """Import Tier 3 national standards (Common Core Math + ELA)."""
    log.info("=== Importing National Standards (Tier 3) ===")

    for name, info in NATIONAL_JURISDICTIONS.items():
        import_jurisdiction(
            cur, client,
            jur_id=info["jurisdiction_id"],
            jur_title=name,
            tier="national",
            state_code=None,
            authority=info["authority"],
            priority=3,
        )


def import_state(cur, client: httpx.Client, state_code: str, edition="candidate"):
    """Import a single state's standards as Tier 2."""
    state_name = US_STATES.get(state_code.upper())
    if not state_name:
        raise ValueError(f"Unknown state code: {state_code}")

    log.info(f"=== Importing State Standards: {state_name} ({state_code}) (Tier 2) ===")

    # Find the jurisdiction ID for this state
    jurisdictions = fetch_jurisdictions(client)
    matches = [j for j in jurisdictions if j.get("title") == state_name and j.get("type") == "state"]
    if len(matches) != 1:
        raise ValueError(f"Expected one exact jurisdiction for {state_name}, found {len(matches)}")
    jur = matches[0]

    import_jurisdiction(
        cur, client,
        jur_id=jur["id"],
        jur_title=f"{state_name} Learning Standards ({edition})",
        tier="state",
        state_code=state_code.upper(),
        authority=f"{state_name} Department of Education",
        priority=2,
    )


def import_all_states(cur, client: httpx.Client, edition="candidate"):
    """Import all 50 states + DC as Tier 2."""
    log.info("=== Importing All State Standards (Tier 2) ===")

    jurisdictions = fetch_jurisdictions(client)
    state_jurisdictions = {}
    for j in jurisdictions:
        title = j.get("title", "")
        if j.get("type") == "state" and title in STATE_BY_TITLE:
            if STATE_BY_TITLE[title] in state_jurisdictions:
                raise ValueError(f"Duplicate jurisdiction for {title}")
            state_jurisdictions[STATE_BY_TITLE[title]] = j

    log.info(f"Found {len(state_jurisdictions)} US state jurisdictions")

    for state_code in sorted(US_STATES.keys()):
        jur = state_jurisdictions.get(state_code)
        if not jur:
            raise ValueError(f"Missing jurisdiction {state_code}")

        import_jurisdiction(
            cur, client,
            jur_id=jur["id"],
            jur_title=f"{US_STATES[state_code]} Learning Standards ({edition})",
            tier="state",
            state_code=state_code,
            authority=f"{US_STATES[state_code]} Department of Education",
            priority=2,
        )


def main():
    parser = argparse.ArgumentParser(description="Import standards from Common Standards Project")
    parser.add_argument("--national", action="store_true", help="Import national standards (Tier 3)")
    parser.add_argument("--state", type=str, help="Import a single state (e.g. OH)")
    parser.add_argument(
        "--states",
        type=str,
        help="Import a comma-separated list of states (e.g. CA,OR,WA). Commits after each state.",
    )
    parser.add_argument("--all-states", action="store_true", help="Import all 50 states + DC")
    parser.add_argument("--edition", default="candidate", help="distinct state edition or import batch label")
    args = parser.parse_args()
    if not args.edition.strip():
        parser.error("Use a nonempty edition name.")

    if not args.national and not args.state and not args.states and not args.all_states:
        parser.print_help()
        sys.exit(1)

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    client = httpx.Client()

    try:
        if args.national:
            import_national(cur, client)
            conn.commit()

        if args.state:
            import_state(cur, client, args.state, args.edition)
            conn.commit()

        if args.states:
            state_codes = [s.strip().upper() for s in args.states.split(",") if s.strip()]
            invalid = [s for s in state_codes if s not in US_STATES]
            if invalid:
                log.error(f"Unknown state code(s): {invalid}. Valid codes: {sorted(US_STATES.keys())}")
                sys.exit(1)
            log.info(f"=== Importing {len(state_codes)} states: {','.join(state_codes)} ===")
            for code in state_codes:
                try:
                    import_state(cur, client, code, args.edition)
                    conn.commit()
                    log.info(f"  ✓ {code} committed")
                except Exception as e:
                    conn.rollback()
                    log.error(f"  ✗ {code} failed: {e}")
                    raise

        if args.all_states:
            import_all_states(cur, client, args.edition)
            conn.commit()

        # Print summary
        cur.execute(
            """SELECT tier, COUNT(DISTINCT f.framework_id), COUNT(s.standard_id)
               FROM standards_frameworks f
               LEFT JOIN standards s ON f.framework_id = s.framework_id
               GROUP BY tier ORDER BY MIN(f.priority)"""
        )
        log.info("=== Import Summary ===")
        for tier, fw_count, std_count in cur.fetchall():
            log.info(f"  {tier}: {fw_count} frameworks, {std_count} standards")

    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
        client.close()


if __name__ == "__main__":
    main()
