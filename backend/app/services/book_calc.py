"""Confirmed monthly calculations for standard payroll and straight-line depreciation."""

import calendar
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
from typing import Annotated, Literal
from uuid import UUID
from pydantic import Field
from app.services.books import Strict, active, require, analytics, last_day, Document, post, today

Money = Annotated[D, Field(ge=0, max_digits=14, decimal_places=2)]


def rub(v):
    return int(D(v).quantize(D(1), rounding=ROUND_HALF_UP))


def cash(v):
    return D(v).quantize(D(".01"), rounding=ROUND_HALF_UP)


def ndfl(base, north=False):
    steps = [(0, 13), (5000000, 2)] if north else [(0, 13), (2400000, 2), (5000000, 3), (20000000, 2), (50000000, 2)]
    return rub(sum(max(0, base - cut) * rate for cut, rate in steps) / D(100))


MROT = {2026: 27093, 2027: 28935}
CAP = {2024: 2225000, 2025: 2759000, 2026: 2979000, 2027: 3311000}


def insurance(base, year=2026):
    return cash(min(base, CAP[year]) * D(".30") + max(0, base - CAP[year]) * D(".151"))


def contributions(p, d, prior, base):
    y = p.year
    if p.settings["regime"] == "ausn":
        require(d.tariff == "general" and not d.injury, "При АУСН травматизм учитывается отдельно по ООО")
        return D(0)
    if d.tariff == "general":
        return insurance(base, y) - insurance(prior, y)
    require(d.eligible, "Сначала подтвердите право на льготный тариф за период")
    if d.tariff == "nko":
        require(
            p.settings["entity"] == "ano" and p.settings["regime"] in ("usn", "net"),
            "Здесь льгота НКО только для АНО на УСН",
        )

        def social(x):
            low = min(x, CAP[y])
            return cash(low * D(".076") if y == 2026 else low * D(".15") + (x - low) * D(".076"))

        return social(base) - social(prior)
    require(p.settings["entity"] in ("ip", "ooo"), "Уточните статус МСП")
    cut = min(base, prior + D("1.5") * MROT[y])
    return insurance(cut, y) - insurance(prior, y) + cash((base - cut) * D(".15"))


def benefits(year, d):
    leave = own = fund = D(0)
    details = {}
    if d.leave_days:
        require(d.leave_pay > 0, "Введите учитываемый заработок для отпускных")
        count = D("29.3") * d.full
        parts = d.partial.split(",") if d.partial else []
        require(d.full + len(parts) <= 12, "Расчётный период до 12 месяцев")
        for token in parts:
            pair = token.strip().split("/")
            require(
                len(pair) == 2 and all(v.isascii() and v.isdigit() and len(v) <= 2 for v in pair),
                "Неполные месяцы укажите как 15/31, 20/30",
            )
            used, days = map(int, pair)
            require(28 <= days <= 31 and used <= days, "Проверьте календарные дни неполного месяца")
            count += D("29.3") * used / days
        require(count > 0, "Нет учитываемых дней для отпускных")
        daily = d.leave_pay / count
        if d.minimum:
            daily = max(daily, D(MROT[year]) / D("29.3"))
        leave = cash(daily * d.leave_days)
        details.update({"Средний день отпуска": cash(daily), "Отпускные": leave})
    if d.sick_days:
        require(
            d.sick_start and d.sick_start.year == year and d.sick_start.month == d.month,
            "Проверьте месяц начала болезни",
        )
        require(
            d.seniority is not None and d.earn1 is not None and d.earn2 is not None and d.factor is not None,
            "Заполните стаж, коэффициент и оба заработка, включая нулевые",
        )
        wage = min(d.earn1, CAP[year - 2]) + min(d.earn2, CAP[year - 1])
        floor = MROT[year] * d.factor * d.share
        daily = cash(max(wage, 24 * floor) / 730)
        pct = 100 if d.seniority >= 96 else 80 if d.seniority >= 60 else 60
        insured = cash(daily * pct / 100)
        for i in range(d.sick_days):
            day = d.sick_start + timedelta(days=i)
            require(day.year == year, "Переходящий на следующий год листок требует отдельной проверки")
            low = cash(floor / calendar.monthrange(day.year, day.month)[1])
            amount = low if d.seniority < 6 else max(insured, low)
            if i < 3:
                own += amount
            else:
                fund += amount
        details.update({"Больничный за счёт работодателя": own, "Оценка выплаты СФР до НДФЛ": fund})
    return leave, own, details


class Month(Strict):
    month: int = Field(ge=1, le=12)
    expense: Literal["20", "23", "25", "26", "44"]
    project: str = Field("", max_length=180)
    code: str = Field(min_length=1, max_length=64)
    version: int
    key: UUID
    confirm: bool = False


class Payroll(Month):
    kind: Literal["pay"]
    name: str = Field(min_length=2, max_length=180)
    tariff: Literal["general", "sme", "nko"] = "general"
    eligible: bool = False
    leave_days: int = Field(default=0, ge=0, le=120)
    leave_pay: Money = 0
    full: int = Field(default=12, ge=0, le=12)
    partial: str = Field("", max_length=120)
    minimum: bool = False
    sick_days: int = Field(default=0, ge=0, le=365)
    sick_start: date | None = None
    seniority: int | None = Field(default=None, ge=0, le=900)
    earn1: Money | None = None
    earn2: Money | None = None
    factor: Annotated[D, Field(ge=1, le=3, decimal_places=3)] | None = None
    share: D = Field(default=D(1), gt=0, le=1, decimal_places=4)
    salary: Money
    days: int = Field(ge=1, le=31)
    worked: int = Field(ge=0, le=31)
    bonus: Money = 0
    regional: Money = 0
    deduction: Money = 0
    advance: Money = 0
    injury: D = Field(ge=0, le=20, decimal_places=3)
    director: bool = False
    opening: Money = 0
    north: Money = 0
    contributions: Money = 0


