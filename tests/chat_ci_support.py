"""Real browser sessions and restricted SQL connections for the two chat round trips."""
import os
from contextlib import ExitStack, closing, contextmanager
from uuid import uuid4


def live_chat_enabled():
    # The disposable stack must stay offline even if a developer forwards model credentials.
    if any(os.getenv(key) for key in ("CI", "GITHUB_ACTIONS", "LULIA_CLEAN_DB")):
        return False
    if os.getenv("LULIA_LIVE_CHAT_TESTS") != "1":
        return False
    assert os.getenv("ANTHROPIC_API_KEY"), "Live chat tests require a local Anthropic key"
    return True


@contextmanager
def chat_teachers(monkeypatch):
    from fastapi.testclient import TestClient
    from psycopg2.pool import ThreadedConnectionPool

    from src.lms_agents.main import app
    from src.lms_agents.tools import db
    from src.lms_agents.tools.rate_limit import limiter

    origin = "https://school.example"
    emails = [f"chat-{uuid4().hex}@example.com" for _ in range(2)]
    with closing(db.get_connection()) as operator:
        try:
            with ExitStack() as stack:
                patch = stack.enter_context(monkeypatch.context())
                patch.setattr(limiter, "enabled", False)
                for key, value in {
                    "ENVIRONMENT": "production", "DEV_AUTH_BYPASS": "0", "DB_TENANT_POLICIES": "1",
                    "SIGNIN_ORIGINS": origin, "PASSWORD_SIGNIN_ENABLED": "true", "SIGNUPS_OPEN": "true",
                    "SIGNUP_ALLOWED_EMAILS": ",".join(emails),
                }.items():
                    patch.setenv(key, value)

                # DB_TENANT_POLICIES selects the scoped connection factory at pool creation.
                params = db._db_kwargs()
                params["options"] += " -c role=lulia_runtime"
                pool = ThreadedConnectionPool(1, 5, **params)
                stack.callback(pool.closeall)
                patch.setattr(db, "_pool", pool)
                with closing(db.get_connection()) as scoped, scoped.cursor() as cur:
                    cur.execute("SELECT current_user, row_security_active('assignments'), "
                                "row_security_active('create_threads')")
                    assert cur.fetchone() == ("lulia_runtime", True, True)
                clients = []
                for email in emails:
                    client = stack.enter_context(closing(TestClient(
                        app, base_url="https://api.school.example",
                        headers={"Origin": origin, "X-Lulia-Client": "dashboard"},
                    )))
                    response = client.post("/api/v1/auth/register", json={
                        "email": email, "password": "Teacher-" + uuid4().hex, "name": "Chat teacher",
                        "state_code": "OH",
                    })
                    assert response.status_code == 200
                    assert "access_token" not in response.json()
                    client.headers["X-Lulia-CSRF"] = response.headers["X-Lulia-CSRF"]
                    stack.callback(client.post, "/api/v1/auth/logout")
                    clients.append(client)
                yield tuple(clients)
        finally:
            # Clean up both sessions' data, including a partially completed registration or turn.
            with operator, operator.cursor() as cur:
                cur.execute("SELECT teacher_id FROM teachers WHERE email = ANY(%s)", (emails,))
                for (tid,) in cur.fetchall():
                    cur.execute("DELETE FROM create_threads WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM sheet_codes WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM assignment_events WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (tid,))
                    cur.execute("DELETE FROM teachers WHERE teacher_id=%s", (tid,))
