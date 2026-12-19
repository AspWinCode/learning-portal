"""Owner calendar. These rules create reminders, never bank postings or filings."""

import calendar
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import or_
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import AccountingEvent, AccountingProfile, AccountingTask, OwnerWorkspaceNotification, User, UserRole

IRK = timezone(timedelta(hours=8))
CLOSED = ("confirmed", "excluded")
Answer = Literal["unknown", "yes", "no"]
Channel = Literal["fns", "usn", "patent", "ens", "sfr", "nko", "stat", "vat", "books", "internal", "osno"]


def today():
    return datetime.now(IRK).date()


class Patent(BaseModel):
    number: str = Field(min_length=1, max_length=40)
    start: date
    end: date
    cost: int | None = Field(default=None, gt=0, le=999999999)
    first_due: date | None = None


class ProfileInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=90)
    inn: str = Field(pattern=r"^[0-9]{10}([0-9]{2})?$")
    entity: Literal["ip", "ooo", "ano"]
    year: int = Field(ge=2025, le=2027)
    start: date
    region: str = Field(default="", max_length=100)
    regime: Literal["unknown", "usn", "net", "osno", "psn", "ausn", "other"]
    ogrn: str = Field("", pattern=r"^(?:[0-9]{13}|[0-9]{15})?$")
    kpp: str = Field("", pattern=r"^(?:[0-9]{9})?$")
    okpo: str = Field("", max_length=14)
    okved: str = Field("", max_length=16)
    legal_name: str = Field("", max_length=400)
    notes: str = Field("", max_length=800)
    plan: Literal["", "usn", "ausn"] = ""
    plan_date: date | None = None
    plan_sent: bool = False
    confirmed_regime: bool = False
    planned_patent: bool = False
    employees: Answer = "unknown"
    contracts: Answer = "unknown"
    vat: Answer = "unknown"
    funds: Answer = "unknown"
    patents: list[Patent] = Field(default_factory=list, max_length=30)
    accounts: list[int] = Field(default_factory=list, max_length=80)
    certificate: date | None = None
    responsible: str = Field(default="", max_length=100)
    revision: int = 0

    @model_validator(mode="after")
    def valid_profile(self):
        if self.start.year != self.year:
            raise ValueError("Начало контроля должно быть в выбранном году")
        if len(self.inn) != (12 if self.entity == "ip" else 10):
            raise ValueError("Для ИП укажите 12 цифр ИНН, для организаций — 10")
        if self.entity != "ip" and (self.regime == "psn" or self.patents):
            raise ValueError("Патенты доступны только для ИП")
        if self.regime == "ausn" and (self.entity != "ooo" or self.patents or self.start.day != 1):
            raise ValueError("Для АУСН ООО укажите начало месяца без совмещения режимов")
        if self.plan == "ausn" and self.entity != "ooo":
            raise ValueError("Переход на АУСН здесь настроен для ООО")
        numbers = set()
        for p in self.patents:
            if not p.number.strip() or p.number.strip() in numbers:
                raise ValueError("Укажите уникальные номера патентов")
            p.number = p.number.strip()
            numbers.add(p.number)
            if p.start.year != self.year or p.end.year != self.year or p.end < p.start:
                raise ValueError("Проверьте даты патента и год")
            if p.first_due and not p.start <= p.first_due <= p.end:
                raise ValueError("Первый платёж должен попадать в срок действия патента")
        return self


def workday(d):
    # Weekend rule for standard federal dates. Special December deadlines are handled separately.
    return d + timedelta(days=7 - d.weekday()) if d.weekday() >= 5 else d


