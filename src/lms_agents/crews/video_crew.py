"""
Video Crew — generates educational videos from assignment content.

Pipeline: Script Agent → TTS → Slide Renderer → Video Assembler → Storage
"""
from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
import json
import logging
import os
import re
from uuid import uuid4

import anthropic
from psycopg2.extras import Json

from src.lms_agents.tools import storage
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.pedagogy_director import (
    format_brief_for_prompt,
    generate_brief,
)
from src.lms_agents.tools.tts_generator import synthesize_speech, get_provider_for_voice, DEFAULT_VOICE
from src.lms_agents.tools.voice_cloning import get_teacher_voice
from src.lms_agents.tools.video_slide_renderer import render_slide
from src.lms_agents.tools.video_assembler import assemble_video, generate_thumbnail

log = logging.getLogger(__name__)
SONNET = os.environ.get("ANTHROPIC_VIDEO_MODEL") or os.environ.get(
    "ANTHROPIC_SONNET_MODEL", "claude-sonnet-5-5"
)


def run_video_script_agent(
    content: dict,
    standards: list[str],
    grade: str,
    subject: str,
    target_duration: int = 240,
    pedagogy_brief: dict | None = None,
) -> dict:
    """
    Generate a structured video script from assignment content.
    Returns script JSON with scenes, narration, and slide content.

    When a pedagogy_brief is provided, the script honors its video_spec
    (duration window, narrator style/pace, mascot requirement, scene cadence,
    on-screen visual rules, concepts per video).
    """
    api_key = llm_api_key()
    if not api_key:
        return _fallback_script(content, standards)

    client = get_client(api_key=api_key)
    questions = content.get("questions", [])
    title = content.get("title", "Lesson")

    # Honor video_spec from brief — clamp target_duration to the brief's
    # length window so K-2 doesn't get a 4-min video when the brief says 2.
    brief_section = ""
    if pedagogy_brief:
        vspec = pedagogy_brief.get("video_spec", {}) or {}
        length_min_sec = (vspec.get("length_min") or 0) * 60
        length_max_sec = (vspec.get("length_max") or 0) * 60
        if length_max_sec and target_duration > length_max_sec:
            log.info(
                f"[VideoScript] Brief caps duration at {length_max_sec}s "
                f"(requested {target_duration}s) — capping"
            )
            target_duration = length_max_sec
        if length_min_sec and target_duration < length_min_sec:
            target_duration = length_min_sec
        brief_section = "\n\n" + format_brief_for_prompt(pedagogy_brief) + "\n"

    resp = client.messages.create(
        model=SONNET,
        max_tokens=4096,
        system=(
            "You are an expert educational video scriptwriter. When a Pedagogy Brief "
            "is provided, every field in its video_spec section is AUTHORITATIVE: "
            "honor narrator style, pace, mascot requirement, scene cadence, on-screen "
            "visual rules, and concepts per video without exception."
        ),
        messages=[{"role": "user", "content": (
            f"Create a video script for a grade {grade} {subject} lesson.\n\n"
            f"Title: {title}\nStandards: {', '.join(standards[:5])}\n"
            f"Content: {json.dumps(questions[:6], indent=2)}\n"
            f"Target duration: {target_duration} seconds\n"
            f"{brief_section}\n"
            f"Generate a JSON object:\n"
            f'{{\n'
            f'  "title": "video title",\n'
            f'  "estimated_duration_seconds": {target_duration},\n'
            f'  "scenes": [\n'
            f'    {{\n'
            f'      "scene_number": 1,\n'
            f'      "duration_seconds": 15,\n'
            f'      "narration": "spoken text for TTS",\n'
            f'      "slide_content": {{"type": "title", "title": "...", "subtitle": "..."}},\n'
            f'      "visual_notes": "description"\n'
            f'    }}\n'
            f'  ]\n'
            f'}}\n\n'
            f"Include scenes appropriate to the grade band: K-2 needs 4-8 short scenes "
            f"with new visuals every 6 seconds, mascot present, call-and-response moments. "
            f"Secondary needs 6-12 longer scenes with denser content.\n"
            f"Use natural speech with pauses. Grade-appropriate vocabulary.\n"
            f"If a Pedagogy Brief was provided, every video_spec rule is mandatory.\n"
            f"Respond with ONLY the JSON."
        )}],
    )

    text = response_text(resp)
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return _fallback_script(content, standards)


