"""Validation for the prebuilt worksheet catalog (data/prebuilt_worksheets/catalog.json).

The catalog is produced by ``Worksheets/build_catalog.py`` and seeded into the
``prebuilt_activities`` table by ``scripts/seed_prebuilt_worksheets.py``
(architecture decision 25: Git-backed JSON is the source of truth, the table is
the runtime index). Worksheet rows use the activity types below so they share
the table with interactive activities without colliding.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from src.lms_agents.tools.prebuilt_activity_schema import STATUS_VALUES

WORKSHEET_ACTIVITY_TYPES = ("worksheet_lesson", "worksheet_review", "worksheet_quiz", "unit_test")
WORKSHEET_SOURCE = "lulia_worksheet_library"
GRADE_BANDS = ("K-2", "3-5", "6-8", "9-12")
FORMAT_KEYS = ("teacher_html", "teacher_pdf", "docx", "student_html", "student_pdf", "source_json")


class WorksheetContent(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str = Field(min_length=1)
    type: Literal["lesson", "review", "quiz", "test"]
    s3: dict[str, str]
    question_count: int = Field(ge=0)
    points: Optional[int] = None
    visual_types: list[str] = Field(default_factory=list)
    art: str = "none"
    size_bytes: int = Field(ge=0)
    standard_code: Optional[str] = None
    topic: Optional[str] = None
    description: Optional[str] = None
    unit_slug: Optional[str] = None

    @field_validator("s3")
    @classmethod
    def _needs_teacher_html(cls, value: dict[str, str]) -> dict[str, str]:
        if "teacher_html" not in value:
            raise ValueError("content.s3.teacher_html is required")
        unknown = set(value) - set(FORMAT_KEYS)
        if unknown:
            raise ValueError(f"unknown format keys: {sorted(unknown)}")
        for key, path in value.items():
            if not path or path.startswith("/") or ".." in path:
                raise ValueError(f"bad S3 key for {key}: {path!r}")
        return value


class WorksheetCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_id: str = Field(pattern=r"^ws-[a-z0-9-]+$")
    grade_level: str = Field(min_length=1)
    grade_band: Literal["K-2", "3-5", "6-8", "9-12"]
    subject: str = Field(min_length=1)
    course: Optional[str] = None
    unit_number: Optional[int] = None
    unit_title: Optional[str] = None
    lesson_number: Optional[int] = None
    lesson_title: str = Field(min_length=1)
    activity_type: Literal["worksheet_lesson", "worksheet_review", "worksheet_quiz", "unit_test"]
    standards: list[str] = Field(default_factory=list)
    standard_description: Optional[str] = None
    content: WorksheetContent
    tags: list[str] = Field(default_factory=list)
    difficulty: str = "core"
    estimated_minutes: int = Field(ge=1)
    status: str = "published"
    source: str = WORKSHEET_SOURCE
    version: int = 1

    @field_validator("status")
    @classmethod
    def _status_known(cls, value: str) -> str:
        if value not in STATUS_VALUES:
            raise ValueError(f"status must be one of {sorted(STATUS_VALUES)}")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "WorksheetCatalogItem":
        if self.activity_type != "unit_test" and not self.standards:
            raise ValueError(f"{self.activity_id}: a worksheet needs at least one standard code")
        if self.source != WORKSHEET_SOURCE:
            raise ValueError(f"{self.activity_id}: source must be {WORKSHEET_SOURCE}")
        return self


class WorksheetCatalog(BaseModel):
    model_config = ConfigDict(extra="allow")

    source: str
    bucket: str
    generated_at: str
    items: list[WorksheetCatalogItem]


def load_catalog(path: Path) -> WorksheetCatalog:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: cannot read catalog: {exc}") from exc
    try:
        return WorksheetCatalog.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def seed_rows(catalog: WorksheetCatalog, default_status: Optional[str] = None) -> list[dict[str, Any]]:
    """Rows shaped for the prebuilt_activities upsert."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in catalog.items:
        if item.activity_id in seen:
            raise ValueError(f"duplicate activity_id {item.activity_id}")
        seen.add(item.activity_id)
        row = item.model_dump()
        if default_status and row["status"] == "published":
            row["status"] = default_status
        rows.append(row)
    return rows


def catalog_stats(catalog: WorksheetCatalog) -> dict[str, int]:
    standards = {code for item in catalog.items for code in item.standards}
    return {
        "items": len(catalog.items),
        "standards": len(standards),
        "teacher_html": sum(1 for i in catalog.items if "teacher_html" in i.content.s3),
        "student_html": sum(1 for i in catalog.items if "student_html" in i.content.s3),
        "student_pdf": sum(1 for i in catalog.items if "student_pdf" in i.content.s3),
        "docx": sum(1 for i in catalog.items if "docx" in i.content.s3),
        "source_json": sum(1 for i in catalog.items if "source_json" in i.content.s3),
    }
