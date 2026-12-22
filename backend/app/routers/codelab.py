import hashlib
import hmac
import json
import logging
import os
from typing import Dict, List

from fastapi import APIRouter, Body, Depends, File as FastAPIFile, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app import auth
from app.database import get_db
from app.models import (
    CourseCatalogItem,
    CourseCatalogItemKind,
    Program,
    ProgramStatus,
    ActionLog,
    Group,
    GroupStudent,
    GroupStatus,
    GroupProgram,
    Student,
    StudentCourseProgress,
    StudentStatus,
    User,
    UserRole,
)
from app.routers.action_log import log_action
from app.schemas.codelab import (
    CodelabCourseArchiveIn,
    CodelabCourseCreate,
    CodelabCourseUpdate,
    CodelabCourseWebhook,
    CodelabGradeIn,
    CodelabItemsReorderIn,
    CodelabProjectCommentIn,
    CodelabProjectReviewIn,
    CodelabStudentProgress,
    CodelabSubmissionWebhook,
    CodelabWebhookSubmission,
)
from app.services import codelab_client as cl
from app.services.codelab_client import CodelabError
from app.services.codelab_sso import CODELAB_EXTERNAL_BASE, fetch_student_codelab_progress
from app.services.communication_hub import CommunicationService
from app.services.kodex_sso import SSO_KODEX_SHARED_SECRET

logger = logging.getLogger(__name__)
router = APIRouter()


def _program_for_published_course(db: Session, title: str) -> Program:
    """Find or create the LMS program represented by a published Codelab course."""
    normalized_title = " ".join((title or "").strip().lower().split())
    program = next(
        (
            p
            for p in db.query(Program).filter(Program.status == ProgramStatus.ACTIVE).all()
            if " ".join((p.name or "").strip().lower().split()) == normalized_title
        ),
        None,
    )
    if program:
        return program
    program = Program(name=title.strip(), version=1, status=ProgramStatus.ACTIVE)
    db.add(program)
    db.flush()
    return program


def codelab_course_code(course_id: int) -> str:
    return f"codelab-{course_id}"


def _student_id_from_external_ref(ref: str) -> int | None:
    if not ref.startswith("lp-student-"):
        return None
    try:
        return int(ref.rsplit("-", 1)[1])
    except ValueError:
        return None


def _trainer_student_ids(db: Session, trainer_id: int) -> set[int]:
    return {
        row[0]
        for row in db.query(GroupStudent.student_id)
        .join(Group, Group.id == GroupStudent.group_id)
        .filter(Group.trainer_id == trainer_id, GroupStudent.left_at.is_(None))
    }


def _trainer_student_context(db: Session, trainer_id: int) -> dict[int, dict]:
    """Return the active group context used by the trainer submissions feed."""
    rows = (
        db.query(GroupStudent.student_id, Group.id, Group.name)
        .join(Group, Group.id == GroupStudent.group_id)
        .filter(Group.trainer_id == trainer_id, GroupStudent.left_at.is_(None))
        .order_by(GroupStudent.student_id, Group.id)
        .all()
    )
    return {
        student_id: {"group_id": group_id, "group_name": group_name}
        for student_id, group_id, group_name in rows
    }


def _trainer_codelab_course_ids(db: Session, trainer_id: int, student_id: int) -> set[int]:
    """Explicit assignment through *active* groups/programs, never title inference."""
    rows = (
        db.query(CourseCatalogItem.code)
        .join(GroupProgram, GroupProgram.program_id == CourseCatalogItem.program_id)
        .join(Program, Program.id == GroupProgram.program_id)
        .join(Group, Group.id == GroupProgram.group_id)
        .join(GroupStudent, GroupStudent.group_id == Group.id)
        .join(Student, Student.id == GroupStudent.student_id)
        .filter(
            GroupStudent.student_id == student_id,
            Student.status == StudentStatus.ACTIVE,
            GroupStudent.left_at.is_(None),
            Group.trainer_id == trainer_id,
            Group.status == GroupStatus.ACTIVE,
            Program.status == ProgramStatus.ACTIVE,
            CourseCatalogItem.is_active.is_(True),
            CourseCatalogItem.code.like("codelab-%"),
        )
        .all()
    )
    result = set()
    for (code,) in rows:
        suffix = code.removeprefix("codelab-")
        if suffix.isascii() and suffix.isdigit() and int(suffix) > 0 and code == codelab_course_code(int(suffix)):
            result.add(int(suffix))
    return result

