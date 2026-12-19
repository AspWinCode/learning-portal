"""Conservative, read-only suggestions for a transaction the user is reviewing."""
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy.orm import Session, aliased

from app.models import (
    BankTransaction, BankTransactionStatus, FinanceAccount, FinanceAccountOwnerScope,
    FinanceArticle, FinanceArticleDirection, FinanceTarget, FinanceTransaction,
    FinanceTransactionDirection, FinanceTransactionStatus, Student, StudentAccountTransaction,
    StudentCard, StudentStatus, User,
)
from app.schemas.finance import FinanceReviewChoice, FinanceReviewSuggestion
from app.services.bank_identity import has_client_identity, has_payer_phone, normalize_payer_name
from app.services.payment_warnings import payment_warnings
from app.utils.phone import normalize_phone

CANONICAL_BANK_SOURCES = {"tochka", "import_xlsx"}
BANK_SOURCES = CANONICAL_BANK_SOURCES | {"import_xlsx_v2", "import_csv"}
STUDENT_BANK_STATUSES = {BankTransactionStatus.NEW.value, BankTransactionStatus.NO_MATCH.value}
REFUND_OR_TRANSFER = re.compile(r"возврат|возмещени|между своими|собственн\w* средств|перевод между", re.IGNORECASE)
CLOUD_KASSIR = re.compile(r"\bcloud\s*kassir\b|\bклауд\s*кассир\b", re.IGNORECASE)
TOCHKA = re.compile(r"\bточк[аи]\b|\btochka\b", re.IGNORECASE)
FEE = re.compile(r"комисси|эквайринг|услуг\w* банка|обслуживани\w* сч[её]та", re.IGNORECASE)


@dataclass(frozen=True)
class ReviewStudent:
    id: int
    name: str
    eligible: bool
    phones: tuple[str | None, ...]
    names: tuple[str | None, ...]


def _choice(kind, reason, **kwargs):
    return FinanceReviewSuggestion(kind=kind, reason=reason, **kwargs)


def _identity_name(value):
    return normalize_payer_name(value).replace("ё", "е") if has_client_identity(value, None) else ""


def _identity_phone(value):
    return normalize_phone(value) if has_payer_phone(value) else ""


def match_review_student(
    students: Iterable[ReviewStudent], payer_phone: str | None, payer_name: str | None,
) -> FinanceReviewSuggestion:
    phone, name = _identity_phone(payer_phone), _identity_name(payer_name)
    if not phone and not name:
        return _choice("none", "В банковской записи нет точного ФИО или телефона. Нужна ручная сверка.")
    by_phone, by_name = {}, {}
    for student in students:
        if phone and any(phone == _identity_phone(value) for value in student.phones):
            by_phone[student.id] = student
        if name and any(name == _identity_name(value) for value in student.names):
            by_name[student.id] = student
    if len(by_phone) > 1 or len(by_name) > 1 or len(by_phone.keys() | by_name.keys()) > 1:
        return _choice("ambiguous", "Телефон или ФИО совпадают с несколькими карточками либо указывают на разных учеников.")
    candidates = by_phone or by_name
    if not candidates:
        return _choice("none", "Точного совпадения по ФИО или телефону нет.")
    student = next(iter(candidates.values()))
    if not student.eligible:
        return _choice("none", "Найдена архивная или неактивная карточка. Нужна ручная сверка.")
    evidence = "по телефону и ФИО" if by_phone and by_name else "по телефону" if by_phone else "по ФИО"
    return _choice("student", f"Найден один ученик {evidence}. Проверьте сумму перед зачислением.",
                   student=FinanceReviewChoice(id=student.id, name=student.name))


def _students_for_review(db):
    parent = aliased(User)
    rows = (
        db.query(
            Student.id, Student.full_name, Student.status, Student.phone, Student.parent_phone_2,
            StudentCard.student_full_name, StudentCard.archived, StudentCard.student_phone,
            StudentCard.phone_normalized, StudentCard.parent_phone, StudentCard.parent_phone_2,
            StudentCard.parent_full_name, StudentCard.tochka_payer_name,
            parent.full_name, parent.phone, parent.phone_normalized, parent.phone_extra,
        )
        .outerjoin(StudentCard, StudentCard.student_id == Student.id)
        .outerjoin(parent, Student.parent_id == parent.id)
        .yield_per(500)
    )
    for row in rows:
        (sid, student_name, status, student_phone, second_phone, card_name, archived, card_phone,
         card_norm, card_parent_phone, card_parent_phone_2, card_parent_name, bank_payer_name,
         parent_name, parent_phone, parent_norm, parent_extra) = row
        yield ReviewStudent(
            id=sid, name=card_name or student_name, eligible=status == StudentStatus.ACTIVE and not archived,
            phones=(student_phone, second_phone, card_phone, card_norm, card_parent_phone, card_parent_phone_2,
                    parent_phone, parent_norm, parent_extra),
            names=(student_name, card_name, card_parent_name, bank_payer_name, parent_name),
        )


def _fee_brand(value):
    if CLOUD_KASSIR.search(value):
        return "CloudKassir"
    if TOCHKA.search(value):
        return "Точка"
    return None


