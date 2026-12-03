"""Teacher-directed grade entry and point handoffs using classroom-scoped browser tasks."""
import hashlib
import json
import os
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import Json, RealDictCursor
from pydantic import Field, field_validator, model_validator

from src.lms_agents.routers.browser_coaching import require_browser_assistant
from src.lms_agents.routers.class_folder import _class_or_404, get_db
from src.lms_agents.routers.student_practice import Input, Teacher, _class_cursor
from src.lms_agents.tools import browser_pilot, lulia_ask, sheet_codes
from src.lms_agents.tools.claude_client import get_client, llm_api_key
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.lulia_drafts import local_today

router = APIRouter(prefix="/lulia/browser-tasks/{class_id}/teacher-sites", tags=["Browser assistant"],
                   dependencies=[Depends(require_browser_assistant), Depends(browser_pilot.command_scope)])
DB = Annotated[object, Depends(get_db)]
Provider = Literal["optionc", "classdojo"]
Control = Literal["classes", "section", "gradebook", "term", "assignment", "addAssignment"]
LinkId = Annotated[str, Field(pattern=r"^link_[0-9a-f]{16}$")]
# Vocabulary for public menu captions. Reject personal data before model use,
# including for calls that did not come through the extension.
MENU_WORDS = frozenset((
    "academic academics assessment assessments assignment assignments book books center class classes classroom "
    "course courses dashboard directory faculty grade gradebook grades grading home instruction instructional "
    "learning list management menu my of overview portal resources school section sections staff teaching teacher "
    "teachers the tools view workspace workspaces and for"
).split())
SKILL = "Completed work"


class Source(Input):
    command: str = Field(default="", max_length=800)
    assignmentId: UUID | None = None


class Approval(Input):
    assignmentId: UUID
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


class PointConfirmation(Approval):
    studentIds: list[UUID] = Field(min_length=1, max_length=500)


class GradeApproval(Approval):
    destinationKey: str = Field(pattern=r"^[0-9a-f]{64}$")


class NavigationLink(Input):
    kind: LinkId
    label: str = Field(min_length=1, max_length=56)

    @field_validator("label")
    @classmethod
    def public_caption(cls, value):
        words = value.split(" ")
        if len(words) > 5 or any(word not in MENU_WORDS for word in words):
            raise ValueError("Use only a recognized navigation caption.")
        return value


class Step(Input):
    controls: list[Control | LinkId] = Field(min_length=1, max_length=18)
    links: list[NavigationLink] = Field(default_factory=list, max_length=12)
    objective: Literal["find_section", "find_grading_period", "find_assignment"] | None = None

    @model_validator(mode="after")
    def match_offered_links(self):
        listed = [link.kind for link in self.links]
        dynamic = {kind for kind in self.controls if kind.startswith("link_")}
        if len(set(listed)) != len(listed) or set(listed) != dynamic:
            raise ValueError("Each navigation link must have one matching visible caption.")
        return self


class RowStatus(Input):
    studentId: UUID
    status: Literal["verified", "skipped", "unresolved"]


class Receipt(Input):
    assignmentId: UUID
    destinationKey: str = Field(pattern=r"^[0-9a-f]{64}$")
    rows: list[RowStatus] = Field(max_length=500)
    outcome: Literal["verified", "partial", "uncertain", "stopped"]


class History(Input):
    assignmentId: UUID


class Stop(Input):
    pass


def operation():
    value = browser_pilot.task_id()
    if not value:
        raise HTTPException(422, "Open this action from the paired Lulia extension.")
    return value


def provider_task(conn, provider, *, active=False):
    task = operation()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT outcome FROM browser_pilot_tasks WHERE task_id=%s AND kind=%s", (task,provider))
        row = cur.fetchone()
    if not row or (active and row["outcome"] in ("completed","stopped","blocked")):
        raise HTTPException(409, "Start a new task for this teaching site.")
    return task


def tokens(text):
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {w.rstrip("s") for w in words}


def topic_words(command):
    ignore = tokens("please put enter input post find my the a an for in on of with and into grades graded grade "
                    "assignment assignments work completed points point give all students graders approved class "
                    "optionc classdojo dojo first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth")
    return {w for w in tokens(command) - ignore if not re.fullmatch(r"\d+(st|nd|rd|th)?", w)}


