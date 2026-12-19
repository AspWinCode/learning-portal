"""Upcoming expenses are budget reservations, never ledger entries."""

from calendar import monthrange
from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import db_transaction, get_db
from app.dependencies import require_finance_access, require_finance_manage
from app.models import (
    BudgetCommitment,
    BudgetRecurrence,
    FinanceArticle,
    FinanceArticleDirection,
    FinanceTarget,
    FinanceTransaction,
    FinanceTransactionDirection,
)
from app.schemas.finance import (
    BudgetCommitmentCandidate,
    BudgetCommitmentCreate,
    BudgetCommitmentData,
    BudgetCommitmentLink,
    BudgetCommitmentResponse,
    BudgetRecurrenceStop,
)

router = APIRouter(prefix="/budget/commitments")
MONTH_PATTERN = r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"


def _month(value: date) -> tuple[date, date]:
    if not 1000 <= value.year < 9999:
        raise HTTPException(422, "Выберите дату в допустимом диапазоне.")
    return value.replace(day=1), (
        date(value.year + 1, 1, 1) if value.month == 12 else date(value.year, value.month + 1, 1)
    )


def _utc(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _matches(row: BudgetCommitment, tx: FinanceTransaction | None) -> bool:
    if tx is None or tx.occurred_at is None or not row.article.is_active:
        return False
    tx_time = tx.occurred_at
    if tx_time.tzinfo is not None:
        tx_time = tx_time.astimezone(timezone.utc)
    start, end = _month(row.due_date)
    return (
        start <= tx_time.date() < end
        and tx.target_id == row.target_id
        and tx.article_id == row.article_id
        and row.article.direction == FinanceArticleDirection.EXPENSE
        and tx.direction == FinanceTransactionDirection.EXPENSE
        and tx.transfer_group_id is None
        and abs(Decimal(str(tx.amount))) == row.amount
    )


def _response(row: BudgetCommitment) -> BudgetCommitmentResponse:
    state = "pending"
    if row.transaction_id is not None:
        state = "paid" if _matches(row, row.transaction) else "review"
    return BudgetCommitmentResponse(
        id=row.id if row.id is not None else -row.recurrence_id, target_id=row.target_id, article_id=row.article_id, article_name=row.article.name,
        title=row.title, due_date=row.due_date, amount=float(row.amount), transaction_id=row.transaction_id,
        status=state, recurrence_id=row.recurrence_id,
        recurrence_ends_before=row.recurrence.ends_before if row.recurrence else None,
    )


def _occurrence(series: BudgetRecurrence, start: date) -> BudgetCommitment:
    # Preserve the selected day (31 → Feb 28/29 → Mar 31).
    day = min(series.starts_on.day, monthrange(start.year, start.month)[1])
    return BudgetCommitment(
        recurrence_id=series.id, recurrence=series, article=series.article,
        target_id=series.target_id, article_id=series.article_id,
        title=series.title, amount=series.amount, due_date=start.replace(day=day), skipped=False,
    )


def _stopped(row: BudgetCommitment) -> bool:
    return row.recurrence is not None and row.recurrence.ends_before is not None and row.due_date >= row.recurrence.ends_before


def _get(db: Session, item_id: int, lock: bool = False, period: str | None = None) -> BudgetCommitment:
    if item_id < 0:
        if period is None:
            raise HTTPException(422, "Для регулярного расхода укажите месяц.")
        start, end = _month(date.fromisoformat(f"{period}-01"))
        query = db.query(BudgetRecurrence).filter(BudgetRecurrence.id == -item_id)
        series = (query.with_for_update() if lock else query).first()
        if series is None or series.starts_on >= end or (
            series.ends_before is not None and series.ends_before <= start
        ):
            raise HTTPException(404, "Регулярный расход не запланирован на этот месяц.")
        row = _occurrence(series, start)
        existing = db.query(BudgetCommitment).filter(
            BudgetCommitment.recurrence_id == series.id, BudgetCommitment.due_date == row.due_date,
        )
        saved = (existing.with_for_update() if lock else existing).first()
        if saved is not None:
            if saved.skipped:
                raise HTTPException(404, "Расход пропущен в этом месяце.")
            return saved
        return row
    query = db.query(BudgetCommitment).filter(BudgetCommitment.id == item_id)
    row = (query.with_for_update() if lock else query).first()
    if row is None or row.skipped or (_stopped(row) and row.transaction_id is None):
        raise HTTPException(404, "Предстоящий расход не найден.")
    return row


def _validate(db: Session, target_id: int, payload: BudgetCommitmentData) -> None:
    _month(payload.due_date)
    if not db.query(FinanceTarget.id).filter(FinanceTarget.id == target_id, FinanceTarget.is_active.is_(True)).first():
        raise HTTPException(404, "Проект не найден.")
    if not db.query(FinanceArticle.id).filter(
        FinanceArticle.id == payload.article_id, FinanceArticle.target_id == target_id,
        FinanceArticle.direction == FinanceArticleDirection.EXPENSE, FinanceArticle.is_active.is_(True),
    ).first():
        raise HTTPException(422, "Выберите действующую статью расходов этого проекта.")


def _assign(row: BudgetCommitment, payload: BudgetCommitmentData) -> None:
    row.title = payload.title.strip()
    row.amount = payload.amount
    row.due_date = payload.due_date
    row.article_id = payload.article_id


@router.get("", response_model=list[BudgetCommitmentResponse], dependencies=[Depends(require_finance_access)])
def list_commitments(
    target_id: int = Query(gt=0), period: str = Query(pattern=MONTH_PATTERN), db: Session = Depends(get_db),
):
    start, end = _month(date.fromisoformat(f"{period}-01"))
    rows = db.query(BudgetCommitment).options(
        joinedload(BudgetCommitment.article), joinedload(BudgetCommitment.transaction), joinedload(BudgetCommitment.recurrence),
    ).filter(
        BudgetCommitment.target_id == target_id,
        BudgetCommitment.due_date >= start, BudgetCommitment.due_date < end,
    ).order_by(BudgetCommitment.due_date, BudgetCommitment.id).all()
    seen = {row.recurrence_id for row in rows if row.recurrence_id is not None}
    active = db.query(BudgetRecurrence).options(joinedload(BudgetRecurrence.article)).filter(
        BudgetRecurrence.target_id == target_id, BudgetRecurrence.starts_on < end,
        or_(BudgetRecurrence.ends_before.is_(None), BudgetRecurrence.ends_before > start),
    ).all()
    result = [
        _response(row) for row in rows if not row.skipped and (not _stopped(row) or row.transaction_id is not None)
    ]
    result.extend(_response(_occurrence(series, start)) for series in active if series.id not in seen)
    return sorted(result, key=lambda row: (row.due_date, row.id))


@router.post("", status_code=201, response_model=BudgetCommitmentResponse, dependencies=[Depends(require_finance_manage)])
def create_commitment(payload: BudgetCommitmentCreate, db: Session = Depends(get_db)):
    with db_transaction(db):
        _validate(db, payload.target_id, payload)
        if payload.repeat_monthly:
            series = BudgetRecurrence(
                target_id=payload.target_id, article_id=payload.article_id, title=payload.title.strip(),
                starts_on=payload.due_date, amount=payload.amount,
            )
            db.add(series)
            db.flush()
            result = _response(_occurrence(series, payload.due_date.replace(day=1)))
        else:
            row = BudgetCommitment(target_id=payload.target_id)
            _assign(row, payload)
            db.add(row)
            db.flush()
            result = _response(row)
    return result


@router.put("/recurring/{series_id}/stop", status_code=204, dependencies=[Depends(require_finance_manage)])
def stop_recurrence(series_id: int, payload: BudgetRecurrenceStop, db: Session = Depends(get_db)):
    start, _ = _month(date.fromisoformat(f"{payload.from_period}-01"))
    with db_transaction(db):
        series = db.query(BudgetRecurrence).filter(BudgetRecurrence.id == series_id).with_for_update().first()
        if series is None:
            raise HTTPException(404, "Правило повтора не найдено.")
        if start < datetime.now(timezone.utc).date().replace(day=1) or start < series.starts_on.replace(day=1):
            raise HTTPException(422, "Повтор можно остановить только с текущего или будущего месяца.")
        if series.ends_before is None or start < series.ends_before:
            series.ends_before = start
    return Response(status_code=204)


@router.put("/{item_id}", response_model=BudgetCommitmentResponse, dependencies=[Depends(require_finance_manage)])
def edit_commitment(item_id: int, payload: BudgetCommitmentData, db: Session = Depends(get_db)):
    with db_transaction(db):
        if item_id < 0:
            raise HTTPException(409, "Регулярный расход меняется отдельным правилом.")
        row = _get(db, item_id, lock=True)
        if row.recurrence_id is not None:
            raise HTTPException(409, "Регулярный расход меняется отдельным правилом.")
        if row.transaction_id is not None:
            raise HTTPException(409, "Сначала отвяжите операцию журнала.")
        _validate(db, row.target_id, payload)
        _assign(row, payload)
        db.flush()
        db.refresh(row)
        result = _response(row)
    return result


@router.delete("/{item_id}", status_code=204, dependencies=[Depends(require_finance_manage)])
def delete_commitment(
    item_id: int, period: str | None = Query(None, pattern=MONTH_PATTERN), db: Session = Depends(get_db),
):
    with db_transaction(db):
        row = _get(db, item_id, lock=True, period=period)
        if row.transaction_id is not None:
            raise HTTPException(409, "Сначала отвяжите операцию журнала.")
        if row.recurrence_id is not None:
            row.skipped = True
            db.add(row)
        else:
            db.delete(row)
    return Response(status_code=204)


@router.get("/{item_id}/candidates", response_model=list[BudgetCommitmentCandidate], dependencies=[Depends(require_finance_manage)])
def list_candidates(
    item_id: int, period: str | None = Query(None, pattern=MONTH_PATTERN), db: Session = Depends(get_db),
):
    row = _get(db, item_id, period=period)
    if row.transaction_id is not None or not row.article.is_active:
        return []
    start, end = _month(row.due_date)
    used = select(BudgetCommitment.transaction_id).where(BudgetCommitment.transaction_id.is_not(None))
    options = db.query(FinanceTransaction).filter(
        FinanceTransaction.target_id == row.target_id, FinanceTransaction.article_id == row.article_id,
        FinanceTransaction.direction == FinanceTransactionDirection.EXPENSE,
        FinanceTransaction.transfer_group_id.is_(None),
        FinanceTransaction.occurred_at >= _utc(start), FinanceTransaction.occurred_at < _utc(end),
        func.abs(FinanceTransaction.amount) == float(row.amount), FinanceTransaction.id.not_in(used),
    ).order_by(FinanceTransaction.occurred_at.desc(), FinanceTransaction.id.desc()).limit(50).all()
    return [
        BudgetCommitmentCandidate(
            id=tx.id, occurred_on=(tx.occurred_at.astimezone(timezone.utc) if tx.occurred_at.tzinfo else tx.occurred_at).date(),
            description=(tx.counterparty_name or tx.description_raw or "Расход")[:120], amount=abs(tx.amount),
        )
        for tx in options if _matches(row, tx)
    ]


@router.put("/{item_id}/payment", response_model=BudgetCommitmentResponse, dependencies=[Depends(require_finance_manage)])
def link_payment(
    item_id: int, payload: BudgetCommitmentLink, period: str | None = Query(None, pattern=MONTH_PATTERN),
    db: Session = Depends(get_db),
):
    try:
        with db_transaction(db):
            row = _get(db, item_id, lock=True, period=period)
            if payload.transaction_id is not None:
                if row.transaction_id is not None and row.transaction_id != payload.transaction_id:
                    raise HTTPException(409, "Сначала отвяжите операцию журнала.")
                tx = db.query(FinanceTransaction).filter(
                    FinanceTransaction.id == payload.transaction_id,
                ).with_for_update().first()
                if tx is None or not _matches(row, tx):
                    raise HTTPException(409, "Операция не совпадает с проектом, статьёй, суммой или месяцем.")
                other = db.query(BudgetCommitment.id).filter(
                    BudgetCommitment.transaction_id == tx.id, BudgetCommitment.id != row.id,
                ).first()
                if other is not None:
                    raise HTTPException(409, "Эта операция уже связана с другим расходом.")
            if row.id is None:
                if payload.transaction_id is None:
                    return _response(row)
                db.add(row)
            row.transaction_id = payload.transaction_id
            db.flush()
            db.refresh(row)
            result = _response(row)
    except IntegrityError:
        raise HTTPException(409, "Операция изменилась или уже связана с другим расходом.") from None
    return result
