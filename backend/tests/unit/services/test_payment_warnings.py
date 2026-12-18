from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services.payment_warnings import nearest_matches


def payment(i, seconds=0, **changes):
    attrs = dict(id=i, amount=1500, counterparty_name="Анна И.", counterparty_phone=None,
                 tochka_account_id="a", payment_date="2026-12-01", applied=False,
                 created_at=datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds))
    return SimpleNamespace(**{**attrs, **changes})


def test_three_real_payments_are_preserved_including_applied():
    rows = [payment(1, applied=True), payment(2, 60), payment(3, 180)]
    before = [vars(r).copy() for r in rows]
    hints = nearest_matches(rows)
    assert set(hints) == {1, 2, 3}
    assert hints[2] == dict(id=1, by_phone=False, seconds=60, applied=True)
    assert hints[3]["id"] == 2
    assert [vars(r) for r in rows] == before


def test_normalized_phone_only_and_inclusive_window():
    rows = [payment(1, counterparty_name=None, counterparty_phone="8 (900) 123-45-67"),
            payment(2, 900, counterparty_phone="+79001234567")]
    assert nearest_matches(rows)[1]["by_phone"]


@pytest.mark.parametrize("changes", [
    {"seconds": 901}, {"payment_date": "2026-12-02"}, {"amount": 1500.01},
    {"tochka_account_id": "b"}, {"counterparty_name": "Анна П."},
    {"counterparty_phone": "+79999999999"}, {"created_at": None},
])
def test_distinct_payments(changes):
    assert not nearest_matches([payment(1, counterparty_phone="+79001234567"), payment(2, **changes)])


def test_bank_placeholders_are_not_people():
    assert not nearest_matches([payment(i, counterparty_name='ООО "Банк Точка"') for i in (1, 2)])