def choose_assignment(options, command):
    """A unique explicit title or topic is sufficient; a tie stays with the teacher."""
    query = topic_words(command)
    if not query:
        return options[0]["id"] if len(options) == 1 else None
    matches = [o["id"] for o in options if query <= tokens(o["title"])]
    return matches[0] if len(matches) == 1 else None


def requested_grade(command):
    words = {w: str(i) for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}
    grade = re.search(r"\b(?:grade\s+(\d{1,2})|(\d{1,2})(?:st|nd|rd|th)[- ]+grad\w*|(" +
                      "|".join(words) + r")[- ]+grad\w*)\b", command.lower())
    return (grade[1] or grade[2] or words[grade[3]]) if grade else None


def matching_classes(cur, cid, teacher, command):
    grade = requested_grade(command)
    if not grade:
        return []
    cur.execute("""SELECT DISTINCT c.class_id::text,c.name,c.subject,c.period,COALESCE(gc.title,a.title) AS title
                   FROM classes c JOIN students st ON st.class_id=c.class_id AND st.active
                   JOIN submissions s ON s.student_id=st.student_id AND s.approved_at IS NOT NULL
                   JOIN assignments a ON a.assignment_id=s.assignment_id AND a.teacher_id=c.teacher_id
                                      AND COALESCE(s.class_id,a.class_id)=c.class_id
                   LEFT JOIN gradebook_columns gc ON gc.assignment_id=a.assignment_id AND gc.class_id=c.class_id AND gc.teacher_id=c.teacher_id
                   LEFT JOIN gradebook_marks m ON m.column_id=gc.column_id AND m.student_id=st.student_id
                   WHERE c.teacher_id=%s AND c.archived_at IS NULL AND c.grade_level=%s
                     AND NOT COALESCE(gc.hidden,false) AND m.status IS DISTINCT FROM 'excused'
                     AND NOT COALESCE(m.status IN ('missing','score') AND m.updated_at>=s.created_at,false)
                   ORDER BY c.name,c.period,title""", (teacher, grade))
    classes = {}
    query = topic_words(command)
    for row in cur.fetchall():
        if query <= tokens(row["title"] + " " + row["subject"] + " " + row["name"]):
            classes[row["class_id"]] = " · ".join(filter(None, [row["name"], row["period"]]))
    return [] if str(cid) in classes else [{"id":k,"label":v} for k,v in classes.items()]


