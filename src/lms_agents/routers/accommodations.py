"""Accommodation routes — profiles CRUD + generate modified versions."""
import os
from uuid import UUID, uuid4
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
import psycopg2
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import Json, RealDictCursor
from pydantic import BaseModel

from src.lms_agents.tools.accommodation_engine import (
    get_all_profiles, get_profile, apply_modifications, DEFAULT_PROFILES,
)
from src.lms_agents.crews.assignment_crew import render_python_view
from src.lms_agents.tools.answer_rules import grading_key
from src.lms_agents.tools.slide_artwork import carry_worksheet_artwork
from src.lms_agents.tools.auth import require_teacher, assert_owner_or_403

router = APIRouter(prefix="/accommodations", tags=["Accommodations"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


class CreateProfileRequest(BaseModel):
    teacher_id: str = "00000000-0000-0000-0000-000000000001"
    name: str
    type: str  # iep, 504, ell, gifted, custom
    modifications: dict


class GenerateRequest(BaseModel):
    assignment_id: str
    profiles: list[str]  # profile IDs
    teacher_id: str = "00000000-0000-0000-0000-000000000001"


@router.get("/profiles")
async def list_profiles(
    teacher_id: str = Depends(require_teacher),
):
    """List all accommodation profiles (defaults + custom)."""
    profiles = get_all_profiles(teacher_id)
    return {"profiles": profiles}


@router.post("/profiles")
async def create_profile(
    req: CreateProfileRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Create a custom accommodation profile."""
    cur = conn.cursor()
    profile_id = str(uuid4())
    cur.execute(
        """INSERT INTO accommodation_profiles
           (profile_id, teacher_id, name, type, modifications, is_default)
           VALUES (%s, %s::uuid, %s, %s, %s, false)""",
        (profile_id, teacher_id, req.name, req.type, Json(req.modifications)),
    )
    conn.commit()
    cur.close()
    return {"profile_id": profile_id, "status": "created"}


@router.put("/profiles/{profile_id}")
async def update_profile(
    profile_id: UUID,
    req: CreateProfileRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Update a custom profile."""
    cur = conn.cursor()
    cur.execute(
        """UPDATE accommodation_profiles
           SET name = %s, type = %s, modifications = %s
           WHERE profile_id = %s AND teacher_id = %s::uuid AND is_default IS NOT TRUE""",
        (req.name, req.type, Json(req.modifications), str(profile_id), teacher_id),
    )
    if cur.rowcount == 0:
        cur.close()
        return JSONResponse({"error": "Profile not found"}, status_code=404)
    conn.commit()
    cur.close()
    return {"profile_id": str(profile_id), "status": "updated"}


@router.delete("/profiles/{profile_id}")
async def delete_profile(
    profile_id: UUID,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """Delete a custom profile."""
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM accommodation_profiles WHERE profile_id = %s AND teacher_id = %s::uuid AND is_default IS NOT TRUE",
        (str(profile_id), teacher_id),
    )
    deleted = cur.rowcount
    conn.commit()
    cur.close()
    if not deleted:
        return JSONResponse({"error": "Profile not found"}, status_code=404)
    return {"status": "deleted"}


@router.post("/generate")
async def generate_accommodated(
    req: GenerateRequest,
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """
    Generate modified versions of an existing assignment for each profile.

    Uses the SAME template and theme (dignity principle).
    Returns array of new assignment IDs.
    """
    # Get the original assignment
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(
        "SELECT * FROM assignments WHERE assignment_id = %s AND teacher_id = %s",
        (req.assignment_id, teacher_id),
    )
    original = cur.fetchone()
    cur.close()

    if not original:
        return JSONResponse({"error": "Assignment not found"}, status_code=404)
    assert_owner_or_403(teacher_id, original["teacher_id"])
    req.teacher_id = teacher_id

    from src.lms_agents.tools import assessment_flow, quiz_key
    from src.lms_agents.tools.llm_usage import usage_context
    original = quiz_key.corrected_copy(original)
    original_content = original["questions"] or []
    template_id = original["output_template_id"]
    design_theme = original.get("design_theme") or "modern_clean"
    subject = ""  # Infer from standards
    grade = ""

    model_content = {
        "title": original["title"],
        "instructions": "",
        "questions": original_content if isinstance(original_content, list) else [],
    }
    saved_content = original.get("content_json")
    content = {**model_content, **saved_content} if isinstance(saved_content, dict) else model_content
    questions = content.get("questions") or model_content["questions"]
    if not isinstance(questions, list) or not questions or not all(isinstance(item, dict) for item in questions):
        return JSONResponse({"error": "This assignment has no editable questions."}, status_code=409)
    content["questions"] = questions
    model_content = {**model_content, "questions": model_content["questions"] or questions}
    work_order = original.get("work_order") or {}

    results = []
    for profile_id in req.profiles:
        profile = get_profile(profile_id, req.teacher_id)
        if not profile:
            results.append({"profile_id": profile_id, "error": "Profile not found"})
            continue

        # Validate changes before creating an assignment.
        try:
            with usage_context(agent="accommodation", teacher_id=teacher_id, assignment_id=req.assignment_id):
                modified_content = apply_modifications(
                    content, profile, work_order.get("subject") or subject,
                    work_order.get("grade_level") or grade, model_content=model_content,
                )
        except ValueError as exc:
            results.append({"profile_id": profile_id, "error": str(exc)})
            continue

        # A formatting-only adaptation keeps the teacher's saved answers and point values.
        same_questions = modified_content.get("questions") == questions
        if not same_questions:
            carry_worksheet_artwork(content, modified_content)
        saved_key = original.get("answer_key") if same_questions else {"accommodation": profile_id}
        corrections = (original.get("key_corrections") or {}) if same_questions else {}
        rubric = {"answer_key": grading_key({**original, "questions": content.get("questions")}, source=True)} if same_questions else {}
        if modified_content.get("sources") or not same_questions:
            if modified_content.get("sources"):
                from src.lms_agents.tools.humanities_work import adapted_key
            else:
                from src.lms_agents.tools.quiz_key import adapted_key
            # The adapted key is stored, so it keeps its math as written, as the rubric above does.
            current_key = {"answer_key": grading_key({**original, "questions": questions}, source=True)}
            try:
                saved_key = rubric = adapted_key(modified_content, current_key)
            except ValueError as exc:
                results.append({"profile_id": profile_id, "error": str(exc)})
                continue
        adapted_order, adapted_qa = assessment_flow.adaptation(
            {**work_order, "output_template_id": template_id} if template_id == "quiz_test" else work_order,
            original.get("qa_report") or {},
            modified_content, rubric, changed=not same_questions)
        student_html = render_python_view(template_id, modified_content, rubric, design_theme, False, adapted_order)
        answer_key_html = render_python_view(template_id, modified_content, rubric, design_theme, True, adapted_order)

        # Store as new assignment
        new_id = str(uuid4())
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO assignments
               (assignment_id, class_id, teacher_id, work_order_id, title,
                output_template_id, output_format, design_theme,
                standards_ids, questions, answer_key, status, file_paths, content_json, work_order, key_corrections, qa_report)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'complete', %s, %s, %s, %s, %s)""",
            (
                new_id,
                original["class_id"],
                str(original["teacher_id"]),
                f"ACCOM-{profile_id}-{req.assignment_id[:8]}",
                f"{original['title']} ({profile.get('name', profile_id)})",
                template_id,  # SAME template
                original.get("output_format", "html"),
                design_theme,  # SAME theme
                Json(original.get("standards_ids", [])),
                Json(modified_content.get("questions", [])),
                Json(saved_key),
                Json({
                    "parent_assignment_id": req.assignment_id,
                    "accommodation_profile": profile_id,
                    "student_html": student_html,
                    "answer_key_html": answer_key_html,
                }),
                Json(modified_content),
                Json(adapted_order),
                Json(corrections),
                Json(adapted_qa),
            ),
        )
        conn.commit()
        cur.close()

        results.append({
            "profile_id": profile_id,
            "profile_name": profile.get("name", profile_id),
            "assignment_id": new_id,
            "question_count": len(modified_content.get("questions", [])),
            "status": "complete",
            "student_html": student_html,
            "answer_key_html": answer_key_html,
        })

    return {
        "parent_assignment_id": req.assignment_id,
        "accommodation_versions": results,
        "total_generated": sum(1 for r in results if r.get("status") == "complete"),
    }
