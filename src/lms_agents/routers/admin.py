"""
Super Admin API — overview, teachers, activity, errors, costs, health, audit.
All routes require X-Admin-Token header from an authenticated super admin.
"""
import hmac
import os
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools.admin_auth import (
    require_admin, is_super_admin, create_admin_session, log_admin_action,
)
from src.lms_agents.tools.account_access import forget as forget_account
from src.lms_agents.tools.admin_metrics import cost_summary, error_groups, teachers_only, today_snapshot
from src.lms_agents.tools.auth import decode_token
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.rate_limit import limiter
from src.lms_agents.tools.runtime_config import admin_password_login_enabled, google_signin_configured
from src.lms_agents.tools.signup_access import can_administer
from src.lms_agents.tools import storage
from src.lms_agents.tools import browser_pilot_costs
from src.lms_agents.tools.google_integration_sync import transaction

router = APIRouter(prefix="/admin", tags=["Admin"])


# --- Login (no admin token required) ---

class AdminLoginRequest(BaseModel):
    email: str
    password: str


# A week-old session should not open the admin console: sign in with Google again.
ADMIN_SIGNIN_MAX_AGE_SECONDS = 12 * 60 * 60


@router.post("/login")
@limiter.limit("5/minute")
async def admin_login(request: Request, req: AdminLoginRequest):
    """Password sign-in, for local runs and for production before Google is set up."""
    if not admin_password_login_enabled():
        return JSONResponse({"error": "Please use Continue with Google"}, status_code=403)
    email = req.email.strip().lower()
    admin_pw = os.environ.get("ADMIN_PASSWORD", "admin")
    good_password = hmac.compare_digest(req.password.encode(), admin_pw.encode())
    # One answer for a wrong address and a wrong password, so neither can be probed.
    if not (is_super_admin(email) and good_password):
        return JSONResponse({"error": "Invalid credentials"}, status_code=401)
    token = create_admin_session(email)
    log_admin_action(email, "admin_login", metadata={"method": "password"})
    return {"token": token, "email": email}


@router.post("/session")
@limiter.limit("20/minute")
async def admin_session(request: Request, authorization: Optional[str] = Header(None)):
    """Open the admin console for a super admin who just signed in with Google."""
    bearer = (authorization or "")
    claims = decode_token(bearer[7:]) if bearer.lower().startswith("bearer ") else None
    if not claims or not claims.get("sub"):
        return JSONResponse({"error": "sign_in_required"}, status_code=401)
    if claims.get("idp") != "google" or time.time() - int(claims.get("iat") or 0) > ADMIN_SIGNIN_MAX_AGE_SECONDS:
        return JSONResponse({"error": "sign_in_required"}, status_code=401)
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            "SELECT email, google_sub, google_hd, account_status FROM teachers WHERE teacher_id = %s::uuid",
            (str(claims["sub"]),),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not row or row["account_status"] != "active" or not row["google_sub"] \
            or not can_administer(row["email"], row["google_sub"], row["google_hd"]):
        return JSONResponse({"error": "not_an_admin"}, status_code=403)
    token = create_admin_session(row["email"])
    log_admin_action(row["email"], "admin_login", metadata={"method": "google"})
    return {"token": token, "email": row["email"]}


# --- Today ---

@router.get("/today")
async def today(session=Depends(require_admin)):
    """What a solo founder needs to see first."""
    conn = get_connection()
    try:
        return today_snapshot(conn)
    finally:
        conn.close()


# --- Overview ---

