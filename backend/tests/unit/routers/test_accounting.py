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
    from app.models import (
        BookVoucher,
        BookPackage,
        FinanceTransaction,
        BankTransaction,
        BankTransactionAlias,
        BookFeed,
        BookMovement,
    )
    from app.routers.books import router as books_router

    for model in (
        AccountingProfile,
        AccountingTask,
        AccountingEvent,
        FinanceAccount,
        BookVoucher,
        BookPackage,
        FinanceTransaction,
        BankTransaction,
        BankTransactionAlias,
        BookFeed,
        BookMovement,
    ):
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
    app.include_router(books_router, prefix="/accounting")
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


def book_doc(n, dt="51", ct="90.01", amount="1000.27", tax="income", day="2026-01-02", **kwargs):
    from uuid import uuid4

    return dict(
        key=str(uuid4()),
        day=day,
        number=str(n),
        memo="Оплата услуг",
        lines=[dict(debit=dt, credit=ct, amount=amount, tax=tax)],
        **kwargs,
    )


def post_doc(c, doc, pid=1):
    import json

    return c.post(f"profiles/{pid}/book", data={"document": json.dumps(doc)})


def act(c, action, target, pid=1):
    from uuid import uuid4

    v = c.get(f"profiles/{pid}/book").json()["version"]
    return c.post(
        f"profiles/{pid}/period",
        json=dict(version=v, key=str(uuid4()), action=action, target=target, reason="Сверено по документам"),
    )


def test_double_entry_precision_and_lock(portal):
    c, user, _ = portal
    c.post("profiles", json=IP).raise_for_status()
    doc = book_doc(1)
    post_doc(c, doc).raise_for_status()
    assert post_doc(c, doc).json()["id"] == 1
    assert post_doc(c, book_doc(1)).status_code == 409
    assert post_doc(c, book_doc(2, amount="0.001")).status_code == 422
    assert post_doc(c, book_doc(2, ct="51")).status_code == 422
    assert act(c, "close", 2).status_code == 409
    act(c, "close", 1).raise_for_status()
    r = c.get("profiles/1/book").json()
    assert r["closed"] == 1 and r["result"] == 100027
    assert sum(a[4] - a[5] for a in r["trial"]) == 0
    assert next(a for a in r["trial"] if a[0] == "99")[-1] == 100027
    assert post_doc(c, book_doc(2)).status_code == 409
    assert act(c, "reverse", 1).status_code == 409
    act(c, "reverse", 2).raise_for_status()
    act(c, "reverse", 1).raise_for_status()
    r = c.get("profiles/1/book").json()
    assert r["result"] == 0 and r["closed"] == 0 and r["tax_summary"] == [["", 0, 0]]
    assert act(c, "reverse", 1).status_code == 409
    user.id = 2
    assert c.get("profiles/1/book").status_code == 404


def test_ano_funds_and_report_snapshot(portal):
    from io import BytesIO
    from openpyxl import load_workbook

    c, user, session = portal
    c.post("profiles", json=dict(ORG, entity="ano")).raise_for_status()
    d = book_doc("=1+1", ct="86", tax="none")
    assert post_doc(c, d).status_code == 422
    d["project"] = "Грант"
    post_doc(c, d).raise_for_status()
    post_doc(c, book_doc(2, dt="86", ct="20", tax="none", amount="100", project="Грант")).raise_for_status()
    assert c.get("profiles/1/book").json()["funds"] == [["Грант", 0, 100027, 10000, 90027]]
    t = next(t for t in c.get("").json()["tasks"] if t["channel"] == "nko")
    url = f"tasks/{t['id']}/packages"
    pkg = c.post(url).json()["id"]
    assert c.post(url).json()["id"] == pkg
    assert len(c.get(url).json()) == 1
    binary = c.get(f"packages/{pkg}").content
    wb = load_workbook(BytesIO(binary))
    assert wb["Проводки"]["B2"].data_type == "s"
    assert wb["Целевые средства"]["E2"].value == 900.27
    assert next(x for x in c.get("").json()["tasks"] if x["id"] == t["id"])["state"] == "open"
    post_doc(c, book_doc(3)).raise_for_status()
    assert c.post(url).json()["id"] != pkg
    assert c.get(f"packages/{pkg}").content == binary
    user.id = 2
    assert c.get(f"packages/{pkg}").status_code == 404


