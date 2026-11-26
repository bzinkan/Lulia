"""Pilot accounting for one teacher command. No page, prompt or student content."""
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.google_integration_sync import transaction
from src.lms_agents.tools.llm_usage import current_context, usage_context


async def command_scope(request: Request, class_id: UUID, teacher_id: Annotated[str, Depends(require_teacher)],
                        task_id: Annotated[UUID | None, Header(alias="X-Lulia-Browser-Task")] = None):
    if not task_id:
        yield
        return
    scope = (str(task_id), str(teacher_id), str(class_id))
    await run_in_threadpool(_check_scope, scope, request.url.path.endswith("/plan"))
    with usage_context(browser_task_id=str(task_id), teacher_id=str(teacher_id)):
        yield


def _check_scope(scope, create):
    with transaction() as cur:
        if create:
            cur.execute("""INSERT INTO browser_pilot_tasks(task_id,teacher_id,class_id)
                           SELECT %s,teacher_id,class_id FROM classes WHERE teacher_id=%s AND class_id=%s
                               AND archived_at IS NULL ON CONFLICT (task_id) DO UPDATE SET refused_before_call=FALSE
                               WHERE browser_pilot_tasks.teacher_id=EXCLUDED.teacher_id
                                 AND browser_pilot_tasks.class_id=EXCLUDED.class_id""", scope)
        cur.execute("""SELECT 1 FROM browser_pilot_tasks p JOIN classes c USING(class_id,teacher_id)
                       WHERE p.task_id=%s AND p.teacher_id=%s AND p.class_id=%s AND c.archived_at IS NULL""", scope)
        if not cur.fetchone():
            raise HTTPException(404, "This browser task is unavailable in the selected class.")


def task_id():
    return current_context().get("browser_task_id")


def planned(steps, reply_kind):
    if not task_id():
        return
    # Keep the original workflow when a review or intermediate result triggers replanning.
    kinds = ("make_video_slides", "make_video_worksheet", "find_video", "prepare_classroom", "make_material", "review_class_growth",
             "review_student_practice", "assign_site_practice", "work_on_site", "review_export")
    reply = "answer" if reply_kind == "answer" else "clarification"
    kind = next((s for s in kinds if s in steps), steps[0] if steps else reply)
    with transaction() as cur:
        cur.execute("""UPDATE browser_pilot_tasks SET kind=CASE WHEN kind='planning' THEN %s ELSE kind END,
                       last_step=CASE WHEN %s THEN 'clarification' ELSE %s END,
                       updated_at=now() WHERE task_id=%s""",
                    (kind, not steps and reply == "clarification", steps[-1] if steps else reply, task_id()))
    if not steps and reply == "answer":
        finish("completed")


def finish(outcome, *, last_step=None, before_call=False):
    if not task_id():
        return
    with transaction() as cur:
        if before_call:
            cur.execute("UPDATE browser_pilot_tasks SET refused_before_call=TRUE WHERE task_id=%s", (task_id(),))
        _finish(cur, outcome, last_step)


def site_receipt(cur, status):
    if task_id():
        if status in ("complete", "verified"):
            _finish(cur, "completed", "work_on_site")
        else:
            _finish(cur, status, None)


def _finish(cur, outcome, last_step):
    cur.execute("""UPDATE browser_pilot_tasks SET outcome=%s,updated_at=now()
                   WHERE task_id=%s AND outcome NOT IN ('completed','stopped','blocked')
                     AND (%s <> 'completed' OR last_step IS DISTINCT FROM 'clarification')
                     AND (%s::text IS NULL OR last_step=%s)""", (outcome, task_id(), outcome, last_step, last_step))
