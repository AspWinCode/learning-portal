"""Resolve a public questionnaire against one child, never just a family phone."""
import asyncio

from sqlalchemy import func, or_, text

from app.models import Lead, Student, StudentCard
from app.utils.phone import normalize_phone


def _name(value):
    return (value or "").casefold().split()


def _same_name(left, right):
    a, b = _name(left), _name(right)
    return bool(a) and (a == b or (sorted((len(a), len(b))) == [2, 3] and a[:2] == b[:2]))


def _contacts(row):
    phones = ("phone_normalized", "parent_phone", "parent_phone_2", "student_phone", "child_phone", "phone")
    emails = ("parent_email", "student_email", "email")
    values = {normalize_phone(getattr(row, key, None) or "") for key in phones}
    values.update((getattr(row, key, None) or "").strip().lower() for key in emails)
    return {v for v in values if v and ("@" in v or len(v) >= 10)}


def _update(card, form, student, trial):
    fields = (
        "student_full_name birth_date student_phone student_email gender telegram city school grade "
        "parent_full_name parent_phone parent_phone_2 parent_email parent_telegram preferred_messenger"
    )
    for key in fields.split():
        value = getattr(form, key)
        if value is None or not str(value).strip():
            continue
        if key.endswith("full_name") and len(_name(value)) < len(_name(getattr(card, key))):
            continue
        if trial and key.startswith("parent_") and getattr(card, key):
            continue
        setattr(card, key, value)
    card.phone_normalized = normalize_phone(card.parent_phone or card.student_phone) or card.phone_normalized
    if not card.source:
        card.source = form.source
    if form.comment and not (card.comment or "").endswith(form.comment):
        card.comment = "\n\n".join(filter(None, (card.comment, form.comment)))
    if card.anketa_status == "draft" and not card.student_id:
        card.anketa_status = "filled"
    if student:
        for key in ("birth_date", "city", "school", "grade", "parent_phone_2", "student_phone", "student_email"):
            value = getattr(form, key)
            if value and str(value).strip():
                attr = key.removeprefix("student_")
                length = getattr(Student, attr).property.columns[0].type.length if key != "birth_date" else None
                if not length or len(value) <= length:
                    setattr(student, attr, value)
        if len(_name(card.student_full_name)) >= len(_name(student.full_name)):
            student.full_name = card.student_full_name
        gender = (form.gender or "").lower()
        if gender in ("м", "мужской", "male", "m", "ж", "женский", "female", "f"):
            student.gender = "m" if gender.startswith(("м", "m")) else "f"


async def resolve_questionnaire(db, form, *, trial=False):
    """Return the card and compatible lead in the caller's transaction."""
    name = form.student_full_name
    parts = _name(name)
    contacts = _contacts(form)
    if not parts or not contacts:
        db.add(form)
        return form, None

    # Serialize repeat submissions until commit, including when no row exists yet.
    if db.get_bind().dialect.name == "postgresql":
        lock = text("SELECT pg_try_advisory_xact_lock(7241, hashtext(:child))")
        while not db.scalar(lock, {"child": " ".join(parts[:2])}):
            await asyncio.sleep(0.05)

    def surname(column):
        return func.lower(column).contains(parts[0], autoescape=True)

    leads = [
        lead for lead in db.query(Lead).filter(or_(
            surname(Lead.child_full_name), Lead.child_full_name.is_(None), Lead.child_full_name == ""
        ))
        if contacts & _contacts(lead) and (
            not _name(lead.child_full_name) or _same_name(lead.child_full_name, name)
        )
    ]
    named = [lead for lead in leads if _name(lead.child_full_name)]
    linked = {lead.student_card_id for lead in leads if lead.student_card_id}
    students = db.query(Student).filter(Student.from_lead_id.in_([lead.id for lead in leads])).all()
    enrolled = {s.id: s.from_lead_id for s in students}
    cards = [
        card for card in db.query(StudentCard).filter(
            StudentCard.archived.is_(False), surname(StudentCard.student_full_name)
        )
        if _same_name(card.student_full_name, name)
        and not (card.birth_date and form.birth_date and card.birth_date != form.birth_date)
        and (contacts & _contacts(card) or card.id in linked or card.student_id in enrolled)
    ]
    if len(cards) == 1:
        card = cards[0]
        student = db.get(Student, card.student_id) if card.student_id else None
        _update(card, form, student, trial)
        if student and student.from_lead_id:
            lead = db.get(Lead, student.from_lead_id)
            if (lead and lead.student_card_id in (None, card.id)
                    and (not _name(lead.child_full_name) or _same_name(lead.child_full_name, name))):
                return card, lead
        attached = db.query(Lead).filter(Lead.student_card_id == card.id).all()
        compatible = [
            lead for lead in attached
            if not _name(lead.child_full_name) or _same_name(lead.child_full_name, name)
        ]
        if len(compatible) == 1:
            return card, compatible[0]
    else:
        card = form
        db.add(card)
    # Never detach a lead from a different child or an incompatible birth date.
    occupied = set(enrolled.values())
    free = [lead for lead in (named or leads) if not lead.student_card_id and lead.id not in occupied]
    return card, free[0] if len(free) == 1 and len(cards) <= 1 else None
