"""Plan from structural observations and remember the outcome reported by the teacher's extension."""
import hashlib
import hmac
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator

from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.routers.student_practice import Input, Teacher, _class_cursor
from src.lms_agents.tools import auth, browser_pilot, site_work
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
    with _class_cursor(*scope) as cur:
        roster, day = load_roster(cur, teacher_id), local_today(cur, teacher_id)
    try:
        decision = site_work.decide(teacher_id, request, roster, day)
    except PlanningUnavailable as exc:
        raise HTTPException(exc.status, str(exc)) from None
    result = decision.model_dump(exclude_none=True)
    if (decision.action.kind == "finish" and decision.action.outcome != "blocked" and decision.summary
            and site_work.instructional(request.observation.evidence, roster)):
        result["summary_token"] = _summary_token(scope, request.observation.host, decision.summary, decision.recommendation)
    return result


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
        roster = load_roster(cur, teacher_id)
        summary = _SUMMARIES[request.status]
        recommendation = None
        if request.status == "verified" and site_work.instructional(request.receipt.detail, roster):
            summary = request.receipt.detail
        elif request.status == "blocked" and request.receipt.detail in _BLOCKED_REASONS:
            summary = request.receipt.detail
        elif (request.status == "complete" and site_work.instructional(request.summary, roster)
              and request.summary_token and hmac.compare_digest(request.summary_token,
                  _summary_token(scope, request.host, request.summary, request.recommendation))):
            summary = request.summary
            recommendation = request.recommendation if site_work.instructional(request.recommendation, roster) else None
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
def recent_results(class_id: UUID, teacher_id: Teacher):
    scope = (teacher_id, str(class_id))
    with _class_cursor(*scope) as cur:
        cur.execute("SELECT " + _FIELDS + """ FROM site_work_results WHERE teacher_id=%s AND class_id=%s
                    ORDER BY created_at DESC,run_id LIMIT 20""", scope)
        return {"results": cur.fetchall()}
