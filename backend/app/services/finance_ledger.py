from __future__ import annotations

import hashlib
import re
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models import (
    BankTransaction,
    BankTransactionStatus,
    FinanceAccount,
    FinanceRecognitionRule,
    FinanceTarget,
    FinanceTransaction,
    FinanceTransactionDirection,
    FinanceTransactionStatus,
    LegoPayment,
    StudentAccountTransaction,
)
from app.services.bank_identity import has_client_identity


def journal_page(db, query, limit: int):
    # Some payments only carry the applied flag in bank_transactions.
    linked = or_(
        db.query(BankTransaction.id).filter(
            BankTransaction.operation_id == FinanceTransaction.bank_operation_id,
            BankTransaction.status == BankTransactionStatus.APPLIED.value,
        ).exists(),
        db.query(StudentAccountTransaction.id).filter(
            StudentAccountTransaction.finance_transaction_id == FinanceTransaction.id
        ).exists(),
        db.query(LegoPayment.id).filter(LegoPayment.finance_transaction_id == FinanceTransaction.id).exists(),
    )
    return journal_rows(query.add_columns(linked).yield_per(500), limit)


def journal_rows(rows, limit: int):
    # Filter before counting the page. Keep applied entries for the audit trail.
    result = []
    for tx, linked in rows:
        if (
            not linked
            and tx.bank_source == "tochka"
            and tx.direction == FinanceTransactionDirection.INCOME
            and tx.status != FinanceTransactionStatus.APPLIED
            and not has_client_identity(tx.counterparty_name, tx.counterparty_phone)
        ):
            continue
        result.append(tx)
        if len(result) >= limit:
            break
    return result


def _get_finance_account_id(db: Session, code: str) -> Optional[int]:
    acc = db.query(FinanceAccount.id).filter(FinanceAccount.code == code).first()
    return acc[0] if acc else None


def _get_target_id(db: Session, code: str) -> Optional[int]:
    tgt = db.query(FinanceTarget.id).filter(FinanceTarget.code == code).first()
    return tgt[0] if tgt else None


_GENERIC_BANK_NAMES = ("банк точка", "bank tochka")


def _is_generic_counterparty(name: Optional[str]) -> bool:
    if not name:
        return True
    n = name.lower().replace('"', "").replace("'", "").strip()
    return any(p in n for p in _GENERIC_BANK_NAMES)


def _make_dedup_hash(bank_source: str, payment_date: Optional[str], amount: float, payer_name: Optional[str], payer_phone: Optional[str]) -> str:
    seed = f"{bank_source}|{payment_date or ''}|{amount}|{(payer_name or '').strip()}|{(payer_phone or '').strip()}"
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()


def _make_operation_dedup_hash(bank_source: str, operation_id: str) -> str:
    return hashlib.sha1(f"{bank_source}|operation|{operation_id}".encode("utf-8")).hexdigest()


_BANK_LEDGER_SOURCES = ("tochka", "import_xlsx", "import_xlsx_v2", "import_csv")
_CANONICAL_BANK_LEDGER_SOURCES = ("tochka", "import_xlsx")


