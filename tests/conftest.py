"""Pytest config — make `from src.lms_agents...` resolvable when invoking
pytest from the project root inside the API container.
"""
import os
import sys

import pytest

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# GitHub runs against an empty database with no model keys (LULIA_CLEAN_DB=1). These
# read the 1.2M loaded standards, the worksheet shelf, seeded flags or a live model,
# so they run on the local stack instead. Everything else runs in both places.
NEEDS_LOCAL_DATA = (
    "tests/test_critical_paths.py::test_standards_query",
    "tests/test_critical_paths.py::test_feature_flags",
    "tests/test_standards_match.py::test_same_query_returns_identical_ordered_matches",
    "tests/test_standards_match.py::test_same_query_is_stable_with_a_state_too",
    "tests/test_standards_match.py::test_codes_are_distinct_and_limit_counts_codes",
    "tests/test_standards_match.py::test_dot_and_dash_spellings_collapse",
    "tests/test_standards_match.py::test_ngss_code_wins_for_weather_hazards_without_a_state",
    "tests/test_standards_match.py::test_national_framework_wins_ties_when_no_state",
    "tests/test_standards_match.py::test_state_rows_come_first_when_state_code_given",
    "tests/test_standards_match.py::test_state_keeps_its_own_spelling",
    "tests/test_standards_match.py::test_national_fills_when_the_state_has_nothing",
    "tests/test_standards_match.py::test_unfiltered_query_still_answers",
    "tests/test_tenant_isolation.py::TestActivities",
    "tests/test_worksheet_library.py::test_enabled_probe",
    "tests/test_worksheet_library.py::test_browse_search_and_facets",
    "tests/test_worksheet_library.py::test_get_preview_and_download_urls",
    "tests/test_worksheet_library.py::test_use_creates_student_safe_assignment",
    "tests/test_worksheet_library.py::test_tenant_isolation_on_use",
    "tests/test_worksheet_library_phase2.py::test_prepare_plan_materials_attaches_library_worksheets",
    "tests/test_worksheet_library_phase2.py::test_approve_plan_sync_path_uses_library",
    "tests/test_worksheet_library_phase2.py::test_week_endpoint_lists_matches_for_current_plan",
    "tests/test_worksheet_library_phase2.py::test_list_filter_matches_every_code_spelling",
)


def pytest_collection_modifyitems(config, items):
    if os.environ.get("LULIA_CLEAN_DB") != "1":
        return
    skip = pytest.mark.skip(reason="needs the full local database or a live model")
    for item in items:
        if item.nodeid.startswith(NEEDS_LOCAL_DATA):
            item.add_marker(skip)
