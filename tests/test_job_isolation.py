"""Tenant isolation at the durable handler boundary, with real restricted DB leases.

These exercise the worker side of Inngest delivery, after SDK authentication.
Provider, storage and model calls are never made.
"""
import asyncio
from contextlib import closing
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from src.lms_agents.inngest import functions as jobs
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.inngest.functions.plan_approval import _on_plan_failure
from src.lms_agents.inngest.ownership import owned_job, verified_owner
from src.lms_agents.routers import plans, videos
from src.lms_agents.tools import db, launch_limits
from tests.test_billing_isolation import accounts
from tests.test_database_isolation import isolated
from tests.test_inngest_threads import _FakeStep


def context(data):
    return SimpleNamespace(event=SimpleNamespace(data=data), step=_FakeStep())


def test_installed_sdk_can_dispatch_every_job_and_failure_handler():
    from inspect import signature, unwrap
    from importlib.metadata import version
    from src.lms_agents.inngest.functions.assignment_generation import _on_assignment_failure
    from src.lms_agents.inngest.functions.clip_generation import _on_clip_failure

    assert version("inngest") == "0.5.20"
    ctx = context({})
    callbacks = [job._handler for job in jobs.all_functions]
    callbacks.extend([_on_assignment_failure, _on_clip_failure, _on_plan_failure])
    for handler in callbacks:
        # The SDK invokes a single positional context. Test both sides of @owned_job.
        signature(handler, follow_wrapped=False).bind(ctx)
        signature(unwrap(handler)).bind(ctx)
    assert asyncio.run(jobs.smoke_test._handler(ctx)) == {
        "ok": True, "message": "Inngest is alive — Lulia LMS",
    }
    assert ctx.step.ran == ["echo"]


@pytest.fixture
def records(isolated, accounts):
    (a, _, _), (b, _, _) = isolated
    admin = accounts[2]
    # The shared fixture creates one class per teacher using the teacher UUID.
    aid, plan, clip, video, complete = (str(uuid4()) for _ in range(5))
    key = f"private/{a}/videos/{video}.mp4"
    with admin, admin.cursor() as cur:
        cur.execute("""INSERT INTO lesson_plans(plan_id,teacher_id,class_id,duration_type,status,plan_data)
                       VALUES (%s,%s,%s,'week','generating','{}')""", (plan, a, a))
        cur.execute("""INSERT INTO assignments(assignment_id,teacher_id,class_id,output_template_id,
                       output_format,title,status,work_order_id,plan_id) VALUES
                       (%s,%s,%s,'worksheet','html','Example','generating','wo-example',%s),
                       (%s,%s,%s,'worksheet','html','Source','complete',NULL,NULL)""",
                    (aid, a, a, plan, complete, a, a))
        cur.execute("""INSERT INTO videos(video_id,teacher_id,class_id,status,file_url,source_lane)
                       VALUES (%s,%s,%s,'processing',%s,'teacher_upload')""", (video, a, a, key))
        cur.execute("""INSERT INTO short_clips(clip_id,teacher_id,class_id,prompt,duration_sec,credits_charged,status)
                       VALUES (%s,%s,%s,'Example',8,1,'generating')""", (clip, a, a))
    base = {"class_id": a, "teacher_id": a}
    events = {
        "material": {"assignment_id": aid, "work_order": dict(base, work_order_id="wo-example", plan_id=plan)},
        "video": dict(base, assignment_id=complete),
        "plan": dict(base, plan_id=plan),
        "week": dict(base, week_start="2026-12-14"),
        "upload": dict(base, video_id=video, s3_key=key),
        "clip": dict(base, clip_id=clip, prompt="Example", duration_sec=8),
    }
    try:
        yield a, b, admin, events
    finally:
        with admin, admin.cursor() as cur:
            cur.execute("DELETE FROM videos WHERE teacher_id=%s", (a,))
            cur.execute("DELETE FROM short_clips WHERE teacher_id=%s", (a,))
            cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (a,))
            cur.execute("DELETE FROM lesson_plans WHERE teacher_id=%s", (a,))


