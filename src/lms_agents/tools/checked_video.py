"""Video checks and presentation storage shared by Create and the browser pilot."""

import asyncio
from dataclasses import replace

from fastapi import HTTPException
from psycopg2.extras import Json

from src.lms_agents.tools.llm_usage import usage_context


def video_info(lesson, grade) -> dict:
    """The same safe source details for a new check and a redeemed Create lesson."""
    from src.lms_agents.tools.browser_video import create_coverage

    video = {
        "title": lesson.title, "url": lesson.url, "grade_level": grade,
        "coverage": create_coverage(lesson), "create_video": True,
        "duration_seconds": lesson.duration_seconds, "partial": lesson.partial,
    }
    if lesson.creator:
        video["creator"] = lesson.creator
    return video


async def check(conn, class_id, teacher_id, roster, request, fingerprint, *, create=False, metadata=None):
    """Check the exact public link for Create, or resolve a browser lookup or its saved handoff."""
    from src.lms_agents.tools import video_review
    from src.lms_agents.tools.browser_video import MAX_SECONDS, VideoClassUnavailable, VideoGradeUnavailable, class_grade
    from src.lms_agents.tools.youtube_worksheet import VideoLessonUnavailable, VideoReviewNeeded, resolve_youtube_lesson

    # Create owns the handoff on its thread. Never accept browser tokens or run a topic search here.
    if create and (not request.video_id or request.video_source_token or request.video_review_token):
        raise HTTPException(422, "Paste a public YouTube watch link to check a video.")
    if request.video_source_token and (not request.video_id or request.video_review_token
                                       or request.video_id in request.excluded_video_ids):
        raise HTTPException(422, "A saved video needs its exact watch link.")
    warning = ""
    scope = [str(teacher_id), str(class_id)]
    language = roster.hide(request.video_language) if request.video_language else None
    try:
        if not (request.video_review_token or request.video_source_token):
            options = {}
            if request.excluded_video_ids:
                options["excluded_ids"] = tuple(request.excluded_video_ids)
            if request.video_id:
                options["video_id"] = request.video_id
            if language:
                options["language"] = language
            usage = {"agent": "browser_video_review", "teacher_id": str(teacher_id)}
            if create:
                search_title = " ".join(value for value in metadata if value)
                options.update(create=True, search_title=roster.hide(search_title), metadata=metadata)
                usage.update(agent="create_video", work_order_id=str(request.operation_id))
            try:
                with usage_context(**usage):
                    assessed_grade, lesson = await asyncio.to_thread(
                        resolve_youtube_lesson, *scope, roster.hide(request.topic), **options
                    )
            except VideoReviewNeeded as exc:
                assessed_grade, lesson, warning = exc.grade, exc.lesson, str(exc)
        # The teacher can switch grades or archive a class while a provider is working.
        with conn.cursor() as cur:
            cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s "
                        "AND archived_at IS NULL FOR SHARE", tuple(scope))
            row = cur.fetchone()
            if not row:
                raise VideoClassUnavailable()
            grade = class_grade(row[0])

        def source_scope(video_id):
            # An explicitly selected source can move from a lookup to slides or a sheet.
            # Keep this capability separate from approval of a particular proposed search.
            return ["checked-video", str(teacher_id), str(class_id), grade, video_id, (language or "English").casefold()]

        scope += [grade, str(request.operation_id), fingerprint]
        if request.video_source_token:
            try:
                lesson = video_review.redeem(request.video_source_token, source_scope(request.video_id))
            except ValueError as exc:
                raise HTTPException(409, "This saved video has expired or its class or language changed. Find the video again.") from exc
        elif request.video_review_token:
            try:
                lesson = video_review.redeem(request.video_review_token, scope)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        elif grade != assessed_grade:
            raise HTTPException(409, "The class grade changed, so please send the link again." if create
                                else "This class's grade changed. Start a new video search.")
    except VideoClassUnavailable as exc:
        raise HTTPException(404, "Open an active class and send the link again." if create else "Class unavailable.") from exc
    except VideoGradeUnavailable as exc:
        raise HTTPException(422, "Set the class grade before checking a video." if create
                            else "Set the grade level for the selected Lulia class before finding a video.") from exc
    except VideoLessonUnavailable as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    if not lesson or not lesson.evidence.strip():
        raise HTTPException(422, "No video with teaching evidence was available for this topic and class.")
    if lesson.youtube_id in request.excluded_video_ids:
        raise HTTPException(422, "I couldn't verify a different video for this class. "
                                 "Try refining the topic or share another watch link.")
    if request.video_id and lesson.youtube_id != request.video_id:
        raise HTTPException(422, "Lulia could not verify the exact selected video for this class.")
    if create:
        if lesson.private_catalog:
            raise HTTPException(422, "Choose a public YouTube video that Lulia can verify.")
        lesson = replace(
            lesson, title=roster.hide(lesson.title), creator=roster.hide(lesson.creator),
            evidence=roster.hide(lesson.evidence), warning=roster.hide(lesson.warning or warning),
        )
        return {"video": video_info(lesson, grade)}, lesson

    video = {"title": roster.hide(lesson.title), "url": lesson.url, "grade_level": grade}
    if lesson.creator:
        video["creator"] = roster.hide(lesson.creator)
    if warning:
        return {"video_review": {**video, "reason": warning, "token": video_review.issue(scope, lesson)}}, None
    if language:
        video["language"] = language
    if lesson.evidence_kind == "video_observations":
        video["coverage"] = f"First {MAX_SECONDS // 60} minutes, or the full video if shorter"
    elif lesson.evidence_kind == "transcript_excerpts":
        video["coverage"] = "Selected transcript passages"
    token = request.video_source_token or video_review.issue(source_scope(lesson.youtube_id), lesson)
    return {"video": video, "video_source_token": token}, lesson


async def save_slides(conn, *, teacher_id, class_id, aid, topic, directions, subject, video, sources, material):
    """Render and insert a deck from checked, de-identified evidence. The caller commits its own transaction."""
    from src.lms_agents.tools import browser_video_slides

    try:
        with usage_context(teacher_id=str(teacher_id)):
            content, rubric, files = await asyncio.to_thread(
                browser_video_slides.make_video_slides, video, sources, directions, subject
            )
    except browser_video_slides.InvalidSlideEvidence as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        raise HTTPException(503, "I couldn't make these slides, so please try again." if video.get("create_video")
                            else "Lulia could not prepare the presentation. Try again.") from None

    work_order = {
        "teacher_id": str(teacher_id), "class_id": str(class_id), "grade_level": video["grade_level"],
        "subject": subject, "topic": topic, "output_template_id": "slide_deck", "browser_material": material,
    }
    # Decks use the existing native slide policy: no worksheet reserve or fresh-draft charge.
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO assignments
                       (assignment_id,teacher_id,class_id,work_order_id,title,output_template_id,output_format,
                        design_theme,standards_ids,status,questions,answer_key,file_paths,content_json,work_order,renderer)
                       VALUES (%s,%s,%s,%s,%s,'slide_deck','html','retro_earth','[]','complete',%s,%s,%s,%s,%s,'python')
                       ON CONFLICT (assignment_id) DO NOTHING RETURNING assignment_id""",
                    (aid, teacher_id, str(class_id), f"VIDEO-SLIDES-{aid}", content["title"], Json(content["questions"]),
                     Json(rubric), Json(files), Json(content), Json(work_order)))
        if not cur.fetchone():
            raise HTTPException(409, "Start a new presentation to continue.")
    return content
