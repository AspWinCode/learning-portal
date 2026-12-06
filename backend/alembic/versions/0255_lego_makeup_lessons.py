"""Add selected-student LEGO makeup lessons."""

from alembic import op
import sqlalchemy as sa


revision = "0255"
down_revision = "0254"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "lego_lessons",
        sa.Column("lesson_type", sa.String(16), nullable=False, server_default="regular"),
    )
    op.create_index("ix_lego_lessons_lesson_type", "lego_lessons", ["lesson_type"])


def downgrade() -> None:
    op.drop_index("ix_lego_lessons_lesson_type", table_name="lego_lessons")
    op.drop_column("lego_lessons", "lesson_type")