def match_review_article(description, target_articles):
    brand = _fee_brand(description)
    proof = FEE.search(description) or (brand == "CloudKassir" and re.search(r"касс|фискал|чек", description, re.I))
    if not brand or not proof or REFUND_OR_TRANSFER.search(description):
        return _choice("none", "По назначению нельзя уверенно определить статью расхода.")
    candidates = [
        article for article in target_articles
        if _fee_brand(article.name) == brand
        and (FEE.search(article.name) or (brand == "CloudKassir" and re.search(r"касс|фискал|чек", article.name, re.I)))
    ]
    if len(candidates) != 1:
        return _choice("ambiguous", f"Похоже на фактическое списание {brand}, но в проекте нет одной подходящей статьи.")
    article = candidates[0]
    return _choice("article", f"В назначении фактического списания указан {brand}.",
                   article=FinanceReviewChoice(id=article.id, name=article.name))


def review_bank_record(db: Session, tx: FinanceTransaction, *, lock=False):
    if not tx.bank_operation_id or tx.bank_source not in CANONICAL_BANK_SOURCES:
        return None
    q = db.query(BankTransaction).filter(BankTransaction.operation_id == tx.bank_operation_id).populate_existing()
    return (q.with_for_update() if lock else q).first()


def review_suggestion(db: Session, tx: FinanceTransaction, bank: BankTransaction | None) -> FinanceReviewSuggestion:
    if tx.transfer_group_id or tx.bank_source not in CANONICAL_BANK_SOURCES or not tx.bank_operation_id:
        return _choice("none", "Для этой записи нет подтверждённой банковской операции.")
    if bank is None:
        return _choice("none", "Исходная банковская операция не найдена. Проверьте выписку.")
    if tx.student_id or tx.status == FinanceTransactionStatus.APPLIED or bank.status in {
        BankTransactionStatus.APPLIED.value, BankTransactionStatus.IGNORED.value,
    } or bank.student_id or bank.student_account_id:
        return _choice("none", "Операция уже обработана. Повторно подтверждать её нельзя.")
    duplicate = (
        db.query(FinanceTransaction.id).filter(
            FinanceTransaction.id != tx.id, FinanceTransaction.bank_operation_id == tx.bank_operation_id,
            FinanceTransaction.bank_source.in_(BANK_SOURCES),
        ).first()
    )
    # The existing warning also checks other ledger rows in a close time window.
    warning_row = SimpleNamespace(
        id=tx.id, bank_operation_id=tx.bank_operation_id, bank_source="tochka" if bank.tochka_account_id else tx.bank_source,
        direction=tx.direction, transfer_group_id=tx.transfer_group_id,
    )
    if duplicate or payment_warnings(db, [warning_row]).get(tx.id):
        return _choice("ambiguous", "Есть возможный дубль. Сначала сравните операции с выпиской.")
    ledger_amount = Decimal(str(tx.amount or 0))
    bank_amount = Decimal(str(bank.amount or 0))
    if (not ledger_amount.is_finite() or not bank_amount.is_finite() or not ledger_amount or not bank_amount
            or abs(abs(ledger_amount) - abs(bank_amount)) >= Decimal("0.005")):
        return _choice("none", "Сумма в журнале не совпадает с исходной банковской записью.")
    description = " ".join(filter(None, (bank.purpose, tx.description_raw)))
    if REFUND_OR_TRANSFER.search(description):
        return _choice("none", "Похоже на возврат или перевод. Нужна ручная сверка.")
    target = db.get(FinanceTarget, tx.target_id) if tx.target_id else None
    if tx.direction == FinanceTransactionDirection.EXPENSE:
        if bank.amount >= 0 or bank.status != BankTransactionStatus.EXPENSE.value or tx.article_id:
            return _choice("none", "Подсказка доступна только для фактического списания без статьи.")
        if target is None or not target.is_active:
            return _choice("none", "Сначала укажите проект, к которому относится списание.")
        articles = db.query(FinanceArticle).filter(
            FinanceArticle.target_id == target.id, FinanceArticle.is_active.is_(True),
            FinanceArticle.direction == FinanceArticleDirection.EXPENSE,
        ).all()
        return match_review_article(" ".join(filter(None, (bank.payer_name, description))), articles)
    if tx.direction != FinanceTransactionDirection.INCOME or tx.amount <= 0 or bank.amount <= 0:
        return _choice("none", "Эта операция не является входящей оплатой.")
    if bank.status == BankTransactionStatus.AMBIGUOUS.value:
        return _choice("ambiguous", "Банковская операция уже отмечена как неоднозначная. Выберите ученика после сверки.")
    if bank.status not in STUDENT_BANK_STATUSES or (target is not None and (not target.is_active or target.code != "academy")):
        return _choice("none", "Операция не относится к ожидающим оплатам академии.")
    account = db.get(FinanceAccount, tx.account_id) if tx.account_id else None
    if (account and account.owner_scope == FinanceAccountOwnerScope.PERSONAL) or (
        target is None and (account is None or account.code != "tochka_ip")
    ):
        return _choice("none", "Сначала проверьте, что это поступление академии, а не другого проекта.")
    if db.query(StudentAccountTransaction.id).filter(StudentAccountTransaction.finance_transaction_id == tx.id).first():
        return _choice("none", "К записи уже привязана проводка ученика.")
    return match_review_student(_students_for_review(db), bank.payer_phone, bank.payer_name)
