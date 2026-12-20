"""Own ENP only. Never sign, settle or retry an uncertain bank request."""

from datetime import datetime, timezone, timedelta
from decimal import Decimal
from secrets import token_urlsafe
import time
from fastapi import HTTPException
from pydantic import Field, StrictBool
from app.services.books import Strict, require
from app.services import book_bank as bank
from app.models import AccountingTask, AccountingProfile, AccountingEvent


class Preview(Strict):
    revision: int
    amount: Decimal = Field(gt=0, lt=10**12, decimal_places=2)


class Approval(Preview):
    token: str = Field(min_length=30, max_length=80)
    confirmed: StrictBool


def order(account, inn, amount):
    code, bic = account.split("/")
    return dict(
        accountCode=code,
        bankCode=bic,
        payerINN=inn,
        payerKPP="0",
        counterpartyBankBic="017003983",
        counterpartyAccountNumber="03100643000000018500",
        counterpartyBankCorrAccount="40102810445370000059",
        counterpartyINN="7727406020",
        counterpartyKPP="770701001",
        counterpartyName="Казначейство России (ФНС России)",
        paymentAmount=float(amount),
        paymentDate=datetime.now(timezone(timedelta(hours=3))).date().isoformat(),
        paymentPriority="5",
        paymentPurpose="ЕНП",
        supplierBillId="0",
        taxInfoDocumentDate="0",
        taxInfoDocumentNumber="0",
        taxInfoKBK="18201061201010000510",
        taxInfoOKATO="0",
        taxInfoPeriod="0",
        taxInfoReasonCode="0",
        taxInfoStatus="01",
    )


def prepare(db, user, tid, data):
    # Serialise approvals across annual profiles of one taxpayer.
    inn = (
        db.query(AccountingProfile.inn)
        .join(AccountingTask)
        .filter(AccountingProfile.owner_id == user.id, AccountingTask.id == tid)
        .scalar()
    )
    require(inn, "Задача не найдена", 404)
    profiles = (
        db.query(AccountingProfile)
        .filter_by(owner_id=user.id, inn=inn)
        .order_by(AccountingProfile.id)
        .with_for_update()
        .all()
    )
    tasks = (
        db.query(AccountingTask)
        .filter(AccountingTask.profile_id.in_([p.id for p in profiles]))
        .order_by(AccountingTask.id)
        .with_for_update()
        .all()
    )
    t = next(x for x in tasks if x.id == tid)
    p = next(x for x in profiles if x.id == t.profile_id)
    require(
        t.active
        and t.revision == data.revision
        and t.state in ("open", "prepared")
        and t.kind == "payment"
        and not t.code.startswith("manual:")
        and (t.channel in ("ens", "patent") or t.code.startswith("ausn-pay-")),
        "Недоступно для этой задачи или статус изменился",
        409,
    )
    require((t.enp or {}).get("status") not in ("unknown", "bank"), "Поручение уже передавалось. Проверьте Точку", 409)
    require(t.amount is None or t.amount == data.amount, "Сначала сохраните новую сумму сверки", 409)
    f = bank.feed_for(db, p)
    require(f and bank.ready(db, p), "Проверьте подключение и актуальность выписки", 409)
    try:
        account = bank.resolve(inn, bank.directory())
    except Exception:
        raise HTTPException(503, "Не удалось проверить счёт Точки") from None
    require(bank.key(p.year, inn, account) == f.identity, "Счёт изменился", 409)
    payload = order(account, inn, data.amount)
    cents = int(data.amount * 100)
    day = payload["paymentDate"]
    for other in tasks:
        prev = other.enp or {}
        require(
            not (
                prev.get("status") in ("unknown", "bank")
                and prev.get("cents") == cents
                and (prev.get("day") == day or prev.get("status") == "unknown")
            ),
            "Возможный повтор ЕНП. Проверьте Точку",
            409,
        )
    snapshot = dict(
        cents=cents,
        day=day,
        profile=p.revision,
        feed=f.revision,
        revision=t.revision,
        identity=f.identity,
        details=bank.key(*payload.values()),
    )
    if not isinstance(data, Approval):
        token = token_urlsafe(32)
        t.enp = dict(status="preview", token=bank.key(token), expires=time.time() + 300, snapshot=snapshot)
        db.commit()
        return dict(token=token, order=payload)
    preview = t.enp or {}
    require(
        data.confirmed
        and preview.get("status") == "preview"
        and preview["expires"] > time.time()
        and preview["token"] == bank.key(data.token)
        and preview["snapshot"] == snapshot,
        "Подтверждение устарело. Проверьте платёж заново",
        409,
    )
    t.enp = dict(status="unknown", **snapshot)
    t.amount = data.amount
    t.state = "prepared"
    t.revision += 1
    db.add(
        AccountingEvent(
            task_id=tid,
            state="prepared",
            note=f"Подтверждена передача ЕНП {data.amount} ₽ на подпись · счёт …{f.mask} · {day}. До ответа банка не повторять.",
        )
    )
    db.commit()
    try:
        result = bank.bank._api_request("POST", "payment/v1.0/for-sign", body={"Data": payload})
        status = "bank" if result.get("Data", {}).get("redirectURL") else "unknown"
    except Exception as exc:
        status = "denied" if str(exc).startswith("Точка API POST payment/v1.0/for-sign: 403 ") else "unknown"
    if status != "unknown":
        t = db.query(AccountingTask).filter_by(id=tid).with_for_update().populate_existing().one()
        t.enp = dict(t.enp, status=status)
        t.revision += 1
        db.add(
            AccountingEvent(
                task_id=tid,
                state=t.state,
                note="ЕНП передан на подпись в Точку. Оплата не подтверждена."
                if status == "bank"
                else "Точка отказала в доступе. Проверьте право CreatePaymentForSign.",
            )
        )
        db.commit()
    return dict(status=status)
