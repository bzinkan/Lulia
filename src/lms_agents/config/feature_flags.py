"""Feature flags.

PRODUCT MODE SWITCH
-------------------
Lulia launches as a focused personal curriculum engine: curriculum/material
upload, Next Week planning, Print & Go, grades, library, and billing.
Everything outside that core loop (video, design studio, community, Canva, broad
tool menus, and other experiments) stays fully in the codebase but hidden from
the launch UX unless the full product is explicitly enabled.

  * "launch" (DEFAULT) — the focused teacher workflow:
    Upload -> Learn -> Plan -> Generate -> Approve -> Teach -> Grade.
  * "full" — the complete product: experimental/content surfaces and generation
    all come back. NOTHING is deleted to get to launch mode; it is gated.

Legacy note: "planning" is accepted as an alias for "launch" so older local env
files keep working.

Flip with:  LULIA_PRODUCT_MODE=full   (or =launch).  Frontend reads
GET /api/v1/config at runtime. Turning the full product back on is a config
change, not a rebuild:
    LULIA_PRODUCT_MODE=full  +  LULIA_MATERIAL_SOURCE=generate


MATERIAL SOURCE SWITCH
----------------------
When a teacher approves a lesson plan, the planner needs materials (slide decks,
worksheets, quizzes, ...) for each work_order. There are two ways to get them:

  * "library"  (DEFAULT) — TRY a pre-built, human-curated material from the
    prebuilt_activities library first, matched by standard / grade / subject /
    type. If no strong match exists, fall back to the preserved assignment
    generation pipeline and send the result through the launch quality gate.

  * "generate" — AI-GENERATE every material on the fly via the assignment crew /
    slide generator. This bypasses the library-first launch preference, but the
    pipeline stays fully built and tested.

Flip it with the env var:  LULIA_MATERIAL_SOURCE=generate   (or =library)

The whole AI-generation pipeline is preserved so that launch can prefer curated
materials without deleting or forking the existing generation system.
"""
import os
import re

_VALID = ("library", "generate")
_MODES = ("launch", "full")


def product_mode() -> str:
    """The product mode: 'launch' (default, focused workflow) or 'full'."""
    v = (os.environ.get("LULIA_PRODUCT_MODE") or "launch").strip().lower()
    if v == "planning":
        return "launch"
    return v if v in _MODES else "launch"


def full_product_enabled() -> bool:
    """True when the complete product (content surfaces + credit billing) is on."""
    return product_mode() == "full"


def launch_mode() -> bool:
    """True when running the focused launch product."""
    return product_mode() == "launch"


def planning_only() -> bool:
    """Backward-compatible alias for the old focused mode name."""
    return launch_mode()


def billing_enabled() -> bool:
    """Whether to sell subscriptions. Existing billing obligations remain active."""
    return (os.environ.get("LULIA_BILLING_ENABLED") or "0").strip().lower() in ("1", "true", "yes", "on")


def credit_packs_enabled() -> bool:
    """One-time sales require an independent, explicit opt-in."""
    return (os.environ.get("LULIA_CREDIT_PACKS_ENABLED") or "0").strip().lower() in ("1", "true", "yes", "on")


def teaching_examples_enabled() -> bool:
    """Shared examples have their own opt-in, separate from a teacher's Library."""
    return os.getenv("LULIA_TEACHING_EXAMPLES_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")


def material_source() -> str:
    """Where the planner gets a lesson's materials: 'library' (default) or 'generate'."""
    v = (os.environ.get("LULIA_MATERIAL_SOURCE") or "library").strip().lower()
    return v if v in _VALID else "library"


def create_video_enabled(teacher_id, *, cur=None) -> bool:
    """Create has its own rollout, independent of the browser assistant."""
    mode = os.environ.get("LULIA_CREATE_VIDEO", "off").strip().lower()
    if mode == "pilot" and teacher_id:
        from src.lms_agents.tools.feature_flags import teacher_override_enabled
        return teacher_override_enabled(str(teacher_id), "create_video", cur=cur)
    return mode == "public"


def writing_feedback_enabled(teacher_id, *, cur=None) -> bool:
    """Feedback on student writing in Google Docs. Which grades may use it is ``writing_feedback.access``."""
    mode = os.environ.get("LULIA_WRITING_FEEDBACK", "off").strip().lower()
    if mode == "pilot" and teacher_id:
        from src.lms_agents.tools.feature_flags import teacher_override_enabled
        return teacher_override_enabled(str(teacher_id), "writing_feedback", cur=cur)
    return mode == "public"


def reader_sources_mode() -> str:
    return "public" if os.getenv("LULIA_READER_SOURCES", "").strip().lower() == "public" else "off"


def reader_grade_support() -> bool:
    return os.getenv("LULIA_READER_GRADE_SUPPORT", "").strip().lower() in ("1", "on", "true", "public")


def reader_grade_fill() -> bool:
    return os.getenv("LULIA_READER_GRADE_FILL", "").strip().lower() in ("1", "on", "true", "public")


def reader_score_table_mode() -> str:
    """Pilot enables the review flow. Public also promotes Store installation."""
    mode = os.environ.get("LULIA_READER_SCORE_TABLE_MODE", "off").strip().lower()
    return mode if mode in ("pilot", "public") else "off"


def report_share_providers() -> list[str]:
    """Report sources a teacher may bring results from."""
    configured = set(os.environ.get("LULIA_REPORT_SHARE_PROVIDERS", "").lower().split(","))
    configured = {value.strip() for value in configured}
    return [provider for provider in ("ixl", "quill") if provider in configured]


def report_share_modes() -> dict[str, list[str]]:
    """What each enabled source's results may be used for."""
    configured = set(os.environ.get("LULIA_REPORT_SHARE_MODES", "").lower().split(","))
    configured = {value.strip() for value in configured}
    return {
        provider: [mode for mode in ("lessons", "growth") if f"{provider}:{mode}" in configured]
        for provider in report_share_providers()
    }


def _browser_mode() -> str:
    from src.lms_agents.tools.auth import is_prod_like_env

    value = os.environ.get("LULIA_BROWSER_ASSISTANT_ENABLED", "").strip().lower()
    if value in {"true", "1", "yes"}:
        return "pilot" if is_prod_like_env() else "local"
    return "pilot" if value == "pilot" else "off"


def browser_assistant_enabled(teacher_id=None, *, cur=None) -> bool:
    mode = _browser_mode()
    if mode != "pilot" or not teacher_id:
        return mode == "local"
    from src.lms_agents.tools.feature_flags import teacher_override_enabled
    return teacher_override_enabled(str(teacher_id), "browser_assistant", cur=cur)


def browser_report_providers() -> list[str]:
    """Reviewed class facts may enter browser tasks only for enabled lesson providers."""
    return [p for p, modes in report_share_modes().items() if "lessons" in modes]


def report_share_extension_ids(*, pilot_teacher=False) -> list[str]:
    """Chrome extension IDs of Lulia for Chrome that a dashboard may connect to."""
    if _browser_mode() == "pilot" and not pilot_teacher:
        return []
    configured = os.environ.get("LULIA_REPORT_SHARE_EXTENSION_IDS", "").lower().split(",")
    ids = [value.strip() for value in configured]
    return list(dict.fromkeys(value for value in ids if re.fullmatch(r"[a-p]{32}", value)))


def generation_enabled() -> bool:
    """True when every planner material should be generated instead of library-first."""
    return material_source() == "generate"
