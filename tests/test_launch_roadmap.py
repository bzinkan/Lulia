import hashlib
import json
from datetime import datetime
from pathlib import Path

import pytest

from src.lms_agents.crews.planning_crew import _quality_progress_summary
from src.lms_agents.routers.assignments import REVISION_ACTIONS, build_revision_work_order
from src.lms_agents.routers.next_week import _merge_progress_metadata
from src.lms_agents.tools.content_quality_gate import score_assignment_payload
from src.lms_agents.tools.misconception_analyzer import serialize_recommendation
from src.lms_agents.tools.reteach_generator import build_reteach_artifacts


def _assignment(**overrides):
    base = {
        "assignment_id": "11111111-1111-1111-1111-111111111111",
        "class_id": "22222222-2222-2222-2222-222222222222",
        "status": "complete",
        "output_template_id": "worksheet",
        "standards_ids": ["CCSS.Math.Content.3.NF.A.1"],
        "questions": [
            {"question_number": 1, "question_text": "Partition the rectangle into thirds."},
            {"question_number": 2, "question_text": "Shade one third of the rectangle."},
            {"question_number": 3, "question_text": "Explain why the parts are equal."},
            {"question_number": 4, "question_text": "Write a fraction for the shaded part."},
        ],
        "answer_key": {"answers": ["3 equal parts", "1 part shaded", "equal size", "1/3"]},
        "file_paths": {"html": "assignments/111/index.html"},
    }
    base.update(overrides)
    return base


def _dna():
    return {
        "style_json": {
            "preferred_formats": ["worksheet"],
            "source_patterns": {"artifact_type_distribution": {"worksheet": 4}},
        }
    }


def test_quality_gate_passes_complete_aligned_assignment():
    score = score_assignment_payload(_assignment(), dna=_dna(), history=[])

    assert score["status"] == "passed"
    assert score["overall_score"] >= 80
    assert not [i for i in score["issues"] if i["severity"] == "blocker"]


def test_quality_gate_blocks_missing_answer_key():
    score = score_assignment_payload(_assignment(answer_key={}), dna=_dna(), history=[])

    assert score["status"] == "failed"
    assert any(i["code"] == "answer_key_missing" for i in score["issues"])


def test_quality_gate_flags_duplicate_history():
    questions = _assignment()["questions"]
    texts = [q["question_text"] for q in questions]
    digest = hashlib.sha256(json.dumps(texts, sort_keys=True).encode()).hexdigest()[:32]

    score = score_assignment_payload(_assignment(), dna=_dna(), history=[{"content_fingerprint": digest}])

    assert score["status"] == "failed"
    assert any(i["code"] == "duplicate_content" for i in score["issues"])


def test_reteach_artifacts_follow_subject_patterns():
    science = build_reteach_artifacts("weathering and erosion", [], "science")
    math = build_reteach_artifacts("fractions", [], "math")

    assert science[1]["type"] == "claim_evidence_reasoning_frame"
    assert math[1]["type"] == "worked_example_sort"


def test_evidence_loop_serializer_matches_frontend_contract():
    row = {
        "recommendation_id": "33333333-3333-3333-3333-333333333333",
        "teacher_status": "draft",
        "summary": "Main reteach need: fractions.",
        "student_groups_json": [{"label": "fraction_part_whole_confusion", "count": 3}],
        "recommended_artifacts_json": [
            {"type": "mini_lesson", "title": "15-minute reteach", "moves": ["Model the whole first."]},
            {"type": "exit_ticket", "title": "Quick check"},
        ],
        "evidence_json": [{"label": "fraction_part_whole_confusion", "evidence": ["1/4"]}],
    }

    serialized = serialize_recommendation(row)

    assert serialized["status"] == "draft"
    assert serialized["recommendation_json"]["class_need"]["students_needing_support"] == 3
    assert serialized["recommendation_json"]["reteach_plan"]["mini_lesson"] == "Model the whole first."
    assert serialized["recommendation_json"]["generated_practice"][1]["type"] == "exit_ticket"


def _source_assignment(**overrides):
    base = {
        "assignment_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        "teacher_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        "class_id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
        "plan_id": "dddddddd-dddd-dddd-dddd-dddddddddddd",
        "title": "Fractions practice",
        "output_template_id": "worksheet",
        "output_format": "html",
        "design_theme": "modern_clean",
        "standards_ids": ["CCSS.Math.Content.3.NF.A.1"],
        "questions": _assignment()["questions"],
        "answer_key": _assignment()["answer_key"],
        "class_subject": "Math",
        "class_grade": "3",
    }
    base.update(overrides)
    return base


def test_revision_work_order_preserves_plan_source_and_tenant():
    work_order = build_revision_work_order(_source_assignment(), "make_easier", "More scaffolded.")

    assert work_order["teacher_id"] == "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    assert work_order["class_id"] == "cccccccc-cccc-cccc-cccc-cccccccccccc"
    assert work_order["plan_id"] == "dddddddd-dddd-dddd-dddd-dddddddddddd"
    assert work_order["source_assignment_id"] == "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    assert work_order["revision_action"] == "make_easier"
    assert work_order["difficulty_distribution"]["easy"] > work_order["difficulty_distribution"]["hard"]


def test_revision_work_order_rejects_unknown_action():
    with pytest.raises(ValueError):
        build_revision_work_order(_source_assignment(), "make_weird")


def test_revision_actions_cover_launch_buttons():
    assert {
        "regenerate", "make_easier", "make_shorter", "add_visuals",
        "add_word_bank", "add_ell_support",
    }.issubset(REVISION_ACTIONS)


def test_quality_progress_summary_is_json_safe():
    summary = _quality_progress_summary({
        "score_id": "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
        "overall_score": 91,
        "status": "passed",
        "issues_json": [],
        "updated_at": datetime(2026, 7, 1, 12, 0, 0),
    })

    dumped = json.dumps(summary)
    assert "2026-07-01T12:00:00" in dumped
    assert summary["overall_score"] == 91


def test_next_week_progress_merge_preserves_revision_metadata():
    plan_data = {
        "generation_progress": {
            "materials": [{
                "assignment_id": "new-a",
                "source_assignment_id": "old-a",
                "revision_action": "make_shorter",
                "source": "revision",
            }],
            "assignments": [{
                "assignment_id": "new-a",
                "status": "complete",
                "title": "Revised worksheet",
            }],
        }
    }

    merged = _merge_progress_metadata(plan_data)

    assert merged[0]["source_assignment_id"] == "old-a"
    assert merged[0]["revision_action"] == "make_shorter"
    assert merged[0]["source"] == "revision"


def test_launch_pack_fixtures_cover_beta_segments():
    fixture_path = Path(__file__).parent / "fixtures" / "launch_packs" / "beta_packs.json"
    data = json.loads(fixture_path.read_text())

    assert {pack["segment"] for pack in data["packs"]} == {
        "k2_math", "g35_ela", "g68_science", "social_studies",
    }
    assert all(pack["quality"]["status"] == "passed" for pack in data["packs"])
