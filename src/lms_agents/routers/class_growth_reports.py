"""Teacher-reviewed class reports. Source exports and external student identities stay in the browser."""
import hashlib
import json
import re
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import Json, execute_values
from pydantic import BeforeValidator, Field, model_validator

from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.routers.student_practice import Input, Teacher, _class_cursor, _event, _require_mode, later_window
from src.lms_agents.tools.roster_privacy import load_roster
from src.lms_agents.tools.google_integration_sync import transaction


def require_growth_reports():
    _require_mode("ixl", "growth")


router = APIRouter(prefix="/lulia", dependencies=[Depends(require_browser_assistant), Depends(require_growth_reports)])
class_reports = APIRouter(prefix="/practice/{class_id}/growth-reports")


def _instructional_text(value):
    if (not isinstance(value, str) or not value.isprintable()
            or re.search(r"@|://|\bwww\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|\d{6,}|"
                         r"\b\d{3}-\d{2}-\d{4}\b|(?<!\d)\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b|"
                         r"\b(?:student|learner|roster)[\s_-]*(?:name|number|id|#|:)", value, re.I)):
        raise ValueError("Enter instructional text without personal identifiers, links or line breaks.")
    return value.strip()


Text = Annotated[str, Field(min_length=1), BeforeValidator(_instructional_text)]
Item = Annotated[Text, Field(max_length=180)]
Score = Annotated[int, Field(strict=True, ge=0, le=100)]


class ReviewedStudent(Input):
    student_id: UUID
    status: Literal["reviewed", "unmatched", "unscored"]
    skill: Item | None = None
    score: Score | None = None
    goal: Annotated[Text, Field(max_length=350)] | None = None
    rit: Annotated[int, Field(strict=True, ge=1, le=400)] | None = None
    map_date: date | None = None

    @model_validator(mode="after")
    def check_evidence(self):
        if self.status == "reviewed":
            if self.skill is None or self.score is None:
                raise ValueError("Reviewed practice requires one selected IXL skill and its SmartScore.")
        elif self.skill is not None or self.score is not None or self.goal is not None:
            raise ValueError("A learner without reviewed IXL evidence cannot have an IXL target.")
        if self.map_date and self.rit is None:
            raise ValueError("A MAP test date requires a reviewed RIT score.")
        return self


class SkillCount(Input):
    skill: Item
    scored: int = Field(strict=True, ge=1, le=500)
    below: int = Field(strict=True, ge=0, le=500)


class GoalScore(Input):
    skill: Item
    score: Score


class SaveReport(Input):
    operation_id: UUID
    grade: Annotated[Text, Field(max_length=32)]
    subject: Annotated[Text, Field(max_length=80)]
    date_from: date
    date_to: date
    target: Score
    map_term: Annotated[Text, Field(max_length=80)] | None = None
    map_subject: Annotated[Text, Field(max_length=80)] | None = None
    map_test: Item | None = None
    skills: list[SkillCount] = Field(max_length=2000)
    students: list[ReviewedStudent] = Field(min_length=1, max_length=500)
    baseline_report_id: UUID | None = None
    followup_scores: dict[UUID, GoalScore] = Field(default_factory=dict, max_length=500)

    @model_validator(mode="after")
    def check_coverage(self):
        if self.date_from > self.date_to:
            raise ValueError("The report start must be on or before its end.")
        if self.followup_scores and not self.baseline_report_id:
            raise ValueError("Select the earlier report for these follow-up scores.")
        if len({s.student_id for s in self.students}) != len(self.students):
            raise ValueError("Review each roster student once.")
        if len({s.skill.casefold() for s in self.skills}) != len(self.skills):
            raise ValueError("Review each skill summary once.")
        reviewed = sum(s.status == "reviewed" for s in self.students)
        if not reviewed or any(item.scored > reviewed or item.below > item.scored for item in self.skills):
            raise ValueError("Check the skill counts against the learners with reviewed scores.")
        has_map = self.map_term or self.map_subject or self.map_test or any(s.rit is not None for s in self.students)
        if has_map and not (self.map_term and self.map_subject):
            raise ValueError("Select a MAP subject and testing term for the RIT results.")
        return self


_FIELDS = """id::text, grade, subject, date_from, date_to, target, map_subject, map_term, map_test,
             student_count, reviewed_count, created_at"""


def _read_report(cur, scope, report_id):
    cur.execute("SELECT " + _FIELDS + """,skills,baseline_report_id::text FROM class_growth_reports
                 WHERE teacher_id=%s AND class_id=%s AND id=%s""", (*scope, report_id))
    report = cur.fetchone()
    if not report:
        raise HTTPException(404, "Growth report unavailable in this class.")
    cur.execute("""SELECT m.student_id::text, m.status, m.skill, m.score, m.goal, m.rit, m.map_date,
                          COALESCE(NULLIF(s.display_name,''), 'Student ' || s.class_number) AS student_name
                   FROM class_growth_members m JOIN students s ON s.student_id=m.student_id AND s.class_id=%s
                   WHERE m.report_id=%s ORDER BY s.class_number NULLS LAST,m.student_id""", (scope[1], report_id))
    return dict(report, students=cur.fetchall())


