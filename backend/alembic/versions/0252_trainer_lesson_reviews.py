"""Store trainer lesson topics, summaries and lesson grades.

Revision ID: 0252
Revises: 0251
"""
import sqlalchemy as sa
from alembic import op


revision = "0252"
down_revision = "0251"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trainer_lesson_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("groups.id"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("trainer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("lesson_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("topic", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("grade", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "group_id", "lesson_date", "student_id", "start_time", "end_time",
            name="uq_trainer_lesson_review_slot_student",
        ),
    )
    op.create_index("ix_trainer_lesson_reviews_lesson_date", "trainer_lesson_reviews", ["lesson_date"])
    op.create_index("ix_trainer_lesson_reviews_student_id", "trainer_lesson_reviews", ["student_id"])
    op.create_index("ix_trainer_lesson_reviews_group_id", "trainer_lesson_reviews", ["group_id"])
    op.create_index("ix_trainer_lesson_reviews_trainer_id", "trainer_lesson_reviews", ["trainer_id"])


def downgrade() -> None:
    op.drop_table("trainer_lesson_reviews")
