"""Inventory the running FastAPI registrations without making requests or writing files.

Every ordinary endpoint must inherit the actual teacher/admin dependency and
belong to a reviewed router. Entry points with other trust boundaries are listed
by exact method and path, including device endpoints and WebSockets. The suite
reference is a review pointer. This inventory does not establish row ownership.
"""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
import sys

from starlette.routing import WebSocketRoute

from src.lms_agents.tools.admin_auth import require_admin
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.routers.scan_batches import scan_actor

ROOT = Path(__file__).resolve().parents[1]
ROUTERS = "src.lms_agents.routers."


# Protected router -> nearest regression suite. Sign-in and principal binding
# for all of these are additionally exercised by test_browser_sessions.
TEACHER = {
    "accommodations": "account_dashboard", "activities": "tenant_isolation",
    "analytics": "critical_paths", "assignment_manager": "class_materials",
    "assignments": "assignment_reuse", "assistant": "tenant_isolation",
    "auth": "browser_sessions", "billing": "billing_isolation", "bookmark": "bookmark_sites",
    "browser_coaching": "browser_coaching_publish", "browser_task": "browser_task_routes",
    "calendar": "classroom_on_calendar", "canva": "browser_sessions", "chat_pictures": "chat_pictures",
    "class_folder": "class_folders", "class_games": "class_games", "class_growth_reports": "class_summary",
    "class_intelligence": "class_environments", "class_pacing": "class_pacing",
    "class_summary": "class_summary", "classes": "onboarding_classes", "classroom": "google_connections",
    "classroom_work": "classroom_work", "clips": "billing_isolation", "course_standards": "course_standards",
    "create": "chat_first_phase2", "credits": "billing_isolation", "dashboard": "browser_sessions",
    "design": "critical_paths", "games": "critical_paths", "google_connections": "google_integrations_routes",
    "google_exports": "office_exports", "google_generate": "google_everywhere",
    "google_integration_sync": "google_integration_sync", "gradebook": "gradebook", "grading": "grade_review",
    "history": "critical_paths", "images": "private_files", "knowledge": "critical_paths",
    "lesson_downloads": "lesson_downloads", "library": "created_library", "lulia": "lulia_alongside", "next_week": "next_week_reopen",
    "onboarding": "onboarding_classes", "own_days": "own_days", "own_sheets": "own_sheets",
    "paper_comments": "paper_comments", "plans": "plan_ahead", "prebuilt_activities": "prebuilt_activities",
    "prebuilt_worksheets": "worksheet_library", "product_feedback": "product_feedback",
    "quality": "quality_own_versions",
    "scan_batches": "scan_batches", "school_gradebook": "school_gradebook", "score_files": "score_file",
    "settings": "account_dashboard", "site_work": "site_work", "standards": "class_standards",
    "student_practice": "student_practice", "support": "browser_sessions", "teacher_calendar": "teacher_calendar",
    "teacher_dna": "browser_sessions", "teacher_site_tasks": "teacher_site_tasks", "textbook": "textbook_sheets",
    "upload": "curriculum_saves", "upload_validate": "curriculum_saves", "videos": "private_files",
    "year_plan": "year_plan", "src.lms_agents.tools.private_files": "private_files",
}
ADMIN = {"admin": "browser_sessions", "admin_extended": "browser_sessions", "admin_signups": "browser_sessions",
         "admin_feedback": "product_feedback"}


# Only these methods may be mounted without the normal account dependencies.
# Each entry documents who handles the access check. No prefix exceptions.
_SPECIAL = [
    ("local-docs", "fastapi.applications", "deployment_readiness", """
        GET,HEAD /openapi.json
        GET,HEAD /docs
        GET,HEAD /docs/oauth2-redirect
        GET,HEAD /redoc"""),
    ("public-probe", "src.lms_agents.main", "readiness_pool", """
        GET /health
        GET /ready"""),
    ("public-config", "src.lms_agents.main", "critical_paths", "GET /api/v1/config"),
    ("public-config", "auth", "password_signin", "GET /api/v1/auth/providers"),
    ("browser-entry", "auth", "browser_sessions", """
        POST /api/v1/auth/logout
        POST /api/v1/auth/register
        POST /api/v1/auth/login"""),
    ("password-reset", "auth", "password_signin", """
        POST /api/v1/auth/password/forgot
        POST /api/v1/auth/password/reset/check
        POST /api/v1/auth/password/reset"""),
    ("admin-entry", "admin", "browser_sessions", """
        POST /api/v1/admin/login
        POST /api/v1/admin/session"""),
    ("oauth", "google_signin", "google_signin", """
        GET /api/v1/auth/google/start
        GET /api/v1/auth/google/callback
        POST /api/v1/auth/google/exchange"""),
    ("oauth", "classroom", "google_connections", "GET /api/v1/classroom/auth/callback"),
    ("oauth", "google_connections", "google_integrations_routes", """
        GET /api/v1/integrations/google/{provider}/authorize
        GET /api/v1/integrations/google/{provider}/callback"""),
    ("oauth", "canva", "security_coverage", "GET /api/v1/canva/auth/callback"),
    ("public-catalog", "activities", "critical_paths", """
        GET /api/v1/interactive/templates
        GET /api/v1/interactive/refinements/instructions"""),
    ("student-activity", "activities", "tenant_isolation", """
        GET /api/v1/interactive/{activity_id}/info
        POST /api/v1/interactive/{activity_id}/submit"""),
    ("unimplemented", "student_auth", "security_coverage", """
        POST /api/v1/student/auth/google
        POST /api/v1/student/auth/class-code
        GET /api/v1/student/activity/{token}"""),
    ("device-pair", "scan_batches", "scan_batches", "POST /api/v1/scan-devices/pair"),
    ("device-or-teacher", "scan_batches", "scan_batches", """
        POST /api/v1/scan-batches
        POST /api/v1/scan-batches/{batch_id}/files
        DELETE /api/v1/scan-batches/{batch_id}/files/{file_id}
        POST /api/v1/scan-batches/{batch_id}/uploads
        POST /api/v1/scan-batches/{batch_id}/check
        POST /api/v1/scan-batches/{batch_id}/complete
        GET /api/v1/scan-batches/{batch_id}"""),
    ("public-catalog", "standards", "critical_paths", """
        GET /api/v1/standards/states
        GET /api/v1/standards/retrieve"""),
    ("public-catalog", "games", "critical_paths", "GET /api/v1/games/shells"),
    ("game-pin", "games", "security_coverage", """
        GET /api/v1/games/{pin}/info
        WS /ws/games/{pin}"""),
    ("public-catalog", "lulings", "critical_paths", """
        GET /api/v1/lulings
        GET /api/v1/lulings/categories
        GET /api/v1/lulings/random
        GET /api/v1/lulings/{luling_id}"""),
    ("public-catalog", "design", "critical_paths", """
        GET /api/v1/design/course-components
        GET /api/v1/design/components"""),
    ("public-catalog", "billing", "billing_isolation", """
        GET /api/v1/billing/credit-packs
        GET /api/v1/billing/estimate"""),
    ("public-catalog", "images", "picture_library", """
        GET /api/v1/images/search
        GET /api/v1/images/openstax/books
        GET /api/v1/images/openstax/search"""),
    ("stripe-signature", "stripe_webhooks", "billing_isolation", "POST /api/v1/webhooks/stripe"),
    ("inngest-sdk", "inngest.fast_api", "job_isolation", "GET,POST,PUT /api/inngest"),
]


