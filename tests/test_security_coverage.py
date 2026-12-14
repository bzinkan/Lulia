"""Require explicit review of mounted HTTP, device and WebSocket boundaries."""
from copy import copy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.check_security_coverage import inspect_routes, mounted_routes
from src.lms_agents.main import app
from src.lms_agents.routers import canva, classroom
from src.lms_agents.tools.auth import require_teacher


def test_mounted_access_inventory():
    rows, errors = inspect_routes(app.routes)
    assert not errors, errors
    assert len(rows) == sum(len(getattr(route, "methods", None) or {"WS"})
                            for route in mounted_routes(app.routes))
    policy = {(r.method, r.path): r.policy for r in rows}
    assert policy["GET", "/api/v1/billing/invoices"] == "teacher"
    assert policy["POST", "/api/v1/admin/billing/grant"] == "admin"
    assert policy["POST", "/api/v1/scan-batches"] == "device-or-teacher"
    assert policy["POST", "/api/v1/webhooks/stripe"] == "stripe-signature"
    assert policy["WS", "/ws/games/{pin}"] == "game-pin"


@pytest.mark.parametrize("path", ["/api/v1/billing/invoices", "/api/v1/admin/billing/grant",
                                  "/api/v1/scan-batches"])
def test_removing_a_dependency_breaks_coverage(path):
    routes = list(mounted_routes(app.routes))
    index = next(i for i, route in enumerate(routes) if route.path == path)
    route = routes[index] = copy(routes[index])
    route.dependant = copy(route.dependant)
    route.dependant.dependencies = []
    assert any(path in problem for problem in inspect_routes(routes)[1])


def test_unknown_methods_and_stale_exceptions_fail():
    routes = list(mounted_routes(app.routes))
    index = next(i for i, route in enumerate(routes) if route.path == "/api/v1/webhooks/stripe")
    routes[index] = copy(routes[index])
    routes[index].methods = {"GET"}
    _, errors = inspect_routes(routes)
    assert any("Unreviewed access GET /api/v1/webhooks/stripe" in error for error in errors)
    assert any("Obsolete exception POST /api/v1/webhooks/stripe" in error for error in errors)


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_legacy_connection_flows_are_local_only(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("GOOGLE_CLASSROOM_ENABLED", "1")
    shell = FastAPI()
    shell.include_router(canva.router)
    shell.include_router(classroom.router)
    shell.dependency_overrides[require_teacher] = lambda: "local-test"
    client = TestClient(shell)
    for provider in ("canva", "classroom"):
        assert client.get(f"/{provider}/auth/start", follow_redirects=False).status_code == 404
        assert client.get(f"/{provider}/auth/callback?code=fixture&state=fixture").status_code == 404


def test_unimplemented_student_signin_never_succeeds():
    client = TestClient(app)
    for method, path in [("POST", "auth/google"), ("POST", "auth/class-code"), ("GET", "activity/fixture")]:
        assert client.request(method, f"/api/v1/student/{path}").status_code == 501