def test_all_tenant_handlers_reject_other_teachers_before_first_step(records):
    a, b, _, events = records
    handlers = {
        "material": [jobs.assignment_generation, jobs.guide_generation,
                     jobs.key_terms_generation, jobs.slides_generation],
        "video": [jobs.video_generation], "clip": [jobs.clip_generation],
        "upload": [jobs.video_upload_processing], "week": [jobs.plan_ahead_week],
        "plan": [jobs.plan_approval],
    }
    for kind, event in events.items():
        assert verified_owner(kind, event) == a
        owner = event.get("work_order", event)
        for change in ({"teacher_id": b}, {"teacher_id": None}, {"class_id": b}, {"class_id": "invalid"}):
            data = dict(owner, **change)
            if kind == "material":
                data = dict(event, work_order=data)
            for job in handlers[kind]:
                ctx = context(data)
                result = asyncio.run(job._handler(ctx))
                assert result == {"status": "skipped"}
                assert ctx.step.ran == []


def test_stale_events_wrong_work_orders_and_mixed_claims(records):
    a, b, admin, events = records
    material = events["material"]
    assert verified_owner("material", dict(material, teacher_id=b)) is None
    assert verified_owner("material", dict(material, class_id=b)) is None
    for change in (dict(prepared=True), dict(work_order_id="another"), dict(output_template_id="other"),
                   dict(plan_id=b), dict(source_assignment_id=b)):
        assert verified_owner("material", dict(material, work_order=dict(material["work_order"], **change))) is None
    assert verified_owner("clip", dict(events["clip"], duration_sec=30)) is None
    assert verified_owner("upload", dict(events["upload"], s3_key="other.mp4")) is None
    assert verified_owner("upload", {"video_id": events["upload"]["video_id"]}) is None
    assert verified_owner("plan", {"plan_id": events["plan"]["plan_id"]}) is None
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE lesson_plans SET status='discarded' WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE videos SET status='ready' WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE short_clips SET status='complete' WHERE teacher_id=%s", (a,))
    for kind in ("plan", "material", "upload", "clip"):
        assert verified_owner(kind, events[kind]) is None
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (a,))
    assert verified_owner("week", events["week"]) is None


def _visible_teachers():
    with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT teacher_id::text FROM teachers")
        return [row[0] for row in cur.fetchall()]


def test_each_resume_rechecks_and_scopes_worker_threads(records):
    a, b, admin, events = records

    @owned_job("plan")
    async def worker(ctx):
        assert _visible_teachers() == [a]
        assert await asyncio.to_thread(_visible_teachers) == [a]
        return "ok"

    with db.teacher_scope(b):
        assert asyncio.run(worker(context(events["plan"]))) == "ok"
        assert _visible_teachers() == [b]
        with admin, admin.cursor() as cur:
            cur.execute("UPDATE lesson_plans SET status='complete' WHERE teacher_id=%s", (a,))
        assert asyncio.run(worker(context(events["plan"]))) == {"status": "skipped"}
        assert _visible_teachers() == [b]
    assert _visible_teachers() == []


def test_plan_failure_is_bound_to_original_owner_and_unfinished_plan(records):
    a, b, admin, events = records

    def fail(**change):
        event = {"name": "plan/approval.requested", "data": dict(events["plan"], **change)}
        asyncio.run(_on_plan_failure(context({"event": event})))
        with admin, admin.cursor() as cur:
            cur.execute("SELECT status FROM lesson_plans WHERE teacher_id=%s", (a,))
            return cur.fetchone()[0]

    assert fail(teacher_id=b) == fail(class_id=b) == fail(teacher_id=None) == "generating"
    assert fail() == "failed"
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE lesson_plans SET status='complete' WHERE teacher_id=%s", (a,))
    assert fail() == "complete"


