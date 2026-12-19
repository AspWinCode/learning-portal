"""Read-only bank suggestions. Never determine posting, tax or payment identity."""

import re


def normalize(value):
    return " ".join(re.findall(r"[а-яa-z0-9]+", (value or "").casefold().replace("ё", "е")))


def classify(row, entity):
    category = row["category"]
    incoming = row["direction"] == "income"
    note = normalize(row["description"])
    party = normalize(row["party"])
    if category == "ambiguous":
        return "Требует сверки", "Неоднозначная связь с зачислением"
    if row["own"]:
        return "Собственные средства", "Совпадает ИНН владельца счёта"
    if re.search(r"\b(возврат\w*|сторно|отмена)\b", note):
        return "Возвраты и отмены", "Проверьте исходную операцию"
    if category == "linked":
        return "Оплата клиента", "Есть однозначная связь с зачислением"
    if not incoming:
        if category == "fee":
            if "чеки" in note:
                return "Комиссии за чеки", "Сервис чеков в назначении"
            if "перевод" in note:
                return "Комиссии за переводы", "Комиссия за перевод в назначении"
            return "Комиссии", "Комиссия в назначении"
        if re.search(r"\b(фнс|ифнс|уфнс|казначейство|уфк|сфр)\b", party):
            if re.search(r"\b(енп|налог\w*|ндфл|ндс|взнос\w*|усн|патент\w*|страхов\w*)\b", note):
                return "Налоги и взносы", "Бюджетный получатель и налоговое назначение"
            return "Бюджетные платежи", "Получатель — госорган, уточните вид платежа"
        if re.search(r"\b(зарплат\w*|заработн\w* плат\w*|отпускн\w*)\b", note):
            return "Выплаты персоналу", "Назначение выплаты"
        if re.search(r"\b(аренд\w*|субаренд\w*)\b", note):
            return "Аренда", "Аренда в назначении"
        if "лицензионн" in note:
            return "Лицензионные платежи", "Лицензия в назначении"
        if re.search(r"\b(ростелеком|мегафон|билайн|мтс|таймвеб|timeweb|selectel)\b", party):
            return "Связь и ИТ-сервисы", "По названию поставщика, проверьте договор"
    if re.search(r"\b(кредиту|кредита|кредитному|займа|заем|займу|займ)\b", note):
        return "Кредиты и займы", "Проверьте основной долг и проценты отдельно"
    if incoming:
        if entity == "ano" and re.search(
            r"\b(грант\w*|пожертвован\w*|целев\w* (средств|взнос|финансирован|поступлен)\w*)\b", note
        ):
            return "Возможные целевые поступления", "Сверьте с договором и программой АНО"
        if re.search(r"\b(обучени\w*|заняти\w*|образовательн\w* услуг\w*|курсы)\b", note):
            return "Обучение", "Обучение в назначении платежа"
        if re.search(r"\b(qr|куар|сбп|эквайринг\w*)\b", note):
            return "QR, СБП и эквайринг", "Известен способ оплаты, уточните основание"
        if note.startswith("оплата "):
            return "Прочая оплата", "Проверьте плательщика и договор"
    if "по номеру телефона" in note:
        return "Перевод по телефону", "Проверьте получателя и основание"
    return "Без категории", "Недостаточно данных для классификации"


def suggestion(row, entity):
    label, reason = classify(row, entity)
    return dict(label=label, reason=reason)
