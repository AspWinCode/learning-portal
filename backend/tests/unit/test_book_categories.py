import pytest
from app.services.book_categories import classify


@pytest.mark.parametrize(
    "entity,category,party,text,label",
    [
        ("ip", "ambiguous", "Банк", "Зачисление по QR коду", "Требует сверки"),
        ("ip", "linked", "", "Зачисление по QR коду", "Оплата клиента"),
        ("ip", "receipt", "", "Зачисление по QR коду", "QR, СБП и эквайринг"),
        ("ip", "receipt", "", "Возврат за обучение", "Возвраты и отмены"),
        ("ano", "receipt", "", "Пожертвование на обучение", "Возможные целевые поступления"),
        ("ooo", "receipt", "", "Пожертвование", "Без категории"),
        ("ooo", "debit", "Казначейство России", "ЕНП", "Налоги и взносы"),
        ("ooo", "debit", "ООО Пример", "ЕНП", "Без категории"),
        ("ip", "debit", "ПАО Ростелеком", "Счёт 123", "Связь и ИТ-сервисы"),
        ("ano", "debit", "", "Аренда помещения", "Аренда"),
        ("ip", "fee", "", "Комиссия за сервис «Чеки»", "Комиссии за чеки"),
        ("ip", "own", "", "Оплата за занятия", "Собственные средства"),
    ],
)
def test_suggestion(entity, category, party, text, label):
    row = dict(
        category=category,
        direction="expense" if category in ("debit", "fee") else "income",
        party=party,
        description=text,
        own=category == "own",
    )
    before = row.copy()
    assert classify(row, entity)[0] == label
    assert row == before
