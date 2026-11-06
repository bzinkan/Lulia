"""Deterministic reteach material recommendations."""
from __future__ import annotations


def build_reteach_artifacts(topic: str | None, groups: list[dict], subject: str | None = None) -> list[dict]:
    topic_label = topic or "the target skill"
    subject_label = (subject or "").lower()
    practice_type = "comparison_chart"
    if "math" in subject_label:
        practice_type = "worked_example_sort"
    elif "science" in subject_label:
        practice_type = "claim_evidence_reasoning_frame"
    elif "social" in subject_label or "history" in subject_label:
        practice_type = "source_analysis_frame"
    elif "ela" in subject_label or "english" in subject_label:
        practice_type = "evidence_reasoning_revision"

    return [
        {
            "type": "mini_lesson",
            "title": f"15-minute reteach: {topic_label}",
            "duration_minutes": 15,
            "moves": [
                "Show one correct and one common incorrect example.",
                "Ask students to name the difference in their own words.",
                "Model one fix using the class evidence.",
            ],
        },
        {
            "type": practice_type,
            "title": f"Targeted practice: {topic_label}",
            "groups": [g.get("label") for g in groups[:3]],
            "question_count": 5,
        },
        {
            "type": "exit_ticket",
            "title": f"Quick check: {topic_label}",
            "question_count": 3,
        },
    ]
