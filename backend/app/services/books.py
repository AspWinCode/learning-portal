"""Private double-entry books. No mutations to LMS finance, payments or bank imports."""

import calendar
import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Annotated
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import defer

from app.models import BookVoucher, FinanceTransaction as Tx
from app.services.accounting import IRK, today
from app.services.payment_warnings import payment_warnings

ACCOUNTS = dict(
    line.split(" ", 1)
    for line in """00 Ввод остатков
01 Основные средства
02 Амортизация основных средств
03 Доходные вложения
04 Нематериальные активы
05 Амортизация НМА
07 Оборудование к установке
08 Вложения во внеоборотные активы
09 Отложенные налоговые активы
10 Материалы
11 Животные на выращивании
14 Резервы под снижение стоимости материальных ценностей
15 Заготовление материальных ценностей
16 Отклонение в стоимости материальных ценностей
19 НДС по приобретённым ценностям
20 Основное производство
21 Полуфабрикаты
23 Вспомогательные производства
25 Общепроизводственные расходы
26 Общехозяйственные расходы
28 Брак в производстве
29 Обслуживающие производства
40 Выпуск продукции
41 Товары
42 Торговая наценка
43 Готовая продукция
44 Расходы на продажу
45 Товары отгруженные
46 Выполненные этапы по незавершённым работам
50 Касса
51 Расчётные счета
52 Валютные счета
55 Специальные счета
57 Переводы в пути
58 Финансовые вложения
59 Резервы под обесценение финансовых вложений
60 Поставщики и подрядчики
62 Покупатели и заказчики
63 Резервы по сомнительным долгам
66 Краткосрочные кредиты и займы
67 Долгосрочные кредиты и займы
68 Налоги и сборы
69 Страховые взносы
70 Оплата труда
71 Подотчётные лица
73 Прочие операции с персоналом
75 Учредители
76 Прочие дебиторы и кредиторы
77 Отложенные налоговые обязательства
79 Внутрихозяйственные расчёты
80 Уставный капитал
81 Собственные акции
82 Резервный капитал
83 Добавочный капитал
84 Нераспределённая прибыль или убыток
86 Целевое финансирование
90 Продажи
91 Прочие доходы и расходы
94 Недостачи и потери
96 Резервы предстоящих расходов
97 Расходы будущих периодов
98 Доходы будущих периодов
99 Прибыли и убытки""".splitlines()
)
TAX = {
    "none": "Вне налогового регистра",
    "income": "Доход",
    "expense": "Расход",
    "refund": "Возврат дохода",
    "cost_refund": "Возврат расхода",
    "patent": "Доход ПСН",
    "patent_refund": "Возврат ПСН",
}
ROLES = {
    "entry": "Операция",
    "opening": "Ввод остатков",
    "reverse": "Сторно",
    "exclude": "Исключение из сверки",
    "close": "Закрытие",
    "reopen": "Открытие периода",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Leg(Strict):
    debit: str
    credit: str
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    tax: str
    patent: str = Field("", max_length=40)
    analytic: str = Field("", max_length=150)
    quantity: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=3)] | None = None
    unit: str = Field("", max_length=20)


class Document(Strict):
    key: UUID
    kind: Literal["entry", "opening", "exclude"] = "entry"
    day: date
    number: str = Field(min_length=1, max_length=120)
    memo: str = Field(min_length=2, max_length=1500)
    party: str = Field("", max_length=200)
    project: str = Field("", max_length=180)
    lines: list[Leg] = Field(default_factory=list, max_length=250)
    source_id: int | None = None
    reviewed_duplicate: bool = False


class Operation(Strict):
    key: UUID
    reason: str = Field(min_length=3, max_length=1000)


def require(ok, message, status=422):
    if not ok:
        raise HTTPException(status, message)


def line(debit, credit, cents, **fields):
    return {
        "debit": debit,
        "credit": credit,
        "cents": cents,
        "tax": "none",
        "analytic": "",
        "patent": "",
        "quantity": None,
        "unit": "",
        **fields,
    }


