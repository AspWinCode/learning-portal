from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth
from app.database import get_db
from app.models import ActionLog, BudgetCommitment, BudgetEntry, BudgetRecurrence, FinanceArticle, FinanceTarget, FinanceTransaction
from app.routers import finance

PERIOD = "2026-12"
TARGET = 1
FOREIGN_TARGET = 2


@pytest.fixture
def budget_api(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        for model in (FinanceTarget, FinanceArticle, FinanceTransaction, BudgetEntry, BudgetRecurrence, BudgetCommitment, ActionLog):
            model.__table__.create(conn)

    def test_db():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.include_router(finance.router, prefix="/api/finance")
    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[auth.get_current_active_user] = lambda: SimpleNamespace(id=1)
    monkeypatch.setattr(auth, "has_permission", lambda user, permission: True)

    with Session(engine) as db:
        db.add_all([
            FinanceTarget(id=TARGET, code="academy", name="Академия"),
            FinanceTarget(id=FOREIGN_TARGET, code="personal", name="Личное"),
            FinanceArticle(id=11, target_id=TARGET, name="Хостинг", direction="expense"),
            FinanceArticle(id=12, target_id=TARGET, name="Книги", direction="expense"),
            FinanceArticle(id=13, target_id=TARGET, name="Курс", direction="income"),
            FinanceArticle(id=14, target_id=TARGET, name="Архив", direction="expense", is_active=False),
            FinanceArticle(id=15, target_id=TARGET, name="Переводы", direction="expense"),
            FinanceArticle(id=16, target_id=TARGET, name="Без проводок", direction="expense"),
            FinanceArticle(id=21, target_id=FOREIGN_TARGET, name="Еда", direction="expense"),
        ])
        db.commit()

    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def tx(amount, article, *, target=TARGET, when=(2026, 12, 12), direction="expense", transfer=None):
    return FinanceTransaction(
        amount=amount,
        article_id=article,
        target_id=target,
        occurred_at=datetime(*when, tzinfo=timezone.utc),
        direction=direction,
        transfer_group_id=transfer,
    )


def test_budget_read_reports_actuals_without_creating_plans(budget_api):
    client, engine = budget_api
    with Session(engine) as db:
        db.add_all([
            BudgetEntry(id=101, target_id=TARGET, article_id=11, period=PERIOD, amount_plan=2500),
            BudgetEntry(id=102, target_id=TARGET, article_id=16, period=PERIOD, amount_plan=0),
            tx(1200, 11),
            tx(500, 12, when=(2026, 12, 1)),
            tx(-400, 12),  # Signed bank debit must add to positive manual spending.
            tx(4200, 13, direction="income"),
            tx(100, 14),  # Archived, no stored plan.
            tx(20, 12, when=(2026, 11, 30)),
            tx(30, 12, when=(2027, 1, 1)),
            tx(50, 12, target=FOREIGN_TARGET),
            tx(70, 21),  # Article belongs to a different target.
            tx(80, 12, target=None),
            tx(90, None),
            tx(700, 11, transfer="two-legs"),
            tx(700, 13, direction="income", transfer="two-legs"),
            tx(600, 15, direction="transfer"),
        ])
        db.commit()

    response = client.get("/api/finance/budget", params={"target_id": TARGET, "period": PERIOD})
    assert response.status_code == 200
    rows = response.json()
    assert [row["article_id"] for row in rows] == [11, 16, 12, 13]
    assert [(row["id"], row["amount_plan"], row["amount_fact"], row["has_plan"]) for row in rows] == [
        (101, 2500, 1200, True),
        (102, 0, 0, True),
        (-12, 0, 900, False),
        (-13, 0, 4200, False),
    ]
    assert rows[-2]["article_name"] == "Книги"
    assert all(row["target_id"] == TARGET and row["period"] == PERIOD for row in rows)
    with Session(engine) as db:
        assert db.query(BudgetEntry).count() == 2


def test_virtual_row_becomes_saved_plan_after_put(budget_api):
    client, engine = budget_api
    with Session(engine) as db:
        db.add(tx(500, 12))
        db.commit()

    response = client.put(
        "/api/finance/budget",
        json={"target_id": TARGET, "period": PERIOD, "entries": [{"article_id": 12, "amount_plan": 900}]},
    )
    assert response.status_code == 200
    row, = response.json()
    assert row["id"] > 0
    assert row["has_plan"]
    assert row["amount_plan"] == 900
    assert row["amount_fact"] == 500


def test_budget_rejects_negative_limit_and_invalid_month_without_writing(budget_api):
    client, engine = budget_api
    negative = client.put(
        "/api/finance/budget",
        json={"target_id": TARGET, "period": PERIOD, "entries": [{"article_id": 11, "amount_plan": -5}]},
    )
    assert negative.status_code == 422
    invalid_date = client.get("/api/finance/budget", params={"target_id": TARGET, "period": "2026-99"})
    assert invalid_date.status_code == 422
    with Session(engine) as db:
        assert db.query(BudgetEntry).count() == 0


COMMITMENTS = "/api/finance/budget/commitments"
PLANNED = {"title": " Хостинг ", "article_id": 11, "due_date": "2026-12-30", "amount": "750.05"}


def test_commitment_crud_month_and_project_isolation_no_ledger_write(budget_api):
    client, engine = budget_api
    response = client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET})
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["title"] == "Хостинг" and item["status"] == "pending" and item["amount"] == 750.05
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": PERIOD}).json() == [item]
    assert client.get(COMMITMENTS, params={"target_id": FOREIGN_TARGET, "period": PERIOD}).json() == []
    uri = f"{COMMITMENTS}/{item['id']}"
    updated = client.put(uri, json={**PLANNED, "due_date": "2027-01-03", "amount": 1000}).json()
    assert updated["due_date"] == "2027-01-03" and updated["amount"] == 1000
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": PERIOD}).json() == []
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-01"}).json() == [updated]
    assert client.delete(uri).status_code == 204
    with Session(engine) as db:
        assert db.query(FinanceTransaction).count() == db.query(BudgetEntry).count() == 0
        assert db.query(BudgetCommitment).count() == 0


