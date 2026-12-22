"""The one place Lulia talks to a student's Google Doc (writing feedback).

It reads the Doc, puts the teacher's comments on it and takes its own comments off again. ``_write`` is the only way
out and lets two kinds of request through, ``insertComment`` and ``deleteComment``: Lulia cannot change a word a student
wrote. Comments go through the Docs API because comments made through Drive are not attached to the words in a Doc.

Every read names the fields it wants and never the title, which holds the student's name. Every write of comments names
the revision it was worked out from, so a student who is typing meanwhile gets the comment on the right words or not
yet. The ``drive.file`` permission Lulia already has covers a Doc the teacher chose; never ask for a wider one.
"""
from __future__ import annotations

import html
import logging
import re
from typing import Any, Optional

from src.lms_agents.tools import doc_text
from src.lms_agents.tools.google_integration_sync import SyncError, _q

log = logging.getLogger(__name__)

DOCS = "https://docs.googleapis.com/v1/documents"
ALLOWED = frozenset({"insertComment", "deleteComment"})
MAX_UNITS = 2048                     # Google's limit for a comment
TRIES = 3                            # the first read and two more, for a student who is typing
_TEXT_FIELDS = "revisionId,tabs(tabProperties(tabId),documentTab(body),childTabs)"
_COMMENT_FIELDS = ("comments(commentId,status,plainTextQuote,headPost(content,contentHtml,deleted),"
                   "replies(deleted,commentAction,content))")
CHANGED = "The student has changed this sentence since you read it. Choose its new place, or leave it out."
TWICE = "These words are in the Doc more than once now. Choose the place, or leave it out."
NO_PLACE = "Choose the sentence this comment is about first."
TYPING = "The student is typing in this Doc right now, so Lulia could not place the comments. Try again in a minute."


def _said(exc: SyncError) -> SyncError:
    """Google's refusal in words a teacher can act on. Google's own words go to the log."""
    if exc.detail:
        log.warning("[doc_comments] Google refused: %s", exc.detail)
    if exc.code == "permission" and re.search(r"has not been used|is disabled|SERVICE_DISABLED", exc.detail or ""):
        return SyncError("docs_off", "Lulia's connection to Google Docs is not switched on yet.", 503)
    if exc.code in {"permission", "not_found"}:
        return SyncError("needs_file", "Google no longer lets Lulia open this Doc. Choose it again in Google Drive.", 409)
    return exc


async def _get(drive, file_id: str, fields: str, **params) -> dict:
    try:
        return await drive.json("GET", f"{DOCS}/{_q(file_id)}", params={
            "includeTabsContent": "true", "suggestionsViewMode": "SUGGESTIONS_INLINE", "fields": fields, **params})
    except SyncError as exc:
        raise _said(exc) from None


async def read(drive, file_id: str) -> tuple[list[doc_text.Paragraph], str]:
    """What the Doc says now, and which revision of it that is."""
    document = await _get(drive, file_id, _TEXT_FIELDS)
    return doc_text.read(document), str(document.get("revisionId") or "")


def _post_text(post: dict) -> str:
    text = post.get("content")
    if not isinstance(text, str) or not text:
        text = html.unescape(re.sub(r"<[^>]+>", " ", str(post.get("contentHtml") or "")))
    return doc_text.squeeze(text)


async def comments(drive, file_id: str) -> list[dict]:
    """The comments on the Doc that are still there: ``{id, text, quote, replies}``. A comment only resolved is there."""
    document = await _get(drive, file_id, _COMMENT_FIELDS, commentsViewMode="COMMENTS_VIEW_MODE_INCLUDED")
    out = []
    for thread in document.get("comments") or []:
        head = thread.get("headPost") or {}
        if not thread.get("commentId") or head.get("deleted"):
            continue
        replies = [r for r in thread.get("replies") or [] if not r.get("deleted") and _post_text(r)]
        out.append({"id": str(thread["commentId"]), "text": _post_text(head),
                    "quote": doc_text.squeeze(thread.get("plainTextQuote") or ""), "replies": len(replies)})
    return out