def test_source_reconciliation_does_not_change_finance(portal):
    from datetime import datetime, timezone
    from app.models import FinanceTransaction, FinanceTransactionDirection

    c, _, session = portal
    with session.begin() as s:
        s.add(FinanceAccount(name="Test", code="test"))
        s.add(
            FinanceTransaction(
                account_id=1,
                direction=FinanceTransactionDirection.INCOME,
                occurred_at=datetime(2026, 1, 2, 1, tzinfo=timezone.utc),
                amount=175.93,
            )
        )
    c.post("profiles", json=dict(IP, accounts=[1])).raise_for_status()
    assert act(c, "close", 1).status_code == 409
    assert post_doc(c, book_doc(1, source_id=1)).status_code == 422
    post_doc(c, book_doc(1, source_id=1, amount="175.93")).raise_for_status()
    assert post_doc(c, book_doc(2, source_id=1, amount="175.93")).status_code == 409
    assert not c.get("profiles/1/book").json()["issues"]
    assert c.post("profiles?profile_id=1", json=dict(IP, revision=1)).status_code == 409
    with session.begin() as s:
        tx = s.get(FinanceTransaction, 1)
        assert tx.amount == 175.93
        tx.amount = 176
    assert c.get("profiles/1/book").json()["issues"][0]["issue"] == "changed"


def test_year_transition_with_opening_balance(portal):
    c, _, _ = portal
    old = dict(IP, year=2025, start="2025-01-01")
    c.post("profiles", json=old).raise_for_status()
    c.post("profiles", json=IP).raise_for_status()
    post_doc(c, book_doc(1, "51", "00", "10", "none", "2025-01-01", kind="opening")).raise_for_status()
    assert act(c, "close", 1).status_code == 422
    post_doc(c, book_doc(2, "00", "80", "10", "none", "2025-01-01", kind="opening")).raise_for_status()
    post_doc(c, book_doc(3, day="2025-11-10")).raise_for_status()
    for m in range(1, 13):
        act(c, "close", m).raise_for_status()
    act(c, "carry", 0, 2).raise_for_status()
    rows = c.get("profiles/2/book").json()["trial"]
    assert next(a for a in rows if a[0] == "51")[2] == 101027
    assert next(a for a in rows if a[0] == "84")[3] == 100027
    assert act(c, "carry", 0, 2).status_code == 409
    assert act(c, "reverse", 15).status_code == 409


def test_due_workbooks(portal, monkeypatch):
    from app.services import book_reports
    from app.models import BookPackage
    from io import BytesIO
    from openpyxl import load_workbook

    c, _, session = portal
    c.post("profiles", json=IP).raise_for_status()
    post_doc(c, book_doc(1)).raise_for_status()
    monkeypatch.setattr(book_reports, "today", lambda: date(2027, 4, 12))
    with session.begin() as s:
        profile = s.get(AccountingProfile, 1)
        task = s.query(AccountingTask).filter_by(code="usn-report").one()
        versions = s.query(BookPackage).filter_by(task_id=task.id)
        task.state = "sent"
        s.flush()
        book_reports.prepare_due(s, profile)
        assert not versions.count()
        task.state = "open"
        s.flush()
        for _ in range(2):
            book_reports.prepare_due(s, profile)
        wb = load_workbook(BytesIO(versions.one().workbook))
        assert wb["Финансовый результат"]["D4"].value == 1000.27
        assert wb["Развёрнутое сальдо"]["D4"].value == 1000.27


def test_payroll_and_reversal(portal):
    from uuid import uuid4
    from app.services.book_calc import ndfl, insurance
    from decimal import Decimal

    assert ndfl(51000000) == 9622000
    assert ndfl(5100000, True) == 665000
    assert insurance(2979100) == Decimal("893715.10")
    c, _, _ = portal
    c.post("profiles", json=ORG).raise_for_status()
    url = "profiles/1/calculate"
    data = dict(
        key=str(uuid4()),
        version=0,
        kind="pay",
        name="Тестов А",
        code="01",
        expense="26",
        month=1,
        days=20,
        worked=10,
        salary=100000,
        regional=10000,
        injury=0.2,
        advance=10000,
        opening=2390000,
    )
    assert c.post(url, json=data).json()["results"]["НДФЛ"] == "8600"
    assert not c.get("profiles/1/book").json()["documents"]
    data.update(confirm=True)
    c.post(url, json=data).raise_for_status()
    assert c.post(url, json=data).status_code == 409
    data.update(version=1, month=2, key=str(uuid4()), opening=0)
    assert c.post(url, json=data).json()["results"]["НДФЛ"] == "8800"
    assert act(c, "reverse", 1).status_code == 409
    act(c, "reverse", 2).raise_for_status()
    act(c, "reverse", 1).raise_for_status()
    assert not c.get("profiles/1/book").json()["calculations"]