def schedule(p: ProfileInput):
    result = {}
    y = p.year
    ip = p.entity == "ip"

    def add(key, due, title, kind, channel, reason):
        if due >= p.start:
            result[key] = dict(due=due, title=title, kind=kind, channel=channel, reason=reason)

    def review(key, title, channel, reason, due=None):
        add(key, due or p.start, title, "review", channel, reason)

    review(
        "opening",
        "Сверить начальные остатки и открытые требования",
        "internal",
        "Календарь начинается с выбранной даты. Проверьте незакрытые дела прошлых периодов, входящие ведомств и полномочия.",
    )
    review(
        "stat",
        "Проверить перечень Росстата по ИНН",
        "stat",
        "Требуются только назначенные формы. Перенесите сроки из актуального перечня в отдельные задачи.",
    )
    if p.regime in ("unknown", "other"):
        review(
            "regime",
            "Уточнить режим и обязательные формы",
            "fns",
            "Автоматических расчётов для этого режима нет. Добавьте сроки из кабинета вручную.",
        )
    if not p.confirmed_regime and p.regime not in ("unknown", "other"):
        result["regime-proof"] = dict(
            due=min(p.start, today()),
            kind="review",
            channel="fns",
            title="Подтвердить режим и дату перехода",
            reason="Проверьте уведомление и ответ ФНС. Для ИП на ОСНО переход на УСН обычно возможен с начала года. План в LMS ничего не меняет в ФНС.",
        )
    if ip and p.planned_patent and not p.patents:
        result["patent-plan"] = dict(
            due=min(today(), date(y, 12, 31)),
            kind="review",
            channel="patent",
            title="Проверить заявление и дату начала патента",
            reason="Подайте заявление минимум за 10 рабочих дней. До получения патента не переносите на него доходы.",
        )
    if p.plan:
        title = "АУСН 8%" if p.plan == "ausn" else "УСН 6%"
        result["plan"] = dict(
            due=min(p.start, today()) if p.start > today() else max(p.start, min(today(), date(y, 12, 31))),
            kind="review",
            channel="fns",
            title=(
                "Получить подтверждение перехода на "
                if p.plan_sent
                else "Проверить и подать уведомление о переходе на "
            )
            + title,
            reason="Плановая дата "
            + (str(p.plan_date) if p.plan_date else "не задана")
            + ". Это дата внутренней проверки. Подтвердите доступность режима, срок и результат в кабинете. Действующий режим не меняется автоматически.",
        )
    if p.entity == "ooo" and y >= 2026 and p.regime != "ausn":
        review(
            "director",
            "Сверить взносы директора и РСВ даже без выручки",
            "sfr",
            "С 2026 года проверьте базу за каждый месяц полномочий руководителя коммерческой организации и расчёты РСВ. При общем тарифе за полный месяц база не ниже федерального МРОТ.",
            max(p.start, min(today(), date(y, 12, 31))),
        )
    if p.regime == "ausn":
        review(
            "ausn-right",
            "Проверить право на АУСН",
            "internal",
            "Сверьте регион, среднюю численность до 5 человек, доход до 60 млн ₽, активы, виды деятельности, счета только в уполномоченных банках и безналичные выплаты.",
        )
    if p.vat == "unknown" and p.regime != "ausn":
        review(
            "vat-check",
            "Определить обязанность по НДС",
            "vat",
            "Проверьте доходы, освобождение, агентские обязанности и применимые исключения.",
        )
    if p.vat == "yes":
        review(
            "vat-channel",
            "Подтвердить способ сдачи НДС",
            "vat",
            "Сервис ФНС для бесплатной сдачи НБО не принимает декларацию по НДС. Проверьте допустимый канал заранее.",
        )
    if "unknown" in (p.employees, p.contracts):
        review(
            "staff",
            "Уточнить выплаты физлицам и кадровые события",
            "sfr",
            "Проверьте работников, директора и договоры ГПХ. Обновите профиль и внесите даты событий.",
        )
    if not ip:
        add(
            "books",
            date(y + 1, 3, 31),
            "Годовая бухгалтерская отчётность",
            "report",
            "books",
            "Для организации проверьте обязанность сдачи в ГИР БО, состав форм, первый отчётный период и исключения.",
        )
    if p.entity == "ano":
        add(
            "minjust",
            date(y + 1, 4, 15),
            "Годовой отчёт НКО в Минюст",
            "report",
            "nko",
            "Для АНО проверьте применимость единой формы и срок в кабинете НКО.",
        )
        if p.funds != "no":
            review(
                "funds",
                "Сверить целевые средства и условия грантов",
                "internal",
                "Разделите программы и источники. Добавьте каждый договорный срок отчёта отдельной задачей.",
            )
    if p.certificate:
        review(
            "signature",
            "Проверить продление электронной подписи",
            "internal",
            f"Указанный срок сертификата — {p.certificate:%d.%m.%Y}. Проверьте полномочия и рабочее место заранее.",
            max(p.start, p.certificate - timedelta(days=30)),
        )
    if ip and p.regime in ("usn", "net", "psn", "osno"):
        add(
            "fixed",
            date(y, 12, 28) if y != 2025 else date(2025, 12, 29),
            "Фиксированные взносы ИП",
            "payment",
            "ens",
            "Сверьте начисление за период регистрации, исключения и уплаченные суммы с ЕНС.",
        )
        add(
            "extra",
            workday(date(y + 1, 7, 1)),
            "Дополнительный взнос ИП 1% при превышении базы",
            "payment",
            "ens",
            "Проверьте базу по режимам, порог 300 000 ₽ и предел взносов. Если обязанности нет, укажите основание.",
        )
    if ip and p.regime == "psn" and not p.patents:
        review("patent", "Добавить даты выданного патента", "patent", "Без реквизитов патента срок оплаты неизвестен.")
    for patent in p.patents:
        key = "patent:" + patent.number
        end = patent.end
        final = date(y, 12, 28) if end == date(y, 12, 31) else end
        year_delta, month_idx = divmod(patent.start.month - 1 + 6, 12)
        month = month_idx + 1
        anniversary = date(y + year_delta, month, min(patent.start.day, calendar.monthrange(y + year_delta, month)[1]))
        six_months = end + timedelta(days=1) >= anniversary
        why = "Сверьте сумму, разбивку и сроки с выданным патентом, учтите подтверждённые уменьшения."
        if six_months or patent.first_due:
            add(
                key + ":1",
                patent.first_due or workday(patent.start + timedelta(days=90)),
                f"Первый платёж по патенту № {patent.number}",
                "payment",
                "patent",
                why,
            )
        add(key + ":end", workday(final), f"Оплата остатка по патенту № {patent.number}", "payment", "patent", why)
    if p.regime in ("usn", "net"):
        month = 4 if ip else 3
        add(
            "usn-report",
            workday(date(y + 1, month, 25)),
            "Годовая декларация УСН",
            "report",
            "usn",
            "Срок выбран по форме плательщика. Проверьте применимость при смене режима или прекращении деятельности.",
        )
        add(
            "usn-pay",
            workday(date(y + 1, month, 28)),
            "Окончательный платёж УСН",
            "payment",
            "ens",
            "Сверьте годовой расчёт с авансами и ЕНС. Сданная декларация не подтверждает уплату.",
        )
    if ip and p.regime == "osno":
        add("ndfl", workday(date(y + 1, 4, 30)), "Годовая декларация 3-НДФЛ", "report", "osno", "ИП на ОСНО.")
        add(
            "ndfl-pay",
            workday(date(y + 1, 7, 15)),
            "Итоговый НДФЛ ИП",
            "payment",
            "ens",
            "Сверьте вычеты, авансы и декларацию.",
        )
    if not ip and p.regime == "osno":
        review(
            "profit",
            "Уточнить календарь налога на прибыль",
            "fns",
            "Определите периодичность авансов и деклараций. Внесите индивидуальные сроки.",
        )
    for i, label in enumerate(["I квартал", "полугодие", "9 месяцев", "год"], 1):
        year, month = (y + 1, 1) if i == 4 else (y, i * 3 + 1)
        if p.vat == "yes":
            add(
                f"vat{i}",
                workday(date(year, month, 25)),
                f"Декларация НДС за {i} квартал",
                "report",
                "vat",
                "Сверьте книгу продаж и покупок, проверьте способ сдачи и сроки уплаты.",
            )
            for step in range(3):
                add(
                    f"vat-pay-{i}-{step}",
                    workday(date(year, month + step, 28)),
                    f"НДС · доля {step + 1} за {i} квартал",
                    "payment",
                    "ens",
                    "Обычный порядок для плательщика НДС. Проверьте исключения, переносы, сумму и ЕНС.",
                )
        if i < 4 and (p.regime in ("usn", "net") or (ip and p.regime == "osno")):
            tax = "НДФЛ" if p.regime == "osno" else "УСН"
            why = "Проверьте сумму за период и необходимость уведомления, включая изменения ранее исчисленных авансов."
            add(
                f"notice-{tax}{i}",
                workday(date(y, month, 25)),
                f"Уведомление по {tax} за {label}",
                "report",
                "fns",
                why,
            )
            add(f"advance-{tax}{i}", workday(date(y, month, 28)), f"Аванс по {tax} за {label}", "payment", "ens", why)
    for m in range(p.start.month, 13):
        first = max(p.start, date(y, m, 1))
        if m != p.start.month:
            review(
                f"stat-{m}",
                "Обновить перечень Росстата",
                "stat",
                "Внутренняя ежемесячная проверка назначенных форм.",
                first,
            )
        if p.regime == "ausn":
            yy, mm = (y + 1, 1) if m == 12 else (y, m + 1)
            for day, code, title, kind in [
                (7, "bank", "Сверить разметку операций", "review"),
                (15, "calc", "Проверить расчёт ФНС", "review"),
                (25, "pay", "Уплатить налог", "payment"),
            ]:
                add(
                    f"ausn-{code}-{m}",
                    workday(date(yy, mm, day)) if code == "pay" else date(yy, mm, day),
                    f"АУСН · {title} за {m:02}.{y}",
                    kind,
                    "fns",
                    "Сверьте ККТ, банк и внесённые вручную операции в кабинете АУСН. Налог определяет ФНС. Проверьте перенос срока.",
                )
            add(
                f"accident-{m}",
                workday(date(yy, mm, 15)),
                f"Травматизм · {m:02}.{y}",
                "payment",
                "sfr",
                "Сверьте фиксированный взнос СФР за организацию, без повторного начисления на каждого работника.",
            )
            if "yes" in (p.employees, p.contracts):
                review(
                    f"personnel-{m}",
                    "АУСН · проверить выплаты и кадровые события",
                    "sfr",
                    "Проверьте сведения для банка, НДФЛ и применимые разделы ЕФС-1. Кадровые события проверяйте сразу.",
                    first,
                )
        elif "yes" in (p.employees, p.contracts):
            review(
                f"employer-{m}",
                "Сверить обязанности работодателя",
                "sfr",
                "Проверьте ЕФС-1, РСВ, 6-НДФЛ, персонифицированные сведения, НДФЛ и взносы. Внесите конкретные сроки отдельно. Кадровые события проверяйте сразу.",
                first,
            )
    review(
        "next",
        "Проверить настройки следующего года",
        "internal",
        "Уточните применимые правила и создайте профиль нового периода. Старые задачи сохранятся.",
        max(p.start, date(y, 12, 1)),
    )
    return result


