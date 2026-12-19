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
from app.models import (
    ActionLog, BankTransaction, FinanceAccount, FinanceArticle, FinanceTarget, FinanceTransaction,
    Student, StudentAccount, StudentAccountTransaction, StudentCard,
)
from app.routers import finance
from app.services.finance_review import ReviewStudent, match_review_student

ROOT = "/transactions"
DATE = datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
PHONE = "+7 (901) 123-45-67"


@pytest.fixture
def review_api(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, full_name TEXT, phone TEXT, phone_normalized TEXT, phone_extra TEXT)"
        )
        for model in (ActionLog, BankTransaction, FinanceAccount, FinanceArticle, FinanceTarget,
                      FinanceTransaction, Student, StudentAccount, StudentAccountTransaction, StudentCard):
            model.__table__.create(conn)

    def test_db():
        with Session(engine, autoflush=False) as db:
            yield db

    app = FastAPI()
    app.include_router(finance.router)
    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[auth.get_current_active_user] = lambda: SimpleNamespace(id=1)
    permissions = {"finance.manage", "finance.access"}
    monkeypatch.setattr(auth, "has_permission", lambda user, perm: perm in permissions)
    with Session(engine) as db:
        db.add_all([
            FinanceTarget(id=1, code="academy", name="Академия", is_active=True),
            FinanceAccount(id=1, code="tochka_ip", name="Тестовый счёт"),
            Student(id=3, full_name="Иван Петров", phone=PHONE),
            BankTransaction(id=1, operation_id="bank-income", tochka_account_id="test", status="no_match",
                            payment_date="2026-12-19", payer_phone="89011234567", amount=4200),
            FinanceTransaction(id=10, account_id=1, target_id=1, occurred_at=DATE, amount=4200,
                               bank_source="tochka", bank_operation_id="bank-income", direction="income"),
            BankTransaction(id=2, operation_id="bank-expense", tochka_account_id="test", status="expense",
                            payment_date="2026-12-19", payer_name="CloudKassir",
                            purpose="Комиссия за формирование чека", amount=-43),
            FinanceTransaction(id=20, account_id=1, target_id=1, occurred_at=DATE, amount=-43,
                               bank_source="tochka", bank_operation_id="bank-expense", direction="expense"),
            FinanceArticle(id=6, target_id=1, name="Чеки CloudKassir", direction="expense"),
            FinanceArticle(id=7, target_id=1, name="Расход прочий", direction="expense"),
        ])
        db.commit()
    with TestClient(app) as client:
        yield client, engine, permissions
    engine.dispose()


def test_student_suggestion_is_read_only_until_valid_confirmation(review_api):
    client, engine, _ = review_api
    endpoint = ROOT + "/10"
    suggestion = client.get(endpoint + "/review-suggestion").json()
    assert suggestion["kind"] == "student"
    assert suggestion["student"] == {"id": 3, "name": "Иван Петров"}
    assert "телефону" in suggestion["reason"]
    assert client.post(endpoint + "/confirm-review-suggestion", json={"kind": "student", "id": 3, "amount": 4201}).status_code == 409
    assert client.post(endpoint + "/confirm-review-suggestion", json={"kind": "student", "id": 5, "amount": 4200}).status_code == 409
    with Session(engine) as db:
        assert db.query(StudentAccountTransaction).count() == 0
    payload = {"kind": "student", "id": 3, "amount": 4200}
    result = client.post(endpoint + "/confirm-review-suggestion", json=payload)
    assert result.status_code == 200, result.text
    assert result.json()["student_id"] == 3
    assert client.post(endpoint + "/confirm-review-suggestion", json=payload).status_code == 409
    with Session(engine) as db:
        assert db.query(StudentAccountTransaction).count() == 1
        assert db.get(BankTransaction, 1).status == "applied"


def test_duplicate_blocks_quick_confirmation_and_access_is_restricted(review_api):
    client, engine, permissions = review_api
    with Session(engine) as db:
        db.add(FinanceTransaction(id=11, account_id=1, target_id=1, occurred_at=DATE, amount=4200,
               bank_source="import_xlsx", bank_operation_id="bank-income", direction="income"))
        db.commit()
    endpoint = ROOT + "/10"
    assert client.get(endpoint + "/review-suggestion").json()["kind"] == "ambiguous"
    assert client.post(endpoint + "/confirm-review-suggestion",
                       json={"kind": "student", "id": 3, "amount": 4200}).status_code == 409
    permissions.remove("finance.manage")
    assert client.get(endpoint + "/review-suggestion").status_code == 403
    assert client.post(endpoint + "/confirm-review-suggestion",
                       json={"kind": "student", "id": 3, "amount": 4200}).status_code == 403
    with Session(engine) as db:
        assert db.query(StudentAccountTransaction).count() == 0


def test_fee_suggestion_sets_only_the_confirmed_article_for_the_actual_debit(review_api):
    client, engine, _ = review_api
    endpoint = ROOT + "/20"
    suggestion = client.get(endpoint + "/review-suggestion").json()
    assert suggestion["kind"] == "article"
    assert suggestion["article"] == {"id": 6, "name": "Чеки CloudKassir"}
    with Session(engine) as db:
        assert db.get(FinanceTransaction, 20).article_id is None
    result = client.post(endpoint + "/confirm-review-suggestion", json={"kind": "article", "id": 6, "amount": -43})
    assert result.status_code == 200, result.text
    assert result.json()["article_id"] == 6
    assert result.json()["amount"] == -43
    assert result.json()["target_id"] == 1
    assert client.get(endpoint + "/review-suggestion").json()["kind"] == "none"


def test_shared_phone_and_conflicting_exact_channels_never_choose_one_student():
    first = ReviewStudent(1, "Ученик 1", True, (PHONE,), ("Иван Петров",))
    second = ReviewStudent(2, "Ученик 2", True, (PHONE,), ("Мария Петрова",))
    assert match_review_student([first, second], PHONE, "Иван Петров").kind == "ambiguous"
    second = ReviewStudent(2, "Ученик 2", True, ("+7 901 765-43-21",), ("Мария Петрова",))
    assert match_review_student([first, second], PHONE, "Мария Петрова").kind == "ambiguous"
    result = match_review_student([first, second], None, "  ИВАН ПЕТРОВ ")
    assert result.kind == "student" and result.student.id == 1
    assert match_review_student([first], None, "Петров И.").kind == "none"


def test_personal_income_does_not_get_a_student_suggestion(review_api):
    client, engine, _ = review_api
    with Session(engine) as db:
        db.add(FinanceTarget(id=2, code="personal", name="Личное", is_active=True))
        db.get(FinanceTransaction, 10).target_id = 2
        db.commit()
    assert client.get(ROOT + "/10/review-suggestion").json()["kind"] == "none"


def test_existing_ambiguity_requires_manual_review_even_with_one_exact_card(review_api):
    client, engine, _ = review_api
    with Session(engine) as db:
        db.get(BankTransaction, 1).status = "ambiguous"
        db.commit()
    assert client.get(ROOT + "/10/review-suggestion").json()["kind"] == "ambiguous"


def test_direct_file_row_cannot_borrow_a_bank_identity_for_quick_confirmation(review_api):
    client, engine, _ = review_api
    with Session(engine) as db:
        db.get(FinanceTransaction, 10).bank_source = "import_csv"
        db.commit()
    assert client.get(ROOT + "/10/review-suggestion").json()["kind"] == "none"
    assert client.post(ROOT + "/10/confirm-review-suggestion",
                       json={"kind": "student", "id": 3, "amount": 4200}).status_code == 409
