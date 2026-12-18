from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.bank_reconcile import plan_generic_income_hides

GENERIC = 'ООО "Банк Точка"'
T0 = datetime(2026, 11, 10, 10, 0, tzinfo=timezone.utc)


def row(id, name, minutes=0, status="new"):
    return SimpleNamespace(id=id, payer_name=name, status=status, created_at=T0 + timedelta(minutes=minutes))


def test_generic_a_minute_after_real_is_duplicate():
    assert plan_generic_income_hides([row(1, "Марат Ф."), row(2, GENERIC, 1)]) == [(2, 1)]


def test_each_generic_pairs_with_nearest_real():
    rows = [row(1, "А", 0), row(2, "Б", 60), row(3, GENERIC, 61), row(4, GENERIC, 1)]
    assert sorted(plan_generic_income_hides(rows)) == [(3, 2), (4, 1)]


def test_generic_hours_later_is_separate_payment():
    assert plan_generic_income_hides([row(1, "А", 0), row(2, GENERIC, 300)]) == []


def test_extra_generic_without_free_real_stays():
    rows = [row(1, "А", 0), row(2, GENERIC, 1), row(3, GENERIC, 2)]
    assert plan_generic_income_hides(rows) == [(2, 1)]


def test_generic_without_real_stays():
    assert plan_generic_income_hides([row(1, GENERIC)]) == []


def test_applied_generic_is_never_hidden_and_takes_its_real():
    rows = [row(1, "А", 0), row(2, GENERIC, 1, "applied"), row(3, GENERIC, 2)]
    assert plan_generic_income_hides(rows) == []

def test_phone_payment_is_never_hidden_as_bank_placeholder():
    payment = row(1, GENERIC)
    payment.payer_phone = "+79991234567"
    assert plan_generic_income_hides([payment, row(2, "Иван К.")]) == []
    payment.payer_name = None
    assert plan_generic_income_hides([payment, row(3, GENERIC)]) == [(3, 1)]


def test_journal_filters_before_limit_and_preserves_distinct_payments():
    from app.services.finance_ledger import journal_rows, FinanceTransactionDirection, FinanceTransactionStatus

    def tx(name=None, phone=None):
        return SimpleNamespace(bank_source="tochka", direction=FinanceTransactionDirection.INCOME,
                               status=FinanceTransactionStatus.NEW, counterparty_name=name, counterparty_phone=phone,
                               amount=4900)

    keep = [tx("Иван К."), tx("Иван К."), tx(None, "+79001234567"), tx(GENERIC, "89001234567"),
            tx(), tx(), tx()]
    keep[-3].direction = FinanceTransactionDirection.EXPENSE
    keep[-2].bank_source = "manual"
    keep[-1].status = FinanceTransactionStatus.APPLIED
    rows = [tx(GENERIC), tx(), tx("Перевод по СБП"), tx(None, "123"), *keep, tx("Анна Б.")]
    assert journal_rows(((item, False) for item in rows), len(keep)) == keep
    assert journal_rows([(rows[0], True)], 1) == [rows[0]]