@router.get("/students/{student_id}/progress", response_model=CodelabStudentProgress)
async def get_student_progress(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Прогресс ученика на Codelab. Доступно служебным ролям с codelab.access
    (тренер/методист), а также родителю — только для своих активных детей."""
    role = auth.resolve_effective_role(current_user)
    is_staff = role in (UserRole.OWNER, UserRole.ADMIN, UserRole.METHODIST, UserRole.TRAINER) and auth.has_permission(current_user, "codelab.access")
    is_own_child = False
    if not is_staff and auth.has_permission(current_user, "parent_dashboard.access"):
        is_own_child = db.query(Student.id).filter(
            Student.id == student_id,
            Student.parent_id == current_user.id,
            Student.status == StudentStatus.ACTIVE,
        ).first() is not None
    if not is_staff and not is_own_child:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    trainer_scope = None
    if is_staff and role == UserRole.TRAINER:
        assigned = (
            db.query(GroupStudent.student_id)
            .join(Group, Group.id == GroupStudent.group_id)
            .join(Student, Student.id == GroupStudent.student_id)
            .filter(
                GroupStudent.student_id == student_id,
                GroupStudent.left_at.is_(None),
                Group.trainer_id == current_user.id,
                Group.status == GroupStatus.ACTIVE,
                Student.status == StudentStatus.ACTIVE,
            )
            .first()
        )
        if assigned is None:
            raise HTTPException(status_code=403, detail="Доступно только для учеников вашей активной группы")
        trainer_scope = _trainer_codelab_course_ids(db, current_user.id, student_id)
        if not trainer_scope:
            return CodelabStudentProgress(started=True, scope_limited=True, scope_notice="К программам вашей активной группы не привязано ни одного активного курса Codelab.")

    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Ученик не найден")
    try:
        overview = await fetch_student_codelab_progress(student_id, detail=is_staff)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Codelab недоступен: {e}")

    if not overview:
        return CodelabStudentProgress(started=False, scope_limited=trainer_scope is not None)
    result = CodelabStudentProgress(started=True, **overview)
    if not is_staff:
        for course in result.courses:
            for item in course.items:
                item.quiz_attempts = []
                item.interactive_practice = None
    if trainer_scope is not None:
        result.courses = [course for course in result.courses if course.course_id in trainer_scope]
        result.points_total = sum(course.points for course in result.courses)
        result.checklist_steps_total = sum(course.checklist_steps_total for course in result.courses)
        result.checklist_steps_done = sum(course.checklist_steps_done for course in result.courses)
        result.rank_name = None  # global rank includes unrelated courses
        result.recent_submissions = [row for row in result.recent_submissions if row.course_id in trainer_scope]
        result.scope_limited = True
        result.scope_notice = "Показаны только курсы, привязанные к программам вашей активной группы."
    return result


# ─── Вебхук публикации курса / сдачи проекта ────────────────────────────────

COURSE_WEBHOOK_EVENTS = {"published", "unpublished", "deleted"}
SUBMISSION_WEBHOOK_EVENTS = {"project_submitted", "project_resubmitted"}


def _trainers_for_student(db: Session, student_id: int) -> list:
    """Все тренеры, у которых ученик состоит в активной группе — тот же
    принцип, что в _trainer_student_ids, только в обратную сторону. Ученик
    может быть в нескольких группах (разные предметы/тренеры) — уведомляем
    всех, т.к. вебхук не знает, к какой именно группе относится курс.

    DISTINCT по id, не по всей строке: у User есть JSON-колонки (например
    trainer_lesson_formats), а Postgres не умеет сравнивать json на равенство
    — SELECT DISTINCT по полной сущности User на такой таблице упадёт."""
    trainer_ids = {
        row[0]
        for row in db.query(Group.trainer_id)
        .join(GroupStudent, GroupStudent.group_id == Group.id)
        .filter(GroupStudent.student_id == student_id, GroupStudent.left_at.is_(None))
        .distinct()
        .all()
    }
    if not trainer_ids:
        return []
    return db.query(User).filter(User.id.in_(trainer_ids)).all()


def _notify_trainers_of_submission(db: Session, event: str, submission: CodelabWebhookSubmission) -> None:
    """Best-effort: уведомляет тренера(ов) ученика о новой/повторной сдаче
    проекта. Ошибка не должна возвращать вебхуку не-200 — Codelab не обязан
    повторять доставку, и 5xx здесь не несёт дополнительной информации."""
    try:
        student_id = _student_id_from_external_ref(submission.student_external_ref)
        if not student_id:
            logger.warning(
                "codelab webhook: unresolved submission event=%s submission_id=%s attempt=%s external_ref=%r",
                event, submission.id, submission.attempt_number, submission.student_external_ref,
            )
            return
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            logger.warning(
                "codelab webhook: student not found event=%s submission_id=%s external_ref=%r student_id=%s",
                event, submission.id, submission.student_external_ref, student_id,
            )
            return
        trainers = _trainers_for_student(db, student_id)
        if not trainers:
            logger.info(
                "codelab webhook: no active trainers event=%s submission_id=%s student_id=%s",
                event, submission.id, student_id,
            )
            return

        logger.info(
            "codelab webhook: routing event=%s submission_id=%s attempt=%s student_id=%s trainer_ids=%s",
            event, submission.id, submission.attempt_number, student_id, [trainer.id for trainer in trainers],
        )

        is_resubmit = event == "project_resubmitted"
        portal_base = (os.getenv("PORTAL_BASE_URL") or "https://tirskix.space").rstrip("/")
        subject = f"{'Повторная сдача' if is_resubmit else 'Новая сдача'}: {student.full_name}"
        message = (
            f"{'Повторно отправлена' if is_resubmit else 'Отправлена'} работа ученика "
            f"{student.full_name} (попытка {submission.attempt_number}).\n\n"
            f"Проверить: {portal_base}/trainer/submissions"
        )
        for trainer in trainers:
            try:
                CommunicationService.send(
                    db,
                    channel="email",
                    recipient_type="user",
                    recipient_id=trainer.id,
                    created_by=None,
                    dedupe_key=f"codelab-submission:{submission.id}:{submission.attempt_number}:{trainer.id}",
                    context={"subject": subject, "message": message},
                )
            except Exception:
                logger.exception(
                    "codelab webhook: notify failed event=%s submission_id=%s trainer_id=%s",
                    event, submission.id, trainer.id,
                )
    except Exception:
        logger.exception("codelab webhook: submission notification failed for submission %s", submission.id)


@router.post("/courses/webhook")
async def codelab_course_webhook(request: Request, db: Session = Depends(get_db)):
    """Codelab зовёт при смене видимости курса и при сдаче/пересдаче проекта.
    Подпись — HMAC тела общим секретом (заголовок X-LP-Signature, как
    X-Kodex-Signature у progress-sync). Общий event-дискриминатор решает,
    какую из двух схем парсить (у них разная форма тела)."""
    raw = await request.body()
    sig = request.headers.get("X-LP-Signature", "")
    secret = SSO_KODEX_SHARED_SECRET.encode("utf-8")
    if not secret or not sig or not hmac.compare_digest(
        hmac.new(secret, raw, hashlib.sha256).hexdigest(), sig
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверная подпись")

    try:
        event = json.loads(raw).get("event")
    except (json.JSONDecodeError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    if event in SUBMISSION_WEBHOOK_EVENTS:
        payload = CodelabSubmissionWebhook.model_validate_json(raw)
        _notify_trainers_of_submission(db, payload.event, payload.submission)
        return {"ok": True}

    if event not in COURSE_WEBHOOK_EVENTS:
        logger.warning("codelab webhook: unknown event %r", event)
        return {"ok": True}

    payload = CodelabCourseWebhook.model_validate_json(raw)
    c = payload.course
    code = codelab_course_code(c.id)
    item = db.query(CourseCatalogItem).filter(CourseCatalogItem.code == code).first()

    if payload.event == "published":
        base = CODELAB_EXTERNAL_BASE.rstrip("/")
        external_url = f"{base}/api/auth/sso?course={c.id}"
        if item:
            item.name = c.title
            item.description = c.description
            item.external_url = external_url
            item.is_active = True
        else:
            item = CourseCatalogItem(
                code=code,
                name=c.title,
                description=c.description,
                kind=CourseCatalogItemKind.EXTERNAL,
                external_url=external_url,
                is_active=True,
                sort_order=100,
            )
            db.add(item)
            db.flush()
        if item.program_id is None:
            item.program = _program_for_published_course(db, c.title)
        db.commit()
    elif payload.event in ("unpublished", "deleted"):
        if item:
            item.is_active = False
            db.commit()
    return {"ok": True}

    return {"ok": True}


# ══════════ Студия методиста / кабинет преподавателя — проксирование Codelab ═══
# Методист создаёт/публикует курсы, преподаватель смотрит и оценивает посылки —
# из своего аккаунта портала, не заходя в Codelab напрямую (как у PixelForge/Kodex).
# Портал ничего не хранит, только прокидывает в /api/lms-admin/** Codelab с
# HMAC-подписью (codelab_client). Курс создаёт методист (codelab.manage);
# посылки смотрит и оценивает любой, у кого есть codelab.access (тренер тоже).

def _raise(e: CodelabError):
    raise HTTPException(
        status_code=e.status_code if e.status_code < 500 else 502,
        detail=e.detail if e.status_code < 500 else f"Codelab недоступен: {e.detail}",
    )


def _manage(current_user: User = Depends(auth.require_permission("codelab.manage"))) -> User:
    return current_user


def _access(current_user: User = Depends(auth.require_permission("codelab.access"))) -> User:
    return current_user


def _submissions_view(current_user: User = Depends(auth.get_current_active_user)) -> User:
    """Просмотр сданных работ: codelab.access (как раньше) ИЛИ отдельное узкое
    submissions.access — чтобы кастомная роль могла получить доступ именно к
    разделу «Работы учеников» без полного codelab.access (курсы, аналитика)."""
    if not (auth.has_permission(current_user, "codelab.access") or auth.has_permission(current_user, "submissions.access")):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return current_user


def _submissions_review(current_user: User = Depends(auth.get_current_active_user)) -> User:
    """Решение по работе (принять/на доработку): codelab.access ИЛИ submissions.review."""
    if not (auth.has_permission(current_user, "codelab.access") or auth.has_permission(current_user, "submissions.review")):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return current_user


@router.get("/admin/courses")
async def admin_list_courses(current_user: User = Depends(_access)):
    """Read-only course list for staff who can review learner submissions."""
    try:
        return await cl.list_courses(current_user)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/courses", status_code=status.HTTP_201_CREATED)
async def admin_create_course(
    payload: CodelabCourseCreate,
    current_user: User = Depends(_manage),
    db: Session = Depends(get_db),
):
    try:
        course = await cl.create_course(current_user, payload.model_dump(exclude_unset=True))
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "create", "codelab_course", course.get("id"), {"title": course.get("title")})
    return course


@router.put("/admin/courses/{course_id}")
async def admin_update_course(
    course_id: int, payload: CodelabCourseUpdate,
    current_user: User = Depends(_manage), db: Session = Depends(get_db),
):
    try:
        course = await cl.update_course(current_user, course_id, payload.model_dump(exclude_unset=True))
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "update", "codelab_course", course_id, {})
    return course


@router.put("/admin/courses/{course_id}/archive")
async def admin_archive_course(
    course_id: int, payload: CodelabCourseArchiveIn,
    current_user: User = Depends(_manage), db: Session = Depends(get_db),
):
    try:
        course = await cl.archive_course(current_user, course_id, payload.archived)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "archive" if payload.archived else "unarchive", "codelab_course", course_id, {})
    return course


@router.delete("/admin/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_course(course_id: int, current_user: User = Depends(_manage), db: Session = Depends(get_db)):
    try:
        await cl.delete_course(current_user, course_id)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "delete", "codelab_course", course_id, {})


@router.post("/admin/courses/{course_id}/tasks", status_code=status.HTTP_201_CREATED)
async def admin_create_task(course_id: int, payload: dict, current_user: User = Depends(_manage)):
    try:
        return await cl.create_task(current_user, course_id, payload)
    except CodelabError as e:
        _raise(e)


@router.get("/admin/tasks/{task_id}")
async def admin_get_task(task_id: int, current_user: User = Depends(_submissions_view)):
    """Read-only: отдаёт задачу целиком, включая скрытые тесты. Доступно не
    только методисту (codelab.manage), но и тренеру (submissions.access/
    codelab.access) — тренеру нужно видеть задачу полностью при разборе
    посылки ученика (Codelab сам ограничивает это ролью teacher/methodist/admin,
    см. lms_admin.get_task)."""
    try:
        return await cl.get_task(current_user, task_id)
    except CodelabError as e:
        _raise(e)


@router.put("/admin/tasks/{task_id}")
async def admin_update_task(task_id: int, payload: dict, publish: bool = Query(True), current_user: User = Depends(_manage)):
    try:
        return await cl.update_task(current_user, task_id, payload, publish=publish)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/courses/{course_id}/items", status_code=status.HTTP_201_CREATED)
async def admin_create_item(course_id: int, payload: dict, publish: bool = Query(True), current_user: User = Depends(_manage)):
    try:
        return await cl.create_item(current_user, course_id, payload, publish=publish)
    except CodelabError as e:
        _raise(e)


async def _package_uploads(package: UploadFile, assets: List[UploadFile]):
    package_data = await package.read()
    asset_data = []
    for asset in assets:
        asset_data.append((asset.filename or "asset.png", await asset.read(), asset.content_type or "application/octet-stream"))
    return package.filename or "package.json", package_data, asset_data


@router.post("/admin/courses/{course_id}/import-package/preview")
async def admin_preview_import_package(
    course_id: int,
    package: UploadFile = FastAPIFile(...),
    assets: List[UploadFile] = FastAPIFile(default=[]),
    current_user: User = Depends(_manage),
):
    try:
        package_filename, package_data, asset_data = await _package_uploads(package, assets)
        return await cl.preview_import_package(current_user, course_id, package_filename, package_data, asset_data)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/courses/{course_id}/import-tasks/preview")
async def admin_preview_import_tasks(course_id: int, file: UploadFile = FastAPIFile(...), task_type: str = Query("ege_task"), current_user: User = Depends(_manage)):
    if task_type not in ("oge_task", "ege_task"):
        raise HTTPException(status_code=422, detail="Неизвестный тип экзаменационного задания")
    try:
        return await cl.preview_import_tasks(current_user, course_id, file.filename or "tasks.csv", await file.read(), task_type)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/courses/{course_id}/import-tasks")
async def admin_import_tasks(course_id: int, file: UploadFile = FastAPIFile(...), task_type: str = Query("ege_task"), publish: bool = Query(False), current_user: User = Depends(_manage), db: Session = Depends(get_db)):
    if task_type not in ("oge_task", "ege_task"):
        raise HTTPException(status_code=422, detail="Неизвестный тип экзаменационного задания")
    try:
        result = await cl.import_tasks(current_user, course_id, file.filename or "tasks.csv", await file.read(), task_type, publish)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "import", "codelab_exam_tasks", course_id, {"type": task_type, "result": result})
    return result


@router.post("/admin/courses/{course_id}/import-package")
async def admin_import_package(
    course_id: int,
    package: UploadFile = FastAPIFile(...),
    assets: List[UploadFile] = FastAPIFile(default=[]),
    publish: bool = Query(False),
    current_user: User = Depends(_manage),
    db: Session = Depends(get_db),
):
    try:
        package_filename, package_data, asset_data = await _package_uploads(package, assets)
        result = await cl.import_package(current_user, course_id, package_filename, package_data, asset_data, publish=publish)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "import", "codelab_package", course_id, {
        "package": package_filename, "assets": len(asset_data), "published": publish,
    })
    return result


@router.get("/admin/items/{item_id}")
async def admin_get_item(item_id: int, current_user: User = Depends(_manage)):
    """Полное содержимое одного элемента — get_course_tree теперь lean на
    стороне Codelab (см. app/services/codelab_client.py), конструктор
    дозапрашивает это при открытии элемента на редактирование."""
    try:
        return await cl.get_item(current_user, item_id)
    except CodelabError as e:
        _raise(e)


@router.put("/admin/items/{item_id}")
async def admin_update_item(item_id: int, payload: dict, publish: bool = Query(True), current_user: User = Depends(_manage)):
    try:
        return await cl.update_item(current_user, item_id, payload, publish=publish)
    except CodelabError as e:
        _raise(e)


@router.delete("/admin/items/{item_id}")
async def admin_delete_item(item_id: int, publish: bool = Query(True), current_user: User = Depends(_manage)):
    try:
        await cl.delete_item(current_user, item_id, publish=publish)
    except CodelabError as e:
        _raise(e)
        return
    return {"ok": True}


@router.put("/admin/items/{item_id}/archive")
async def admin_archive_item(item_id: int, payload: dict, publish: bool = Query(True), current_user: User = Depends(_manage)):
    try:
        return await cl.archive_item(current_user, item_id, bool(payload.get("archived")), publish=publish)
    except CodelabError as e:
        _raise(e)


@router.put("/admin/courses/{course_id}/items/reorder")
async def admin_reorder_items(
    course_id: int, payload: CodelabItemsReorderIn,
    publish: bool = Query(True),
    current_user: User = Depends(_manage), db: Session = Depends(get_db),
):
    """Переставить siblings (одного parent_id) внутри курса. Codelab не даёт
    batch/transactional эндпоинта для этого — шлём PUT .../items/{id} с новым
    position по одному элементу за раз (best-effort, без настоящего rollback
    при обрыве на середине — см. обсуждение в задаче). parent_id не меняется:
    cross-parent move не поддерживается."""
    try:
        tree = await cl.get_course_tree(current_user, course_id)
    except CodelabError as e:
        _raise(e)
        return

    by_id: Dict[int, dict] = {}

    def _walk(nodes):
        for n in nodes:
            by_id[n["id"]] = n
            _walk(n.get("children") or [])

    _walk(tree)

    item_ids = payload.item_ids
    if len(item_ids) != len(set(item_ids)):
        raise HTTPException(status_code=400, detail="item_ids содержит дубликаты")

    missing = [i for i in item_ids if i not in by_id]
    if missing:
        raise HTTPException(status_code=404, detail=f"Элементы не найдены в этом курсе: {missing}")

    for item_id in item_ids:
        if by_id[item_id].get("parent_id") != payload.parent_id:
            raise HTTPException(status_code=400, detail=f"Элемент {item_id} не принадлежит указанному parent_id")

    siblings = {n["id"] for n in by_id.values() if n.get("parent_id") == payload.parent_id}
    if siblings != set(item_ids):
        raise HTTPException(status_code=400, detail="item_ids должен содержать ровно всех siblings этого parent_id, не подмножество")

    updated_ids: List[int] = []
    for position, item_id in enumerate(item_ids):
        if by_id[item_id].get("position") == position:
            continue
        try:
            await cl.update_item(current_user, item_id, {"position": position}, publish=publish)
        except CodelabError as e:
            raise HTTPException(
                status_code=e.status_code if e.status_code < 500 else 502,
                detail={
                    "message": e.detail if e.status_code < 500 else f"Codelab недоступен: {e.detail}",
                    "updated_item_ids": updated_ids,
                    "failed_item_id": item_id,
                },
            )
        updated_ids.append(item_id)

    log_action(db, current_user.id, "reorder", "codelab_item", course_id, {"parent_id": payload.parent_id, "item_ids": item_ids})

    try:
        return await cl.get_course_tree(current_user, course_id)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/uploads")
async def admin_upload_file(file: UploadFile = FastAPIFile(...), current_user: User = Depends(_manage)):
    """EDT-002/008: изображения из rich-text редактора (вставка через Ctrl+V,
    drag-drop или кнопку) — сохраняются в Codelab, не на портале, потому что
    учебный контент и так живёт там (см. codelab_client.upload_file).

    Codelab возвращает url относительным ("/uploads/xxx.png") — годится для
    его собственного фронтенда (студент видит материал на codelab.tirskix.space),
    но не для предпросмотра прямо здесь, в редакторе на портале: относительно
    ЭТОГО домена такого файла нет. Возвращаем абсолютный URL на Codelab."""
    data = await file.read()
    try:
        result = await cl.upload_file(current_user, file.filename or "upload", file.content_type or "", data)
    except CodelabError as e:
        _raise(e)
        return
    if isinstance(result, dict) and isinstance(result.get("url"), str) and result["url"].startswith("/"):
        result["url"] = f"{CODELAB_EXTERNAL_BASE}{result['url']}"
    return result


@router.get("/admin/courses/{course_id}/tree")
async def admin_get_course_tree(course_id: int, current_user: User = Depends(_access)):
    """Read-only tree used to choose projects in the submissions workspace."""
    try:
        return await cl.get_course_tree(current_user, course_id)
    except CodelabError as e:
        _raise(e)


@router.get("/admin/courses/{course_id}/draft-status")
async def admin_get_draft_status(course_id: int, current_user: User = Depends(_manage)):
    try:
        return await cl.get_draft_status(current_user, course_id)
    except CodelabError as e:
        _raise(e)


@router.get("/admin/courses/{course_id}/validation")
async def admin_get_course_validation(course_id: int, current_user: User = Depends(_manage)):
    try:
        return await cl.get_validation(current_user, course_id)
    except CodelabError as e:
        _raise(e)


@router.post("/admin/courses/{course_id}/restore-draft")
async def admin_restore_draft(course_id: int, current_user: User = Depends(_manage), db: Session = Depends(get_db)):
    try:
        result = await cl.restore_draft(current_user, course_id)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "restore_draft", "codelab_course", course_id, {})
    return result


@router.post("/admin/courses/{course_id}/publish")
async def admin_publish_course(course_id: int, current_user: User = Depends(_manage), db: Session = Depends(get_db)):
    try:
        course = await cl.publish_course(current_user, course_id)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "publish", "codelab_course", course_id, {})
    return course


@router.post("/admin/courses/{course_id}/unpublish")
async def admin_unpublish_course(course_id: int, current_user: User = Depends(_manage), db: Session = Depends(get_db)):
    try:
        return await cl.unpublish_course(current_user, course_id)
    except CodelabError as e:
        _raise(e)


# ─── Кабинет преподавателя (TCH-001/003/004) ───────────────────────────────────

@router.get("/admin/courses/{course_id}/submissions")
async def admin_list_submissions(course_id: int, current_user: User = Depends(_submissions_view), db: Session = Depends(get_db)):
    """RBAC-002: методист/админ видят все посылки курса; тренер — только
    учеников своих групп. Codelab не знает про группы LMS, поэтому список
    приходит целиком, а фильтрация по группе — здесь."""
    try:
        rows = await cl.list_course_submissions(current_user, course_id)
    except CodelabError as e:
        _raise(e)
        return

    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        my_student_ids = _trainer_student_ids(db, current_user.id)
        rows = [
            r for r in rows
            if _student_id_from_external_ref(r.get("student_external_ref", "")) in my_student_ids
        ]
    return rows


@router.put("/admin/courses/{course_id}/submissions/{submission_id}/grade")
async def admin_grade_submission(
    course_id: int,
    submission_id: int,
    payload: CodelabGradeIn,
    current_user: User = Depends(_submissions_review),
    db: Session = Depends(get_db),
):
    """RBAC-002: тренер может оценивать только посылки учеников своих групп.
    Раньше эндпоинт не принимал course_id вообще, и эту проверку сделать
    было нечем (мог оценить чужую посылку, если угадал её id) — теперь
    сверяем через список посылок курса, который и так фильтруется по группе."""
    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        try:
            course_rows = await cl.list_course_submissions(current_user, course_id)
        except CodelabError as e:
            _raise(e)
            return
        target = next((r for r in course_rows if r.get("submission_id") == submission_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Посылка не найдена в этом курсе")
        my_student_ids = _trainer_student_ids(db, current_user.id)
        if _student_id_from_external_ref(target.get("student_external_ref", "")) not in my_student_ids:
            raise HTTPException(status_code=403, detail="Ученик не из ваших групп")

    try:
        result = await cl.grade_submission(current_user, course_id, submission_id, payload.score, payload.comment)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "grade", "codelab_submission", submission_id, {"score": payload.score})
    return result


@router.post("/admin/courses/{course_id}/submissions/rerun")
async def admin_rerun_submissions(
    course_id: int,
    payload: dict,
    current_user: User = Depends(_manage),
    db: Session = Depends(get_db),
):
    """TASK-007: массовая перепроверка после исправления тестов — только
    методисту (codelab.manage), не тренеру: перезапуск проверки — авторское
    действие над задачей, не просмотр/оценка конкретного ученика."""
    try:
        result = await cl.rerun_submissions(current_user, course_id, payload.get("submission_ids", []))
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "rerun", "codelab_submissions", course_id, {"count": len(payload.get("submission_ids", []))})
    return result


async def _get_and_authorize_project_row(
    current_user: User, db: Session, course_id: int, item_id: int, submission_id: int,
) -> dict:
    """RBAC-002 для проектов — по образцу admin_grade_submission: сверяем
    принадлежность сдачи группе тренера через ростер (в нём же и весь список
    файлов сдачи — используется ниже, чтобы не разрешить скачать/прокомментировать
    файл ЧУЖОЙ сдачи, даже если её id угадать, см. вызовы ниже)."""
    try:
        rows = await cl.list_project_submissions(current_user, course_id, item_id)
    except CodelabError as e:
        _raise(e)
        return {}
    target = next((r for r in rows if r.get("id") == submission_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Сдача не найдена в этом проекте")
    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        my_student_ids = _trainer_student_ids(db, current_user.id)
        if _student_id_from_external_ref(target.get("student_external_ref", "")) not in my_student_ids:
            raise HTTPException(status_code=403, detail="Ученик не из ваших групп")
    return target


def _notify_student_revision_requested(db: Session, target: dict, comment: str, trainer: User) -> None:
    """Уведомляет ученика (точнее, родителя — так уже устроен
    CommunicationService._resolve_recipient для recipient_type="student"), что
    его работу отправили на доработку. `comment` — именно только что введённый
    комментарий тренера (payload.comment), а не старое значение из `target`,
    которое снято до применения текущего решения. Best-effort: ошибка отправки
    не должна ронять сам review-эндпоинт, поэтому не поднимаем исключение наружу."""
    student_id = _student_id_from_external_ref(target.get("student_external_ref", ""))
    if not student_id:
        return
    try:
        CommunicationService.send(
            db,
            channel="email",
            recipient_type="student",
            recipient_id=student_id,
            created_by=trainer.id,
            dedupe_key=f"codelab-revision:{target.get('id')}:{target.get('attempt_number')}",
            context={
                "subject": f"Доработка: {target.get('item_title') or 'проект'}",
                "message": (
                    f"Здравствуйте!\n\n"
                    f"Работа «{target.get('item_title') or ''}» отправлена на доработку "
                    f"тренером {trainer.full_name or trainer.email}.\n\n"
                    f"Комментарий: {comment}"
                ),
            },
        )
    except Exception:
        logger.exception("codelab: revision notification failed for submission %s", target.get("id"))


@router.get("/admin/courses/{course_id}/projects/{item_id}/submissions")
async def admin_list_project_submissions(
    course_id: int, item_id: int, current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    """RBAC-002: методист/админ видят весь ростер проекта; тренер — только
    учеников своих групп (включая тех, кто ещё не начал сдавать — заводится
    пустой черновик на стороне Codelab, см. project_admin._ensure_roster_submissions,
    иначе некому было бы слать напоминание)."""
    try:
        rows = await cl.list_project_submissions(current_user, course_id, item_id)
    except CodelabError as e:
        _raise(e)
        return

    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        my_student_ids = _trainer_student_ids(db, current_user.id)
        rows = [r for r in rows if _student_id_from_external_ref(r.get("student_external_ref", "")) in my_student_ids]
    return rows


@router.get("/admin/courses/{course_id}/projects/{item_id}/submissions/{submission_id}")
async def admin_get_project_submission(
    course_id: int, item_id: int, submission_id: int,
    current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    await _get_and_authorize_project_row(current_user, db, course_id, item_id, submission_id)
    try:
        return await cl.get_project_submission(current_user, submission_id)
    except CodelabError as e:
        _raise(e)


@router.get("/admin/courses/{course_id}/projects/{item_id}/submissions/{submission_id}/files/{file_id}/download")
async def admin_download_project_file(
    course_id: int, item_id: int, submission_id: int, file_id: int,
    current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    target = await _get_and_authorize_project_row(current_user, db, course_id, item_id, submission_id)
    if not any(f.get("id") == file_id for f in target.get("files", [])):
        raise HTTPException(status_code=404, detail="Файл не относится к этой сдаче")

    try:
        upstream = await cl.download_project_file(current_user, file_id)
    except CodelabError as e:
        _raise(e)
        return
    return Response(
        content=upstream.content,
        media_type=upstream.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": upstream.headers.get("content-disposition", "attachment")},
    )


@router.post("/admin/courses/{course_id}/projects/{item_id}/submissions/{submission_id}/files/{file_id}/comments")
async def admin_comment_project_file(
    course_id: int, item_id: int, submission_id: int, file_id: int, payload: CodelabProjectCommentIn,
    current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    target = await _get_and_authorize_project_row(current_user, db, course_id, item_id, submission_id)
    if not any(f.get("id") == file_id for f in target.get("files", [])):
        raise HTTPException(status_code=404, detail="Файл не относится к этой сдаче")

    try:
        result = await cl.comment_project_file(current_user, file_id, payload.body)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "comment", "codelab_project_file", file_id, {})
    return result


def _adjust_revision_required_count(db: Session, student_id: int, course_id: int, delta: int) -> None:
    """П.20: агрегат «сколько проектов этого курса у ученика на доработке»,
    для бейджа на карточке курса в Student Portal — без копирования самих
    сдач. delta вычисляется вызывающим кодом по факту смены статуса ОДНОГО
    проекта (старый статус vs только что принятое решение), поэтому здесь
    достаточно применить его к счётчику, не пересчитывая остальные проекты
    курса заново."""
    if delta == 0:
        return
    item = db.query(CourseCatalogItem).filter(CourseCatalogItem.code == codelab_course_code(course_id)).first()
    if not item:
        return
    progress = (
        db.query(StudentCourseProgress)
        .filter(StudentCourseProgress.student_id == student_id, StudentCourseProgress.catalog_item_id == item.id)
        .first()
    )
    if not progress:
        if delta <= 0:
            return
        progress = StudentCourseProgress(student_id=student_id, catalog_item_id=item.id, revision_required_count=0)
        db.add(progress)
    progress.revision_required_count = max(0, (progress.revision_required_count or 0) + delta)
    db.commit()


@router.put("/admin/courses/{course_id}/projects/{item_id}/submissions/{submission_id}/review")
async def admin_review_project_submission(
    course_id: int, item_id: int, submission_id: int, payload: CodelabProjectReviewIn,
    current_user: User = Depends(_submissions_review), db: Session = Depends(get_db),
):
    """GRD-004-аналог: тренер (только своей группы) или методист/админ
    принимает работу или отправляет на доработку."""
    target = await _get_and_authorize_project_row(current_user, db, course_id, item_id, submission_id)
    try:
        result = await cl.review_project_submission(current_user, submission_id, payload.decision, payload.score, payload.comment)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, payload.decision, "codelab_project_submission", submission_id, {"score": payload.score})

    old_status = target.get("status")
    student_id = _student_id_from_external_ref(target.get("student_external_ref", ""))
    if student_id is not None:
        was_pending = old_status == "needs_revision"
        is_pending = payload.decision == "needs_revision"
        if was_pending != is_pending:
            _adjust_revision_required_count(db, student_id, course_id, 1 if is_pending else -1)

    if payload.decision == "needs_revision":
        _notify_student_revision_requested(db, target, payload.comment, current_user)
    return result


@router.post("/admin/courses/{course_id}/projects/{item_id}/submissions/{submission_id}/remind")
async def admin_remind_project_submission(
    course_id: int, item_id: int, submission_id: int,
    current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    await _get_and_authorize_project_row(current_user, db, course_id, item_id, submission_id)
    try:
        result = await cl.remind_project_submission(current_user, submission_id)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "remind", "codelab_project_submission", submission_id, {})
    return result


@router.post("/admin/courses/{course_id}/students/{student_id}/remind")
async def admin_remind_course_student(
    course_id: int, student_id: int, payload: dict = Body(default={}),
    current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    """Адресное напоминание ученику из аналитики риска курса."""
    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        if student_id not in _trainer_student_ids(db, current_user.id):
            raise HTTPException(status_code=403, detail="Ученик не входит в вашу группу")
    try:
        result = await cl.remind_course_student(current_user, course_id, student_id, payload.get("reason"))
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "remind", "codelab_course_student", student_id, {"course_id": course_id})
    return result


@router.get("/admin/courses/{course_id}/student-reminders")
async def admin_list_course_student_reminders(
    course_id: int, current_user: User = Depends(_submissions_view), db: Session = Depends(get_db),
):
    """История адресных напоминаний для защиты от повторной отправки."""
    rows = db.query(ActionLog).filter(
        ActionLog.action_type == "remind",
        ActionLog.entity_type == "codelab_course_student",
    ).order_by(ActionLog.created_at.desc()).all()
    allowed = None
    if auth.resolve_effective_role(current_user) == UserRole.TRAINER:
        allowed = _trainer_student_ids(db, current_user.id)
    return _latest_course_student_reminders(rows, course_id, allowed)


def _latest_course_student_reminders(rows, course_id: int, allowed_student_ids=None) -> list[dict]:
    """Оставляет последнее напоминание на ученика; rows уже отсортированы."""
    result = []
    seen_student_ids = set()
    for row in rows:
        details = row.details or {}
        if details.get("course_id") != course_id or (
            allowed_student_ids is not None and row.entity_id not in allowed_student_ids
        ):
            continue
        if row.entity_id in seen_student_ids:
            continue
        seen_student_ids.add(row.entity_id)
        result.append({"student_id": row.entity_id, "sent_at": row.created_at})
    return result


# ─── Работы учеников: сквозной список по всем курсам (Trainer Cockpit) ─────

def _tree_roots(tree) -> list:
    if isinstance(tree, list):
        return tree
    if isinstance(tree, dict):
        if isinstance(tree.get("items"), list):
            return tree["items"]
        if isinstance(tree.get("tree"), list):
            return tree["tree"]
        if isinstance(tree.get("children"), list):
            return [tree]
    return []


def _walk_project_items(items: list) -> list:
    """Рекурсивно обходит дерево курса (module/submodule/topic/subtopic) и
    собирает элементы type="project" (проекты с ручной проверкой)."""
    found: list = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "project":
            found.append(item)
        children = item.get("children")
        if children:
            found.extend(_walk_project_items(children))
    return found


def _submission_date(row: dict) -> str:
    return str(row.get("submitted_at") or row.get("created_at") or "")


def _latest_submission(rows: list[dict]) -> list[dict]:
    """Collapse attempts to the latest row per student and learning item.

    Codelab returns a history-shaped list for some deployments and a latest
    attempt list for others. The trainer feed must not show duplicate cards when
    the upstream response contains both forms.
    """
    latest: dict[tuple[str, object], dict] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("status") == "draft":
            continue
        external_ref = row.get("student_external_ref") or ""
        item_key = (
            row.get("item_id")
            or row.get("learning_item_id")
            or row.get("task_id")
            or row.get("item_title")
            or row.get("submission_id", row.get("id"))
        )
        key = (external_ref, item_key)
        current = latest.get(key)
        current_attempt = int(current.get("attempt_number") or 0) if current else -1
        row_attempt = int(row.get("attempt_number") or 0)
        if current is None or (row_attempt, _submission_date(row)) >= (current_attempt, _submission_date(current)):
            latest[key] = row
    return list(latest.values())


def _with_submission_context(
    row: dict,
    *,
    submission_type: str,
    course: dict,
    item: dict | None = None,
    student_context: dict[int, dict] | None = None,
) -> dict | None:
    external_ref = row.get("student_external_ref") or ""
    student_id = _student_id_from_external_ref(external_ref)
    # An unparseable external reference cannot be safely scoped to an LMS
    # trainer. Do not expose that work in the unified feed.
    if student_id is None:
        logger.warning(
            "codelab trainer feed: skipping unresolved student_external_ref=%r submission_id=%r",
            external_ref,
            row.get("submission_id", row.get("id")),
        )
        return None
    context = (student_context or {}).get(student_id, {})
    result = {
        **row,
        "submission_type": submission_type,
        "submission_id": row.get("submission_id", row.get("id")),
        "course_id": course.get("id"),
        "course_title": course.get("title"),
        # Для задач (submission_type="task") Codelab отдаёт только
        # problem_revision_id (SubmissionReviewOut) — не совпадает с id узла
        # дерева курса, но именно его принимает GET /admin/tasks/{id}, которым
        # тренер смотрит задачу целиком (TrainerSubmissionsPage).
        "item_id": row.get("item_id") or row.get("learning_item_id") or row.get("task_id") or row.get("problem_revision_id") or (item or {}).get("id"),
        "item_title": row.get("item_title") or (item or {}).get("title"),
        "group_id": context.get("group_id"),
        "group_name": context.get("group_name"),
    }
    return result


@router.get("/trainer/submissions")
async def list_trainer_submissions(
    current_user: User = Depends(_submissions_view),
    db: Session = Depends(get_db),
):
    """Unified trainer feed for ordinary tasks and manually reviewed projects.

    Codelab remains the source of truth; this endpoint only joins course/item
    context and applies the LMS active-group scope before returning rows.
    """
    is_trainer = auth.resolve_effective_role(current_user) == UserRole.TRAINER
    student_context = _trainer_student_context(db, current_user.id) if is_trainer else None
    my_student_ids = set(student_context or {})

    try:
        courses = await cl.list_courses(current_user)
    except CodelabError as e:
        _raise(e)
        return

    results: list[dict] = []
    unresolved = 0
    for course in courses:
        course_id = course.get("id")
        if not course_id:
            continue
        try:
            task_rows = await cl.list_course_submissions(current_user, course_id)
        except CodelabError:
            task_rows = []
        for row in _latest_submission(task_rows):
            sid = _student_id_from_external_ref(row.get("student_external_ref", ""))
            if sid is None or (is_trainer and sid not in my_student_ids):
                unresolved += int(sid is None)
                continue
            item_row = _with_submission_context(
                row, submission_type="task", course=course, student_context=student_context,
            )
            if item_row:
                results.append(item_row)

        try:
            tree = await cl.get_course_tree(current_user, course_id)
        except CodelabError:
            continue
        for item in _walk_project_items(_tree_roots(tree)):
            item_id = item.get("id")
            if not item_id:
                continue
            try:
                project_rows = await cl.list_project_submissions(current_user, course_id, item_id)
            except CodelabError:
                continue
            for row in _latest_submission(project_rows):
                sid = _student_id_from_external_ref(row.get("student_external_ref", ""))
                if sid is None or (is_trainer and sid not in my_student_ids):
                    unresolved += int(sid is None)
                    continue
                item_row = _with_submission_context(
                    row, submission_type="project", course=course, item=item, student_context=student_context,
                )
                if item_row:
                    results.append(item_row)

    if unresolved:
        logger.warning("codelab trainer feed: skipped %s rows with unresolved student references", unresolved)
    results.sort(key=_submission_date, reverse=True)
    return results


@router.get("/trainer/pending-reviews")
async def list_pending_project_reviews(
    current_user: User = Depends(_submissions_view),
    db: Session = Depends(get_db),
):
    """Сквозной список сдач проектов (ручная проверка) по всем опубликованным
    курсам Codelab — для карточки «Работы учеников» в Trainer Cockpit и
    страницы /trainer/submissions. Ничего не хранит локально, это агрегация
    уже существующих эндпоинтов (list_courses/get_course_tree/
    list_project_submissions), которые сами достаточны для истории попыток и
    проверки (CodelabProjectSubmission.history/reviewed_at/review_comment) —
    поэтому отдельная локальная модель для этого не заводится.

    RBAC-002: тренер видит сдачи только учеников своих активных групп (как и
    в admin_list_submissions/admin_list_project_submissions); methodist/admin
    видят все. Статус "draft" (ученик ещё не начинал) не возвращается."""
    is_trainer = auth.resolve_effective_role(current_user) == UserRole.TRAINER
    my_student_ids = _trainer_student_ids(db, current_user.id) if is_trainer else set()

    try:
        courses = await cl.list_courses(current_user)
    except CodelabError as e:
        _raise(e)
        return

    results: list[dict] = []
    for course in courses:
        if course.get("status") != "published" or course.get("is_archived"):
            continue
        try:
            tree = await cl.get_course_tree(current_user, course["id"])
        except CodelabError:
            continue
        for item in _walk_project_items(_tree_roots(tree)):
            try:
                rows = await cl.list_project_submissions(current_user, course["id"], item.get("id"))
            except CodelabError:
                continue
            for row in rows:
                if row.get("status") == "draft":
                    continue
                if is_trainer:
                    sid = _student_id_from_external_ref(row.get("student_external_ref", ""))
                    if sid not in my_student_ids:
                        continue
                results.append({
                    **row,
                    "course_id": course.get("id"),
                    "course_title": course.get("title"),
                    "item_id": item.get("id"),
                    "item_title": item.get("title"),
                })

    results.sort(key=lambda r: r.get("submitted_at") or "", reverse=True)
    return results


@router.get("/admin/courses/{course_id}/analytics")
async def admin_get_course_analytics(course_id: int, current_user: User = Depends(_access)):
    """ANA-001/002/005: агрегаты курса и рейтинг задач по сложности."""
    if auth.resolve_effective_role(current_user) not in (UserRole.OWNER, UserRole.ADMIN, UserRole.METHODIST):
        raise HTTPException(status_code=403, detail="Аналитика всего курса доступна методисту или администратору")
    try:
        return await cl.get_course_analytics(current_user, course_id)
    except CodelabError as e:
        _raise(e)


@router.get("/admin/status")
async def admin_get_system_status(current_user: User = Depends(_manage)):
    """ADM-004: очередь, признаки зависшего воркера, системные ошибки,
    хранилище. Не методисту (у него тоже есть codelab.manage) — только
    admin/owner, это эксплуатационная информация, не учебная."""
    effective_role = auth.resolve_effective_role(current_user)
    if effective_role not in (UserRole.ADMIN, UserRole.OWNER):
        raise HTTPException(status_code=403, detail="Доступно только администратору")
    try:
        return await cl.get_system_status(current_user)
    except CodelabError as e:
        _raise(e)


def _require_admin_or_owner(current_user: User) -> None:
    """IAM-004: как admin/status выше — не методисту с его codelab.manage,
    только admin/owner (эксплуатационное управление учётками, не учебное)."""
    effective_role = auth.resolve_effective_role(current_user)
    if effective_role not in (UserRole.ADMIN, UserRole.OWNER):
        raise HTTPException(status_code=403, detail="Доступно только администратору")


@router.get("/admin/users")
async def admin_list_codelab_users(q: str | None = None, current_user: User = Depends(_manage)):
    """IAM-004: поиск пользователей Codelab для блокировки/просмотра истории входов."""
    _require_admin_or_owner(current_user)
    try:
        return await cl.list_codelab_users(current_user, q)
    except CodelabError as e:
        _raise(e)


@router.put("/admin/users/{codelab_user_id}/block")
async def admin_set_codelab_user_blocked(
    codelab_user_id: int,
    payload: dict,
    current_user: User = Depends(_manage),
    db: Session = Depends(get_db),
):
    """IAM-004: блокировка/разблокировка учётной записи Codelab."""
    _require_admin_or_owner(current_user)
    try:
        result = await cl.set_codelab_user_blocked(current_user, codelab_user_id, bool(payload.get("blocked")))
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "block" if payload.get("blocked") else "unblock", "codelab_user", codelab_user_id, {})
    return result


@router.post("/admin/users/{codelab_user_id}/terminate-sessions")
async def admin_terminate_codelab_user_sessions(
    codelab_user_id: int,
    current_user: User = Depends(_manage),
    db: Session = Depends(get_db),
):
    """IAM-004: завершить все активные сессии пользователя Codelab."""
    _require_admin_or_owner(current_user)
    try:
        result = await cl.terminate_codelab_user_sessions(current_user, codelab_user_id)
    except CodelabError as e:
        _raise(e)
        return
    log_action(db, current_user.id, "terminate_sessions", "codelab_user", codelab_user_id, {})
    return result


@router.get("/admin/users/{codelab_user_id}/login-history")
async def admin_get_codelab_user_login_history(codelab_user_id: int, current_user: User = Depends(_manage)):
    """IAM-004: история входов пользователя Codelab."""
    _require_admin_or_owner(current_user)
    try:
        return await cl.get_codelab_user_login_history(current_user, codelab_user_id)
    except CodelabError as e:
        _raise(e)