@router.get("/overview")
async def overview(session=Depends(require_admin)):
    """Dashboard stats for admin overview."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    stats = {}
    # Teachers
    cur.execute("SELECT COUNT(*) as total FROM teachers")
    stats["total_teachers"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM teachers WHERE created_at > NOW() - INTERVAL '7 days'")
    stats["active_teachers_7d"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM teachers WHERE created_at > NOW() - INTERVAL '30 days'")
    stats["active_teachers_30d"] = cur.fetchone()["total"]

    # Generations
    cur.execute("SELECT COUNT(*) as total FROM assignments WHERE created_at > NOW() - INTERVAL '1 day'")
    stats["generations_today"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM assignments WHERE created_at > NOW() - INTERVAL '7 days'")
    stats["generations_this_week"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM assignments")
    stats["generations_total"] = cur.fetchone()["total"]

    # Plans
    cur.execute("SELECT COUNT(*) as total FROM lesson_plans WHERE created_at > NOW() - INTERVAL '7 days'")
    stats["plans_this_week"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM lesson_plans")
    stats["plans_total"] = cur.fetchone()["total"]

    # Errors
    cur.execute("SELECT COUNT(*) as total FROM system_errors WHERE created_at > NOW() - INTERVAL '1 day'")
    stats["errors_24h"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM system_errors WHERE created_at > NOW() - INTERVAL '7 days'")
    stats["errors_7d"] = cur.fetchone()["total"]

    # KB
    cur.execute("SELECT COUNT(*) as total FROM knowledge_sources")
    stats["kb_sources_total"] = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) as total FROM knowledge_chunks")
    stats["kb_chunks_total"] = cur.fetchone()["total"]

    stats["revenue_mtd"] = 0  # Placeholder until Phase 15
    cur.close()
    conn.close()
    return stats


# --- Teachers ---

# Each order ends on the newest teacher and then the id, so ties (most teachers
# cost nothing this month) keep one order and pages never repeat or skip anyone.
TEACHER_SORTS = {
    "recent": "t.created_at DESC, t.teacher_id",
    "active": "t.last_active_at DESC NULLS LAST, t.created_at DESC, t.teacher_id",
    "name": "t.name ASC, t.created_at DESC, t.teacher_id",
    "cost": "ai_cost_month DESC, t.created_at DESC, t.teacher_id",
}


@router.get("/teachers")
async def list_teachers(
    search: Optional[str] = Query(None, max_length=120),
    sort: str = Query("recent"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session=Depends(require_admin),
):
    """List teachers with search and pagination."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        only_teachers, params = teachers_only()
        conditions = [only_teachers]
        if search:
            conditions.append("(t.name ILIKE %s OR t.email ILIKE %s)")
            params.extend([f"%{search}%", f"%{search}%"])
        where = "WHERE " + " AND ".join(conditions)
        order = TEACHER_SORTS.get(sort, TEACHER_SORTS["recent"])
        cur.execute(
            f"""SELECT t.teacher_id, t.email, t.name, t.state_code, t.school_name, t.auth_provider,
                       t.account_status, t.tier, t.last_active_at, t.created_at,
                       (SELECT COUNT(*) FROM assignments a
                         WHERE a.teacher_id = t.teacher_id AND a.status = 'complete') AS sheets,
                       (SELECT COUNT(*) FROM classes c WHERE c.teacher_id = t.teacher_id) AS classes,
                       (SELECT COALESCE(SUM(u.cost_usd), 0) FROM llm_usage u
                         WHERE u.teacher_id = t.teacher_id
                           AND u.created_at > date_trunc('month', NOW())) AS ai_cost_month
                  FROM teachers t {where} ORDER BY {order} LIMIT %s OFFSET %s""",
            params + [limit, offset],
        )
        teachers = [{**dict(r), "ai_cost_month": round(float(r["ai_cost_month"] or 0), 4)} for r in cur.fetchall()]
        cur.execute(f"SELECT COUNT(*) AS total FROM teachers t {where}", params)
        total = cur.fetchone()["total"]
        return {"teachers": teachers, "total": total}
    finally:
        cur.close()
        conn.close()


