"""Annual changeover. The preceding book and its outstanding obligations stay separate."""

from datetime import date
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError
from app.models import AccountingProfile, AccountingEvent, AccountingTask, User, UserRole
from app.services import accounting


def eligible(profile):
    s = profile.settings
    return s["entity"] == "ooo" and s["regime"] in ("usn", "net") and s.get("plan") == "ausn" and profile.year == 2026


def note(start):
    return f"Подтверждено владельцем по данным ФНС · АУСН 8% с {start.isoformat()}"


def approved(db, p):
    if not eligible(p) or p.settings.get("plan_date") != "2027-01-01" or not p.settings.get("plan_sent"):
        return False
    task = db.query(AccountingTask).filter_by(profile_id=p.id, code="plan", active=True, state="confirmed").first()
    if not task:
        return False
    last = db.query(AccountingEvent.note).filter_by(task_id=task.id).order_by(AccountingEvent.id.desc()).first()
    return bool(last and last[0] == note(date(2027, 1, 1)))


def activate(db, p, day):
    start = date(2027, 1, 1)
    if day < start or not approved(db, p):
        return
    if db.query(AccountingProfile.id).filter_by(owner_id=p.owner_id, inn=p.inn, year=start.year).first():
        return
    data = accounting.ProfileInput.model_validate(
        dict(
            p.settings,
            year=start.year,
            start=start,
            regime="ausn",
            confirmed_regime=True,
            plan="",
            plan_date=None,
            plan_sent=False,
            vat="unknown",
            accounts=p.settings["accounts"],
        )
    )
    new = AccountingProfile(
        owner_id=p.owner_id, inn=p.inn, year=start.year, settings=data.model_dump(mode="json", exclude={"revision"})
    )
    db.add(new)
    db.flush()
    accounting.sync_schedule(db, new, data)
    return new


def run(session, day):
    if day.year < 2027:
        return
    with session() as db:
        ids = [
            i
            for (i,) in db.query(AccountingProfile.id)
            .join(User, User.id == AccountingProfile.owner_id)
            .filter(AccountingProfile.year == 2026, User.role == UserRole.OWNER, User.is_active.is_(True))
        ]
    for pid in ids:
        try:
            with session.begin() as db:
                p = db.query(AccountingProfile).filter_by(id=pid).with_for_update().first()
                if p and eligible(p):
                    activate(db, p, day)
        except (IntegrityError, ValidationError):
            import logging

            logging.getLogger(__name__).exception("Annual transition conflict for profile %s", pid)
