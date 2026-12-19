"""Working tax reconciliations. Ledger amounts in kopecks, calculated taxes in roubles."""

from decimal import Decimal as D
from typing import Literal
from pydantic import Field
from app.services.books import analytics, require, Strict
from app.services.book_calc import rub, cash, ndfl, Money


class Options(Strict):
    version: int
    quarter: int = Field(ge=1, le=4)
    pro20: bool = False
    loss: Money = 0
    contributions: int = Field(default=0, ge=0, le=999999999)
    used_usn: int = Field(default=0, ge=0, le=999999999)
    used_psn: int = Field(default=0, ge=0, le=999999999)
    potential: Money | None = None
    forecast: Money | None = None
    price: int | None = None
    psn: Money | None = None
    amount: Money = 0
    rate: Literal[0, 5, 7, 10, 22] = 22
    included: bool = True


def vat_quarters(rows):
    out = []
    opening = {r.id for r in rows if r.kind == "opening"}
    for q in range(4):
        sales = deductions = other = 0
        for r in rows:
            if (r.day.month - 1) // 3 != q or r.kind == "opening" or r.reverses_id in opening:
                continue
            for line in r.lines:
                dt, ct, a = line["debit"], line["credit"], line["cents"]
                if ct == "68.02":
                    if dt in ("90.03", "91.02"):
                        sales += a
                    else:
                        other += 1
                elif dt == "68.02":
                    if ct[:2] == "19":
                        deductions += a
                    elif ct not in ("51", "68.90"):
                        other += 1
        tax = rub(D(sales) / 100) - rub(D(deductions) / 100)
        installment = max(tax, 0) // 3
        out.append([q + 1, sales, deductions, tax, installment, installment, max(tax, 0) - 2 * installment, other])
    return out


