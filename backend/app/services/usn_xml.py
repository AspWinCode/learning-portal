"""КНД 1152017, приказ ФНС ЕД-7-3/1017@, приложение 3. Unsigned primary return."""

from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from lxml import etree as xml
from pydantic import Field
from app.services.books import Strict, analytics, require, today
from app.services.book_calc import rub, cash


# NO_USN_1_030_00_05_09_01 from the public schema mirror (converted to UTF-8)
# https://git.ruodoo.ru/ruodoo-public/public/src/commit/dd10b7dde5935d4da35943e7ec9a26d169b9bee6/rsbu_fns_reporting/data/schemas/NO_USN_1_030_00_05_09_01.xsd
def schema():
    return xml.XMLSchema(
        xml.parse(
            str(Path(__file__).with_name("NO_USN_1_030_00_05_09_01.xsd")),
            xml.XMLParser(resolve_entities=False, no_network=True),
        )
    )


class Tax(Strict):
    reductions: list[int] = Field(default_factory=lambda: [0] * 4, min_length=4, max_length=4)
    payroll: bool
    loss: int = Field(default=0, ge=0, lt=10**12)
    fixed: int = Field(default=0, ge=0, lt=10**12)
    extra: int = Field(default=0, ge=0, lt=10**6)
    past: int = Field(default=0, ge=0, lt=10**6)
    rate: Decimal = Field(gt=0, le=15, decimal_places=1)
    version: int


class Return(Tax):
    office: str = Field(pattern=r"^[0-9]{4}$")
    oktmo: str = Field(pattern=r"^[0-9]{8}([0-9]{3})?$")
    kpp: str = Field(default="", max_length=9)
    organization: str = Field(default="", max_length=1000)
    surname: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=60)
    middle: str = Field(default="", max_length=60)
    checked: bool


