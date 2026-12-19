"""Accounting source register and versioned workbooks."""

from alembic import op
import sqlalchemy as sa

revision = "0260"
down_revision = "0259"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "book_vouchers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, sa.ForeignKey("accounting_profiles.id"), nullable=False, index=True),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_key", sa.String(72), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("number", sa.String(120), nullable=False),
        sa.Column("memo", sa.Text, nullable=False),
        sa.Column("party", sa.String(200), nullable=False),
        sa.Column("project", sa.String(180), nullable=False),
        sa.Column("lines", sa.JSON, nullable=False),
        sa.Column("source", sa.JSON),
        sa.Column("reverses_id", sa.Integer, sa.ForeignKey("book_vouchers.id")),
        sa.Column("attached_type", sa.String(4)),
        sa.Column("attachment", sa.LargeBinary),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "request_key", name="uq_book_request"),
        sa.UniqueConstraint("reverses_id", name="uq_book_reversal"),
    )
    op.create_table(
        "book_packages",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("accounting_tasks.id"), nullable=False, index=True),
        sa.Column("author_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("workbook", sa.LargeBinary, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("task_id", "digest", name="uq_book_package"),
    )


def downgrade():
    op.drop_table("book_packages")
    op.drop_table("book_vouchers")