def test_asset_book(portal):
    from uuid import uuid4

    c, _, _ = portal
    c.post("profiles", json=ORG).raise_for_status()
    doc = book_doc(1, "01", "08", "1000", "none")
    doc["lines"][0]["analytic"] = "PC"
    post_doc(c, doc).raise_for_status()
    for i, expected in enumerate(["333.33", "333.34", "333.33"], 1):
        r = c.post(
            "profiles/1/calculate",
            json=dict(
                version=i,
                month=i,
                key=str(uuid4()),
                kind="asset",
                expense="26",
                code="PC",
                months=4 - i,
                residual=0,
                confirm=True,
            ),
        )
        assert r.json()["results"]["Амортизация месяца"] == expected
    assert c.get("profiles/1/book").json()["calculations"][0]["results"]["Стоимость после начисления"] == "0.00"


@pytest.mark.parametrize("ip", [False, True])
@pytest.mark.parametrize("net", [False, True])
def test_xml_and_usn(portal, ip, net):
    from app.services.usn_xml import schema
    from lxml import etree
    import base64

    c, _, _ = portal
    p = dict(IP if ip else ORG, regime="net" if net else "usn", inn="500100732259" if ip else "7707083893")
    c.post("profiles", json=p).raise_for_status()
    post_doc(c, book_doc(1, amount="100000")).raise_for_status()
    if net:
        post_doc(c, book_doc(2, "26", "51", "110000", "expense", "2026-04-01")).raise_for_status()
    payload = dict(
        version=2 if net else 1, rate=15 if net else 6, payroll=not ip, reductions=[0] * 4 if net else [4000] * 4
    )
    q = c.post("profiles/1/tax", json=payload).json()["periods"]
    assert q[-1]["total"] == (1000 if net else 2000 if ip else 3000)
    payload.update(
        checked=True,
        office="7707",
        oktmo="45382000",
        surname="Иванов",
        name="Иван",
        kpp="770701001",
        organization="ООО Тест",
        fixed=4000 if ip and not net else 0,
    )
    response = c.post("profiles/1/usn", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    root = etree.fromstring(base64.b64decode(result["content"]))
    schema().assertValid(root)
    assert result["name"] == root.get("ИдФайл") + ".xml"
    assert result["draft"]
    assert c.post("profiles/1/usn", json=dict(payload, version=0)).status_code == 409
    assert c.post("profiles/1/usn", json=dict(payload, checked=False)).status_code == 422


def test_queue_timestamps(monkeypatch):
    from app.services import communication_hub as hub
    from datetime import datetime, timezone, timedelta
    from unittest.mock import MagicMock

    db = MagicMock()
    now = datetime(2026, 1, 1, 10)
    monkeypatch.setattr(hub, "utcnow", lambda: now)
    sent = []
    monkeypatch.setattr(hub.CommunicationService, "_dispatch_one", lambda db, item, ts: sent.append(item.id))
    dates = [
        now,
        now.replace(tzinfo=timezone.utc),
        now.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=8))) - timedelta(minutes=5),
        None,
    ]
    db.query().filter().order_by().limit().all.return_value = [
        SimpleNamespace(last_attempt_at=d, id=i, attempt_count=1, status="pending") for i, d in enumerate(dates)
    ]
    assert hub.CommunicationService.dispatch_pending(db) == 2
    assert sent == [2, 3]


