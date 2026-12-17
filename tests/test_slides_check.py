"""Direct Slides checks against real student decks and an in-memory Drive."""
from __future__ import annotations

import asyncio
import re
import uuid

import pytest

from src.lms_agents.tools import classroom_work as work
from src.lms_agents.tools import office_reader, own_slides, slide_answers as sa, slides_check as check
from src.lms_agents.tools.google_integration_sync import DRIVE, SyncError
from tests.test_classroom_work import FakeGoogle, MATH, MATH_KEY, _copy, _full, _kid, _read, _row, _slide
from tests.test_own_slides import _layout, morning_work, student_copy


class Drive(FakeGoogle):
    def __init__(self, row, *students, own=False):
        super().__init__(row, list(students), material="assigned")
        self.sheet = {"assignment_id": str(uuid.uuid4()), "own": own}
        self.files = {"assigned": {"variant": "classroom-s3" if row.get("legacy_math") else "classroom"}}
        self.lookups = []

    async def json(self, method, url, params=None):
        assert method == "GET" and url.startswith(f"{DRIVE}/files/")
        assert params == {"fields": "id,mimeType,modifiedTime,trashed", "supportsAllDrives": "true"}
        self.lookups.append(url.rsplit("/", 1)[1])
        return await super().json(method, url, params=params)

    async def request(self, method, url, params=None, timeout=None):
        assert method == "GET" and url.startswith(f"{DRIVE}/files/")
        if url.endswith("/export"):
            assert params == {"mimeType": work.PPTX}
        else:
            assert params == {"alt": "media", "supportsAllDrives": "true"}
        return await super().request(method, url, params=params, timeout=timeout)

    def check(self, previous=None, submission=None):
        return asyncio.run(check.check_copy(
            self, submission or self.submission(self.students[0]), self.sheet,
            self.row, self.coursework(), self.files, previous,
        ))


def test_final_answers_only_and_scoped_to_one_submission():
    read = sa.Answers(answers={3: "0", 1: "a   word"}, found=2)
    key = check.fingerprint(read, "first")
    assert key and key != check.fingerprint(read, "second")
    read.answers = {1: "a\nword", 3: "0"}
    read.work = {3: ["scratch"]}
    read.notes = {1: [sa.MORE_TYPING]}
    assert check.fingerprint(read, "first") == key
    read.notes[3] = [sa.OUTSIDE]
    assert check.fingerprint(read, "first") is None
    read.notes.clear()
    read.answers[3] = " \u200b\ufeff"
    assert check.fingerprint(read, "first") is None
    assert check.fingerprint(sa.Answers(), "first") is None


def test_unchanged_files_use_metadata_and_cosmetic_edits_do_not_change_answers():
    row = _row()
    kid = _kid(1, "Ava Stone", _copy(row), state="CREATED")
    drive = Drive(row, kid)
    blank = drive.check()
    assert blank["answers"] is None
    assert drive.exported == ["assigned", kid["file"]]
    assert drive.check(blank)["answers"] is None
    assert drive.exported == ["assigned", kid["file"]]

    # A wrong answer counts. This is a completion check, without a grade.
    answers = {1: "chloroplast", 2: "0", 3: "Robert Hooke"}
    kid.update(modified="t2", data=_copy(row, answers))
    first = drive.check(blank)
    read = _read(row, kid["data"])
    assert first["content_hash"] == work._fingerprint(read)
    assert first["answers"] == check.fingerprint(read, kid["id"])
    assert set(first) == {"metadata", "answers", "content_hash"}
    assert all(re.fullmatch("[0-9a-f]{40,64}", v) for v in first.values())

    kid.update(modified="t3", data=_copy(row, {**answers, 3: " Robert   Hooke "}, name="Different name"))
    second = drive.check(first)
    assert second["metadata"] != first["metadata"] and second["answers"] == first["answers"]
    kid.update(modified="t4", data=_full(row))
    third = drive.check(second)
    assert third["answers"] and third["answers"] != second["answers"]
    count = len(drive.exported)
    cached = drive.check({**third, "pending": True})
    assert cached == {"metadata": third["metadata"], "answers": third["answers"]}
    assert len(drive.exported) == count


def test_concurrent_copies_share_template_and_a_deleted_question_or_outside_answer_is_incomplete():
    def drop(prs):
        slides = prs.slides._sldIdLst
        slides.remove(list(slides)[2])

    def outside(prs):
        line = next(s for s in _slide(prs, 2).shapes if s.has_text_frame and s.text_frame.text.startswith("How many cells"))
        line.text_frame.text += " TWELVE"

    row = _row()
    answers = {1: "chloroplast", 2: "12", 3: "Hooke"}
    drive = Drive(row, _kid(1, "A", _copy(row, answers, change=drop)),
                  _kid(2, "B", _copy(row, {1: "chloroplast", 3: "Hooke"}, change=outside)),
                  _kid(3, "C", _copy(row, answers)))

    async def all_copies():
        lock = asyncio.Lock()
        return await asyncio.gather(*(check.check_copy(
            drive, drive.submission(kid), drive.sheet, row, drive.coursework(), drive.files, template_lock=lock,
        ) for kid in drive.students))

    deleted, nearby, complete = asyncio.run(all_copies())
    assert deleted["answers"] is None and nearby["answers"] is None and complete["answers"]
    assert drive.exported.count("assigned") == 1


