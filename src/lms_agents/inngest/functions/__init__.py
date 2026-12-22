from src.lms_agents.inngest.functions.smoke_test import smoke_test
from src.lms_agents.inngest.functions.plan_approval import plan_approval
from src.lms_agents.inngest.functions.assignment_generation import assignment_generation
from src.lms_agents.inngest.functions.guide_generation import guide_generation
from src.lms_agents.inngest.functions.plan_ahead_week import plan_ahead_week
from src.lms_agents.inngest.functions.slides_generation import slides_generation
from src.lms_agents.inngest.functions.key_terms_generation import key_terms_generation
from src.lms_agents.inngest.functions.clip_generation import clip_generation
from src.lms_agents.inngest.functions.video_generation import video_generation
from src.lms_agents.inngest.functions.video_upload import video_upload_processing
from src.lms_agents.inngest.functions.cron_stale_games import cleanup_stale_games
from src.lms_agents.inngest.functions.cron_analytics_rollup import analytics_rollup

from src.lms_agents.inngest.functions.cron_google_integration_sync import google_integration_sync_cron
from src.lms_agents.inngest.functions.cron_classroom_watch import classroom_watch_cron
from src.lms_agents.inngest.functions.cron_scan_cleanup import scan_cleanup
from src.lms_agents.inngest.functions.cron_writing_cleanup import writing_cleanup

all_functions = [
    smoke_test,
    plan_approval,
    assignment_generation,
    guide_generation,
    plan_ahead_week,
    slides_generation,
    key_terms_generation,
    clip_generation,
    video_generation,
    video_upload_processing,
    cleanup_stale_games,
    analytics_rollup,
    google_integration_sync_cron,
    classroom_watch_cron,
    scan_cleanup,
    writing_cleanup,
]
