from datetime import date, datetime, timezone
from unittest import TestCase

from src.lms_agents.tools.google_integration_sync import (
    aggregate_returned_grades, classwork_window, coursework_payload,
    daily_local_date, drive_signals, grade_recommendation,
)


class GoogleIntegrationSyncRules(TestCase):
    def test_only_returned_assigned_grades_and_never_identifiers(self):
        grades = [
            {"state": "RETURNED", "assignedGrade": score, "userId": f"student-{score}"}
            for score in [0, 31, 33, 40, 50]
        ]
        grades.extend([
            {"state": "TURNED_IN", "assignedGrade": 10},
            {"state": "RETURNED", "draftGrade": 10},
            {"state": "RETURNED", "assignedGrade": True},
        ])
        totals = aggregate_returned_grades(grades, 50)
        self.assertEqual(totals, {"graded": 5, "below_70": 3})
        self.assertIsNotNone(grade_recommendation(totals))
        self.assertIsNone(grade_recommendation({"graded": 4, "below_70": 4}))
        self.assertIsNone(grade_recommendation({"graded": 8, "below_70": 1}))
        self.assertIsNotNone(grade_recommendation({"graded": 8, "below_70": 2}))

    def test_classwork_window(self):
        today = date(2026, 11, 24)
        self.assertEqual(classwork_window(
            {"creationTime": "2020-11-01T00:00:00Z", "dueDate": {"year": 2026, "month": 11, "day": 30}},
            today,
        ), (False, True))
        self.assertEqual(classwork_window({"creationTime": "2026-10-27T00:00:00Z"}, today), (True, False))
        self.assertEqual(classwork_window({"creationTime": "2026-10-26T00:00:00Z"}, today), (False, False))

    def test_drive_signals_do_not_include_body_and_compatible_pacing_parses(self):
        result = drive_signals(
            "unit,title,objective,periods,target_standards\nFractions,Compare Fractions,Use models,2,5.NF.1",
            is_csv=True,
        )
        self.assertEqual(result["lessons"][0]["title"], "Compare Fractions")
        self.assertEqual(result["standards"], ["5.NF.1"])
        self.assertEqual(result["pacing"]["units"][0]["lessons"][0]["periods"], 2)
        document = drive_signals("# Fractions\nUnstructured body text that should not be kept.\n2026-11-24 5.NF.1")
        self.assertEqual(document["lessons"][0]["title"], "Fractions")
        self.assertEqual(document["dates"], ["2026-11-24"])
        self.assertNotIn("Unstructured body", repr(document))

    def test_daily_deduplication_day_is_local(self):
        now = datetime(2026, 11, 24, 11, 10, tzinfo=timezone.utc)
        self.assertEqual(daily_local_date(now, "America/New_York"), date(2026, 11, 24))
        self.assertIsNone(daily_local_date(now, "America/Los_Angeles"))

    def test_draft_payload_never_publishes_and_pdf_has_view_sharing(self):
        link = coursework_payload("Practice", link="https://lulia.example/play/abc")
        self.assertEqual(link["state"], "DRAFT")
        self.assertEqual(link["materials"], [{"link": {"url": "https://lulia.example/play/abc"}}])
        pdf = coursework_payload("Practice", file_id="file")
        self.assertEqual(pdf["materials"], [{"driveFile": {"driveFile": {"id": "file"}, "shareMode": "VIEW"}}])
        with self.assertRaises(ValueError):
            coursework_payload("Practice", link="http://insecure.example")


from src.lms_agents.tools import google_integration_sync as sync


def run_fake_io(coroutine):
    """Resolve local fake responses without opening an event-loop socket."""
    from contextlib import closing

    with closing(coroutine):
        try:
            coroutine.send(None)
        except StopIteration as result:
            return result.value
    raise AssertionError("A fake Google API suspended unexpectedly.")


class ClassroomAggregation(TestCase):
    def test_requests_and_retains_only_necessary_grade_data(self):
        class FakeAPI:
            async def pages(self, url, key, params):
                if key == "courses":
                    return [{"id": "course", "name": "Math"}]
                if key == "courseWork":
                    return [{
                        "id": "assignment",
                        "title": "Fractions",
                        "creationTime": "2026-11-23T00:00:00Z",
                        "dueDate": {"year": 2026, "month": 11, "day": 28},
                        "maxPoints": 10,
                        "alternateLink": "https://classroom.google.com/c/course/a/assignment/details",
                    }]
                self_fields = params["fields"]
                if self_fields != "nextPageToken,studentSubmissions(state,assignedGrade)":
                    raise AssertionError(f"Requested unexpected grade data: {self_fields}")
                return [
                    {"state": "RETURNED", "assignedGrade": score, "studentId": "unexpected-identifier"}
                    for score in (2, 3, 8, 9, 9)
                ]

        _, data, recs = run_fake_io(sync._read_classroom(FakeAPI(), {"external_id": "course"}, date(2026, 11, 24)))
        self.assertEqual(data["assignments"][0]["counts"], {"graded": 5, "below_70": 2})
        self.assertEqual([rec["kind"] for rec in recs], ["upcoming", "performance"])
        self.assertNotIn("unexpected-identifier", repr((data, recs)))
        self.assertNotIn("Fractions", sync.planner_note("upcoming", {}))

    def test_unchanged_drive_file_is_not_downloaded(self):
        class FakeAPI:
            async def json(self, method, url, params):
                return {"id": "doc", "name": "Pacing", "mimeType": sync.DRIVE_DOC, "version": "3"}

        item, data, recs = run_fake_io(sync._read_drive(FakeAPI(), {"external_id": "doc", "version": "3"}))
        self.assertEqual(item["version"], "3")
        self.assertIsNone(data)
        self.assertEqual(recs, [])

    def test_retained_pacing_metadata_is_stable_between_checks(self):
        from httpx import Response

        class FakeAPI:
            async def json(self, method, url, params):
                return {"id": "sheet", "name": "Pacing", "mimeType": sync.DRIVE_SHEET, "version": "4"}

            async def request(self, method, url, params):
                if params != {"mimeType": "text/csv"}:
                    raise AssertionError(f"Expected first-sheet CSV export: {params}")
                return Response(200, content=b"unit,title,objective,periods\nFractions,Compare,Use models,2")

        source = {"external_id": "sheet", "version": None}
        _, first, _ = run_fake_io(sync._read_drive(FakeAPI(), source))
        _, second, retry_recs = run_fake_io(sync._read_drive(FakeAPI(), {**source, "data": first, "version": "3"}))
        self.assertEqual(first["pacing"], second["pacing"])
        self.assertEqual(retry_recs, [])