def tax(p, rows, d):
    require(d.version == max((r.id for r in rows), default=0), "Обновите данные учёта", 409)
    s = p.settings
    require(s["regime"] in ("usn", "net") and p.year in (2025, 2026), "Поддержана УСН 2025–2026")
    net = s["regime"] == "net"
    ip = s["entity"] == "ip"
    require(d.rate <= (15 if net else 6), "Проверьте ставку УСН")
    require(d.payroll or (ip and "yes" not in (s["employees"], s["contracts"])), "Проверьте выплаты физлицам в профиле")
    require(not d.loss or net, "Перенос убытков только для доходов минус расходов")
    require(
        all(0 <= x < 10**12 for x in d.reductions) and sorted(d.reductions) == d.reductions,
        "Укажите допустимые уменьшения нарастающим итогом",
    )
    require(not net or not any(d.reductions), "Учитывайте взносы в расходах, без повторного уменьшения")
    own = d.fixed + d.extra + d.past
    require(not own or ip, "Личные взносы только для ИП")
    result = []
    prev = 0
    for i in range(4):
        summary = analytics(rows, 1, (i + 1) * 3)["tax_summary"]
        income, expense = next(((a, b) for k, a, b in summary if not k), (0, 0))
        require(min(income, expense) >= 0, "Отрицательный итог доходов или расходов. Сверьте возвраты.")
        inc, exp = rub(Decimal(income) / 100), rub(Decimal(expense) / 100)
        base = inc - exp if net else inc
        if i == 3:
            require(d.loss <= max(0, base), "Переносимый убыток превышает положительную базу")
            base -= d.loss
        computed = rub(max(0, base) * d.rate / 100)
        minimum = rub(Decimal(inc) / 100) if net and i == 3 else 0
        deduction = min(d.reductions[i], computed // 2 if d.payroll else computed)
        total = max(minimum, computed - deduction)
        result.append(
            dict(
                income=inc,
                expense=exp,
                base=base,
                computed=computed,
                minimum=minimum,
                deduction=deduction,
                total=total,
                change=total - prev,
            )
        )
        prev = total
    estimate = None
    if ip and p.year == 2026 and not s["patents"]:
        estimate = min(321818, cash(max(0, Decimal(income - expense if net else income) / 100 - 300000) / 100))
    return dict(periods=result, additional=estimate, own=own)


def valid_inn(n):
    def digit(w):
        return sum(int(a) * b for a, b in zip(n, w)) % 11 % 10

    w = [2, 4, 10, 3, 5, 9, 4, 6, 8]
    if not n.isascii() or not n.isdigit() or not int(n):
        return False
    if len(n) == 10:
        return digit(w) == int(n[-1])
    return len(n) == 12 and digit([7] + w) == int(n[-2]) and digit([3, 7] + w) == int(n[-1])


def declaration(p, rows, d):
    require(not analytics(rows)["unbalanced"], "Сверьте начальное сальдо перед выгрузкой.")
    require(
        all(v.isprintable() for v in (d.surname, d.name, d.middle, d.organization, d.kpp)),
        "Проверьте символы в реквизитах",
    )
    figures = tax(p, rows, d)
    q = figures["periods"]
    end = q[-1]
    s = p.settings
    ip = s["entity"] == "ip"
    net = s["regime"] == "net"
    require(
        d.checked and valid_inn(p.inn) and int(d.office) and int(d.oktmo),
        "Сверьте ИНН, ИФНС, ОКТМО и подтвердите условия.",
    )
    require(
        d.rate == (15 if net else 6) and not s["patents"] and s["funds"] != "yes",
        "XML только для обычной ставки без патентов и целевых поступлений",
    )
    require(not any(a[1] or a[2] or a[3] for a in analytics(rows)["funds"]), "Для целевых средств нужен раздел 3")
    require(ip or (len(d.kpp) == 9 and d.kpp.isdigit() and d.organization), "Укажите КПП и полное название организации")
    require(figures["own"] <= (end["expense"] if net else end["deduction"]), "Взносы ИП превышают учтённую сумму")
    require(
        not ip or d.payroll or net or figures["own"] == end["deduction"],
        "Расшифруйте использованные взносы ИП без работников",
    )
    now = today()
    ident = f"NO_USN_{d.office}_{d.office}_{p.inn}{'' if ip else d.kpp}_{now:%Y%m%d}_{uuid4()}"
    root = xml.Element("Файл", ИдФайл=ident, ВерсПрог="LMS 1.0", ВерсФорм="5.09")
    add = xml.SubElement
    doc = add(
        root,
        "Документ",
        КНД="1152017",
        ДатаДок=now.strftime("%d.%m.%Y"),
        Период="34",
        ОтчетГод=str(p.year),
        КодНО=d.office,
        НомКорр="0",
        ПоМесту="120" if ip else "210",
    )
    np = add(doc, "СвНП")
    sign = add(doc, "Подписант", ПрПодп="1")
    if ip:
        person = add(np, "НПФЛ", ИННФЛ=p.inn)
    else:
        add(np, "НПЮЛ", НаимОрг=d.organization, ИННЮЛ=p.inn, КПП=d.kpp)
        person = sign
    fio = add(person, "ФИО", Фамилия=d.surname, Имя=d.name)
    if d.middle:
        fio.set("Отчество", d.middle)
    usn = add(doc, "УСН", ОбНал="2" if net else "1")
    due = add(
        usn,
        "СумНалПУ_СмНП" if net else "СумНалПУ_НП",
        ОКТМО=d.oktmo,
        АвПУКв=str(q[0]["change"]),
        АвПУУменПг=str(q[1]["change"]),
        АвПУУмен9м=str(q[2]["change"]),
    )
    if net:
        add(due, "НалПУМин" if end["minimum"] > end["computed"] and end["change"] > 0 else "НалПУУменПер").text = str(
            end["change"]
        )
        calc = add(due, "РасчНал2", ИсчислМин=str(end["minimum"]))
        if d.loss:
            calc.set("УбытПред", str(d.loss))
    else:
        due.set("НалПУУменПер", str(end["change"]))
        calc = add(due, "РасчНал1", ПризНП="1" if d.payroll else "2")

    def amounts(title, key):
        add(calc, title, **{"СумЗа" + suffix: str(v[key]) for suffix, v in zip(["Кв", "Пг", "9м", "НалПер"], q)})

    amounts("Доход", "income")
    if net:
        amounts("Расход", "expense")
        amounts("НалБазаУбыт", "base")
    add(calc, "Ставка", **{"Ставка" + a: f"{d.rate:.1f}" for a in ("Кв", "Пг", "9м", "НалПер")})
    amounts("Исчисл", "computed")
    if not net:
        amounts("УменНал", "deduction")
    if ip:
        add(
            calc,
            "Стр223Разд2.2" if net else "Стр143Разд2.1.1",
            ФиксРазм=str(d.fixed),
            ДохПрев300=str(d.extra + d.past),
            РасПерТекГод=str(d.extra),
            РасПерПредГод=str(d.past),
        )
    require(schema().validate(root), "XML не прошёл XSD 5.09. Проверьте данные плательщика и суммы.")
    try:
        data = ('<?xml version="1.0" encoding="windows-1251"?>\n' + xml.tostring(root, encoding="unicode")).encode(
            "cp1251"
        )
    except UnicodeEncodeError:
        require(False, "Используйте символы Windows-1251 в реквизитах")
    return ident + ".xml", data