def test_plan_and_video_dispatch_bind_persisted_class_and_owner(records, monkeypatch):
    a, b, admin, events = records
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE videos SET status='uploading' WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE lesson_plans SET status='suggested' WHERE teacher_id=%s", (a,))
    send = AsyncMock()
    monkeypatch.setattr(inngest_client, "send", send)
    monkeypatch.setattr(launch_limits, "check_pack_cap", lambda *_: None)
    monkeypatch.setattr(videos.storage, "exists", lambda *_: True)
    upload = videos.CompleteUploadRequest(video_id=events["upload"]["video_id"])
    plan = events["plan"]["plan_id"]
    with db.teacher_scope(b), closing(db.get_connection()) as conn:
        with pytest.raises(ValueError):
            asyncio.run(plans.start_plan_generation(plan, teacher_id=b))
        with pytest.raises(HTTPException) as error:
            asyncio.run(videos.upload_complete(upload, b, conn))
        assert error.value.status_code == 404
        send.assert_not_awaited()
    with db.teacher_scope(a), closing(db.get_connection()) as conn:
        asyncio.run(plans.start_plan_generation(plan, teacher_id=a))
        assert verified_owner("plan", send.await_args.args[0].data) == a
        asyncio.run(videos.upload_complete(upload, a, conn))
        assert send.await_args.args[0].data == events["upload"]
        assert verified_owner("upload", send.await_args.args[0].data) == a


def test_google_refresh_rechecks_opt_in_and_restores_context(isolated, accounts, monkeypatch):
    from datetime import date
    from src.lms_agents.tools import google_connections, google_integration_sync

    cron = import_module("src.lms_agents.inngest.functions.cron_google_integration_sync")
    (a, _, _), (b, _, _) = isolated
    admin = accounts[2]
    with admin, admin.cursor() as cur:
        for teacher in (a, b):
            cur.execute("""INSERT INTO google_integration_connections
                           (teacher_id, provider, google_subject, email, encrypted_tokens, granted_scopes,
                            revision, daily_enabled)
                           VALUES (%s,'drive',%s,'fixture@example.test','fixture','{}',%s,true)""",
                        (teacher, teacher, str(uuid4())))
    checked = []
    discovered = []
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: True)
    monkeypatch.setattr(google_integration_sync, "daily_local_date", lambda *_: date(2026, 12, 13))
    with db.teacher_scope(a), closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM security.google_schedules()")
        assert cur.fetchone() == (0,)

    def candidates():
        assert db._principal.get() == ("google_refresh", "")
        assert _visible_teachers() == []
        with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
            cur.execute("SELECT encrypted_tokens FROM google_integration_connections")
            assert cur.fetchall() == []
        matches = google_integration_sync.daily_candidates()
        discovered.append({row[0] for row in matches if row[0] in (a, b)})
        # Simulate candidates checkpointed before a teacher changed their settings.
        return [[a, "drive", "2026-12-13"], [b, "drive", "2026-12-13"], [a, "classroom", "2026-12-13"]]

    async def refresh(teacher, provider, daily_day):
        assert await asyncio.to_thread(_visible_teachers) == [teacher]
        checked.append((teacher, provider))
        return {"updated": 1}

    monkeypatch.setattr(cron, "daily_candidates", candidates)
    monkeypatch.setattr(cron, "refresh_sources", refresh)
    job = jobs.google_integration_sync_cron
    asyncio.run(job._handler(context({})))
    assert checked == [(a, "drive"), (b, "drive")]
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE google_integration_connections SET daily_enabled=false WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE google_integration_connections SET status='reconnect' WHERE teacher_id=%s", (b,))
    asyncio.run(job._handler(context({})))
    assert len(checked) == 2
    assert discovered == [{a, b}, set()]
    assert _visible_teachers() == []


