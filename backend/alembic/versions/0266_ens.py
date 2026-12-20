"""Owner-confirmed ENS observations."""

from alembic import op
import sqlalchemy as sa

revision = "0266"
down_revision = "0265"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("accounting_profiles", sa.Column("ens", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("accounting_profiles", "ens")
