"""Lulia Lesson Lab FastAPI application entry point."""
import asyncio
import logging
import os
import threading
from concurrent.futures import Future, ThreadPoolExecutor

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse

from src.lms_agents.tools.browser_sessions import SessionCors, dashboard_origins
from src.lms_agents.tools.credit_manager import InsufficientCredits
from src.lms_agents.tools.db import check_database
from src.lms_agents.tools.observability import (
    RequestIdMiddleware,
    configure_logging,
    register_exception_handlers,
)
from src.lms_agents.tools.rate_limit import limiter, RateLimitExceeded
from src.lms_agents.tools.auth import is_prod_like_env, validate_auth_config
from src.lms_agents.tools.runtime_config import validate_runtime_config
from slowapi import _rate_limit_exceeded_handler

# Configure structured logging BEFORE creating the FastAPI app so imports that
# grab a logger immediately get the right formatter.
configure_logging()
log = logging.getLogger(__name__)

app = FastAPI(
    title="Lulia Lesson Lab API",
    description="Personal curriculum engine for individual teachers",
    version="0.1.0",
    # The interactive API map is for local work; a public address does not publish it.
    docs_url=None if is_prod_like_env() else "/docs",
    redoc_url=None if is_prod_like_env() else "/redoc",
    openapi_url=None if is_prod_like_env() else "/openapi.json",
)


@app.on_event("startup")
async def check_auth_config():
    """Fail closed on auth misconfiguration before anything else runs.

    In production/staging (ENVIRONMENT or ENV) the process refuses to boot when
    JWT_SECRET is unset or DEV_AUTH_BYPASS is on. Elsewhere each condition is
    logged as a warning. Registered first so a misconfigured prod replica never
    gets as far as running migrations.
    """
    validate_auth_config()
    validate_runtime_config()
    if os.getenv("DB_TENANT_POLICIES") == "1":
        check_database()


@app.on_event("startup")
async def run_pending_migrations():
    """Auto-apply DB migrations on API boot.

    Two stages, in order:
      1. Legacy idempotent `scripts/migrate_*.py` chain, tracked in the
         `schema_migrations` table. This is what's been running for phases
         17-28; we keep it so no one has to hand-translate 14 scripts.
      2. Alembic — stamps the baseline if the DB has never seen Alembic,
         then runs `upgrade head` to apply any NEW migrations authored
         after today. Alembic is the forward path; migrate_*.py is frozen.

    Controlled by AUTO_MIGRATE env var (default on).
    Local only: in production a release migrates once, before new code goes live
    (scripts/run_release_migrations.py), so tasks starting together never race.
    """
    if is_prod_like_env():
        log.info("[boot] production: migrations run as their own release step")
        return
    if os.environ.get("AUTO_MIGRATE", "true").lower() != "true":
        log.info("[boot] AUTO_MIGRATE disabled, skipping migrations")
        return
    hard_fail = os.environ.get("FAIL_ON_MIGRATION_ERROR", "false").lower() == "true"

    # --- Stage 1: legacy chain --------------------------------------------
    try:
        from scripts.run_migrations import run_pending
        result = run_pending()
        log.info(
            f"[boot] migrations: {len(result['ran'])} applied, "
            f"{len(result['skipped'])} already-applied, "
            f"{len(result['failed'])} failed"
        )
        if result["failed"] and hard_fail:
            raise RuntimeError(f"Migration failures: {[n for n,_ in result['failed']]}")
    except Exception as e:
        log.error(f"[boot] migration runner error: {e}")
        if hard_fail:
            raise

    # --- Stage 2: Alembic stamp + upgrade ---------------------------------
    # The stamp is a no-op on every boot after the first (it checks for an
    # existing alembic_version row). The upgrade is a no-op once we're at
    # HEAD. Both are cheap enough to run unconditionally on warm starts.
    try:
        from scripts.alembic_stamp_baseline import stamp_baseline_if_needed
        stamp_result = stamp_baseline_if_needed()
        log.info(f"[boot] alembic baseline: {stamp_result}")

        import subprocess, sys
        from pathlib import Path
        project_root = str(Path(__file__).resolve().parents[2])
        upgrade = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=project_root, capture_output=True, text=True, timeout=120,
        )
        if upgrade.returncode == 0:
            log.info("[boot] alembic upgrade head: ok")
        else:
            err = (upgrade.stderr or upgrade.stdout).strip()[:500]
            log.error(f"[boot] alembic upgrade failed: {err}")
            if hard_fail:
                raise RuntimeError(f"Alembic upgrade failed: {err}")
    except Exception as e:
        log.error(f"[boot] alembic runner error: {e}")
        if hard_fail:
            raise

# Request-ID middleware (added before CORS so every request — even rejected
# CORS preflights — gets a correlation ID in the response headers).
from src.lms_agents.tools.db import PrincipalMiddleware
app.add_middleware(PrincipalMiddleware)
app.add_middleware(RequestIdMiddleware)

# Only trusted sign-in origins can read a credentialed API response.
_cors_origins = dashboard_origins()
log.info("cors_origins_configured", extra={"origins": _cors_origins})
app.add_middleware(
    SessionCors,
    allow_origins=_cors_origins,
    files_endpoint=os.getenv("S3_PUBLIC_ENDPOINT", "http://localhost:9000"),
)

