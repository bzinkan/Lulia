"""Plan from structural observations and remember the outcome reported by the teacher's extension."""
import hashlib
import hmac
import json
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StrictBool, model_validator

from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.routers.student_practice import Input, Teacher, _class_cursor
from src.lms_agents.tools import auth, browser_pilot, browser_site_runs, site_work
from src.lms_agents.tools.browser_task import PlanningUnavailable
from src.lms_agents.tools.lulia_drafts import local_today
from src.lms_agents.tools.roster_privacy import load_roster


router = APIRouter(prefix="/lulia/browser-tasks/{class_id}/site-work",
                    dependencies=[Depends(require_browser_assistant), Depends(browser_pilot.command_scope)],
                    tags=["Browser assistant"])


def _summary_token(scope, host, finding, recommendation):
    data = json.dumps(["teaching-site-finding-v1", *scope, host, finding, recommendation], separators=(",", ":")).encode()
    return hmac.new(auth._jwt_secret().encode(), data, hashlib.sha256).hexdigest()


@router.post("/step")
def next_step(class_id: UUID, request: site_work.StepRequest, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    task = browser_pilot.task_id()
    if not task and (request.run_id or request.observation.topicMatched is not None or
                     request.observation.open is not None or
                     any(c.ref.startswith("g") for c in request.observation.controls)):
        raise HTTPException(422, "Start this browser task from the paired extension.")
    with _class_cursor(*scope, write=bool(task)) as cur:
        if task:
            reserved, progress = browser_site_runs.reserve(cur, scope, task, request)
            if not reserved:
                return {"action": None, "progress": progress}
            request.history = [site_work.History.model_validate(item) for item in progress["activity"]]
        roster, day = load_roster(cur, teacher_id), local_today(cur, teacher_id)
        cur.execute("SELECT grade_level FROM classes WHERE teacher_id=%s AND class_id=%s", scope)
        grade = cur.fetchone()["grade_level"]
    try:
        decision = site_work.decide(teacher_id, request, roster, day, grade)
    except PlanningUnavailable as exc:
        if task:
            with _class_cursor(*scope, write=True) as cur:
                reason = "allowance" if exc.status == 429 else "planning_unavailable"
                browser_site_runs.released(cur, task, request.observation.revision, failure=reason)
        raise HTTPException(exc.status, str(exc)) from None
    result = decision.model_dump(exclude_none=True)
    if task:
        with _class_cursor(*scope, write=True) as cur:
            valid, progress = browser_site_runs.released(cur, task, request.observation.revision)
            if not valid:
                return {"action": None, "progress": progress}
            result["progress"] = progress
    # A finishing line is kept only when it rests on something read: a reviewed passage, or the real page.
    if (decision.action.kind == "finish" and decision.action.outcome != "blocked" and decision.summary
            and (site_work.instructional(request.observation.evidence, roster)
                 or site_work.read_the_page(request.observation, roster) is not None)):
        result["summary_token"] = _summary_token(scope, request.observation.host, decision.summary, decision.recommendation)
    return result


class ProgressChange(Input):
    run_id: UUID
    transition: Literal["pause", "resume", "stop", "wait", "continue"]
    expected_revision: UUID | None = None
    extend_allowance: StrictBool = False


@router.get("/progress")
def get_progress(class_id: UUID, teacher_id: Teacher):
    task = browser_pilot.task_id()
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope) as cur:
        outcome = browser_site_runs.scoped_task(cur, scope, task)
        row = browser_site_runs.read(cur, task)
        value = browser_site_runs.view(row)
        if not row and outcome != "active":
            value["state"] = "complete" if outcome == "completed" else "stopped"
        return value


@router.post("/progress")
def change_progress(class_id: UUID, request: ProgressChange, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope, write=True) as cur:
        return browser_site_runs.transition(cur, scope, browser_pilot.task_id(), request)


class Receipt(Input):
    status: site_work.Status
    host: site_work.Host
    detail: str = Field(max_length=350)


class Result(Input):
    run_id: UUID
    host: site_work.Host
    status: site_work.Status
    summary: str = Field(default="", max_length=350)
    recommendation: str | None = Field(default=None, max_length=350)
    receipt: Receipt
    summary_token: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def match_outcome(self):
        if self.host != self.receipt.host or self.status != self.receipt.status:
            raise ValueError("The site's terminal receipt must match this run's host and outcome.")
        return self


_FIELDS = "run_id::text,host,status,summary,recommendation,created_at"
_SUMMARIES = {"complete": "Lulia finished reviewing the teaching site.",
              "verified": "The extension observed a site confirmation after the teacher approved the change.",
              "stopped": "The teacher stopped the site task.", "blocked": "The teaching site blocked further work.",
              "uncertain": "The extension could not verify the outcome on the teaching site."}
_BLOCKED_REASONS = {
    "This site restricts automated submissions. Reading and navigation remain available.",
    "This site restricts automated access. Open it directly to continue.",
    "The visible site controls cannot complete this request.",
    "The visible control changed or could not complete this action. Review the site.",
    "The teaching tab could not be inspected. Reattach it to continue.",
    "The site task reached its limit. Review the site and start another task.",
}


@router.post("/results")
def save_result(class_id: UUID, request: Result, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope, write=True) as cur:
        if task := browser_pilot.task_id():
            browser_site_runs.scoped_task(cur, scope, task)
            browser_site_runs.finish(cur, task, str(request.run_id), request.host, request.status)
        roster = load_roster(cur, teacher_id)
        summary = _SUMMARIES[request.status]
        recommendation = None
        if request.status == "verified" and site_work.instructional(request.receipt.detail, roster):
            summary = request.receipt.detail
        elif request.status == "blocked" and request.receipt.detail in _BLOCKED_REASONS:
            summary = request.receipt.detail
        elif (request.status == "complete" and site_work.shareable(request.summary, roster)
              and request.summary_token and hmac.compare_digest(request.summary_token,
                  _summary_token(scope, request.host, request.summary, request.recommendation))):
            # The token shows this is the line the server itself wrote and checked for this run.
            summary = request.summary
            recommendation = request.recommendation if site_work.shareable(request.recommendation, roster) else None
        if request.status == "verified" and recommendation is None:
            recommendation = ("Review activity completion after the next practice session." if "assign" in summary.lower()
                              else "Review the updated teaching material before its next use.")
        values = (request.host, request.status, summary, recommendation)
        run = str(request.run_id)
        cur.execute("SELECT " + _FIELDS + " FROM site_work_results WHERE teacher_id=%s AND class_id=%s AND run_id=%s",
                    (*scope, run))
        existing = cur.fetchone()
        if existing:
            if tuple(existing[k] for k in ("host", "status", "summary", "recommendation")) != values:
                raise HTTPException(409, "This run already has a different result.")
        else:
            cur.execute("""INSERT INTO site_work_results(teacher_id,class_id,run_id,host,status,summary,recommendation)
                    VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING """ + _FIELDS, (*scope, run, *values))
            existing = cur.fetchone()
        browser_pilot.site_receipt(cur, request.status)
        return existing


@router.get("/results")
def recent_results(class_id: UUID, teacher_id: Teacher, run_id: UUID | None = None):
    scope = (teacher_id, str(class_id))
    run = str(run_id) if run_id else None
    with _class_cursor(*scope) as cur:
        cur.execute("SELECT " + _FIELDS + """ FROM site_work_results WHERE teacher_id=%s AND class_id=%s
                    AND (%s::uuid IS NULL OR run_id=%s::uuid)
                    ORDER BY created_at DESC,run_id LIMIT 20""", (*scope, run, run))
        return {"results": cur.fetchall()}
