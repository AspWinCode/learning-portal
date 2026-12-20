"""Owner approval and durable ENP dispatch guard."""

from alembic import op
import sqlalchemy as sa

revision = "0265"
down_revision = "0264"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("accounting_tasks", sa.Column("enp", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("accounting_tasks", "enp")
