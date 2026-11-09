"""Student access routes — Google SSO, class code, unique link.

Not implemented. The student-facing access methods described in the
`interactive-system` skill (Google SSO, class code + name + PIN, unique link)
have no backend yet. These routes used to answer 200 with a placeholder body,
which let an API consumer believe the flow worked. They now answer 501 so the
planned surface stays documented in OpenAPI without pretending to exist.
Interactive activities keep working through `routers/activities.py`.
"""
from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/student", tags=["Student Access"])


def _not_implemented(feature: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"Student {feature} is not implemented yet.",
    )


@router.post("/auth/google")
async def student_google_auth():
    """Google SSO for students (planned)."""
    raise _not_implemented("Google sign-in")


@router.post("/auth/class-code")
async def student_class_code():
    """Class code + name + PIN (planned)."""
    raise _not_implemented("class-code sign-in")


@router.get("/activity/{token}")
async def student_activity_link(token: str):
    """Unique link access (planned)."""
    raise _not_implemented("activity links")