def test_classroom_watch_rechecks_access_and_isolates_status_checks(records, monkeypatch):
    from src.lms_agents.tools import classroom_poll, google_connections

    a, b, admin, events = records
    assignment = events["material"]["assignment_id"]
    revision = str(uuid4())
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE classes SET classroom_watch_enabled=true WHERE teacher_id=%s", (a,))
        cur.execute("""INSERT INTO google_integration_connections
                       (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision,daily_enabled)
                       VALUES (%s,'classroom','fixture','fixture@example.test','fixture','{}',%s,false)""",
                    (a, revision))
        cur.execute("""INSERT INTO google_integration_sources(id,teacher_id,provider,class_id,external_id,name,url)
                       VALUES (gen_random_uuid(),%s,'classroom',%s,'course','Math','https://classroom.google.com')""",
                    (a, a))
        cur.execute("""INSERT INTO classroom_watches
                       (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,until_at)
                       VALUES (%s,%s,'course','work',%s,'Math',now(),now()+interval '30 days')""", (a, a, assignment))

    with db.teacher_scope(b), closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM security.classroom_watch_teachers()")
        assert cur.fetchall() == []
        cur.execute("UPDATE classroom_watches SET snapshot='{}' WHERE teacher_id=%s", (a,))
        assert cur.rowcount == 0

    discovery = classroom_poll.candidates
    discovered, checked = [], []

    def candidates():
        assert db._principal.get() == ("google_refresh", "")
        with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
            cur.execute("SELECT snapshot FROM classroom_watches")
            assert cur.fetchall() == []
        discovered.append(set(discovery()) & {a, b})
        # Replay a saved list even after the job has run or permission was withdrawn.
        return [b, a]

    async def api_for(teacher_id, provider, *, expected_revision):
        assert await asyncio.to_thread(_visible_teachers) == [a]
        checked.append((teacher_id, provider, str(expected_revision)))
        return SimpleNamespace(pages=AsyncMock(return_value=[]))

    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "classroom")
    monkeypatch.setattr(classroom_poll, "candidates", candidates)
    monkeypatch.setattr(classroom_poll, "api_for", api_for)
    job = jobs.classroom_watch_cron
    assert job in jobs.all_functions
    with db.teacher_scope(b):
        assert asyncio.run(job._handler(context({}))) == {"checked": 1, "failed": 0}
        assert _visible_teachers() == [b]
    assert asyncio.run(job._handler(context({}))) == {"checked": 0, "failed": 0}

    with admin, admin.cursor() as cur:
        cur.execute("UPDATE classroom_watches SET attempted_at=now()-interval '2 hours' WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE classes SET classroom_watch_enabled=false WHERE teacher_id=%s", (a,))
    assert verified_owner("classroom_watch", {"teacher_id": a}) is None
    asyncio.run(job._handler(context({})))
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE classes SET classroom_watch_enabled=true WHERE teacher_id=%s", (a,))
        cur.execute("UPDATE google_integration_connections SET status='reconnect' WHERE teacher_id=%s", (a,))
    assert verified_owner("classroom_watch", {"teacher_id": a}) is None
    asyncio.run(job._handler(context({})))
    with admin, admin.cursor() as cur:
        cur.execute("UPDATE google_integration_connections SET status='connected' WHERE teacher_id=%s", (a,))
        cur.execute("DELETE FROM google_integration_sources WHERE teacher_id=%s", (a,))
    asyncio.run(job._handler(context({})))
    assert discovered == [{a}, set(), set(), set(), set()]
    assert checked == [(a, "classroom", revision)]
    assert _visible_teachers() == []


