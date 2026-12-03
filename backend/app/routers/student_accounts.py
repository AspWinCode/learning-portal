"""Student accounts: top-ups and lesson deductions."""

from datetime import date, datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app import auth
from app.database import db_transaction, get_db
from app.models import (
    FinanceAccount,
    FinanceTransaction,
    FinanceTransactionDirection,
    FinanceTransactionStatus,
    Group,
    GroupStudent,
    LessonAttendance,
    DiscountType,
    Student,
    StudentAccount,
    StudentAccountTransaction,
    StudentAccountTransactionKind,
    StudentCard,
    StudentStatus,
    User,
    UserRole,
)
from app.routers.action_log import log_action
from app.services.student_account_payment import resolve_payment_format
from app.services.student_account_finance import reconcile_student_account_balance
from app.schemas.students import (
    StudentAccountDeductRequest,
    StudentAccountDiscountRecalculateRequest,
    StudentAccountPaymentRequest,
    StudentAccountResponse,
    StudentAccountTransactionResponse,
    StudentAccountTransactionUpdate,
    StudentAccountUpdate,
)
from app.services.student_activity import log_student_activity

router = APIRouter()

# Начало текущего учебного периода отображения: история операций (платежи/списания)
# до этой даты по умолчанию скрыта в карточке ученика — летние/старые записи путали
# при сверке текущих оплат и посещений. Данные в БД не удаляются, только фильтр показа
# (см. GET /{account_id}/transactions, параметр show_all=true показывает всё).
HISTORY_VISIBLE_FROM = date(2026, 9, 1)


def _normalize_discount(discount_type: str, discount_value: float) -> tuple[str, float, DiscountType]:
    normalized_type = (discount_type or "none").strip().lower()
    if normalized_type not in {"none", "amount", "percent"}:
        raise HTTPException(status_code=400, detail="Invalid discount type")
    normalized_value = float(discount_value or 0.0)
    if normalized_value < 0:
        raise HTTPException(status_code=400, detail="Discount cannot be negative")
    if normalized_type == "percent" and normalized_value > 100:
        raise HTTPException(status_code=400, detail="Discount percent cannot be greater than 100")
    if normalized_type == "none":
        normalized_value = 0.0
    return normalized_type, normalized_value, DiscountType(normalized_type)


def _get_or_create_student_card(db: Session, student: Student) -> StudentCard:
    card = db.query(StudentCard).filter(StudentCard.student_id == student.id).first()
    if card:
        return card
    card = StudentCard(student_id=student.id, student_full_name=student.full_name)
    db.add(card)
    db.flush()
    return card


def _apply_student_discount(
    db: Session,
    student: Student,
    discount_type: DiscountType,
    discount_value: float,
    discount_valid_until: date | None = None,
) -> StudentCard:
    normalized_valid_until = discount_valid_until if discount_type != DiscountType.NONE else None
    student.discount_type = discount_type
    student.discount_value = discount_value
    student.discount_valid_until = normalized_valid_until
    card = _get_or_create_student_card(db, student)
    card.discount_type = discount_type
    card.discount_value = discount_value
    card.discount_valid_until = normalized_valid_until
    return card


def _recalculate_current_period_lesson_deductions(db: Session, account: StudentAccount, period_start: date) -> None:
    student = db.query(Student).filter(Student.id == account.student_id).first()
    if not student:
        return
    abonement = getattr(student, "abonement", None)
    if not abonement and student.abonement_id:
        from app.models import Abonement

        abonement = db.query(Abonement).filter(Abonement.id == student.abonement_id).first()
    if not abonement or not getattr(abonement, "price", None):
        return

    from app.services.pricing import student_abonement_price, lesson_duration_hours

    full_price = student_abonement_price(student, abonement)
    price_per_unit = full_price / 8
    rows = (
        db.query(StudentAccountTransaction, LessonAttendance)
        .join(LessonAttendance, LessonAttendance.id == StudentAccountTransaction.lesson_attendance_id)
        .filter(
            StudentAccountTransaction.account_id == account.id,
            StudentAccountTransaction.kind == StudentAccountTransactionKind.LESSON_DEDUCTION,
            LessonAttendance.lesson_date >= period_start,
        )
        .all()
    )
    for tx, attendance in rows:
        group = attendance.group
        is_individual = bool(group) and (getattr(group, "lesson_format", None) or "group").strip().lower() == "individual"
        if is_individual:
            duration_hours = lesson_duration_hours(attendance.lesson_start_time, attendance.lesson_end_time)
            new_amount = -round(full_price * duration_hours, 2)
        else:
            units = float(getattr(attendance, "base_units_applied", None) or 1)
            new_amount = -round(price_per_unit * units, 2)
        old_amount = float(tx.amount or 0.0)
        if round(old_amount, 2) == new_amount:
            continue
        tx.amount = new_amount
        account.balance += new_amount - old_amount


