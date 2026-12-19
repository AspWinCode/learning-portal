"""Upcoming expenses are budget reservations, never ledger entries."""

from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import db_transaction, get_db
from app.dependencies import require_finance_access, require_finance_manage
from app.models import (
    BudgetCommitment,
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
        id=row.id, target_id=row.target_id, article_id=row.article_id, article_name=row.article.name,
        title=row.title, due_date=row.due_date, amount=float(row.amount), transaction_id=row.transaction_id,
        status=state,
    )


def _get(db: Session, item_id: int, lock: bool = False) -> BudgetCommitment:
    query = db.query(BudgetCommitment).filter(BudgetCommitment.id == item_id)
    row = (query.with_for_update() if lock else query).first()
    if row is None:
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
        joinedload(BudgetCommitment.article), joinedload(BudgetCommitment.transaction),
    ).filter(
        BudgetCommitment.target_id == target_id,
        BudgetCommitment.due_date >= start, BudgetCommitment.due_date < end,
    ).order_by(BudgetCommitment.due_date, BudgetCommitment.id).all()
    return [_response(row) for row in rows]


@router.post("", status_code=201, response_model=BudgetCommitmentResponse, dependencies=[Depends(require_finance_manage)])
def create_commitment(payload: BudgetCommitmentCreate, db: Session = Depends(get_db)):
    with db_transaction(db):
        _validate(db, payload.target_id, payload)
        row = BudgetCommitment(target_id=payload.target_id)
        _assign(row, payload)
        db.add(row)
        db.flush()
        result = _response(row)
    return result


@router.put("/{item_id}", response_model=BudgetCommitmentResponse, dependencies=[Depends(require_finance_manage)])
def edit_commitment(item_id: int, payload: BudgetCommitmentData, db: Session = Depends(get_db)):
    with db_transaction(db):
        row = _get(db, item_id, lock=True)
        if row.transaction_id is not None:
            raise HTTPException(409, "Сначала отвяжите операцию журнала.")
        _validate(db, row.target_id, payload)
        _assign(row, payload)
        db.flush()
        db.refresh(row)
        result = _response(row)
    return result


@router.delete("/{item_id}", status_code=204, dependencies=[Depends(require_finance_manage)])
def delete_commitment(item_id: int, db: Session = Depends(get_db)):
    with db_transaction(db):
        row = _get(db, item_id, lock=True)
        if row.transaction_id is not None:
            raise HTTPException(409, "Сначала отвяжите операцию журнала.")
        db.delete(row)
    return Response(status_code=204)


@router.get("/{item_id}/candidates", response_model=list[BudgetCommitmentCandidate], dependencies=[Depends(require_finance_manage)])
def list_candidates(item_id: int, db: Session = Depends(get_db)):
    row = _get(db, item_id)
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
def link_payment(item_id: int, payload: BudgetCommitmentLink, db: Session = Depends(get_db)):
    try:
        with db_transaction(db):
            row = _get(db, item_id, lock=True)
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
            row.transaction_id = payload.transaction_id
            db.flush()
            db.refresh(row)
            result = _response(row)
    except IntegrityError:
        raise HTTPException(409, "Операция изменилась или уже связана с другим расходом.") from None
    return result
