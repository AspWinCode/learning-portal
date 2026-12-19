"""Report working figures in kopecks, never a submission status."""

from decimal import Decimal
from app.services import books
from app.services.book_calc import ndfl, rub


def draft(p, rows, issues, feed, task):
    from app.services.book_reports import report_range
    from app.services.regimes import vat_quarters

    first, last = report_range(task)
    code = task.code
    s = p.settings
    data = books.analytics(rows, first, last)
    end = books.last_day(p.year, last)
    blocks = []
    values = {}
    if books.closed_month(rows) < last:
        blocks.append(f"Закройте месяцы по {last:02d}.{p.year}")
    if not feed and not s["accounts"]:
        blocks.append("Подключите счета")
    if feed and (feed.error or not feed.checked or not feed.through or feed.through < end):
        blocks.append("Нужна полная выписка по конец периода")
    pending = sum(1 for x in issues if x["day"] <= end.isoformat())
    if pending:
        blocks.append(f"Сверьте операции с начала года · {pending}")
    if data["unbalanced"]:
        blocks.append("Исправьте начальное сальдо")
    if not data["journal"]:
        blocks.append("Подтвердите отсутствие оборотов и проверьте остатки")
    if code in ("ndfl", "usn-report") or code.startswith("notice-"):
        inc, exp = next(((a, b) for k, a, b in data["tax_summary"] if not k), (0, 0))
        values["Доходы без патента"] = inc
        values["Расходы по регистру"] = exp
        if min(inc, exp) < 0:
            blocks.append("Сверьте возвраты")
        elif s["regime"] == "osno":
            values["НДФЛ только по учтённой базе ИП"] = ndfl(Decimal(max(0, inc - exp)) / 100) * 100
        elif s["regime"] in ("usn", "net"):
            net = s["regime"] == "net"
            a, b = rub(Decimal(inc) / 100), rub(Decimal(exp) / 100)
            total = rub(Decimal(max(0, a - b if net else a)) * (15 if net else 6) / 100)
            if net and last == 12:
                total = max(total, rub(Decimal(a) / 100))
            values["УСН по обычной ставке до уменьшений"] = total * 100
        check = "Сверьте ставку, вычеты, авансы и прочие доходы. Расчёт нарастающим итогом."
    elif code in ("books", "minjust"):
        values["Деньги на конец периода"] = sum(
            r[6] - r[7] for r in data["trial"] if r[0][:2] in ("50", "51", "52", "55", "57")
        )
        values["Результат по счетам 90 и 91"] = data["result"]
        if s["entity"] == "ano":
            for i, name in enumerate(
                [
                    "Остаток целевых на начало",
                    "Целевые поступления",
                    "Использовано целевых",
                    "Остаток целевых на конец",
                ],
                1,
            ):
                values[name] = sum(r[i] for r in data["funds"])
            if s["funds"] != "no" and not data["funds"]:
                blocks.append("Уточните целевые средства и счёт 86")
        check = (
            "Сверьте программы, договоры и нефинансовые разделы Минюста"
            if code == "minjust"
            else "Проверьте баланс, оценочные обязательства и сравнительные данные"
        )
    elif code in ("vat1", "vat2", "vat3", "vat4"):
        q = vat_quarters(rows)[last // 3 - 1]
        values = {"Начислено": q[1], "Вычеты": q[2], "Итог НДС": q[3] * 100}
        if q[-1]:
            blocks.append("Уточните строки НДС")
        check = "Сверьте счета-фактуры и книги покупок и продаж"
    else:
        blocks.append("Нет автоматического сопоставления полей")
        check = "Заполните форму вручную по инструкции"
    return dict(
        title=task.title,
        id=task.id,
        period=f"{first:02d}–{last:02d}.{p.year}",
        blocks=blocks,
        values=values,
        check=check,
    )
