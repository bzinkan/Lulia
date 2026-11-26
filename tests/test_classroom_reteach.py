"""Low Classroom grades on a sheet sent from Lulia name the sheet and offer a reteach (Phase 76)."""
import asyncio
from datetime import date

from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.tools import google_integration_sync as sync

TODAY = date(2026, 11, 25)


def _setup(monkeypatch):
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("classroom-reteach")
    class_id = _new_class(teacher)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'classroom','subject','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    sheet = _sql("""INSERT INTO assignments (class_id,teacher_id,title,output_template_id,output_format,status,standards_ids,work_order)
                    VALUES (%s,%s,'Comparing fractions','worksheet','html','complete',%s,%s) RETURNING assignment_id::text""",
                 class_id, teacher["teacher_id"], Json(["5.NF.2"]), Json({"topic": "comparing fractions"}))[0][0]
    _sql("""INSERT INTO google_classroom_draft_receipts (teacher_id,google_subject,course_id,assignment_id,version,status,google_draft_id)
            VALUES (%s,'subject','course-1',%s,1,'created','work-9')""", teacher["teacher_id"], sheet)
    source = _sql("""INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url)
                     VALUES (gen_random_uuid(), %s, 'classroom', %s, 'course-1', '5th Math', 'https://classroom.google.com/c/x')
                     RETURNING id""", teacher["teacher_id"], class_id)[0][0]
    return teacher, class_id, sheet, source


class Classroom:
    async def pages(self, url, key, params):
        if key == "courses":
            return [{"id": "course-1", "name": "5th Math"}]
        if key == "courseWork":
            return [{"id": "work-9", "title": "Comparing fractions", "creationTime": "2026-11-20T10:00:00Z", "maxPoints": 10},
                    {"id": "work-10", "title": "Their own quiz", "creationTime": "2026-11-21T10:00:00Z", "maxPoints": 10}]
        return [{"state": "RETURNED", "assignedGrade": grade} for grade in (3, 4, 5, 9, 10, 10)]


def test_results_on_a_lulia_sheet_name_it_and_carry_it(monkeypatch):
    teacher, _class_id, sheet, _source = _setup(monkeypatch)
    source = {"external_id": "course-1", "teacher_id": teacher["teacher_id"]}
    _, _, recs = asyncio.run(sync._read_classroom(Classroom(), source, TODAY))
    by_key = {rec["key"]: rec for rec in recs}
    lulia = by_key["results:work-9"]
    assert "your Lulia sheet “Comparing fractions” (5.NF.2)" in lulia["detail"]
    assert lulia["counts"] == {"graded": 6, "below_70": 3, "assignment_id": sheet}
    assert "assignment_id" not in by_key["results:work-10"]["counts"]   # not from Lulia: as before


def test_make_a_reteach_runs_once_on_the_teachers_tap(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.tools import lulia_drafts
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _register

    teacher, class_id, sheet, source = _setup(monkeypatch)
    rec = _sql("""INSERT INTO google_integration_recommendations
                  (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
                  VALUES (gen_random_uuid(),%s,%s,%s,'classroom','results:work-9','reteach','Review class performance',
                          'detail','https://classroom.google.com/c/x',%s) RETURNING id::text""",
               source, teacher["teacher_id"], class_id, Json({"graded": 6, "below_70": 3, "assignment_id": sheet}))[0][0]
    calls = []

    async def fake_make(conn, teacher_id, cls, topic, codes, lead, count, prepared):
        calls.append((cls, topic, codes, count, prepared))
        made = _sql("""INSERT INTO assignments (class_id,teacher_id,title,output_template_id,output_format,status)
                       VALUES (%s,%s,'Reteach','worksheet','html','generating') RETURNING assignment_id::text""",
                    cls, teacher_id)[0][0]
        return {"assignment_id": made, "thread_id": "00000000-0000-0000-0000-0000000000aa"}

    monkeypatch.setattr(lulia_drafts, "_run_make", fake_make)
    client = TestClient(app, headers=_auth(teacher))
    first = client.post(f"/api/v1/integrations/google/recommendations/{rec}/reteach")
    assert first.status_code == 200, first.text
    assert first.json()["started"] is True
    assert calls == [(class_id, "Reteach of comparing fractions", ["5.NF.2"], lulia_drafts.RETEACH_QUESTIONS, False)]
    again = client.post(f"/api/v1/integrations/google/recommendations/{rec}/reteach")
    assert again.json()["started"] is False and len(calls) == 1
    counts = _sql("SELECT counts FROM google_integration_recommendations WHERE id = %s", rec)[0][0]
    assert counts["reteach_thread_id"] == "00000000-0000-0000-0000-0000000000aa" and "reteach_claim" not in counts

    # Another teacher cannot start it, and a card with no Lulia sheet has nothing to run.
    other = _register("classroom-reteach-other")
    assert client.post(f"/api/v1/integrations/google/recommendations/{rec}/reteach", headers=_auth(other)).status_code in (404, 409)
    plain = _sql("""INSERT INTO google_integration_recommendations
                    (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
                    VALUES (gen_random_uuid(),%s,%s,%s,'classroom','results:work-10','reteach','t','d','u',%s) RETURNING id::text""",
                 source, teacher["teacher_id"], class_id, Json({"graded": 6, "below_70": 3}))[0][0]
    assert client.post(f"/api/v1/integrations/google/recommendations/{plain}/reteach").status_code == 404


def test_a_refresh_keeps_the_reteach_already_made(monkeypatch):
    from tests.test_print_for_class import _sql

    teacher, class_id, sheet, source = _setup(monkeypatch)
    _sql("""INSERT INTO google_integration_recommendations
            (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
            VALUES (gen_random_uuid(),%s,%s,%s,'classroom','results:work-9','reteach','t','d','u',%s)""",
         source, teacher["teacher_id"], class_id,
         Json({"graded": 6, "below_70": 3, "assignment_id": sheet, "reteach_assignment_id": sheet, "reteach_thread_id": "t-1"}))
    rec = {"key": "results:work-9", "kind": "reteach", "title": "t", "detail": "new", "url": "u",
           "counts": {"graded": 7, "below_70": 4, "assignment_id": sheet}}
    _sql("""INSERT INTO google_integration_recommendations
            (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
            VALUES (gen_random_uuid(),%s,%s,%s,'classroom',%s,%s,%s,%s,%s,%s)
            ON CONFLICT (source_id,dedupe_key) DO UPDATE SET detail=EXCLUDED.detail,
                counts=EXCLUDED.counts || jsonb_strip_nulls(jsonb_build_object(
                    'reteach_assignment_id', google_integration_recommendations.counts->'reteach_assignment_id',
                    'reteach_thread_id', google_integration_recommendations.counts->'reteach_thread_id'))""",
         source, teacher["teacher_id"], class_id, rec["key"], rec["kind"], rec["title"], rec["detail"], rec["url"], Json(rec["counts"]))
    counts = _sql("SELECT counts FROM google_integration_recommendations WHERE source_id = %s", source)[0][0]
    assert counts["graded"] == 7 and counts["reteach_thread_id"] == "t-1"
