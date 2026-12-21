"""Suggest must use the same owned-class context as Design Studio."""
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.lms_agents.routers import standards
from src.lms_agents.tools import design_standards


@pytest.fixture
def endpoint(monkeypatch):
    app = FastAPI()
    app.include_router(standards.router)
    connection = object()
    app.dependency_overrides[standards.get_db] = lambda: connection
    app.dependency_overrides[standards.require_teacher] = lambda: "session-owner"
    calls = []

    def scoped(query, teacher, conn):
        assert teacher == "session-owner" and conn is connection
        calls.append(query)
        return [{"standard_id": "stable", "code": "4.OA.3", "description": "Scoped result"}]

    monkeypatch.setattr(design_standards, "design_standards", scoped)
    with TestClient(app) as client:
        yield client, calls


def test_suggest_forwards_only_session_owner_and_class(endpoint):
    client, calls = endpoint
    class_id = str(uuid4())
    res = client.post("/standards/suggest", json={"class_id": class_id, "teacher_id": "other",
        "subject": "Math", "grade": "4", "description": "Word problems", "standards": ["fake"],
        "worksheet_content": [{"config": {"question": "How many altogether?"}}, {"answer": "private"}]})
    assert res.status_code == 200
    assert res.json()["ai_codes"] == ["4.OA.3"] and res.json()["standards"][0]["standard_id"] == "stable"
    assert vars(calls[0]) == dict(topic="Word problems\nHow many altogether?", class_id=class_id,
                                   grade="4", subject="Math", standards=[])


def test_empty_or_invalid_request_does_not_call_matcher(endpoint):
    client, calls = endpoint
    assert client.post("/standards/suggest", json={"description": " ", "worksheet_content": [
        {"config": None}, {"question": 123}]}).json()["standards"] == []
    assert client.post("/standards/suggest", json={"description": "Math", "class_id": "invalid"}).status_code == 422
    assert not calls
