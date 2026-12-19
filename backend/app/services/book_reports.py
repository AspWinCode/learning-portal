"""Owner-only working papers. XLSX is for reconciliation, not an agency submission."""

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from app.models import AccountingProfile, AccountingTask, BookPackage, User, UserRole
from app.services.accounting import IRK, CLOSED, today
from app.services.books import analytics, closed_month, differences, entries, sources, ROLES


def report_range(task):
    if task and task.code.startswith("notice-") and task.code[-1] in "123":
        return 1, 3 * int(task.code[-1])
    if task and task.code in ("vat1", "vat2", "vat3", "vat4"):
        end = int(task.code[-1]) * 3
        return end - 2, end
    return 1, 12


def workbook(p, rows, issues, first, last, task=None, feed=None):
    data = analytics(rows, first, last)
    wb = Workbook()
    wb.remove(wb.active)

    def table(name, header, values, money=()):
        sheet = wb.create_sheet(name)
        sheet.freeze_panes = "B2"
        sheet.sheet_view.showGridLines = False
        for i, items in enumerate([header, *values], 1):
            for j, value in enumerate(items, 1):
                cell = sheet.cell(i, j)
                if i > 1 and j in money and value is not None:
                    cell.value = Decimal(value) / 100
                    cell.number_format = "#,##0.00;[Red](#,##0.00);0.00"
                elif isinstance(value, str):
                    cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
                    cell.data_type = "s"
                else:
                    cell.value = value
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=11, color="FFFFFF" if i == 1 else "273245", bold=i == 1)
                if i == 1 or i % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="483465" if i == 1 else "F1EFF8")
            sheet.row_dimensions[i].height = 36 if i == 1 else (56 if name == "Проверка" else 34)
        for i, h in enumerate(header, 1):
            sheet.column_dimensions[get_column_letter(i)].width = (
                80
                if name == "Проверка" and i == 2
                else 38
                if h in ("Содержание", "Счёт и название", "Основание", "Показатель", "Статья", "Объект")
                else 22
            )
        sheet.auto_filter.ref = sheet.dimensions
        sheet.print_title_rows = "1:1"
        return sheet

    settings = p.settings
    scope = [r for r in rows if first <= r.day.month <= last]
    channel = task.channel if task else "registers"
    instruction = {
        "nko": "Сопоставьте поступления и расходы с целями программ. Перенесите сведения в форму Минюста, проверьте все нефинансовые разделы.",
        "books": "Сверьте сальдо, оценочные обязательства, сравнительные показатели и состав бухгалтерской отчётности.",
        "stat": "Сверьте назначенные формы и указания Росстата. Подберите показатели по соответствующему периоду.",
        "sfr": "Проверьте кадровые документы, СНИЛС, даты и подраздел ЕФС-1. Одних сумм начисления недостаточно.",
        "vat": "Нужны счета-фактуры, книги покупок и продаж. Уточните канал передачи НДС, сервис НБО эту декларацию не принимает.",
        "usn": "Сверьте поквартальные итоги без ПСН, ставку, льготы, вычеты, авансы и округление. Заполните декларацию в официальном сервисе.",
    }.get(
        channel, "Сверьте первичные документы и правила учёта. Используйте форму ведомства за соответствующий период."
    )
    checks = [
        ["Назначение", task.title if task else "Учётные регистры"],
        ["Статус", "Рабочая сверка в рублях. Не является подписанным регистром, декларацией или файлом для отправки."],
        ["Плательщик", settings["name"] + " · ИНН " + p.inn],
        [
            "Период",
            f"{first:02d}–{last:02d} / {p.year}. "
            + (
                "Для ручной задачи приведены данные за год, период уточните."
                if task and task.code.startswith("manual:")
                else ""
            ),
        ],
        ["Сформировано", datetime.now(IRK).strftime("%d.%m.%Y %H:%M (Иркутск)")],
        ["Ответственный", settings.get("responsible") or "Владелец"],
        ["Регион", settings.get("region") or "Не указан"],
        ["Действие", instruction],
        ["Контроль", f"Закрыто месяцев с января: {closed_month(rows)}. Расхождений по журналу за год: {len(issues)}."],
        [
            "Подтверждение",
            "Проверьте подпись в кабинете и загрузите итоговый протокол в карточку задачи. Отправка не равна приёму.",
        ],
    ]
    if task:
        checks.extend([["Задача", f"№ {task.id} · срок {task.due:%d.%m.%Y}"], ["Основание", task.reason]])
    if feed:
        checks.append(
            [
                "Точка •" + feed.mask,
                "Проверьте синхронизацию выписки"
                if feed.error or not feed.through
                else "Выписка по " + str(feed.through) + ". Проверьте непроведённые операции на листе сверки.",
            ]
        )
    elif not settings["accounts"]:
        checks.append(["Важно", "Отсутствует привязка счетов финансового журнала. Полнота сверки не установлена."])
    if not data["journal"] or closed_month(rows) < last or issues or data["unbalanced"]:
        checks.append(
            [
                "Внимание",
                "Данные предварительные. Проверьте незакрытые месяцы, входящие остатки, первичку и все неразобранные операции.",
            ]
        )
    if task:
        from app.services.book_drafts import draft

        form = draft(p, rows, issues, feed, task)
        checks.extend([["Блокировка", note] for note in form["blocks"]])
        checks.append(["Ручная проверка", form["check"]])
        table(
            "Черновик отчёта",
            ["Показатель", "Значение", "Сумма, руб."],
            [
                ["Плательщик", settings.get("legal_name") or settings["name"], None],
                ["ИНН", p.inn, None],
                ["Отчёт", task.title, None],
                ["Период", form["period"], None],
                ["Статус", "Предварительно" if form["blocks"] else "К ручной проверке", None],
            ]
            + [[k, "По регистрам", v] for k, v in form["values"].items()],
            [3],
        )
    table("Проверка", ["Показатель", "Пояснение"], checks)
    cols = ["Начало Дт", "Начало Кт", "Оборот Дт", "Оборот Кт", "Конец Дт", "Конец Кт"]
    trial = data["trial"]
    table(
        "ОСВ",
        ["Счёт", "Статья", *cols],
        trial + [["Итого", "", *[sum(line[i] for line in trial) for i in range(2, 8)]]],
        range(3, 9),
    )
    table(
        "Проводки",
        [
            "Дата",
            "Документ",
            "Содержание",
            "Контрагент",
            "Проект",
            "Дебет",
            "Кредит",
            "Сумма",
            "Объект",
            "Количество",
            "Единица",
            "Учет",
            "Патент",
            "ID",
        ],
        data["journal"],
        [8],
    )
    table(
        "Аналитика",
        ["Счёт", "Контрагент", "Объект", "Проект", *cols, "Количество", "Единица"],
        data["detail"],
        range(5, 11),
    )
    table(
        "Доходы и расходы",
        ["Дата", "Документ", "Содержание", "Контрагент", "Патент", "Доход", "Расход", "ID"],
        data["tax"],
        [6, 7],
    )
    performance = data["performance"]
    table(
        "Финансовый результат",
        ["Счёт без закрытия", "Кредит", "Дебет", "Разница"],
        performance + [["Итого", *[sum(line[i] for line in performance) for i in range(1, 4)]]],
        [2, 3, 4],
    )
    balances = {}
    for code, _, _, _, dt, ct, _, _, end_dt, end_ct, *_ in data["detail"]:
        if code == "00":
            continue
        values = balances.setdefault(code[:2], [0] * 4)
        for i, amount in enumerate((dt, ct, end_dt, end_ct)):
            values[i] += amount
    table(
        "Развёрнутое сальдо",
        ["Счёт по аналитике", "Начало Дт", "Начало Кт", "Конец Дт", "Конец Кт"],
        [[code, *v] for code, v in sorted(balances.items())]
        + [["Итого", *[sum(v[i] for v in balances.values()) for i in range(4)]]],
        range(2, 6),
    )
    by_quarter = []
    for q in range(1, 5):
        if q * 3 < first or q * 3 > last:
            continue
        figures = analytics(rows, first, q * 3)
        for patent, inc, exp in figures["tax_summary"]:
            by_quarter.append([f"{first:02d}–{q * 3:02d}", patent or "Основной режим", inc, exp, inc - exp])
    table("Нарастающим итогом", ["Месяцы", "Патент / режим", "Доход", "Расход", "Разница"], by_quarter, [3, 4, 5])
    table(
        "Целевые средства",
        ["Программа", "Начало", "Поступило по Кт 86", "Списано по Дт 86", "Остаток"],
        data["funds"],
        range(2, 6),
    )
    for title, accounts in [
        ("Расчёты", ("60", "62", "66", "67", "71", "73", "75", "76")),
        ("Персонал", ("70", "68", "69")),
        ("Активы", ("01", "02", "04", "05", "08", "10", "41", "43")),
    ]:
        table(
            title,
            ["Счёт", "Контрагент", "Объект", "Проект", *cols, "Количество", "Единица"],
            [line for line in data["detail"] if line[0][:2] in accounts],
            range(5, 11),
        )
    table(
        "Документы",
        [
            "ID",
            "Дата",
            "Номер",
            "Операция",
            "Содержание",
            "Контрагент",
            "Проект",
            "ID в журнале",
            "Автор ID",
            "Записано по Иркутску",
        ],
        [
            [
                r.id,
                r.day.isoformat(),
                r.number,
                ROLES[r.kind],
                r.memo,
                r.party,
                r.project,
                (r.source or {}).get("id"),
                r.author_id,
                r.created_at.astimezone(IRK).strftime("%d.%m.%Y %H:%M"),
            ]
            for r in scope
        ],
    )
    table(
        "Сверка за год",
        [
            "ID",
            "Дата",
            "Контрагент",
            "Сумма",
            "Состояние",
            "Счёт",
            "Направление",
            "Назначение",
            "Операция в банке",
            "Автокатегория",
            "Основание",
        ],
        [
            [
                s["id"],
                s["day"],
                s["party"],
                s["cents"],
                {"new": "Не разобрано", "changed": "Изменено", "missing": "Источник недоступен"}[s["issue"]],
                s.get("account"),
                {"income": "Поступление", "expense": "Списание"}.get(s.get("direction"), "Перевод"),
                s.get("description"),
                s.get("reference"),
                s.get("label"),
                s.get("reason"),
            ]
            for s in issues
        ],
        [4],
    )
    from app.services.regimes import vat_quarters

    if p.year >= 2026 and (settings["vat"] == "yes" or settings["regime"] == "osno"):
        table(
            "НДС за год",
            [
                "Квартал",
                "Начислено",
                "Вычеты",
                "Итог, руб.",
                "1-я доля, руб.",
                "2-я доля, руб.",
                "3-я доля, руб.",
                "Проверить строк",
            ],
            vat_quarters(rows),
            [2, 3],
        )
    if settings["entity"] == "ano":
        table(
            "Источники АНО",
            ["Проект", "Дата", "Основание", "Контрагент", "Кредит 86", "Дебет 86", "ID"],
            [
                [v[4], v[0], v[1], v[3], v[7] if v[6][:2] == "86" else 0, v[7] if v[5][:2] == "86" else 0, v[-1]]
                for v in data["journal"]
                if "86" in (v[5][:2], v[6][:2])
            ],
            [5, 6],
        )
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def prepare(db, p, task, author, rows, issues):
    first, last = report_range(task)
    # Include account mapping, changed bank rows, corrections and report scope in the version key.
    from app.services.book_bank import feed_for

    feed = feed_for(db, p)
    payload = [
        4,
        [feed.revision, feed.error, str(feed.through)] if feed else None,
        p.revision,
        task.title,
        task.due.isoformat(),
        task.reason,
        [r.id for r in rows],
        issues,
    ]
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    existing = db.query(BookPackage).filter_by(task_id=task.id, digest=digest).first()
    if existing:
        return existing
    package = BookPackage(
        task_id=task.id, author_id=author, digest=digest, workbook=workbook(p, rows, issues, first, last, task, feed)
    )
    db.add(package)
    db.flush()
    return package


