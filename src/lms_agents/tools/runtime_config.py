"""What a production process must have before it serves anyone.

Local Docker runs with friendly defaults: a MinIO address, a dev admin password and
migrations on boot. Each of those would be a hole on a public address, so a production
or staging process refuses to start until they are set properly, and says which.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlparse

PROD_NAMES = ("production", "prod", "staging", "stage")
TRUTHY = ("1", "true", "yes", "on")
WEAK_ADMIN_PASSWORDS = ("admin", "password", "change-me-in-production")
SAFE_DB_SSL = ("require", "verify-ca", "verify-full")
UNSET_VALUES = ("unset", "your-", "change-me", "placeholder")
NAME_READERS = ("", "off", "textract")      # what may read the name on a paper with no code (Phase 189)


def _env(environ: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if environ is None else environ


def _value(environ: Mapping[str, str], name: str) -> str:
    return (environ.get(name) or "").strip()


def is_production(environ: Mapping[str, str] | None = None) -> bool:
    env = _env(environ)
    return (_value(env, "ENVIRONMENT") or _value(env, "ENV")).lower() in PROD_NAMES


def _is_public_https(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and bool(host) and host not in ("localhost", "127.0.0.1", "::1")


def _dashboard_origin(value: str) -> bool:
    parsed = urlparse(value)
    return (_is_public_https(value) and not parsed.username and not parsed.password
            and value.rstrip("/") == f"https://{parsed.netloc}" and "*" not in value)


def production_problems(environ: Mapping[str, str] | None = None) -> list[str]:
    """Every setting that would make this process unsafe on a public address."""
    env = _env(environ)
    problems: list[str] = []

    if _value(env, "DB_USER") != "lulia_runtime" or _value(env, "DB_TENANT_POLICIES") != "1":
        problems.append("Production requires DB_USER=lulia_runtime and DB_TENANT_POLICIES=1")

    if _value(env, "AUTO_MIGRATE").lower() != "false":
        problems.append("AUTO_MIGRATE must be false: migrations run as their own release step")

    admin = _value(env, "ADMIN_PASSWORD")
    if len(admin) < 16 or admin.lower() in WEAK_ADMIN_PASSWORDS:
        problems.append("ADMIN_PASSWORD must be a private value of at least 16 characters")
    if not _value(env, "TOKEN_ENCRYPTION_KEY"):
        problems.append("TOKEN_ENCRYPTION_KEY is unset")

    origins = [o.strip() for o in _value(env, "CORS_ORIGINS").split(",") if o.strip()]
    if not origins or not all(_dashboard_origin(o) for o in origins):
        problems.append("CORS_ORIGINS must list only public https dashboard origins")
    sign_in = [o.strip().rstrip("/") for o in _value(env, "SIGNIN_ORIGINS").split(",") if o.strip()]
    if not sign_in or not all(_dashboard_origin(o) for o in sign_in):
        problems.append("SIGNIN_ORIGINS must list the public https sites people sign in from")
    if origins and set(sign_in) != {o.rstrip("/") for o in origins}:
        problems.append("CORS_ORIGINS must match the trusted dashboard origins in SIGNIN_ORIGINS")
    files_host = urlparse(_value(env, "S3_PUBLIC_ENDPOINT")).hostname
    if files_host and any(urlparse(o).hostname == files_host for o in origins + sign_in):
        problems.append("The public files host cannot be in CORS_ORIGINS or SIGNIN_ORIGINS")
    if not _value(env, "REDIS_HOST") or _value(env, "REDIS_TLS").lower() not in TRUTHY:
        problems.append("Browser sessions require REDIS_HOST and REDIS_TLS")

    if not _is_public_https(_value(env, "S3_PUBLIC_ENDPOINT")):
        problems.append("S3_PUBLIC_ENDPOINT must be the public https address for shared files")
    for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
        if _value(env, name):
            problems.append(f"{name} must be unset: production storage uses the task's IAM role")

    if _value(env, "INNGEST_DEV").lower() in TRUTHY:
        problems.append("INNGEST_DEV must be off")
    for name in ("INNGEST_BASE_URL", "INNGEST_EVENT_KEY", "INNGEST_SIGNING_KEY"):
        if not _value(env, name):
            problems.append(f"{name} is unset")

    if not _value(env, "RATE_LIMIT_STORAGE_URI").startswith("rediss://"):
        problems.append("RATE_LIMIT_STORAGE_URI must be a TLS Redis address (rediss://)")
    if _value(env, "RATE_LIMIT_ENABLED").lower() == "false":
        problems.append("RATE_LIMIT_ENABLED must not be false")
    if _value(env, "TRUSTED_PROXY_HOPS") != "1":
        problems.append("TRUSTED_PROXY_HOPS must be 1 behind the load balancer")
    if _value(env, "DB_SSLMODE").lower() not in SAFE_DB_SSL:
        problems.append("DB_SSLMODE must be require, verify-ca or verify-full")
    if google_signin_configured(env):
        if not _is_public_https(_value(env, "API_URL")):
            problems.append("API_URL must be the public https API address for Google's callback")
    if _value(env, "PASSWORD_SIGNIN_ENABLED").lower() in TRUTHY and not email_sending_configured(env):
        problems.append(
            "password sign-in needs EMAIL_BACKEND=sendgrid (with SENDGRID_API_KEY) or ses, and EMAIL_FROM, "
            "or teachers cannot reset a password"
        )
    reader = _value(env, "NAME_READER").lower()
    if reader not in NAME_READERS:
        problems.append("NAME_READER must be off or textract")
    if reader == "textract" and _value(env, "NAME_READER_AI_OPT_OUT").lower() not in TRUTHY:
        # Amazon may keep what its reader is sent, and learn from it, unless the AWS organization opts out.
        # A picture of a child's written name must never be kept that way (docs/NAME_READER.md).
        problems.append(
            "NAME_READER=textract needs NAME_READER_AI_OPT_OUT=true, set only once the AWS organization's "
            "AI services opt-out policy is applied, so Amazon keeps no picture of a student's name"
        )
    return problems


def validate_runtime_config(environ: Mapping[str, str] | None = None) -> None:
    """Stop a production process that is not safe to serve. Local runs are untouched."""
    if not is_production(environ):
        return
    problems = production_problems(environ)
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))


def _is_set(value: str) -> bool:
    return bool(value) and not value.lower().startswith(UNSET_VALUES)


def google_signin_configured(environ: Mapping[str, str] | None = None) -> bool:
    env = _env(environ)
    return _is_set(_value(env, "GOOGLE_OAUTH_CLIENT_ID")) and _is_set(_value(env, "GOOGLE_OAUTH_CLIENT_SECRET"))


def admin_password_login_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Only local nonbrowser clients can use the shared development login."""
    return not is_production(environ)


