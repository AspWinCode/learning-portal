"""Store upcoming budget expenses separately from the ledger."""

from alembic import op
import sqlalchemy as sa

revision = "0261"
down_revision = "0260"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "budget_commitments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("target_id", sa.Integer, sa.ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("article_id", sa.Integer, sa.ForeignKey("finance_articles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("due_date", sa.Date, nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("transaction_id", sa.Integer, sa.ForeignKey("finance_transactions.id", ondelete="SET NULL")),
        sa.UniqueConstraint("transaction_id", name="uq_budget_commitments_transaction"),
    )
    op.create_index("ix_budget_commitments_target_due", "budget_commitments", ["target_id", "due_date"])


def downgrade():
    op.drop_table("budget_commitments")
