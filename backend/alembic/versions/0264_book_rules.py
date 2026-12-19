"""Opt-in posting rules on the owner's annual statement."""

from alembic import op
import sqlalchemy as sa

revision = "0264"
down_revision = "0263"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("book_feeds", sa.Column("rules", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("book_feeds", "rules")