def test_legacy_math_fallback_needs_every_final_answer_even_with_steps():
    row = _row(MATH, "Math", MATH_KEY, legacy_math="steps")
    kid = _kid(1, "A", _copy(row, {1: "3/4"}, steps={2: ["8", "3+4=7"]}), state="RECLAIMED_BY_STUDENT")
    drive = Drive(row, kid)
    drive.open.remove("assigned")
    partial = drive.check()
    assert partial["answers"] is None
    kid.update(modified="t2", data=_copy(row, {1: "3/4", 2: "7/8"}))
    assert drive.check(partial)["answers"]


def test_teacher_slides_only_require_the_boxes_in_the_saved_key():
    given = morning_work(placeholder="Type here")
    layout = _layout(given)

    def own_row(*numbers):
        questions, key = own_slides.key_columns(layout, {n: {"points": 1, "answer": "key"} for n in numbers})
        return {"questions": questions, "answer_key": key, "content_json": {"own_slides": layout}}

    kid = _kid(1, "A", student_copy({2: "gravity", 7: "6"}, data=given))
    drive = Drive(own_row(2, 7), kid, own=True)
    result = drive.check()
    read = own_slides.read_copy(kid["data"], layout, {2, 7})
    assert result["answers"] and result["answers"] == check.fingerprint(read, kid["id"])
    assert result["content_hash"] == work._fingerprint(read, drive.row["answer_key"])
    assert drive.exported == [kid["file"]]
    drive.row = own_row(2, 7, 9)
    updated = drive.check(result)
    assert updated["metadata"] != result["metadata"] and updated["answers"] is None
    assert drive.exported == [kid["file"], kid["file"]]


def test_scoped_attachments_and_teacher_grading_select_the_same_readable_copy():
    def drop(prs):
        slides = prs.slides._sldIdLst
        slides.remove(list(slides)[2])

    row = _row()
    first = _kid(1, "A", _copy(row, {1: "a", 3: "c"}, change=drop), modified="t9")
    second = _kid(2, "A", _full(row), mime=work.PPTX, modified="t2")
    drive = Drive(row, first, second)
    submission = drive.submission(first)
    attachments = submission["assignmentSubmission"]["attachments"]
    attachments.extend(drive.submission(second)["assignmentSubmission"]["attachments"])
    attachments.extend([{"driveFile": {"id": "../unsafe"}}, {"driveFile": {"id": "other_doc"}}])
    result = drive.check(submission=submission)
    assert drive.lookups == [first["file"], second["file"], "assigned"]
    opened = [(copy, asyncio.run(work._open_file(drive, copy["id"]))) for copy in work._copies(submission)]
    read, file = asyncio.run(check.read_copy(drive, drive.sheet, row, drive.coursework(), drive.files, opened))
    assert file["id"] == second["file"]
    assert result["answers"] == check.fingerprint(read, submission["id"]) and result["answers"]
    assert result["metadata"] == check.metadata(opened, row)
    # Changing an older attachment must be detected even when the maximum time is unchanged.
    second.update(data=_copy(row), modified="t3")
    assert drive.check(result, submission)["answers"] is None


def test_unavailable_or_damaged_copies_are_not_mistaken_for_blanks(monkeypatch):
    kid = _kid(1, "A", b"not a presentation", state="NEW", open=False)
    drive = Drive(_row(), kid)
    assert drive.check() is None and not drive.lookups
    kid.update(state="CREATED")
    assert drive.check() is None and not drive.exported
    drive.open.add(kid["file"])
    kid.update(mime="application/pdf")
    with pytest.raises(SyncError, match="question slides"):
        drive.check()
    assert not drive.exported
    kid.update(mime=work.SLIDES)
    with pytest.raises(SyncError, match="question slides"):
        drive.check()
    kid["data"] = _full()
    monkeypatch.setattr(office_reader, "MAX_UNPACKED_BYTES", 1)
    with pytest.raises(SyncError, match="question slides"):
        drive.check()


def test_missing_time_never_skips_a_read_and_lost_connection_propagates(monkeypatch):
    kid = _kid(1, "A", _full(), modified="")
    drive = Drive(_row(), kid)
    checked = drive.check()
    assert checked["metadata"] is None and checked["answers"]
    assert drive.check(checked) == checked
    assert drive.exported.count(kid["file"]) == 2

    async def revoked(*args, **kwargs):
        raise SyncError("stale", "The Google connection changed.", 409)

    monkeypatch.setattr(drive, "request", revoked)
    with pytest.raises(SyncError) as exc:
        drive.check(checked)
    assert exc.value.code == "stale"
