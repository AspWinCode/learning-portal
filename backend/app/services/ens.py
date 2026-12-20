"""Latest locally observed FNS view per taxpayer. Never apply transactions."""

import time
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO
from typing import Annotated, Literal
from pydantic import Field, StrictBool, model_validator
from app.services.books import Strict, require
from app.models import AccountingProfile

Money = Annotated[int, Field(strict=True, ge=-99999999999999, le=99999999999999)]


class Row(Strict):
    tax: str = Field(max_length=180)
    period: str = Field(max_length=60)
    day: str = Field(max_length=30)
    kind: Literal["summary", "deposit", "allocation"]
    charged: Money | None = None
    credited: Money | None = None
    remaining: Money | None = None
    deposit: Money | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.kind == "deposit":
            if (
                not self.deposit
                or self.deposit < 0
                or any(v is not None for v in (self.charged, self.credited, self.remaining))
            ):
                raise ValueError("Invalid deposit")
        elif (
            not self.tax
            or self.deposit is not None
            or all(v is None for v in (self.charged, self.credited, self.remaining))
        ):
            raise ValueError("Missing tax")
        elif self.kind == "allocation" and (
            self.credited is None or self.remaining is not None or self.charged is not None
        ):
            raise ValueError("Invalid allocation")
        return self


class Observation(Strict):
    source: Literal["ip", "ul"]
    inn: str = Field(pattern=r"^[0-9]{10}([0-9]{2})?$")
    balance_date: str | None = Field(None, pattern=r"^\d{2}\.\d{2}\.\d{4}$")
    balance: Money | None
    observed: int = Field(strict=True)
    skipped: int = Field(ge=0, le=100000)
    rows: list[Row] = Field(max_length=500)
    confirmed: StrictBool


def store(db, user, data):
    require(data.confirmed and (data.balance is not None or data.rows), "Подтвердите непустую сверку")
    require(-60000 <= int(time.time() * 1000) - data.observed <= 600000, "Проверьте время и повторите чтение ЕНС", 409)
    profile = (
        db.query(AccountingProfile)
        .filter_by(owner_id=user.id, inn=data.inn)
        .order_by(AccountingProfile.year)
        .with_for_update()
        .first()
    )
    require(profile and (profile.settings["entity"] == "ip") == (data.source == "ip"), "Плательщик не найден", 404)
    previous = profile.ens or {}
    record = data.model_dump(exclude={"confirmed"})
    if previous == record:
        return {"saved": False}
    # A detail-only view must not reset a previously observed balance.
    if data.balance is None and previous.get("balance") is not None:
        record.update(
            balance=previous["balance"],
            balance_date=previous.get("balance_date"),
            balance_at=previous.get("balance_at", previous["observed"]),
        )
    if not data.rows and previous.get("rows"):
        record.update(
            rows=previous["rows"], rows_at=previous.get("rows_at", previous["observed"]), skipped=previous["skipped"]
        )
    if previous == record:
        return {"saved": False}
    require(previous.get("observed", 0) < data.observed, "Уже есть более свежая сверка", 409)
    profile.ens = record
    db.commit()
    return {"saved": True}


def archive():
    buf = BytesIO()
    root = Path(__file__).resolve().parents[2] / "ens_extension"
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for name in ("manifest.json", "read.js", "bridge.js", "popup.html", "popup.js"):
            z.write(root / name, name)
    return buf.getvalue()