def prepare_due(db, p):
    tasks = (
        db.query(AccountingTask)
        .filter(
            AccountingTask.profile_id == p.id,
            AccountingTask.active.is_(True),
            AccountingTask.kind.in_(["report", "request"]),
            AccountingTask.state.notin_([*CLOSED, "sent"]),
            AccountingTask.due <= today() + timedelta(days=14),
        )
        .all()
    )
    if not tasks:
        return 0
    rows = entries(db, p)
    if not rows:
        from app.services.book_bank import feed_for

        if not feed_for(db, p):
            return 0
    issues = differences(rows, sources(db, p))
    for task in tasks:
        prepare(db, p, task, p.owner_id, rows, issues)
    return len(tasks)


def daily_packages():
    from app.database import SessionLocal
    import logging

    with SessionLocal() as db:
        ids = [
            i
            for (i,) in db.query(AccountingProfile.id)
            .join(User, User.id == AccountingProfile.owner_id)
            .filter(User.is_active.is_(True), User.role == UserRole.OWNER)
            .all()
        ]
    for profile_id in ids:
        try:
            with SessionLocal.begin() as db:
                p = db.query(AccountingProfile).filter_by(id=profile_id).with_for_update().first()
                if p:
                    prepare_due(db, p)
        except Exception:
            logging.getLogger(__name__).exception("Accounting workbook failed for profile %s", profile_id)