# Install the global exception handler so uncaught errors return a safe JSON
# body with the request_id for support triage, rather than a stack trace.
register_exception_handlers(app)

# Rate limiter. `app.state.limiter` is the convention slowapi's decorator
# looks up at request time, so routers can do `@limiter.limit("10/minute")`
# without importing `app` and creating a cycle.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(InsufficientCredits)
async def insufficient_credits(_request, exc: InsufficientCredits):
    return JSONResponse({"error": str(exc), "cost": exc.cost, "balance": exc.balance, "needed": exc.cost}, status_code=402)



@app.get("/health")
async def health_check():
    """Liveness probe: fast, no external deps."""
    return {"status": "healthy", "version": "0.1.0"}


@app.get("/api/v1/config")
async def public_config(response: Response):
    """Public runtime config the frontend reads on load — drives which surfaces +
    billing UI show. Lets the product mode be flipped via backend env with no
    frontend rebuild. See config.feature_flags."""
    from src.lms_agents.config.feature_flags import (
        billing_enabled, credit_packs_enabled, browser_assistant_enabled, material_source, product_mode,
        report_share_extension_ids, report_share_modes,
        report_share_providers, reader_score_table_mode, reader_sources_mode, reader_grade_support, reader_grade_fill,
    )
    response.headers["Cache-Control"] = "no-store"
    return {
        "product_mode": product_mode(),
        "material_source": material_source(),
        "billing_enabled": billing_enabled(),
        "credit_packs_enabled": credit_packs_enabled(),
        "report_share_providers": report_share_providers(),
        "report_share_modes": report_share_modes(),
        "report_share_extension_ids": report_share_extension_ids(),
        "browser_assistant_enabled": browser_assistant_enabled(),
        "reader_score_table_mode": reader_score_table_mode(),
        "reader_sources_mode": reader_sources_mode(),
        "reader_grade_support": reader_grade_support(),
        "reader_grade_fill": reader_grade_fill(),
    }


# The ALB waits five seconds. Leave time for the response after the DB check.
_READINESS_RESPONSE_TIMEOUT = 4.0
_readiness_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="db-readiness")
_readiness_lock = threading.Lock()
_readiness_check: Future[bool] | None = None
_readiness_waiters: dict[asyncio.AbstractEventLoop, asyncio.Future[bool]] = {}


def _check_readiness() -> bool:
    try:
        check_database()
    except Exception as exc:
        log.warning("readiness_failed", extra={"error_type": type(exc).__name__})
        return False
    return True


@app.get("/ready")
async def readiness_check():
    """Check the database even when all application connections are in use."""
    global _readiness_check
    loop = asyncio.get_running_loop()
    with _readiness_lock:
        if _readiness_check is None or _readiness_check.done():
            _readiness_check = _readiness_executor.submit(_check_readiness)
            _readiness_waiters.clear()
        waiter = _readiness_waiters.get(loop)
        if waiter is None:
            # Each wrapper adds a callback retained by the worker until it finishes.
            waiter = asyncio.wrap_future(_readiness_check, loop=loop)
            _readiness_waiters[loop] = waiter
    try:
        # Each request has its own deadline and leaves the shared wait intact.
        if await asyncio.wait_for(asyncio.shield(waiter), _READINESS_RESPONSE_TIMEOUT):
            return {"status": "ready"}
    except TimeoutError:
        log.warning("readiness_timed_out", extra={"timeout_seconds": _READINESS_RESPONSE_TIMEOUT})
    return JSONResponse(status_code=503, content={"status": "not_ready"})


