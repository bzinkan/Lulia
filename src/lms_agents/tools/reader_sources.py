"""The Reader's confirmed instructional sources. Grade transfers never use this route."""
from __future__ import annotations

import asyncio
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.lms_agents.config.feature_flags import reader_sources_mode
from src.lms_agents.tools import create_orchestrator as orch, humanities_sources, sheet_level
from src.lms_agents.tools.roster_privacy import load_roster

ACTIONS = {
    "article": ("comprehension", "worksheet", "slide_deck", "key_terms"),
    "selection": ("explain", "simplify", "questions", "differentiate"),
    "pdf": ("worksheet", "study_guide", "quiz_test", "slide_deck"),
    "lesson": ("worksheet", "slide_deck", "exit_ticket"),
}
UNITS = {"article": "Paragraph", "selection": "Passage", "pdf": "Page", "lesson": "Excerpt"}
MAX_CHARS = 20_000
_PRIVATE = re.compile(
    r"\b(?:student\s*(?:id|number|email|#)|student\s+name[\s|,:-]+(?:score|grade)|"
    r"gradebook|access_token|password)\b|(?:https?|file|blob)://|"
    r"<(?:script|input|textarea|iframe|form)\b|[\x00-\x08\x0b\x0c\x0e-\x1f]", re.I)


# A teacher can paste an export from a different class, where roster matching alone
# has no useful evidence. Inspect headings and repeated score rows before any writer.
_REPORT_HEADER = re.compile(
    r"(?im)^\s*(?:(?:first|last|student|pupil|learner)\s+)?(?:name|student|learner|pupil)s?"
    r"(?:[ \t,|;:\-]+|\n)(?:[^\n.!?]{0,80}[\t,|;]+)?"
    r"(?:assignment|quiz|test|score|grade|points?|earned|percent(?:age)?|smartscore|marks?)\b")
_SCORE_ROW = re.compile(
    # Repeated page labels in a PDF are not student score rows.
    r"(?im)^[ \t]*(?!(?:(?:excerpt|text|reading) from )?page[ \t]+\d+[ \t]*$)[^\W\d_][\w'.-]{0,48}(?:[ ,\t]+[^\W\d_][\w'.-]{0,48}){1,4}"
    r"[ \t,|;:]+(?:\d{1,4}(?:\.\d+)?(?:[ \t]*%|[ \t]*/[ \t]*\d+(?:\.\d+)?)?|missing|excused)"
    r"[ \t]*$")


def looks_like_report(text: str) -> bool:
    if _REPORT_HEADER.search(text):
        return True
    rows = _SCORE_ROW.finditer(text)
    return next(rows, None) is not None and next(rows, None) is not None


class ReaderBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    id: int = Field(ge=1, le=1_000_000)
    text: str = Field(min_length=1, max_length=MAX_CHARS)


