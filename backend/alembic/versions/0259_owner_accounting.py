"""Owner accounting profiles, obligations and receipt history."""

from alembic import op
import sqlalchemy as sa


revision = "0259"
down_revision = "0258"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "accounting_profiles",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("inn", sa.String(12), nullable=False),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("settings", sa.JSON, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("last_check", sa.Date),
        sa.UniqueConstraint("owner_id", "inn", "year", name="uq_accounting_profile_year"),
    )
    op.create_table(
        "accounting_tasks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, sa.ForeignKey("accounting_profiles.id"), nullable=False),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("due", sa.Date, nullable=False, index=True),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("amount", sa.Numeric(16, 2)),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.UniqueConstraint("profile_id", "code", name="uq_accounting_task_code"),
    )
    op.create_table(
        "accounting_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("task_id", sa.Integer, sa.ForeignKey("accounting_tasks.id"), nullable=False, index=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("file_type", sa.String(4)),
        sa.Column("content", sa.LargeBinary),
    )


def downgrade():
    op.drop_table("accounting_events")
    op.drop_table("accounting_tasks")
    op.drop_table("accounting_profiles")