def _source(conn, cid, teacher, request):
    assignment = str(request.assignmentId) if request.assignmentId else None
    # Each row approval rechecks this assignment, so read only its reviewed papers
    # and active class roster. Honor the same hidden columns, excusals and papers set aside (typed over or marked missing) as Grades.
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cls = _class_or_404(cur, str(cid), teacher)
        cur.execute("""SELECT s.student_id::text,s.assignment_id::text,COALESCE(gc.title,a.title) AS title,
                              SUM(g.points_earned) AS earned,SUM(g.points_possible) AS possible
                       FROM submissions s JOIN assignments a USING(assignment_id)
                       JOIN grades g USING(submission_id)
                       LEFT JOIN gradebook_columns gc ON gc.assignment_id=a.assignment_id AND gc.teacher_id=a.teacher_id
                            AND gc.class_id=COALESCE(s.class_id,a.class_id)
                       LEFT JOIN gradebook_marks m ON m.column_id=gc.column_id AND m.student_id=s.student_id
                       WHERE a.teacher_id=%s AND COALESCE(s.class_id,a.class_id)=%s AND s.approved_at IS NOT NULL
                         AND NOT COALESCE(gc.hidden,false) AND m.status IS DISTINCT FROM 'excused'
                         AND NOT COALESCE(m.status IN ('missing','score') AND m.updated_at>=s.created_at,false)
                         AND (%s::uuid IS NULL OR s.assignment_id=%s::uuid)
                       GROUP BY s.submission_id,a.title,gc.title ORDER BY s.created_at DESC,s.submission_id""",
                    (teacher, str(cid), assignment, assignment))
        papers = cur.fetchall()
    roster = sheet_codes.roster(conn, str(cid))
    if cls["archived_at"]:
        raise HTTPException(409, "Choose an active class.")
    if not assignment:
        grade = requested_grade(request.command)
        if grade and str(cls["grade_level"]) != grade:
            raise HTTPException(409, "Choose the requested grade in the Lulia class picker, then repeat the command.")
    active = {str(s["student_id"]) for s in roster}
    latest = {}
    titles = {}
    for p in papers:
        sid, aid = str(p["student_id"]), str(p["assignment_id"])
        if sid in active:
            latest.setdefault((aid, sid), p)
            titles[aid] = p["title"]
    options = [{"id": key, "title": title} for key, title in sorted(titles.items(), key=lambda t: (t[1].casefold(), t[0]))]
    if assignment and assignment not in titles:
        raise HTTPException(409, "This assignment has no approved grades for the active class roster.")
    assignment = assignment or choose_assignment(options, request.command)
    if not assignment:
        return options, None
    rows = []
    for student in roster:
        sid = str(student["student_id"])
        paper = latest.get((assignment, sid))
        rows.append({"studentId": sid, "name": student["display_name"], "earned": float(paper["earned"])
                     if paper and paper["earned"] is not None else None, "possible": float(paper["possible"])
                     if paper and paper["possible"] is not None else None})
    maxima = {row["possible"] for row in rows if row["earned"] is not None}
    data = {"assignmentId": assignment, "title": titles[assignment], "className": cls["name"], "section": cls["name"],
            "period": cls["period"], "points": next(iter(maxima)) if len(maxima) == 1 else None, "rows": rows}
    data["revision"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return options, data


def _dojo_awarded(cur, cid, assignment):
    cur.execute("""SELECT student_id::text FROM class_point_awards
                   WHERE class_id=%s AND assignment_id=%s AND skill=%s ORDER BY student_id""",
                (str(cid), assignment, SKILL))
    return [r["student_id"] for r in cur.fetchall()]


def optionc_entry_enabled(cur, teacher_id):
    """The configured personal grant is a default for one enrolled, active teacher."""
    cur.execute("""SELECT COALESCE(o.enabled,
                       encode(sha256(convert_to(lower(trim(t.email)), 'UTF8')), 'hex')=%s
                       AND NOT EXISTS (SELECT 1 FROM teachers other WHERE other.teacher_id<>t.teacher_id
                                       AND lower(trim(other.email))=lower(trim(t.email)))) AS enabled
                   FROM teachers t
                   JOIN teacher_feature_overrides pilot ON pilot.teacher_id=t.teacher_id
                       AND pilot.flag_key='browser_assistant' AND pilot.enabled
                   LEFT JOIN teacher_feature_overrides o ON o.teacher_id=t.teacher_id AND o.flag_key='optionc_grade_entry'
                   WHERE t.teacher_id=%s AND t.account_status='active'""",
                (os.getenv("LULIA_OPTIONC_PILOT_ACCOUNT_SHA256", "").strip().lower(), teacher_id))
    account = cur.fetchone()
    return bool(account and account["enabled"])


@router.post("/{provider}/source")
def source(class_id: UUID, provider: Provider, request: Source, teacher_id: Teacher, conn: DB):
    task = operation()
    with _class_cursor(teacher_id, str(class_id)) as cur:
        if provider == "optionc" and not request.assignmentId:
            candidates = matching_classes(cur, class_id, teacher_id, request.command)
            if candidates:
                return {"classChoices": candidates, "source": None, "assignments": [], "writesEnabled": False}
    opts, data = _source(conn, class_id, teacher_id, request)
    browser_pilot._check_scope((task,teacher_id,str(class_id)), True)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""UPDATE browser_pilot_tasks SET kind=%s,last_step=%s WHERE task_id=%s AND kind IN ('planning',%s)
                       RETURNING task_id""", (provider, provider, task, provider))
        if not cur.fetchone():
            raise HTTPException(409, "Start a new task for this site.")
        enabled = provider == "optionc" and optionc_entry_enabled(cur, teacher_id)
        awarded = _dojo_awarded(cur, class_id, data["assignmentId"]) if provider == "classdojo" and data else []
    conn.commit()
    if data and provider == "classdojo":
        data["rows"] = [{"studentId": r["studentId"], "name": r["name"], "approved": r["earned"] is not None}
                        for r in data["rows"]]
    return {"assignments": opts, "source": data, "writesEnabled": enabled, "awarded": awarded}


def current_source(conn, cid, teacher, request):
    _, data = _source(conn, cid, teacher, Source(assignmentId=request.assignmentId))
    if data["revision"] != request.revision:
        raise HTTPException(409, "The approved grades or roster changed. Review the updated list.")
    return data


@router.post("/optionc/authorize")
def authorize(class_id: UUID, request: GradeApproval, teacher_id: Teacher, conn: DB):
    task = provider_task(conn, "optionc", active=True)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        if not optionc_entry_enabled(cur, teacher_id):
            raise HTTPException(403, "Live OptionC entry has not been enabled for this teacher.")
    data = current_source(conn, class_id, teacher_id, request)
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO optionc_grade_runs(task_id,assignment_id,destination_key,outcome,rows)
                       SELECT task_id,%s,%s,'approved','[]'::jsonb FROM browser_pilot_tasks
                       WHERE task_id=%s AND kind='optionc'
                       ON CONFLICT(task_id) DO UPDATE SET updated_at=now()
                       WHERE optionc_grade_runs.assignment_id=EXCLUDED.assignment_id
                       AND optionc_grade_runs.destination_key=EXCLUDED.destination_key AND optionc_grade_runs.outcome<>'verified'
                       RETURNING task_id""",(str(request.assignmentId),request.destinationKey,task))
        if not cur.fetchone():
            raise HTTPException(409, "This task already finished or belongs to a different assignment.")
    conn.commit()
    return {"writesEnabled": True, "source": data}