def test_form_watch_checks_drive_ownership_and_rejects_stale_results(records, monkeypatch):
    from datetime import datetime, timezone
    from src.lms_agents.tools import classroom_poll, classroom_watch, google_connections
    from src.lms_agents.tools.google_integration_sync import transaction

    a, b, admin, events = records
    assignment = events["video"]["assignment_id"]
    submission, drive, replacement = (str(uuid4()) for _ in range(3))
    with admin, admin.cursor() as cur:
        # Both teachers have authorized the same Google account. A job can only use its owner's grant.
        cur.execute("""INSERT INTO google_integration_connections
                       (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
                       VALUES (%s,'classroom','same','a@example.test','fixture','{}',gen_random_uuid()),
                              (%s,'drive','same','a@example.test','fixture','{}',%s),
                              (%s,'drive','same','a@example.test','fixture','{}',gen_random_uuid())""",
                    (a, a, drive, b))
        cur.execute("""INSERT INTO google_integration_sources(id,teacher_id,provider,class_id,external_id,name,url)
                       VALUES (gen_random_uuid(),%s,'classroom',%s,'course','Math','https://classroom.google.com')""",
                    (a, a))
        cur.execute("""INSERT INTO submissions(submission_id,assignment_id,class_id,status)
                       VALUES (%s,%s,%s,'graded')""", (submission, assignment, a))
        cur.execute("""INSERT INTO classroom_papers(teacher_id,class_id,assignment_id,course_id,coursework_id,
                       google_submission_id,person_key,file_url,submission_id,graded_at)
                       VALUES (%s,%s,%s,'course','quiz','sub','fixture',
                               'https://docs.google.com/forms/d/selected-form/edit#response=first',
                               %s,now()-interval '1 day')""", (a, a, assignment, submission))
    try:
        monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: True)
        rows = [{"responseId": "new-response", "lastSubmittedTime": datetime.now(timezone.utc).isoformat()}]
        api = AsyncMock(return_value=SimpleNamespace(pages=AsyncMock(return_value=rows)))
        monkeypatch.setattr(classroom_poll, "api_for", api)
        with db.teacher_scope(a):
            classroom_watch.set_enabled(a, a, True)
            [regular] = classroom_watch.due(a)
            assert not regular["form_id"] and not regular["drive_revision"]
            classroom_watch.set_enabled(a, a, True, forms_enabled=True)
            [original] = classroom_watch.due(a)
            assert original["form_id"] == "selected-form" and original["drive_revision"] == drive

            with admin, admin.cursor() as cur:
                cur.execute("UPDATE google_integration_connections SET revision=%s WHERE teacher_id=%s "
                            "AND provider='drive'", (replacement, a))
            assert not classroom_watch.record_poll(a, original, rows)
            [current] = classroom_watch.due(a)
            assert current["drive_revision"] == replacement

            with admin, admin.cursor() as cur:
                cur.execute("UPDATE google_integration_connections SET google_subject='other' WHERE teacher_id=%s "
                            "AND provider='drive'", (a,))
            assert not classroom_watch.record_poll(a, current, rows)
            [mismatch] = classroom_watch.due(a)
            assert mismatch["form_id"] == "selected-form" and mismatch["drive_revision"] is None
            assert asyncio.run(classroom_poll.poll_teacher(a)) == {"checked": 0, "failed": 1}
            api.assert_not_awaited()

            with admin, admin.cursor() as cur:
                cur.execute("UPDATE google_integration_connections SET google_subject='same' WHERE teacher_id=%s "
                            "AND provider='drive'", (a,))
                cur.execute("UPDATE classroom_watches SET attempted_at=NULL WHERE teacher_id=%s", (a,))
            assert asyncio.run(classroom_poll.poll_teacher(a)) == {"checked": 1, "failed": 0}
            api.assert_awaited_once_with(a, "drive", expected_revision=replacement)
            assert classroom_watch.listed(a, a)[("course", "quiz")]["pending"] == 1

        with admin, admin.cursor() as cur:
            cur.execute("UPDATE classroom_watches SET attempted_at=NULL WHERE teacher_id=%s", (a,))
        with db.teacher_scope(a):
            [in_flight] = classroom_watch.due(a)
        with db.teacher_scope(b), transaction() as cur:
            assert classroom_watch.due(a) == []
            assert classroom_watch.listed(a, a) == {}
            assert classroom_watch.alerts(cur, a, a) == (False, [])
            assert not classroom_watch.record_poll(a, in_flight, [])
        with db.teacher_scope(a):
            classroom_watch.set_enabled(a, a, True, forms_enabled=False)
            assert not classroom_watch.record_poll(a, in_flight, rows)
            [regular] = classroom_watch.due(a)
            assert not regular["form_id"] and not regular["drive_revision"]
            assert classroom_watch.listed(a, a)[("course", "quiz")]["pending"] == 0
            classroom_watch.set_enabled(a, a, True, forms_enabled=True)
            assert not classroom_watch.record_poll(a, in_flight, rows)
    finally:
        with admin, admin.cursor() as cur:
            cur.execute("DELETE FROM submissions WHERE submission_id=%s", (submission,))