# --- Route registration ---
from src.lms_agents.routers import (
    auth, plans, upload, upload_validate, assignments, activities, student_auth,
    grading, analytics, classroom, calendar, credits, google_connections, google_integration_sync, google_exports, browser_coaching,
    accommodations, settings, standards, knowledge, history, admin, videos, games, lulings, design, assignment_manager, onboarding, admin_extended, support, billing, stripe_webhooks, assistant, images, classes, class_intelligence, google_generate,
    canva, clips, dashboard, prebuilt_activities, teacher_dna, next_week, lesson_downloads, quality, scan_batches,
    prebuilt_worksheets, create, teacher_calendar, class_folder, lulia, google_signin, admin_signups, class_pacing, browser_task, student_practice, class_growth_reports, site_work, teacher_site_tasks,
    gradebook, school_gradebook, own_sheets, textbook, classroom_work, paper_comments, class_summary, score_files, bookmark, chat_pictures,
    class_games, library, year_plan, own_days, course_standards, product_feedback, admin_feedback,
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(google_signin.router, prefix="/api/v1")  # Phase 59
app.include_router(plans.router, prefix="/api/v1")
app.include_router(upload.router, prefix="/api/v1")
app.include_router(upload_validate.router, prefix="/api/v1")
app.include_router(assignments.router, prefix="/api/v1")
app.include_router(create.router, prefix="/api/v1")  # chat-first Phase 2
app.include_router(activities.router, prefix="/api/v1")
app.include_router(prebuilt_activities.router, prefix="/api/v1")
app.include_router(prebuilt_worksheets.router, prefix="/api/v1")
app.include_router(student_auth.router, prefix="/api/v1")
app.include_router(grading.router, prefix="/api/v1")
app.include_router(class_summary.router, prefix="/api/v1")
app.include_router(paper_comments.router, prefix="/api/v1")  # Phase 137: comments for students
app.include_router(scan_batches.router, prefix="/api/v1")  # Lulia Scan stage 1
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(classroom.router, prefix="/api/v1")
app.include_router(google_connections.router, prefix="/api/v1")
app.include_router(google_integration_sync.router, prefix="/api/v1")
app.include_router(classroom_work.router, prefix="/api/v1")  # Grade student slides turned in on Classroom (Phase 126)
app.include_router(browser_coaching.router, prefix="/api/v1")
app.include_router(google_exports.router, prefix="/api/v1")  # Word, Excel and Google files
app.include_router(calendar.router, prefix="/api/v1")
app.include_router(credits.router, prefix="/api/v1")
app.include_router(accommodations.router, prefix="/api/v1")
app.include_router(settings.router, prefix="/api/v1")
app.include_router(lulia.router, prefix="/api/v1")  # Phase 57: the note, the list, the ask box
app.include_router(browser_task.router, prefix="/api/v1")
app.include_router(student_practice.router, prefix="/api/v1")
app.include_router(class_growth_reports.router, prefix="/api/v1")
app.include_router(site_work.router, prefix="/api/v1")
app.include_router(teacher_site_tasks.router, prefix="/api/v1")
app.include_router(standards.router, prefix="/api/v1")
app.include_router(knowledge.router, prefix="/api/v1")
app.include_router(history.router, prefix="/api/v1")
app.include_router(admin_signups.router, prefix="/api/v1")  # Phase 59
app.include_router(admin.router, prefix="/api/v1")
app.include_router(videos.router, prefix="/api/v1")
app.include_router(clips.router, prefix="/api/v1")
app.include_router(games.router)  # Games router has its own prefixes including WebSocket
app.include_router(lulings.router, prefix="/api/v1")
app.include_router(design.router, prefix="/api/v1")
app.include_router(assignment_manager.router, prefix="/api/v1")
app.include_router(teacher_calendar.router, prefix="/api/v1")  # Phase 50: the teacher's week
app.include_router(class_folder.router, prefix="/api/v1")  # Phase 56: a folder for each class
app.include_router(gradebook.router, prefix="/api/v1")  # Phase 89: the gradebook
app.include_router(school_gradebook.router, prefix="/api/v1")  # Phase 101: grades into the school's own gradebook
app.include_router(score_files.router, prefix="/api/v1")  # Phase 139: scores from any site's report file
app.include_router(bookmark.router, prefix="/api/v1")  # Phase 142: which of the bookmark's sites a teacher uses
app.include_router(own_sheets.router, prefix="/api/v1")  # Phase 103: a teacher's own worksheet, scanned and graded
app.include_router(chat_pictures.router, prefix="/api/v1")  # Phase 144: pictures pasted into a chat
app.include_router(class_games.router, prefix="/api/v1")  # Phase 152: a class's own games (laptop quiz board, paper bingo)
app.include_router(library.router, prefix="/api/v1")
app.include_router(onboarding.router, prefix="/api/v1")
app.include_router(admin_extended.router, prefix="/api/v1")
app.include_router(support.router, prefix="/api/v1")
app.include_router(product_feedback.router, prefix="/api/v1")  # Phase 209: feedback from teachers
app.include_router(admin_feedback.router, prefix="/api/v1")    # Phase 209: the console reads and answers it
app.include_router(billing.router, prefix="/api/v1")
app.include_router(stripe_webhooks.router)  # No prefix — webhook path is hardcoded
app.include_router(assistant.router, prefix="/api/v1")
app.include_router(images.router, prefix="/api/v1")
app.include_router(classes.router, prefix="/api/v1")
app.include_router(course_standards.router, prefix="/api/v1")
app.include_router(class_pacing.router, prefix="/api/v1")
app.include_router(textbook.router, prefix="/api/v1")  # Phase 106: textbook lessons from the teacher's HMH pages
app.include_router(class_intelligence.router, prefix="/api/v1")
app.include_router(teacher_dna.router, prefix="/api/v1")
app.include_router(next_week.router, prefix="/api/v1")
app.include_router(lesson_downloads.router, prefix="/api/v1")
app.include_router(year_plan.router, prefix="/api/v1")  # Phase 164: the rest of a class's year
app.include_router(own_days.router, prefix="/api/v1")  # Phase 169: days a class keeps for the teacher's own plans
app.include_router(quality.router, prefix="/api/v1")
app.include_router(google_generate.router, prefix="/api/v1")
app.include_router(canva.router, prefix="/api/v1")
app.include_router(dashboard.router, prefix="/api/v1")

# --- Inngest: durable workflow engine ---
import inngest.fast_api
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.functions import all_functions

inngest.fast_api.serve(app, inngest_client, all_functions)
