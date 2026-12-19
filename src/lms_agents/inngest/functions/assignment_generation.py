"""
Durable, resumable assignment generation.

The 6-agent crew takes 5–9 min for HS-with-retries — far past the ~240s Azure
Container Apps ingress limit — so it can't run as one Inngest step (a step runs
inside the POST /api/inngest request). Instead each PHASE is its own step
(<240s): prepare → one step per QA attempt → format → store. Inngest memoizes
completed steps, so a container restart RESUMES from the last completed step
instead of losing the work, and each step gets automatic retries.

This mirrors run_assignment_crew's flow using its phase helpers
(prepare_generation / run_one_attempt / render_format / finalize_assignment);
keep them in sync.
"""
import logging
from copy import deepcopy
from uuid import UUID

import inngest

from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.ownership import owned_job
from src.lms_agents.inngest.threads import in_thread
from src.lms_agents.tools.credit_manager import refund_generation_charge
from src.lms_agents.tools.db import bind_teacher
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.llm_usage import usage_context

log = logging.getLogger(__name__)


# Every step body below blocks (crew code, model calls, psycopg2), so each is
# @in_thread: the API keeps answering requests, this assignment's 2 s stage
# polls included, while a 50 s step runs. See inngest/threads.py.


def _usage(wo: dict, aid: str):
    """llm_usage context for one assignment: each metered call in a step gets its ids."""
    return usage_context(
        assignment_id=aid, teacher_id=wo.get("teacher_id"), work_order_id=wo.get("work_order_id"),
        browser_task_id=(wo.get("browser_material") or {}).get("pilot_task_id"),
    )

def check_funds_for(wo: dict, aid: str) -> dict:
    """Skip terminal replays and check the wallet before doing model work."""
    from src.lms_agents.tools.credit_manager import InsufficientCredits, check_generation_funds, credits_enforced

    if not credits_enforced() or wo.get("prepared"):
        return {}
    with transaction() as cur:
        cur.execute("""SELECT status, EXISTS (
                         SELECT 1 FROM credit_transactions_v2 WHERE teacher_id=%s AND reference_id=%s
                         AND reference_type='assignment' AND type='generation_charge') AS reserved
                       FROM assignments WHERE teacher_id=%s AND assignment_id=%s""",
                    (wo["teacher_id"], aid, wo["teacher_id"], aid))
        material = cur.fetchone()
    if not material:
        raise ValueError("Assignment not found")
    if material["status"] != "generating":
        return {"terminal_status": material["status"]}
    if not material["reserved"]:
        try:
            check_generation_funds(wo)
        except InsufficientCredits:
            return {"insufficient": True}
    return {}


def publish_material(aid, store, *args, **kwargs):
    """Another job can spend the last credits between the early check and publication."""
    from src.lms_agents.crews.assignment_crew import mark_assignment_failed
    from src.lms_agents.tools.credit_manager import InsufficientCredits

    try:
        store(*args, **kwargs)
    except InsufficientCredits as exc:
        mark_assignment_failed(aid, str(exc))
        return {"assignment_id": aid, "status": "failed", "error": "insufficient_credits"}
    return {"assignment_id": aid, "status": "complete"}


# Ship rule: assignment_crew.qa_verdict_passes (no blocking defect, no fixed check failed).


async def _on_assignment_failure(ctx: inngest.Context) -> None:
    """After retries are exhausted, flip the pending row to 'failed' so the
    polling client stops waiting instead of spinning forever — and refund the
    reserve charge so a failed generation never costs the teacher credits."""
    data = ctx.event.data
    if not isinstance(data, dict):
        return
    if "event" in data:
        # inngest/function.failed embeds the original trigger as data.event.
        # Older direct invocations already supply the generation payload.
        trigger = data["event"]
        if not isinstance(trigger, dict) or trigger.get("name") not in (
                "assignment/generation.requested", "guide/generation.requested", "slides/generation.requested",
                "key-terms/generation.requested"):
            return
        data = trigger.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("work_order"), dict):
        return
    try:
        aid = str(UUID(str(data.get("assignment_id"))))
        teacher_id = str(UUID(str(data["work_order"].get("teacher_id"))))
        if data.get("teacher_id", teacher_id) != teacher_id:
            return
        class_id = data["work_order"].get("class_id")
        if class_id is not None:
            class_id = str(UUID(str(class_id)))
    except ValueError:
        return

    @in_thread
    def _record_failure():
        # The transition and its refund must both commit or both retry. Row
        # locking also serializes duplicate notifications for the same work.
        with transaction() as cur:
            bind_teacher(cur, teacher_id)
            cur.execute("""SELECT status FROM assignments WHERE assignment_id=%s AND teacher_id=%s
                           AND class_id IS NOT DISTINCT FROM %s::uuid
                           AND (class_id IS NULL OR EXISTS (
                               SELECT 1 FROM classes c WHERE c.class_id=assignments.class_id
                               AND c.teacher_id=assignments.teacher_id))
                           AND status IN ('generating', 'failed') FOR UPDATE""", (aid, teacher_id, class_id))
            assignment = cur.fetchone()
            if not assignment:
                return False
            if assignment["status"] == "generating":
                cur.execute("""UPDATE assignments SET status='failed', stage=NULL,
                               file_paths='{"error":"background generation failed after retries"}'::jsonb
                               WHERE assignment_id=%s AND teacher_id=%s""", (aid, teacher_id))
            refund_generation_charge(cur, teacher_id, aid, "assignment generation failed", reference_type="assignment")
            return True

    if await ctx.step.run("record-generation-failure", _record_failure):
        log.error("[Inngest] Assignment generation permanently failed: assignment_id=%s", aid)


