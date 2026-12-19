"""Private books, period operations and preparation snapshots for an LMS owner."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError, Field
from sqlalchemy.orm import Session, defer

from app.database import get_db
from app.models import AccountingProfile, AccountingTask, BookVoucher, BookPackage, User
from app.routers.accounting import owner, profile_for
from app.services import books, book_calc, usn_xml, regimes, book_bank
from app.services.books import require
from app.services.book_reports import prepare, workbook

router = APIRouter()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def download(content, name, mime=XLSX):
    return Response(
        content,
        media_type=mime,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="{name}"',
        },
    )


def item(row):
    return dict(
        id=row.id,
        day=row.day,
        kind=row.kind,
        number=row.number,
        memo=row.memo,
        party=row.party,
        project=row.project,
        lines=row.lines,
        created_at=row.created_at,
        source_id=(row.source or {}).get("id"),
        reverses_id=row.reverses_id,
        file=row.attached_type,
        author=row.author_id,
    )


def version(rows):
    return max((r.id for r in rows), default=0)


@router.get("/profiles/{pid}/book")
def view(
    pid: int,
    response: Response,
    first: int = Query(1, ge=1, le=12),
    last: int = Query(12, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(owner),
):
    require(first <= last, "Проверьте границы периода")
    response.headers["Cache-Control"] = "no-store"
    p = profile_for(db, user, pid)
    rows = books.entries(db, p)
    current = books.active(rows)
    bank = books.sources(db, p)
    issues = books.differences(rows, bank)
    from app.services.book_drafts import draft

    feed = book_bank.feed_for(db, p)
    tasks = (
        db.query(AccountingTask)
        .filter_by(profile_id=p.id, active=True, kind="report")
        .order_by(AccountingTask.due)
        .all()
    )
    from app.services.accounting import CLOSED

    return dict(
        drafts=[draft(p, rows, issues, feed, t) for t in tasks if t.state not in (*CLOSED, "sent")],
        feed=book_bank.overview(db, p, rows, bank, issues),
        calculations=book_calc.history(rows),
        accounts=books.ACCOUNTS,
        tax_codes=books.TAX,
        roles=books.ROLES,
        version=version(rows),
        closed=books.closed_month(rows),
        active=[r.id for r in current],
        documents=[item(r) for r in reversed(rows) if first <= r.day.month <= last],
        issues=issues,
        **books.analytics(rows, first, last),
    )


def repeated(rows, key):
    return next((r for r in rows if r.request_key == str(key)), None)


@router.post("/profiles/{pid}/book")
def create(
    pid: int,
    document: str = Form(...),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: User = Depends(owner),
):
    try:
        d = books.Document.model_validate_json(document)
    except ValidationError:
        raise HTTPException(
            422, "Проверьте дату, документ, счета, налоговый учёт и положительные суммы с точностью до копейки"
        )
    blob = None
    ext = None
    if file:
        blob = file.file.read(5 * 1024 * 1024 + 1)
        require(len(blob) <= 5 * 1024 * 1024, "Допускается файл до 5 МБ", 413)
        ext = next(
            (
                v
                for magic, v in [(b"%PDF-", "pdf"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg")]
                if blob.startswith(magic)
            ),
            None,
        )
        require(ext, "Приложите PDF, JPEG или PNG")
    p = profile_for(db, user, pid, True)
    rows = books.entries(db, p)
    row = repeated(rows, d.key) or books.post(db, p, user.id, d, rows, ext, blob)
    result = item(row)
    db.commit()
    return result


@router.get("/vouchers/{row_id}/file")
def receipt(row_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    row = (
        db.query(BookVoucher)
        .join(AccountingProfile)
        .filter(BookVoucher.id == row_id, AccountingProfile.owner_id == user.id, BookVoucher.attached_type.isnot(None))
        .first()
    )
    require(row, "Файл не найден", 404)
    return download(row.attachment, f"document-{row.id}.{row.attached_type}", "application/octet-stream")


class Action(books.Operation):
    action: Literal["reverse", "close", "carry"]
    version: int
    target: int = Field(ge=0)


@router.post("/profiles/{pid}/period")
def period(pid: int, action: Action, db: Session = Depends(get_db), user: User = Depends(owner)):
    p = profile_for(db, user, pid, True)
    rows = books.entries(db, p)
    if repeated(rows, action.key):
        return {"ok": True}
    require(version(rows) == action.version, "Проводки изменились. Обновите страницу и повторно проверьте данные.", 409)
    if action.action == "close":
        books.close(db, p, user.id, rows, action.target, action)
    elif action.action == "carry":
        previous = (
            db.query(AccountingProfile)
            .filter_by(owner_id=user.id, inn=p.inn, year=p.year - 1)
            .with_for_update()
            .first()
        )
        books.carry(db, p, user.id, previous, rows, action)
    else:
        row = next((r for r in rows if r.id == action.target), None)
        if row and row.kind == "close" and row.day.month == 12:
            following = db.query(AccountingProfile).filter_by(owner_id=user.id, inn=p.inn, year=p.year + 1).first()
            if following:
                require(
                    not any(r.kind == "opening" for r in books.active(books.entries(db, following))),
                    "Есть входящие остатки следующего года. Сначала сверьте и сторнируйте их.",
                    409,
                )
        books.reverse(db, p, user.id, rows, action.target, action)
    db.commit()
    return {"ok": True}


@router.get("/profiles/{pid}/registers")
def registers(
    pid: int,
    first: int = Query(1, ge=1, le=12),
    last: int = Query(12, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(owner),
):
    require(first <= last, "Проверьте границы периода")
    p = profile_for(db, user, pid)
    rows = books.entries(db, p)
    content = workbook(
        p, rows, books.differences(rows, books.sources(db, p)), first, last, feed=book_bank.feed_for(db, p)
    )
    return download(content, f"registers-{pid}-{p.year}-{first}-{last}.xlsx")


def task_for(db, user, task_id, lock=False):
    q = (
        db.query(AccountingTask)
        .join(AccountingProfile)
        .filter(
            AccountingProfile.owner_id == user.id,
            AccountingTask.id == task_id,
            AccountingTask.kind.in_(["report", "request"]),
        )
    )
    task = q.first()
    require(task, "Отчёт не найден", 404)
    return task, profile_for(db, user, task.profile_id, lock)


def snapshot(r):
    return {"id": r.id, "created_at": r.created_at}


@router.get("/tasks/{task_id}/packages")
def versions(task_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    task_for(db, user, task_id)
    return [
        snapshot(r)
        for r in db.query(BookPackage)
        .options(defer(BookPackage.workbook))
        .filter_by(task_id=task_id)
        .order_by(BookPackage.id.desc())
        .all()
    ]


@router.post("/tasks/{task_id}/packages")
def generate(task_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    task, p = task_for(db, user, task_id, True)
    rows = books.entries(db, p)
    require(rows or book_bank.feed_for(db, p), "Сначала внесите первичные документы и остатки в разделе «Учёт».")
    issues = books.differences(rows, books.sources(db, p))
    r = prepare(db, p, task, user.id, rows, issues)
    result = snapshot(r)
    db.commit()
    return result


@router.get("/packages/{package_id}")
def download_package(package_id: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    r = (
        db.query(BookPackage)
        .join(AccountingTask)
        .join(AccountingProfile)
        .filter(BookPackage.id == package_id, AccountingProfile.owner_id == user.id)
        .first()
    )
    require(r, "Пакет не найден", 404)
    return download(r.workbook, f"task-{r.task_id}-v{r.id}.xlsx")


@router.post("/profiles/{pid}/calculate")
def calculate(
    pid: int,
    data: book_calc.Payroll | book_calc.Asset,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(owner),
):
    p = profile_for(db, user, pid, True)
    response.headers["Cache-Control"] = "no-store"
    rows = books.entries(db, p)
    require(not repeated(rows, data.key), "Расчёт уже проведён, обновите учёт.", 409)
    return book_calc.calculate(db, p, user.id, rows, data)


@router.post("/profiles/{pid}/tax")
def tax(pid: int, data: usn_xml.Tax, response: Response, db: Session = Depends(get_db), user: User = Depends(owner)):
    p = profile_for(db, user, pid)
    response.headers["Cache-Control"] = "no-store"
    return usn_xml.tax(p, books.entries(db, p), data)


@router.post("/profiles/{pid}/usn")
def usn(pid: int, data: usn_xml.Return, response: Response, db: Session = Depends(get_db), user: User = Depends(owner)):
    import base64

    p = profile_for(db, user, pid, True)
    rows = books.entries(db, p)
    require(not books.differences(rows, books.sources(db, p)), "Сначала устраните расхождения с журналом")
    require(book_bank.ready(db, p), "Сначала обновите выписку Точки", 409)
    name, content = usn_xml.declaration(p, rows, data)
    response.headers["Cache-Control"] = "no-store"
    return dict(name=name, content=base64.b64encode(content).decode(), draft=books.closed_month(rows) != 12)


@router.post("/profiles/{pid}/regimes")
def regime_calculation(
    pid: int, data: regimes.Options, response: Response, db: Session = Depends(get_db), user: User = Depends(owner)
):
    p = profile_for(db, user, pid)
    response.headers["Cache-Control"] = "no-store"
    return regimes.calculate(p, books.entries(db, p), data)


class BankBatch(books.Strict):
    remember: bool = False
    profile_revision: int | None = None
    revision: int
    version: int
    category: Literal["linked", "fee"]
    ids: list[int] = Field(min_length=1, max_length=100)
    confirmed: bool


@router.post("/profiles/{pid}/bank-batch")
def bank_batch(pid: int, data: BankBatch, db: Session = Depends(get_db), user: User = Depends(owner)):
    from app.services import book_rules

    p = profile_for(db, user, pid, True)
    feed = book_bank.feed_for(db, p)
    rows = books.entries(db, p)
    require(
        feed
        and book_bank.ready(db, p)
        and data.confirmed
        and feed.revision == data.revision
        and version(rows) == data.version,
        "Сверьте актуальную выписку и обновите данные.",
        409,
    )
    require(len(set(data.ids)) == len(data.ids), "Повтор в списке операций")
    income = data.category == "linked"
    require(
        p.settings["regime"] in ("osno", "net", "usn", "ausn") and not p.settings["patents"],
        "Проведите операцию индивидуально",
    )
    bank = {s["id"]: s for s in book_bank.sources(db, p)}
    for sid in data.ids:
        s = bank.get(sid)
        require(s and s["category"] == data.category and not s["own"], "Проверьте выбранные строки")
        require(not income or book_rules.client_payment(s), "Сверьте назначение платежа отдельно")
        require(s["label"] != "Возвраты и отмены", "Возврат проведите отдельно")
        require(not income or s["party"], "Уточните контрагента индивидуально")
        book_rules.post(db, p, rows, s)
    if data.remember:
        require(data.profile_revision == p.revision, "Обновите профиль и выберите один образец", 409)
        book_rules.remember(feed, p, bank[data.ids[0]])
    db.commit()
    return {"posted": len(data.ids)}


@router.post("/profiles/{pid}/disable-rules")
def disable_rules(pid: int, revision: int, db: Session = Depends(get_db), user: User = Depends(owner)):
    p = profile_for(db, user, pid, True)
    feed = book_bank.feed_for(db, p)
    require(feed and feed.revision == revision, "Обновите выписку", 409)
    feed.rules = []
    feed.revision += 1
    db.commit()
    return {"ok": True}
