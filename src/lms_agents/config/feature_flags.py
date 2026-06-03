"""Feature flags.

MATERIAL SOURCE SWITCH
----------------------
When a teacher approves a lesson plan, the planner needs materials (slide decks,
worksheets, quizzes, ...) for each work_order. There are two ways to get them:

  * "library"  (DEFAULT) — PULL a pre-built, human-curated material from the
    prebuilt_activities library, matched by standard / grade / subject / type.
    This guarantees quality (the library is hand-built) and is the active path
    while AI generation quality is still maturing.

  * "generate" — AI-GENERATE the material on the fly via the assignment crew /
    slide generator. This is the dormant pipeline. It stays fully built and
    tested; flip the switch to turn it back on once AI quality clears the bar.

Flip it with the env var:  LULIA_MATERIAL_SOURCE=generate   (or =library)

The whole AI-generation pipeline is preserved behind this single switch so that
turning it back on is a one-line config change, not a rebuild.
"""
import os

_VALID = ("library", "generate")


def material_source() -> str:
    """Where the planner gets a lesson's materials: 'library' (default) or 'generate'."""
    v = (os.environ.get("LULIA_MATERIAL_SOURCE") or "library").strip().lower()
    return v if v in _VALID else "library"


def generation_enabled() -> bool:
    """True only when the AI-generation pipeline is switched on."""
    return material_source() == "generate"
