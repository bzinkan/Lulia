"""A reviewed visual version in an unused, complete Week Plan package.

Use the pack's standard writer and undo snapshots. The source worksheet, selected
support versions, common figures, daily orders and all sibling materials stay intact.
"""
from __future__ import annotations

from math import ceil
from uuid import uuid4

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import lesson_downloads, worksheet_layout as layout
from src.lms_agents.tools.worksheet_layout import LayoutError


_BLOCKED = "Open the current worksheet in a completed, approved pack."
_USED = "This pack has already been used or shared. Its saved materials are unchanged."
_LINKED = "Open the class worksheet with its complete set of matching support copies to edit this visual."
_STALE = "A worksheet or support copy changed after review. Open the current pack before editing again."

# Match Week Plan's private menu. Never send these names to the student renderer.
_LABELS = {
    "iep_reading_reduced": "Reduced reading and fewer questions",
    "504_extended_time": "Fewer questions, larger type and checklist",
    "ell_beginner": "Beginning English with sentence starters",
    "ell_intermediate": "Intermediate English with a glossary",
    "gifted_enriched": "Enrichment and extension questions",
}


def preview(edition, number):
    profile = edition.row["work_order"]["week_version_profile"]
    skipped = edition.number is None
    return {"profile": profile, "label": _LABELS[profile], "status": "skipped" if skipped else "changed",
            "number": edition.number, "original_student_html": edition.original,
            "student_html": edition.views["student_html"],
            "reason": (f"This shorter copy omits question {number}. Its content stays the same." if skipped
                       else f"Question {number} changes on this copy.")}


def _unused(cur, plan_id, teacher, room, *, lock):
    from src.lms_agents.tools import week_replace

    # Follow the same lock order as pack edits and Undo. Grade, print and sharing records
    # must be checked AFTER locking, even if a page was left open during the preview.
    if lock:
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS locked", (f"pack:{plan_id}",))
        if not cur.fetchone()["locked"]:
            raise LayoutError("Another pack change is in progress. Try again when it finishes.")
    cur.execute("""SELECT p.plan_id FROM lesson_plans p JOIN classes c
                     ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id AND c.archived_at IS NULL
                   WHERE p.plan_id=%s AND p.class_id=%s AND p.teacher_id=%s
                     AND p.status='complete' AND p.approved_at IS NOT NULL""" +
                (" FOR NO KEY UPDATE OF p" if lock else ""), (plan_id, room, teacher))
    if not cur.fetchone():
        raise LayoutError(_BLOCKED)
    if lock:
        cur.execute("""SELECT assignment_id FROM assignments
                       WHERE plan_id=%s AND class_id=%s AND teacher_id=%s ORDER BY assignment_id FOR UPDATE""",
                    (plan_id, room, teacher))
        cur.fetchall()
    cur.execute("""SELECT 1 FROM assignments a
                   WHERE a.plan_id=%s AND a.teacher_id=%s AND a.status<>%s AND
                     (a.class_id IS DISTINCT FROM %s OR COALESCE(a.visibility, 'private') <> 'private'
                      OR a.approval_status IS DISTINCT FROM 'unreviewed' OR a.approved_at IS NOT NULL OR a.use_count > 0
                      OR EXISTS (SELECT 1 FROM assignment_reuses r WHERE r.assignment_id=a.assignment_id))
                   LIMIT 1""", (plan_id, teacher, week_replace.RETIRED, room))
    if cur.fetchone():
        raise LayoutError(_USED)
    sheets = week_replace._sheets(cur, teacher, room, [plan_id])
    if any(s["busy"] or week_replace.why_kept(s) for s in sheets):
        raise LayoutError(_USED)


def _checked_kit(cur, plan_id, teacher, room):
    try:
        return lesson_downloads._load(cur, plan_id, teacher, room)
    except (lesson_downloads.NotFound, ValueError, TypeError, KeyError, AttributeError, IndexError):
        raise LayoutError("The pack is not ready for download. Review its materials before changing this visual.") from None


def _links(cur, row, copies):
    """Only the explicitly selected, direct support children may move to a new parent."""
    from src.lms_agents.tools import week_replace

    ids = {str(copy["assignment_id"]) for copy in copies}
    cur.execute("""SELECT assignment_id::text AS id FROM assignments
                   WHERE source_assignment_id=ANY(%s::uuid[]) AND teacher_id=%s AND status<>%s""",
                ([str(row["assignment_id"]), *ids], str(row["teacher_id"]), week_replace.RETIRED))
    if {link["id"] for link in cur.fetchall()} != ids:
        raise LayoutError(_LINKED)


