"""Feature flags.

PRODUCT MODE SWITCH
-------------------
Lulia ships first as a focused, cheap LESSON-PLANNING product. Everything else
(AI content generation, the prebuilt library, the credit/wallet billing, and the
content surfaces — slides/worksheets/videos/clips/community/etc.) stays fully in
the codebase but DORMANT, surfaced only in "full" mode.

  * "planning" (DEFAULT) — the planning-only product: only the planning surfaces
    show, simple Free/Pro billing, no generation, no credits.
  * "full" — the complete product: content surfaces + credit billing + generation
    all come back. NOTHING was deleted to get to planning mode; it's gated.

Flip with:  LULIA_PRODUCT_MODE=full   (or =planning).  Frontend reads
NEXT_PUBLIC_LULIA_MODE. Turning the full product back on (when AI content quality
clears the bar) is a config change, not a rebuild:
    LULIA_PRODUCT_MODE=full  +  LULIA_MATERIAL_SOURCE=generate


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
_MODES = ("planning", "full")


def product_mode() -> str:
    """The product mode: 'planning' (default, focused planning tool) or 'full'."""
    v = (os.environ.get("LULIA_PRODUCT_MODE") or "planning").strip().lower()
    return v if v in _MODES else "planning"


def full_product_enabled() -> bool:
    """True when the complete product (content surfaces + credit billing) is on."""
    return product_mode() == "full"


def planning_only() -> bool:
    """True when running as the focused planning-only product (the default)."""
    return product_mode() == "planning"


def billing_enabled() -> bool:
    """Whether paid plans are active. DEFAULT OFF — the planning product is FREE for
    now (no Pro upsell, no class/tier limits enforced). Flip LULIA_BILLING_ENABLED=1
    to turn on the $4.99 Pro tier + tier limits. The billing infra stays fully built
    either way (nothing removed)."""
    return (os.environ.get("LULIA_BILLING_ENABLED") or "0").strip().lower() in ("1", "true", "yes", "on")


def material_source() -> str:
    """Where the planner gets a lesson's materials: 'library' (default) or 'generate'."""
    v = (os.environ.get("LULIA_MATERIAL_SOURCE") or "library").strip().lower()
    return v if v in _VALID else "library"


def generation_enabled() -> bool:
    """True only when the AI-generation pipeline is switched on."""
    return material_source() == "generate"
