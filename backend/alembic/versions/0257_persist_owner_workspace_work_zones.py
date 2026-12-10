"""Persist owner workspace calendar zones in the database."""

from alembic import op
import sqlalchemy as sa


revision = "0257"
down_revision = "0256"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "owner_workspace_work_zones",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("color", sa.String(length=32), server_default="#4F46E5", nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_owner_workspace_work_zones_created_by", "owner_workspace_work_zones", ["created_by"])
    op.create_index("ix_owner_workspace_work_zones_created_at", "owner_workspace_work_zones", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_owner_workspace_work_zones_created_at", table_name="owner_workspace_work_zones")
    op.drop_index("ix_owner_workspace_work_zones_created_by", table_name="owner_workspace_work_zones")
    op.drop_table("owner_workspace_work_zones")