def forecast(p, d):
    """Scenario only, no tax elections, no automatic changes to registers."""
    if d.forecast is None:
        return {}
    s = p.settings
    turnover = d.forecast
    require(s["employees"] == s["contracts"] == "no", "Прогноз предназначен для работы без наёмных работников и ГПХ")
    require(turnover <= 15000000, "Сначала проверьте НДС и право на патент. Прогноз ограничен выручкой до 15 млн ₽.")
    simplified = rub(turnover * D(".06"))
    if s["entity"] == "ooo":
        director = cash(D(28935) * 12 * D(".30"))
        ordinary = director + simplified - min(simplified // 2, int(director))
        auto = rub(turnover * D(".08")) + 3160
        return {
            "Взносы директора на УСН": director,
            "УСН с взносами": ordinary,
            "АУСН с травматизмом": auto,
            "Разница в пользу АУСН": ordinary - auto,
        }
    require(s["entity"] == "ip", "Сверьте форму плательщика")

    def fees(base):
        return 61154 + min(342923, cash(max(D(0), base - 300000) / 100))

    full = fees(turnover)
    ordinary = full + max(0, simplified - int(full))
    result = {"УСН без патента со взносами": ordinary}
    if d.price is not None and d.psn is not None and d.potential is not None:
        require(
            d.price > 0 and d.potential > 0 and 0 < d.psn <= turnover,
            "Проверьте цену, потенциальный доход и долю выручки по патенту.",
        )
        other = turnover - d.psn
        combined = fees(other + d.potential)
        share = rub(int(combined) * other / turnover)
        usn = max(0, rub(other * D(".06")) - share)
        patent = max(0, d.price - (int(combined) - share))
        total = usn + patent + combined
        result.update(
            {
                "Взносы при совмещении": combined,
                "Остаток УСН": usn,
                "Остаток ПСН": patent,
                "УСН и ПСН со взносами": total,
                "Разница в пользу совмещения": ordinary - total,
            }
        )
    return result


def calculate(p, rows, d):
    require(d.version == max((r.id for r in rows), default=0), "Обновите данные учёта", 409)
    require(p.year in (2026, 2027), "Расчёты настроены для 2026–2027")
    s = p.settings
    regime = s["regime"]
    ip = s["entity"] == "ip"
    result = {}
    warnings = []
    periods = []
    stats = analytics(rows)

    def unit(n):
        return D(n) / 100

    income = sum(unit(a) for k, a, b in stats["tax_summary"] if not k)
    patents = sum(unit(a) for k, a, b in stats["tax_summary"] if k)
    if regime == "ausn":
        carry = D(0)
        for m in range(1, 13):
            turn = sum(unit(row[5]) for row in stats["tax"] if not row[4] and int(row[0][5:7]) == m)
            if m < int(s["start"][5:7]):
                if turn:
                    warnings.append("В регистре есть доход до перехода на АУСН. Сверьте его отдельно.")
                continue
            base = max(D(0), turn + carry)
            carry = min(D(0), turn + carry)
            periods.append([m, turn, base, rub(base * D(".08"))])
        result["Оценка АУСН за отмеченные месяцы"] = sum(x[3] for x in periods)
        result["Доходы с даты начала контроля"] = sum(x[1] for x in periods)
        if result["Доходы с даты начала контроля"] > 60000000:
            warnings.append("Превышено 60 млн ₽. Проверьте утрату права на АУСН.")
        result["Травматизм за полный год по организации"] = 2959 if p.year == 2026 else 3160
    elif regime == "osno":
        prev = 0
        for q in range(1, 5):
            inc, exp = next(
                ((unit(a), unit(b)) for k, a, b in analytics(rows, 1, q * 3)["tax_summary"] if not k), (D(0), D(0))
            )
            if ip:
                cost = cash(inc * D(".20")) if d.pro20 else exp
                base = max(D(0), inc - cost)
                levy = ndfl(base)
            else:
                cost = exp + min(d.loss, max(D(0), inc - exp) / 2)
                base = max(D(0), inc - cost)
                fed, local = rub(base * D(".08")), rub(base * D(".17"))
                levy = fed + local
            periods.append([q, inc, cost, base, levy, levy - prev])
            prev = levy
        if ip:
            result["НДФЛ без профессионального вычета"] = ndfl(max(0, inc))
            result["Снижение НДФЛ от вычета"] = result["НДФЛ без профессионального вычета"] - levy
            if d.pro20 and exp:
                warnings.append(
                    "В регистре есть расходы. Расчёт с нормативом 20% только для сравнения, расходы повторно не вычитаются."
                )
        else:
            result.update({"Федеральный бюджет": fed, "Региональный бюджет": local})
    elif regime in ("usn", "net", "psn"):
        limit = 20000000 if p.year == 2026 else 15000000
        result.update(
            {
                "Доход по основному режиму": income,
                "Доход по патентам": patents,
                "До контрольного порога": limit - income - patents,
            }
        )
        if income + patents >= limit:
            warnings.append(
                "Порог достигнут. Срочно проверьте право на ПСН и обязанность по НДС с учётом дат и прошлогоднего дохода."
            )
        if regime == "usn":
            costs = s["patents"]
            require(min(income, patents) >= 0, "Сверьте возвраты в налоговом регистре")
            amount = rub(income * D(".06"))
            price = sum(v["cost"] or 0 for v in costs)
            if any(not v["cost"] for v in costs):
                warnings.append("Не все цены патентов указаны. Итог по ПСН неполный.")
            solo = ip and s["employees"] == s["contracts"] == "no"
            factor = 1 if solo else 2
            limit_usn = amount // factor
            limit_psn = price // factor
            if not ip or not costs:
                usn = d.contributions
            else:
                usn = rub(d.contributions * income / (income + patents)) if income + patents else 0
            psn = d.contributions - usn if costs and income + patents else 0
            if costs and not income + patents:
                warnings.append("Без дохода по двум режимам распределение взносов требует отдельного решения.")
            require(
                d.used_usn + d.used_psn <= d.contributions and d.used_usn <= limit_usn and d.used_psn <= limit_psn,
                "Уже использованные суммы превышают взносы или лимит уменьшения",
            )
            free = d.contributions - d.used_usn - d.used_psn
            extra_usn = min(free, max(0, min(limit_usn, usn) - d.used_usn))
            extra_psn = min(free - extra_usn, max(0, min(limit_psn, psn) - d.used_psn))
            result.update(
                {
                    "УСН 6% до уменьшения": amount,
                    "Патенты по документам": price,
                    "Дополнительно можно зачесть на УСН": extra_usn,
                    "Дополнительно можно зачесть на ПСН": extra_psn,
                    "Налог после возможного уменьшения": amount
                    + price
                    - d.used_usn
                    - d.used_psn
                    - extra_usn
                    - extra_psn,
                }
            )
            if ip:
                result["Фиксированные взносы ИП за полный год"] = 57390 if p.year == 2026 else 61154
                if costs and d.potential is None:
                    warnings.append("Для расчёта 1% внесите потенциальный доход за сроки патентов из документов.")
                else:
                    result["Дополнительный взнос 1%"] = min(
                        321818 if p.year == 2026 else 342923,
                        cash(max(0, income + ((d.potential or 0) if costs else 0) - 300000) / 100),
                    )
    vat = cash(d.amount * d.rate / (100 + d.rate if d.included else 100))
    quarter = vat_quarters(rows)[d.quarter - 1]
    if quarter[-1]:
        warnings.append("Есть нестандартные записи по 68.02. Включите их при ручной сверке.")
    if d.rate in (5, 7) and quarter[2]:
        warnings.append(
            "При ставках 5/7% проверьте правомерность каждого вычета. Обычный входной НДС не уменьшает налог."
        )
    return dict(
        comparison=forecast(p, d),
        results=result,
        periods=periods,
        vat=quarter,
        invoice=[d.amount - vat if d.included else d.amount, vat, d.amount if d.included else d.amount + vat],
        warnings=warnings,
    )
