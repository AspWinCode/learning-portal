"""Owner accounting. ENP drafts require separate approval and bank signature."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app import auth
from app.services import enp, ens
from app.database import get_db
from app.models import (
    AccountingEvent,
    BookVoucher,
    AccountingProfile,
    AccountingTask,
    FinanceAccount,
    FinanceTransaction,
    FinanceTransactionDirection,
    User,
    UserRole,
)
from app.services.accounting import IRK, Channel, ProfileInput, sync_schedule, today

router = APIRouter()


def owner(user: User = Depends(auth.get_current_active_user)):
    if user.role != UserRole.OWNER or not auth.has_permission(user, "finance.access"):
        raise HTTPException(403, "Только для владельца с доступом к финансам")
    return user


def profile_for(db, user, profile_id, lock=False):
    q = db.query(AccountingProfile).filter_by(id=profile_id, owner_id=user.id)
    profile = (q.with_for_update() if lock else q).first()
    if not profile:
        raise HTTPException(404, "Профиль не найден")
    return profile


@router.get("")
def dashboard(response: Response, db: Session = Depends(get_db), user: User = Depends(owner)):
    response.headers["Cache-Control"] = "no-store"
    profiles = (
        db.query(AccountingProfile)
        .filter_by(owner_id=user.id)
        .order_by(AccountingProfile.year.desc(), AccountingProfile.id)
        .all()
    )
    from app.services.book_bank import overview, feed_for
    from app.services import books

    from app.services import ausn_transition, regimes

    pilot = {}
    feeds = {}
    for p in profiles:
        pilot[p.id] = dict(approved=ausn_transition.approved(db, p))
        if p.settings["regime"] == "ausn" and p.year in (2026, 2027):
            entries = books.entries(db, p)
            options = regimes.Options(version=max((e.id for e in entries), default=0), quarter=1)
            calc = regimes.calculate(p, entries, options)
            pilot[p.id].update(periods=calc["periods"], injury=2959 if p.year == 2026 else 3160)
        if feed_for(db, p):
            rows = books.entries(db, p)
            sources = books.sources(db, p)
            feeds[p.id] = overview(db, p, rows, sources, books.differences(rows, sources))
            pilot[p.id]["treasury"] = [
                dict(day=x["day"], cents=x["cents"])
                for x in sources
                if x["id"] < 0
                and x["direction"] == "expense"
                and "казначейств" in x["party"].lower()
                and "фнс" in x["party"].lower()
            ]
    ids = [p.id for p in profiles]
    tasks = (
        db.query(AccountingTask)
        .filter(AccountingTask.profile_id.in_(ids), AccountingTask.active.is_(True))
        .order_by(AccountingTask.due, AccountingTask.id)
        .all()
    )
    events = (
        db.query(AccountingEvent)
        .options(defer(AccountingEvent.content))
        .filter(AccountingEvent.task_id.in_([t.id for t in tasks]))
        .order_by(AccountingEvent.id.desc())
        .all()
    )
    history = {}
    for e in events:
        history.setdefault(e.task_id, []).append(
            dict(id=e.id, state=e.state, note=e.note, created_at=e.created_at, file_type=e.file_type)
        )
    return dict(
        today=today(),
        pilot=pilot,
        ens={p.inn: p.ens for p in profiles if p.ens},
        profiles=[
            {**p.settings, "feed": feeds.get(p.id), "id": p.id, "revision": p.revision, "last_check": p.last_check}
            for p in profiles
        ],
        tasks=[
            dict(
                id=t.id,
                code=t.code,
                enp=(t.enp or {}).get("status"),
                bank_label=enp.LABELS.get((t.enp or {}).get("phase")),
                bank_checked=(t.enp or {}).get("checked"),
                bank_error=(t.enp or {}).get("error")
                or ("missing" if (t.enp or {}).get("status") == "bank" and not t.enp.get("request_id") else None),
                bank_phase=(t.enp or {}).get("phase"),
                profile_id=t.profile_id,
                title=t.title,
                reason=t.reason,
                channel=t.channel,
                kind=t.kind,
                due=t.due,
                state=t.state,
                amount=t.amount,
                revision=t.revision,
                events=history.get(t.id, []),
            )
            for t in tasks
        ],
    )


@router.post("/profiles")
def save_profile(
    data: ProfileInput, profile_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(owner)
):
    if data.accounts:
        from app.models import BookFeed

        if (
            db.query(BookFeed)
            .join(AccountingProfile)
            .filter(BookFeed.owner_id == user.id, AccountingProfile.year == data.year)
            .first()
            and db.query(FinanceAccount.id)
            .filter(FinanceAccount.id.in_(data.accounts), FinanceAccount.code.like("tochka%"))
            .first()
        ):
            raise HTTPException(409, "Счета Точки уже загружаются напрямую. Повторная привязка журнала недоступна.")
        accounts = db.query(FinanceAccount.id).filter(FinanceAccount.id.in_(data.accounts)).with_for_update().all()
        if len(accounts) != len(data.accounts):
            raise HTTPException(422, "Проверьте выбранные счета")
        others = db.query(AccountingProfile).filter_by(owner_id=user.id, year=data.year).all()
        if any(set(data.accounts).intersection(p.settings["accounts"]) for p in others if p.id != profile_id):
            raise HTTPException(409, "Счёт уже закреплён за другим плательщиком за этот год")
    if profile_id is None:
        p = AccountingProfile(inn=data.inn, year=data.year, owner_id=user.id)
        db.add(p)
    else:
        p = profile_for(db, user, profile_id, True)
        from app.services.ausn_transition import approved

        if data.regime == "ausn" and p.settings["regime"] != "ausn" and p.settings.get("plan") == "ausn":
            raise HTTPException(
                409, "Сохраните старый период УСН. Для перехода используйте отдельный профиль нового года."
            )
        if approved(db, p) and (
            data.plan != "ausn"
            or not data.plan_sent
            or data.plan_date != date(2027, 1, 1)
            or p.settings["regime"] != data.regime
        ):
            raise HTTPException(409, "Сначала отмените автопереход. Завершённые периоды не меняются.")
        if p.revision != data.revision:
            raise HTTPException(409, "Профиль изменён. Обновите страницу.")
        if (p.inn, p.year, p.settings["entity"], p.settings["start"]) != (
            data.inn,
            data.year,
            data.entity,
            data.start.isoformat(),
        ):
            raise HTTPException(422, "Для другого периода или плательщика создайте новый профиль")
        if (
            p.settings["regime"] != data.regime
            or set(p.settings["accounts"]) != set(data.accounts)
            or p.settings["patents"] != data.model_dump(mode="json")["patents"]
        ):
            from app.services.books import active

            docs = db.query(BookVoucher).options(defer(BookVoucher.attachment)).filter_by(profile_id=p.id).all()
            current = active(docs)
            if current and p.settings["regime"] != data.regime:
                raise HTTPException(
                    409, "Смена режима затронет проведённые документы. Сначала сверьте и сторнируйте их."
                )
            if any(r.source and r.source["account"] not in data.accounts for r in current):
                raise HTTPException(409, "У счёта уже есть связанные документы.")
            if any(r.kind == "close" for r in current) and set(p.settings["accounts"]) != set(data.accounts):
                raise HTTPException(409, "Состав счетов за закрытый период менять нельзя.")
            if any(
                leg["patent"] and not any(x.number == leg["patent"] and x.start <= r.day <= x.end for x in data.patents)
                for r in current
                for leg in r.lines
            ):
                raise HTTPException(409, "Изменение патента затронет налоговый регистр.")
        p.revision += 1
        p.last_check = None
    p.settings = data.model_dump(mode="json", exclude={"revision"})
    try:
        db.flush()
        sync_schedule(db, p, data)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Проверьте ИНН и год. Возможно, такой профиль уже есть.")
    return {"id": p.id}


class ExtraTask(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    profile_id: int
    title: str = Field(min_length=1, max_length=180)
    reason: str = Field(min_length=1, max_length=1500)
    channel: Channel
    due: date
    kind: Literal["payment", "report", "review", "request"]


@router.post("/tasks")
def extra_task(data: ExtraTask, db: Session = Depends(get_db), user: User = Depends(owner)):
    profile = profile_for(db, user, data.profile_id, True)
    task = AccountingTask(**data.model_dump(), code=f"manual:{uuid4()}")
    profile.last_check = None
    db.add(task)
    db.commit()
    return {"id": task.id}


@router.post("/tasks/{task_id}/events")
def record_event(
    task_id: int,
    revision: int = Form(...),
    state: Literal["open", "prepared", "sent", "rejected", "confirmed", "excluded"] = Form(...),
    note: str = Form("", max_length=2000),
    amount: Decimal | None = Form(None),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(owner),
):
    note = note.strip()
    if note.startswith("Подтверждено владельцем по данным ФНС · АУСН"):
        raise HTTPException(422, "Для автоперехода используйте панель владельца")
    if state in ("confirmed", "excluded", "rejected") and not note:
        raise HTTPException(422, "Укажите подтверждение или причину")
    content = file.file.read(5 * 1024 * 1024 + 1) if file else None
    extension = None
    if content is not None:
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(413, "Файл больше 5 МБ")
        for marker, ext in [(b"%PDF-", "pdf"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg")]:
            if content.startswith(marker):
                extension = ext
        if not extension:
            raise HTTPException(422, "Прикрепите PDF, PNG или JPEG")
    task = (
        db.query(AccountingTask)
        .join(AccountingProfile)
        .filter(AccountingTask.id == task_id, AccountingTask.active.is_(True), AccountingProfile.owner_id == user.id)
        .with_for_update()
        .first()
    )
    if not task:
        raise HTTPException(404, "Задача не найдена")
    if task.revision != revision:
        raise HTTPException(409, "Задача уже изменена. Обновите страницу.")
    if task.kind == "review" and state in ("sent", "rejected"):
        raise HTTPException(422, "Для сверки выберите результат проверки")
    if amount is not None and (
        task.kind != "payment"
        or not amount.is_finite()
        or amount < 0
        or amount >= 10**14
        or amount.as_tuple().exponent < -2
    ):
        raise HTTPException(422, "Проверьте сумму платежа")
    if task.kind == "payment":
        task.amount = amount
    if state == "rejected":
        db.query(AccountingProfile).filter_by(id=task.profile_id).update({"last_check": None})
    task.state = state
    task.revision += 1
    db.add(AccountingEvent(task_id=task.id, state=state, note=note, file_type=extension, content=content))
    db.commit()
    return {"revision": task.revision}


@router.get("/files/{event_id}")
def download(event_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    e = (
        db.query(AccountingEvent)
        .join(AccountingTask)
        .join(AccountingProfile)
        .filter(
            AccountingEvent.id == event_id, AccountingProfile.owner_id == user.id, AccountingEvent.file_type.isnot(None)
        )
        .first()
    )
    if not e:
        raise HTTPException(404, "Файл не найден")
    return Response(
        e.content,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="receipt-{e.id}.{e.file_type}"',
        },
    )


@router.get("/profiles/{profile_id}/turnover")
def turnover(profile_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    p = profile_for(db, user, profile_id)
    accounts = p.settings["accounts"]
    if not accounts:
        raise HTTPException(422, "Сначала укажите счета плательщика")
    tx = FinanceTransaction
    rows = (
        db.query(tx.account_id, tx.direction, func.count(tx.id), func.sum(tx.amount))
        .filter(
            tx.account_id.in_(accounts),
            tx.transfer_group_id.is_(None),
            tx.direction.in_([FinanceTransactionDirection.INCOME, FinanceTransactionDirection.EXPENSE]),
            tx.occurred_at >= datetime(p.year, 1, 1, tzinfo=IRK),
            tx.occurred_at < datetime(p.year + 1, 1, 1, tzinfo=IRK),
        )
        .group_by(tx.account_id, tx.direction)
        .all()
    )
    return [{"account_id": a, "direction": d, "count": n, "amount": round(total, 2)} for a, d, n, total in rows]


class Changeover(BaseModel):
    revision: int
    confirmed: bool
    start: date


@router.post("/profiles/{pid}/ausn-transition")
def transition(pid: int, data: Changeover, db: Session = Depends(get_db), user: User = Depends(owner)):
    from app.services import ausn_transition as change

    p = profile_for(db, user, pid, True)
    if not change.eligible(p) or data.start != date(p.year + 1, 1, 1):
        raise HTTPException(422, "Автопереход доступен с начала следующего года для ООО на УСН")
    if (
        p.revision != data.revision
        or db.query(AccountingProfile.id).filter_by(owner_id=user.id, inn=p.inn, year=data.start.year).first()
    ):
        raise HTTPException(409, "Обновите данные. Существующий профиль нового года не перезаписывается.")
    if data.confirmed and p.settings.get("plan_date") != data.start.isoformat():
        raise HTTPException(409, "Сначала сохраните плановую дату")
    t = db.query(AccountingTask).filter_by(profile_id=p.id, code="plan", active=True).with_for_update().one_or_none()
    if not t:
        raise HTTPException(409, "Проверьте план перехода в профиле")
    p.settings = dict(
        p.settings, plan_date=data.start.isoformat(), plan_sent=data.confirmed or p.settings.get("plan_sent", False)
    )
    p.revision += 1
    t.state = "confirmed" if data.confirmed else "open"
    t.revision += 1
    t.title = "Переход на АУСН 8% · " + data.start.isoformat()
    t.reason = "Проверьте право на режим, подачу уведомления и дату в кабинете ФНС. УСН за прошлый год сохраняется."
    db.add(
        AccountingEvent(
            task_id=t.id,
            state=t.state,
            note=change.note(data.start) if data.confirmed else f"План АУСН 8% с {data.start}. Автопереход выключен.",
        )
    )
    db.flush()
    new = change.activate(db, p, today())
    db.commit()
    return dict(id=new.id if new else None)


@router.post("/tasks/{tid}/enp-preview")
def preview_enp(
    tid: int, data: enp.Preview, response: Response, db: Session = Depends(get_db), user: User = Depends(owner)
):
    response.headers["Cache-Control"] = "no-store"
    return enp.prepare(db, user, tid, data)


@router.post("/tasks/{tid}/enp-confirm")
def confirm_enp(
    tid: int, data: enp.Approval, response: Response, db: Session = Depends(get_db), user: User = Depends(owner)
):
    response.headers["Cache-Control"] = "no-store"
    return enp.prepare(db, user, tid, data)


@router.get("/ens/extension")
def ens_extension(user: User = Depends(owner)):
    return Response(
        ens.archive(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=ens-local.zip", "Cache-Control": "no-store"},
    )


@router.post("/ens/observe")
def observe(data: ens.Observation, db: Session = Depends(get_db), user: User = Depends(owner)):
    return ens.store(db, user, data)