@inngest_client.create_function(
    fn_id="assignment-generation",
    trigger=inngest.TriggerEvent(event="assignment/generation.requested"),
    idempotency="event.data.assignment_id",
    retries=1,
    # Cap parallelism: a week-plan fan-out can request 10-20 of these at once,
    # and each step opens DB connections — keep well under the B2ms pool (50).
    concurrency=[inngest.Concurrency(limit=5)],
    on_failure=_on_assignment_failure,
)
@owned_job("material")
async def assignment_generation(ctx: inngest.Context) -> dict:
    from src.lms_agents.inngest.functions import unit_recovery, unit_review

    wo = ctx.event.data["work_order"]
    aid = ctx.event.data["assignment_id"]
    skip_format = ctx.event.data.get("skip_format", False)
    version = ctx.event.data.get("unit_recovery")
    approved = None
    if type(version) is int and version == 1 and not skip_format and unit_recovery.eligible(wo):
        # Preparation and writing may normalize the working copy in place.
        approved, wo = wo, deepcopy(wo)

    # Preserve the step name so in-flight runs retain their historical reservation.
    @in_thread
    def _charge():
        from src.lms_agents.tools.humanities_sources import preflight
        if issues := preflight(wo):
            raise ValueError(" ".join(issues))
        return check_funds_for(wo, aid)

    charge = await ctx.step.run("charge-credits", _charge)
    if charge.get("terminal_status"):
        return {"assignment_id": aid, "status": charge["terminal_status"]}
    if charge.get("insufficient") or (charge.get("enforced") and not charge.get("charged") and charge.get("cost", 0) > 0):
        @in_thread
        def _mark_broke():
            from src.lms_agents.crews.assignment_crew import mark_assignment_failed
            mark_assignment_failed(aid, "insufficient credits")

        await ctx.step.run("mark-insufficient-credits", _mark_broke)
        log.warning(f"[Inngest] Assignment {aid} aborted — insufficient credits")
        return {"assignment_id": aid, "status": "failed", "error": "insufficient_credits"}

    # Phase 1: prepare (curriculum + pre-fetch + pedagogy brief).
    @in_thread
    def _prepare():
        from src.lms_agents.crews.assignment_crew import prepare_generation, set_stage
        set_stage(aid, "brief")
        with _usage(wo, aid):
            return prepare_generation(wo)

    prep = await ctx.step.run("prepare", _prepare)
    curriculum_output = prep["curriculum_output"]
    pedagogy_brief = prep.get("pedagogy_brief")
    teacher_style = prep.get("teacher_style")
    max_qa_retries = prep.get("max_qa_retries", 0) or 0

    # Phase 2: Content → Rubric → QA loop, one durable step per attempt, with the
    # same best-attempt + score-gate + surgical-patch logic as the sync crew.
    best = None
    prior_content = None
    prior_qa = None
    revision_notes = None
    strict = str(curriculum_output.get("standards_source") or "selected") == "selected"
    for attempt in range(1, max_qa_retries + 2):
        # Bind the loop vars as defaults so the step body captures THIS attempt's
        # values (not the final ones).
        @in_thread
        def _attempt(_pc=prior_content, _rn=revision_notes, _pq=prior_qa):
            from src.lms_agents.crews.assignment_crew import run_one_attempt, set_stage
            set_stage(aid, "writing")
            with _usage(wo, aid):
                return run_one_attempt(wo, curriculum_output, pedagogy_brief, teacher_style, _pc, _rn,
                                       assignment_id=aid, prior_qa=_pq)

        result = await ctx.step.run(f"attempt-{attempt}", _attempt)
        score = (result.get("qa") or {}).get("score", 0) or 0
        from src.lms_agents.crews.assignment_crew import better_attempt, qa_verdict_passes
        # A passing attempt beats a failing one, then the higher score.
        best = better_attempt(best, result, strict_standards=strict)
        if qa_verdict_passes(result.get("qa") or {}, strict_standards=strict):
            log.info(f"[Inngest] Assignment APPROVED on attempt {attempt} (score {score})")
            break
        prior_content = result.get("content")
        prior_qa = result.get("qa")
        revision_notes = (result.get("qa") or {}).get("revision_notes")

    # Only a failed draft can enter this step. Never retry the whole job, a provider
    # exception, a credit failure, a rendering operation or a publication side effect.
    if approved and (reason := unit_recovery.problem(approved, best)):
        @in_thread
        def _recover():
            from src.lms_agents.crews import assignment_crew as crew

            if not unit_recovery.claim(approved, aid):
                raise inngest.NonRetriableError("Unit recovery was already claimed or the approval changed.")
            if check_funds_for(approved, aid):
                raise inngest.NonRetriableError("Unit recovery is no longer funded or pending.")
            # Structural failures need a clean response. For a named QA defect keep
            # the same surgical revision constraints as the main content loop.
            scoped = reason in ("blocking", "fixed_check")
            targeted = unit_recovery.warm_up_repair(approved, result) if reason == "blocking" else None
            linked = unit_recovery.shared_given_repair(approved, result) if reason == "blocking" else None
            prior, repaired = targeted or (result if linked else best, None)
            qa = prior.get("qa") or {}
            notes = linked or qa.get("revision_notes") or "Recheck every item against the approved lesson and its key."
            with _usage(approved, aid), usage_context(retry_call=True):
                if repaired is not None:
                    crew.set_stage(aid, "checking")
                    review = crew.run_qa_agent(crew._get_client(), prior.get("work_order") or approved,
                                               curriculum_output, repaired, prior["rubric"], pedagogy_brief)
                    candidate = {**prior, "content": repaired, "qa": review}
                else:
                    if targeted:
                        notes += ("\nGive required units on the supplied side lengths. If unit choice is assessed, "
                                  "leave the choice of linear or square units to the student. Keep prior fixes.")
                    crew.set_stage(aid, "writing")
                    candidate = crew.run_one_attempt(
                        deepcopy(approved), curriculum_output, pedagogy_brief, teacher_style,
                        prior["content"] if scoped else None, notes,
                        assignment_id=aid, prior_qa=qa if scoped else None,
                    )
            checked = candidate.get("qa") or {}
            if (unit_recovery.problem(approved, candidate) or checked.get("approved") is not True
                    or not crew.qa_verdict_passes(checked, strict_standards=strict)):
                raise inngest.NonRetriableError("The unit material still needs review after one recovery.")
            candidate["qa"] = {**checked, "unit_recovery": {"attempts": 1, "reason": reason}}
            return candidate

        best = await ctx.step.run("unit-recovery-v1", _recover)

    needs_review = approved and unit_review.wanted(approved, best)
    # A missing-reference complaint about a deck needs the actual tutorial.
    # Such a review is read-only once the tutorial examples have been written.
    after_tutorial = (needs_review and wo.get("delivery") == "student_slides"
                      and wo.get("student_support") != "questions_only" and best["qa"]["defects"]
                      and all(d.get("question") is None for d in best["qa"]["defects"]))
    if needs_review:
        @in_thread
        def _review_unit():
            from src.lms_agents.crews.assignment_crew import set_stage
            if not unit_recovery.claim(approved, aid, review=True) or check_funds_for(approved, aid):
                raise inngest.NonRetriableError("The unit review is no longer pending or funded.")
            set_stage(aid, "checking")
            with _usage(approved, aid), usage_context(retry_call=True):
                return unit_review.review(approved, best, curriculum_output, pedagogy_brief, strict)

        if not after_tutorial:
            best = await ctx.step.run("unit-review-v1", _review_unit)

    # Use the best attempt's work_order (it carries any content-agent template /
    # question-count mutations) for the remaining steps.
    eff_wo = best.get("work_order") or wo
    if wo.get("prepared"):
        eff_wo = {**eff_wo, "prepared": True}
    from src.lms_agents.tools import science_drawings, slide_artwork

    # Science pictures the checked sheet asks for, painted by Sunburst before anything is drawn (Phase 173).
    if science_drawings.wanted(best["content"]):
        @in_thread
        def _draw():
            from src.lms_agents.crews.assignment_crew import set_stage
            set_stage(aid, "drawing")
            with _usage(wo, aid):
                drawn, report = science_drawings.draw_sheet(best["content"], eff_wo)
            return {"content": drawn, "report": report}

        painted = await ctx.step.run("draw-pictures", _draw)
        best["content"] = painted["content"]
        best["qa"] = {**(best.get("qa") or {}), "drawings": painted["report"]}

    student_slides = wo.get("delivery") == "student_slides"
    slide_lesson = {}
    if student_slides and eff_wo.get("student_support") != "questions_only":
        from src.lms_agents.tools import student_slide_lesson

        @in_thread
        def _teach():
            with _usage(wo, aid):
                return student_slide_lesson.write(eff_wo, best["content"])

        slide_lesson = await ctx.step.run("teach-student-slides", _teach)
        if after_tutorial and slide_lesson.get("slides"):
            best = {**best, "content": {**best["content"], "student_slide_lesson": slide_lesson}}
            best = await ctx.step.run("unit-review-v1", _review_unit)
    tutorial_pictures = {}
    if slide_lesson.get("slides"):
        @in_thread
        def _paint_tutorial():
            from src.lms_agents.crews.assignment_crew import set_stage
            set_stage(aid, "drawing")
            with _usage(wo, aid):
                return student_slide_lesson.paint(
                    {**eff_wo, "teacher_id": wo["teacher_id"], "slide_image_style": wo.get("slide_image_style")},
                    slide_lesson)

        # A picture for each slide of the tutorial, painted at the same time and checked (Phase 174).
        tutorial_pictures = await ctx.step.run("paint-tutorial", _paint_tutorial)
    worksheet_image = None
    if wo.get("illustrate_worksheet") and eff_wo.get("output_template_id") == "worksheet" and not student_slides:
        worksheet_image = slide_artwork.worksheet_image_request(best["content"])
    if worksheet_image:
        @in_thread
        def _illustrate():
            with _usage(wo, aid):
                return slide_artwork.make_cover_art(wo["teacher_id"], worksheet_image["description"], printable=True,
                                                    image_style=slide_artwork.image_style_for(wo), subject=slide_artwork.art_subject(wo))

        if picture := await ctx.step.run("illustrate-material", _illustrate):
            best["content"][slide_artwork.WORKSHEET_FIELD] = picture

    digital_question = (slide_artwork.worksheet_image_request(best["content"], digital=True)
                        if student_slides or wo.get("google_quiz") else None)
    tutorial_scene = slide_lesson.get("image_description")
    if digital_question or tutorial_scene:
        @in_thread
        def _illustrate_instruction():
            with _usage(wo, aid):
                pictures = {}
                targets = {
                    slide_artwork.QUESTION_FIELD: digital_question["description"] if digital_question else None,
                    slide_artwork.TUTORIAL_FIELD: tutorial_scene,
                }
                for field, scene in targets.items():
                    if scene and (picture := slide_artwork.make_cover_art(
                            wo["teacher_id"], scene, image_style=slide_artwork.image_style_for(wo), instructional=True)):
                        pictures[field] = picture
                return pictures

        digital_images = await ctx.step.run("illustrate-instruction", _illustrate_instruction)
    else:
        digital_images = {}

    # Phase 3: render the worksheet HTML. The student view and the answer key are
    # rendered as SEPARATE steps — each is a large Gemini call, and the two
    # chained inside one step can exceed the ~240s Azure ingress limit (which
    # silently strands the step and makes Inngest retry it forever).
    @in_thread
    def _format_student():
        from src.lms_agents.crews.assignment_crew import render_format_view, set_stage
        set_stage(aid, "rendering")
        with _usage(wo, aid):
            return render_format_view(
                eff_wo, best["content"], best["rubric"], pedagogy_brief,
                answer_key=False, skip_format=skip_format,
            )

    @in_thread
    def _format_key():
        from src.lms_agents.crews.assignment_crew import render_format_view
        with _usage(wo, aid):
            return render_format_view(
                eff_wo, best["content"], best["rubric"], pedagogy_brief,
                answer_key=True, skip_format=skip_format,
            )

    fmt_student = await ctx.step.run("format-student", _format_student)
    fmt_key = await ctx.step.run("format-key", _format_key)
    if slide_lesson:
        best["content"][student_slide_lesson.FIELD] = slide_lesson
    if tutorial_pictures:
        best["content"][slide_artwork.TUTORIAL_PICTURES] = tutorial_pictures
    best["content"].update(digital_images)
    format_output = {
        "student_html": fmt_student.get("student_html", ""),
        "answer_key_html": fmt_key.get("answer_key_html", ""),
        "skipped": fmt_student.get("skipped", False),
        "renderer": fmt_student.get("renderer"),
    }

    # Phase 4: persist (UPDATE the pending row to 'complete') + post-hooks.
    @in_thread
    def _finalize():
        from src.lms_agents.crews.assignment_crew import finalize_assignment
        with _usage(wo, aid):
            return publish_material(aid, finalize_assignment,
                eff_wo, curriculum_output, best["content"], best["rubric"], best["qa"], format_output, aid,
                pedagogy_brief=pedagogy_brief,
            )

    published = await ctx.step.run("store", _finalize)
    return published if isinstance(published, dict) and published.get("status") == "failed" else {"assignment_id": aid, "status": "complete"}
