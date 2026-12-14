"""Mandatory isolation checks. Fail CI on a skip, including a skipped fixture."""
import os
import sys

import pytest

SUITES = [
    "tests/test_security_coverage.py",
    "tests/test_browser_sessions.py",
    "tests/test_isolation_smoke.py",
    "tests/test_database_isolation.py",
    "tests/test_private_file_role.py",
    "tests/test_private_files.py",
    "tests/test_private_material_repair.py",
    "tests/test_tenant_isolation.py",
    "tests/test_teacher_calendar.py::TestItems::test_requires_auth",
    "tests/test_teacher_calendar.py::TestIsolation",
    "tests/test_chat_first_phase1.py::test_refine_round_trips_through_the_api",
    "tests/test_chat_first_phase2.py::test_topic_turn_round_trips_through_the_api",
    "tests/test_worksheet_library_unit.py::test_split_student_removes_key_and_keeps_questions",
    "tests/test_worksheet_library_unit.py::test_split_student_refuses_files_without_marker",
    "tests/test_worksheet_library.py::test_use_creates_student_safe_assignment",
    "tests/test_worksheet_library_phase2.py",
    "tests/test_stripe_webhook_idempotency.py",
    "tests/test_billing_log_privacy.py",
    "tests/test_critical_paths.py::test_feature_flags",
    "tests/test_critical_paths.py::test_generation_history_stores",
    "tests/test_critical_paths.py::test_rag_search_returns_results",
    "tests/test_billing_isolation.py",
    "tests/test_job_isolation.py",
    "tests/test_drive_grounding.py",
    "tests/test_google_integrations_routes.py",
    "tests/test_google_handoff_isolation.py",
    "tests/test_scan_batches.py::test_a_paired_device_can_upload_and_nothing_else",
    "tests/test_onboarding_classes.py::test_one_teacher_never_adds_a_class_to_another",
    "tests/test_onboarding_classes.py::test_foreign_section_rolls_back_other_periods_and_courses",
    "tests/test_classroom_work.py::test_another_teacher_sees_nothing",
    "tests/test_google_course_links.py::test_links_refuse_other_teachers_classes_and_courses_the_teacher_does_not_teach",
    "tests/test_gradebook.py::test_another_teacher_cannot_read_or_change_the_gradebook",
    "tests/test_scan_batches.py::test_another_teacher_cannot_touch_the_class_the_sheet_the_batch_or_the_device",
    "tests/test_worksheet_library.py::test_tenant_isolation_on_use",
]


class NoSkippedChecks:
    def __init__(self):
        self.skipped = set()

    def pytest_runtest_logreport(self, report):
        if report.skipped:
            self.skipped.add(report.nodeid)

    def pytest_collectreport(self, report):
        if report.skipped:
            self.skipped.add(report.nodeid)


def main():
    if os.getenv("DEV_AUTH_BYPASS") != "0" or os.getenv("LULIA_CLEAN_DB") != "1":
        sys.exit("Use a disposable stack with DEV_AUTH_BYPASS=0")
    checks = NoSkippedChecks()
    result = pytest.main(["-q", "--tb=short", "--disable-warnings", "-p", "no:cacheprovider",
                          *SUITES], plugins=[checks])
    if checks.skipped:
        sys.exit(f"Required isolation checks skipped: {sorted(checks.skipped)}")
    return result


if __name__ == "__main__":
    sys.exit(main())
