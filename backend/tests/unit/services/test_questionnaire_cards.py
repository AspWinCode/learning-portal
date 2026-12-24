import asyncio
from datetime import date

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.models import Lead, Student, StudentCard
from app.services.questionnaire_cards import resolve_questionnaire


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda conn, _: conn.create_function(
        "lower", 1, lambda value: value.lower() if value else value
    ))
    for model in (Lead, Student, StudentCard):
        model.__table__.create(engine)
    with Session(engine) as session:
        yield session


def submit(db, name="Тестов Иван Иванович", phone="+79000000000", **kw):
    form = StudentCard(student_full_name=name, parent_phone=phone, anketa_status="filled", **kw)
    result = asyncio.run(resolve_questionnaire(db, form))
    db.commit()
    return result


def test_enrolled_child(db):
    lead = Lead(owner_id=1, contact_name="Parent", phone="89000000000", child_full_name="Тестов Иван Иванович")
    db.add(lead)
    db.flush()
    student = Student(full_name="Тестов Иван", from_lead_id=lead.id)
    db.add(student)
    db.flush()
    original = StudentCard(student_id=student.id, student_full_name=student.full_name, discount_value=15,
                           anketa_status="converted", city="Иркутск", comment="old")
    db.add(original)
    db.commit()
    for _ in range(2):
        card, matched = submit(db, school="57", comment="new", gender="Мужской")
        assert matched is lead and card is original
        lead.student_card_id = card.id
    assert student.gender == "m"
    assert student.school == card.school == "57"
    assert student.full_name == "Тестов Иван Иванович"
    assert card.city == "Иркутск" and card.discount_value == 15
    assert card.anketa_status == "converted" and card.comment == "old\n\nnew"
    assert db.query(StudentCard).count() == 1


def test_siblings(db):
    first, _ = submit(db)
    second, _ = submit(db, "Тестов Пётр")
    assert first is not second
    assert submit(db, " тестов  Пётр ", grade="4")[0] is second
    assert not first.grade


def test_conflicting_identity(db):
    original, _ = submit(db, birth_date=date(2010, 1, 1))
    assert submit(db, phone="+79000000001")[0] is not original
    assert submit(db, birth_date=date(2011, 1, 1))[0] is not original
    assert submit(db, "Тестов Иван Петрович")[0] is not original


def test_email_only(db):
    card, _ = submit(db, phone=None, parent_email="P@example.org")
    assert submit(db, parent_email="p@example.org")[0] is card

