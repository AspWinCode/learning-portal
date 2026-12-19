"""Private Tochka accounting feeds, independent of customer payments."""

from alembic import op
import sqlalchemy as sa

revision = "0262"
down_revision = "0261"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "book_feeds",
        sa.Column("profile_id", sa.Integer, sa.ForeignKey("accounting_profiles.id"), primary_key=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("identity", sa.String(64), nullable=False, unique=True),
        sa.Column("mask", sa.String(4), nullable=False),
        sa.Column("checked", sa.DateTime(timezone=True)),
        sa.Column("attempted", sa.DateTime(timezone=True)),
        sa.Column("error", sa.String(32)),
        sa.Column("through", sa.Date),
        sa.Column("revision", sa.Integer, nullable=False),
    )
    op.create_table(
        "book_movements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("profile_id", sa.Integer, sa.ForeignKey("book_feeds.profile_id"), nullable=False),
        sa.Column("transaction_key", sa.String(64), nullable=False),
        sa.Column("payment_key", sa.String(64)),
        sa.Column("data", sa.JSON, nullable=False),
        sa.UniqueConstraint("profile_id", "transaction_key", name="uq_book_bank_transaction"),
        sa.UniqueConstraint("profile_id", "payment_key", name="uq_book_bank_payment"),
    )


def downgrade():
    op.drop_table("book_movements")
    op.drop_table("book_feeds")
