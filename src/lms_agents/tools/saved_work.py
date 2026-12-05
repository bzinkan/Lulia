"""Remove references that the database cannot cascade from a deleted assignment."""
from psycopg2.extras import Json


def _trim_progress(progress, assignment_id):
    for key in ("assignments", "materials"):
        if key in progress:
            progress[key] = [entry for entry in progress[key] if str(entry.get("assignment_id")) != assignment_id]
    entries = progress.get("assignments") or progress.get("materials") or []
    progress["total"] = len(entries)
    progress["completed"] = sum(entry.get("status") in ("complete", "ready", "failed") for entry in entries)


def remove_from_plans(cur, teacher_id, assignment_id):
    """Drop the work from packs and from the snapshots that pack Undo can restore."""
    entries = [{"assignment_id": assignment_id}]
    cur.execute(
        """SELECT plan_id, plan_data, status FROM lesson_plans
            WHERE teacher_id = %s AND (
                plan_data->'generation_progress' @> %s OR plan_data->'generation_progress' @> %s
                OR plan_data->'pack_changes' @> %s OR plan_data->'pack_changes' @> %s
                OR plan_data->'pack_changes' @> %s OR plan_data->'pack_changes' @> %s
                OR jsonb_path_exists(plan_data, '$.pack_changes[*].retired.keyvalue() ? (@.key == $id)', %s)
            )
            ORDER BY plan_id FOR UPDATE""",
        (teacher_id, Json({"materials": entries}), Json({"assignments": entries}),
         Json([{"before": {"progress": {"materials": entries}}}]),
         Json([{"before": {"progress": {"assignments": entries}}}]),
         Json([{"after": [assignment_id]}]), Json([{"created": [assignment_id]}]), Json({"id": assignment_id})),
    )
    plans = cur.fetchall()
    if any(plan["status"] in ("approved", "generating") for plan in plans):
        return False
    for plan in plans:
        data = plan["plan_data"]
        if "generation_progress" in data:
            _trim_progress(data["generation_progress"], assignment_id)
        for change in data.get("pack_changes") or []:
            _trim_progress(change["before"]["progress"], assignment_id)
            for key in ("after", "created"):
                change[key] = [aid for aid in change.get(key, []) if aid != assignment_id]
            change.get("retired", {}).pop(assignment_id, None)
        cur.execute("UPDATE lesson_plans SET plan_data = %s WHERE plan_id = %s", (Json(data), plan["plan_id"]))
    return True


def delete_assignment_links(cur, teacher_id, assignment_id, is_activity):
    """Remove papers, marks and same-item activity records in the caller's transaction."""
    from src.lms_agents.crews.grading_crew import delete_submission

    cur.execute("SELECT submission_id FROM submissions WHERE assignment_id = %s FOR UPDATE", (assignment_id,))
    submissions = [str(row["submission_id"]) for row in cur.fetchall()]
    cur.execute("DELETE FROM scan_pages WHERE assignment_id = %s OR submission_id = ANY(%s::uuid[])",
                (assignment_id, submissions))
    cur.execute("UPDATE scan_batches SET assignment_id = NULL WHERE teacher_id = %s AND assignment_id = %s",
                (teacher_id, assignment_id))
    for submission_id in submissions:
        delete_submission(cur, submission_id)
    cur.execute("DELETE FROM grading_results WHERE assignment_id = %s", (assignment_id,))
    cur.execute("DELETE FROM share_links WHERE assignment_id = %s", (assignment_id,))
    # The fingerprint prevents repeats even after the teacher deletes the material.
    cur.execute("UPDATE generation_history SET assignment_id = NULL WHERE assignment_id = %s", (assignment_id,))
    cur.execute("UPDATE videos SET assignment_id = NULL WHERE assignment_id = %s", (assignment_id,))
    cur.execute("UPDATE game_sessions_v2 SET assignment_id = NULL WHERE assignment_id = %s", (assignment_id,))
    activity_ids = []
    if is_activity:
        cur.execute("SELECT activity_id FROM interactive_activities WHERE assignment_id = %s AND teacher_id = %s FOR UPDATE",
                    (assignment_id, teacher_id))
        activity_ids = [str(row["activity_id"]) for row in cur.fetchall()]
        cur.execute("DELETE FROM interactive_submissions WHERE activity_id = ANY(%s::uuid[])", (activity_ids,))
        cur.execute("DELETE FROM student_responses WHERE activity_id = ANY(%s::uuid[])", (activity_ids,))
        cur.execute("DELETE FROM game_sessions WHERE activity_id = ANY(%s::uuid[])", (activity_ids,))
        cur.execute("DELETE FROM interactive_activities WHERE activity_id = ANY(%s::uuid[])", (activity_ids,))
    cur.execute("UPDATE interactive_activities SET assignment_id = NULL WHERE assignment_id = %s", (assignment_id,))
    cur.execute(
        """UPDATE create_threads SET artifact_ids = array_remove(artifact_ids, %s::uuid),
                  context = CASE WHEN context->>'artifact_id' = %s THEN context - 'artifact_id' ELSE context END
            WHERE teacher_id = %s AND %s::uuid = ANY(artifact_ids)""",
        (assignment_id, assignment_id, teacher_id, assignment_id),
    )
    cur.execute(
        "UPDATE class_games SET source = source - 'assignment_id' WHERE teacher_id = %s AND source->>'assignment_id' = %s",
        (teacher_id, assignment_id),
    )
    return activity_ids
