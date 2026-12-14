"""
Short Clips — Veo 3 Fast generation with dual-bucket credit charging.

Endpoints:
  GET  /clips/cost?duration_sec=X  — preview credit cost + balance impact
  GET  /clips/balance              — current credit breakdown
  POST /clips/generate             — atomic charge + generate (refunds on failure)
  GET  /clips                      — list teacher's previously generated clips
"""
import logging
import os
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel

from src.lms_agents.config.pricing import (
    CLIP_CREDITS_PER_SECOND,
    CLIP_PREVIEW_IMAGES,
    CLIP_FREE_PREVIEWS_PER_MONTH,
    CLIP_PREVIEW_CREDITS,
    TIERS,
)
from src.lms_agents.tools.credit_manager import (
    debit_credits,
    get_balance_breakdown,
    refund_credits,
)
from src.lms_agents.tools.veo_generator import generate_clip, estimate_cost_usd
from src.lms_agents.tools.imagen_generator import generate_previews
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403

log = logging.getLogger(__name__)

router = APIRouter(prefix="/clips", tags=["Short Clips"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _assert_class_owner(class_id: str | None, teacher_id: str, conn) -> None:
    if not class_id:
        return
    cur = conn.cursor()
    cur.execute("SELECT teacher_id FROM classes WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="class not found")
    assert_owner_or_403(teacher_id, row[0])


def _warning_band(duration_sec: int) -> dict:
    """Return the UX warning band for a given duration."""
    if duration_sec <= 15:
        return {"level": "green", "label": "Perfect for hooks and intros."}
    if duration_sec <= 45:
        return {"level": "green", "label": "The sweet spot for concept demos."}
    if duration_sec <= 90:
        return {"level": "yellow", "label": "Uses a significant chunk of your credits."}
    return {
        "level": "red",
        "label": "Long clip — uses a large portion of your credits. Confirm before generating.",
        "require_confirm": True,
    }


@router.get("/cost")
async def cost_preview(
    duration_sec: int = Query(..., ge=1, le=300),
    teacher_id: str = Depends(require_teacher),
):
    """
    Preview what a clip of this duration will cost the teacher.
    Used by the pre-generation modal to show credit math before they commit.
    """
    credits_needed = duration_sec * CLIP_CREDITS_PER_SECOND
    b = get_balance_breakdown(teacher_id)
    sufficient = b["total"] >= credits_needed

    # Simulate spend order (monthly first, then purchased) for the after-balance display
    monthly_used = min(credits_needed, b["monthly"]) if sufficient else 0
    purchased_used = credits_needed - monthly_used if sufficient else 0
    after_monthly = b["monthly"] - monthly_used if sufficient else b["monthly"]
    after_purchased = b["purchased"] - purchased_used if sufficient else b["purchased"]

    return {
        "duration_sec": duration_sec,
        "credits_needed": credits_needed,
        "rate_per_sec": CLIP_CREDITS_PER_SECOND,
        "balance": {
            "monthly": b["monthly"],
            "purchased": b["purchased"],
            "total": b["total"],
        },
        "after": {
            "monthly": after_monthly,
            "purchased": after_purchased,
            "total": after_monthly + after_purchased,
        } if sufficient else None,
        "sufficient": sufficient,
        "warning": _warning_band(duration_sec),
        "est_cost_usd": round(estimate_cost_usd(duration_sec), 2),  # internal viz, not shown to teacher
    }


@router.get("/balance")
async def clip_balance(teacher_id: str = Depends(require_teacher)):
    """Current dual-bucket balance — for the Clips tab header chip."""
    b = get_balance_breakdown(teacher_id)
    return {
        "monthly": b["monthly"],
        "purchased": b["purchased"],
        "total": b["total"],
        "rate_per_sec": CLIP_CREDITS_PER_SECOND,
        "max_seconds_affordable": b["total"] // CLIP_CREDITS_PER_SECOND,
    }


class PreviewRequest(BaseModel):
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    prompt: str


@router.get("/preview/quota")
async def preview_quota(
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    How many free preview sets the teacher has left this month.
    UI uses this to show "4 free previews remaining" before the generator.
    """
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(clip_previews_used_this_month, 0), tier FROM teachers WHERE teacher_id = %s",
        (teacher_id,),
    )
    row = cur.fetchone()
    cur.close()
    used = row[0] if row else 0
    tier = row[1] if row else "free"
    free_remaining = max(0, CLIP_FREE_PREVIEWS_PER_MONTH - used)
    return {
        "tier": tier,
        "tier_eligible": tier in ("plus", "premium", "max"),
        "free_total": CLIP_FREE_PREVIEWS_PER_MONTH,
        "free_used": used,
        "free_remaining": free_remaining,
        "charge_after_free": CLIP_PREVIEW_CREDITS,
        "images_per_preview": CLIP_PREVIEW_IMAGES,
    }


@router.post("/preview")
async def preview(
    req: PreviewRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    Generate preview thumbnails from a prompt. First 6/month are free on
    Plus+; after that, charges CLIP_PREVIEW_CREDITS credits per set.
    """
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        """SELECT tier, COALESCE(clip_previews_used_this_month, 0) AS previews_used
           FROM teachers WHERE teacher_id = %s FOR UPDATE""",
        (teacher_id,),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return JSONResponse({"error": "Teacher not found"}, status_code=404)

    tier = row["tier"] or "free"
    previews_used = row["previews_used"] or 0

    if tier in ("free", "basic"):
        cur.close()
        return JSONResponse({
            "error": "Short Clip previews are available on Plus tier and above.",
            "tier_required": "plus",
            "current_tier": tier,
        }, status_code=402)

    within_free = previews_used < CLIP_FREE_PREVIEWS_PER_MONTH
    charged_credits = 0

    if within_free:
        # Increment counter, don't charge credits
        cur.execute(
            """UPDATE teachers SET clip_previews_used_this_month = clip_previews_used_this_month + 1
               WHERE teacher_id = %s""",
            (teacher_id,),
        )
        conn.commit()
    else:
        # Use this transaction, which already holds the teacher row lock.
        with conn.cursor() as ledger:
            charge = debit_credits(ledger, teacher_id, CLIP_PREVIEW_CREDITS, "clip_preview", "",
                                   f"Clip preview set ({CLIP_PREVIEW_IMAGES} images)")
        if not charge["success"]:
            cur.close()
            return JSONResponse({
                "error": charge.get("error", "Credit charge failed"),
                **charge,
            }, status_code=402)
        charged_credits = CLIP_PREVIEW_CREDITS
        conn.commit()

    cur.close()

    # Generate previews via Imagen
    result = generate_previews(req.prompt, count=CLIP_PREVIEW_IMAGES)
    if not result.get("success"):
        # Refund/rollback on failure
        if within_free:
            conn2 = get_connection_local()
            cur2 = conn2.cursor()
            cur2.execute(
                "UPDATE teachers SET clip_previews_used_this_month = GREATEST(0, clip_previews_used_this_month - 1) WHERE teacher_id = %s",
                (teacher_id,),
            )
            conn2.commit()
            cur2.close()
            conn2.close()
        else:
            refund_credits(teacher_id, charge["transaction_id"], reason="Clip preview generation failed")
        return JSONResponse({
            "error": "Preview generation failed. No credits charged.",
            "details": result.get("error"),
        }, status_code=502)

    return {
        "images": result["images"],
        "within_free_allowance": within_free,
        "credits_charged": charged_credits,
        "previews_used_this_month": previews_used + 1,
        "free_remaining": max(0, CLIP_FREE_PREVIEWS_PER_MONTH - (previews_used + 1)),
    }


def get_connection_local():
    """Small helper for the preview-failure rollback path (uses shared pool)."""
    return _pool_get_connection()


class GenerateClipRequest(BaseModel):
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    class_id: Optional[str] = None
    prompt: str
    duration_sec: int
    aspect_ratio: str = "16:9"
    topic_label: Optional[str] = None  # Optional metadata for filing/search
    reference_image_uri: Optional[str] = None  # From preview selection — Veo uses as style anchor


@router.post("/generate")
async def generate(
    req: GenerateClipRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    Generate a short clip. Charges credits atomically BEFORE calling Veo.
    If Veo fails, credits are refunded.
    """
    req.teacher_id = teacher_id
    _assert_class_owner(req.class_id, teacher_id, conn)
    if req.duration_sec < 1 or req.duration_sec > 300:
        return JSONResponse({"error": "duration_sec must be 1-300"}, status_code=400)

    # Gate by tier — Free/Basic can't generate clips
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT tier FROM teachers WHERE teacher_id = %s", (req.teacher_id,))
    row = cur.fetchone()
    tier = row["tier"] if row else "free"
    if tier in ("free", "basic"):
        cur.close()
        return JSONResponse({
            "error": "Short Clips are available on Plus tier and above.",
            "tier_required": "plus",
            "current_tier": tier,
        }, status_code=402)

    # Charge credits atomically
    clip_id = str(uuid4())
    credits_charged = req.duration_sec * CLIP_CREDITS_PER_SECOND
    with conn.cursor() as ledger:
        charge = debit_credits(ledger, teacher_id, credits_charged, "short_clip", clip_id,
                               f"Short clip generation ({req.duration_sec} sec)")
    if not charge["success"]:
        cur.close()
        return JSONResponse({"error": charge.get("error", "Credit charge failed"), **charge}, status_code=402)

    # Commit the charge and the owned placeholder together.
    cur.execute(
        """INSERT INTO short_clips
           (clip_id, teacher_id, class_id, prompt, topic_label, duration_sec,
            aspect_ratio, credits_charged, status)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'generating')""",
        (
            clip_id, req.teacher_id, req.class_id, req.prompt, req.topic_label,
            req.duration_sec, req.aspect_ratio, credits_charged,
        ),
    )
    conn.commit()
    cur.close()

    # Fire Inngest event — Veo generation runs as a retryable background step.
    # If Veo permanently fails, on_failure handler refunds credits + marks row failed.
    import inngest as _inngest
    from src.lms_agents.inngest.client import inngest_client

    try:
        await inngest_client.send(_inngest.Event(
            name="clip/generation.requested",
            data={"clip_id": clip_id, "teacher_id": teacher_id, "class_id": req.class_id, "prompt": req.prompt,
                  "duration_sec": req.duration_sec, "aspect_ratio": req.aspect_ratio,
                  "reference_image_uri": req.reference_image_uri},
        ))
    except Exception:
        from src.lms_agents.inngest.functions.clip_generation import fail_clip
        fail_clip(teacher_id, clip_id)
        raise HTTPException(503, "Could not queue the clip.") from None

    return {
        "clip_id": clip_id,
        "status": "generating",
        "credits_charged": credits_charged,
        "balance_after": charge["balance_after"],
    }


@router.get("")
async def list_clips(
    class_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List the teacher's generated clips, most recent first."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    if class_id:
        cur.execute(
            """SELECT clip_id, class_id, prompt, topic_label, duration_sec,
                      primary_uri, segments, credits_charged, created_at
               FROM short_clips WHERE teacher_id = %s AND class_id = %s::uuid
               ORDER BY created_at DESC LIMIT %s""",
            (teacher_id, class_id, limit),
        )
    else:
        cur.execute(
            """SELECT clip_id, class_id, prompt, topic_label, duration_sec,
                      primary_uri, segments, credits_charged, created_at
               FROM short_clips WHERE teacher_id = %s
               ORDER BY created_at DESC LIMIT %s""",
            (teacher_id, limit),
        )
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return {"clips": rows, "total": len(rows)}