def _student_accounts_effective_role(user: User) -> UserRole:
    return auth.resolve_effective_role(user)


def _can_access_student(db: Session, user: User, student_id: int) -> bool:
    effective_role = _student_accounts_effective_role(user)
    if effective_role in (UserRole.ADMIN, UserRole.OWNER, UserRole.SALES):
        return True
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        return False
    if effective_role == UserRole.PARENT:
        return student.parent_id == user.id and student.status == StudentStatus.ACTIVE
    if effective_role == UserRole.TRAINER:
        return (
            db.query(GroupStudent)
            .join(Group)
            .filter(
                GroupStudent.student_id == student_id,
                GroupStudent.left_at.is_(None),
                Group.trainer_id == user.id,
            )
            .first()
            is not None
        )
    return False


def _get_account_and_check(db: Session, account_id: int, current_user: User) -> StudentAccount:
    account = db.query(StudentAccount).filter(StudentAccount.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Счет не найден")
    if not _can_access_student(db, current_user, account.student_id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    reconcile_student_account_balance(db, account)
    return account


@router.get("/{account_id}", response_model=StudentAccountResponse)
async def get_student_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    auth.ensure_permission(current_user, "student_accounts.access")
    account = (
        db.query(StudentAccount)
        .options(selectinload(StudentAccount.transactions))
        .filter(StudentAccount.id == account_id)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Счет не найден")
    if not _can_access_student(db, current_user, account.student_id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    if reconcile_student_account_balance(db, account):
        db.commit()
        db.refresh(account)
    return account


@router.patch("/{account_id}", response_model=StudentAccountResponse)
async def update_student_account(
    account_id: int,
    payload: StudentAccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.require_permission("student_accounts.manage")),
):
    account = _get_account_and_check(db, account_id, current_user)
    if payload.name is not None:
        name = (payload.name or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Название счета не может быть пустым")
        account.name = name
    with db_transaction(db):
        pass
    db.refresh(account)
    return account


@router.post("/{account_id}/payment", response_model=StudentAccountResponse)
async def add_payment(
    account_id: int,
    payload: StudentAccountPaymentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Пополнение счета (оплата)."""
    account = _get_account_and_check(db, account_id, current_user)
    auth.ensure_permission(current_user, "student_accounts.payment")

    student = db.query(Student).filter(Student.id == account.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    amount = float(payload.amount)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Сумма пополнения должна быть больше 0")

    discount_type, discount_value, discount_enum = _normalize_discount(payload.discount_type, payload.discount_value)
    apply_personal_discount = bool(payload.apply_personal_discount)
    payment_date = payload.payment_date or date.today()
    payment_datetime = datetime.combine(payment_date, datetime.min.time(), tzinfo=timezone.utc)

    finance_account = None
    if payload.finance_account_id is not None:
        finance_account = (
            db.query(FinanceAccount)
            .filter(FinanceAccount.id == payload.finance_account_id, FinanceAccount.is_active.is_(True))
            .first()
        )
        if not finance_account:
            raise HTTPException(status_code=400, detail="Finance account not found or inactive")

    tx = StudentAccountTransaction(
        account_id=account_id,
        amount=amount,
        kind=StudentAccountTransactionKind.PAYMENT,
        finance_account_id=payload.finance_account_id,
        discount_type=discount_type,
        discount_value=discount_value,
        created_at=payment_datetime,
        note=payload.note,
        payment_format=resolve_payment_format(student),
    )
    finance_tx = None
    if finance_account:
        finance_tx = FinanceTransaction(
            occurred_at=payment_datetime,
            amount=amount,
            direction=FinanceTransactionDirection.INCOME,
            account_id=finance_account.id,
            counterparty_name=account.student.full_name if account.student else None,
            description_raw=payload.note or f"Student account payment: {account.name}",
            bank_source="student_account",
            student_id=account.student_id,
            status=FinanceTransactionStatus.CLASSIFIED,
        )

    with db_transaction(db):
        if finance_tx:
            db.add(finance_tx)
            db.flush()
            tx.finance_transaction_id = finance_tx.id
        db.add(tx)
        account.balance += amount
        if apply_personal_discount:
            student = db.query(Student).filter(Student.id == account.student_id).first()
            if student:
                _apply_student_discount(db, student, discount_enum, discount_value, payload.discount_valid_until)
        from app.services.student_card_period import update_card_payment_dates

        update_card_payment_dates(db, account.student_id, payment_date)
        if apply_personal_discount:
            _recalculate_current_period_lesson_deductions(db, account, payment_date)
        log_student_activity(
            db,
            student_id=account.student_id,
            activity_type="payment_received",
            title="Получена оплата",
            description=f"Сумма: {amount} ₽",
            created_by=current_user.id,
            payload_json={
                "account_id": account.id,
                "amount": amount,
                "payment_date": payment_date.isoformat(),
                "note": payload.note,
                "finance_account_id": payload.finance_account_id,
                "finance_transaction_id": tx.finance_transaction_id,
                "discount_type": discount_type,
                "discount_value": discount_value,
                "apply_personal_discount": apply_personal_discount,
            },
        )

    db.refresh(account)
    log_action(
        db,
        current_user.id,
        "student_account_payment",
        "student_account",
        account_id,
        {
            "amount": amount,
            "payment_date": payment_date.isoformat(),
            "finance_account_id": payload.finance_account_id,
            "finance_transaction_id": tx.finance_transaction_id,
            "discount_type": discount_type,
            "discount_value": discount_value,
            "apply_personal_discount": apply_personal_discount,
        },
    )
    return account


@router.post("/{account_id}/personal-discount", response_model=StudentAccountResponse)
async def apply_personal_discount_and_recalculate(
    account_id: int,
    payload: StudentAccountDiscountRecalculateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.require_permission("student_accounts.manage")),
):
    account = _get_account_and_check(db, account_id, current_user)
    student = db.query(Student).filter(Student.id == account.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    discount_type, discount_value, discount_enum = _normalize_discount(payload.discount_type, payload.discount_value)
    card = db.query(StudentCard).filter(StudentCard.student_id == student.id).first()
    period_start = payload.period_start or (card.learning_period_start if card and card.learning_period_start else date.today())

    with db_transaction(db):
        _apply_student_discount(db, student, discount_enum, discount_value, payload.discount_valid_until)
        _recalculate_current_period_lesson_deductions(db, account, period_start)

    db.refresh(account)
    log_action(
        db,
        current_user.id,
        "student_account_discount_recalculate",
        "student_account",
        account_id,
        {
            "discount_type": discount_type,
            "discount_value": discount_value,
            "period_start": period_start.isoformat(),
        },
    )
    return account


@router.post("/{account_id}/deduct", response_model=StudentAccountResponse)
async def deduct_lesson(
    account_id: int,
    payload: StudentAccountDeductRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Списание за занятие."""
    account = _get_account_and_check(db, account_id, current_user)
    auth.ensure_permission(current_user, "student_accounts.manage")

    amount = float(payload.amount)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Сумма списания должна быть больше 0")

    tx = StudentAccountTransaction(
        account_id=account_id,
        amount=-amount,
        kind=StudentAccountTransactionKind.LESSON_DEDUCTION,
        note=payload.note,
        lesson_attendance_id=payload.lesson_attendance_id,
    )

    with db_transaction(db):
        db.add(tx)
        account.balance -= amount

    db.refresh(account)
    log_action(db, current_user.id, "student_account_deduct", "student_account", account_id, {"amount": amount})
    return account


@router.get("/{account_id}/transactions", response_model=List[StudentAccountTransactionResponse])
async def list_account_transactions(
    account_id: int,
    show_all: bool = Query(False, description="Показать всю историю, включая записи до HISTORY_VISIBLE_FROM"),
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    auth.ensure_permission(current_user, "student_accounts.access")
    account = _get_account_and_check(db, account_id, current_user)
    if show_all:
        return account.transactions
    return [
        t for t in account.transactions
        if t.created_at is not None and t.created_at.date() >= HISTORY_VISIBLE_FROM
    ]


@router.patch("/{account_id}/transactions/{transaction_id}", response_model=StudentAccountResponse)
async def update_account_transaction(
    account_id: int,
    transaction_id: int,
    payload: StudentAccountTransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.require_permission("student_accounts.manage")),
):
    """Correct a lesson deduction without recreating the historical operation."""
    account = _get_account_and_check(db, account_id, current_user)
    tx = (
        db.query(StudentAccountTransaction)
        .filter(
            StudentAccountTransaction.id == transaction_id,
            StudentAccountTransaction.account_id == account_id,
        )
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    if tx.kind not in {
        StudentAccountTransactionKind.LESSON_DEDUCTION,
        StudentAccountTransactionKind.EXTRA_LESSON_DEDUCTION,
    }:
        raise HTTPException(status_code=400, detail="Изменять можно только списания за занятия")

    old_amount = float(tx.amount or 0.0)
    new_amount = -round(float(payload.amount), 2)
    with db_transaction(db):
        tx.amount = new_amount
        account.balance += new_amount - old_amount
        reconcile_student_account_balance(db, account)

    db.refresh(account)
    log_action(
        db,
        current_user.id,
        "student_account_transaction_update",
        "student_account",
        account_id,
        {"transaction_id": transaction_id, "old_amount": old_amount, "new_amount": new_amount},
    )
    return account


@router.delete("/{account_id}/transactions/{transaction_id}", response_model=StudentAccountResponse)
async def delete_account_transaction(
    account_id: int,
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.require_permission("student_accounts.manage")),
):
    """Удалить операцию по счёту ученика."""
    account = _get_account_and_check(db, account_id, current_user)
    tx = (
        db.query(StudentAccountTransaction)
        .filter(
            StudentAccountTransaction.id == transaction_id,
            StudentAccountTransaction.account_id == account_id,
        )
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Операция не найдена")

    kind = tx.kind
    finance_transaction_id = tx.finance_transaction_id
    with db_transaction(db):
        account.balance -= float(tx.amount or 0.0)
        if finance_transaction_id:
            finance_tx = db.query(FinanceTransaction).filter(FinanceTransaction.id == finance_transaction_id).first()
            if finance_tx:
                db.delete(finance_tx)
        db.delete(tx)

        if kind == StudentAccountTransactionKind.PAYMENT:
            from app.services.student_card_period import update_card_payment_dates

            update_card_payment_dates(db, account.student_id, date.today())

    db.refresh(account)
    log_action(
        db,
        current_user.id,
        "student_account_transaction_delete",
        "student_account",
        account_id,
        {"transaction_id": transaction_id, "kind": kind.value},
    )
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.require_permission("student_accounts.manage")),
):
    """Удалить счёт ученика, если по нему нет операций."""
    account = db.query(StudentAccount).filter(StudentAccount.id == account_id).first()
    if not account:
        raise HTTPException(status_code=404, detail="Счет не найден")
    if account.transactions:
        raise HTTPException(status_code=400, detail="Нельзя удалить счет с операциями")
    if not _can_access_student(db, current_user, account.student_id):
        raise HTTPException(status_code=403, detail="Not enough permissions")

    with db_transaction(db):
        db.delete(account)

    log_action(db, current_user.id, "delete", "student_account", account_id, {})
    return None
