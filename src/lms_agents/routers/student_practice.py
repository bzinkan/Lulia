"""Individual practice plans and optional history of actions taken with Lulia."""
import re
from contextlib import contextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.lulia_drafts import local_today
from src.lms_agents.tools.practice_history import enabled_providers, usage_insights
from src.lms_agents.tools.roster_privacy import load_roster

router = APIRouter(prefix="/lulia/practice", dependencies=[Depends(require_browser_assistant)])
Teacher = Annotated[str, Depends(require_teacher)]
Provider = Literal["ixl", "quill"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SavePlan(Input):
    operation_id: UUID
    student_id: UUID
    provider: Provider
    skill: str = Field(min_length=1, max_length=120)
    practice_ref: str = Field(min_length=1, max_length=120)
    evidence_kind: Literal["export", "diagnostic"]

    @field_validator("skill", "practice_ref", mode="before")
    @classmethod
    def single_line(cls, value):
        if isinstance(value, str) and not value.isprintable():
            raise ValueError("Use a single line of instructional text.")
        return value

    @model_validator(mode="after")
    def check_reference(self):
        ref = self.practice_ref
        if self.provider == "ixl":
            if not re.fullmatch(r"[A-Za-z0-9]{3}", ref):
                raise ValueError("Enter the three-character IXL permanent skill ID.")
            self.practice_ref = ref.upper()
        instructional_text = (self.skill, ref) if self.provider == "quill" else (self.skill,)
        for value in instructional_text:
            if (not any(char.isalpha() for char in value)
                    or re.search(r"@|://|\bwww\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|\d{6,}|"
                                 r"\b\d{3}-\d{2}-\d{4}\b|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b|"
                                 r"\b(?:student|learner|roster)[\s_-]*(?:name|number|id|#|:)", value, re.I)):
                raise ValueError("Use instructional text without links or learner identifiers.")
        return self


class Preference(Input):
    remember: StrictBool


class Activity(Input):
    event_id: UUID
    provider: Literal["ixl", "quill", "site"]
    kind: Literal["report_reviewed", "material_created", "student_plan_reviewed", "practice_verified"]
    host: str | None = Field(default=None, min_length=1, max_length=254)

    @model_validator(mode="after")
    def check_site(self):
        if self.provider != "site":
            if self.host is not None or self.kind == "practice_verified":
                raise ValueError("This provider only accepts Lulia report and practice-review activity.")
            return self
        host = (self.host or "").lower().removesuffix(".")
        if self.kind != "practice_verified" or len(host) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")
        ) or ("." not in host and host != "localhost"):
            raise ValueError("Use only the hostname of the confirmed teaching site.")
        if re.search(r"(?:^|\.)(?:quill\.org|ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)|lulialessonlab\.com)$", host):
            raise ValueError("This site does not support this action.")
        self.host = host
        return self


class Confirmation(Input):
    confirmed: StrictBool


def _require_mode(provider, mode):
    if provider not in enabled_providers(mode):
        raise HTTPException(404, "This provider workflow is unavailable.")


@contextmanager
def _class_cursor(teacher_id, class_id, *, write=False):
    # Serializing writes for this class orders opt-out, event delivery and retries.
    with transaction() as cur:
        lock = " FOR UPDATE" if write else " FOR SHARE"
        cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL" + lock,
                    (teacher_id, str(class_id)))
        if not cur.fetchone():
            raise HTTPException(404, "Class unavailable.")
        yield cur


_PLAN = """SELECT p.id::text, p.student_id::text, p.provider, p.skill, p.practice_ref, p.evidence_kind,
                  p.created_at, COALESCE(NULLIF(s.display_name,''), 'Student ' || s.class_number) AS student_name,
                  CASE WHEN p.teacher_confirmed_at IS NULL THEN 'prepared' ELSE 'teacher_reported' END AS status
           FROM student_practice_plans p JOIN students s ON s.student_id=p.student_id AND s.class_id=p.class_id
           WHERE p.teacher_id=%s AND p.class_id=%s"""


def _event(cur, scope, event_id, provider, kind, host=None):
    cur.execute("SELECT 1 FROM practice_memory_preferences WHERE teacher_id=%s AND class_id=%s", scope)
    if not cur.fetchone():
        return False
    cur.execute("""INSERT INTO practice_memory_events(teacher_id,class_id,event_id,provider,kind,host,day)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (teacher_id,class_id,event_id) DO NOTHING""",
                (*scope, str(event_id), provider, kind, host, local_today(cur, scope[0])))
    if cur.rowcount:
        return True
    cur.execute("""SELECT provider,kind,host FROM practice_memory_events
                   WHERE teacher_id=%s AND class_id=%s AND event_id=%s""", (*scope, str(event_id)))
    existing = cur.fetchone()
    if (existing["provider"], existing["kind"], existing["host"]) != (provider, kind, host):
        raise HTTPException(409, "This activity ID already belongs to a different action.")
    return False