@router.post("/classdojo/confirm")
def confirm_points(class_id: UUID, request: PointConfirmation, teacher_id: Teacher, conn: DB):
    task = provider_task(conn, "classdojo")
    data = current_source(conn, class_id, teacher_id, request)
    eligible = {r["studentId"] for r in data["rows"] if r["earned"] is not None}
    selected = {str(sid) for sid in request.studentIds}
    if not selected <= eligible:
        raise HTTPException(409, "Only students with an approved grade can receive this award.")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""INSERT INTO class_point_awards (class_id, assignment_id, student_id, skill, task_id)
                       SELECT %s,%s,sid,%s,%s FROM unnest(%s::uuid[]) AS sid ON CONFLICT DO NOTHING""",
                    (str(class_id), str(request.assignmentId), SKILL, task, list(selected)))
        awarded = _dojo_awarded(cur, class_id, str(request.assignmentId))
        cur.execute("UPDATE browser_pilot_tasks SET outcome='completed',updated_at=now() WHERE task_id=%s", (task,))
    conn.commit()
    return {"awarded": awarded}


@router.post("/optionc/navigate")
def navigate(class_id: UUID, request: Step, teacher_id: Teacher, conn: DB):
    provider_task(conn, "optionc", active=True)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        day = local_today(cur, teacher_id)
    if not llm_api_key("openai"):
        raise HTTPException(503, "OpenAI navigation is unavailable.")
    if not lulia_ask._take_call(teacher_id, day):
        raise HTTPException(429, lulia_ask.OUT_OF_ASKS)
    choices = list(dict.fromkeys(request.controls))
    observed = choices
    if request.links or request.objective:
        labels = {link.kind: link.label for link in request.links}
        observed = {"objective": request.objective or "find_assignment",
                    "controls": [{"kind": kind, "label": labels.get(kind, kind)} for kind in choices]}
    try:
        with usage_context(agent="browser_assistant", teacher_id=teacher_id):
            response = get_client(provider="openai").messages.create(
                model=lulia_ask.DEFAULT_MODEL, max_tokens=100,
                system="Find the teacher's class assignment in OptionC. Choose the most direct visible control "
                       "toward the current objective. An ordinary navigation link may lead through another menu. "
                       "Prefer an existing assignment over opening a new assignment form.",
                messages=[{"role": "user", "content": json.dumps(observed)}],
                tools=[{"name": "choose", "description": "Select a visible navigation action.",
                        "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": choices}},
                                         "required": ["kind"], "additionalProperties": False}}],
                tool_choice={"type": "tool", "name": "choose"})
        kind = next(b.input["kind"] for b in response.content if b.type == "tool_use" and b.name == "choose")
        if kind not in choices:
            raise ValueError
    except Exception:
        raise HTTPException(503, "Lulia could not select a recognized gradebook control. Try again.") from None
    return {"kind": kind}


@router.post("/optionc/history")
def history(class_id: UUID, request: History, teacher_id: Teacher, conn: DB):
    task = provider_task(conn, "optionc")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""SELECT rows,outcome,destination_key AS "destinationKey" FROM optionc_grade_runs
                       WHERE task_id=%s AND assignment_id=%s""", (task, str(request.assignmentId)))
        return cur.fetchone() or {"rows": [], "outcome": None, "destinationKey": None}