def _validate_support(parent, copy, profile):
    """Keep the accommodation engine's retained item numbers. Never infer them from position."""
    from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES

    order = copy["work_order"]
    if (not isinstance(order, dict) or order.get("week_version_profile") != profile
            or profile not in _LABELS or profile not in DEFAULT_PROFILES
            or order.get("week_versions") or order.get("accommodation_versions")
            or str(order.get("source_assignment_id")) != str(parent["assignment_id"])
            or not (str(copy["work_order_id"]) + "-").startswith(f"ACCOM-{profile}-")
            or any(str(copy[k]) != str(parent[k]) for k in ("teacher_id", "class_id", "plan_id"))
            or order.get("lesson_collection") != parent["work_order"].get("lesson_collection")
            or (copy.get("file_paths") or {}).get("original_file")
            or (copy.get("design_theme") or "retro_earth") != (parent.get("design_theme") or "retro_earth")):
        raise LayoutError(_LINKED)
    original = {q["question_number"] for q in layout._questions(parent, approved_pack=True)}
    retained = {q["question_number"] for q in layout._questions(copy, approved_pack=True)}
    if any(row.get("questions") and row["questions"] != row["content_json"]["questions"]
           for row in (parent, copy)):
        raise LayoutError(_LINKED)
    mods = DEFAULT_PROFILES[profile]["modifications"]
    expected = max(1, ceil(len(original) * (100 - mods.get("reduce_questions_pct", 0)) / 100))
    extension = retained - original
    if (len(retained & original) != expected or len(extension) != mods.get("add_extension_questions", 0)
            or any(n <= max(original) for n in extension)):
        raise LayoutError(_LINKED)


def check(conn, row, *, saving=False, listing=False):
    """Require current membership in BOTH progress lists, not merely a plan_id on an old row."""
    order = row.get("work_order") or {}
    profiles = order.get("accommodation_versions") or []
    if (not row.get("plan_id") or not row.get("class_id") or not isinstance(profiles, list)
            or not all(isinstance(p, str) for p in profiles) or bool(profiles) != bool(order.get("week_versions"))
            or "week_version_profile" in order
            or order.get("compact_review") or order.get("delivery") == "student_slides"
            or str(row.get("work_order_id") or "").startswith("ACCOM-")):
        raise LayoutError(_LINKED)
    plan_id, teacher, room, aid = (str(row[field]) for field in ("plan_id", "teacher_id", "class_id", "assignment_id"))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        _unused(cur, plan_id, teacher, room, lock=saving)
        if listing and not profiles:
            # A sheet without linked copies needs no additional rendered material for its menu.
            _links(cur, row, [])
            cur.execute("""SELECT plan_data->'generation_progress' AS progress FROM lesson_plans
                           WHERE plan_id=%s AND teacher_id=%s AND class_id=%s""", (plan_id, teacher, room))
            plan = cur.fetchone()
            progress = plan["progress"] if plan and isinstance(plan.get("progress"), dict) else {}
            for name in ("materials", "assignments"):
                if not any(isinstance(m, dict) and m.get("assignment_id") == aid and m.get("template") == "worksheet"
                           for m in progress.get(name) or []):
                    raise LayoutError(_BLOCKED)
            return None, []
        kit = _checked_kit(cur, plan_id, teacher, room)
        if not any(m.row["id"] == aid and m.template == "worksheet" and not m.profile for m in kit.materials):
            raise LayoutError(_BLOCKED)
        from src.lms_agents.tools.create_orchestrator import _load_assignment_row, CreateError
        if saving:
            # The owner-scoped source was read before taking the pack lock. Do not use it if it changed.
            try:
                if row != _load_assignment_row(cur, teacher, aid):
                    raise LayoutError(_STALE)
            except CreateError:
                raise LayoutError(_STALE) from None
        selected = [m for m in kit.materials if m.profile and m.row["parent"] == aid]
        if sorted(profiles) != sorted(m.profile for m in selected):
            raise LayoutError(_LINKED)
        copies = []
        for item in selected:
            # The download kit substitutes corrected answers. Load the raw rubric and
            # corrections separately so a visual revision never bakes a correction into either.
            try:
                copy = _load_assignment_row(cur, teacher, item.row["id"])
            except CreateError:
                raise LayoutError(_LINKED) from None
            _validate_support(row, copy, item.profile)
            copies.append(copy)
        _links(cur, row, copies)
        return kit.revision, copies


