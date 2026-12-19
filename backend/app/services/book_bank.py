"""Bank statements for owner bookkeeping only. No payment, sales or student writes."""

from collections import defaultdict, Counter
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
import hashlib
import logging
import re
from app.models import AccountingProfile, BookFeed, BookMovement, BankTransaction, BankTransactionAlias, User, UserRole
from app.services import tochka_client as bank
from app.services.accounting import today
from app.services.book_calc import ndfl, rub
from app.utils.datetime import as_naive_utc


class Incomplete(Exception):
    pass


def check(ok, code="invalid"):
    if not ok:
        raise Incomplete(code)


def key(*vals):
    return hashlib.sha256("\0".join(str(v) for v in vals).encode()).hexdigest()


def directory():
    customers = bank._api_request("GET", "open-banking/v1.0/customers")["Data"]["Customer"]
    return customers, bank.get_accounts()


def resolve(inn, directory):
    customers, accounts = directory
    matches = []
    for a in accounts:
        if a["status"] != "Enabled" or a["currency"] != "RUB" or a["accountSubType"] != "CurrentAccount":
            continue
        codes = {str(c["taxCode"]) for c in customers if c["customerCode"] == a["customerCode"]}
        if codes == {inn}:
            matches.append(a["accountId"])
    check(len(matches) == 1 and re.fullmatch(r"[0-9]{20}/[0-9]{9}", matches[0]), "identity")
    return matches[0]


def cents(v):
    value = Decimal(str(v)) * 100
    check(value.is_finite() and value == int(value))
    return int(value)


def parse(payload, account, inn, start, end):
    st = payload["Data"]["Statement"]
    if isinstance(st, list):
        check(len(st) == 1)
        st = st[0]
    check(st["accountId"] == account and st["status"].lower() == "ready" and int(payload["Meta"]["totalPages"]) == 1)
    check(
        st["startDateTime"][:10] == start.isoformat()
        and st["endDateTime"][:10] == (end + timedelta(days=1)).isoformat()
    )
    check(isinstance(st["Transaction"], list))
    entries = {}
    payments = {}
    balance = cents(st["startDateBalance"])
    for tx in st["Transaction"]:
        credit = tx["creditDebitIndicator"] == "Credit"
        check(tx["creditDebitIndicator"] in ("Credit", "Debit") and tx["status"] == "Booked")
        txid = str(tx.get("transactionId") or "").strip()
        pid = str(tx.get("paymentId") or "").strip()
        check(txid and tx["Amount"]["currency"] == "RUB")
        day = date.fromisoformat(tx["documentProcessDate"][:10])
        value = cents(tx["Amount"]["amount"])
        check(start <= day <= end and value > 0)
        party = tx.get("DebtorParty" if credit else "CreditorParty") or {}
        note = str(tx.get("description") or "").strip()[:500]
        data = dict(
            day=day.isoformat(),
            direction="income" if credit else "expense",
            cents=value,
            description=note,
            party=str(party.get("name") or "")[:200],
            own=str(party.get("inn") or "") == inn,
            reference=txid[-8:],
        )
        if txid in entries:
            check(entries[txid] == (pid, data), "conflict")
            continue
        if pid:
            check(pid not in payments, "conflict")
            payments[pid] = txid
        entries[txid] = (pid, data)
        balance += value if credit else -value
    check(balance == cents(st["endDateBalance"]), "balance")
    return entries


def mark_applied(db, account, records):
    """Use a payment only as evidence for one matching bank row. Never match by sum alone."""
    b, a = BankTransaction, BankTransactionAlias
    link = defaultdict(set)
    money = {}
    for bid, operation, day, amount, alias in (
        db.query(b.id, b.operation_id, b.payment_date, b.amount, a.external_id)
        .outerjoin(a, a.bank_transaction_id == b.id)
        .filter(b.status == "applied", b.tochka_account_id.in_([account, account.split("/")[0]]))
        .all()
    ):
        for value in (operation, alias):
            if value:
                link[value].add(bid)
        money[bid] = (day, cents(amount))
    matched = {tx: link[tx] | link[pid] for tx, (pid, row) in records.items() if row["direction"] == "income"}
    counts = Counter(bid for ids in matched.values() for bid in ids)
    for tx, (pid, row) in records.items():
        ids = matched.get(tx, set())
        bid = next(iter(ids), None)
        good = bool(bid and len(ids) == 1 and counts[bid] == 1 and money[bid] == (row["day"], row["cents"]))
        row["category"] = (
            "own"
            if row["own"]
            else "linked"
            if good
            else "ambiguous"
            if ids
            else "receipt"
            if row["direction"] == "income"
            else "fee"
            if row["description"].casefold().startswith("комисси")
            else "debit"
        )


