"""Handle one selected video without handing its URL to Create's intent reader."""
import asyncio
import logging
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException

from src.lms_agents.tools import browser_video, checked_video, launch_limits, video_review, youtube_worksheet
from src.lms_agents.tools.create_video import COUNT, FORMATS, SHEET_FORMATS, VideoProblem, parse, take_check
from src.lms_agents.tools.roster_privacy import load_roster

log = logging.getLogger(__name__)

LABELS = {
    "worksheet": "Worksheet", "slide_deck": "Slides with questions", "quiz_test": "Quiz",
    "approve": "Use it anyway", "partial": "Use available portion",
    "retry": "Try the whole video again", "cancel": "Cancel",
}
QUIZ_STYLES = {
    "multiple_choice": "Use multiple-choice questions only. Include answer choices in each question.",
    "short_answer": "Use short-answer questions only.",
    "true_false": "Use true-or-false questions only.",
}
STALE = "That choice is no longer available, so please send the video link again."


def _buttons(state, *choices):
    state["choices"] = choices
    return [dict(type="from_video", label=LABELS[choice], video_choice=choice,
                 video_id=state["id"], video_request_id=state["request_id"], primary=i == 0)
            for i, choice in enumerate(choices)]


def other_format(ctx, made):
    state = ctx["video_review"]
    state.setdefault("made", []).append(made)
    return format_buttons(ctx)


def _over_slide_limit(state):
    return (state["count"] or 0) > 12 and not state.get("made")


def format_buttons(ctx):
    state = ctx["video_review"]
    formats = SHEET_FORMATS if _over_slide_limit(state) else FORMATS
    return _buttons(state, *(kind for kind in formats if kind not in state.get("made", [])))


def _scope(thread, state):
    return ["create-video", thread["teacher_id"], thread["thread_id"], thread["class_id"],
            state["grade"], state["id"], state["request_id"], state["topic"]]


async def _youtube(conn, thread, roster, state):
    teacher = thread["teacher_id"]
    try:
        title, creator = await asyncio.to_thread(youtube_worksheet._metadata, state["id"], create=True)
    except Exception as exc:
        raise VideoProblem("I couldn’t reach YouTube just now, so please try again.") from exc
    if not title:
        raise VideoProblem("I couldn’t open that video, so please check the public YouTube link.")
    from src.lms_agents.tools.reader_video_lookup import check_publisher
    check_publisher(creator)
    state["topic"] = state["focus"] or roster.hide(title)
    req = SimpleNamespace(video_id=state["id"], operation_id=state["request_id"], topic=state["topic"],
                          video_source_token=None, video_review_token=None, video_language=None, excluded_video_ids=())
    info, lesson = await checked_video.check(
        conn, thread["class_id"], teacher, roster, req, "", create=True, metadata=(title, creator))
    if info["video"]["grade_level"] != state["grade"]:
        raise VideoProblem("The class grade changed, so please send the link again.")
    return lesson


async def _check(conn, thread, roster, state):
    take_check(thread["teacher_id"])
    state["request_id"] = str(uuid4())
    if state["id"].startswith("nasa:"):
        from src.lms_agents.tools.reader_nasa import read

        lesson = await asyncio.to_thread(read, state["id"].removeprefix("nasa:"), roster, state["focus"])
        # Recheck ownership and grade after waiting for the remote caption file.
        with conn.cursor() as cur:
            cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s "
                        "AND archived_at IS NULL FOR SHARE", (thread["teacher_id"], thread["class_id"]))
            row = cur.fetchone()
            if not row or browser_video.class_grade(row[0]) != state["grade"]:
                raise VideoProblem("The class changed. Please choose a class and try again.")
        state["topic"] = state["focus"] or lesson.title
    else:
        lesson = await _youtube(conn, thread, roster, state)
    state.update(token=video_review.issue(_scope(thread, state), lesson), approved=False, use_partial=False)
    return lesson


