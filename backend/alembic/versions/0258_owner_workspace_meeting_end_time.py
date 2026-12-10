"""Persist owner workspace meeting end times."""

from alembic import op
import sqlalchemy as sa


revision = "0258"
down_revision = "0257"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("owner_workspace_meetings", sa.Column("end_time", sa.Time(), nullable=True))
    op.execute("UPDATE owner_workspace_meetings SET end_time = meeting_time + INTERVAL '1 hour' WHERE end_time IS NULL")
    op.alter_column("owner_workspace_meetings", "end_time", nullable=False)


def downgrade() -> None:
    op.drop_column("owner_workspace_meetings", "end_time")