def sync_schedule(db, profile: AccountingProfile, data: ProfileInput):
    current = {t.code: t for t in db.query(AccountingTask).filter_by(profile_id=profile.id).all()}
    for key, fields in schedule(data).items():
        task = current.pop(key, None)
        if not task:
            db.add(AccountingTask(profile_id=profile.id, code=key, **fields))
        elif task.state not in CLOSED and (not task.active or any(getattr(task, k) != v for k, v in fields.items())):
            task.active = True
            task.revision += 1
            for k, v in fields.items():
                setattr(task, k, v)
    annotated = {
        row[0]
        for row in db.query(AccountingEvent.task_id).filter(
            AccountingEvent.task_id.in_([t.id for t in current.values()])
        )
    }
    for task in current.values():
        if not task.code.startswith("manual:") and task.active and task.state == "open" and task.id not in annotated:
            task.active = False
            task.revision += 1


def reminders(db, day):
    from app.services.owner_workspace_notifications import queue_notification

    profiles = (
        db.query(AccountingProfile)
        .join(User, User.id == AccountingProfile.owner_id)
        .filter(
            User.is_active.is_(True),
            User.role == UserRole.OWNER,
            or_(AccountingProfile.last_check.is_(None), AccountingProfile.last_check != day),
        )
        .with_for_update(of=AccountingProfile, skip_locked=True)
        .all()
    )
    for profile in profiles:
        tasks = (
            db.query(AccountingTask)
            .filter_by(profile_id=profile.id, active=True)
            .filter(
                AccountingTask.state.notin_(CLOSED),
                (AccountingTask.due <= day + timedelta(days=14)) | (AccountingTask.state == "rejected"),
            )
            .all()
        )
        urgent = [t for t in tasks if (t.due - day).days in (14, 7, 3, 1) or t.due <= day or t.state == "rejected"]
        key = f"accounting:{profile.id}:{day}"
        if (
            urgent
            and not db.query(OwnerWorkspaceNotification.id).filter_by(user_id=profile.owner_id, dedupe_key=key).first()
        ):
            queue_notification(
                db,
                user_id=profile.owner_id,
                kind="accounting",
                title="Бухгалтерия · контроль сроков",
                body=f"Задач для проверки: {len(urgent)}. Откройте раздел «Бухгалтерия».",
                dedupe_key=key,
            )
        profile.last_check = day


def run_accounting_reminders():
    from app.database import SessionLocal

    now = datetime.now(IRK)
    if now.hour >= 9:
        with SessionLocal.begin() as db:
            reminders(db, now.date())
