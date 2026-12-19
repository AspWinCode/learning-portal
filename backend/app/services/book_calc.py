"""Confirmed monthly calculations for standard payroll and straight-line depreciation."""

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


def insurance(base):
    return cash(min(base, 2979000) * D(".30") + max(0, base - 2979000) * D(".151"))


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
        require(p.year == 2026, "Тарифы зарплаты настроены для 2026 года")
        require(d.worked <= d.days, "Отработано больше нормы. Сверхурочные считайте отдельно.")
        require(not d.director or p.settings["entity"] == "ooo", "Минимальная база директора здесь только для ООО")
        party = d.name
        if previous:
            require(previous["inputs"]["name"] == party, "Проверьте ФИО и табельный номер")
            require(not (d.opening or d.north or d.contributions), "Базы до расчёта уже взяты из предыдущего месяца")
            prior, region, ins = map(D, previous["bases"])
        else:
            prior, region, ins = d.opening, d.north, d.contributions
        basic = cash(d.salary * d.worked / d.days) + d.bonus
        require(basic >= d.deduction, "Вычет превышает основную базу")
        gross = basic + d.regional
        taxable = prior + basic - d.deduction
        north = region + d.regional
        base = ins + max(gross, 27093 if d.director else 0)
        tax = ndfl(taxable) - ndfl(prior) + ndfl(north, True) - ndfl(region, True)
        fee = insurance(base) - insurance(ins)
        accident = cash(gross * d.injury / 100)
        net = gross - tax - d.advance
        require(net >= 0, "Аванс и удержания превышают начисление")
        bases = [str(x) for x in (taxable, north, base)]
        title = "Зарплата"
        results = {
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
        add(d.expense, "70", gross)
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
