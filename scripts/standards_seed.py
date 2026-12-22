"""Only public standards, preserving the original database identities in both directions.

This profile is separate from the bootstrap seed. Never bootstrap an empty site,
enable a candidate, or replace an active edition when loading this profile.
"""
from __future__ import annotations

import gzip
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from uuid import UUID

VERSION = 2
PROFILE = "public-standards"
FIELDS = {
    "standards_frameworks": (
        "framework_id", "name", "tier", "state_code", "authority", "subjects_covered",
        "grade_range", "is_active", "priority", "uploaded_by", "created_at",
    ),
    "standards": (
        "standard_id", "framework_id", "parent_id", "code", "description", "grade_level",
        "subject", "domain", "cluster", "cognitive_level", "embedding", "description_embedding",
    ),
}


class SeedError(RuntimeError):
    """The bundle or the target database is not what it should be."""


def jurisdictions():
    from src.lms_agents.tools.standards_match import STATE_NAMES

    return sorted(STATE_NAMES)


def _candidate_ids(values):
    try:
        ids = sorted({str(UUID(value)) for value in values})
    except (AttributeError, ValueError, TypeError) as exc:
        raise SeedError("Invalid candidate framework UUID.") from exc
    if ids != values:
        raise SeedError("Expected unique, sorted candidate IDs.")
    return ids


def validate_catalog(manifest):
    if manifest.get("profile") != PROFILE or manifest.get("version") != VERSION:
        raise SeedError("Unknown standards bundle.")
    states = manifest.get("states")
    if not states or states != sorted(set(states) & set(jurisdictions())):
        raise SeedError("Unknown or duplicate jurisdictions.")
    _candidate_ids(manifest.get("candidates"))
    entries = manifest.get("tables", [])
    if [e["table"] for e in entries] != list(FIELDS):
        raise SeedError("The standards bundle must contain only the two public catalog tables.")
    for entry in entries:
        table = entry["table"]
        if (entry.get("columns") != list(FIELDS[table]) or entry.get("file") != table + ".bin.gz"
                or type(entry.get("rows")) is not int or entry["rows"] < 1):
            raise SeedError(f"Invalid file, columns or row count for {table}.")


def _format(cur):
    cur.execute("""SELECT current_setting('server_version_num')::integer / 10000,
                          current_setting('server_encoding'), extversion
                     FROM pg_extension WHERE extname='vector'""")
    row = cur.fetchone()
    if not row:
        raise SeedError("Apply migrations and enable pgvector before preparing a standards load.")
    return list(row)


def _check_set(cur, frameworks, states, candidates):
    cur.execute(f"""SELECT state_code, framework_id::text, tier, is_active, uploaded_by IS NULL, name
                      FROM {frameworks}""")
    active, inactive = set(), []
    for state, framework_id, tier, enabled, public, name in cur.fetchall():
        if not public or enabled is None:
            raise SeedError("Public frameworks only.")
        if enabled and tier == "national" and not state:
            continue
        if tier != "state" or state not in states:
            raise SeedError("Unexpected framework in the standards bundle.")
        if enabled:
            if name.startswith(f"{state} published standards ("):
                raise SeedError("Transport agency batches as inactive candidates. Activation requires review.")
            if state in active:
                raise SeedError("More than one active public framework for a state.")
            active.add(state)
        else:
            inactive.append(framework_id)
    if sorted(active) != states or sorted(inactive) != candidates:
        raise SeedError("Every requested state needs an active public copy and all candidates must be inactive.")


def require_pre_switch(cur, states):
    # Version 2 carries exact public rows but no per-grade routing or teacher
    # history. Never flatten a switched state into a new seed or restore the
    # baseline on top of its successor.
    cur.execute("""SELECT state_code FROM standards_frameworks
                    WHERE tier='state' AND uploaded_by IS NULL AND state_code=ANY(%s)
                      AND superseded_by IS NOT NULL ORDER BY state_code LIMIT 1""", (states,))
    if row := cur.fetchone():
        raise SeedError(f"{row[0]} already switched editions. Use the pre-switch staging copy for seeding.")


