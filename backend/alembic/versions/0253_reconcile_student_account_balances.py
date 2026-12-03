"""Reconcile cached student-account balances with their transaction ledgers."""

from alembic import op


revision = "0253"
down_revision = "0252"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # StudentAccount.balance is a cache; all money movements are represented
    # by StudentAccountTransaction.amount. Rebuild the cache for every account
    # so historical deductions are included as well.
    op.execute(
        """
        UPDATE student_accounts AS account
        SET balance = COALESCE(ledger.total_amount, 0)
        FROM (
            SELECT account_id, SUM(amount) AS total_amount
            FROM student_account_transactions
            GROUP BY account_id
        ) AS ledger
        WHERE ledger.account_id = account.id
        """
    )
    op.execute(
        """
        UPDATE student_accounts
        SET balance = 0
        WHERE id NOT IN (
            SELECT DISTINCT account_id FROM student_account_transactions
        )
        """
    )


def downgrade() -> None:
    # Cached balances cannot be safely restored to their inconsistent values.
    pass