def _detail(cur, scope, report_id):
    report = _read_report(cur, scope, report_id)
    if report["baseline_report_id"]:
        baseline = _read_report(cur, scope, report["baseline_report_id"])
        cur.execute("""SELECT student_id::text, followup_score FROM class_growth_members
                       WHERE report_id=%s AND followup_score IS NOT NULL""", (report_id,))
        report["baseline_report"] = baseline
        report["followup_scores"] = {row["student_id"]: row["followup_score"] for row in cur.fetchall()}
    return report


@router.get("/imported-reports")
def imported_reports(teacher_id: Teacher):
    """The private Library index needs report metadata only, including reports saved before the index existed."""
    with transaction() as cur:
        cur.execute("""SELECT r.id::text, r.class_id::text, c.name AS class_name, r.subject,
                              r.date_from, r.date_to, r.grade, r.reviewed_count, r.student_count
                       FROM class_growth_reports r
                       JOIN classes c ON c.class_id=r.class_id AND c.teacher_id=r.teacher_id
                       WHERE r.teacher_id=%s AND c.archived_at IS NULL
                       ORDER BY r.created_at DESC, r.id""", (teacher_id,))
        return {"reports": cur.fetchall()}


@class_reports.get("")
def reports(class_id: UUID, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope) as cur:
        cur.execute("SELECT " + _FIELDS + """ FROM class_growth_reports
                    WHERE teacher_id=%s AND class_id=%s ORDER BY created_at DESC,id""", scope)
        return {"reports": cur.fetchall()}


@class_reports.get("/{report_id}")
def get_report(class_id: UUID, report_id: UUID, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope) as cur:
        return _detail(cur, scope, str(report_id))


@class_reports.post("")
def save_report(class_id: UUID, request: SaveReport, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    excluded = {"operation_id"} if request.baseline_report_id else {"operation_id", "baseline_report_id", "followup_scores"}
    contents = request.model_dump(mode="json", exclude=excluded)
    digest = hashlib.sha256(json.dumps(contents, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with _class_cursor(*scope, write=True) as cur:
        cur.execute("""SELECT id::text,request_hash FROM class_growth_reports
                       WHERE teacher_id=%s AND class_id=%s AND operation_id=%s""", (*scope, str(request.operation_id)))
        prior = cur.fetchone()
        if prior:
            if prior["request_hash"] != digest:
                raise HTTPException(409, "This save request belongs to a different review.")
            return _detail(cur, scope, prior["id"])
        cur.execute("SELECT student_id::text FROM students WHERE class_id=%s AND active FOR SHARE", (scope[1],))
        active = {row["student_id"] for row in cur.fetchall()}
        selected = {str(s.student_id) for s in request.students}
        if selected - active:
            raise HTTPException(404, "A reviewed learner is unavailable in this class.")
        if active != selected:
            raise HTTPException(409, "The active class roster changed. Reload the roster and review its coverage.")
        if request.baseline_report_id:
            baseline = _read_report(cur, scope, str(request.baseline_report_id))
            if (baseline["grade"].casefold() != request.grade.casefold()
                    or baseline["subject"].casefold() != request.subject.casefold()
                    or not later_window(baseline["date_from"], baseline["date_to"], request.date_from, request.date_to)):
                raise HTTPException(422, "Select an earlier report for this class, subject and skill grade with comparable dates.")
            goals = {s["student_id"]: s["skill"] for s in baseline["students"] if s["status"] == "reviewed"}
            current = {s.student_id: s for s in request.students if s.status == "reviewed"}
            for sid, observation in request.followup_scores.items():
                if sid not in current or goals.get(str(sid)) != observation.skill:
                    raise HTTPException(422, "Each follow-up score must match this learner’s earlier skill.")
                if current[sid].skill == observation.skill and current[sid].score != observation.score:
                    raise HTTPException(422, "The two scores for the same skill must agree.")
        roster = load_roster(cur, teacher_id)
        labels = {request.grade, request.subject, request.map_subject, request.map_term, request.map_test}
        labels.update(item.skill for item in request.skills)
        labels.update(t for s in request.students for t in (s.skill, s.goal))
        if any(text and roster.hide(text) != text for text in labels):
            raise HTTPException(422, "Remove student names from skills, goals and report headings.")
        reviewed = sum(s.status == "reviewed" for s in request.students)
        cur.execute("""INSERT INTO class_growth_reports(teacher_id,class_id,operation_id,request_hash,grade,
                           subject,date_from,date_to,target,map_subject,map_term,map_test,skills,student_count,reviewed_count,baseline_report_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id::text""",
                    (*scope, str(request.operation_id), digest, request.grade, request.subject, request.date_from,
                     request.date_to, request.target, request.map_subject, request.map_term, request.map_test,
                     Json(contents["skills"]), len(active), reviewed, str(request.baseline_report_id) if request.baseline_report_id else None))
        report_id = cur.fetchone()["id"]
        execute_values(cur, """INSERT INTO class_growth_members(report_id,student_id,status,skill,score,goal,rit,map_date,followup_score)
                               VALUES %s""", [(report_id, str(s.student_id), s.status, s.skill, s.score, s.goal,
                                                s.rit, s.map_date, request.followup_scores[s.student_id].score
                                                if s.student_id in request.followup_scores else None) for s in request.students])
        _event(cur, scope, request.operation_id, "ixl", "report_reviewed")
        return _detail(cur, scope, report_id)


router.include_router(class_reports)