@router.get("/{class_id}")
def practice(class_id: UUID, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope) as cur:
        cur.execute(_PLAN + " AND p.provider=ANY(%s) ORDER BY p.created_at DESC,p.id", (*scope, enabled_providers("growth")))
        plans = cur.fetchall()
        cur.execute("SELECT 1 FROM practice_memory_preferences WHERE teacher_id=%s AND class_id=%s", scope)
        remember = bool(cur.fetchone())
        return {"remember": remember, "plans": plans, "insights": usage_insights(cur, scope) if remember else []}


@router.put("/{class_id}/preferences")
def preference(class_id: UUID, request: Preference, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope, write=True) as cur:
        if request.remember:
            cur.execute("""INSERT INTO practice_memory_preferences(teacher_id,class_id)
                           VALUES (%s,%s) ON CONFLICT DO NOTHING""", scope)
        else:
            # The foreign key deletes all event IDs, action kinds and dates in this scope.
            cur.execute("DELETE FROM practice_memory_preferences WHERE teacher_id=%s AND class_id=%s", scope)
    return {"remember": request.remember}


@router.post("/{class_id}/events")
def record_activity(class_id: UUID, request: Activity, teacher_id: Teacher):
    if request.provider != "site":
        _require_mode(request.provider, "growth" if request.kind == "student_plan_reviewed" else "lessons")
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope, write=True) as cur:
        return {"recorded": _event(cur, scope, request.event_id, request.provider, request.kind, request.host)}


@router.post("/{class_id}/plans")
def save_plan(class_id: UUID, request: SavePlan, teacher_id: Teacher):
    _require_mode(request.provider, "growth")
    scope = (teacher_id, str(class_id))
    operation = str(request.operation_id)
    with _class_cursor(*scope, write=True) as cur:
        cur.execute("""SELECT 1 FROM students WHERE student_id=%s AND class_id=%s AND active FOR SHARE""",
                    (str(request.student_id), scope[1]))
        if not cur.fetchone():
            raise HTTPException(404, "Student unavailable in this class.")
        roster = load_roster(cur, teacher_id)
        if (roster.hide(request.skill) != request.skill or
                (request.provider == "quill" and roster.hide(request.practice_ref) != request.practice_ref)):
            raise HTTPException(422, "Remove student names from the instructional target and practice title.")
        plan_fields = (str(request.student_id), request.provider, request.skill, request.practice_ref, request.evidence_kind)
        cur.execute("""INSERT INTO student_practice_plans
                       (teacher_id,class_id,operation_id,student_id,provider,skill,practice_ref,evidence_kind)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (teacher_id,class_id,operation_id) DO NOTHING""",
                    (*scope, operation, *plan_fields))
        inserted = bool(cur.rowcount)
        cur.execute(_PLAN + " AND p.operation_id=%s", (*scope, operation))
        row = cur.fetchone()
        if not row or tuple(row[k] for k in ("student_id", "provider", "skill", "practice_ref", "evidence_kind")) != plan_fields:
            raise HTTPException(409, "This plan request already belongs to a different selection.")
        if inserted:
            _event(cur, scope, operation, request.provider, "student_plan_reviewed")
        return row


@router.post("/{class_id}/plans/{plan_id}/teacher-confirmation")
def confirm_plan(class_id: UUID, plan_id: UUID, request: Confirmation, teacher_id: Teacher):
    if not request.confirmed:
        raise HTTPException(422, "Confirm that you applied this practice in the teaching tool.")
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope, write=True) as cur:
        cur.execute(_PLAN + " AND p.id=%s AND s.active AND p.provider=ANY(%s) FOR SHARE OF s",
                    (*scope, str(plan_id), enabled_providers("growth")))
        plan = cur.fetchone()
        if not plan:
            raise HTTPException(404, "Practice plan unavailable.")
        cur.execute("""UPDATE student_practice_plans SET teacher_confirmed_at=now()
                       WHERE teacher_id=%s AND class_id=%s AND id=%s AND teacher_confirmed_at IS NULL""",
                    (*scope, str(plan_id)))
        return dict(plan, status="teacher_reported")
