"""Sheets follow the teacher's own Drive lesson plans, and no teacher's files reach another (Phase 77)."""
from fastapi.testclient import TestClient

from src.lms_agents.tools import content_ingestion_core, rag_search
from src.lms_agents.tools import google_integration_sync as sync

PLAN = """# Lesson 4: Comparing fractions
We use the "pizza test": cut both pizzas the same way, then count slices.
Ana Diaz will share her number line.

# Lesson 5: Ratio language
Recipes and teams."""


def _vector(seed: float) -> list[float]:
    return [seed] + [0.0] * 1023


def _fixed_embeddings(monkeypatch, near: float = 1.0):
    monkeypatch.setattr(content_ingestion_core, "embed_batch", lambda texts: [_vector(1.0) for _ in texts])
    monkeypatch.setattr(rag_search, "embed_text", lambda text: _vector(near))


def _teacher_with_drive(name):
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register(name)
    class_id = _new_class(teacher)
    _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 1, 'Ana Diaz', true)", class_id)
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    source_id = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
                        VALUES (gen_random_uuid(), %s, 'drive', %s, 'doc', 'Unit 3 plans', 'https://docs.google.com/x')
                        RETURNING id::text""", teacher["teacher_id"], class_id)[0][0]
    source = {"id": source_id, "class_id": class_id}
    return teacher, class_id, source


def test_a_linked_plan_is_kept_for_its_class_with_names_hidden(monkeypatch):
    from tests.test_print_for_class import _sql

    _fixed_embeddings(monkeypatch)
    teacher, class_id, source = _teacher_with_drive("grounding")
    stored = sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Unit 3 plans"}, PLAN)
    assert stored >= 1
    rows = _sql("""SELECT ks.upload_lane, ks.class_id::text, ks.scope, kc.content, kc.section_heading
                     FROM knowledge_chunks kc JOIN knowledge_sources ks USING (source_id)
                    WHERE ks.teacher_id = %s""", teacher["teacher_id"])
    text = " ".join(row[3] for row in rows)
    assert {row[0] for row in rows} == {"google_drive"} and {row[1] for row in rows} == {class_id}
    assert "pizza test" in text and "Ana Diaz" not in text and "STUDENT_" in text
    assert "Lesson 4: Comparing fractions" in {row[4] for row in rows}

    # A changed file replaces its old copy instead of piling up.
    sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Unit 3 plans"}, "# Lesson 6\nNew plan only.")
    sources = _sql("SELECT count(*) FROM knowledge_sources WHERE teacher_id = %s AND upload_lane = 'google_drive'",
                   teacher["teacher_id"])[0][0]
    assert sources == 1

    # The class's search finds it; a far query and another class find nothing.
    plans = rag_search.search_teacher_plans("comparing fractions", teacher["teacher_id"], class_id)
    assert plans and "New plan only" in plans[0]["content"]
    assert rag_search.search_teacher_plans("x", teacher["teacher_id"], "00000000-0000-0000-0000-000000000000") == []
    monkeypatch.setattr(rag_search, "embed_text", lambda text: _vector(-1.0))
    assert rag_search.search_teacher_plans("volcanoes", teacher["teacher_id"], class_id) == []


def test_removing_a_file_or_disconnecting_drive_drops_its_passages(monkeypatch):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql

    _fixed_embeddings(monkeypatch)
    teacher, _class_id, source = _teacher_with_drive("grounding-removed")
    sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Unit 3 plans"}, PLAN)
    sync.remove_source(teacher["teacher_id"], source["id"])
    count = "SELECT count(*) FROM knowledge_sources WHERE teacher_id = %s AND upload_lane = 'google_drive'"
    assert _sql(count, teacher["teacher_id"])[0][0] == 0

    teacher, _class_id, source = _teacher_with_drive("grounding-disconnect")
    sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Unit 3 plans"}, PLAN)
    monkeypatch.setattr(google_connections.httpx, "post", lambda *args, **kwargs: None)
    google_connections.disconnect(teacher["teacher_id"], "drive")
    assert _sql(count, teacher["teacher_id"])[0][0] == 0


def test_a_search_with_no_teacher_never_returns_a_teachers_own_files(monkeypatch):
    from tests.test_print_for_class import _sql

    _fixed_embeddings(monkeypatch)
    teacher, _class_id, source = _teacher_with_drive("grounding-private")
    sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Private plans"}, PLAN)
    _sql("""INSERT INTO knowledge_sources (source_id, teacher_id, name, file_type, original_path, upload_lane, processing_status, scope)
            VALUES (gen_random_uuid(), %s, 'My upload', 'pdf', 'x', 'materials', 'complete', 'teacher')""", teacher["teacher_id"])
    for result in rag_search.search_kb("comparing fractions", top_k=50):
        assert result["source_name"] not in ("My upload",) and "Private plans" not in result["source_name"]
    owned = rag_search.search_kb("comparing fractions", teacher_id=teacher["teacher_id"], class_id=source["class_id"], top_k=50)
    assert any("Private plans" in result["source_name"] for result in owned)


def test_knowledge_boundary_before_embeddings_and_in_background(monkeypatch):
    import pytest
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth

    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    _fixed_embeddings(monkeypatch)
    pairs = [_teacher_with_drive("search-a"), _teacher_with_drive("search-b")]
    for teacher, cid, source in pairs:
        sync.ground_drive_text(teacher["teacher_id"], source, {"name": "Identical title"}, PLAN)
    client = TestClient(app)
    for (actor, own, _), (other, foreign, _) in (pairs, pairs[::-1]):
        auth = _auth(actor)
        params = {"query": "pizza", "class_id": own}
        result = client.get("/api/v1/knowledge/search", params=params, headers=auth)
        assert result.status_code == 200 and result.json()["results"]
        with monkeypatch.context() as guard:
            guard.setattr(rag_search, "embed_text", lambda *_: pytest.fail("foreign class reached embedder"))
            for method in ("search", "sources"):
                res = client.get(f"/api/v1/knowledge/{method}", params={**params, "class_id": foreign}, headers=auth)
                assert res.status_code == 404 and "pizza" not in res.text
            with pytest.raises(rag_search.ClassUnavailable):
                rag_search.search_kb("pizza", actor["teacher_id"], foreign)
            assert rag_search.search_teacher_plans("pizza", actor["teacher_id"], foreign) == []
    # A mislabeled private row must never be admitted by its lane alone.
    _sql("UPDATE knowledge_sources SET upload_lane='openstax' WHERE teacher_id=%s", other["teacher_id"])
    foreign_sources = {str(r[0]) for r in _sql(
        "SELECT source_id FROM knowledge_sources WHERE teacher_id=%s", other["teacher_id"])}
    assert foreign_sources
    for tid in (None, actor["teacher_id"]):
        rows = rag_search.search_kb("pizza", teacher_id=tid)
        assert foreign_sources.isdisjoint(str(row["source_id"]) for row in rows)