def exceptions():
    entries = {}
    for policy, module, suite, routes in _SPECIAL:
        for line in routes.strip().splitlines():
            methods, path = line.split()
            for method in methods.split(","):
                key = (method, path)
                if key in entries:
                    raise ValueError(f"Duplicate policy for {key}")
                entries[key] = (policy, module, suite)
    return entries


def dependencies(node):
    for child in getattr(node, "dependencies", ()):
        yield child.call
        yield from dependencies(child)


@dataclass(frozen=True, order=True)
class Access:
    method: str
    path: str
    policy: str
    suite: str


def mounted_routes(routes):
    """Inspect each effective path with inherited dependencies and prefixes."""
    for route in routes:
        expand = getattr(route, "effective_route_contexts", None)
        if expand is None:
            yield route
        else:
            for context in expand():
                # FastAPI dispatches WebSockets via the prefixed Starlette
                # route. Its HTTP-only effective context has an empty path.
                socket = getattr(context, "starlette_route", None)
                yield socket if isinstance(socket, WebSocketRoute) else context


def inspect_routes(routes):
    entries = exceptions()
    seen = set()
    rows, errors = [], []
    for route in mounted_routes(routes):
        path = route.path
        module = getattr(getattr(route, "endpoint", None), "__module__", "").removeprefix(ROUTERS)
        guards = list(dependencies(getattr(route, "dependant", None)))
        actual = {name for fn, name in [(require_teacher, "teacher"), (require_admin, "admin"),
                                        (scan_actor, "device-or-teacher")]
                  if any(guard is fn for guard in guards)}
        original = getattr(route, "original_route", route)
        methods = {"WS"} if isinstance(original, WebSocketRoute) else getattr(route, "methods", None)
        if not methods:
            errors.append(f"Unclassified mount {path}")
            continue
        for method in sorted(methods):
            key = method, path
            normalized = method, re.sub(r"\{[^}]+\}", "{}", path)
            if normalized in seen:
                errors.append(f"Duplicate route {method} {path}")
            seen.add(normalized)
            if key == ("POST", "/api/v1/prebuilt-activities/import"):
                policy, suite = "admin", "database_isolation"
                if module != "prebuilt_activities" or actual != {"admin"}:
                    errors.append("Global catalog import requires an administrator")
            elif key in entries:
                policy, approved, suite = entries.pop(key)
                expected = {"device-or-teacher"} if policy == "device-or-teacher" else set()
                if approved != module or actual != expected:
                    errors.append(f"Exception changed {method} {path} ({module}, {sorted(actual)})")
            else:
                policy = "admin" if module in ADMIN else "teacher"
                suite = (ADMIN if policy == "admin" else TEACHER).get(module)
                if not suite or actual != {policy} or method == "WS":
                    errors.append(f"Unreviewed access {method} {path} ({module}, {sorted(actual)})")
                    continue
            rows.append(Access(method, path, policy, f"tests/test_{suite}.py"))
    for (method, path), (policy, _, _) in entries.items():
        if policy != "local-docs":
            errors.append(f"Obsolete exception {method} {path}")
    for suite in sorted({row.suite for row in rows}):
        if not (ROOT / suite).is_file():
            errors.append(f"Missing access regression suite {suite}")
    return sorted(rows), errors


def main():
    from src.lms_agents.main import app
    rows, errors = inspect_routes(app.routes)
    for row in rows:
        print(f"{row.method:7} {row.path:70} {row.policy:20} {row.suite}")
    print(f"{len(rows)} registrations by access policy", dict(sorted(Counter(r.policy for r in rows).items())))
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
