"""Read a Classroom Slides copy the teacher has allowed Lulia to open.

The teacher's grading action and the automatic check use the same reader. Only the
grading action needs the actual answers. A check returns one-way comparison keys.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import nullcontext

from src.lms_agents.tools import classroom_work, office_reader, own_slides, slide_answers
from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.google_integration_sync import SyncError


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _is_copy(copy: dict, found: dict | None) -> bool:
    return bool(found and found.get("id") == copy["id"]
                and found.get("mimeType") in (classroom_work.SLIDES, classroom_work.PPTX))


def metadata(opened: list, row: dict) -> str | None:
    """A cheap change check. Order matters when two attachments tie for the most slides."""
    versions = []
    for copy, found in opened:
        if not _is_copy(copy, found):
            continue
        if not found.get("modifiedTime"):
            return None
        versions.append((copy["id"], found["mimeType"], found["modifiedTime"]))
    # The teacher can change which boxes count without changing a student's file.
    key = row.get("answer_key") if own_slides.own_meta(row) else None
    return _digest([versions, key]) if versions else None


def fingerprint(read: slide_answers.Answers, submission_id: str) -> str | None:
    """All graded boxes must have final answers. Ignore work, notes and cosmetic changes.

    Both readers include an empty answer for a missing slide. They also rescue nearby
    typing for the teacher to review, but that cannot establish a filled answer box.
    """
    answers = {}
    for number, text in read.answers.items():
        value = " ".join(text.replace("\u200b", "").replace("\ufeff", "").split())
        if not value or slide_answers.OUTSIDE in read.notes.get(number, ()):
            return None
        answers[number] = value
    return _digest([submission_id, answers]) if answers else None


async def read_copy(drive, sheet: dict, row: dict, work: dict, files: dict, opened: list, *,
                    template_lock: asyncio.Lock | None = None) -> tuple[slide_answers.Answers, dict]:
    """Read the attachment with the most matching slides, using the assigned template."""
    if sheet.get("own"):
        layout = own_slides.own_meta(row)
        numbers = {item["question_number"] for item in grading_key(row)}
    else:
        # One poll may reach several changed copies at once. Only the first needs
        # to populate the existing template cache. Student exports run separately.
        async with template_lock or nullcontext():
            questions = await classroom_work._questions(drive, sheet, row, work, files)

    def read_one(data):
        # Bound the expanded PowerPoint package as well as the Drive download.
        office_reader._check_package(data, "not_the_slides", "Lulia could not open this file as slides.")
        if sheet.get("own"):
            read = own_slides.read_copy(data, layout, numbers)
            if read.answers.keys() != numbers:
                raise slide_answers.UnreadableSlides("The saved boxes do not match the grading key.")
            return read
        return slide_answers.read_answers(data, questions)

    best = None
    for copy, found in opened:
        if not _is_copy(copy, found):
            continue
        data = await classroom_work._file_bytes(drive, found)
        if data is None:
            continue
        try:
            read = await asyncio.to_thread(read_one, data)
        except (office_reader.OfficeFileError, slide_answers.UnreadableSlides):
            continue
        if best is None or read.found > best[0].found:
            best = (read, copy)
    if best is None:
        raise SyncError("not_the_slides", "This student's copy does not have these question slides.", 422)
    return best


async def check_copy(drive, submission: dict, sheet: dict, row: dict, work: dict, files: dict,
                     previous: dict | None = None, *, template_lock: asyncio.Lock | None = None) -> dict | None:
    """Check one scoped submission. None means no file access, answers=None means incomplete.

    A historical grade uses a different hash that also covers steps and review notes.
    Return that hash for backfill only when the copy was actually read.
    """
    if not submission.get("id") or submission.get("state") not in classroom_work.STARTED + classroom_work.TURNED_IN:
        return None
    opened = []
    for copy in classroom_work._copies(submission):
        found = await classroom_work._open_file(drive, copy["id"])
        if found:
            opened.append((copy, found))
    if not opened:
        return None
    if not any(_is_copy(copy, found) for copy, found in opened):
        raise SyncError("not_the_slides", "This student's copy does not have these question slides.", 422)
    version = metadata(opened, row)
    if version and previous and previous.get("metadata") == version:
        return {"metadata": version, "answers": previous.get("answers")}
    # A damaged, unsupported or oversized copy needs a retry, not another Picker grant.
    read, selected = await read_copy(drive, sheet, row, work, files, opened, template_lock=template_lock)
    key = row.get("answer_key") if sheet.get("own") else None
    result = {"metadata": version, "answers": fingerprint(read, submission["id"]),
              "content_hash": classroom_work._fingerprint(read, key)}
    dismissed = classroom_work._moment((previous or {}).get("access_dismissed_at"))
    if dismissed:
        # First readable version after a blocked copy. Only suppress answers known to
        # predate dismissal. Neither the modification time nor the ID goes in the watch.
        found = next(info for copy, info in opened if copy["id"] == selected["id"])
        modified = classroom_work._moment(found.get("modifiedTime"))
        result["predates_dismissal"] = bool(modified and modified <= dismissed)
    return result