async def _write(drive, file_id: str, requests: list[dict], revision: Optional[str] = None) -> dict:
    """Send requests to a Doc. Only a comment added or taken away ever passes."""
    for request in requests:
        if not isinstance(request, dict) or len(request) != 1 or not set(request) <= ALLOWED:
            raise ValueError("Lulia only adds comments to a student's Doc and takes its own away.")
    body: dict = {"requests": requests}
    if revision:
        body["writeControl"] = {"requiredRevisionId": revision}
    done = await drive.json("POST", f"{DOCS}/{_q(file_id)}:batchUpdate", json=body)
    if str(done.get("commentUpdateState") or "").startswith("ALL_FAILED"):
        raise SyncError("not_saved", "Google did not save the comments. Try again.", 502)
    return done


def posted(threads: list[dict], items: list[dict]) -> dict[str, str]:
    """{our id: Google's id} for the comments that are on the Doc already, by their words. One on the same quotation
    is preferred, and no comment on the Doc is counted twice."""
    left, out = list(threads), {}
    for item in items:
        text, quote = doc_text.squeeze(item["text"]), doc_text.squeeze((item.get("place") or {}).get("quote") or "")
        same = [t for t in left if t["text"] == text]
        hit = next((t for t in same if quote and t["quote"] == quote), same[0] if same else None)
        if hit:
            left.remove(hit)
            out[item["id"]] = hit["id"]
    return out


def _spot(paragraphs: list[doc_text.Paragraph], item: dict) -> tuple[Optional[dict], Optional[str]]:
    """The stretch of the Doc a comment goes on now, or why there is none."""
    kept = item.get("place")
    found, why = doc_text.locate(paragraphs, kept) if kept else (None, None)
    if found is None and item.get("note"):             # the note belongs to the whole piece, not to one sentence
        found = doc_text.first_line(paragraphs)
    if found is None:
        return None, {doc_text.GONE: CHANGED, doc_text.TWICE: TWICE}.get(why, NO_PLACE)
    paragraph, a, b = found
    return paragraph.range(a, b), None


async def post(drive, file_id: str, items: list[dict], given: Optional[list[str]] = None) -> dict:
    """Put comments on a Doc: ``items`` are ``{id, text, place, note}``. Returns ``{"ids": {our id: Google's id},
    "left": {our id: why it was not sent}}``. Every comment goes in one request or none does."""
    for turn in range(TRIES):
        paragraphs, revision = await read(drive, file_id)
        paragraphs = doc_text.mark_given(paragraphs, given or [])
        going, left = [], {}
        for item in items:
            spot, why = _spot(paragraphs, item)
            if spot is None:
                left[item["id"]] = why
            else:
                going.append((item, {"insertComment": {"range": spot, "content": item["text"]}}))
        if not going:
            return {"ids": {}, "left": left}
        try:
            done = await _write(drive, file_id, [request for _, request in going], revision)
        except SyncError as exc:
            if exc.code != "google_invalid_request":
                raise _said(exc) from None
            log.info("[doc_comments] the Doc moved on or refused a comment: %s", exc.detail or exc.code)
            if (await read(drive, file_id))[1] == revision:     # nobody is typing: trying again would not help
                raise SyncError("not_saved", "Google would not take these comments. Try again later.", 502) from None
            continue
        replies = done.get("replies") or []
        ids = {}
        for (item, _), reply in zip(going, replies):
            thread = ((reply or {}).get("insertComment") or {}).get("commentThread") or {}
            if thread.get("commentId"):
                ids[item["id"]] = str(thread["commentId"])
        missing = [item for item, _ in going if item["id"] not in ids]
        if missing:                                    # sent, but Google's answer does not name them all
            known = set(ids.values())
            ids |= posted([t for t in await comments(drive, file_id) if t["id"] not in known], missing)
        return {"ids": ids, "left": left}
    raise SyncError("typing", TYPING, 409)


async def remove(drive, file_id: str, comment_ids: list[str]) -> None:
    """Take Lulia's own comments off a Doc. Only ids that are still there are asked for: one the student or the
    teacher already deleted would make Google refuse the rest."""
    there = {thread["id"] for thread in await comments(drive, file_id)}
    requests: list[dict[str, Any]] = [{"deleteComment": {"commentId": i}} for i in dict.fromkeys(comment_ids) if i in there]
    if not requests:
        return
    try:
        await _write(drive, file_id, requests)
    except SyncError as exc:
        raise _said(exc) from None