def find_cross_source_ledger_duplicate(
    db: Session,
    *,
    payment_date: str,
    amount: float,
    is_expense: bool,
    counterparty: Optional[str],
    purpose: Optional[str],
    bank_source: str,
) -> Optional[FinanceTransaction]:
    """Ищет уже существующую банковскую запись журнала из ДРУГОГО канала, которая является
    той же операцией: Точка по API, импорт выписки, CSV/XLSX.

    Тот же источник не считается дублем: две строки одного файла с одинаковыми полями
    остаются двумя операциями. Неоднозначность (2+ кандидата) — не склеиваем.
    """
    from datetime import date as _date
    from types import SimpleNamespace

    from app.services.bank_identity import IncomingBankOperation, pick_semantic_match

    if not payment_date or not amount:
        return None
    try:
        day = _date.fromisoformat(payment_date[:10])
    except ValueError:
        return None

    rows = (
        db.query(FinanceTransaction)
        .filter(
            func.date(FinanceTransaction.occurred_at) == day.isoformat(),
            func.abs(FinanceTransaction.amount) == abs(float(amount)),
            FinanceTransaction.bank_source.in_(_BANK_LEDGER_SOURCES),
        )
        .order_by(FinanceTransaction.id.asc())
        .all()
    )
    if not rows:
        return None

    adapters = {
        row.id: SimpleNamespace(
            id=row.id,
            payment_date=day.isoformat(),
            amount=row.amount,
            is_expense=row.direction == FinanceTransactionDirection.EXPENSE,
            payer_name=row.counterparty_name or "",
            payer_phone=row.counterparty_phone or "",
            purpose=row.description_raw or "",
            bank_source=row.bank_source,
        )
        for row in rows
    }
    incoming = IncomingBankOperation(
        source=bank_source,
        external_id="",
        canonical_date=day.isoformat(),
        amount=abs(float(amount)),
        is_expense=is_expense,
        payer_name=(counterparty or "").strip(),
        purpose=(purpose or "").strip(),
    )
    picked, _strategy = pick_semantic_match(
        list(adapters.values()),
        incoming,
        lambda c: {c.bank_source},
    )
    if picked is None:
        return None
    return next(row for row in rows if row.id == picked.id)


def apply_recognition_rules(db: Session, tx: FinanceTransaction) -> None:
    """
    Применяет активные правила авто-классификации к транзакции журнала.
    Не перетирает уже выставленные вручную target/article и не трогает не-new статусы.
    """
    if tx.status != FinanceTransactionStatus.NEW:
        return

    text = f"{(tx.counterparty_name or '').strip()} {(tx.description_raw or '').strip()}".strip()
    if not text:
        return

    rules = (
        db.query(FinanceRecognitionRule)
        .filter(FinanceRecognitionRule.is_active.is_(True))
        .order_by(FinanceRecognitionRule.priority.desc())
        .all()
    )

    for rule in rules:
        pattern = (rule.pattern or "").strip()
        if not pattern:
            continue

        match_type = getattr(rule.match_type, "value", rule.match_type)
        matched = False
        if match_type == "contains":
            matched = pattern.lower() in text.lower()
        elif match_type == "equals":
            matched = text.lower() == pattern.lower()
        elif match_type == "regex":
            try:
                matched = bool(re.search(pattern, text))
            except re.error:
                matched = False

        if not matched:
            continue

        # Применяем правило: заполняем только отсутствующие поля
        if rule.target_id and not tx.target_id:
            tx.target_id = rule.target_id
        if rule.article_id and not tx.article_id:
            tx.article_id = rule.article_id
        if rule.direction_override:
            tx.direction = rule.direction_override

        if tx.status == FinanceTransactionStatus.NEW:
            tx.status = FinanceTransactionStatus.CLASSIFIED
        # Останавливаемся на первом сработавшем по убыванию priority
        break


