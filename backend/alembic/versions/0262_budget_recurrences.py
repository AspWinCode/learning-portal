"""Add calendar projections for monthly budget expenses."""

from alembic import op
import sqlalchemy as sa

revision = "0262"
down_revision = "0261"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "budget_recurrences",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("target_id", sa.Integer, sa.ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("article_id", sa.Integer, sa.ForeignKey("finance_articles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("starts_on", sa.Date, nullable=False),
        sa.Column("ends_before", sa.Date),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
    )
    op.create_index("ix_budget_recurrences_target_start", "budget_recurrences", ["target_id", "starts_on"])
    op.add_column("budget_commitments", sa.Column("recurrence_id", sa.Integer))
    op.add_column("budget_commitments", sa.Column("skipped", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_foreign_key(
        "fk_budget_commitments_recurrence", "budget_commitments", "budget_recurrences",
        ["recurrence_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_unique_constraint("uq_budget_commitments_occurrence", "budget_commitments", ["recurrence_id", "due_date"])


def downgrade():
    op.execute("DELETE FROM budget_commitments WHERE recurrence_id IS NOT NULL AND skipped")
    op.drop_constraint("uq_budget_commitments_occurrence", "budget_commitments", type_="unique")
    op.drop_constraint("fk_budget_commitments_recurrence", "budget_commitments", type_="foreignkey")
    op.drop_column("budget_commitments", "skipped")
    op.drop_column("budget_commitments", "recurrence_id")
    op.drop_table("budget_recurrences")