def entries(db, p):
    return (
        db.query(BookVoucher)
        .options(defer(BookVoucher.attachment))
        .filter_by(profile_id=p.id)
        .order_by(BookVoucher.day, BookVoucher.id)
        .all()
    )


def closed_month(rows):
    return max((r.day.month for r in active(rows) if r.kind == "close"), default=0)


def active(rows):
    undone = {r.reverses_id for r in rows if r.reverses_id}
    return [r for r in rows if not r.reverses_id and r.id not in undone]


def last_day(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def voucher(db, p, actor, key, kind, day, number, memo, lines, **kwargs):
    row = BookVoucher(
        profile_id=p.id,
        author_id=actor,
        request_key=str(key),
        kind=kind,
        day=day,
        number=number,
        memo=memo,
        lines=lines,
        party=kwargs.pop("party", ""),
        project=kwargs.pop("project", ""),
        **kwargs,
    )
    db.add(row)
    db.flush()
    return row


def valid_line(p, d, leg):
    for code in (leg.debit, leg.credit):
        require(
            re.fullmatch(r"[0-9]{2}(?:\.[0-9]{1,4}){0,3}", code) and code[:2] in ACCOUNTS,
            f"Проверьте счёт {code[:20]}. Используйте код из плана счетов и числовые субсчета.",
        )
        require(
            not code.startswith("00.") and (code != "00" or d.kind == "opening"), "Счёт 00 только для ввода остатков"
        )
    require(leg.debit != leg.credit, "Дебет и кредит должны различаться")
    codes = {leg.debit[:2], leg.credit[:2]}
    if d.kind == "opening":
        require(
            "00" in codes and leg.tax == "none", "Для начального сальдо используйте 00 и не учитывайте его в налогах"
        )
    if "86" in codes:
        require(d.project, "Для счёта 86 укажите программу и источник финансирования")
    if codes & {"60", "62", "70", "71", "73", "75", "76"}:
        require(d.party, "Укажите контрагента или сотрудника для взаиморасчётов")
    if codes & {"01", "02", "04", "05", "10", "41", "43"}:
        require(leg.analytic, "Укажите инвентарный номер или номенклатуру в аналитике")
    require((leg.quantity is not None) == bool(leg.unit), "Количество и единицу измерения указывайте вместе")
    if leg.quantity is not None:
        require(leg.analytic, "Укажите объект количественного учёта")
    require(leg.tax in TAX, "Укажите налоговый учёт строки")
    if leg.tax.startswith("patent"):
        require(
            any(
                x["number"] == leg.patent and x["start"] <= d.day.isoformat() <= x["end"] for x in p.settings["patents"]
            ),
            "Нужен действующий патент этого профиля",
        )
    else:
        require(not leg.patent, "Для этой строки номер патента не нужен")
        if leg.tax != "none":
            require(p.settings["regime"] in ("usn", "net", "osno", "ausn"), "Уточните режим для налогового регистра")
        if leg.tax in ("expense", "cost_refund"):
            require(p.settings["regime"] in ("net", "osno"), "Расходы не уменьшают базу выбранного режима")
    return line(
        leg.debit,
        leg.credit,
        int(leg.amount * 100),
        tax=leg.tax,
        patent=leg.patent,
        analytic=leg.analytic,
        quantity=str(leg.quantity) if leg.quantity is not None else None,
        unit=leg.unit,
    )


def sources(db, p):
    from app.services.book_bank import sources as bank_sources

    bank = bank_sources(db, p)
    if not p.settings["accounts"]:
        return bank
    items = (
        db.query(Tx)
        .filter(
            Tx.account_id.in_(p.settings["accounts"]),
            Tx.occurred_at >= datetime(p.year, 1, 1, tzinfo=IRK),
            Tx.occurred_at < datetime(p.year + 1, 1, 1, tzinfo=IRK),
        )
        .order_by(Tx.occurred_at, Tx.id)
        .all()
    )
    warnings = payment_warnings(db, items)
    return bank + [
        dict(
            id=t.id,
            account=t.account_id,
            day=t.occurred_at.astimezone(IRK).date().isoformat(),
            cents=int(Decimal(str(abs(t.amount))).quantize(Decimal("0.01")) * 100),
            direction="transfer" if t.transfer_group_id else t.direction.value,
            party=t.counterparty_name or "",
            description=(t.description_raw or "")[:250],
            duplicate=warnings.get(t.id, {}).get("id"),
        )
        for t in items
    ]


def differences(rows, bank):
    existing = {r.source["id"]: r for r in active(rows) if r.source}
    result = []
    for src in bank:
        r = existing.pop(src["id"], None)
        if not r:
            result.append({**src, "issue": "new"})
        elif any(src[k] != r.source[k] for k in ("account", "day", "cents", "direction", "party")):
            result.append({**src, "issue": "changed", "voucher": r.id})
    for r in existing.values():
        result.append({**r.source, "issue": "missing", "voucher": r.id})
    return result


def post(db, p, actor, d, rows, file_type=None, blob=None, bank_rows=None):
    require(d.day.year == p.year and d.day <= today(), "Дата вне отчётного года или ещё не наступила")
    require(d.day.month > closed_month(rows), "Период закрыт", 409)
    require(
        d.kind != "opening" or (d.day == date(p.year, 1, 1) and not d.source_id),
        "Входящее сальдо вводится на 1 января без связи с платежом",
    )
    require(
        bool(d.lines) if d.kind != "exclude" else (not d.lines and d.source_id is not None),
        "Для проводки нужны строки, для исключения — только источник и основание",
    )
    lines = [valid_line(p, d, leg) for leg in d.lines]
    src = None
    if d.source_id is not None:
        require(
            not any(r.source and r.source["id"] == d.source_id for r in active(rows)),
            "Операция уже разобрана. Для исправления используйте сторно.",
            409,
        )
        src = next(
            (x for x in (bank_rows if bank_rows is not None else sources(db, p)) if x["id"] == d.source_id), None
        )
        require(src and src["day"] == d.day.isoformat(), "Источник недоступен или дата изменилась", 409)
        require(
            src.get("category") != "ambiguous" or d.reviewed_duplicate,
            "Сначала проверьте неоднозначную связь с зачислением",
        )
        require(not src["duplicate"] or d.reviewed_duplicate, "Сначала проверьте похожую операцию по выписке")
        if d.kind == "entry":
            require(sum(leg["cents"] for leg in lines) == src["cents"], "Сумма проводок отличается от журнала")
            side = {"income": "debit", "expense": "credit"}.get(src["direction"])
            if side:
                require(
                    all(leg[side][:2] in ("50", "51", "52", "55", "57") for leg in lines),
                    "Проверьте сторону денежного счёта и направление движения",
                )
    require(
        not any(
            r.kind == d.kind and r.day == d.day and r.number == d.number and r.party == d.party for r in active(rows)
        ),
        "Такой номер документа за эту дату уже есть у контрагента",
        409,
    )
    return voucher(
        db,
        p,
        actor,
        d.key,
        d.kind,
        d.day,
        d.number,
        d.memo,
        lines,
        party=d.party,
        project=d.project,
        source=src,
        attachment=blob,
        attached_type=file_type,
    )


def reverse(db, p, actor, rows, row_id, op):
    row = next((r for r in active(rows) if r.id == row_id), None)
    require(row, "Операция уже отменена или недоступна", 409)
    if row.lines and (meta := row.lines[0].get("calculation")):
        require(
            not any(
                r.day > row.day and r.lines and r.lines[0].get("calculation", {}).get("ref") == meta["ref"]
                for r in active(rows)
            ),
            "Сначала сторнируйте более поздние расчёты по этому сотруднику или объекту.",
            409,
        )
    last = closed_month(rows)
    require(
        row.day.month > last or (row.kind == "close" and row.day.month == last),
        "Откройте периоды последовательно, начиная с последнего",
        409,
    )
    lines = [
        {**leg, "cents": -leg["cents"], "quantity": str(-Decimal(leg["quantity"])) if leg["quantity"] else None}
        for leg in row.lines
    ]
    return voucher(
        db,
        p,
        actor,
        op.key,
        "reopen" if row.kind == "close" else "reverse",
        row.day,
        f"СТ-{row.id}",
        op.reason,
        lines,
        party=row.party,
        project=row.project,
        reverses_id=row.id,
    )


def closing_lines(rows, month):
    # 90 and 91 accumulate by subaccount throughout the year. Close the monthly net to 99.
    balances = defaultdict(int)
    out = []

    def apply(leg):
        balances[leg["debit"]] += leg["cents"]
        balances[leg["credit"]] -= leg["cents"]

    for row in rows:
        if row.day.month <= month:
            for leg in row.lines:
                apply(leg)
    require(balances["00"] == 0, "Входящие остатки не сбалансированы. Сверьте счёт 00.")

    def settle(code, opposite, value):
        if not value:
            return
        leg = line(opposite, code, value) if value > 0 else line(code, opposite, -value)
        out.append(leg)
        apply(leg)

    for prefix in ("90", "91"):
        transit = prefix + ".09"
        settle(transit, "99", sum(v for k, v in balances.items() if k[:2] == prefix))
        if month == 12:
            for code, value in list(balances.items()):
                if code[:2] == prefix and code != transit:
                    settle(code, transit, value)
    if month == 12:
        for code, value in list(balances.items()):
            if code[:2] == "99":
                settle(code, "84", value)
    return out


def close(db, p, actor, rows, month, op):
    require(month == closed_month(rows) + 1 and month <= 12, "Закрывайте месяцы последовательно", 409)
    end = last_day(p.year, month)
    require(end <= today(), "Месяц ещё не завершён")
    from app.services.book_bank import ready

    require(ready(db, p), "Проверьте обновление выписки Точки перед закрытием", 409)
    issues = differences(rows, sources(db, p))
    require(
        not any(
            x["day"] <= end.isoformat()
            or (x.get("voucher") and next(r.day for r in rows if r.id == x["voucher"]) <= end)
            for x in issues
        ),
        "Есть неразобранные или изменённые операции. Сверьте журнал.",
        409,
    )
    return voucher(db, p, actor, op.key, "close", end, f"ЗАКР-{month:02d}", op.reason, closing_lines(rows, month))


def analytics(rows, first=1, last=12):
    trial = defaultdict(lambda: [0, 0, 0])
    detail = defaultdict(lambda: [0, 0, 0, Decimal(0)])
    tax = []
    journal = []
    tax_summary = defaultdict(lambda: [0, 0])
    funds = defaultdict(lambda: [0, 0, 0])
    statement = defaultdict(int)
    opening_ids = {r.id for r in rows if r.kind == "opening"}
    for r in rows:
        if r.day.month > last:
            continue
        opening = r.day.month < first or r.kind == "opening" or r.reverses_id in opening_ids
        for leg in r.lines:
            d, c, a = leg["debit"], leg["credit"], leg["cents"]
            for account, sign in ((d, 1), (c, -1)):
                prefix = account[:2]
                party = r.party if prefix in ("60", "62", "66", "67", "70", "71", "73", "75", "76") else ""
                name = (
                    leg["analytic"]
                    if prefix in ("01", "02", "04", "05", "07", "08", "10", "41", "43", "68", "69", "70")
                    else ""
                )
                unit = leg["unit"] if prefix in ("01", "04", "07", "10", "41", "43") else ""
                group = detail[(account, party, name, r.project, unit)]
                if unit and leg["quantity"]:
                    group[3] += sign * Decimal(leg["quantity"])
                idx = 0 if opening else (1 if sign == 1 else 2)
                change = sign * a if opening else a
                if account != "00":
                    trial[account][idx] += change
                    group[idx] += change
                if prefix == "86":
                    funds[r.project][idx] += change
                if r.kind not in ("close", "reopen") and not opening:
                    if prefix in ("90", "91"):
                        statement[prefix] -= sign * a
                        statement[prefix + ("debit" if sign == 1 else "credit")] += a
                    if prefix in ("50", "51", "52", "55"):
                        statement["cash"] += sign * a
            if r.day.month < first:
                continue
            journal.append(
                [
                    r.day.isoformat(),
                    r.number,
                    r.memo,
                    r.party,
                    r.project,
                    d,
                    c,
                    a,
                    leg["analytic"],
                    leg["quantity"],
                    leg["unit"],
                    TAX[leg["tax"]],
                    leg["patent"],
                    r.id,
                ]
            )
            code = leg["tax"]
            if code != "none":
                income = a if code in ("income", "patent") else (-a if code in ("refund", "patent_refund") else 0)
                expense = a if code == "expense" else (-a if code == "cost_refund" else 0)
                key = leg["patent"]
                tax_summary[key][0] += income
                tax_summary[key][1] += expense
                tax.append([r.day.isoformat(), r.number, r.memo, r.party, key, income, expense, r.id])

    def split(net):
        return [max(net, 0), max(-net, 0)]

    def cols(v):
        return [*split(v[0]), v[1], v[2], *split(v[0] + v[1] - v[2])]

    return {
        "trial": [[k, ACCOUNTS[k[:2]], *cols(v)] for k, v in sorted(trial.items())],
        "detail": [
            [k[0], k[1], k[2], k[3], *cols(v), str(v[3]) if k[4] else "", k[4]] for k, v in sorted(detail.items())
        ],
        "funds": [[k, -v[0], v[2], v[1], -v[0] + v[2] - v[1]] for k, v in sorted(funds.items())],
        "tax": tax,
        "tax_summary": [[k, *v] for k, v in sorted(tax_summary.items())],
        "performance": [
            [prefix, statement[prefix + "credit"], statement[prefix + "debit"], statement[prefix]]
            for prefix in ("90", "91")
        ],
        "journal": journal,
        "cash": statement["cash"],
        "result": statement["90"] + statement["91"],
        "unbalanced": sum(v[0] for v in trial.values()),
    }


def carry(db, p, actor, previous, rows, op):
    require(
        previous and previous.settings["entity"] == p.settings["entity"],
        "Нет профиля того же плательщика за прошлый год",
    )
    require(
        closed_month(rows) == 0 and not any(r.kind == "opening" for r in active(rows)),
        "Уже есть начальные остатки или закрытые периоды",
        409,
    )
    prior = entries(db, previous)
    require(closed_month(prior) == 12, "Закройте предыдущий год перед переносом", 409)
    require(not differences(prior, sources(db, previous)), "Сначала устраните расхождения прошлого года", 409)
    groups = defaultdict(list)
    for code, party, name, project, _, _, _, _, debit, credit, quantity, unit in analytics(prior)["detail"]:
        if not (debit or credit):
            require(
                not quantity or Decimal(quantity) == 0, "Есть количество без стоимости. Сверьте склад перед переносом."
            )
            continue
        qty = str(abs(Decimal(quantity))) if quantity and Decimal(quantity) != 0 else None
        if qty:
            require((Decimal(quantity) > 0) == bool(debit), "Сверьте количество и сальдо перед переносом")
        groups[(party, project)].append(
            line(
                code if debit else "00",
                "00" if debit else code,
                debit or credit,
                analytic=name,
                quantity=qty,
                unit=unit if qty else "",
            )
        )
    require(groups, "В прошлом году нет остатков для переноса")
    result = None
    for i, ((party, project), lines) in enumerate(groups.items()):
        r = voucher(
            db,
            p,
            actor,
            op.key if not i else f"{op.key}:{i}",
            "opening",
            date(p.year, 1, 1),
            f"ПЕРЕНОС-{previous.year}-{i + 1}",
            op.reason,
            lines,
            party=party,
            project=project,
        )
        result = result or r
    return result
