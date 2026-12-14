"""Pytest config — make `from src.lms_agents...` resolvable when invoking
pytest from the project root inside the API container.
"""
import os
import sys

import pytest

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

@pytest.fixture
def strict_client(monkeypatch):
    """Exercise a real ASGI request without the legacy test teacher fallback."""
    from contextlib import closing
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app

    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    with closing(TestClient(app)) as client:
        yield client


def pytest_configure(config):
    if os.environ.get("LULIA_CLEAN_DB") == "1":
        from scripts.verify_security_suite import NoSkippedChecks

        config.pluginmanager.register(NoSkippedChecks(), "lulia_clean_checks")


def pytest_sessionfinish(session, exitstatus):
    checks = session.config.pluginmanager.get_plugin("lulia_clean_checks")
    if checks and checks.skipped and exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if reporter:
            reporter.write_line(f"Clean CI must run every test. Skipped {sorted(checks.skipped)}", red=True)
