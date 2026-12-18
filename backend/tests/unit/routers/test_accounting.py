from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import auth
from app.database import get_db
from app.models import AccountingEvent, AccountingProfile, AccountingTask, FinanceAccount, UserRole
from app.routers.accounting import router
from app.services.accounting import ProfileInput, schedule, workday

IP = dict(name="Школа", inn="123456789012", year=2026, start="2026-01-01", entity="ip", regime="usn")
ORG = dict(IP, inn="1234567890", entity="ooo")


def test_separate_usn_dates_and_year_boundary():
    ip = schedule(ProfileInput(**IP))
    org = schedule(ProfileInput(**ORG))
    assert ip["notice-УСН3"]["due"] == date(2026, 10, 26)
    assert ip["advance-УСН3"]["due"] == date(2026, 10, 28)
    assert ip["usn-report"]["due"] == date(2027, 4, 26)
    assert ip["usn-pay"]["due"] == date(2027, 4, 28)
    assert org["usn-report"]["due"] == date(2027, 3, 25)
    assert org["usn-pay"]["due"] == date(2027, 3, 29)
    assert workday(date(2026, 12, 28)) == date(2026, 12, 28)
    assert "fixed" not in org and "books" in org
    assert "books" not in ip and "vat-check" in ip


def test_patents_and_multiple_regimes():
    patents = [
        dict(number="1", start="2026-01-01", end="2026-12-31"),
        dict(number="2", start="2026-07-01", end="2026-11-30"),
        dict(number="3", start="2026-07-01", end="2026-12-31"),
    ]
    tasks = schedule(ProfileInput(**IP, patents=patents))
    assert tasks["patent:1:1"]["due"] == date(2026, 4, 1)
    assert tasks["patent:1:end"]["due"] == date(2026, 12, 28)
    assert "patent:2:1" not in tasks and "patent:3:1" in tasks
    assert "usn-report" in tasks
    with pytest.raises(ValueError):
        ProfileInput(**ORG, patents=patents)


def test_ano_and_unconfirmed_inputs():
    tasks = schedule(ProfileInput(**dict(ORG, entity="ano", start="2026-12-18", vat="no")))
    assert "minjust" in tasks and "funds" in tasks and "staff" in tasks
    assert "advance-УСН3" not in tasks and "vat1" not in tasks
    assert "vat-check" not in tasks and "fixed" not in tasks
    assert all(t["due"] >= date(2026, 12, 18) for t in tasks.values())


@pytest.fixture
def portal(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path.as_posix()}/accounting.db")
    for model in (AccountingProfile, AccountingTask, AccountingEvent, FinanceAccount):
        model.__table__.create(engine)
    session = sessionmaker(bind=engine)
    app = FastAPI()
    user = SimpleNamespace(role=UserRole.OWNER, id=1)

    def test_db():
        with session() as db:
            yield db

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[auth.get_current_active_user] = lambda: user
    app.include_router(router, prefix="/accounting")
    with TestClient(app, base_url="http://testserver/accounting/") as client:
        yield client, user, session
    engine.dispose()


def test_owner_scope_and_evidence(portal):
    c, user, _ = portal
    assert c.post("profiles", json=IP).status_code == 200
    assert c.post("profiles", json=IP).status_code == 409
    dashboard = c.get("").json()
    task = next(t for t in dashboard["tasks"] if t["kind"] == "report")
    url = f"tasks/{task['id']}/events"
    event = dict(revision=1, state="confirmed")
    assert c.post(url, data=event).status_code == 422
    event["note"] = "Квитанция №1"
    assert c.post(url, data=event, files={"file": ("file.txt", b"bad")}).status_code == 422
    assert c.post(url, data=event, files={"file": ("proof.pdf", b"%PDF-1.6")}).status_code == 200
    assert c.post(url, data=event).status_code == 409
    assert c.post("profiles?profile_id=1", json=dict(IP, revision=1, region="38")).status_code == 200
    assert len(c.get("").json()["tasks"]) == len(dashboard["tasks"])
    assert c.get("files/1").content == b"%PDF-1.6"
    user.id = 2
    assert c.get("").json()["tasks"] == []
    assert c.get("files/1").status_code == 404
    assert c.post(url, data=event).status_code == 404
    assert c.get("profiles/1/turnover").status_code == 404
    user.role = UserRole.ADMIN
    assert c.get("").status_code == 403


def test_no_shared_accounts_or_automatic_posting(portal):
    c, _, session = portal
    with session.begin() as db:
        db.add(FinanceAccount(name="Test", code="example"))
    assert c.post("profiles", json=dict(IP, accounts=[1])).status_code == 200
    assert c.post("profiles", json=dict(ORG, accounts=[1])).status_code == 409
    response = c.post(
        "tasks", json=dict(profile_id=1, reason="Тест", title="Сверка", channel="ens", kind="payment", due="2026-12-20")
    )
    task_id = response.json()["id"]
    assert c.post(f"tasks/{task_id}/events", data=dict(revision=1, state="sent", amount="100.50")).status_code == 200
    task = next(t for t in c.get("").json()["tasks"] if t["id"] == task_id)
    assert task["state"] == "sent" and float(task["amount"]) == 100.5


def test_daily_reminders_are_idempotent_and_stop_on_confirmation(portal, monkeypatch):
    from sqlalchemy import text
    from app.models import OwnerWorkspaceNotification
    from app.services import owner_workspace_notifications as notifications
    from app.services.accounting import reminders

    c, _, session = portal
    monkeypatch.setattr(notifications, "email_delivery_enabled_for_user", lambda *a: False)
    monkeypatch.setattr(notifications, "web_push_delivery_enabled_for_user", lambda *a: False)
    with session.begin() as db:
        db.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, is_active BOOLEAN, role TEXT)"))
        db.execute(text("INSERT INTO users VALUES (1, 1, 'owner')"))
        OwnerWorkspaceNotification.__table__.create(db.connection())
    c.post("profiles", json=IP).raise_for_status()
    day = date(2026, 1, 1)
    with session.begin() as db:
        reminders(db, day)
    with session.begin() as db:
        db.query(AccountingProfile).update({"last_check": None})
        reminders(db, day)
        assert db.query(OwnerWorkspaceNotification).count() == 1
        db.query(AccountingTask).update({"state": "confirmed"})
        reminders(db, date(2026, 1, 2))
        assert db.query(OwnerWorkspaceNotification).count() == 1


def test_profile_change_preserves_manual_work_and_history(portal):
    c, _, _ = portal
    c.post("profiles", json=IP).raise_for_status()
    c.post(
        "tasks",
        json=dict(profile_id=1, title="Договор", due="2026-04-04", reason="Сверка", channel="internal", kind="review"),
    ).raise_for_status()
    for i, status in enumerate(["yes", "no", "yes", "no"], 1):
        c.post("profiles?profile_id=1", json=dict(IP, vat=status, revision=i)).raise_for_status()
        titles = [t["title"] for t in c.get("").json()["tasks"]]
        assert ("Декларация НДС за 1 квартал" in titles) == (status == "yes")
        assert titles.count("Договор") == 1
