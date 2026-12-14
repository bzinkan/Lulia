"""Video routes — generate, list, retrieve, delete + Video Library endpoints."""
import os
import tempfile
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

from src.lms_agents.crews.video_crew import generate_video
from src.lms_agents.tools.tts_generator import list_voices
from src.lms_agents.tools.voice_cloning import clone_voice_from_sample, delete_cloned_voice, get_teacher_voice
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403
from src.lms_agents.tools import storage
from src.lms_agents.tools import private_files

router = APIRouter(prefix="/videos", tags=["Videos"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


class GenerateVideoRequest(BaseModel):
    assignment_id: str
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    voice_id: Optional[str] = None
    use_my_voice: bool = False
    target_duration: int = 240
    theme: str = "modern_clean"


@router.post("/generate")
async def create_video(
    req: GenerateVideoRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Generate a video from an assignment. Routes to Polly (default) or ElevenLabs (premium)."""
    from src.lms_agents.tools.tts_generator import get_provider_for_voice
    from src.lms_agents.tools.voice_cloning import get_teacher_voice

    req.teacher_id = teacher_id
    class_id = _assert_assignment_owner(req.assignment_id, teacher_id, conn, for_generation=True)

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT tier FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))
    tier = cur.fetchone()["tier"]
    cur.close()

    # Check if voice requires premium
    voice = req.voice_id or "Joanna"
    custom_voice = get_teacher_voice(teacher_id)
    provider = get_provider_for_voice(voice, custom_voice, tier)

    if provider == "elevenlabs" and tier not in ("premium", "max"):
        return JSONResponse(
            {"error": "Premium voice requires a premium subscription. Upgrade to use ElevenLabs voices and voice cloning.",
             "upgrade_required": True},
            status_code=402,
        )

    # Fire Inngest event — video generation runs as a retryable background step.
    # generate_video() handles the full pipeline + DB persistence internally.
    import inngest as _inngest
    from src.lms_agents.inngest.client import inngest_client

    await inngest_client.send(
        _inngest.Event(
            name="video/generation.requested",
            data={
                "assignment_id": req.assignment_id,
                "teacher_id": teacher_id,
                "class_id": class_id,
                "voice_id": req.voice_id,
                "use_my_voice": req.use_my_voice,
                "target_duration": req.target_duration,
                "theme": req.theme,
            },
        )
    )

    return {"status": "generating", "message": "Video generation started"}


@router.get("/voices")
async def available_voices(teacher_id: str = Depends(require_teacher)):
    """List available voices grouped by tier (standard=Polly, premium=ElevenLabs)."""
    custom = get_teacher_voice(teacher_id)
    voices = list_voices(teacher_id=teacher_id, custom_voice_id=custom)
    return {"voices": voices, "default_voice": "Joanna"}


# ---------------------------------------------------------------------------
# IMPORTANT: the /library, /upload/presign, /upload/complete routes must be
# declared BEFORE /{video_id} so FastAPI matches the literal paths first.
# Otherwise "/library" is interpreted as a video_id UUID and fails validation.
# ---------------------------------------------------------------------------

_LIBRARY_BUCKET = "lulia-generated"


def _assert_class_owner(class_id: str | UUID | None, teacher_id: str, conn) -> None:
    """Ensure the authenticated teacher owns the class before class-scoped media work."""
    if not class_id:
        return
    cur = conn.cursor()
    cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s::uuid", (str(class_id),))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="class not found")
    assert_owner_or_403(teacher_id, row[0])


def _assert_assignment_owner(assignment_id: str, teacher_id: str, conn, *, for_generation=False) -> str | None:
    cur = conn.cursor()
    cur.execute("""SELECT teacher_id, class_id::text, status FROM assignments
                   WHERE assignment_id=%s AND teacher_id=%s""", (assignment_id, teacher_id))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="assignment not found")
    assert_owner_or_403(teacher_id, row[0])
    _assert_class_owner(row[1], teacher_id, conn)
    if for_generation and row[2] not in {"complete", "completed", "ready"}:
        raise HTTPException(409, "The assignment is not ready for video generation.")
    return row[1]


def _assert_video_access(row: dict, teacher_id: str, conn, *, write: bool = False) -> None:
    """Read access permits public/class visibility; writes require owner."""
    if write:
        assert_owner_or_403(teacher_id, row["teacher_id"])
        return
    scope = row.get("scope") or "teacher"
    if scope == "public" and row.get("status") in ("ready", "complete"):
        return
    if str(row.get("teacher_id")) == str(teacher_id):
        return
    assert_owner_or_403(teacher_id, row.get("teacher_id"))


@router.get("/library", dependencies=[Depends(private_files.file_session)])
async def browse_library(
    class_id: Optional[str] = Query(None),
    grade_band: Optional[str] = Query(None),
    subject: Optional[str] = Query(None),
    domain: Optional[str] = Query(None),
    source_lane: Optional[str] = Query(None),
    standard_code: Optional[str] = Query(None),
    duration_max: Optional[int] = Query(None),
    video_kind: Optional[str] = Query(None, regex=r"^(short_clip|explainer_video)$"),
    limit: int = Query(48, le=200),
    offset: int = Query(0),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Browse the class-scoped video library.

    Visibility rule:
      - scope='public'  → everyone
      - scope='teacher' → only the uploading teacher
      - scope='class'   → teachers of that class_id
    """
    _assert_class_owner(class_id, teacher_id, conn)
    cur = conn.cursor(cursor_factory=RealDictCursor)

    sql = """
        SELECT DISTINCT v.video_id, v.title, v.duration_seconds, v.thumbnail_url,
                        v.file_url, v.hosting_type, v.youtube_video_id, v.external_url,
                        v.grade_level, v.subject, v.domain, v.grade_bands,
                        v.reading_level, v.source_lane, v.scope, v.attribution,
                        v.license, v.video_kind, v.created_at
        FROM videos v
    """
    wheres = [
        "(v.scope = 'public' OR (v.scope = 'teacher' AND v.teacher_id = %s::uuid)"
        " OR (v.scope = 'class' AND v.class_id = %s::uuid AND v.teacher_id = %s::uuid))"
    ]
    params: list = [teacher_id, class_id, teacher_id]
    wheres.append("COALESCE(v.status, 'ready') IN ('ready', 'complete')")

    if grade_band:
        wheres.append("%s = ANY(v.grade_bands)")
        params.append(grade_band)
    if subject:
        wheres.append("v.subject = %s")
        params.append(subject)
    if domain:
        wheres.append("v.domain ILIKE %s")
        params.append(f"%{domain}%")
    if source_lane:
        wheres.append("v.source_lane = %s")
        params.append(source_lane)
    if duration_max:
        wheres.append("(v.duration_seconds IS NULL OR v.duration_seconds <= %s)")
        params.append(duration_max)
    if video_kind:
        wheres.append("v.video_kind = %s")
        params.append(video_kind)

    if standard_code:
        sql += """
            JOIN video_standards vs ON vs.video_id = v.video_id
            JOIN standards s ON s.standard_id = vs.standard_id
        """
        wheres.append("s.code = %s")
        params.append(standard_code)

    sql += " WHERE " + " AND ".join(wheres)
    sql += " ORDER BY v.created_at DESC LIMIT %s OFFSET %s"
    params.extend([limit, offset])

    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()

    return {"videos": [private_files.video_links(r) for r in rows], "limit": limit, "offset": offset}


class PresignUploadRequest(BaseModel):
    filename: str
    content_type: str = "video/mp4"
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    class_id: Optional[str] = None
    title: Optional[str] = None
    video_kind: Optional[str] = None         # 'short_clip' | 'explainer_video'
    source_lane: Optional[str] = None        # 'teacher_upload' (default) | 'lulia_signature' (admin)
    scope: Optional[str] = None              # 'teacher' (default) | 'class' | 'public'


@router.post("/upload/presign")
async def upload_presign(
    req: PresignUploadRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create a videos row in 'uploading' state and return a presigned PUT URL."""
    req.teacher_id = teacher_id
    _assert_class_owner(req.class_id, teacher_id, conn)
    allowed_types = {"video/mp4", "video/quicktime", "video/webm", "video/x-matroska"}
    if req.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"content_type must be one of {allowed_types}")

    # Validate video_kind if provided
    if req.video_kind and req.video_kind not in ("short_clip", "explainer_video"):
        raise HTTPException(status_code=400, detail="video_kind must be 'short_clip' or 'explainer_video'")

    # Validate scope/source_lane
    scope = req.scope or "teacher"
    if scope not in ("teacher", "class", "public"):
        raise HTTPException(status_code=400, detail="scope must be 'teacher', 'class', or 'public'")
    if scope == "public":
        raise HTTPException(status_code=403, detail="public video sharing requires admin review")
    source_lane = req.source_lane or "teacher_upload"
    if source_lane not in ("teacher_upload", "lulia_signature", "oer_public_domain", "generated"):
        raise HTTPException(status_code=400, detail="invalid source_lane")
    if source_lane == "lulia_signature":
        raise HTTPException(status_code=403, detail="lulia_signature videos require admin access")

    video_id = str(uuid4())
    s3_key = f"private/{teacher_id}/videos/{video_id}.mp4"
    try:
        presigned = storage.presigned_put(_LIBRARY_BUCKET, s3_key, content_type=req.content_type, expires=3600)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to presign: {e}")

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO videos
            (video_id, teacher_id, class_id, title, file_url,
             status, hosting_type, source_lane, scope, video_kind)
           VALUES (%s::uuid, %s::uuid, %s, %s, %s,
                   'uploading', 'self_hosted', %s, %s, %s)""",
        (video_id, req.teacher_id, req.class_id, req.title or req.filename, s3_key,
         source_lane, scope, req.video_kind),
    )
    conn.commit()
    cur.close()

    return {
        "video_id": video_id,
        "s3_key": s3_key,
        "upload_url": presigned["url"],
        # Headers the browser MUST send verbatim on its PUT. For S3 this is just
        # Content-Type; for Azure Block Blob it also includes x-ms-blob-type.
        "upload_headers": presigned["headers"],
        "content_type": req.content_type,
        "expires_in": 3600,
    }


class CompleteUploadRequest(BaseModel):
    video_id: str


@router.post("/upload/complete")
async def upload_complete(
    req: CompleteUploadRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Mark an upload complete and fire the Inngest post-processing pipeline."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT video_id, teacher_id, file_url, status, class_id::text FROM videos
           WHERE video_id = %s::uuid AND teacher_id=%s""",
        (req.video_id, teacher_id),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(status_code=404, detail="video not found")
    assert_owner_or_403(teacher_id, row["teacher_id"])

    _assert_class_owner(row["class_id"], teacher_id, conn)
    if row["file_url"] != f"private/{teacher_id}/videos/{row['video_id']}.mp4" or row["status"] != "uploading":
        raise HTTPException(409, "No matching pending upload.")
    if not storage.exists(_LIBRARY_BUCKET, row["file_url"]):
        cur.close()
        raise HTTPException(status_code=400, detail="Uploaded object not found — upload incomplete")

    cur.execute(
        """UPDATE videos SET status = 'processing' WHERE video_id = %s::uuid
           AND teacher_id=%s AND status='uploading' AND file_url=%s""",
        (req.video_id, teacher_id, row["file_url"]),
    )
    if cur.rowcount != 1:
        raise HTTPException(409, "Upload already submitted.")
    conn.commit()
    cur.close()

    try:
        import inngest
        from src.lms_agents.inngest.client import inngest_client
        await inngest_client.send(
            inngest.Event(
                name="video/upload.completed",
                data={"video_id": str(row["video_id"]), "teacher_id": teacher_id, "class_id": row["class_id"],
                      "s3_key": row["file_url"]},
            )
        )
    except Exception:
        with conn, conn.cursor() as retry:
            retry.execute("""UPDATE videos SET status='uploading' WHERE video_id=%s AND teacher_id=%s
                             AND status='processing'""", (req.video_id, teacher_id))
        raise HTTPException(503, "Could not queue the upload.") from None

    return {"video_id": req.video_id, "status": "processing"}


@router.get("/{video_id}", dependencies=[Depends(private_files.file_session)])
async def get_video(
    video_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Get video metadata."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM videos WHERE video_id = %s", (str(video_id),))
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Video not found"}, status_code=404)
    _assert_video_access(dict(row), teacher_id, conn)
    if str(row["teacher_id"]) != str(teacher_id):
        row = {k: row.get(k) for k in ("video_id", "title", "duration_seconds", "thumbnail_url",
               "file_url", "hosting_type", "youtube_video_id", "external_url", "subject", "grade_level",
               "source_lane", "scope", "attribution", "license", "video_kind")}
    return private_files.video_links(row)


@router.get("", dependencies=[Depends(private_files.file_session)])
async def list_videos(
    assignment_id: Optional[str] = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List videos."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    conditions = ["teacher_id = %s::uuid"]
    params = [teacher_id]
    if assignment_id:
        _assert_assignment_owner(assignment_id, teacher_id, conn)
        conditions.append("assignment_id = %s::uuid")
        params.append(assignment_id)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.append(50)
    cur.execute(f"SELECT * FROM videos {where} ORDER BY created_at DESC LIMIT %s", params)
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"videos": [private_files.video_links(r) for r in rows]}


@router.delete("/{video_id}")
async def delete_video(
    video_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Delete a video."""
    cur = conn.cursor()
    cur.execute("DELETE FROM videos WHERE video_id = %s AND teacher_id = %s::uuid", (str(video_id), teacher_id))
    if cur.rowcount == 0:
        cur.close()
        return JSONResponse({"error": "Video not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"status": "deleted"}


# --- Voice Cloning ---

@router.post("/voice-clone")
async def clone_voice(
    file: UploadFile = File(...),
    voice_name: str = Form("My Teaching Voice"),
    teacher_id: str = Depends(require_teacher),
):
    """Upload audio sample to clone teacher's voice (premium feature)."""
    content = await file.read()
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    result = clone_voice_from_sample(teacher_id, tmp_path, voice_name)
    os.unlink(tmp_path)

    if "error" in result:
        return JSONResponse({"error": result["error"]}, status_code=400)
    return result


@router.delete("/voice-clone")
async def remove_cloned_voice(teacher_id: str = Depends(require_teacher)):
    """Remove teacher's cloned voice."""
    delete_cloned_voice(teacher_id)
    return {"status": "deleted"}


class PatchVideoRequest(BaseModel):
    title: Optional[str] = None
    grade_level: Optional[str] = None
    subject: Optional[str] = None
    domain: Optional[str] = None
    grade_bands: Optional[list[str]] = None


@router.patch("/{video_id}")
async def patch_video(
    video_id: UUID,
    req: PatchVideoRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Teacher-override classification. Never overwritten by Haiku reclassification."""
    updates: dict = {}
    if req.title is not None:
        updates["title"] = req.title
    if req.grade_level is not None:
        updates["grade_level"] = req.grade_level
    if req.subject is not None:
        updates["subject"] = req.subject
    if req.domain is not None:
        updates["domain"] = req.domain
    if req.grade_bands is not None:
        updates["grade_bands"] = req.grade_bands
    if not updates:
        return {"status": "no_changes"}

    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT teacher_id FROM videos WHERE video_id = %s::uuid", (str(video_id),))
    row = cur.fetchone()
    cur.close()
    if not row:
        return JSONResponse({"error": "Video not found"}, status_code=404)
    assert_owner_or_403(teacher_id, row["teacher_id"])

    set_parts = ", ".join(f"{k} = %s" for k in updates)
    params = list(updates.values()) + [str(video_id)]

    cur = conn.cursor()
    cur.execute(f"UPDATE videos SET {set_parts} WHERE video_id = %s::uuid", params)
    conn.commit()
    cur.close()
    return {"status": "updated", "fields": list(updates.keys())}


class ShareVideoRequest(BaseModel):
    scope: str  # 'teacher' | 'class' | 'public'
    owns_rights: bool = False


@router.post("/{video_id}/share")
async def share_video(
    video_id: UUID,
    req: ShareVideoRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Change a video's visibility scope. Owner-only. Going public (community)
    requires the rights affirmation (esp. important for uploaded videos) and a
    finished video; moderation is post-hoc via content_flags — consistent with
    assignment community sharing."""
    if req.scope not in {"teacher", "class", "public"}:
        raise HTTPException(status_code=400, detail="scope must be teacher|class|public")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT teacher_id, status, title, transcript_text FROM videos WHERE video_id = %s::uuid",
        (str(video_id),),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return JSONResponse({"error": "Video not found"}, status_code=404)
    if str(row["teacher_id"]) != str(teacher_id):
        cur.close()
        return JSONResponse({"error": "You do not have access to this resource"}, status_code=403)
    if req.scope == "public":
        if not req.owns_rights:
            cur.close()
            return JSONResponse(
                {"error": "You must affirm you created this or have the right to share it."},
                status_code=400,
            )
        if row.get("status") not in ("ready", "complete"):
            cur.close()
            return JSONResponse({"error": "Only a finished video can be shared."}, status_code=400)
        # Safety gate on the transcript before it reaches the community.
        from src.lms_agents.tools.content_moderation import moderate_content, flag_for_review
        verdict = moderate_content(
            row.get("title", ""),
            f"{row.get('title', '')}\n{row.get('transcript_text') or ''}",
            content_type="video",
        )
        if verdict["action"] == "block":
            cur.close()
            return JSONResponse(
                {"error": f"This video can't be shared to the community: {verdict['reason']}", "moderation": verdict},
                status_code=400,
            )
        if verdict["action"] == "review":
            flag_for_review(conn, "video", str(video_id), teacher_id, verdict["reason"])
            conn.commit()
            cur.close()
            return JSONResponse(
                {"status": "pending_review",
                 "message": "Submitted for review — it appears in the community once approved.",
                 "moderation": verdict},
                status_code=202,
            )
    cur.execute("UPDATE videos SET scope = %s WHERE video_id = %s::uuid", (req.scope, str(video_id)))
    conn.commit()
    cur.close()
    return {"video_id": str(video_id), "scope": req.scope}