@router.post("/optionc/receipt")
def receipt(class_id: UUID, request: Receipt, teacher_id: Teacher, conn: DB):
    task = provider_task(conn, "optionc")
    rows = [row.model_dump(mode="json") for row in request.rows]
    if request.outcome == "verified" and (not rows or any(r["status"] == "unresolved" for r in rows)):
        raise HTTPException(422, "Resolve outstanding grade entries before marking this batch verified.")
    ids = [row["studentId"] for row in rows]
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT student_id FROM students WHERE class_id=%s AND student_id=ANY(%s::uuid[])",
                    (str(class_id), ids))
        if len(cur.fetchall()) != len(ids):
            raise HTTPException(409, "The result rows do not match this class.")
        cur.execute("""UPDATE optionc_grade_runs SET rows=%s,outcome=%s,updated_at=now()
                       WHERE task_id=%s AND assignment_id=%s AND destination_key=%s
                       AND (outcome <> 'verified' OR (%s='verified' AND rows=%s::jsonb))
                       RETURNING task_id""", (Json(rows),request.outcome,task,str(request.assignmentId),
                                             request.destinationKey,request.outcome,Json(rows)))
        if not cur.fetchone():
            raise HTTPException(409, "This grade entry task has a different saved result.")
        outcome = {"verified": "completed", "stopped": "stopped"}.get(request.outcome, "uncertain")
        cur.execute("UPDATE browser_pilot_tasks SET outcome=%s,updated_at=now() WHERE task_id=%s", (outcome, task))
    conn.commit()
    return {"saved": True}


@router.post("/optionc/stop")
def stop(class_id: UUID, request: Stop, teacher_id: Teacher, conn: DB):
    task = provider_task(conn, "optionc")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""UPDATE browser_pilot_tasks SET updated_at=now(),outcome=CASE
                       WHEN outcome='completed' THEN outcome
                       WHEN EXISTS (SELECT 1 FROM optionc_grade_runs WHERE task_id=%s AND outcome IN ('partial','uncertain'))
                         THEN 'uncertain' ELSE 'stopped' END
                       WHERE task_id=%s RETURNING outcome""",(task,task))
        outcome = cur.fetchone()["outcome"]
        if outcome != "completed":
            cur.execute("UPDATE optionc_grade_runs SET updated_at=now(),outcome=%s WHERE task_id=%s",(outcome,task))
    conn.commit()
    return {"outcome":outcome}


@router.get("/results")
def recent_results(class_id: UUID, teacher_id: Teacher, task_id: UUID | None = None):
    task = str(task_id) if task_id else None
    with _class_cursor(teacher_id, str(class_id)) as cur:
        cur.execute("""SELECT r.task_id::text,a.title,'OptionC' AS provider,r.outcome,r.updated_at AS recorded_at,
                         (SELECT jsonb_agg(jsonb_build_object('name',COALESCE(s.display_name,'Student '||s.class_number),
                                 'status',item->>'status') ORDER BY s.class_number)
                          FROM jsonb_array_elements(r.rows) item JOIN students s ON s.student_id=(item->>'studentId')::uuid
                               AND s.class_id=t.class_id) AS students
                       FROM optionc_grade_runs r JOIN browser_pilot_tasks t USING(task_id)
                       JOIN assignments a ON a.assignment_id=r.assignment_id
                       WHERE t.teacher_id=%s AND t.class_id=%s AND (%s::uuid IS NULL OR r.task_id=%s)
                       UNION ALL
                       SELECT w.task_id::text,a.title,'ClassDojo','Teacher confirmed',MAX(w.confirmed_at),
                              jsonb_agg(jsonb_build_object('name',COALESCE(s.display_name,'Student '||s.class_number),
                                        'status','+1') ORDER BY s.class_number)
                       FROM class_point_awards w JOIN assignments a USING(assignment_id)
                       JOIN students s ON s.student_id=w.student_id AND s.class_id=w.class_id
                       WHERE a.teacher_id=%s AND w.class_id=%s AND (%s::uuid IS NULL OR w.task_id=%s)
                       GROUP BY w.task_id,a.title ORDER BY recorded_at DESC LIMIT 30""",
                    (teacher_id, str(class_id), task,task, teacher_id, str(class_id),task,task))
        return {"results": cur.fetchall()}