class Asset(Month):
    kind: Literal["asset"]
    residual: Money
    months: int = Field(ge=1, le=1200)


def history(rows):
    return sorted(
        [
            dict(id=r.id, month=r.day.month, **r.lines[0]["calculation"])
            for r in active(rows)
            if r.lines and "calculation" in r.lines[0]
        ],
        key=lambda v: v["month"],
        reverse=True,
    )


def calculate(db, p, actor, rows, d):
    require(d.version == max((r.id for r in rows), default=0), "Учёт изменился, обновите данные.", 409)
    end = last_day(p.year, d.month)
    ref = d.kind + ":" + d.code.casefold()
    previous = next((v for v in history(rows) if v["ref"] == ref), None)
    require(
        not previous or previous["month"] < d.month,
        "Этот или более поздний месяц уже рассчитан. Исправляйте через сторно.",
        409,
    )
    lines = []

    def add(dt, ct, amount, analytic=""):
        if amount:
            lines.append(dict(debit=dt, credit=ct, amount=amount, tax="none", analytic=analytic))

    bases = {}
    party = ""
    if isinstance(d, Payroll):
        require(p.year in MROT, "Тарифы зарплаты настроены для 2026–2027")
        require(d.worked <= d.days, "Отработано больше нормы. Сверхурочные считайте отдельно.")
        require(not d.director or p.settings["entity"] == "ooo", "Минимальная база директора здесь только для ООО")
        party = d.name
        if previous:
            require(previous["inputs"]["name"] == party, "Проверьте ФИО и табельный номер")
            require(not (d.opening or d.north or d.contributions), "Базы до расчёта уже взяты из предыдущего месяца")
            prior, region, ins = map(D, previous["bases"])
        else:
            prior, region, ins = d.opening, d.north, d.contributions
        leave, own, details = benefits(p.year, d)
        basic = cash(d.salary * d.worked / d.days) + d.bonus + leave + own
        require(basic >= d.deduction, "Вычет превышает основную базу")
        gross = basic + d.regional
        taxable = prior + basic - d.deduction
        north = region + d.regional
        base = ins + max(gross - own, MROT[p.year] if d.director else 0)
        tax = ndfl(taxable) - ndfl(prior) + ndfl(north, True) - ndfl(region, True)
        fee = contributions(p, d, ins, base)
        accident = cash((gross - own) * d.injury / 100)
        net = gross - tax - d.advance
        require(net >= 0, "Аванс и удержания превышают начисление")
        bases = [str(x) for x in (taxable, north, base)]
        title = "Зарплата"
        results = {
            **details,
            "Начислено": gross,
            "НДФЛ": tax,
            "За вычетом аванса и НДФЛ": net,
            "Единые взносы": fee,
            "Травматизм": accident,
            "Расходы работодателя": gross + fee + accident,
            "Основная база с января": taxable,
            "Районная база с января": north,
            "База взносов с января": base,
        }
        add(d.expense, "70", gross - leave - own)
        add(d.expense, "70", leave)
        add(d.expense, "70", own)
        add("70", "68.01", tax)
        add(d.expense, "69.09", fee)
        add(d.expense, "69.11", accident)
    else:
        title = "Амортизация"
        detail = analytics(rows, 1, d.month)["detail"]

        def balance(prefix):
            return sum(r[8] - r[9] for r in detail if r[0][:2] == prefix and r[2] == d.code and r[3] == d.project) / D(
                100
            )

        initial = balance("01")
        accumulated = -balance("02")
        require(
            initial > 0 and 0 <= accumulated <= initial,
            "Сверьте стоимость по 01 и амортизацию по 02. Номер и проект должны совпадать.",
        )
        value = initial - accumulated
        charge = cash(max(D(0), value - d.residual) / d.months)
        results = {
            "Стоимость по 01": initial,
            "Накоплено по 02": accumulated,
            "Балансовая стоимость": value,
            "Амортизация месяца": charge,
            "Стоимость после начисления": value - charge,
        }
        add(d.expense, "02", charge, d.code)
    meta = dict(
        ref=ref,
        inputs=d.model_dump(mode="json", exclude={"key", "confirm", "version"}),
        bases=bases,
        results={k: str(v) for k, v in results.items()},
    )
    if d.confirm:
        require(end <= today(), "Подтвердите начисление после завершения месяца")
        require(lines, "Нет сумм для проведения")
        doc = Document(
            key=d.key,
            day=end,
            number=f"{title}-{d.month:02}-{d.code}",
            memo=title + " за " + end.strftime("%m.%Y"),
            party=party,
            project=d.project,
            lines=lines,
        )
        row = post(db, p, actor, doc, rows)
        row.lines = [{**row.lines[0], "calculation": meta}, *row.lines[1:]]
        db.commit()
    return dict(**meta, lines=lines)
