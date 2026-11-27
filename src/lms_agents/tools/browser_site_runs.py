"""Durable reservations and safe activity history for teacher-directed browser work."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from psycopg2.extras import Json

from src.lms_agents.tools import auth, site_work
from src.lms_agents.tools.google_integration_sync import transaction

CHECKPOINT = 24
MAX_STEPS = 96
LEASE = timedelta(minutes=2)
TERMINAL = {"stopped", "complete"}


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def plan_cipher():
    key = hmac.digest(auth._jwt_secret().encode(), b"browser-site-plan-v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def first_plan(task, request):
    """Reserve before any model call. Lost responses can be recovered without repeating the call."""
    fingerprint = digest(request.model_dump(mode="json", exclude_none=True))
    with transaction() as cur:
        cur.execute("""INSERT INTO browser_site_plans(task_id,fingerprint) VALUES (%s,%s)
                     ON CONFLICT (task_id) DO NOTHING RETURNING task_id""", (task, fingerprint))
        if cur.fetchone():
            return None
        cur.execute("SELECT fingerprint,proposal FROM browser_site_plans WHERE task_id=%s", (task,))
        row = cur.fetchone()
        if row["fingerprint"] != fingerprint:
            raise HTTPException(409, "Start a new task for a different instruction.")
        if not row["proposal"]:
            raise HTTPException(409, "The original task is still planning or was interrupted. Reconnect to see its status.")
        try:
            return plan_cipher().decrypt(bytes(row["proposal"])).decode()
        except InvalidToken:
            raise HTTPException(409, "The saved plan could not be read. Start a new task.") from None


def remember_plan(task, plan):
    with transaction() as cur:
        cur.execute("UPDATE browser_site_plans SET proposal=%s WHERE task_id=%s",
                    (plan_cipher().encrypt(plan.model_dump_json().encode()), task))


def discard_unspent_plan(task):
    with transaction() as cur:
        cur.execute("DELETE FROM browser_site_plans WHERE task_id=%s AND proposal IS NULL", (task,))


def surface(observation):
    # Ephemeral DOM IDs and screen movement alone do not establish progress. The recorded
    # fingerprint changes when the set of teaching controls, choices or reviewed evidence changes.
    def signature(control):
        return (control.kind, control.label, control.enabled, control.relevance,
                sorted((option.label, option.relevance if option.relevance is not None else -1) for option in control.options))
    controls = sorted((signature(c) for c in observation.controls), key=lambda c: json.dumps(c))
    seen = observation.open
    if seen is None:
        return digest((controls, observation.topicMatched, observation.evidence))
    # On the real page, progress is a different address, different text or a different set of things to use.
    page = (seen.page.path, seen.page.title, len(seen.page.text) // 200,
            sorted((c.kind, c.label, c.state or "", c.value or "") for c in seen.controls))
    return digest((controls, observation.topicMatched, observation.evidence, page))


def recent_activity(prior, history):
    recent = []
    for action in history:
        event = action.model_dump(exclude_none=True)
        if event.get("label") not in site_work.CAPTIONS:
            event.pop("label", None)
        recent.append(event)
    # A restored client may know only the latest observation. Match overlapping history
    # before appending it so reopening the panel does not create fictional activity.
    overlap = min(len(prior), len(recent))
    while overlap and prior[-overlap:] != recent[:overlap]:
        overlap -= 1
    return (prior + recent[overlap:])[-12:]


def scoped_task(cur, scope, task):
    if not task:
        raise HTTPException(422, "Start this task from the paired extension.")
    cur.execute("""SELECT outcome,site_planned,kind FROM browser_pilot_tasks
                    WHERE task_id=%s AND teacher_id=%s AND class_id=%s FOR UPDATE""", (task, *scope))
    row = cur.fetchone()
    if not row or not row["site_planned"] or row["kind"] in ("optionc", "classdojo"):
        raise HTTPException(409, "Start a teaching-site task in the selected class.")
    return row["outcome"]


def read(cur, task):
    cur.execute("SELECT * FROM browser_site_runs WHERE task_id=%s", (task,))
    return cur.fetchone()


def start(cur, task, run):
    cur.execute("""INSERT INTO browser_site_runs(task_id,run_id,state,allowance)
                   VALUES (%s,%s,'working',%s) ON CONFLICT (run_id) DO NOTHING RETURNING *""", (task, str(run), MAX_STEPS))
    row = cur.fetchone()
    if not row:
        raise HTTPException(409, "This run is already bound to another task.")
    return row


def view(row, reason=None):
    if not row:
        return {"state": "new", "run_id": None, "steps": 0, "allowance": MAX_STEPS, "checkpoint": 0, "reason": None,
                "active_seconds": 0, "waiting_seconds": 0, "last_revision": None, "activity": []}
    elapsed = max(0, (datetime.now(timezone.utc) - row["changed_at"]).total_seconds())
    active = row["active_ms"] / 1000 + (elapsed if row["state"] == "working" else 0)
    waiting = row["waiting_ms"] / 1000 + (elapsed if row["state"] in ("waiting", "paused") else 0)
    return {
        "state": row["state"], "run_id": str(row["run_id"]), "steps": row["steps"],
        "allowance": row["allowance"], "checkpoint": row["checkpoint"], "reason": reason or row["reason"],
        "last_revision": row["revisions"][-1] if row["revisions"] else None,
        "activity": row["activity"], "active_seconds": int(active), "waiting_seconds": int(waiting),
    }


def change(cur, row, state, reason=None):
    if row["state"] == state:
        # A manual pause at the allowance boundary must still display the renewal
        # choice. Updating its reason must not restart the waiting-time interval.
        if reason == "step_limit" and row["reason"] != reason:
            cur.execute("UPDATE browser_site_runs SET reason=%s WHERE task_id=%s RETURNING *", (reason, row["task_id"]))
            return cur.fetchone()
        return row
    cur.execute("""UPDATE browser_site_runs SET
                 active_ms=active_ms+CASE WHEN state='working' THEN GREATEST(0,extract(epoch FROM
                    (statement_timestamp()-changed_at))*1000)::bigint ELSE 0 END,
                 waiting_ms=waiting_ms+CASE WHEN state IN ('waiting','paused') THEN GREATEST(0,extract(epoch FROM
                    (statement_timestamp()-changed_at))*1000)::bigint ELSE 0 END,
                 changed_at=statement_timestamp(),pending_revision=NULL,pending_at=NULL,state=%s,reason=%s
                 WHERE task_id=%s RETURNING *""", (state, reason, row["task_id"]))
    return cur.fetchone()


def check_run(row, run):
    if row and str(row["run_id"]) != str(run):
        raise HTTPException(409,"Return to the original teaching tab to continue this task.")


def stop_clock(cur, task):
    cur.execute("""UPDATE browser_task_timing SET
        active_ms=active_ms+CASE WHEN phase='working' THEN GREATEST(0,extract(epoch FROM
            statement_timestamp()-changed_at)*1000)::bigint ELSE 0 END,
        waiting_ms=waiting_ms+CASE WHEN phase='waiting' THEN GREATEST(0,extract(epoch FROM
            statement_timestamp()-changed_at)*1000)::bigint ELSE 0 END,
        phase='finished',changed_at=statement_timestamp() WHERE task_id=%s AND phase<>'finished'""", (task,))


def reserve(cur, scope, task, request):
    outcome = scoped_task(cur, scope, task)
    run, observation = str(request.run_id or task), request.observation
    command = digest(request.message)
    row = read(cur, task)
    if not row:
        if outcome != "active":
            raise HTTPException(409, "This browser task has ended.")
        row = start(cur,task,run)
    check_run(row, run)
    if row["host"] is not None and (row["host"] != observation.host or row["command_hash"] != command):
        raise HTTPException(409, "This command or teaching site changed. Start a new task.")
    if outcome != "active" and row["state"] not in TERMINAL:
        row = change(cur,row,"complete" if outcome == "completed" else "stopped",outcome)
    if row["state"] != "working":
        return False, view(row)
    revision = str(observation.revision)
    if row["pending_revision"]:
        if datetime.now(timezone.utc)-row["pending_at"] > LEASE:
            return False, view(change(cur,row,"paused","interrupted"))
        return False, view(row,"planning")
    if revision in row["revisions"]:
        return False, view(row,"observe_again")
    if row["steps"] >= row["allowance"]:
        return False,view(change(cur,row,"paused","step_limit"))
    stamp = surface(observation)
    is_new = stamp not in row["surfaces"]
    real_progress = is_new or row["steps"]-row["last_progress"] < CHECKPOINT//2
    at_checkpoint = row["steps"] > 0 and row["steps"] % CHECKPOINT == 0 and row["checkpoint"] < row["steps"]//CHECKPOINT
    if at_checkpoint:
        cur.execute("UPDATE browser_site_runs SET checkpoint=steps/%s WHERE task_id=%s RETURNING *",(CHECKPOINT,task))
        row=cur.fetchone()
        if not real_progress:
            return False,view(change(cur,row,"paused","no_progress"))
    cur.execute("""UPDATE browser_site_runs SET steps=steps+1,revisions=array_append(revisions,%s::text),
                 surfaces=CASE WHEN %s THEN array_append(surfaces,%s::text) ELSE surfaces END,
                 last_progress=CASE WHEN %s THEN steps+1 ELSE last_progress END,
                 host=%s,command_hash=%s,activity=%s,pending_revision=%s,pending_at=clock_timestamp(),reason=NULL
                 WHERE task_id=%s RETURNING *""", (revision,is_new,stamp,is_new,observation.host,command,
                                                   Json(recent_activity(row["activity"],request.history)),revision,task))
    return True,view(cur.fetchone())


def released(cur, task, revision, *, failure=None):
    # A cancelled or superseded model response can never perform its action.
    cur.execute("""UPDATE browser_site_runs SET pending_revision=NULL,pending_at=NULL
                 WHERE task_id=%s AND pending_revision=%s AND state='working'
                   AND EXISTS (SELECT 1 FROM browser_pilot_tasks t WHERE t.task_id=browser_site_runs.task_id
                               AND t.outcome='active') RETURNING *""", (task, str(revision)))
    row = cur.fetchone()
    if not row:
        row = read(cur, task)
        cur.execute("SELECT outcome FROM browser_pilot_tasks WHERE task_id=%s", (task,))
        outcome = cur.fetchone()["outcome"]
        if row and row["state"] not in TERMINAL and outcome != "active":
            row = change(cur, row, "complete" if outcome == "completed" else "stopped", outcome)
        return False, view(row)
    if failure:
        row=change(cur,row,"paused",failure)
    return True,view(row)


def transition(cur, scope, task, request):
    outcome = scoped_task(cur,scope,task)
    row = read(cur,task)
    if not row:
        row = start(cur,task,request.run_id)
    check_run(row,request.run_id)
    if row["state"] in TERMINAL:
        return view(row)
    if outcome != "active":
        return view(change(cur,row,"complete" if outcome == "completed" else "stopped",outcome))
    last = view(row)["last_revision"]
    if request.transition != "stop" and request.expected_revision and str(request.expected_revision) != last:
        raise HTTPException(409,"The task advanced. Refresh its status.")
    states = {"pause":("paused","teacher_paused"),"wait":("waiting","teacher_review"),
              "resume":("working",None),"continue":("working",None),"stop":("stopped","teacher_stopped")}
    state, reason = states[request.transition]
    if state == "working" and row["steps"] >= row["allowance"]:
        if (row["state"] == "paused" and row["reason"] == "step_limit" and request.transition == "resume"
                and request.extend_allowance and last and str(request.expected_revision) == last):
            cur.execute("UPDATE browser_site_runs SET allowance=allowance+%s WHERE task_id=%s RETURNING *",(MAX_STEPS,task))
            row=cur.fetchone()
        else:
            return view(change(cur,row,"paused","step_limit"))
    if row["state"] == "paused" and request.transition not in ("resume","stop","pause"):
        return view(row)
    if request.transition == "stop":
        cur.execute("UPDATE browser_pilot_tasks SET outcome='stopped',updated_at=now() WHERE task_id=%s AND outcome='active'", (task,))
        stop_clock(cur, task)
    return view(change(cur,row,state,reason))


def finish(cur, task, run, host, status):
    if not task:
        return
    row=read(cur,task)
    if not row:
        return
    # Version 0.8.0 did not send its local run ID during planning.
    if str(row["run_id"]) != task:
        check_run(row,run)
    if row["host"] and row["host"] != host:
        raise HTTPException(409,"The receipt belongs to a different teaching site.")
    if row["state"] in TERMINAL:
        previous = "stopped" if row["reason"] == "teacher_stopped" else row["reason"]
        if previous != status:
            raise HTTPException(409,"This teaching-site task already has a different outcome.")
        return
    change(cur,row,"complete" if status in ("verified","complete") else "stopped",status)
