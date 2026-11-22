"""A grade is a draft until the teacher approves it.

Revision ID: 0017_approve_grades
Revises: 0016_class_on_every_paper
Create Date: 2026-11-22

Phase 55. `submissions.approved_at` (added in 0015) now decides what counts. Papers
already marked `graded` count as approved. Mastery rows written for a paper nobody
approved are removed: approving the paper writes them again from its grades.
`assignments.key_corrections` holds a teacher's fix to a wrong key answer, because a
printed code points at one row and that row's key is otherwise never changed.

Additive, except that it removes those recomputable mastery rows. scripts/init.sql
carries the same column for fresh databases.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0017_approve_grades"
down_revision: Union[str, Sequence[str], None] = "0016_class_on_every_paper"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = (
    "ALTER TABLE assignments ADD COLUMN IF NOT EXISTS key_corrections JSONB NOT NULL DEFAULT '{}'",
    """UPDATE submissions s SET approved_at = s.created_at, approved_by = a.teacher_id
       FROM assignments a
       WHERE a.assignment_id = s.assignment_id AND s.status = 'graded' AND s.approved_at IS NULL""",
    """DELETE FROM student_mastery
       WHERE submission_id IN (SELECT submission_id FROM submissions WHERE approved_at IS NULL)""",
)


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("ALTER TABLE assignments DROP COLUMN IF EXISTS key_corrections")