def _family_stamps(cur, plan, ids):
    """The exact earlier and new rows required to safely undo this visual edit."""
    from src.lms_agents.tools import week_replace

    cur.execute("""SELECT assignment_id::text AS id, xmin::text AS stamp
                   FROM assignments WHERE teacher_id=%s AND plan_id=%s AND class_id=%s
                   AND assignment_id=ANY(%s::uuid[]) AND status='complete'""",
                (plan["teacher_id"], plan["plan_id"], plan["class_id"], ids))
    stamps = {r["id"]: r["stamp"] for r in cur.fetchall()}
    if set(ids) != stamps.keys() or len(ids) != len(stamps):
        raise LayoutError(_STALE)
    cur.execute("""SELECT 1 FROM assignments WHERE teacher_id=%s AND source_assignment_id=ANY(%s::uuid[])
                   AND status<>%s AND NOT (assignment_id=ANY(%s::uuid[])) LIMIT 1""",
                (plan["teacher_id"], ids, week_replace.RETIRED, ids))
    if cur.fetchone():
        raise LayoutError(_LINKED)
    return stamps


def guard_undo(cur, plan, record):
    """Hold the reviewed family still through undo and recheck usage on BOTH generations."""
    _unused(cur, plan["plan_id"], plan["teacher_id"], plan["class_id"], lock=True)
    stamps = record["visual_family"]
    created = record["created"]
    if (not created or not set(created) <= stamps.keys() or len(stamps) != 2 * len(created)
            or _family_stamps(cur, plan, list(stamps)) != stamps):
        raise LayoutError(_STALE)


def save(conn, row, number, content, views, token, support=()):
    """On an already locked pack, atomically swap exactly one ID and verify the resulting archive input."""
    from src.lms_agents.tools import pack_changes

    plan_id, teacher, room, aid = (str(row[field]) for field in ("plan_id", "teacher_id", "class_id", "assignment_id"))
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        plan = pack_changes._plan(cur, plan_id, teacher, lock=True)
        data = plan["plan_data"]
        before = pack_changes._snapshot(data)
        new_id, version = layout.store_copy(conn, None, row, content, views, visual_review=token)
        # Even a reduced version that omitted this question needs a new link.
        # Record every insert so Undo retires the entire group, including skipped items.
        created = [new_id]
        for edition in support:
            child_id, _ = layout.store_copy(conn, None, edition.row, edition.content, edition.views,
                                             visual_review=token, linked_parent=new_id)
            created.append(child_id)
        pack_changes._swap(data, aid, new_id, content.get("title") or row["title"], "complete")
        originals = [aid, *(str(edition.row["assignment_id"]) for edition in support)]
        record = {"id": uuid4().hex, "before": before, "after": pack_changes._ids(data),
                  "created": created, "retired": {}, "visual_family": _family_stamps(cur, plan, originals + created)}
        data["pack_changes"] = [*(data.get("pack_changes") or []), record][-pack_changes.MAX_UNDO:]
        summary = f"Updated the visual in question {number} of {content.get('title') or 'the worksheet'}."
        if support:
            changed = sum(edition.number is not None for edition in support)
            summary += f" Support copies changed: {changed}. Copies without this question: {len(support) - changed}."
        data["pack_chat"] = [*(data.get("pack_chat") or []),
                             {"role": "lulia", "text": summary}][-pack_changes.MAX_CHAT:]
        pack_changes._save(cur, plan, data)
        revised = _checked_kit(cur, plan_id, teacher, room)
        ids = {m.row["id"] for m in revised.materials}
        if (not set(created) <= ids or aid in ids
                or any(str(edition.row["assignment_id"]) in ids for edition in support)):
            raise LayoutError(_BLOCKED)
    conn.commit()
    return {"applied": True, "assignment_id": new_id, "version": version,
            "summary": "Updated the pack worksheet. Download the new student PDF here or refresh the pack files."}