def ensure_finance_transaction_for_bank_transaction(
    db: Session,
    bank_tx: BankTransaction,
    bank_source: str,
) -> FinanceTransaction:
    """
    Создаёт или обновляет запись в finance_transactions для операции из bank_transactions.
    Используется при авто‑импорте и ручном импорте выписки.
    """
    operation_id = (bank_tx.operation_id or "").strip()
    amount = float(bank_tx.amount or 0)
    dedup_hash = _make_dedup_hash(
        bank_source,
        bank_tx.payment_date,
        amount,
        bank_tx.payer_name,
        bank_tx.payer_phone,
    )
    if operation_id:
        dedup_hash = _make_operation_dedup_hash(bank_source, operation_id)
        identity_conditions = [FinanceTransaction.bank_operation_id == operation_id]
    else:
        identity_conditions = [FinanceTransaction.dedup_hash == dedup_hash]

    # The bank import has already resolved its canonical BankTransaction. Its
    # globally unique operation_id identifies the same operation across these
    # two writers; direct ledger CSV/XLSX imports do not share that contract.
    canonical = bool(operation_id and bank_source in _CANONICAL_BANK_LEDGER_SOURCES)
    if canonical and isinstance(bank_tx, BankTransaction) and bank_tx.id is not None:
        # Serialize first writes for the same canonical row. A source-scoped
        # UNIQUE constraint alone cannot stop two concurrent writers using
        # different source labels.
        db.query(BankTransaction.id).filter(BankTransaction.id == bank_tx.id).with_for_update().first()

    sources = _CANONICAL_BANK_LEDGER_SOURCES if canonical else (bank_source,)
    candidates = [
        pending for pending in getattr(db, "new", ())
        if isinstance(pending, FinanceTransaction)
        and pending.bank_source in sources
        and (
            pending.bank_operation_id == operation_id if operation_id
            else pending.dedup_hash == dedup_hash
        )
    ]
    existing = next((row for row in candidates if row.bank_source == bank_source), None)
    if existing is None:
        # Prefer an exact-source historical row if there were already two
        # rows. No cleanup or reconciliation of old duplicates happens here.
        existing = (
            db.query(FinanceTransaction)
            .filter(
                FinanceTransaction.bank_source.in_(sources),
                or_(*identity_conditions),
            )
            .order_by((FinanceTransaction.bank_source == bank_source).desc(), FinanceTransaction.id.asc())
            .first()
        )
    if existing is None and candidates:
        existing = candidates[0]

    bank_status = (bank_tx.status or "").lower()
    is_expense = amount < 0 or bank_status == BankTransactionStatus.EXPENSE.value
    direction = FinanceTransactionDirection.EXPENSE if is_expense else FinanceTransactionDirection.INCOME

    if bank_status == BankTransactionStatus.APPLIED.value:
        tx_status = FinanceTransactionStatus.APPLIED
    elif bank_status in (
        BankTransactionStatus.EXPENSE.value,
        BankTransactionStatus.NO_MATCH.value,
        BankTransactionStatus.AMBIGUOUS.value,
    ):
        tx_status = FinanceTransactionStatus.CLASSIFIED
    else:
        tx_status = FinanceTransactionStatus.NEW

    if existing:
        cross_source = canonical and existing.bank_source in sources and existing.bank_source != bank_source
        # Do not replace finalized journal fields or a known student when
        # another feed supplies less information, and keep source provenance.
        if not cross_source and existing.status != FinanceTransactionStatus.APPLIED:
            existing.amount = amount
            existing.direction = direction
        incoming_name = (bank_tx.payer_name or "").strip() or None
        incoming_phone = (bank_tx.payer_phone or "").strip() or None
        if not (existing.counterparty_name and not _is_generic_counterparty(existing.counterparty_name) and _is_generic_counterparty(incoming_name)):
            existing.counterparty_name = incoming_name
        if incoming_phone or not existing.counterparty_phone:
            existing.counterparty_phone = incoming_phone
        if operation_id and not existing.bank_operation_id:
            existing.bank_operation_id = operation_id
        if not cross_source:
            existing.dedup_hash = dedup_hash
        if bank_tx.student_id and not existing.student_id:
            existing.student_id = bank_tx.student_id
        if existing.status == FinanceTransactionStatus.NEW and tx_status != FinanceTransactionStatus.NEW:
            existing.status = tx_status
        apply_recognition_rules(db, existing)
        return existing

    account_id: Optional[int] = None
    if bank_source == "tochka":
        account_id = _get_finance_account_id(db, "tochka_ip")

    target_id: Optional[int] = None
    if bank_tx.student_id:
        target_id = _get_target_id(db, "academy")

    tx = FinanceTransaction(
        occurred_at=bank_tx.payment_date,  # строка YYYY-MM-DD; PostgreSQL приведёт к timestamp
        amount=amount,
        direction=direction,
        account_id=account_id,
        counterparty_name=(bank_tx.payer_name or "").strip() or None,
        counterparty_phone=(bank_tx.payer_phone or "").strip() or None,
        description_raw=None,
        bank_source=bank_source,
        bank_operation_id=operation_id or None,
        dedup_hash=dedup_hash,
        target_id=target_id,
        student_id=bank_tx.student_id,
        status=tx_status,
    )
    db.add(tx)
    # Авто-классификация по правилам для новых транзакций
    apply_recognition_rules(db, tx)
    return tx