def save(db, p, account, records, end, started):
    feed = db.query(BookFeed).filter_by(profile_id=p.id, owner_id=p.owner_id).with_for_update().one()
    check(feed.identity == key(p.year, p.inn, account), "identity")
    if feed.attempted and as_naive_utc(feed.attempted) >= as_naive_utc(started):
        return 0
    mark_applied(db, account, records)
    prior = {r.transaction_key: r for r in db.query(BookMovement).filter_by(profile_id=p.id)}
    new_rows = []
    added = 0
    changed = False
    for tx, (pid, data) in records.items():
        tk = key(account, tx)
        pk = key(account, pid) if pid else None
        row = prior.pop(tk, None)
        if row:
            check(
                row.payment_key == pk and all(row.data[k] == data[k] for k in ("day", "direction", "cents", "own")),
                "conflict",
            )
            if row.data != data:
                row.data = data
                changed = True
        else:
            new_rows.append(BookMovement(profile_id=p.id, transaction_key=tk, payment_key=pk, data=data))
            db.add(new_rows[-1])
            added += 1
    check(not prior, "missing")
    if added or changed or not feed.checked:
        feed.revision += 1
    feed.error = None
    feed.attempted = started
    feed.checked = datetime.now(timezone.utc)
    feed.through = end
    db.flush()
    if feed.rules and new_rows:
        from app.services import book_rules

        book_rules.apply(db, p, feed, {r.id for r in new_rows})
    return added


def sync_one(pid, session, accounts=None):
    started = datetime.now(timezone.utc)
    try:
        with session() as db:
            p = (
                db.query(AccountingProfile)
                .join(User, User.id == AccountingProfile.owner_id)
                .filter(AccountingProfile.id == pid, User.role == UserRole.OWNER, User.is_active.is_(True))
                .one()
            )
            feed = db.query(BookFeed).filter_by(profile_id=pid, owner_id=p.owner_id).one()
            year, inn, identity = p.year, p.inn, feed.identity
        account = resolve(inn, accounts or directory())
        check(identity == key(year, inn, account), "identity")
        start = date(year, 1, 1)
        end = min(today(), date(year, 12, 31))
        check(start <= end)
        records = parse(
            bank.fetch_statement_ready(account, start, end, poll_interval_sec=2, max_wait_sec=90),
            account,
            inn,
            start,
            end,
        )
        with session.begin() as db:
            p = db.query(AccountingProfile).filter_by(id=pid).with_for_update().one()
            return save(db, p, account, records, end, started)
    except Exception as e:
        code = str(e) if isinstance(e, Incomplete) else "unavailable"
        logging.getLogger(__name__).warning(
            "Accounting bank feed profile=%s error=%s type=%s", pid, code, type(e).__name__
        )
        with session.begin() as db:
            feed = db.query(BookFeed).filter_by(profile_id=pid).with_for_update().first()
            if feed and (not feed.attempted or as_naive_utc(feed.attempted) < as_naive_utc(started)):
                feed.attempted = started
                feed.error = code
        return None


def sync_all():
    from app.database import SessionLocal
    from sqlalchemy.orm import aliased

    from app.services.ausn_transition import run

    run(SessionLocal, today())
    # Carry the previous owner's authorization forward only for the same
    # legal entity, exact bank account and year-specific profile.
    prior = aliased(AccountingProfile)
    with SessionLocal() as db:
        candidates = (
            db.query(AccountingProfile.id, BookFeed.identity)
            .join(
                prior,
                (prior.owner_id == AccountingProfile.owner_id)
                & (prior.inn == AccountingProfile.inn)
                & (prior.year == AccountingProfile.year - 1),
            )
            .join(BookFeed, (BookFeed.profile_id == prior.id) & (BookFeed.owner_id == prior.owner_id))
            .filter(AccountingProfile.year == today().year, ~AccountingProfile.id.in_(db.query(BookFeed.profile_id)))
            .all()
        )
    for pid, identity in candidates:
        try:
            accounts = directory()
            with SessionLocal.begin() as db:
                p = db.query(AccountingProfile).filter_by(id=pid).with_for_update().one()
                check(key(p.year - 1, p.inn, resolve(p.inn, accounts)) == identity, "identity")
                enroll(db, p, accounts)
        except Exception:
            logging.getLogger(__name__).warning("Could not verify rollover for profile %s", pid)
    with SessionLocal() as db:
        ids = [
            i
            for (i,) in db.query(BookFeed.profile_id)
            .join(AccountingProfile, AccountingProfile.id == BookFeed.profile_id)
            .filter(AccountingProfile.year.between((today() - timedelta(days=31)).year, today().year))
        ]
    for pid in ids:
        sync_one(pid, SessionLocal)