def export_catalog(conn, directory: Path, states, candidates, sha256_of):
    """Use PostgreSQL binary COPY so real embeddings survive a round trip without text conversion."""
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "manifest.json").exists():
        raise SeedError("Use a new directory to keep the earlier review bundle intact.")
    candidates = _candidate_ids(sorted(candidates))
    manifest = {"version": VERSION, "profile": PROFILE, "created": date.today().isoformat(),
                "states": states, "candidates": candidates, "tables": []}
    try:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            manifest["format"] = _format(cur)
            require_pre_switch(cur, states)
            predicate = cur.mogrify("""uploaded_by IS NULL AND (
                (tier = 'national' AND is_active)
                OR (tier = 'state' AND state_code = ANY(%s)
                    AND (is_active OR framework_id = ANY(%s::uuid[]))))""", (states, candidates)).decode()
            source = f"(SELECT * FROM standards_frameworks WHERE {predicate}) AS f"
            _check_set(cur, source, states, candidates)
            cur.execute(f"""SELECT f.framework_id FROM {source}
                              WHERE NOT EXISTS (SELECT 1 FROM standards s WHERE s.framework_id=f.framework_id)
                              LIMIT 1""")
            if cur.fetchone():
                raise SeedError("A selected framework has no rows.")
            for table, columns in FIELDS.items():
                where = predicate if table == "standards_frameworks" else (
                    f"framework_id IN (SELECT framework_id FROM {source})")
                path = directory / f"{table}.bin.gz"
                sql = f"COPY (SELECT {', '.join(columns)} FROM {table} WHERE {where}) TO STDOUT (FORMAT binary)"
                with gzip.open(path, "xb", compresslevel=1) as f:
                    cur.copy_expert(sql, f)
                rows = cur.rowcount
                if rows < 1:
                    raise SeedError(f"No exported rows in {table}.")
                manifest["tables"].append({"table": table, "file": path.name, "columns": list(columns),
                                           "rows": rows, "bytes": path.stat().st_size, "sha256": sha256_of(path)})
    finally:
        conn.rollback()
    validate_catalog(manifest)
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def ohio_crosswalk(incoming, live):
    """Map the imported Ohio tree onto the existing tree, never rewriting teacher data.

    Match exact fields and parents, reserving identical UUIDs before assigning
    interchangeable duplicates. An edited, missing or moved node needs review.
    """
    def levels(rows):
        seen, children = set(), defaultdict(list)
        for row_id, parent_id, *values in rows:
            if not row_id or row_id in seen:
                raise SeedError("Ohio row IDs are missing or repeated.")
            seen.add(row_id)
            children[parent_id].append((row_id, tuple(values)))
        return seen, children

    source_ids, source_children = levels(incoming)
    target_ids, target_children = levels(live)
    if not source_ids or len(source_ids) != len(target_ids):
        raise SeedError("Ohio has different row counts. Keep the active edition for review.")
    common = source_ids & target_ids
    # Ohio repeats container names such as "[0]". Sort by UUID only after
    # proving two subtrees interchangeable, including any shared row IDs.
    # Intern exact tuples across both trees so depth does not grow the keys.
    shapes = {}

    def classify(children, ids):
        order = list(children[None])
        for row_id, _ in order:
            order.extend(children.get(row_id, ()))
        if len(order) != len(ids):
            raise SeedError("Ohio contains disconnected records or parent cycles.")
        labels = {}
        for row_id, values in reversed(order):
            descendants = tuple(sorted(labels[child] for child, _ in children.get(row_id, ())))
            key = (values, row_id if row_id in common else None, descendants)
            labels[row_id] = shapes.setdefault(key, len(shapes))
        return labels

    source_labels = classify(source_children, source_ids)
    target_labels = classify(target_children, target_ids)
    pending = [(None, None)]
    pairs = {}
    while pending:
        left, right = pending.pop()
        choices = defaultdict(list)
        for row_id, _ in sorted(target_children[right], reverse=True):
            choices[target_labels[row_id]].append(row_id)
        for row_id, _ in sorted(source_children[left]):
            options = choices[source_labels[row_id]]
            if not options:
                raise SeedError("Ohio code, grade, subject, wording or parent changed. Review before migration.")
            pairs[row_id] = options.pop()
            pending.append((row_id, pairs[row_id]))
    if set(pairs) != source_ids or set(pairs.values()) != target_ids:
        raise SeedError("Ohio contains disconnected records or parent cycles.")
    return pairs


def _preserve_ohio(cur):
    clause = "tier='state' AND is_active AND state_code='OH' AND uploaded_by IS NULL"
    cur.execute(f"SELECT framework_id FROM _incoming_frameworks WHERE {clause}")
    incoming = cur.fetchall()
    if not incoming:
        return 0
    cur.execute(f"SELECT framework_id FROM standards_frameworks WHERE {clause}")
    live = cur.fetchall()
    if not live:
        return 0
    if len(live) != 1 or len(incoming) != 1:
        raise SeedError("Expected a single public active Ohio edition on each side.")

    def nodes(table, framework):
        cur.execute(f"""SELECT standard_id, parent_id, code, description, grade_level, subject,
                               domain, cluster, cognitive_level
                          FROM {table} WHERE framework_id=%s""", framework)
        return cur.fetchall()

    # Never ignore collisions outside Ohio, even when local IDs differ.
    cur.execute("""SELECT 1 FROM _incoming_rows i JOIN standards s USING (standard_id)
                   WHERE i.framework_id=%s AND s.framework_id IS DISTINCT FROM %s LIMIT 1""",
                (incoming[0][0], live[0][0]))
    if cur.fetchone():
        raise SeedError("Ohio row ID belongs to a different framework.")
    cur.execute("""SELECT 1 FROM standards_frameworks WHERE framework_id=%s AND framework_id<>%s""",
                (incoming[0][0], live[0][0]))
    if cur.fetchone():
        raise SeedError("Ohio framework ID already belongs to another edition.")
    pairs = ohio_crosswalk(nodes("_incoming_rows", incoming[0]), nodes("standards", live[0]))
    # Only discard matching copies from our temporary staging tables. All original
    # IDs, tree edges, assignments, video references and taught marks stay in place.
    cur.execute("DELETE FROM _incoming_rows WHERE framework_id=%s", incoming[0])
    cur.execute("DELETE FROM _incoming_frameworks WHERE framework_id=%s", incoming[0])
    return len(pairs)