def test_automatic_slides_watch_requires_the_owners_current_drive_consent(records, monkeypatch):
    from src.lms_agents.tools import classroom_poll, classroom_watch, google_connections, slides_watch
    from src.lms_agents.tools.google_integration_sync import SyncError, transaction

    a, b, admin, events = records
    assignment = events["video"]["assignment_id"]
    classroom, drive, replacement = (str(uuid4()) for _ in range(3))
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: True)
    with admin, admin.cursor() as cur:
        # Neither class has quiz alerts on. Only the other teacher has accepted Drive checks.
        cur.execute("""INSERT INTO google_integration_connections
                       (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision,slides_consent_at)
                       VALUES (%s,'classroom','same','a@example.test','fixture','{}',%s,NULL),
                              (%s,'drive','same','a@example.test','fixture','{}',%s,NULL),
                              (%s,'drive','same','a@example.test','fixture','{}',gen_random_uuid(),now())""",
                    (a, classroom, a, drive, b))
        cur.execute("""INSERT INTO google_integration_sources(id,teacher_id,provider,class_id,external_id,name,url)
                       VALUES (gen_random_uuid(),%s,'classroom',%s,'course','Math','https://classroom.google.com')""",
                    (a, a))
        cur.execute("""INSERT INTO classroom_watches
                       (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,until_at,slides_auto)
                       VALUES (%s,%s,'course','slides',%s,'Math',now(),NULL,true)""", (a, a, assignment))

    def scheduler():
        db.set_maintenance_context("google_refresh")
        return set(classroom_poll.candidates()) & {a, b}

    def discovered():
        return asyncio.run(asyncio.to_thread(scheduler))

    assert not discovered()
    with db.teacher_scope(b), pytest.raises(SyncError, match="Class not found"):
        classroom_watch.consent(a, a)
    with db.teacher_scope(a), transaction() as cur:
        [notice] = classroom_watch.alerts(cur, a, a)[1]
        assert notice["consent_required"]
    with db.teacher_scope(b), pytest.raises(SyncError, match="Class not found"):
        classroom_watch.dismiss(a, a, [notice["version"]])
    with db.teacher_scope(a):
        assert classroom_watch.dismiss(a, a, [notice["version"]]) == {"dismissed": 1, "changed": 0}
        assert not classroom_watch.due(a)
        assert classroom_watch.consent(a, a)["slides_watch_enabled"]
        [watch] = classroom_watch.due(a)
        assert watch["slides_direct"] and watch["revision"] == classroom and watch["drive_revision"] == drive
        assert watch["assignment_id"] == assignment and watch["class_id"] == a
    assert verified_owner("classroom_watch", {"teacher_id": a}) == a
    assert verified_owner("classroom_watch", {"teacher_id": b}) is None

    completed = {"id": "copy", "state": "CREATED", "slide_check": {"metadata": "version", "answers": "digest"}}
    with db.teacher_scope(a):
        assert discovered() == {a}
        assert classroom_watch.record_poll(a, watch, ([completed], 1, False))
        assert slides_watch.completed(a, a, "course", "slides", completed)
        [continuation] = classroom_watch.due(a)
        assert continuation["slides_cursor"] == 1
    with db.teacher_scope(b), transaction() as cur:
        assert discovered() == {a} and _visible_teachers() == [b]
        assert not classroom_watch.due(a)
        assert not slides_watch.completed(a, a, "course", "slides", completed)
        assert classroom_watch.alerts(cur, a, a) == (False, [])
        assert not classroom_watch.record_poll(a, continuation, ([], 0, False))

    with db.teacher_scope(a):
        with admin, admin.cursor() as cur:
            cur.execute("UPDATE google_integration_connections SET revision=%s WHERE teacher_id=%s AND provider='drive'",
                        (replacement, a))
        assert not classroom_watch.record_poll(a, continuation, ([], 0, False))
        [current] = classroom_watch.due(a)
        assert current["drive_revision"] == replacement
        for subject, status, consent in (("other", "connected", True), ("same", "reconnect", True),
                                         ("same", "connected", False)):
            with admin, admin.cursor() as cur:
                cur.execute("""UPDATE google_integration_connections SET google_subject=%s,status=%s,
                               slides_consent_at=CASE WHEN %s THEN now() END WHERE teacher_id=%s AND provider='drive'""",
                            (subject, status, consent, a))
            assert not discovered() and not classroom_watch.due(a)
            assert not classroom_watch.record_poll(a, current, ([], 0, False))
        assert slides_watch.completed(a, a, "course", "slides", completed)
        classroom_watch.consent(a, a)
        assert not classroom_watch.record_poll(a, current, ([], 0, False))
        [resumed] = classroom_watch.due(a)
        with admin, admin.cursor() as cur:
            cur.execute("UPDATE teachers SET account_status='suspended' WHERE teacher_id=%s", (a,))
        assert verified_owner("classroom_watch", {"teacher_id": a}) is None
        assert not discovered() and not classroom_watch.due(a)
        assert not classroom_watch.record_poll(a, resumed, ([], 0, False))
    assert _visible_teachers() == []
