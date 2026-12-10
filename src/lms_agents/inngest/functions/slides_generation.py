"""Slides to teach from, made by the job runner straight from a topic (Phase 130): the words, the checker's reading, a cover
picture, the pages. Each part is its own step, so a restart goes on from the last one finished."""
import logging

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.functions.assignment_generation import _on_assignment_failure, _usage, check_funds_for, publish_material
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools import topic_deck

log = logging.getLogger(__name__)


@inngest_client.create_function(
    fn_id="topic-slides",
    trigger=inngest.TriggerEvent(event=topic_deck.EVENT),
    idempotency="event.data.assignment_id",
    retries=1,
    concurrency=[inngest.Concurrency(limit=5)],
    on_failure=_on_assignment_failure,
)
async def slides_generation(ctx: inngest.Context, step: inngest.Step) -> dict:
    wo, aid = ctx.event.data["work_order"], ctx.event.data["assignment_id"]

    @in_thread
    def _charge():
        return check_funds_for(wo, aid)

    charge = await step.run("charge-credits", _charge)
    if charge.get("terminal_status"):
        return {"assignment_id": aid, "status": charge["terminal_status"]}
    if charge.get("insufficient") or (charge.get("enforced") and not charge.get("charged") and charge.get("cost", 0) > 0):
        @in_thread
        def _mark_broke():
            from src.lms_agents.crews.assignment_crew import mark_assignment_failed
            mark_assignment_failed(aid, "insufficient credits")

        await step.run("mark-insufficient-credits", _mark_broke)
        return {"assignment_id": aid, "status": "failed", "error": "insufficient_credits"}

    @in_thread
    def _write():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "writing")
        with _usage(wo, aid):
            return topic_deck.write(wo)

    content = await step.run("write", _write)

    @in_thread
    def _check():
        from src.lms_agents.crews.assignment_crew import set_stage
        set_stage(aid, "checking")
        with _usage(wo, aid):
            checked, report = topic_deck.check(wo, content)
            return {"content": checked, "report": report}

    read = await step.run("check", _check)

    from src.lms_agents.tools import science_drawings

    if science_drawings.wanted(read["content"]):
        @in_thread
        def _draw():
            from src.lms_agents.crews.assignment_crew import set_stage
            set_stage(aid, "drawing")
            with _usage(wo, aid):
                drawn, report = science_drawings.draw_sheet(read["content"], wo)
            return {"content": drawn, "report": report}

        # Science pictures the slides ask for, painted by Sunburst once the words are checked (Phase 173).
        painted = await step.run("draw-pictures", _draw)
        read = {**read, "content": painted["content"], "drawings": painted["report"]}

    @in_thread
    def _illustrate():
        from src.lms_agents.crews.assignment_crew import set_stage
        from src.lms_agents.tools import slide_artwork
        set_stage(aid, "rendering")
        return slide_artwork.make_cover_art(wo["teacher_id"], read["content"]["deck"]["title"],
                                            image_style=slide_artwork.image_style_for(wo))

    cover = await step.run("illustrate", _illustrate)

    @in_thread
    def _illustrate_instruction():
        from src.lms_agents.tools import slide_artwork

        # A picture for every teach slide that asks for one, painted at the same time and checked (Phase 174).
        with _usage(wo, aid):
            return slide_artwork.make_teaching_art(wo, read["content"])

    teaching_art = await step.run("illustrate-instruction", _illustrate_instruction)

    @in_thread
    def _store():
        from src.lms_agents.tools.slide_artwork import TEACHING_FIELD

        content = {**read["content"], TEACHING_FIELD: teaching_art} if teaching_art else read["content"]
        return publish_material(aid, topic_deck.store, wo, content, read["report"], cover, aid,
                                drawings=read.get("drawings"))

    published = await step.run("store", _store)
    # Old memoized store steps returned only the id.
    return published if isinstance(published, dict) else {"assignment_id": aid, "status": "complete"}