@router.get("/teachers/{teacher_id}")
async def teacher_detail(teacher_id: UUID, session=Depends(require_admin)):
    """One teacher. Named columns only: never a password hash, token or student name."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    tid = str(teacher_id)
    try:
        cur.execute(
            """SELECT teacher_id, email, name, state_code, school_name, auth_provider, account_status,
                      suspended_at, suspended_reason, tier, subscription_status, onboarding_complete,
                      last_active_at, created_at,
                      google_sub IS NOT NULL AS signs_in_with_google
                 FROM teachers WHERE teacher_id = %s""",
            (tid,),
        )
        teacher = cur.fetchone()
        if not teacher:
            return JSONResponse({"error": "Teacher not found"}, status_code=404)

        cur.execute(
            """SELECT (SELECT COUNT(*) FROM assignments WHERE teacher_id = %(t)s AND status = 'complete') AS sheets,
                      (SELECT COUNT(*) FROM lesson_plans WHERE teacher_id = %(t)s) AS plans,
                      (SELECT COUNT(*) FROM students st JOIN classes c ON c.class_id = st.class_id
                        WHERE c.teacher_id = %(t)s) AS students,
                      (SELECT COUNT(*) FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
                        WHERE a.teacher_id = %(t)s AND s.approved_at IS NOT NULL) AS papers_approved,
                      (SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage
                        WHERE teacher_id = %(t)s AND created_at > date_trunc('month', NOW())) AS ai_cost_month,
                      (SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage WHERE teacher_id = %(t)s) AS ai_cost_total""",
            {"t": tid},
        )
        stats = dict(cur.fetchone())
        stats["ai_cost_month"] = round(float(stats["ai_cost_month"] or 0), 4)
        stats["ai_cost_total"] = round(float(stats["ai_cost_total"] or 0), 4)

        cur.execute(
            "SELECT class_id, name, grade_level, subject FROM classes WHERE teacher_id = %s ORDER BY name",
            (tid,),
        )
        classes = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """SELECT assignment_id, title, output_template_id, status, created_at
                 FROM assignments WHERE teacher_id = %s ORDER BY created_at DESC LIMIT 10""",
            (tid,),
        )
        recent = [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()

    return {**dict(teacher), "stats": stats, "classes": classes, "recent_assignments": recent}


class SuspendRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


@router.post("/teachers/{teacher_id}/suspend")
async def suspend_teacher(teacher_id: UUID, req: SuspendRequest | None = None, session=Depends(require_admin)):
    """Stop a teacher signing in or using an open session. Their work is kept."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT email FROM teachers WHERE teacher_id = %s", (str(teacher_id),))
        row = cur.fetchone()
        if not row:
            return JSONResponse({"error": "Teacher not found"}, status_code=404)
        if is_super_admin(row["email"]):
            return JSONResponse({"error": "A super admin can't be suspended"}, status_code=400)
        cur.execute(
            """UPDATE teachers
                  SET account_status = 'suspended', suspended_at = NOW(), suspended_reason = %s
                WHERE teacher_id = %s""",
            ((req.reason or "").strip() or None if req else None, str(teacher_id)),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()
    forget_account(teacher_id)
    log_admin_action(session["email"], "suspend_teacher", "teacher", str(teacher_id),
                     {"reason": req.reason} if req and req.reason else None)
    return {"status": "suspended"}


@router.post("/teachers/{teacher_id}/unsuspend")
async def unsuspend_teacher(teacher_id: UUID, session=Depends(require_admin)):
    """Restore a suspended teacher account."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """UPDATE teachers
                  SET account_status = 'active', suspended_at = NULL, suspended_reason = NULL
                WHERE teacher_id = %s AND account_status = 'suspended'""",
            (str(teacher_id),),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()
    forget_account(teacher_id)
    log_admin_action(session["email"], "unsuspend_teacher", "teacher", str(teacher_id))
    return {"status": "active"}


# --- Activity ---

@router.get("/activity")
async def activity_feed(limit: int = Query(100), session=Depends(require_admin)):
    """Recent activity across the system."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    # Combine recent assignments, plans, and uploads
    cur.execute("""
        (SELECT 'generation' as type, a.title as detail, a.teacher_id, a.created_at
         FROM assignments a ORDER BY created_at DESC LIMIT %s)
        UNION ALL
        (SELECT 'plan' as type, p.duration_type as detail, p.teacher_id, p.created_at
         FROM lesson_plans p ORDER BY created_at DESC LIMIT %s)
        UNION ALL
        (SELECT 'upload' as type, k.name as detail, k.teacher_id, k.uploaded_at as created_at
         FROM knowledge_sources k ORDER BY uploaded_at DESC LIMIT %s)
        ORDER BY created_at DESC LIMIT %s
    """, (limit, limit, limit, limit))
    items = [dict(r) for r in cur.fetchall()]
    cur.close(); conn.close()
    return {"activity": items}


# --- Errors ---

@router.get("/errors")
async def error_log(
    limit: int = Query(50),
    severity: Optional[str] = Query(None),
    session=Depends(require_admin),
):
    """Recent system errors."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    conditions = []
    params = []
    if severity:
        conditions.append("severity = %s")
        params.append(severity)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.append(limit)
    cur.execute(
        f"SELECT * FROM system_errors {where} ORDER BY created_at DESC LIMIT %s",
        params,
    )
    errors = [dict(r) for r in cur.fetchall()]
    cur.close(); conn.close()
    return {"errors": errors}


@router.get("/errors/groups")
async def grouped_errors(hours: int = Query(168, ge=1, le=2160), session=Depends(require_admin)):
    """The same failure shown once, with how often and how recently it happened."""
    conn = get_connection()
    try:
        return {"groups": error_groups(conn, hours)}
    finally:
        conn.close()


# --- Costs ---

@router.get("/costs")
async def cost_estimate(session=Depends(require_admin)):
    """This month's real AI spend, by model and by teacher, plus the fixed AWS estimate."""
    conn = get_connection()
    try:
        return cost_summary(conn)
    finally:
        conn.close()


@router.get("/browser-pilot")
def browser_pilot_cost_report(month: Optional[str] = Query(None, pattern=r"^\d{4}-(?:0[1-9]|1[012])$"),
                              calls: bool = False, session=Depends(require_admin)):
    selected = month or datetime.now(timezone.utc).strftime("%Y-%m")
    if selected[:4] == "0000" or selected == "9999-12":
        raise HTTPException(422, "Choose a supported calendar month.")
    return {"month": selected, "rows": (browser_pilot_costs.calls if calls else browser_pilot_costs.tasks)(selected)}


class BilledCall(BaseModel):
    usage_id: UUID
    billed_usd: Decimal = Field(ge=0, max_digits=14, decimal_places=8, allow_inf_nan=False)
    billing_reference: str = Field(min_length=1, max_length=160, pattern=r".*\S.*")


class Reconciliation(BaseModel):
    calls: list[BilledCall] = Field(min_length=1, max_length=5000)


@router.post("/browser-pilot/reconcile")
def reconcile_browser_calls(body: Reconciliation, session=Depends(require_admin)):
    if len({item.usage_id for item in body.calls}) != len(body.calls):
        raise HTTPException(422, "Each call can appear only once.")
    with transaction() as cur:
        for item in body.calls:
            cur.execute("""UPDATE llm_usage SET billed_usd=%s,billing_reference=%s
                           WHERE usage_id=%s AND browser_task_id IS NOT NULL""",
                        (item.billed_usd, item.billing_reference.strip(), str(item.usage_id)))
            if cur.rowcount != 1:
                raise HTTPException(404, "An entry did not match a pilot call. No changes were saved.")
    log_admin_action(session["email"], "reconcile_browser_costs", "usage", None, {"count": len(body.calls)})
    return {"matched": len(body.calls)}


@router.get("/create-metrics")
async def create_metrics(days: int = Query(30, ge=1, le=365), session=Depends(require_admin)):
    """The Create page's numbers (chat-first Phase 4): shelf-hit rate, refine turns
    per artifact, cost per artifact, time to first print, 7-day return, from
    assignments, create_threads, llm_usage and assignment_events."""
    from src.lms_agents.tools.create_metrics import compute_create_metrics
    conn = get_connection()
    try:
        return compute_create_metrics(conn, days)
    finally:
        conn.close()


# --- Health ---

@router.get("/health")
async def system_health(session=Depends(require_admin)):
    """System health check — database, storage, APIs."""
    health = {}

    # Database
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT pg_database_size('lulia') as db_size")
        health["database"] = {"status": "healthy", "size_bytes": cur.fetchone()["db_size"]}
        cur.execute("SELECT COUNT(*) as pending FROM events WHERE status = 'pending'")
        health["event_queue"] = {"pending": cur.fetchone()["pending"]}
        cur.close(); conn.close()
    except Exception as e:
        health["database"] = {"status": "error", "error": str(e)}

    # MinIO
    try:
        buckets = storage.list_containers()
        health["storage"] = {"status": "healthy", "buckets": len(buckets)}
    except Exception as e:
        health["storage"] = {"status": "error", "error": str(e)}

    # Text models: the active provider (LLM_PROVIDER) and both keys
    from src.lms_agents.tools.claude_client import llm_provider
    health["llm_provider"] = {"status": "configured", "provider": llm_provider()}
    health["anthropic"] = {"status": "configured" if os.environ.get("ANTHROPIC_API_KEY") else "not_configured"}
    health["openai"] = {"status": "configured" if os.environ.get("OPENAI_API_KEY") else "not_configured"}
    health["gemini"] = {"status": "configured" if os.environ.get("GOOGLE_GEMINI_API_KEY") else "not_configured"}
    # On AWS the task role supplies these credentials, so there is no access key to look for.
    aws_identity = os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI")
    health["bedrock"] = {"status": "configured" if aws_identity else "not_configured"}
    health["google_signin"] = {"status": "configured" if google_signin_configured() else "not_configured"}

    # Failed jobs
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT COUNT(*) as total FROM system_errors WHERE created_at > NOW() - INTERVAL '1 day'")
        health["failed_jobs_24h"] = cur.fetchone()["total"]
        cur.close(); conn.close()
    except Exception:
        health["failed_jobs_24h"] = -1

    return health


# --- Audit ---

@router.get("/audit")
async def audit_log(limit: int = Query(100), session=Depends(require_admin)):
    """Admin audit log."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT * FROM admin_audit_log ORDER BY created_at DESC LIMIT %s",
        (limit,),
    )
    logs = [dict(r) for r in cur.fetchall()]
    cur.close(); conn.close()
    return {"audit_log": logs}
