"""Caller holds the annual profile lock. No writes outside books."""

from app.services import books
from uuid import uuid4
from decimal import Decimal


def post(db, p, rows, s, automatic=False):
    sid = s["id"]
    income = s["category"] == "linked"
    tax = "income" if income else ("expense" if p.settings["regime"] in ("osno", "net") else "none")
    doc = books.Document(
        key=uuid4(),
        day=s["day"],
        number=f"Точка № {-sid}",
        memo=("Авто · " if automatic else "") + ("Расчёты с клиентами" if income else "Комиссия банка"),
        source_id=sid,
        party=s["party"],
        lines=[
            dict(
                debit="51" if income else "91.02",
                credit="62" if income else "51",
                amount=Decimal(s["cents"]) / 100,
                tax=tax,
            )
        ],
    )
    rows.append(books.post(db, p, p.owner_id, doc, rows, bank_rows=[s]))


def client_payment(s):
    from app.services.book_categories import classify

    label, _ = classify({**s, "category": "receipt"}, "ano")
    return label not in ("Возможные целевые поступления", "Кредиты и займы", "Возвраты и отмены")


def pattern(s):
    if (
        not s["party"].strip()
        or not s["description"].strip()
        or len(s["description"]) >= 500
        or len(s["party"]) >= 200
        or s["own"]
    ):
        return None
    if s["category"] == "fee" and s["label"] in ("Комиссии за переводы", "Комиссии за чеки"):
        return [s["party"], s["label"], s["direction"]]
    if s["category"] == "linked" and s["label"] == "Оплата клиента" and client_payment(s):
        return [s["party"], s["description"], s["direction"]]


def remember(feed, p, s):
    match = pattern(s)
    books.require(match, "Нужен контрагент и однозначная комиссия или оплата клиента")
    rules = [r for r in feed.rules or [] if r["match"] != match and r["revision"] == p.revision]
    feed.rules = rules + [dict(match=match, revision=p.revision, sample=s["id"], limit=s["cents"])]
    feed.revision += 1


def apply(db, p, feed, new_ids):
    from app.services.book_bank import sources
    from fastapi import HTTPException

    rules = [r for r in feed.rules or [] if r["revision"] == p.revision]
    if not rules or not new_ids or p.settings["accounts"] or p.settings["patents"]:
        return
    rows = books.entries(db, p)
    current = books.active(rows)
    if any(v.kind == "entry" and not v.source for v in current):
        return
    used = {v.source["id"] for v in rows if v.source}
    bank = sources(db, p)
    original = {v.source["id"]: v.source for v in current if v.source and v.kind == "entry"}
    samples = {x["id"] for x in bank if x["id"] in original and pattern(original[x["id"]]) == pattern(x)}
    for s in bank:
        if -s["id"] not in new_ids or s["id"] in used:
            continue
        if not any(r["sample"] in samples and r["match"] == pattern(s) and s["cents"] <= r["limit"] for r in rules):
            continue
        try:
            post(db, p, rows, s, True)
        except HTTPException:
            continue