@pytest.mark.parametrize("changes", [
    {"article_id": 21}, {"article_id": 13}, {"article_id": 14}, {"amount": 0}, {"amount": -50},
    {"amount": "0.001"}, {"amount": "NaN"}, {"title": "  "}, {"due_date": "2026-12-32"}, {"due_date": "9999-12-01"},
])
def test_commitments_reject_invalid_fields(budget_api, changes):
    client, engine = budget_api
    assert client.post(COMMITMENTS, json={**PLANNED, **changes, "target_id": TARGET}).status_code == 422
    with Session(engine) as db:
        assert db.query(BudgetCommitment).count() == 0


def test_commitments_link_existing_exact_expense_once_and_flag_moved_transaction(budget_api):
    client, engine = budget_api
    with Session(engine) as db:
        expenses = [
            tx(-750.05, 11),
            tx(750.05, 11, target=FOREIGN_TARGET),
            tx(750.05, 12),
            tx(750.05, 11, when=(2027, 1, 1)),
            tx(750.05, 11, transfer="internal"),
            tx(750.05, 11, direction="income"),
            tx(750.06, 11),
        ]
        db.add_all(expenses)
        db.flush()
        ids = [row.id for row in expenses]
        db.commit()

    items = [client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET}).json() for _ in range(2)]
    a, b = [f"{COMMITMENTS}/{item['id']}" for item in items]
    assert [row["id"] for row in client.get(f"{a}/candidates").json()] == ids[:1]
    for wrong in ids[1:]:
        assert client.put(f"{a}/payment", json={"transaction_id": wrong}).status_code == 409
    paid = client.put(f"{a}/payment", json={"transaction_id": ids[0]})
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert client.put(a, json=PLANNED).status_code == 409
    assert client.delete(a).status_code == 409
    assert client.get(f"{b}/candidates").json() == []
    assert client.put(f"{b}/payment", json={"transaction_id": ids[0]}).status_code == 409

    with Session(engine) as db:
        db.get(FinanceTransaction, ids[0]).amount = -751
        db.commit()
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": PERIOD}).json()[0]["status"] == "review"
    assert client.put(f"{a}/payment", json={"transaction_id": None}).json()["status"] == "pending"
    with Session(engine) as db:
        assert db.query(FinanceTransaction).count() == len(ids)
        assert db.get(FinanceTransaction, ids[0]).amount == -751


def test_commitments_finance_read_only_role_cannot_write_or_browse_link_candidates(budget_api, monkeypatch):
    client, _ = budget_api
    item_id = client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET}).json()["id"]
    monkeypatch.setattr(auth, "has_permission", lambda user, perm: perm == "finance.access")
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": PERIOD}).status_code == 200
    assert client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET}).status_code == 403
    assert client.get(f"{COMMITMENTS}/{item_id}/candidates").status_code == 403
    assert client.put(f"{COMMITMENTS}/{item_id}", json=PLANNED).status_code == 403
    assert client.put(f"{COMMITMENTS}/{item_id}/payment", json={"transaction_id": None}).status_code == 403
    assert client.delete(f"{COMMITMENTS}/{item_id}").status_code == 403
    monkeypatch.setattr(auth, "has_permission", lambda user, perm: False)
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": PERIOD}).status_code == 403


def test_monthly_commitments_projected_once_with_short_months_and_read_only_get(budget_api):
    client, engine = budget_api
    response = client.post(COMMITMENTS, json={
        **PLANNED, "target_id": TARGET, "repeat_monthly": True, "due_date": "2028-01-31",
    })
    assert response.status_code == 201, response.text
    first = response.json()
    assert first["id"] == -first["recurrence_id"]
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-12"}).json() == []
    assert client.get(COMMITMENTS, params={"target_id": FOREIGN_TARGET, "period": "2028-02"}).json() == []
    for period, due in [("2028-01", "2028-01-31"), ("2028-02", "2028-02-29"),
                        ("2028-03", "2028-03-31"), ("2029-02", "2029-02-28")]:
        payload = {"target_id": TARGET, "period": period}
        planned = client.get(COMMITMENTS, params=payload).json()
        assert len(planned) == 1 and planned[0]["id"] == first["id"] and planned[0]["due_date"] == due
        assert client.get(COMMITMENTS, params=payload).json() == planned
    with Session(engine) as db:
        assert db.query(BudgetRecurrence).count() == 1
        assert db.query(BudgetCommitment).count() == db.query(FinanceTransaction).count() == 0