def _install(cur, manifest):
    cur.execute("SET LOCAL lock_timeout = '5s'")
    cur.execute("LOCK TABLE standards_frameworks, standards IN SHARE ROW EXCLUSIVE MODE")
    require_pre_switch(cur, manifest["states"])
    _check_set(cur, "_incoming_frameworks", manifest["states"], manifest["candidates"])
    cur.execute("""SELECT 1 FROM _incoming_frameworks f
                    WHERE NOT EXISTS (SELECT 1 FROM _incoming_rows s WHERE f.framework_id=s.framework_id)
                    LIMIT 1""")
    if cur.fetchone():
        raise SeedError("A bundled framework is empty.")
    cur.execute("""SELECT 1 FROM _incoming_rows s
                    LEFT JOIN _incoming_frameworks f USING (framework_id)
                    LEFT JOIN _incoming_rows parent ON parent.standard_id=s.parent_id
                   WHERE f.framework_id IS NULL OR (s.parent_id IS NOT NULL
                         AND parent.framework_id IS DISTINCT FROM s.framework_id) LIMIT 1""")
    if cur.fetchone():
        raise SeedError("A row or its parent belongs outside the bundled framework.")
    added = {"ohio_preserved": _preserve_ohio(cur)}
    # Existing framework IDs must never acquire a mixture of old and staged rows.
    cur.execute("""SELECT 1 FROM standards s JOIN _incoming_frameworks i USING (framework_id)
                   LEFT JOIN _incoming_rows r USING (standard_id)
                   WHERE r.standard_id IS NULL LIMIT 1""")
    if cur.fetchone():
        raise SeedError("Existing framework contains additional rows. Review a migration.")
    for table, temp in (("standards_frameworks", "_incoming_frameworks"), ("standards", "_incoming_rows")):
        fields = FIELDS[table]
        pk = fields[0]
        cur.execute(f"""SELECT 1 FROM {temp} a JOIN {table} b USING ({pk})
                         WHERE ROW({', '.join('a.'+c for c in fields)}) IS DISTINCT FROM
                               ROW({', '.join('b.'+c for c in fields)}) LIMIT 1""")
        if cur.fetchone():
            raise SeedError(f"{table}: existing ID has different data. No rows changed.")
    cur.execute("""SELECT 1 FROM _incoming_frameworks i JOIN standards_frameworks f
                       ON f.tier=i.tier AND f.state_code IS NOT DISTINCT FROM i.state_code
                      AND f.uploaded_by IS NULL AND f.is_active AND i.is_active
                    WHERE NOT EXISTS (SELECT 1 FROM _incoming_frameworks x
                                       WHERE x.framework_id=f.framework_id) LIMIT 1""")
    if cur.fetchone():
        raise SeedError("An active edition already exists outside this bundle. Review a migration.")
    for table, temp in (("standards_frameworks", "_incoming_frameworks"), ("standards", "_incoming_rows")):
        names = ", ".join(FIELDS[table])
        cur.execute(f"""INSERT INTO {table} ({names}) SELECT {names} FROM {temp}
                         ON CONFLICT ({FIELDS[table][0]}) DO NOTHING""")
        added[table] = cur.rowcount
    return added


def _compatible(target, source):
    # Patch releases in the same pgvector series use the same vector binary type.
    # COPY also enforces the vector dimension declared by the target schema.
    return (isinstance(source, list) and len(source) == 3 and target[:2] == source[:2]
            and isinstance(source[2], str)
            and target[2].split(".")[:2] == source[2].split(".")[:2])


def load_catalog(conn, directory, manifest):
    """One atomic operation on an already migrated database. Preserve production IDs."""
    validate_catalog(manifest)
    try:
        with conn.cursor() as cur:
            if not _compatible(_format(cur), manifest.get("format")):
                raise SeedError("PostgreSQL major, encoding and pgvector release series must match staging.")
            for entry, temp in zip(manifest["tables"], ("_incoming_frameworks", "_incoming_rows")):
                table = entry["table"]
                # Only the public fields in FIELDS, no teacher tables or bootstrap jobs.
                fields = ", ".join(FIELDS[table])
                cur.execute(f"CREATE TEMP TABLE {temp} ON COMMIT DROP AS SELECT {fields} FROM {table} WITH NO DATA")
                with gzip.open(directory / entry["file"], "rb") as f:
                    cur.copy_expert(f"COPY {temp} FROM STDIN (FORMAT binary)", f)
                if cur.rowcount != entry["rows"]:
                    raise SeedError(f"{table}: unexpected row count.")
                cur.execute(f"ALTER TABLE {temp} ADD PRIMARY KEY ({FIELDS[table][0]})")
                cur.execute(f"ANALYZE {temp}")
            result = _install(cur, manifest)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
