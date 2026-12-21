"""Read-only channel observations, independent of the publishing queue."""
from alembic import op
import sqlalchemy as sa

revision = "0267"
down_revision = "0266"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "smm_observations",
        sa.Column("project_id", sa.Integer, sa.ForeignKey("smm_projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("channel", sa.String(32), primary_key=True),
        sa.Column("source", sa.String(128), primary_key=True),
        sa.Column("external_id", sa.String(256), primary_key=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metrics_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metrics_json", sa.JSON, nullable=False),
        sa.Column("history", sa.JSON, nullable=False),
    )


def downgrade():
    op.drop_table("smm_observations")