def password_signin_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Teachers' email and password sign-in. Local runs always have it. Production has it
    before Google is set up (otherwise nobody could get in), and with Google only when
    PASSWORD_SIGNIN_ENABLED says so, because it needs reset emails to be safe."""
    env = _env(environ)
    if not is_production(env) or not google_signin_configured(env):
        return True
    return _value(env, "PASSWORD_SIGNIN_ENABLED").lower() in TRUTHY


def email_sending_configured(environ: Mapping[str, str] | None = None) -> bool:
    """Real email goes out. Otherwise messages are written to the log (local runs)."""
    env = _env(environ)
    if "@" not in _value(env, "EMAIL_FROM"):
        return False
    backend = _value(env, "EMAIL_BACKEND").lower()
    if backend == "sendgrid":
        return _is_set(_value(env, "SENDGRID_API_KEY"))
    return backend == "ses"


def classroom_connect_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """The legacy flow lacks browser-bound PKCE. Public deployments use Google integrations."""
    return not is_production(environ)


def signin_origins(environ: Mapping[str, str] | None = None) -> list[str]:
    """The sites a finished Google sign-in may return to. Never the public files address."""
    env = _env(environ)
    listed = [o.strip().rstrip("/") for o in _value(env, "SIGNIN_ORIGINS").split(",") if o.strip()]
    if listed:
        return listed
    dashboard = _value(env, "DASHBOARD_URL").rstrip("/")
    return [dashboard] if dashboard else ["http://localhost:3001"]


def signups_open_by_default(environ: Mapping[str, str] | None = None) -> bool:
    """The starting point. The Super Admin's switch, once used, takes over (signup_access)."""
    env = _env(environ)
    flag = _value(env, "SIGNUPS_OPEN").lower()
    if flag:
        return flag in TRUTHY
    return not is_production(env)


def signup_email_listed(email: str, environ: Mapping[str, str] | None = None) -> bool:
    env = _env(environ)
    allowed = {e.strip().lower() for e in _value(env, "SIGNUP_ALLOWED_EMAILS").split(",") if e.strip()}
    return (email or "").strip().lower() in allowed


def signups_open_for(email: str, environ: Mapping[str, str] | None = None) -> bool:
    """Who may create an account, from settings alone."""
    env = _env(environ)
    return signups_open_by_default(env) or signup_email_listed(email, env)
