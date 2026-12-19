"""
Pricing Configuration — tiers, credits, and costs.
"""
import os
import re

TIERS = {
    "free": {"price_cents": 0, "credits_per_month": 25, "max_classes": -1, "max_students": 30},
    # "pro" is the single paid plan for the launch product ($4.99/mo): includes
    # planning and export. The credit tiers below stay for "full" mode.
    "pro": {"price_cents": 499, "credits_per_month": 0, "max_classes": -1, "max_students": -1, "stripe_price_env": "STRIPE_PRICE_PRO"},
    "basic": {"price_cents": 1499, "credits_per_month": 75, "max_classes": -1, "max_students": 100, "stripe_price_env": "STRIPE_PRICE_BASIC"},
    "plus": {"price_cents": 2999, "credits_per_month": 200, "max_classes": -1, "max_students": 200, "stripe_price_env": "STRIPE_PRICE_PLUS"},
    "premium": {"price_cents": 4999, "credits_per_month": 400, "max_classes": -1, "max_students": 500, "stripe_price_env": "STRIPE_PRICE_PREMIUM"},
    "max": {"price_cents": 9999, "credits_per_month": 1500, "max_classes": -1, "max_students": -1, "stripe_price_env": "STRIPE_PRICE_MAX"},
}

# Tiers offered in the launch product (the billing UI shows just these in launch
# mode). Full mode exposes all TIERS.
LAUNCH_TIERS = ["free", "pro"]
PLANNING_TIERS = LAUNCH_TIERS  # Backward-compatible old name.

CREDIT_COSTS = {
    "worksheet": 1, "task_cards": 1, "exit_ticket": 1, "warm_up": 1, "teacher_guide": 2, "quiz_test": 2, "flashcards": 1,
    "bingo": 1, "morning_work": 1, "study_guide": 2, "reading_comprehension": 2, "graphic_organizer": 1,
    "vocab_cards": 1, "key_terms": 1, "anchor_chart": 1, "homework_packet": 3, "sub_plans": 2, "parent_newsletter": 1,
    "lab_activity": 2, "lab_report": 1,
    "word_search": 1, "crossword": 2, "board_game": 3, "scavenger_hunt": 3, "escape_room": 5,
    "lesson_plan": 3, "video_short": 5, "video_long": 10, "video_voice_clone": 15,
    "interactive_activity": 3, "live_game": 0, "accommodation_version": 1, "ai_fill_template": 2,
    # Live Games: only the ad-hoc Haiku question generation path charges credits.
    # Assignment-sourced and standards-sourced games are always free. Replays are free.
    "live_game_custom_questions": 2,
}

# Short Clips (Veo 3 Fast): 3 credits per second of generated clip.
# Used by routers/clips.py — charged at generation time against the
# dual-bucket credit wallet (monthly first, then purchased).
CLIP_CREDITS_PER_SECOND = 3

# Short Clip previews (Imagen 3): 4 still thumbnails from the same prompt
# so teachers can pick the visual style before committing to Veo.
CLIP_PREVIEW_IMAGES = 4          # images per preview set
CLIP_FREE_PREVIEWS_PER_MONTH = 6  # ≈ $1/mo Imagen cost per teacher
CLIP_PREVIEW_CREDITS = 1          # after the free allowance, teacher pays 1 credit per set (break-even)

# Credit packs (one-time purchase, never expire, roll over until used).
# Prices mirror subscription tiers so per-credit rate is consistent
# whether a teacher subscribes higher or tops up via packs.
CREDIT_PACKS = [
    {"id": "credits_75",   "credits": 75,   "price_cents": 1499, "name": "75 Credits",   "stripe_price_env": "STRIPE_PRICE_CREDITS_75"},
    {"id": "credits_200",  "credits": 200,  "price_cents": 2999, "name": "200 Credits",  "stripe_price_env": "STRIPE_PRICE_CREDITS_200"},
    {"id": "credits_400",  "credits": 400,  "price_cents": 4999, "name": "400 Credits",  "stripe_price_env": "STRIPE_PRICE_CREDITS_400"},
    {"id": "credits_1500", "credits": 1500, "price_cents": 9999, "name": "1500 Credits", "stripe_price_env": "STRIPE_PRICE_CREDITS_1500"},
]


def get_stripe_price_id(env_key: str) -> str:
    return os.environ.get(env_key, "")


def get_credit_cost(template_id: str) -> int:
    return CREDIT_COSTS.get(template_id, 1)


# Standard list prices in USD per million tokens. Historical models remain
# for reconciling old usage. OpenAI rates checked 2026-12-17 at
# https://developers.openai.com/api/docs/pricing
# Image rates: text, cached text, image, cached image, output image.
IMAGE_PRICES_PER_MTOK = {
    "gpt-image-2.6-sunburst": (5.0, 1.25, 8.0, 2.0, 30.0),
}

# Text rates: input, output. See tools/llm_usage.py for caching and long context.
LLM_PRICES_PER_MTOK = {
    # Paid standard Gemini Developer API, including audio/video and thinking tokens.
    "gemini-3.5-flash-lite": (0.30, 2.50),
    # Standard Gemini Developer API and US East (N. Virginia) on-demand Titan V2.
    # https://ai.google.dev/gemini-api/docs/pricing and https://docs.aws.amazon.com/solutions/latest/generative-ai-application-builder-on-aws/cost.html
    "gemini-2.5-pro": (1.25, 10.00),
    "amazon.titan-embed-text-v2:0": (0.02, 0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "gpt-6.3-astra": (8.00, 40.00),
    "gpt-6.2-astra": (8.00, 40.00),
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.1-sol": (2.00, 10.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-5.5": (5.00, 30.00),
    "gpt-4o-mini": (0.15, 0.60),
}

# Cached-input price per MTok where the provider lists one (OpenAI).
LLM_CACHED_INPUT_PER_MTOK = {
    "gemini-3.5-flash-lite": 0.03,
    "gemini-2.5-pro": 0.125,
    "gpt-6.3-astra": 0.40,
    "gpt-6.2-astra": 0.40,
    "gpt-6.2-sol": 0.10,
    "gpt-6.1-sol": 0.10,
    "gpt-6.1-terra": 0.05,
    "gpt-6-luna": 0.01,
    "gpt-5.5": 0.50,
    "gpt-4o-mini": 0.075,
}


def _lookup(table: dict, model: str | None):
    if not model:
        return None
    if model in table:
        return table[model]
    # A dated snapshot inherits its base model's rate. A similarly named Pro,
    # experimental or differently sized model can have an entirely different rate.
    base = re.sub(r"-(?:\d{8}|\d{4}-\d{2}-\d{2}|\d{3})$", "", model)
    return table.get(base)


def llm_price_per_mtok(model: str | None):
    """(input, output) USD per MTok for ``model``, or None when unknown."""
    return _lookup(LLM_PRICES_PER_MTOK, model)


def llm_cached_input_per_mtok(model: str | None):
    """Cached-input USD per MTok for ``model`` when the provider lists one, else None."""
    return _lookup(LLM_CACHED_INPUT_PER_MTOK, model)


def image_price_per_mtok(model: str | None):
    return _lookup(IMAGE_PRICES_PER_MTOK, model)
