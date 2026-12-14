"""Create and community routes against a migrated PostgreSQL DB; the job dispatch is captured."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.main import app
from src.lms_agents.routers import assignments
from src.lms_agents.tools import auth, create_orchestrator as orch, humanities_sources as humanities
from tests.test_account_state import _sql


@pytest.fixture
def room(monkeypatch):
    owner, other, section = (str(uuid4()) for _ in range(3))
    for tid in (owner, other):
        _sql("INSERT INTO teachers(teacher_id,email,name,state_code) VALUES(%s,%s,'Reader','OH')",
             (tid, f"{tid}@example.test"))
    _sql("INSERT INTO classes(class_id,teacher_id,name,grade_level,subject,school_year) "
         "VALUES (%s,%s,'English','8','ELA','2026-2027')", (section, owner))
    _sql("INSERT INTO teacher_feature_overrides(teacher_id,flag_key,enabled) VALUES(%s,%s,true)",
         (owner, humanities.PILOT_FLAG))
    actor = [owner]
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: actor[0])
    sent = []

    async def capture(aid, order):
        sent.append((aid, order))

    monkeypatch.setattr(assignments, "dispatch_generation", capture)
    monkeypatch.setattr(orch, "match_codes", lambda *args: [])
    monkeypatch.setattr(orch, "shelf_cards", lambda *args, **kwargs: [])
    try:
        yield TestClient(app), owner, other, section, actor, sent
    finally:
        for tid in (other, owner):
            _sql("DELETE FROM create_threads WHERE teacher_id=%s", (tid,))
            _sql("DELETE FROM assignments WHERE teacher_id=%s", (tid,))
            _sql("DELETE FROM classes WHERE teacher_id=%s", (tid,))
            _sql("DELETE FROM teacher_feature_overrides WHERE teacher_id=%s", (tid,))
            _sql("DELETE FROM teachers WHERE teacher_id=%s", (tid,))


def post(client, path, body):
    result = client.post("/api/v1/" + path, json=body)
    assert result.status_code in (200, 201), result.text
    return result.json()


def test_private_source_preflight_replacement_and_reuse(room, monkeypatch):
    client, owner, other, section, actor, sent = room
    charges = []
    monkeypatch.setattr("src.lms_agents.tools.credit_manager.check_generation_funds", lambda work: charges.append(work))
    start = {"action": "make", "class_id": section, "humanities_activity": "close_reading",
             "message": "How does this speaker use shadow?", "template_id": "worksheet"}
    missing = post(client, "create/turns", start)
    assert missing["message"]["kind"] == "clarify" and not charges and not sent
    assert _sql("SELECT count(*) FROM assignments WHERE teacher_id=%s", (owner,))[0] == 0
    source = post(client, "create/sources", {"title": "Dusk", "text": "Dusk moves.\nShadows fold.", "unit": "line"})["source"]
    assert source["attribution"] == "Teacher-supplied excerpt (attribution unavailable)"
    retry = {"thread_id": missing["thread_id"], "action": "make", "source_ids": [source["id"]]}
    made = post(client, "create/turns", retry)
    assert made["message"]["kind"] != "error", made
    aid, work = sent[-1]
    assert work["humanities_sources"][0]["text"] == "Dusk moves.\nShadows fold."
    doc = humanities.bind_sources(work, {"title": "Dusk", "questions": [{"question_number": 1,
                           "question_text": "What changes?", "answer": "Shadow."}]})
    _sql("UPDATE assignments SET status='complete', content_json=%s, questions=%s, file_paths=%s WHERE assignment_id=%s",
         (Json(doc), Json(doc["questions"]), Json({"student_html": "<p>Dusk</p>"}), aid))
    private = client.post(f"/api/v1/assignments/{aid}/share", json={"make_public": True, "owns_rights": True})
    assert private.status_code == 409
    fixes = {"1": "The poem describes the light fading."}
    _sql("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json(fixes), aid))
    clone = post(client, f"manager/assignments/{aid}/duplicate", {})
    cloned, copied_fixes = _sql("SELECT content_json, key_corrections FROM assignments WHERE assignment_id=%s", (clone["assignment_id"],))
    assert copied_fixes == fixes
    assert cloned["sources"] == doc["sources"]
    assert client.post(f"/api/v1/assignments/{clone['assignment_id']}/share",
                       json={"make_public": True, "owns_rights": True}).status_code == 409
    replacement = post(client, "create/sources", {"title": "Rain", "text": "Steady rain falls."})["source"]
    post(client, "create/turns", {**retry, "artifact_id": aid, "humanities_activity": "close_reading",
                                   "source_ids": [replacement["id"]]})
    child, child_work = sent[-1]
    assert child != aid and child_work["source_assignment_id"] == aid and child_work["source_version"] == 2
    assert _sql("SELECT content_json FROM assignments WHERE assignment_id=%s", (aid,))[0]["sources"] == doc["sources"]
    assert _sql("SELECT version FROM assignments WHERE assignment_id=%s", (child,))[0] == 2
    actor[0] = other
    assert client.post(f"/api/v1/assignments/{aid}/use", json={}).status_code == 403
    assert client.get("/api/v1/auth/me").json()["humanities_sources_enabled"] is False
    assert client.get("/api/v1/create/sources/catalog").json()["sets"] == []
    assert client.post("/api/v1/create/sources", json={"title": "X", "text": "Y"}).status_code == 403
    refused = client.post("/api/v1/create/turns", json={**start, "class_id": None})
    assert refused.status_code == 400 and not humanities.pilot_enabled(other)
    _sql("INSERT INTO teacher_feature_overrides(teacher_id,flag_key,enabled) VALUES(%s,%s,true)",
         (other, humanities.PILOT_FLAG))
    rejected = post(client, "create/turns", {"action": "make", "message": "8th grade English: read the wind",
                                            "humanities_activity": "close_reading", "source_ids": [source["id"]]})
    assert rejected["message"]["kind"] == "clarify" and len(sent) == 2


def test_curated_snapshot_survives_community_copy(room, monkeypatch):
    monkeypatch.setenv("LULIA_PRODUCT_MODE", "full")
    client, owner, other, section, actor, sent = room
    fixture = humanities.catalog_sets(include_drafts=True)[0]
    for s in fixture["sources"]:
        s["reuse"] = "community"
    monkeypatch.setattr(humanities, "catalog_sets", lambda: [fixture])
    made = post(client, "create/turns", {"action": "make", "message": fixture["prompt"], "class_id": section,
                    "source_set_id": fixture["id"], "humanities_activity": fixture["activity"]})
    aid, work = sent[0]
    doc = humanities.bind_sources(work, {"title": "Winds", "questions": []})
    _sql("UPDATE assignments SET status='complete', content_json=%s WHERE assignment_id=%s", (Json(doc), aid))
    fixes = {"1": "Wind changes throughout both passages."}
    _sql("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", (Json(fixes), aid))
    moderated = []

    def check(title, body, **kwargs):
        moderated.append(body)
        return {"action": "approve", "ok": True, "reason": "fixture"}

    monkeypatch.setattr("src.lms_agents.tools.content_moderation.moderate_content", check)
    post(client, f"assignments/{aid}/share", {"make_public": True, "owns_rights": True})
    assert all(s["text"] in moderated[0] for s in doc["sources"]) and fixes["1"] in moderated[0]
    actor[0] = other
    reused = post(client, f"assignments/{aid}/use", {})
    copied, new_owner, corrected = _sql("SELECT content_json, teacher_id::text, key_corrections FROM assignments WHERE assignment_id=%s",
                             (reused["assignment_id"],))
    assert copied["sources"] == doc["sources"] and new_owner == other and corrected == {}


def test_named_work_waits_for_real_text_and_enqueue_rejects_before_credit(room, monkeypatch):
    import asyncio
    client, owner, other, section, actor, sent = room
    calls = []
    monkeypatch.setattr("src.lms_agents.tools.credit_manager.check_generation_funds", lambda order: calls.append(order))
    with pytest.raises(humanities.SourceError):
        asyncio.run(assignments.enqueue_generation({"teacher_id": owner, "humanities_activity": "close_reading",
                                                   "grade_level": "8", "subject": "ELA"}))
    assert not sent and not calls

    async def read_title(*args, **kwargs):
        return {"action": "find", "topic": "How the narrator describes the line", "required_text": "Beloved",
                "confidence": 1}

    monkeypatch.setattr(orch, "_get_client", lambda: object())
    monkeypatch.setattr(orch, "_read_topic", read_title)
    turn = post(client, "create/turns", {"class_id": section, "message": "Study the narrator's descriptions in Beloved"})
    assert turn["message"]["kind"] == "clarify" and turn["context"]["pending_humanities"]["activity"] == "close_reading"
    assert not sent and not calls
    wrong = post(client, "create/sources", {"title": "Weather Notes", "text": "Clouds grew."})["source"]
    second = post(client, "create/turns", {"thread_id": turn["thread_id"], "action": "make",
                                          "message": "Close reading", "source_ids": [wrong["id"]]})
    assert "Beloved" in second["message"]["text"] and not sent and not calls


def test_selected_map_enters_the_work_order_only_for_an_enrolled_teacher(room, monkeypatch):
    from src.lms_agents.tools.humanities_maps import MAPS
    client, owner, other, section, actor, sent = room
    monkeypatch.setenv("HUMANITIES_MAPS_PILOT", "1")
    monkeypatch.setattr("src.lms_agents.tools.credit_manager.check_generation_funds", lambda order: None)
    _sql("UPDATE classes SET subject='History' WHERE class_id=%s", (section,))
    assert len(client.get("/api/v1/create/sources/catalog").json()["maps"]) == 2
    selected = "federal_capitals"
    turn = {"action": "make", "message": MAPS[selected]["title"], "class_id": section,
            "template_id": "worksheet", "humanities_map_id": selected}
    made = post(client, "create/turns", turn)
    assert sent and sent[-1][1]["humanities_map_id"] == selected, made
    assert sent[-1][1]["topic"] == MAPS[selected]["title"]
    actor[0] = other
    assert client.get("/api/v1/create/sources/catalog").json()["maps"] == []
    denied = client.post("/api/v1/create/turns", json={**turn, "class_id": None})
    assert denied.status_code == 400 and len(sent) == 1