def test_queue_respects_review_and_claims_once(monkeypatch):
    from app.services import communication_hub as hub
    from app.models import CommunicationQueue as Queue

    engine = create_engine("sqlite://")
    Queue.__table__.create(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    deliveries = []

    def fake_send(channel, payload):
        deliveries.append(payload["id"])
        return True, None, None

    monkeypatch.setattr(hub, "_send_transport", fake_send)
    monkeypatch.setattr(hub, "log_action", lambda *a, **kw: None)
    with session() as db:
        for i, status in enumerate(["review_pending", "review_sending", "pending"]):
            db.add(Queue(status=status, recipient_type="student", recipient_id=1, channel="email", payload={"id": i}))
        db.commit()
        assert hub.CommunicationService.dispatch_pending(db) == 1
        assert hub.CommunicationService.dispatch_pending(db) == 0
        assert deliveries == [2]
        assert db.query(Queue).filter_by(status="sent").one().attempt_count == 1
    engine.dispose()


def test_payroll_benefits_and_nko_limits(portal):
    from uuid import uuid4
    from decimal import Decimal as D

    c, _, _ = portal
    c.post("profiles", json=dict(ORG, entity="ano")).raise_for_status()
    url = "profiles/1/calculate"
    d = dict(
        key=str(uuid4()),
        version=0,
        kind="pay",
        name="Тест",
        code="1",
        expense="26",
        month=2,
        days=20,
        worked=0,
        salary=0,
        injury=0.2,
        tariff="nko",
        leave_days=10,
        leave_pay=351600,
        full=12,
        sick_start="2026-02-27",
        sick_days=5,
        seniority=100,
        earn1=365000,
        earn2=365000,
        factor=1,
    )
    assert c.post(url, json=d).status_code == 422
    d["eligible"] = True
    r = c.post(url, json=d).json()["results"]
    assert D(r["Отпускные"]) == 10000
    assert D(r["Больничный за счёт работодателя"]) == 3000
    assert D(r["Оценка выплаты СФР до НДФЛ"]) == 2000
    assert D(r["Единые взносы"]) == 760 and D(r["Травматизм"]) == 20
    assert D(r["НДФЛ"]) == 1690
    assert c.post(url, json=dict(d, partial="11/30")).status_code == 422
    r = c.post(url, json=dict(d, earn1=0, earn2=0, full=11, partial="15/30", seniority=4)).json()["results"]
    assert D(r["Больничный за счёт работодателя"]) == D("967.61") * 2 + D("873.97")


def test_ausn_and_calendar(portal):
    from uuid import uuid4

    c, _, _ = portal
    profile = dict(ORG, regime="ausn", start="2026-02-01")
    tasks = schedule(ProfileInput(**profile))
    assert "usn-report" not in tasks and "ausn-pay-1" not in tasks
    assert tasks["ausn-pay-12"]["due"] == date(2027, 1, 25)
    c.post("profiles", json=profile).raise_for_status()
    post_doc(c, book_doc(1, day="2026-02-03", amount="100000")).raise_for_status()
    r = c.post("profiles/1/regimes", json=dict(quarter=1, version=1)).json()
    assert r["periods"][0] == [2, 100000, 100000, 8000]
    d = dict(
        key=str(uuid4()),
        version=1,
        kind="pay",
        name="Тест",
        code="1",
        expense="26",
        month=2,
        days=20,
        worked=20,
        salary=50000,
        injury=0,
    )
    assert float(c.post("profiles/1/calculate", json=d).json()["results"]["Единые взносы"]) == 0


def test_patent_allocation_and_lock(portal):
    c, _, _ = portal
    pat = dict(number="1", cost=30000, start="2026-01-01", end="2026-12-31")
    c.post("profiles", json=dict(IP, employees="no", contracts="no", patents=[pat])).raise_for_status()
    post_doc(c, book_doc(1, amount="1000000")).raise_for_status()
    v = book_doc(2, amount="1000000", tax="patent")
    v["lines"][0]["patent"] = "1"
    post_doc(c, v).raise_for_status()
    args = dict(version=2, quarter=1, contributions=60000, used_psn=10000, potential=500000)
    r = c.post("profiles/1/regimes", json=args).json()["results"]
    assert r["Налог после возможного уменьшения"] == 30000
    assert r["Дополнительный взнос 1%"] == 12000
    assert c.post("profiles/1/regimes", json=dict(args, used_usn=55000)).status_code == 422


def test_osno_vat(portal):
    c, _, _ = portal
    c.post("profiles", json=dict(IP, regime="osno", vat="yes")).raise_for_status()
    post_doc(c, book_doc(1, amount="100000")).raise_for_status()
    post_doc(c, book_doc(2, "90.03", "68.02", "22000", "none")).raise_for_status()
    post_doc(c, book_doc(3, "68.02", "19", "5000", "none")).raise_for_status()
    r = c.post("profiles/1/regimes", json=dict(version=3, quarter=1, amount=122000, pro20=True)).json()
    assert r["invoice"] == [100000, 22000, 122000]
    assert r["periods"][0] == [1, 100000, 20000, 80000, 10400, 10400]
    assert r["vat"] == [1, 2200000, 500000, 17000, 5666, 5666, 5668, 0]


def test_ano_section_three(portal):
    import base64
    from app.services.usn_xml import schema
    from lxml import etree

    c, _, _ = portal
    c.post("profiles", json=dict(ORG, entity="ano", inn="7707083893", funds="yes")).raise_for_status()
    post_doc(c, book_doc(1, "51", "86", "10000", "none", project="А")).raise_for_status()
    post_doc(c, book_doc(2, "86", "20", "4000", "none", project="А")).raise_for_status()
    payload = dict(
        version=2,
        payroll=True,
        rate=6,
        checked=True,
        office="7707",
        oktmo="45382000",
        surname="Иванов",
        name="Иван",
        kpp="770701001",
        organization="АНО Тест",
    )
    assert c.post("profiles/1/usn", json=payload).status_code == 422
    payload["programs"] = [dict(code="010", project="А", received="2026-01-02", deadline="2027-01-01")]
    resp = c.post("profiles/1/usn", json=payload)
    assert resp.status_code == 200, resp.text
    root = etree.fromstring(base64.b64decode(resp.json()["content"]))
    schema().assertValid(root)
    assert root.find(".//ОтчетИсп").get("СумИспНеСрокИт") == "6000"
    assert root.find(".//Доход").get("СумЗаНалПер") == "0"


def test_owner_forecasts(portal):
    c, _, _ = portal
    c.post(
        "profiles", json=dict(IP, regime="osno", plan="usn", planned_patent=True, employees="no", contracts="no")
    ).raise_for_status()
    c.post("profiles", json=dict(ORG, plan="ausn", employees="no", contracts="no")).raise_for_status()
    payload = dict(version=0, quarter=1, forecast=1000000)
    args = dict(payload, psn=800000, price=24000, potential=400000)
    compare = c.post("profiles/1/regimes", json=args).json()["comparison"]
    assert compare["УСН без патента со взносами"] == 68154
    assert compare["УСН и ПСН со взносами"] == 64154
    assert c.post("profiles/1/regimes", json=dict(args, forecast=16000000)).status_code == 422
    compare = c.post("profiles/2/regimes", json=payload).json()["comparison"]
    assert compare["АУСН с травматизмом"] == 83160
    assert compare["УСН с взносами"] == 134166
    assert c.get("profiles/2/book").json()["version"] == 0


def test_bank_safe_import(portal, monkeypatch):
    from app.models import BookMovement, BankTransaction, FinanceTransaction, BookFeed
    from app.services import book_bank as sync
    from copy import deepcopy
    from datetime import timedelta

    c, user, session = portal
    c.post("profiles", json=IP).raise_for_status()
    account = "1" * 20 + "/" + "0" * 9
    directory = (
        [dict(taxCode=IP["inn"], customerCode="abc")],
        [
            dict(
                customerCode="abc", accountId=account, currency="RUB", status="Enabled", accountSubType="CurrentAccount"
            )
        ],
    )
    day = date(2026, 1, 1)
    monkeypatch.setattr(sync, "today", lambda: date(2026, 12, 19))
    one = dict(
        transactionId="s1",
        paymentId="p1",
        documentProcessDate=day.isoformat(),
        creditDebitIndicator="Credit",
        Amount=dict(amount="2000.00", currency="RUB"),
        status="Booked",
        DebtorParty=dict(name="Тест"),
    )
    two = dict(one, transactionId="s2", paymentId="p2")
    fee = dict(
        one,
        transactionId="s3",
        paymentId="p3",
        creditDebitIndicator="Debit",
        Amount=dict(amount="100", currency="RUB"),
        description="Комиссия за перевод",
        CreditorParty={"name": "Банк"},
    )
    statement = dict(
        accountId=account,
        status="Ready",
        startDateTime=day.isoformat(),
        endDateTime=(sync.today() + timedelta(days=1)).isoformat(),
        startDateBalance=0,
        endDateBalance=3900,
        Transaction=[one, two, fee, one],
    )
    payload = dict(Data=dict(Statement=[statement]), Meta=dict(totalPages=1))
    monkeypatch.setattr(sync.bank, "fetch_statement_ready", lambda *a, **kw: deepcopy(payload))
    with session.begin() as db:
        from sqlalchemy import text

        db.execute(text("create table users(id integer primary key, role text, is_active boolean)"))
        db.execute(text("insert into users values (1,'owner',1)"))
        sync.enroll(db, db.get(AccountingProfile, 1), directory)
        db.add(
            BankTransaction(
                id=1,
                tochka_account_id=account.split("/")[0],
                operation_id="p1",
                payment_date=day.isoformat(),
                amount=2000,
                status="applied",
            )
        )
        db.add(FinanceAccount(id=1, name="Точка", code="tochka_ip"))
    assert sync.sync_one(1, session, directory) == 3
    assert sync.sync_one(1, session, directory) == 0
    data = c.get("profiles/1/book").json()
    assert data["feed"]["counts"] == dict(income=2, expense=1, linked=1, receipt=1, fee=1)
    assert data["feed"]["projected_income"] == 2000
    import app.database

    monkeypatch.setattr(app.database, "SessionLocal", session)
    monkeypatch.setattr(sync, "directory", lambda: directory)
    sync.sync_all()
    assert c.get("profiles/1/registers").content.startswith(b"PK")
    assert c.get("").json()["profiles"][0]["feed"]["pending"] == 3
    assert c.post("profiles?profile_id=1", json=dict(IP, accounts=[1], revision=1)).status_code == 409
    issue = next(i for i in data["issues"] if i["category"] == "linked")
    args = dict(revision=1, version=0, confirmed=True, ids=[issue["id"]], category="linked")
    assert c.post("profiles/1/bank-batch", json=dict(args, ids=[issue["id"], -999])).status_code == 422
    assert not c.get("profiles/1/book").json()["documents"]
    c.post("profiles/1/bank-batch", json=args).raise_for_status()
    assert c.post("profiles/1/bank-batch", json=args).status_code == 409
    after = c.get("profiles/1/book").json()
    assert len(after["issues"]) == 2 and after["feed"]["projected_income"] == 2000
    assert after["tax_summary"] == [["", 200000, 0]]
    assert sync.sync_one(1, session, directory) == 0
    statement.update(Transaction=[one, fee], endDateBalance=1900)
    assert sync.sync_one(1, session, directory) is None
    assert c.get("profiles/1/book").json()["feed"]["error"] == "missing"
    statement.update(Transaction=[one, two, fee], endDateBalance=4000)
    assert sync.sync_one(1, session, directory) is None
    with session() as db:
        assert db.get(BookFeed, 1).error == "balance"
        assert db.query(BookMovement).count() == 3
        assert db.get(BankTransaction, 1).status == "applied"
        assert db.query(FinanceTransaction).count() == 0
    statement.update(endDateBalance=3900)
    assert sync.sync_one(1, session, directory) == 0
    data = c.get("profiles/1/book").json()
    assert data["drafts"] and all(d["blocks"] for d in data["drafts"])
    sid = next(i["id"] for i in data["issues"] if i["category"] == "fee")
    rule = dict(
        revision=data["feed"]["revision"],
        version=data["version"],
        category="fee",
        ids=[sid],
        confirmed=True,
        remember=True,
        profile_revision=1,
    )
    c.post("profiles/1/bank-batch", json=rule).raise_for_status()
    statement["Transaction"].extend(
        [
            dict(fee, transactionId="s4", paymentId="p4"),
            dict(fee, transactionId="s5", paymentId="p5", CreditorParty={"name": "Другой"}),
        ]
    )
    statement.update(endDateBalance=3700)
    assert sync.sync_one(1, session, directory) == 2
    assert sync.sync_one(1, session, directory) == 0
    data = c.get("profiles/1/book").json()
    assert len(data["documents"]) == 3 and len(data["issues"]) == 2
    c.post("profiles/1/disable-rules", params={"revision": data["feed"]["revision"]}).raise_for_status()
    statement["Transaction"].append(dict(fee, transactionId="s6", paymentId="p6"))
    statement.update(endDateBalance=3600)
    assert sync.sync_one(1, session, directory) == 1
    assert len(c.get("profiles/1/book").json()["documents"]) == 3
    with session() as db:
        assert db.get(BankTransaction, 1).status == "applied"
        assert db.query(FinanceTransaction).count() == 0
    user.id = 2
    assert c.get("profiles/1/book").status_code == 404
    assert c.post("profiles/1/bank-batch", json=args).status_code == 404
    assert not c.get("").json()["profiles"]


def test_bank_reject_wrong_taxpayer():
    from app.services import book_bank as sync

    with pytest.raises(sync.Incomplete):
        sync.resolve(
            "wrong",
            (
                [dict(customerCode="x", taxCode="other")],
                [
                    dict(
                        customerCode="x",
                        accountId="1" * 20 + "/" + "0" * 9,
                        status="Enabled",
                        currency="RUB",
                        accountSubType="CurrentAccount",
                    )
                ],
            ),
        )


@pytest.mark.parametrize("entity,code", [("ooo", "books"), ("ano", "minjust"), ("ip", "ndfl")])
def test_draft_readiness(portal, entity, code):
    c, _, session = portal
    c.post("profiles", json=dict(IP, regime="osno") if entity == "ip" else dict(ORG, entity=entity)).raise_for_status()
    from app.models import AccountingTask

    with session() as db:
        tid = db.query(AccountingTask).filter_by(code=code).one().id
    draft = next(d for d in c.get("profiles/1/book").json()["drafts"] if tid == d["id"])
    assert draft["blocks"] and draft["values"]
    assert not c.get("profiles/1/book").json()["documents"]


def test_owner_ausn_changeover(portal, monkeypatch):
    from app.services import ausn_transition as change
    from app.routers import accounting as route

    c, user, session = portal
    monkeypatch.setattr(route, "today", lambda: date(2026, 12, 19))
    c.post("profiles", json=dict(ORG, plan="ausn", confirmed_regime=True)).raise_for_status()
    path = "profiles/1/ausn-transition"
    args = dict(start="2027-01-01", revision=1, confirmed=False)
    assert c.post(path, json=dict(args, start="2026-12-01")).status_code == 422
    c.post(path, json=args).raise_for_status()
    assert c.post(path, json=args).status_code == 409
    with session.begin() as db:
        p = db.get(AccountingProfile, 1)
        assert not change.activate(db, p, date(2027, 1, 1))
        assert not change.approved(db, p)
    args.update(revision=2, confirmed=True)
    user.id = 2
    assert c.post(path, json=args).status_code == 404
    user.id = 1
    assert c.post(path, json=args).json()["id"] is None
    data = c.get("").json()
    assert len(data["profiles"]) == 1 and data["pilot"]["1"]["approved"]
    with session.begin() as db:
        p = db.get(AccountingProfile, 1)
        assert not change.activate(db, p, date(2026, 12, 31))
        new = change.activate(db, p, date(2027, 1, 1))
        assert new and new.settings["regime"] == "ausn" and new.settings["start"] == "2027-01-01"
        assert not change.activate(db, p, date(2027, 1, 2))
    data = c.get("").json()
    assert len(data["profiles"]) == 2 and data["pilot"]["2"]["injury"] == 3160
    assert len(data["pilot"]["2"]["periods"]) == 12
    old = {t["code"] for t in data["tasks"] if t["profile_id"] == 1}
    current = {t["code"] for t in data["tasks"] if t["profile_id"] == 2}
    assert {"usn-report", "director", "usn-pay"} <= old
    assert not {"usn-report", "director", "usn-pay"} & current
    assert {"books", "accident-1", "accident-12", "ausn-pay-1", "ausn-bank-1"} <= current
    assert c.post(path, json=dict(args, revision=3)).status_code == 409


@pytest.mark.parametrize("entity,timeout", [("ip", False), ("ooo", True), ("ano", False)])
def test_enp_requires_fresh_owner_confirmation(portal, monkeypatch, entity, timeout):
    from app.services import book_bank as sync
    from app.models import BookFeed, BookVoucher, FinanceTransaction
    from datetime import datetime, timezone

    c, user, session = portal
    data = IP if entity == "ip" else dict(ORG, entity=entity)
    c.post("profiles", json=data).raise_for_status()
    account = "1" * 20 + "/" + "0" * 9
    calls = []

    queue = []

    def send(method, path, body=None):
        if method == "GET":
            assert path == "payment/v1.0/for-sign?customerCode=abc"
            return {"Data": {"Payment": queue}, "Meta": {"totalPages": 1}}
        calls.append((method, path, body))
        if timeout:
            raise TimeoutError()
        return {"Data": {"redirectURL": "https://enter.tochka.com/", "requestId": "openapi-test"}}

    monkeypatch.setattr(sync.bank, "_api_request", send)
    monkeypatch.setattr(
        sync,
        "directory",
        lambda: (
            [dict(taxCode=data["inn"], customerCode="abc")],
            [
                dict(
                    customerCode="abc",
                    accountId=account,
                    currency="RUB",
                    status="Enabled",
                    accountSubType="CurrentAccount",
                )
            ],
        ),
    )
    with session.begin() as db:
        db.add(
            BookFeed(
                profile_id=1,
                owner_id=1,
                identity=sync.key(2026, data["inn"], account),
                mask="1111",
                revision=1,
                checked=datetime.now(timezone.utc),
                through=sync.today(),
            )
        )
    tasks = c.get("").json()["tasks"]
    task = next(t for t in tasks if t["code"] == "usn-pay")
    url = f"tasks/{task['id']}/enp-"
    args = dict(amount="2000.15", revision=task["revision"])
    assert c.post(url + "confirm", json=args).status_code == 422
    user.id = 2
    assert c.post(url + "preview", json=args).status_code == 404
    user.id = 1
    assert c.post(url + "preview", json=dict(args, accountCode="fake")).status_code == 422
    proposal = c.post(url + "preview", json=args).json()
    assert proposal["order"]["payerINN"] == data["inn"]
    send_args = dict(args, token=proposal["token"], confirmed=True)
    for invalid in [dict(confirmed=False), dict(amount="3000"), dict(token="0" * 40)]:
        assert c.post(url + "confirm", json=dict(send_args, **invalid)).status_code == 409
    queue.append(proposal["order"])
    assert c.post(url + "confirm", json=send_args).status_code == 409
    queue.clear()
    assert calls == []
    assert c.post(url + "confirm", json=send_args).json()["status"] == ("unknown" if timeout else "bank")
    assert c.post(url + "confirm", json=send_args).status_code == 409
    assert c.post(url + "preview", json=dict(args, revision=2 if timeout else 3)).status_code == 409
    assert calls == [("POST", "payment/v1.0/for-sign", {"Data": proposal["order"]})]
    with session() as db:
        assert db.get(AccountingTask, task["id"]).state == "prepared"
        assert not db.query(BookVoucher).count() and not db.query(FinanceTransaction).count()

    if not timeout:
        from app.services.enp import reconcile
        from sqlalchemy import text

        with session.begin() as db:
            db.execute(text("create table users(id integer primary key, role text, is_active boolean)"))
            db.execute(text("insert into users values (1,'owner',1)"))
            assert db.get(AccountingTask, task["id"]).enp["request_id"] == "openapi-test"
        reads = []

        def status(method, path):
            reads.append((method, path))
            return {
                "Data": {"requestId": rid, "status": phase, "errors": ["rejected"] if phase == "Rejected" else [None]}
            }

        monkeypatch.setattr(sync.bank, "_api_request", status)
        for rid, phase in [
            ("wrong", "Paid"),
            ("openapi-test", "WaitingForCreate"),
            ("openapi-test", "Created"),
            ("openapi-test", "Paid" if entity == "ip" else "Rejected"),
        ]:
            reconcile(session)
            current = next(t for t in c.get("").json()["tasks"] if t["id"] == task["id"])
            assert current["bank_phase"] == (phase if rid != "wrong" else None)
            assert current["state"] == "prepared"
            assert c.post(url + "preview", json=dict(args, revision=current["revision"])).status_code == 409
        reconcile(session)
        assert reads == [("GET", "payment/v1.0/status/openapi-test")] * 4


@pytest.mark.parametrize("entity", ["ip", "ooo", "ano"])
def test_ens_snapshot(portal, entity):
    from time import time
    from io import BytesIO
    from zipfile import ZipFile

    c, user, session = portal
    p = IP if entity == "ip" else dict(ORG, entity=entity)
    c.post("profiles", json=p).raise_for_status()
    before = c.get("").json()["tasks"]
    assert "manifest.json" in ZipFile(BytesIO(c.get("ens/extension").content)).namelist()
    row = dict(kind="summary", tax="УСН", period="2026", day="", charged=10000, credited=5000, remaining=5000)
    stamp = int(time() * 1000)
    args = dict(
        source="ip" if entity == "ip" else "ul",
        inn=p["inn"],
        balance=-2000,
        observed=stamp,
        skipped=0,
        rows=[row, row],
        confirmed=True,
    )
    path = "ens/observe"
    user.id = 2
    assert c.post(path, json=args).status_code == 404
    user.id = 1
    assert c.post(path, json=dict(args, confirmed=False)).status_code == 422
    assert c.post(path, json=dict(args, observed=stamp - 1000000)).status_code == 409
    assert c.post(path, json=dict(args, source="ip" if entity != "ip" else "ul")).status_code == 404
    assert c.post(path, json=args).json()["saved"]
    assert not c.post(path, json=args).json()["saved"]
    assert c.post(path, json=dict(args, observed=stamp + 1, rows=[], balance=0)).status_code == 200
    assert c.post(path, json=args).status_code == 409
    result = c.get("").json()
    assert result["tasks"] == before
    saved = result["ens"][p["inn"]]
    assert len(saved["rows"]) == 2 and saved["balance"] == 0 and saved["rows_at"] == stamp
    assert not c.get("profiles/1/book").json()["documents"]
