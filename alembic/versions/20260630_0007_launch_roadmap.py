"""Launch roadmap: classroom DNA, artifact quality gate, evidence-loop tables.

Revision ID: 0007_launch_roadmap
Revises: 0006_planning_product
Create Date: 2026-06-30

Additive and idempotent (IF NOT EXISTS everywhere). Replaces the legacy
scripts/migrate_launch_roadmap.py so this schema lives in exactly one forward
migration (Alembic is the forward path; see main.py and the 0000 baseline).
scripts/init.sql carries the same objects for fresh databases, where this
revision then no-ops.

  - teacher_dna_summaries: per-class "what Lulia learned" summary
  - content_quality_scores: launch quality gate results per assignment
  - misconception_events + reteach_recommendations: Evidence Loop v1
  - assignments.approval_status / approved_at: teacher approval of artifacts
  - assignments.source_assignment_id backfilled from the legacy
    original_assignment_id column when that column exists
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0007_launch_roadmap"
down_revision: Union[str, Sequence[str], None] = "0006_planning_product"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS teacher_dna_summaries (
            summary_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            sources_analyzed INTEGER NOT NULL DEFAULT 0,
            style_json JSONB NOT NULL DEFAULT '{}',
            pacing_json JSONB NOT NULL DEFAULT '{}',
            standards_json JSONB NOT NULL DEFAULT '{}',
            summary_json JSONB NOT NULL DEFAULT '{}',
            teacher_edits_json JSONB NOT NULL DEFAULT '{}',
            status VARCHAR NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (class_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_teacher_dna_teacher ON teacher_dna_summaries(teacher_id)"
    )

    op.execute(
        "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS approval_status VARCHAR NOT NULL DEFAULT 'unreviewed'"
    )
    op.execute("ALTER TABLE assignments ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP")
    # visibility / shared_at / use_count / source_assignment_id were added by
    # 0004_assignment_visibility; only the provenance backfill is new here.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'assignments' AND column_name = 'original_assignment_id'
            ) THEN
                UPDATE assignments
                SET source_assignment_id = original_assignment_id
                WHERE source_assignment_id IS NULL AND original_assignment_id IS NOT NULL;
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS content_quality_scores (
            score_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            plan_id UUID REFERENCES lesson_plans(plan_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            class_id UUID REFERENCES classes(class_id) ON DELETE SET NULL,
            overall_score INTEGER NOT NULL DEFAULT 0,
            standards_score INTEGER NOT NULL DEFAULT 0,
            grade_fit_score INTEGER NOT NULL DEFAULT 0,
            style_match_score INTEGER NOT NULL DEFAULT 0,
            completeness_score INTEGER NOT NULL DEFAULT 0,
            answer_key_score INTEGER NOT NULL DEFAULT 0,
            freshness_score INTEGER NOT NULL DEFAULT 0,
            render_score INTEGER NOT NULL DEFAULT 0,
            status VARCHAR NOT NULL DEFAULT 'needs_review',
            issues_json JSONB NOT NULL DEFAULT '[]',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_quality_assignment ON content_quality_scores(assignment_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_quality_plan ON content_quality_scores(plan_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_quality_teacher ON content_quality_scores(teacher_id)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS misconception_events (
            misconception_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            submission_id UUID REFERENCES submissions(submission_id) ON DELETE SET NULL,
            grade_id UUID REFERENCES grades(grade_id) ON DELETE SET NULL,
            student_id UUID,
            question_number INTEGER,
            standard_code VARCHAR,
            subject VARCHAR,
            topic VARCHAR,
            misconception_label VARCHAR NOT NULL,
            misconception_description TEXT,
            evidence_text TEXT,
            confidence REAL NOT NULL DEFAULT 0.5,
            recommended_action TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_misconception_class ON misconception_events(class_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_misconception_assignment ON misconception_events(assignment_id)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS reteach_recommendations (
            recommendation_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
            teacher_id UUID NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
            assignment_id UUID REFERENCES assignments(assignment_id) ON DELETE CASCADE,
            topic VARCHAR,
            summary TEXT NOT NULL,
            student_groups_json JSONB NOT NULL DEFAULT '[]',
            recommended_artifacts_json JSONB NOT NULL DEFAULT '[]',
            evidence_json JSONB NOT NULL DEFAULT '[]',
            teacher_status VARCHAR NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_reteach_class_created ON reteach_recommendations(class_id, created_at DESC)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_reteach_assignment ON reteach_recommendations(assignment_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS reteach_recommendations")
    op.execute("DROP TABLE IF EXISTS misconception_events")
    op.execute("DROP TABLE IF EXISTS content_quality_scores")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS approved_at")
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS approval_status")
    op.execute("DROP TABLE IF EXISTS teacher_dna_summaries")