def feed_for(db, p):
    return db.query(BookFeed).filter_by(profile_id=p.id, owner_id=p.owner_id).first()


def sources(db, p):
    from app.services.book_categories import suggestion

    feed = feed_for(db, p)
    if not feed:
        return []
    # Negative IDs keep bank rows disjoint from positive finance transaction IDs.
    return [
        dict(
            id=-r.id,
            account="Точка •" + feed.mask,
            duplicate=None,
            **r.data,
            **suggestion(r.data, p.settings["entity"]),
        )
        for r in db.query(BookMovement).filter_by(profile_id=p.id).order_by(BookMovement.id.desc())
    ]


def ready(db, p):
    f = feed_for(db, p)
    return not f or bool(
        f.checked and not f.error and f.through and f.through >= min(today() - timedelta(days=1), date(p.year, 12, 31))
    )


def overview(db, p, rows, sources, issues):
    from app.services.books import analytics, active

    f = feed_for(db, p)
    if not f:
        return None
    status = dict(
        mask=f.mask,
        rules=f.rules or [],
        checked=f.checked,
        attempted=f.attempted,
        through=f.through,
        error=f.error,
        revision=f.revision,
        ready=ready(db, p),
    )
    if not f.checked:
        return status
    amounts = Counter()
    counts = Counter()
    for x in sources:
        if x["id"] < 0:
            amounts[x["direction"]] += x["cents"]
            counts[x["direction"]] += 1
    pending = [x for x in issues if x["id"] < 0 and x["issue"] == "new"]
    for x in pending:
        amounts[x["category"]] += x["cents"]
        counts[x["category"]] += 1
    # Projections are separate from accepted registers. Never silently add bank
    # receipts to existing manual revenue or to a patent / earmarked programme.
    summary = analytics(rows)["tax_summary"]
    inc, exp = next(((a, b) for k, a, b in summary if not k), (0, 0))
    manual = any(not r.source and any(leg["tax"] != "none" for leg in r.lines) for r in active(rows))
    settings = p.settings
    estimates = {}
    income = Decimal(inc) / 100
    expenses = Decimal(exp) / 100
    if not manual and not settings["patents"] and settings["entity"] == "ip":
        income += Decimal(amounts["linked"]) / 100
    other = Decimal(amounts["receipt"]) / 100
    if settings["regime"] == "osno" and settings["entity"] == "ip":
        tax = ndfl(max(0, income - expenses))
        estimates["НДФЛ по отмеченным расходам"] = tax
        if other and not manual:
            estimates["НДФЛ, если прочие поступления тоже выручка"] = ndfl(max(0, income + other - expenses))
        estimates["Снижение НДФЛ, если подтвердить все выделенные комиссии"] = tax - ndfl(
            max(0, income - expenses - Decimal(amounts["fee"]) / 100)
        )
    elif settings["regime"] == "usn":
        estimates["УСН 6% до уменьшений"] = rub(max(0, income) * Decimal(".06"))
        if other and not manual and not settings["patents"]:
            estimates["УСН, если прочие поступления — выручка"] = rub(max(0, income + other) * Decimal(".06"))
    elif settings["regime"] == "net":
        estimates["УСН 15% с годовым минимумом"] = max(
            rub((income - expenses) * Decimal(".15")), rub(income * Decimal(".01")), 0
        )
    return dict(
        **status,
        amounts=amounts,
        counts=counts,
        pending=len(pending),
        manual=manual,
        projected_income=income,
        estimates=estimates,
        include_linked=not manual and not settings["patents"] and settings["entity"] == "ip",
    )


def enroll(db, p, accounts):
    """Used only by the operator after checking desired owner/profile IDs."""
    from app.models import FinanceAccount

    account = resolve(p.inn, accounts)
    existing = feed_for(db, p)
    identity = key(p.year, p.inn, account)
    if existing:
        check(existing.identity == identity, "identity")
        return existing
    check(
        not db.query(FinanceAccount.id)
        .filter(FinanceAccount.id.in_(p.settings["accounts"]), FinanceAccount.code.like("tochka%"))
        .first(),
        "conflict",
    )
    f = BookFeed(profile_id=p.id, owner_id=p.owner_id, identity=identity, mask=account.split("/")[0][-4:])
    db.add(f)
    db.flush()
    return f
