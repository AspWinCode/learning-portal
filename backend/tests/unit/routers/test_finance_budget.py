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
from app.models import ActionLog, BudgetEntry, FinanceArticle, FinanceTarget, FinanceTransaction
from app.routers import finance

PERIOD = "2026-12"
TARGET = 1
FOREIGN_TARGET = 2


@pytest.fixture
def budget_api(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        for model in (FinanceTarget, FinanceArticle, FinanceTransaction, BudgetEntry, ActionLog):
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