def _fallback_script(content: dict, standards: list[str]) -> dict:
    """Generate a basic script without LLM."""
    title = content.get("title", "Lesson")
    questions = content.get("questions", [])

    scenes = [
        {"scene_number": 1, "duration_seconds": 10, "narration": f"Today we're learning about {title}.",
         "slide_content": {"type": "title", "title": title, "subtitle": f"Standards: {', '.join(standards[:3])}"}},
    ]
    for i, q in enumerate(questions[:5], 2):
        scenes.append({
            "scene_number": i, "duration_seconds": 20,
            "narration": f"Let's look at this problem. {q.get('question_text', '')}. The answer is {q.get('answer', '')}.",
            "slide_content": {"type": "example", "title": f"Example {i-1}", "content": q.get("question_text", "")},
        })
    scenes.append({
        "scene_number": len(scenes) + 1, "duration_seconds": 10,
        "narration": "Great job today! Keep practicing and you'll master this topic.",
        "slide_content": {"type": "title", "title": "Great Work!", "subtitle": "Keep Learning"},
    })

    return {"title": title, "estimated_duration_seconds": sum(s["duration_seconds"] for s in scenes), "scenes": scenes}


def prepare_video(
    assignment_id: str,
    teacher_id: str,
    voice_id: str | None = None,
    use_my_voice: bool = False,
    target_duration: int = 240,
    theme: str = "modern_clean",
    subject_override: str | None = None,
    grade_override: str | None = None,
    topic_override: str | None = None,
) -> dict:
    """
    Phase 1 of video generation: load content, resolve voice/provider, build the
    pedagogy brief, and generate the script. Returns a JSON-serializable dict the
    render step consumes (or {"error": ...} on failure). Split from render+store
    so video generation runs as two sub-240s Inngest steps instead of one that
    trips the Azure ingress timeout.
    """
    log.info(f"[Video] Preparing script for assignment {assignment_id}")

    # Get assignment content + class info for grade/subject
    conn = get_connection()
    from psycopg2.extras import RealDictCursor
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT a.*, c.grade_level, c.subject
           FROM assignments a
           LEFT JOIN classes c ON a.class_id = c.class_id AND c.teacher_id=a.teacher_id
           WHERE a.assignment_id = %s AND a.teacher_id=%s AND (a.class_id IS NULL OR c.class_id IS NOT NULL)""",
        (assignment_id, teacher_id),
    )
    assignment = cur.fetchone()
    cur.close()
    conn.close()

    if not assignment:
        return {"error": "Assignment not found"}

    # Honor teacher's topic override from the planner refinement step.
    # This narrows the script to a specific angle (e.g. "Mars rovers" instead
    # of the broader assignment title "Solar System Phenomena Investigation").
    effective_title = topic_override.strip() if topic_override and topic_override.strip() else assignment["title"]
    content = {
        "title": effective_title,
        "questions": assignment["questions"] if isinstance(assignment["questions"], list) else [],
    }
    if topic_override and topic_override.strip() and topic_override.strip() != assignment["title"]:
        log.info(f"[Video] Topic override: '{topic_override}' (assignment title: '{assignment['title']}')")
    standards = assignment.get("standards_ids", []) or []

    # Derive grade and subject: overrides > class > defaults
    grade = grade_override or assignment.get("grade_level") or "4"
    subject = subject_override or assignment.get("subject") or "General"

    # Resolve voice and provider
    custom_voice = get_teacher_voice(teacher_id)
    if use_my_voice and custom_voice:
        voice_id = custom_voice
    if not voice_id:
        voice_id = DEFAULT_VOICE

    # Get teacher tier for provider routing
    conn2 = get_connection()
    cur2 = conn2.cursor()
    cur2.execute("SELECT tier FROM teachers WHERE teacher_id=%s", (teacher_id,))
    tier = cur2.fetchone()[0]
    cur2.close()
    conn2.close()

    tts_provider = get_provider_for_voice(voice_id, custom_voice, tier)
    if tts_provider == "elevenlabs" and tier not in ("premium", "max"):
        return {"error": "Premium voice requires a premium subscription."}

    # 1. Generate Pedagogy Brief for grade-band-appropriate video
    pedagogy_brief = None
    try:
        pedagogy_brief = generate_brief(
            work_order={
                "grade_level": grade,
                "subject": subject,
                "output_template_id": "video",
                "question_count": len(content.get("questions", [])),
                "difficulty_distribution": {},
            },
            curriculum_output={
                "standards": [{"code": s, "description": ""} for s in standards],
                "subject": subject,
                "grade_level": grade,
            },
            kb_chunks=None,
            class_intel_prompt=None,
        )
        if pedagogy_brief:
            log.info(
                f"[Video] Brief generated: pack={pedagogy_brief.get('_pack_id')}, "
                f"length={pedagogy_brief.get('video_spec', {}).get('length_min')}-"
                f"{pedagogy_brief.get('video_spec', {}).get('length_max')} min"
            )
    except Exception as e:
        log.warning(f"[Video] Brief generation failed (non-fatal): {e}")

    # 2. Generate script with brief constraints
    log.info(f"[Video] Script agent: grade={grade}, subject={subject}")
    script = run_video_script_agent(content, standards, grade, subject, target_duration, pedagogy_brief)

    return {
        "script": script,
        "voice_id": voice_id,
        "tts_provider": tts_provider,
        "theme": theme,
        "custom_voice": custom_voice,
        "error": None,
    }


def render_and_store_video(
    assignment_id: str,
    teacher_id: str,
    script: dict,
    voice_id: str,
    tts_provider: str,
    theme: str = "modern_clean",
    custom_voice: str | None = None,
) -> dict:
    """
    Phase 2 of video generation: per-scene TTS + slide render, ffmpeg assembly,
    thumbnail, upload, and DB persistence (videos row → status='complete').

    Kept as one unit because the per-scene audio/image artifacts are local temp
    files that wouldn't survive between separate Inngest step invocations. With
    the script already built upstream, this stays under the 240s ingress limit
    for typical-length videos.
    """
    log.info(f"[Video] Rendering + assembling for assignment {assignment_id}")
    scenes = script.get("scenes", [])

    # 2. TTS + Slides for each scene
    total_chars = 0
    assembled_scenes = []

    for scene in scenes:
        narration = scene.get("narration", "")
        total_chars += len(narration)

        # TTS (provider-routed)
        audio_path = synthesize_speech(narration, voice_id, teacher_id, provider=tts_provider) if narration else None

        # Render slide
        image_path = render_slide(scene, theme)

        assembled_scenes.append({
            "image_path": image_path,
            "audio_path": audio_path,
            "duration": scene.get("duration_seconds", 10),
        })

    # 3. Assemble video
    video_path = assemble_video(assembled_scenes)

    if not video_path:
        return {"error": "Video assembly failed", "script": script}

    # 4. Generate thumbnail
    thumb_path = generate_thumbnail(video_path)

    # 5. Upload to MinIO
    video_url = None
    thumb_url = None
    try:
        vid_key = f"private/{teacher_id}/videos/{uuid4()}.mp4"
        storage.put_file("lulia-generated", vid_key, video_path, content_type="video/mp4")
        video_url = vid_key

        if thumb_path:
            thumb_key = f"private/{teacher_id}/videos/{uuid4()}.jpg"
            storage.put_file("lulia-generated", thumb_key, thumb_path, content_type="image/jpeg")
            thumb_url = thumb_key
    except Exception as e:
        log.warning(f"Video upload failed: {e}")

    # 6. Store in DB
    video_id = str(uuid4())
    transcript = " ".join(s.get("narration", "") for s in scenes)
    duration = sum(s.get("duration", 0) for s in assembled_scenes)
    cost_per_char = 0.000016 if tts_provider == "polly" else 0.00003
    cost_estimate = total_chars * cost_per_char

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO videos
               (video_id, assignment_id, teacher_id, title, duration_seconds,
                file_url, thumbnail_url, script_json, transcript_text,
                voice_used, theme_used, status, character_count, cost_estimate)
               VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, 'complete', %s, %s)""",
            (video_id, assignment_id, teacher_id, script.get("title", ""), duration,
             video_url, thumb_url, Json(script), transcript,
             voice_id, theme, total_chars, cost_estimate),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.error(f"Failed to store video: {e}")
    finally:
        cur.close()
        conn.close()

    # Cleanup temp files
    for s in assembled_scenes:
        for p in [s.get("image_path"), s.get("audio_path")]:
            if p:
                try:
                    os.unlink(p)
                except Exception:
                    pass
    try:
        os.unlink(video_path)
    except Exception:
        pass

    return {
        "video_id": video_id,
        "title": script.get("title", ""),
        "duration_seconds": duration,
        "scenes": len(scenes),
        "character_count": total_chars,
        "cost_estimate": round(cost_estimate, 4),
        "tts_provider": tts_provider,
        "voice_was_cloned": bool(custom_voice and voice_id == custom_voice),
        "file_url": video_url,
        "thumbnail_url": thumb_url,
        "status": "complete",
    }


def generate_video(
    assignment_id: str,
    teacher_id: str,
    voice_id: str | None = None,
    use_my_voice: bool = False,
    target_duration: int = 240,
    theme: str = "modern_clean",
    subject_override: str | None = None,
    grade_override: str | None = None,
    topic_override: str | None = None,
) -> dict:
    """Full synchronous pipeline (prepare → render+store). Inngest runs the two
    phases as separate steps; this wrapper preserves the single-call API for any
    direct/sync callers."""
    prep = prepare_video(
        assignment_id, teacher_id, voice_id, use_my_voice, target_duration,
        theme, subject_override, grade_override, topic_override,
    )
    if prep.get("error"):
        return prep
    return render_and_store_video(
        assignment_id, teacher_id, prep["script"], prep["voice_id"],
        prep["tts_provider"], prep["theme"], prep.get("custom_voice"),
    )
