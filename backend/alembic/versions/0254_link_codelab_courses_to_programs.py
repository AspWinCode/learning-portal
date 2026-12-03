"""Link published Codelab catalog courses to LMS programs."""

from alembic import op
import sqlalchemy as sa


revision = "0254"
down_revision = "0253"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "course_catalog_items",
        sa.Column("program_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_course_catalog_items_program_id",
        "course_catalog_items",
        ["program_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_course_catalog_items_program_id_programs",
        "course_catalog_items",
        "programs",
        ["program_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_course_catalog_items_program_id_programs",
        "course_catalog_items",
        type_="foreignkey",
    )
    op.drop_index("ix_course_catalog_items_program_id", table_name="course_catalog_items")
    op.drop_column("course_catalog_items", "program_id")