class ReaderSource(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    kind: Literal["article", "selection", "pdf", "lesson"]
    action: str
    title: str = Field(min_length=1, max_length=180)
    attribution: str = Field(default="", max_length=240)
    focus: str = Field(default="", max_length=400)
    blocks: list[ReaderBlock] = Field(default_factory=list, max_length=200)
    level: Literal["easier", "on_grade", "challenge", "all"] | None = None

    @model_validator(mode="after")
    def validate_pair(self):
        ids = [b.id for b in self.blocks]
        if self.action not in ACTIONS[self.kind] or (self.level and self.action != "differentiate"):
            raise ValueError("Choose an available card for this source.")
        if not ids and self.kind != "lesson":
            raise ValueError("Choose at least one readable passage.")
        if len(set(ids)) != len(ids) or (self.kind == "pdf" and len(ids) > 10):
            raise ValueError("Choose distinct passages or up to ten PDF pages.")
        if sum(len(b.text) for b in self.blocks) > MAX_CHARS:
            raise ValueError("Shorten the selected text to 20,000 characters.")
        return self

    def description(self):
        if not self.blocks:
            return "Lesson details only. No textbook passage was read."
        refs = ", ".join(str(b.id) for b in self.blocks)
        return f"{UNITS[self.kind]}{'s' if len(self.blocks) != 1 else ''} {refs}."


def check_access(cur, teacher_id, class_id, expected_grade=None):
    if reader_sources_mode() != "public":
        raise HTTPException(403, "Reader source creation is unavailable.")
    cls = orch.load_class(cur, teacher_id, class_id)
    if not cls:
        raise HTTPException(404, "Open an active class before using Reader.")
    if not cls["grade_level"] or (expected_grade and str(cls["grade_level"]) != expected_grade):
        raise HTTPException(409, "Review the grade for this class and try again.")
    return cls


def check_source(cur, teacher_id, source):
    values = (source.title, source.attribution, source.focus, *(b.text for b in source.blocks))
    roster = load_roster(cur, teacher_id)
    if (any(_PRIVATE.search(s) for s in values) or looks_like_report("\n".join(values))
            or humanities_sources.has_personal_details(roster, *values)):
        raise HTTPException(422, "Remove student details, grade records and private links before continuing.")
    return roster


def _work_order(thread, cls, source, count, level):
    from src.lms_agents.tools import key_terms
    tid = "worksheet" if source.action in ("comprehension", "questions", "differentiate") else source.action
    n = count or {"exit_ticket": 3, "slide_deck": 3, "key_terms": 5}.get(tid, 6)
    order = {
        "work_order_id": f"CREATE-{thread['thread_id'][:8]}-{uuid4().hex[:6]}",
        "teacher_id": thread["teacher_id"], "class_id": thread["class_id"],
        "create_thread_id": thread["thread_id"], "output_template_id": tid,
        "output_format": "html", "design_theme": cls.get("print_look") or "retro_earth",
        "topic": source.title, "original_prompt": source.title, "grade_level": str(cls["grade_level"]),
        "subject": cls.get("course_subject") or cls.get("subject") or "General",
        "standards_ids": [], "standards_origin": "matched", "has_kb_coverage": False,
        "no_standards": tid != "slide_deck",
        "accommodation_versions": [], "question_count": n,
        "reader_source": source.model_dump(exclude_none=True, exclude={"level"}),
        "difficulty_distribution": sheet_level.split(level, n),
    }
    if tid == "slide_deck":
        order.update(deck_from="topic", count_asked=True)
    if tid == "key_terms":
        order[key_terms.FIELD] = key_terms.plan_for(thread["teacher_id"], None, source.title, "",
                                                   codes=[], asked=n)
        order["question_count"] = 0
    return sheet_level.apply(order, level)


async def turn(conn, teacher_id, req):
    """Create a new thread. No prior lesson, selected standards, shelf hits or attached files carry over."""
    from src.lms_agents.routers.assignments import enqueue_generation
    from src.lms_agents.tools import launch_limits
    from src.lms_agents.tools.credit_manager import InsufficientCredits

    source = req.reader_source
    allowed = {"action", "reader_source", "class_id", "question_count"}
    if (req.action != "from_reader" or not source or set(req.model_dump(exclude_defaults=True)) - allowed):
        raise HTTPException(422, "Open a fresh Reader review with one source.")
    try:
        class_id = str(UUID(str(req.class_id)))
    except ValueError:
        raise HTTPException(422, "Choose a class first.") from None
    limit = 10 if source.action == "slide_deck" else 12
    if req.question_count is not None and not 1 <= req.question_count <= limit:
        raise HTTPException(422, f"Choose between 1 and {limit} items.")
    teacher_id = str(teacher_id)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cls = check_access(cur, teacher_id, class_id)
        roster = check_source(cur, teacher_id, source)
        for key in ("subject", "course_subject"):
            if cls.get(key) and humanities_sources.has_personal_details(roster, cls[key]):
                cls[key] = "General"
        grade = str(cls["grade_level"])
        thread = orch.new_thread(teacher_id, class_id)
        thread["title"] = orch._title_for(source.title)
        ctx = thread["context"]
        ctx.update(class_id=class_id, grade=grade, subject=cls.get("course_subject") or cls.get("subject"),
                   topic=source.title, class_name=cls.get("name"), studio_course=bool(cls.get("course_id")))
        byline = f" ({source.attribution})" if source.attribution else ""
        thread["messages"].append(orch._message("teacher", f"{source.title}{byline}. {source.description()}"))
        if source.action in ("explain", "simplify"):
            from src.lms_agents.tools import reader_text
            draft = await asyncio.to_thread(reader_text.draft, teacher_id, grade, source)
            check_access(cur, teacher_id, class_id, grade)
            reply = orch._message("lulia", "Compare the draft with your selected passage.", kind="reader_draft",
                                  reader_draft={"original": "\n\n".join(b.text for b in source.blocks), "text": draft})
        else:
            levels = [cls.get("level") or sheet_level.DEFAULT]
            if source.action == "differentiate":
                levels = list(sheet_level.LEVELS) if source.level in (None, "all") else [source.level]
            versions = []
            for level in levels:
                order = _work_order(thread, cls, source, req.question_count, level)
                check_access(cur, teacher_id, class_id, grade)
                try:
                    aid = await enqueue_generation(order)
                except (launch_limits.DailyCapReached, InsufficientCredits) as exc:
                    if not versions:
                        raise HTTPException(429 if isinstance(exc, launch_limits.DailyCapReached) else 402,
                                            str(exc)) from None
                    break
                thread["artifact_ids"].append(str(aid))
                versions.append({"artifact_id": str(aid), "level": level})
            ctx["artifact_id"] = versions[0]["artifact_id"]
            ctx["template_id"] = order["output_template_id"]
            description = f"Making {orch._label(ctx['template_id'])} material from {source.title}{byline}. {source.description()}"
            if len(versions) < len(levels):
                description += f" Your generation limit allowed {len(versions)} of {len(levels)} versions."
            reply = orch._message("lulia", description, kind="make", artifact_id=ctx["artifact_id"],
                                  reader_versions=versions if source.action == "differentiate" else None)
        thread["messages"].append(reply)
        artifacts = orch.load_artifacts(cur, teacher_id, thread["artifact_ids"])
        return orch._finish(conn, thread, ctx, reply, artifacts)
