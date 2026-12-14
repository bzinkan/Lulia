"""
Inngest function: Short Clip generation via Veo 3 Fast.

Runs the Veo polling loop as a retryable step. Credits are charged by the
endpoint BEFORE the event fires (instant teacher feedback). This function
handles generation + persistence + refund-on-failure.
"""
import logging
from contextlib import closing
from uuid import UUID

import inngest
from psycopg2.extras import RealDictCursor
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools.credit_manager import refund_generation_charge
from src.lms_agents.tools.db import bind_teacher, get_connection

log = logging.getLogger(__name__)


def fail_clip(teacher_id, clip_id):
    """Only the owner's unfinished clip can reverse its original debit, once."""
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        bind_teacher(cur, teacher_id)
        cur.execute("""UPDATE short_clips SET status='failed'
                       WHERE teacher_id=%s AND clip_id=%s AND status='generating'
                       AND (class_id IS NULL OR EXISTS (
                           SELECT 1 FROM classes c WHERE c.class_id=short_clips.class_id
                           AND c.teacher_id=short_clips.teacher_id))""",
                    (teacher_id, clip_id))
        if cur.rowcount:
            refund_generation_charge(cur, teacher_id, clip_id, "Clip generation failed", reference_type="short_clip")


async def _on_clip_failure(ctx: inngest.Context, step: inngest.Step) -> None:
    data = ctx.event.data
    if isinstance(data, dict) and "event" in data:
        trigger = data["event"]
        if not isinstance(trigger, dict) or trigger.get("name") != "clip/generation.requested":
            return
        data = trigger.get("data")
    if not isinstance(data, dict):
        return
    try:
        clip_id = str(UUID(str(data.get("clip_id"))))
        teacher_id = str(UUID(str(data.get("teacher_id"))))
    except ValueError:
        return

    @in_thread
    def record_failure():
        fail_clip(teacher_id, clip_id)

    await step.run("record-clip-failure", record_failure)


@inngest_client.create_function(
    fn_id="clip-generation",
    trigger=inngest.TriggerEvent(event="clip/generation.requested"),
    retries=2,
    concurrency=[inngest.Concurrency(limit=3)],
    on_failure=_on_clip_failure,
)
@owned_job("clip")
async def clip_generation(ctx: inngest.Context, step: inngest.Step) -> dict:
    data = ctx.event.data
    clip_id = data["clip_id"]
    teacher_id = data["teacher_id"]

    @in_thread
    def call_veo():
        from src.lms_agents.tools.veo_generator import generate_clip
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            bind_teacher(cur, teacher_id)
            cur.execute("""SELECT 1 FROM short_clips
                           WHERE clip_id=%s AND teacher_id=%s AND status='generating'""", (clip_id, teacher_id))
            if not cur.fetchone():
                return {"success": False, "error": "No pending clip for this account"}
        return generate_clip(
            prompt=data["prompt"],
            duration_sec=data["duration_sec"],
            aspect_ratio=data.get("aspect_ratio", "16:9"),
            reference_image_uri=data.get("reference_image_uri"),
        )

    result = await step.run("generate-clip", call_veo)

    if not result.get("success"):
        raise inngest.NonRetriableError(
            f"Veo returned failure: {result.get('error', 'unknown')}"
        )

    @in_thread
    def persist():
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            bind_teacher(cur, teacher_id)
            cur.execute("""UPDATE short_clips SET status='complete', video_uris=%s, primary_uri=%s,
                           segments=%s, model=%s, duration_sec=%s
                           WHERE clip_id=%s AND teacher_id=%s AND status='generating'""",
                        (result["video_uris"], result["primary_uri"], result.get("segments", 1),
                         result.get("model"), result.get("duration_sec", data["duration_sec"]),
                         clip_id, teacher_id))

    await step.run("persist-clip", persist)
    return {"clip_id": clip_id, "status": "complete"}
