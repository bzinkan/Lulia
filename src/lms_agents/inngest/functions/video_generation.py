"""
Inngest function: Video generation (Script Agent + TTS + render + persist).

Split into two sub-240s steps so it doesn't trip the Azure Container Apps ingress
timeout the way a single full-pipeline step did:

  1. prepare-script  — load content, resolve voice/provider, build the pedagogy
     brief, and generate the script (the LLM call).
  2. render-and-store — per-scene TTS + slide render, ffmpeg assembly, thumbnail,
     upload, and DB persistence. Kept as one step because the per-scene audio/
     image temp files don't survive between separate step invocations; with the
     script already built it stays under 240s for typical-length videos. (Very
     long, many-scene videos would still need per-scene artifact persistence —
     a separate follow-up.)
"""
import logging

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job
from src.lms_agents.inngest.threads import in_thread

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="video-generation",
    trigger=inngest.TriggerEvent(event="video/generation.requested"),
    retries=1,
    concurrency=[inngest.Concurrency(limit=5)],
)
@owned_job("video")
async def video_generation(ctx: inngest.Context, step: inngest.Step) -> dict:
    data = ctx.event.data
    aid = data["assignment_id"]
    teacher_id = data["teacher_id"]

    # Phase 1: load content + build script (LLM) — its own sub-240s step.
    @in_thread
    def _prepare():
        from src.lms_agents.crews.video_crew import prepare_video
        return prepare_video(
            assignment_id=aid,
            teacher_id=teacher_id,
            voice_id=data.get("voice_id"),
            use_my_voice=data.get("use_my_voice", False),
            target_duration=data.get("target_duration", 240),
            theme=data.get("theme", "modern_clean"),
            subject_override=data.get("subject_override"),
            grade_override=data.get("grade_override"),
            topic_override=data.get("topic_override"),
        )

    prep = await step.run("prepare-script", _prepare)
    if prep.get("error"):
        log.error(f"[Inngest] Video prepare failed for {aid}: {prep['error']}")
        return {"assignment_id": aid, "status": "failed", "error": prep["error"]}

    # Phase 2: per-scene TTS + slide render, ffmpeg assembly, upload, persist.
    @in_thread
    def _render():
        from src.lms_agents.crews.video_crew import render_and_store_video
        return render_and_store_video(
            assignment_id=aid,
            teacher_id=teacher_id,
            script=prep["script"],
            voice_id=prep["voice_id"],
            tts_provider=prep["tts_provider"],
            theme=prep["theme"],
            custom_voice=prep.get("custom_voice"),
        )

    result = await step.run("render-and-store", _render)
    return result