def test_recurring_commitment_skip_link_unlink_scoped_to_single_month(budget_api):
    client, engine = budget_api
    with Session(engine) as db:
        payment = tx(-750.05, 11, when=(2027, 2, 20))
        wrong = tx(-750.05, 11, when=(2027, 3, 10))
        db.add_all([payment, wrong])
        db.flush()
        payment_id, wrong_id = payment.id, wrong.id
        db.commit()

    item = client.post(COMMITMENTS, json={
        **PLANNED, "target_id": TARGET, "repeat_monthly": True, "due_date": "2027-01-31",
    }).json()
    uri = f"{COMMITMENTS}/{item['id']}"
    assert client.delete(uri).status_code == 422
    assert client.delete(uri, params={"period": "2027-01"}).status_code == 204
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-01"}).json() == []
    params = {"period": "2027-02"}
    assert [row["id"] for row in client.get(f"{uri}/candidates", params=params).json()] == [payment_id]
    assert client.put(f"{uri}/payment", params=params, json={"transaction_id": wrong_id}).status_code == 409
    paid = client.put(f"{uri}/payment", params=params, json={"transaction_id": payment_id}).json()
    assert paid["id"] > 0 and paid["status"] == "paid"
    assert client.put(f"{uri}/payment", params=params, json={"transaction_id": payment_id}).json() == paid
    assert client.get(COMMITMENTS, params={"target_id": TARGET, **params}).json() == [paid]
    assert client.delete(f"{COMMITMENTS}/{paid['id']}").status_code == 409
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-03"}).json()[0]["status"] == "pending"
    unlinked = client.put(f"{COMMITMENTS}/{paid['id']}/payment", json={"transaction_id": None}).json()
    assert unlinked["status"] == "pending"
    assert client.get(COMMITMENTS, params={"target_id": TARGET, **params}).json() == [unlinked]
    assert client.put(f"{COMMITMENTS}/{paid['id']}", json=PLANNED).status_code == 409
    with Session(engine) as db:
        assert db.query(BudgetCommitment).count() == 2  # One skipped, one explicit payment association.
        assert db.query(FinanceTransaction).count() == 2
        assert db.get(FinanceTransaction, payment_id).amount == -750.05


def test_stop_recurrence_preserves_previous_months(budget_api, monkeypatch):
    from app.routers import budget_commitments

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 19, tzinfo=tz)

    monkeypatch.setattr(budget_commitments, "datetime", FrozenDatetime)
    client, engine = budget_api
    item = client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET, "repeat_monthly": True}).json()
    uri = f"{COMMITMENTS}/recurring/{item['recurrence_id']}/stop"
    assert client.put(uri, json={"from_period": "2026-11"}).status_code == 422
    assert client.put(uri, json={"from_period": "2027-02"}).status_code == 204
    assert client.put(uri, json={"from_period": "2027-03"}).status_code == 204  # Stale stop cannot restart it.
    assert client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-02"}).json() == []
    old = client.get(COMMITMENTS, params={"target_id": TARGET, "period": "2027-01"}).json()
    assert len(old) == 1 and old[0]["recurrence_ends_before"] == "2027-02-01"
    monkeypatch.setattr(auth, "has_permission", lambda user, perm: perm == "finance.access")
    assert client.put(uri, json={"from_period": "2027-01"}).status_code == 403
    with Session(engine) as db:
        assert db.query(FinanceTransaction).count() == 0


def test_stopped_month_keeps_linked_ledger_reference_but_no_longer_reserves_after_unlink(budget_api, monkeypatch):
    from app.routers import budget_commitments

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 19, tzinfo=tz)

    monkeypatch.setattr(budget_commitments, "datetime", FrozenDatetime)
    client, engine = budget_api
    with Session(engine) as db:
        expense = tx(-750.05, 11, when=(2027, 2, 15))
        db.add(expense)
        db.flush()
        expense_id = expense.id
        db.commit()
    item = client.post(COMMITMENTS, json={**PLANNED, "target_id": TARGET, "repeat_monthly": True}).json()
    paid = client.put(
        f"{COMMITMENTS}/{item['id']}/payment", params={"period": "2027-02"}, json={"transaction_id": expense_id},
    ).json()
    path = f"{COMMITMENTS}/recurring/{item['recurrence_id']}/stop"
    assert client.put(path, json={"from_period": "2027-01"}).status_code == 204
    params = {"target_id": TARGET, "period": "2027-02"}
    assert client.get(COMMITMENTS, params=params).json()[0]["status"] == "paid"
    assert client.put(f"{COMMITMENTS}/{paid['id']}/payment", json={"transaction_id": None}).status_code == 200
    assert client.get(COMMITMENTS, params=params).json() == []
    with Session(engine) as db:
        assert db.get(FinanceTransaction, expense_id).amount == -750.05