class ClassroomDraftRecovery(TestCase):
    def test_recovery_waits_for_inflight_attempt_and_recent_uncertain_result(self):
        from datetime import timedelta

        now = datetime(2026, 11, 24, 15, tzinfo=timezone.utc)
        for status in ("creating", "uncertain"):
            self.assertFalse(sync.draft_recovery_ready(status, now - timedelta(minutes=2), now=now))
            self.assertTrue(sync.draft_recovery_ready(status, now - timedelta(minutes=5), now=now))
        self.assertFalse(sync.draft_recovery_ready("created", now - timedelta(days=1), now=now))

    def test_recovery_only_links_same_app_course_title_material_and_attempt(self):
        receipt = {
            "title": "Fractions warm-up",
            "material": {"link": {"url": "https://lulia.example/worksheet"}},
            "created_at": datetime(2026, 11, 24, 15, tzinfo=timezone.utc),
        }
        coursework = {
            "associatedWithDeveloper": True, "courseId": "123", "creationTime": "2026-11-24T15:00:05Z",
            "id": "456", "state": "PUBLISHED", "title": receipt["title"],
            "materials": [{"link": {"url": "https://lulia.example/worksheet", "title": "Student Link"}}],
        }
        self.assertTrue(sync.matches_draft_receipt(coursework, "123", receipt))
        for key, value in (
            ("associatedWithDeveloper", False), ("courseId", "other"), ("title", "Wrong"),
            ("materials", [{"link": {"url": "https://other.example/"}}]),
            ("creationTime", "2026-11-23T12:00:00Z"), ("state", "DELETED"),
        ):
            self.assertFalse(sync.matches_draft_receipt({**coursework, key: value}, "123", receipt), key)


class GoogleTransport(TestCase):
    def test_decoded_body_does_not_retain_wire_compression_headers(self):
        import gzip
        from contextlib import asynccontextmanager
        from unittest.mock import patch

        import httpx

        body = b'{"ok":true}'

        class Client:
            def __init__(self, **_):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

            @asynccontextmanager
            async def stream(self, *_args, **_kwargs):
                compressed = gzip.compress(body)
                yield httpx.Response(200, headers={
                    "Content-Encoding": "gzip",
                    "Content-Length": str(len(compressed)),
                    "Content-Type": "application/json",
                }, content=compressed)

        with patch.object(httpx, "AsyncClient", Client):
            response = run_fake_io(sync.GoogleAPI("fake-token").request("GET", "https://www.googleapis.com/drive/v3/files"))
        self.assertEqual(response.content, body)
        self.assertNotIn("content-encoding", response.headers)
        self.assertEqual(response.headers["content-length"], str(len(body)))


class ClassroomNativeFormRecovery(TestCase):
    def test_accepts_native_google_forms_and_flags_unproven_candidates(self):
        receipt = {
            "title": "Quiz",
            "material": {"link": {"url": "https://docs.google.com/forms/d/form_id/viewform"}},
            "created_at": datetime(2026, 11, 24, 15, tzinfo=timezone.utc),
        }
        native = {
            "associatedWithDeveloper": True, "courseId": "123", "creationTime": "2026-11-24T15:00:05Z",
            "id": "456", "state": "DRAFT", "title": "Quiz",
            "materials": [{"form": {"formUrl": "https://docs.google.com/forms/d/form_id/edit"}}],
        }
        self.assertTrue(sync.matches_draft_receipt(native, "123", receipt))
        different = {**native, "materials": [{"form": {"formUrl": "https://docs.google.com/forms/d/e/published_id/viewform"}}]}
        self.assertFalse(sync.matches_draft_receipt(different, "123", receipt))
        self.assertTrue(sync.possible_draft_receipt_match(different, "123", receipt))
        far_later = {**different, "creationTime": "2026-11-24T17:00:00Z"}
        self.assertFalse(sync.possible_draft_receipt_match(far_later, "123", receipt))