async def prepare(conn, cur, thread, cls, *, message, template_id, question_count, video_choice,
                  video_id, video_request_id, followup, video_question_type=None):
    """Return reply arguments or the checked brief for a worksheet or quiz."""
    ctx = thread["context"]
    teacher = thread["teacher_id"]
    try:
        if not cls:
            raise VideoProblem("Open a class first so I can use its grade for the questions.")
        grade = browser_video.class_grade(cls["grade_level"])
        roster = load_roster(cur, teacher)
        if followup:
            state = ctx.get("video_review") or {}
            if (message or state.get("id") != video_id or state.get("request_id") != video_request_id
                    or state.get("grade") != grade or state.get("class_id") != thread["class_id"]
                    or video_choice not in state.get("choices", [])):
                raise VideoProblem(STALE)
            if video_choice == "cancel":
                ctx.pop("video_review")
                return dict(text="Choose another video with Lulia Reader or paste a public YouTube or NASA SVS link.")
            if video_choice in FORMATS:
                state["kind"] = video_choice
        else:
            ctx.pop("video_review", None)
            request = parse(message, template_id, question_count)
            state = dict(id=request.video_id, class_id=thread["class_id"], grade=grade,
                         focus=roster.hide(request.topic), directions=roster.hide(request.directions),
                         kind=request.kind, count=request.count,
                         question_type=video_question_type if request.kind == "quiz_test" else None)
        kind = state["kind"]
        if kind in SHEET_FORMATS:
            launch_limits.check_fresh_cap(teacher, conn)
        if kind == "slide_deck" and _over_slide_limit(state):
            raise VideoProblem("Choose up to 12 questions for a video presentation.")
        lesson = None
        if followup and video_choice != "retry":
            try:
                lesson = video_review.redeem(state["token"], _scope(thread, state))
            except ValueError:
                pass  # Expiry requires a fresh check and fresh consent for any new warning.
        if lesson is None:
            lesson = await _check(conn, thread, roster, state)
            ctx["video_review"] = state
        elif video_choice == "approve":
            state["approved"] = True
        elif video_choice == "partial":
            state["use_partial"] = True

        video = checked_video.video_info(lesson, grade)
        by = f" by {lesson.creator}" if lesson.creator else ""
        name = f"{lesson.title}{by}"
        if lesson.warning and not state["approved"]:
            return dict(text=f"{name} — {lesson.warning}", video=video, actions=_buttons(state, "approve", "cancel"))
        sources = browser_video.worksheet_sources(lesson.evidence, lesson.evidence_kind, create=True,
                                                  duration_seconds=lesson.duration_seconds)
        if not sources:
            raise VideoProblem("I couldn’t find enough detail for questions, so please try the video again.")
        count, directions = state["count"], state["directions"]
        limit_note = ""
        if lesson.partial and len(sources) < 3:
            count = min(count or len(sources), len(sources))
            quantity = "1 question" if count == 1 else f"{count} questions"
            limit_note = f" I found enough for {quantity}."
            directions = COUNT.sub(quantity, directions)
        if lesson.partial and not state["use_partial"]:
            return dict(text=f"{name} — I could only check part of the video. {video['coverage']}.{limit_note}",
                        video=video, actions=_buttons(state, "partial", "retry", "cancel"))
        if kind is None:
            note = " Presentations can have up to 12 questions." if _over_slide_limit(state) else ""
            return dict(text=f"{name} — {video['coverage']}.{note} What would you like to make?",
                        video=video, actions=format_buttons(ctx))

        # A format change keeps the checked topic and sources, never the previous
        # output's directions (e.g. a sheet's length must not exceed the slide cap).
        if state.get("made"):
            directions = f"Create {LABELS[kind].lower()} on {state['topic']}."
            if kind == "slide_deck" and not limit_note:
                count = None
        if kind == "quiz_test" and state.get("question_type"):
            directions = f"{directions} {QUIZ_STYLES[state['question_type']]}".strip()
        material = dict(video=video, directions=directions,
                        reference=dict(title=lesson.title, evidence_kind=lesson.evidence_kind, sources=sources))
        if kind in SHEET_FORMATS:
            return dict(material=material, template_id=kind, topic=state["topic"], count=count)
        aid = str(uuid4())
        directions = f"Topic: {state['topic']}. {directions}"
        if count:
            video["question_count"] = count
        try:
            await checked_video.save_slides(
                conn, teacher_id=teacher, class_id=thread["class_id"], aid=aid, topic=state["topic"],
                directions=directions, subject=roster.hide(cls.get("course_subject") or cls["subject"]),
                video=video, sources=sources, material=material)
        except HTTPException as exc:
            return dict(text=exc.detail, video=video, actions=format_buttons(ctx))
        thread["artifact_ids"].append(aid)
        ctx.update(artifact_id=aid, template_id=kind, topic=state["topic"])
        return dict(text=f"Slides with questions from {name} — {video['coverage']}.", kind="slides",
                    artifact_id=aid, video=video, actions=other_format(ctx, kind))
    except browser_video.VideoGradeUnavailable:
        return dict(text="Set a grade for this class before making video questions.")
    except launch_limits.DailyCapReached as exc:
        return dict(text=f"You’ve reached today’s limit of {exc.cap} fresh drafts, so try again tomorrow.")
    except VideoProblem as exc:
        return dict(text=str(exc))
    except HTTPException as exc:
        # Only the shared video helpers supply these teacher-facing sentences.
        return dict(text=exc.detail)
    except Exception as exc:
        log.warning("Create video unavailable (%s)", type(exc).__name__)
        conn.rollback()
        return dict(text="I couldn’t prepare that video just now, so please try again.")
