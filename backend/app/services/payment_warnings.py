"""Read-only hints for journal entries. Never used for matching or posting money."""

from collections import defaultdict

from app.models import (
    BankTransaction as Bank,
    BankTransactionStatus,
    FinanceTransaction as Entry,
    FinanceTransactionDirection,
    FinanceTransactionStatus,
)
from app.services.bank_identity import has_client_identity, has_payer_phone, normalize_payer_name
from app.utils.phone import normalize_phone

WINDOW_SECONDS = 15 * 60


def payment_warnings(db, items):
    ids = [
        tx.bank_operation_id for tx in items
        if tx.bank_source == "tochka" and tx.direction == FinanceTransactionDirection.INCOME
        and tx.bank_operation_id and not tx.transfer_group_id
    ]
    if not ids:
        return {}
    # Compare against other entries even when the journal filters out applied payments.
    days = db.query(Bank.payment_date).filter(Bank.operation_id.in_(ids))
    candidates = (
        db.query(
            Entry.id, Entry.amount, Entry.counterparty_name, Entry.counterparty_phone,
            Bank.tochka_account_id, Bank.payment_date, Bank.created_at,
            ((Bank.status == BankTransactionStatus.APPLIED.value)
             | (Entry.status == FinanceTransactionStatus.APPLIED)).label("applied"),
        )
        .join(Bank, Bank.operation_id == Entry.bank_operation_id)
        .filter(
            Entry.bank_source == "tochka", Entry.direction == FinanceTransactionDirection.INCOME,
            Entry.transfer_group_id.is_(None), Bank.payment_date.in_(days),
            Bank.status.notin_([BankTransactionStatus.EXPENSE.value, BankTransactionStatus.IGNORED.value]),
        )
    )
    return nearest_matches(candidates)


def nearest_matches(rows):
    groups = defaultdict(list)
    for row in rows:
        if not row.created_at or not row.payment_date or not row.tochka_account_id or row.amount <= 0:
            continue
        name = normalize_payer_name(row.counterparty_name) if has_client_identity(row.counterparty_name, None) else ""
        phone = normalize_phone(row.counterparty_phone) if has_payer_phone(row.counterparty_phone) else ""
        if name or phone:
            key = (row.tochka_account_id, row.payment_date, round(row.amount * 100))
            groups[key].append((row, name, phone))

    matches = {}
    for group in groups.values():
        group.sort(key=lambda item: (item[0].created_at, item[0].id))
        # Nearest eligible neighbour on each side, including runs of identical payments.
        for ordered in (group, reversed(group)):
            seen = {}
            for row, name, phone in ordered:
                keys = []
                if phone:
                    keys.append(("phone", phone))
                if name:
                    keys.append(("name_only" if phone else "name", name))
                for key in keys:
                    other = seen.get(key)
                    if other is None:
                        continue
                    gap = abs((row.created_at - other.created_at).total_seconds())
                    rank = (gap, other.id)
                    if gap <= WINDOW_SECONDS and (row.id not in matches or rank < matches[row.id][0]):
                        matches[row.id] = (rank, {
                            "id": other.id, "by_phone": key[0] == "phone",
                            "seconds": int(gap), "applied": bool(other.applied),
                        })
                if phone:
                    seen["phone", phone] = row
                if name:
                    seen["name", name] = row
                    if not phone:
                        seen["name_only", name] = row
    return {entry_id: hint for entry_id, (_, hint) in matches.items()}
