"""Low Classroom grades on a sheet sent from Lulia name the sheet for review."""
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
    assert lulia["kind"] == "performance" and "reteach" not in lulia["detail"].lower()
    assert "your Lulia sheet “Comparing fractions” (5.NF.2)" in lulia["detail"]
    assert lulia["counts"] == {"graded": 6, "below_70": 3, "assignment_id": sheet}
    assert "assignment_id" not in by_key["results:work-10"]["counts"]   # not from Lulia: as before


def test_a_cached_reteach_card_is_read_only_class_performance(monkeypatch):
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth

    teacher, class_id, sheet, source = _setup(monkeypatch)
    rec = _sql(
        """INSERT INTO google_integration_recommendations
           (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
           VALUES (gen_random_uuid(),%s,%s,%s,'classroom','results:work-9','reteach','Review class performance',
                   %s,'https://classroom.google.com/c/x',%s) RETURNING id::text""",
        source, teacher["teacher_id"], class_id,
        "3 of 6 returned grades on your Lulia sheet “Comparing fractions” (5.NF.2) are below 70%. "
        "Make a reteach for it, or review the assignment first.",
        Json({"graded": 6, "below_70": 3, "assignment_id": sheet, "reteach_thread_id": "t-1"}),
    )[0][0]

    cards = sync.recommendations(teacher["teacher_id"], class_id)
    assert len(cards) == 1 and str(cards[0]["id"]) == rec
    assert cards[0]["kind"] == "performance" and "3 of 6 returned grades" in cards[0]["detail"]
    assert "“Comparing fractions” (5.NF.2)" in cards[0]["detail"] and "reteach" not in cards[0]["detail"].lower()
    assert cards[0]["counts"] == {"graded": 6, "below_70": 3, "assignment_id": sheet}
    client = TestClient(app, headers=_auth(teacher))
    assert client.post(f"/api/v1/integrations/google/recommendations/{rec}/reteach").status_code == 404
