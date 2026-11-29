"""API для тренера: занятия по расписанию и посещаемость."""
import calendar
import logging
from datetime import date, time, datetime, timedelta
from typing import List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.academic_month import get_academic_window
from app.database import get_db
from app import auth
from app.routers.action_log import log_action
from app.services.absence_makeup import credit_makeup_for_absence
from app.services.communication_hub import CommunicationService
from app.services.student_activity import log_student_activity
from app.services.student_card_period import (
    check_lesson_payment_threshold,
    is_student_on_grant,
    set_card_payment_dates_from_training_start,
)
from app.models import (
    User,
    Group,
    GroupStatus,
    GroupSchedule,
    GroupStudent,
    GroupStudentSchedule,
    LessonAttendance,
    LessonCancellation,
    LessonTrainerOverride,
    LessonSlotExtraPolicy,
    GroupLessonSlot,
    LessonRosterExclusion,
    UserRole,
    Student,
    StudentStatus,
    Abonement,
    StudentAccount,
    StudentAccountTransaction,
    StudentAccountTransactionKind,
    AbsenceFollowUp,
    StudentFreeze,
    CustomLesson,
    CustomLessonStudent,
    TrainerLessonReview,
)
from app.schemas.groups import (
    TrainerLessonSlotResponse,
    LessonAttendanceSave,
    MoveLessonPayload,
    CancelLessonPayload,
    RestoreLessonPayload,
    CreateLessonSlotPayload,
    AddStudentToLessonPayload,
    RemoveStudentFromLessonPayload,
    SetLessonTrainerPayload,
)
from app.schemas.trainer_lesson_reviews import TrainerLessonReviewCreate, TrainerLessonReviewResponse
from app.schemas.sales import (
    CustomLessonAttendancePayload,
    CustomLessonResponse,
)
from app.student_display import get_student_display_name, get_students_display_names

router = APIRouter()
logger = logging.getLogger(__name__)


def _ensure_review_access(db: Session, payload: TrainerLessonReviewCreate, current_user: User) -> Group:
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    override = db.query(LessonTrainerOverride).filter(
        LessonTrainerOverride.group_id == payload.group_id,
        LessonTrainerOverride.lesson_date == payload.lesson_date,
        LessonTrainerOverride.start_time == payload.start_time,
        LessonTrainerOverride.end_time == payload.end_time,
        LessonTrainerOverride.trainer_id == current_user.id,
    ).first()
    if _lessons_effective_role(current_user) == UserRole.TRAINER and group.trainer_id != current_user.id and not override:
        raise HTTPException(status_code=403, detail="Not your lesson")
    student_access = db.query(GroupStudent).filter(
        GroupStudent.group_id == payload.group_id,
        GroupStudent.student_id == payload.student_id,
    ).first()
    if not student_access:
        raise HTTPException(status_code=400, detail="Student is not in this group")
    return group


@router.get("/reviews", response_model=TrainerLessonReviewResponse)
async def get_lesson_review(
    group_id: int,
    student_id: int,
    lesson_date: date,
    start_time: time,
    end_time: time,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _ensure_lessons_access(current_user)
    review = db.query(TrainerLessonReview).filter(
        TrainerLessonReview.group_id == group_id,
        TrainerLessonReview.student_id == student_id,
        TrainerLessonReview.lesson_date == lesson_date,
        TrainerLessonReview.start_time == start_time,
        TrainerLessonReview.end_time == end_time,
    ).first()
    if not review:
        raise HTTPException(status_code=404, detail="Lesson review not found")
    return review


@router.post("/reviews", response_model=TrainerLessonReviewResponse)
async def save_lesson_review(
    payload: TrainerLessonReviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    _ensure_lessons_access(current_user)
    _ensure_review_access(db, payload, current_user)
    review = db.query(TrainerLessonReview).filter(
        TrainerLessonReview.group_id == payload.group_id,
        TrainerLessonReview.student_id == payload.student_id,
        TrainerLessonReview.lesson_date == payload.lesson_date,
        TrainerLessonReview.start_time == payload.start_time,
        TrainerLessonReview.end_time == payload.end_time,
    ).first()
    if review:
        review.topic = payload.topic.strip()
        review.summary = payload.summary.strip() if payload.summary else None
        review.grade = payload.grade
        review.trainer_id = current_user.id
    else:
        review = TrainerLessonReview(
            **payload.model_dump(),
            trainer_id=current_user.id,
        )
        db.add(review)
    db.commit()
    db.refresh(review)
    return review


def _lessons_effective_role(current_user: User) -> UserRole:
    return auth.resolve_effective_role(current_user)


def _ensure_lessons_access(current_user: User) -> UserRole:
    auth.ensure_permission(current_user, "lessons.access")
    return _lessons_effective_role(current_user)


def _ensure_lessons_mark_attendance(current_user: User) -> UserRole:
    # Создатель ручного урока должен иметь возможность закрыть его посещаемость.
    # Это также поддерживает пользователей с персональным набором прав, в котором
    # старое отдельное право lessons.mark_attendance ещё не было добавлено.
    if not auth.has_permission(current_user, "lessons.mark_attendance"):
        auth.ensure_permission(current_user, "lessons.manual_create")
    return _lessons_effective_role(current_user)


def _ensure_lessons_manage_roster(current_user: User) -> UserRole:
    auth.ensure_permission(current_user, "lessons.manage_roster")
    return _lessons_effective_role(current_user)


def _ensure_lessons_reassign_trainer(current_user: User) -> UserRole:
    auth.ensure_permission(current_user, "lessons.reassign_trainer")
    return _lessons_effective_role(current_user)


def _ensure_lessons_schedule_manage(current_user: User) -> None:
    auth.ensure_permission(current_user, "lessons.schedule_manage")


def _ensure_lessons_override(current_user: User) -> None:
    auth.ensure_permission(current_user, "lessons.override")


def _ensure_trainer_owns_group(current_user: User, group: Group) -> None:
    if _lessons_effective_role(current_user) == UserRole.TRAINER and group.trainer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your group")


def _enqueue_lesson_change_notifications(
    db: Session,
    *,
    student_ids: List[int],
    group: Group,
    event_key: str,
    lesson_date: date,
    lesson_time_value: Optional[time],
    current_user: User,
) -> None:
    trainer = db.query(User).filter(User.id == group.trainer_id).first() if group.trainer_id else None
    for student_id in sorted(set(student_ids)):
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            continue
        # Уведомление не должно откатывать отмену/перенос: сбой (например, нет шаблона) только логируем.
        try:
            with db.begin_nested():
                CommunicationService.send(
                    db,
                    channel="email",
                    recipient_type="student",
                    recipient_id=student.id,
                    event_key=event_key,
                    created_by=current_user.id,
                    context={
                        "student_name": get_student_display_name(db, student),
                        "group_name": group.name,
                        "lesson_date": lesson_date.isoformat(),
                        "lesson_time": lesson_time_value.strftime("%H:%M") if lesson_time_value else "",
                        "trainer_name": trainer.full_name if trainer else "",
                    },
                    dedupe_key=f"{event_key}:{student.id}:{group.id}:{lesson_date.isoformat()}:{lesson_time_value.isoformat() if lesson_time_value else ''}",
                )
        except Exception:
            logger.exception(
                "Failed to enqueue lesson change notification event=%s student_id=%s group_id=%s",
                event_key, student.id, group.id,
            )

LESSONS_PER_MONTH = 8
LESSONS_PER_MONTH_WARNING = LESSONS_PER_MONTH + 1


def _first_n_slots_per_group_in_month(
    db: Session,
    group_ids: List[int],
    year: int,
    month: int,
    cancellations: List,
    individual_group_ids: Optional[Set[int]] = None,
    group_start_dates: Optional[dict[int, date]] = None,
) -> Tuple[Set[Tuple[int, date, time, time]], dict]:
    """Возвращает первые 9 слотов месяца и их порядковые номера.

    Девятый слот нужен, чтобы показать предупреждение и дать пользователю
    возможность вручную решить, оставлять ли сверхлимитное занятие.
    """
    individual_group_ids = individual_group_ids or set()
    group_start_dates = group_start_dates or {}
    cancelled_set = {(c.group_id, c.lesson_date, c.start_time, c.end_time) for c in cancellations}
    allowed: Set[Tuple[int, date, time, time]] = set()
    index_map: dict = {}
    date(year, month, 1)
    if month == 12:
        date(year, 12, 31)
    else:
        date(year, month + 1, 1) - timedelta(days=1)
    for gid in group_ids:
        schedules = db.query(GroupSchedule).filter(GroupSchedule.group_id == gid).order_by(GroupSchedule.day_of_week, GroupSchedule.start_time).all()
        slots_in_month: List[Tuple[date, time, time]] = []
        for sched in schedules:
            for d in calendar.Calendar().itermonthdates(year, month):
                if d.month != month:
                    continue
                group_start_date = group_start_dates.get(gid)
                if group_start_date is not None and d < group_start_date:
                    continue
                if d.weekday() == sched.day_of_week:
                    if (gid, d, sched.start_time, sched.end_time) not in cancelled_set:
                        slots_in_month.append((d, sched.start_time, sched.end_time))
        slots_in_month.sort(key=lambda x: (x[0], x[1]))
        # Октябрь 2026: показываем все занятия расписания, без лимита 8 в месяц.
        unlimited_month = (year, month) == (2026, 10)
        n = len(slots_in_month) if gid in individual_group_ids or unlimited_month else min(LESSONS_PER_MONTH_WARNING, len(slots_in_month))
        for i, (d, st, et) in enumerate(slots_in_month[:n]):
            allowed.add((gid, d, st, et))
            index_map[(gid, d, st, et)] = i + 1
    return allowed, index_map


def _serialize_time(t: time) -> str:
    return t.strftime("%H:%M") if t else ""


def _slot_key(att: LessonAttendance) -> Tuple[date, time, time]:
    """Ключ для упорядочивания посещаемости по слотам (дата, начало, конец)."""
    st = getattr(att, "lesson_start_time", None) or time(0, 0)
    et = getattr(att, "lesson_end_time", None) or time(0, 0)
    return (att.lesson_date, st, et)


def _find_slot_attendance(
    db: Session,
    group_id: int,
    lesson_date: date,
    student_id: int,
    start_t: Optional[time],
    end_t: Optional[time],
) -> Optional[LessonAttendance]:
    """Посещаемость ученика в конкретном слоте дня. Legacy-строка без времени берётся только
    если точной записи нет (старые данные до появления времени слота)."""
    base = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == group_id,
        LessonAttendance.lesson_date == lesson_date,
        LessonAttendance.student_id == student_id,
    )
    att = base.filter(
        LessonAttendance.lesson_start_time == start_t,
        LessonAttendance.lesson_end_time == end_t,
    ).first()
    if att is None:
        att = base.filter(
            LessonAttendance.lesson_start_time.is_(None),
            LessonAttendance.lesson_end_time.is_(None),
        ).first()
    return att


def _restricted_schedule_ids_map(db: Session, group_student_ids: List[int]) -> dict:
    """group_student_id -> set(group_schedule_id), на которые ограничен ученик.
    Отсутствие ключа = ученик ходит на все слоты группы (без ограничений)."""
    if not group_student_ids:
        return {}
    rows = db.query(GroupStudentSchedule).filter(
        GroupStudentSchedule.group_student_id.in_(group_student_ids),
    ).all()
    result: dict = {}
    for r in rows:
        result.setdefault(r.group_student_id, set()).add(r.group_schedule_id)
    return result


def _is_student_excluded_from_slot(gs: GroupStudent, schedule_id: Optional[int], restricted_map: dict) -> bool:
    """True, если ученик ограничен конкретными слотами расписания и этот слот в них не входит."""
    if schedule_id is None:
        return False
    restricted = restricted_map.get(gs.id)
    return bool(restricted) and schedule_id not in restricted


@router.get("/", response_model=List[TrainerLessonSlotResponse])
async def get_lessons_for_date(
    lesson_date: date = Query(..., description="Дата в формате YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Занятия тренера на указанную дату (по расписанию групп). Только для тренера."""
    weekday = lesson_date.weekday()  # 0=Monday, 6=Sunday
    effective_role = _ensure_lessons_access(current_user)
    if effective_role == UserRole.TRAINER:
        groups = db.query(Group).options(selectinload(Group.trainer)).filter(
            Group.trainer_id == current_user.id,
            Group.status == GroupStatus.ACTIVE,
        ).all()
        cancellation_group_ids: Optional[List[int]] = [g.id for g in groups]
    else:
        groups = (
            db.query(Group)
            .options(selectinload(Group.trainer))
            .filter(Group.status == GroupStatus.ACTIVE)
            .all()
        )
        cancellation_group_ids = None
    # Не показывать слоты раньше начала группы
    groups_for_day = [
        g for g in groups
        if getattr(g, "start_date", None) is None or lesson_date >= g.start_date
    ]
    group_ids = [g.id for g in groups_for_day]
    individual_group_ids = {
        g.id for g in groups_for_day
        if (getattr(g, "lesson_format", None) or "group").strip().lower() == "individual"
    }
    group_start_dates = {
        g.id: g.start_date
        for g in groups_for_day
        if getattr(g, "start_date", None) is not None
    }
    def _time_eq(a: Optional[time], b: Optional[time]) -> bool:
        if a is None and b is None:
            return True
        if a is None or b is None:
            return False
        return a == b

    # Отмены/переносы на эту дату.
    # Для тренеров ограничиваемся их группами; для owner/admin/sales — берём все группы (включая архивные).
    if cancellation_group_ids:
        cancellations_for_day = db.query(LessonCancellation).filter(
            LessonCancellation.group_id.in_(cancellation_group_ids),
            LessonCancellation.lesson_date == lesson_date,
        ).all()
    else:
        cancellations_for_day = db.query(LessonCancellation).filter(
            LessonCancellation.lesson_date == lesson_date,
        ).all()
    cancelled_set = {(c.group_id, c.lesson_date, c.start_time, c.end_time) for c in cancellations_for_day}

    year, month = lesson_date.year, lesson_date.month
    month_start = date(year, month, 1)
    month_end = month_start.replace(day=28) + timedelta(days=4)
    month_end = month_end.replace(day=1) - timedelta(days=1)
    cancellations_month = db.query(LessonCancellation).filter(
        LessonCancellation.group_id.in_(group_ids),
        LessonCancellation.lesson_date >= month_start,
        LessonCancellation.lesson_date <= month_end,
    ).all()
    visible_slots, lesson_index_in_month_map = _first_n_slots_per_group_in_month(
        db,
        group_ids,
        year,
        month,
        cancellations_month,
        individual_group_ids=individual_group_ids,
        group_start_dates=group_start_dates,
    )

    overrides = db.query(LessonTrainerOverride).filter(
        LessonTrainerOverride.group_id.in_(group_ids),
        LessonTrainerOverride.lesson_date == lesson_date,
    ).all()
    override_map = {(o.group_id, o.start_time, o.end_time): o for o in overrides}
    override_trainer_ids = [o.trainer_id for o in overrides]
    override_trainers = {u.id: u for u in db.query(User).filter(User.id.in_(override_trainer_ids)).all()} if override_trainer_ids else {}
    # Кэш тренеров, взятых из LessonAttendance.trainer_id, чтобы не делать лишние запросы.
    attendance_trainers: dict[int, User] = {}
    # Разовые слоты (создание вручную) — самостоятельные уроки, не зависят от посещаемости и лимита 8.
    roster_exclusions: dict[tuple, set] = {}
    for rx in db.query(LessonRosterExclusion).filter(
        LessonRosterExclusion.group_id.in_(group_ids),
        LessonRosterExclusion.lesson_date == lesson_date,
    ).all():
        roster_exclusions.setdefault((rx.group_id, rx.start_time, rx.end_time), set()).add(rx.student_id)
    manual_slots_by_group: dict[int, list] = {}
    for ms in db.query(GroupLessonSlot).filter(
        GroupLessonSlot.group_id.in_(group_ids),
        GroupLessonSlot.lesson_date == lesson_date,
    ).all():
        manual_slots_by_group.setdefault(ms.group_id, []).append(ms)

    result: List[TrainerLessonSlotResponse] = []
    group_by_id = {g.id: g for g in groups_for_day}
    for group in groups_for_day:
        schedules = db.query(GroupSchedule).filter(
            GroupSchedule.group_id == group.id,
            GroupSchedule.day_of_week == weekday,
        ).order_by(GroupSchedule.start_time).all()
        sched_times = {(s.start_time, s.end_time) for s in schedules}
        attendances = db.query(LessonAttendance).filter(
            LessonAttendance.group_id == group.id,
            LessonAttendance.lesson_date == lesson_date,
        ).all()
        students_in_group = db.query(GroupStudent).filter(
            GroupStudent.group_id == group.id,
            GroupStudent.left_at.is_(None),
        ).all()
        # Архивные ученики не должны попадать в текущий ростер даже если
        # членство было создано до автоматического закрытия при архивации.
        students_in_group = [
            gs for gs in students_in_group
            if gs.student is not None and getattr(gs.student, "status", None) == StudentStatus.ACTIVE
        ]
        restricted_map = _restricted_schedule_ids_map(db, [gs.id for gs in students_in_group])
        group_student_ids = {gs.student_id for gs in students_in_group if gs.student_id}
        attendance_student_ids = {att.student_id for att in attendances}
        all_student_ids = list(group_student_ids | attendance_student_ids)
        display_names = get_students_display_names(db, all_student_ids)
        freezes = db.query(StudentFreeze).filter(
            StudentFreeze.student_id.in_(all_student_ids),
            StudentFreeze.freeze_start <= lesson_date,
            StudentFreeze.freeze_end >= lesson_date,
        ).all()
        freeze_badges = {f.student_id: f"Заморожен с {f.freeze_start.strftime('%d.%m')} по {f.freeze_end.strftime('%d.%m')}" for f in freezes}
        program_name = group.programs[0].name if group.programs else None

        def build_slot(slot_start: time, slot_end: time, atts: list, schedule_id: Optional[int] = None, is_manual: bool = False) -> None:
            # Slots with existing attendance records (moved lessons) and manual one-off slots always show,
            # even if the date is outside the regular schedule. Quota filter only applies
            # to schedule-generated future slots with no attendance yet.
            if not atts and not is_manual and (group.id, lesson_date, slot_start, slot_end) not in visible_slots:
                return
            # 1) Если в LessonAttendance уже зафиксирован тренер — используем его (исторические данные).
            att_trainer_ids = {
                getattr(att, "trainer_id", None)
                for att in atts
                if getattr(att, "trainer_id", None)
            }
            slot_trainer_id: Optional[int]
            slot_trainer_name: str
            trainer_user: Optional[User] = None
            if att_trainer_ids:
                # На случай, если вдруг разные тренеры — берём детерминированно минимальный id.
                tid = sorted(att_trainer_ids)[0]
                slot_trainer_id = tid
                trainer_user = attendance_trainers.get(tid)
                if not trainer_user:
                    trainer_user = db.query(User).filter(User.id == tid).first()
                    if trainer_user:
                        attendance_trainers[tid] = trainer_user
                slot_trainer_name = (trainer_user.full_name if trainer_user and trainer_user.full_name else "") or ""
            else:
                # 2) Иначе смотрим подмену тренера на слот (LessonTrainerOverride).
                override = override_map.get((group.id, slot_start, slot_end))
                if override and override.trainer_id in override_trainers:
                    trainer_user = override_trainers[override.trainer_id]
                    slot_trainer_id = trainer_user.id
                    slot_trainer_name = trainer_user.full_name or ""
                else:
                    # 3) Фолбэк — текущий тренер группы (для будущих уроков без посещаемости).
                    slot_trainer_id = group.trainer_id
                    slot_trainer_name = (group.trainer.full_name if group.trainer else "") or ""
            lesson_index = lesson_index_in_month_map.get((group.id, lesson_date, slot_start, slot_end))

            attendance_map = {
                att.student_id: {
                    "attended": att.attended,
                    "late": getattr(att, "late", False),
                    "absence_reason": getattr(att, "absence_reason", None),
                    "absence_comment": getattr(att, "absence_comment", None),
                }
                for att in atts
            }
            slot_student_ids = {att.student_id for att in atts}
            students_data = []
            # Состав = активные ученики группы минус удалённые из этого урока (LessonRosterExclusion).
            # Посещаемость задаёт только отметки, а не состав: иначе один добавленный ученик скрывал бы остальных.
            excluded_ids = roster_exclusions.get((group.id, slot_start, slot_end), set())
            for gs in students_in_group:
                student = gs.student
                if not student:
                    continue
                if student.id in excluded_ids:
                    continue
                if student.id not in slot_student_ids and _is_student_excluded_from_slot(gs, schedule_id, restricted_map):
                    continue
                training_start = getattr(student, "training_start_date", None)
                if training_start is not None and lesson_date < training_start:
                    continue
                info = attendance_map.get(student.id)
                attended = info["attended"] if isinstance(info, dict) else info
                late = info.get("late", False) if isinstance(info, dict) else False
                students_data.append({
                    "id": student.id,
                    "full_name": display_names.get(student.id, student.full_name),
                    "attended": attended,
                    "late": late,
                    "absence_reason": info.get("absence_reason") if isinstance(info, dict) else None,
                    "absence_comment": info.get("absence_comment") if isinstance(info, dict) else None,
                    "freeze_badge": freeze_badges.get(student.id),
                })
            extra_ids = slot_student_ids - group_student_ids
            if extra_ids:
                extra_students = db.query(Student).filter(Student.id.in_(extra_ids)).all()
                for student in extra_students:
                    training_start = getattr(student, "training_start_date", None)
                    if training_start is not None and lesson_date < training_start:
                        continue
                    info = attendance_map.get(student.id)
                    attended = info["attended"] if isinstance(info, dict) else info
                    late = info.get("late", False) if isinstance(info, dict) else False
                    students_data.append({
                        "id": student.id,
                        "full_name": display_names.get(student.id, student.full_name),
                        "attended": attended,
                        "late": late,
                        "absence_reason": info.get("absence_reason") if isinstance(info, dict) else None,
                        "absence_comment": info.get("absence_comment") if isinstance(info, dict) else None,
                        "freeze_badge": freeze_badges.get(student.id),
                    })
            result.append(TrainerLessonSlotResponse(
                group_id=group.id,
                group_name=group.name,
                program_name=program_name,
                day_of_week=weekday,
                start_time=slot_start,
                end_time=slot_end,
                lesson_date=lesson_date,
                students=students_data,
                trainer_id=slot_trainer_id,
                trainer_name=slot_trainer_name or None,
                lesson_index_in_month=lesson_index,
            ))

        for sched in schedules:
            if (group.id, lesson_date, sched.start_time, sched.end_time) in cancelled_set:
                continue
            matching = [
                att for att in attendances
                if (getattr(att, "lesson_start_time", None) is None and getattr(att, "lesson_end_time", None) is None)
                or (_time_eq(getattr(att, "lesson_start_time", None), sched.start_time) and _time_eq(getattr(att, "lesson_end_time", None), sched.end_time))
            ]
            build_slot(sched.start_time, sched.end_time, matching, schedule_id=sched.id)

        manual_slots = manual_slots_by_group.get(group.id, [])
        manual_times = {(ms.start_time, ms.end_time) for ms in manual_slots}
        for ms in manual_slots:
            st, et = ms.start_time, ms.end_time
            # Точный дубль регулярного слота не показываем второй карточкой (создание его уже запрещает).
            if (st, et) in sched_times or (group.id, lesson_date, st, et) in cancelled_set:
                continue
            matching = [
                att for att in attendances
                if att.lesson_start_time == st and att.lesson_end_time == et
            ]
            build_slot(st, et, matching, is_manual=True)

        custom_times = set()
        for att in attendances:
            st, et = getattr(att, "lesson_start_time", None), getattr(att, "lesson_end_time", None)
            if st is not None and et is not None and (st, et) not in sched_times and (st, et) not in manual_times:
                custom_times.add((st, et))
        for (st, et) in sorted(custom_times):
            if (group.id, lesson_date, st, et) in cancelled_set:
                continue
            matching = [att for att in attendances if getattr(att, "lesson_start_time", None) == st and getattr(att, "lesson_end_time", None) == et]
            build_slot(st, et, matching)

    # Добавляем stub-слоты для отменённых/перенесённых занятий (LessonCancellation),
    # чтобы в истории было видно, что занятие на эту дату отменено/перенесено.
    existing_keys = {
        (slot.group_id, slot.lesson_date, slot.start_time, slot.end_time)
        for slot in result
    }
    for c in cancellations_for_day:
        key = (c.group_id, c.lesson_date, c.start_time, c.end_time)
        if key in existing_keys:
            continue
        # Для активных групп возьмём уже загруженный объект, для остальных (архивные) — дотянем из БД.
        group = group_by_id.get(c.group_id)
        if not group:
            group = db.query(Group).filter(Group.id == c.group_id).first()
            if not group:
                continue
        program_name = group.programs[0].name if group.programs else None
        trainer_user = group.trainer
        trainer_id = getattr(trainer_user, "id", None) or group.trainer_id
        trainer_name = getattr(trainer_user, "full_name", None) if trainer_user else None
        lesson_index = lesson_index_in_month_map.get(key)
        result.append(
            TrainerLessonSlotResponse(
                group_id=c.group_id,
                group_name=group.name,
                program_name=program_name,
                day_of_week=weekday,
                start_time=c.start_time,
                end_time=c.end_time,
                lesson_date=c.lesson_date,
                students=[],
                trainer_id=trainer_id,
                trainer_name=trainer_name or None,
                lesson_index_in_month=lesson_index,
                is_cancelled=True,
                moved_to_date=getattr(c, "moved_to_date", None),
                moved_to_start_time=getattr(c, "moved_to_start_time", None),
                moved_to_end_time=getattr(c, "moved_to_end_time", None),
            )
        )

    # Показываем слоты, на которые был перенесён урок, даже если группа пуста
    # и attendance-записей ещё нет (move_lesson не создаёт их при 0 студентах).
    incoming_moves = db.query(LessonCancellation).filter(
        LessonCancellation.group_id.in_(group_ids),
        LessonCancellation.moved_to_date == lesson_date,
    ).all()
    for mv in incoming_moves:
        slot_start = getattr(mv, "moved_to_start_time", None)
        slot_end = getattr(mv, "moved_to_end_time", None)
        if slot_start is None or slot_end is None:
            continue
        key = (mv.group_id, lesson_date, slot_start, slot_end)
        if key in existing_keys:
            continue
        group = group_by_id.get(mv.group_id)
        if not group:
            group = db.query(Group).filter(Group.id == mv.group_id).first()
            if not group:
                continue
        program_name = group.programs[0].name if group.programs else None
        trainer_user = group.trainer
        trainer_id = getattr(trainer_user, "id", None) or group.trainer_id
        trainer_name = getattr(trainer_user, "full_name", None) if trainer_user else None
        result.append(
            TrainerLessonSlotResponse(
                group_id=mv.group_id,
                group_name=group.name,
                program_name=program_name,
                day_of_week=weekday,
                start_time=slot_start,
                end_time=slot_end,
                lesson_date=lesson_date,
                students=[],
                trainer_id=trainer_id,
                trainer_name=trainer_name or None,
                lesson_index_in_month=None,
            )
        )
        existing_keys.add(key)

    result.sort(key=lambda x: (x.start_time, x.group_name))
    return result


def _close_absence_for_custom_lesson(
    db: Session,
    *,
    lesson: CustomLesson,
    lesson_student: CustomLessonStudent,
) -> None:
    """Закрыть один пропуск для ученика по ручному уроку (FIFO или заданный явно)."""
    # Если у урока тип не "отработка" — пропуски не трогаем.
    if getattr(lesson, "lesson_type", None) and str(lesson.lesson_type) not in ("makeup", "CustomLessonType.MAKEUP"):
        return

    student_id = lesson_student.student_id

    # Сначала пробуем явно привязанный пропуск
    absence = None
    if lesson_student.planned_absence_id:
        absence = (
            db.query(AbsenceFollowUp)
            .filter(
                AbsenceFollowUp.id == lesson_student.planned_absence_id,
                AbsenceFollowUp.student_id == student_id,
                AbsenceFollowUp.stage.in_(("missed", "assigned")),
            )
            .first()
        )

    # Если не нашли или не задан — берём самый ранний открытый пропуск (FIFO)
    if not absence:
        absence = (
            db.query(AbsenceFollowUp)
            .filter(
                AbsenceFollowUp.student_id == student_id,
                AbsenceFollowUp.stage.in_(("missed", "assigned")),
            )
            .order_by(AbsenceFollowUp.lesson_date.asc(), AbsenceFollowUp.id.asc())
            .first()
        )

    if not absence:
        return

    absence.stage = "made_up"
    absence.makeup_custom_lesson_id = lesson.id
    credit_makeup_for_absence(db, absence)
    log_student_activity(
        db,
        student_id=student_id,
        activity_type="makeup_done",
        title="Отработка проведена",
        description=f"Ручной урок: {lesson.title}",
        created_by=None,
        payload_json={"absence_id": absence.id, "lesson_id": lesson.id},
    )


def _close_absence_for_group_makeup(
    db: Session,
    *,
    attendance: LessonAttendance,
    group: Group,
) -> None:
    absence = (
        db.query(AbsenceFollowUp)
        .filter(
            AbsenceFollowUp.student_id == attendance.student_id,
            AbsenceFollowUp.makeup_group_id == attendance.group_id,
            AbsenceFollowUp.makeup_lesson_date == attendance.lesson_date,
            AbsenceFollowUp.stage.in_(("assigned", "link_sent")),
        )
        .order_by(AbsenceFollowUp.lesson_date.asc(), AbsenceFollowUp.id.asc())
        .first()
    )
    if not absence:
        return
    absence.stage = "made_up"
    # Реальный урок отработки (attendance) остаётся источником правды и
    # продолжает считаться в «Количество посещений» как посещённое занятие;
    # исходный пропущенный урок при этом исключается из подсчёта, но не
    # переписывается — см. credit_makeup_for_absence.
    credit_makeup_for_absence(db, absence)
    log_student_activity(
        db,
        student_id=attendance.student_id,
        activity_type="makeup_done",
        title="Отработка проведена",
        description=f"Группа: {group.name}. Дата: {attendance.lesson_date}",
        created_by=None,
        payload_json={"absence_id": absence.id, "group_id": attendance.group_id, "lesson_date": attendance.lesson_date.isoformat()},
    )


def _process_attendance_deduction(
    db: Session,
    att: LessonAttendance,
    group: Group,
    is_individual: bool,
    default_hours: float,
    group_students_by_student_id: dict,
    window_start: date,
    window_end: date,
    start_t: time,
    end_t: time,
    effective_trainer: Optional[User],
    current_user: User,
    new_absence_notifications: List[AbsenceFollowUp],
) -> None:
    """Списание за один урок + учёт пропуска. Вызывается изолированно (SAVEPOINT)
    на каждое посещение отдельно, чтобы сбой на одном уроке/ученике (например,
    при отправке уведомления) не терял списание остальных за ту же дату."""
    from app.services.pricing import student_abonement_price, lesson_duration_hours

    DEFAULT_BASE_HOURS = 8.0  # фолбэк для абонементов без явно заданного base_hours

    # Отработка закрывает ранее оплаченный пропуск и не должна расходовать
    # текущий/будущий абонемент повторным списанием. Для групповой отработки
    # связь хранится на AbsenceFollowUp до и после перевода в stage=made_up.
    makeup_follow_up = db.query(AbsenceFollowUp).filter(
        AbsenceFollowUp.student_id == att.student_id,
        AbsenceFollowUp.makeup_group_id == att.group_id,
        AbsenceFollowUp.makeup_lesson_date == att.lesson_date,
        AbsenceFollowUp.stage.in_(("assigned", "link_sent", "made_up")),
    ).first()
    is_makeup_attendance = makeup_follow_up is not None

    removed_from_slot = db.query(LessonRosterExclusion).filter(
        LessonRosterExclusion.group_id == att.group_id,
        LessonRosterExclusion.lesson_date == att.lesson_date,
        LessonRosterExclusion.start_time == start_t,
        LessonRosterExclusion.end_time == end_t,
        LessonRosterExclusion.student_id == att.student_id,
    ).first() is not None
    is_present = (not removed_from_slot) and att.attended and (not att.absence_reason or att.absence_reason == "was")
    is_absence = (not removed_from_slot) and (not att.attended or (att.absence_reason and att.absence_reason != "was"))

    if is_present:
        _close_absence_for_group_makeup(db, attendance=att, group=group)
        # Если студент исправлен на "присутствовал" — убираем ошибочную запись пропуска
        stale_absence = db.query(AbsenceFollowUp).filter(
            AbsenceFollowUp.lesson_attendance_id == att.id,
        ).first()
        if stale_absence:
            db.delete(stale_absence)

    student = db.query(Student).filter(Student.id == att.student_id).first()
    if not student:
        return

    # Списание начисляется за сам факт проведённого по расписанию занятия
    # (присутствие, болезнь, прогул и т.п. — кроме периода заморозки).
    # Грантовики не платят: суммы остаются 0, прежние списания за урок сторнируются ниже.
    on_grant = is_student_on_grant(db, att.student_id)
    in_freeze = db.query(StudentFreeze).filter(
        StudentFreeze.student_id == att.student_id,
        StudentFreeze.freeze_start <= att.lesson_date,
        StudentFreeze.freeze_end >= att.lesson_date,
    ).first()

    target_base = 0.0
    target_extra = 0.0
    base_units_to_apply = 0.0
    extra_units_to_apply = 0.0
    price_per_unit = 0.0

    if not in_freeze and not on_grant and not is_makeup_attendance and not removed_from_slot:
        abonement = getattr(student, "abonement", None)
        if not abonement and student.abonement_id:
            abonement = db.query(Abonement).filter(Abonement.id == student.abonement_id).first()

        if is_individual:
            # Индивидуальный абонемент тарифицируется почасово: цена абонемента — ставка за час.
            duration_hours = lesson_duration_hours(att.lesson_start_time, att.lesson_end_time)
            hourly_rate = student_abonement_price(student, abonement) if abonement else 0.0
            target_base = round(hourly_rate * duration_hours, 2)
            base_units_to_apply = 1 if target_base > 0 else 0
        else:
            group_student = group_students_by_student_id.get(att.student_id)
            if group_student and group_student.custom_duration_minutes:
                U = group_student.custom_duration_minutes / 60.0
            else:
                U = default_hours
            base_hours = (abonement.base_hours if abonement and abonement.base_hours else None) or DEFAULT_BASE_HOURS

            all_in_window = (
                db.query(LessonAttendance)
                .filter(
                    LessonAttendance.group_id == att.group_id,
                    LessonAttendance.student_id == att.student_id,
                    LessonAttendance.lesson_date >= window_start,
                    LessonAttendance.lesson_date <= window_end,
                )
                .all()
            )
            current_key = _slot_key(att)
            base_used = sum(
                (att2.base_units_applied or 0)
                for att2 in all_in_window
                if _slot_key(att2) < current_key
            )
            base_left = max(0.0, base_hours - base_used)
            base_units_to_apply = min(base_left, U)
            extra_units_to_apply = U - base_units_to_apply

            if abonement and abonement.price is not None and base_hours > 0:
                price_per_unit = student_abonement_price(student, abonement) / base_hours
            if base_units_to_apply > 0 and price_per_unit > 0:
                target_base = round(price_per_unit * base_units_to_apply, 2)

            if extra_units_to_apply > 0:
                try:
                    policy = (
                        db.query(LessonSlotExtraPolicy)
                        .filter(
                            LessonSlotExtraPolicy.group_id == att.group_id,
                            LessonSlotExtraPolicy.lesson_date == att.lesson_date,
                            LessonSlotExtraPolicy.start_time == start_t,
                            LessonSlotExtraPolicy.end_time == end_t,
                        )
                        .first()
                    )
                except Exception:
                    policy = None
                extra_policy = (policy.extra_policy if policy else None) or "free"
                if extra_policy == "paid":
                    extra_rate = None
                    if policy and getattr(policy, "extra_rate_per_unit", None) is not None:
                        extra_rate = float(policy.extra_rate_per_unit)
                    if extra_rate is None and getattr(group, "extra_rate_per_unit", None) is not None:
                        extra_rate = float(group.extra_rate_per_unit)
                    if extra_rate is None:
                        extra_rate = price_per_unit
                    deduct_extra = extra_rate * extra_units_to_apply
                    if deduct_extra > 0:
                        target_extra = round(deduct_extra, 2)

    att.base_units_applied = base_units_to_apply
    att.extra_units_applied = extra_units_to_apply

    account = None
    accounts = db.query(StudentAccount).filter(
        StudentAccount.student_id == att.student_id
    ).order_by(StudentAccount.id).all()
    if accounts:
        direction_hint = None
        gr = att.group
        if gr:
            try:
                programs = list(getattr(gr, "programs", []) or [])
            except Exception:
                programs = []
            if programs:
                prog_name = (programs[0].name or "").strip()
                if prog_name:
                    direction_hint = prog_name.lower()
            if not direction_hint and getattr(gr, "direction", None):
                direction_hint = str(gr.direction).strip().lower()
        for acc in accounts:
            acc_name = (acc.name or "").strip().lower()
            if acc_name and direction_hint and direction_hint in acc_name:
                account = acc
                break
        if account is None:
            account = accounts[0]

    # Существующие проводки за это же занятие — обновляем (сторно), а не дублируем,
    # если сумма к списанию изменилась (правка времени, скидки, заморозки и т.п.).
    existing_txs = list(
        db.query(StudentAccountTransaction).filter(
            StudentAccountTransaction.lesson_attendance_id == att.id,
        )
    )
    base_tx = next((t for t in existing_txs if t.kind == StudentAccountTransactionKind.LESSON_DEDUCTION), None)
    extra_tx = next((t for t in existing_txs if t.kind == StudentAccountTransactionKind.EXTRA_LESSON_DEDUCTION), None)

    new_base_amount = -target_base if target_base > 0 else 0.0
    new_extra_amount = -target_extra if target_extra > 0 else 0.0

    if account:
        lesson_label = "Индивидуальное занятие" if is_individual else "Занятие"
        if base_tx:
            diff = round(new_base_amount - float(base_tx.amount or 0.0), 2)
            if abs(diff) >= 0.01:
                base_tx.amount = new_base_amount
                base_tx.note = f"{lesson_label} {att.lesson_date} (корректировка)"
                account.balance += diff
        elif new_base_amount < 0:
            account.balance += new_base_amount
            db.add(
                StudentAccountTransaction(
                    account_id=account.id,
                    amount=new_base_amount,
                    kind=StudentAccountTransactionKind.LESSON_DEDUCTION,
                    note=f"{lesson_label} {att.lesson_date}",
                    lesson_attendance_id=att.id,
                )
            )

        if extra_tx:
            diff = round(new_extra_amount - float(extra_tx.amount or 0.0), 2)
            if abs(diff) >= 0.01:
                extra_tx.amount = new_extra_amount
                account.balance += diff
        elif new_extra_amount < 0:
            account.balance += new_extra_amount
            db.add(
                StudentAccountTransaction(
                    account_id=account.id,
                    amount=new_extra_amount,
                    kind=StudentAccountTransactionKind.EXTRA_LESSON_DEDUCTION,
                    note=f"Доп. занятие (сверх 8) {att.lesson_date}",
                    lesson_attendance_id=att.id,
                )
            )

    # Грантовикам отработки не заводим — в «Пропуски» они не попадают.
    if is_absence and not in_freeze and not on_grant:
        absence = db.query(AbsenceFollowUp).filter(
            AbsenceFollowUp.lesson_attendance_id == att.id,
        ).first()
        if not absence:
            absence = AbsenceFollowUp(
                lesson_attendance_id=att.id,
                student_id=att.student_id,
                group_id=att.group_id,
                lesson_date=att.lesson_date,
                stage="missed",
                absence_reason=att.absence_reason,
                absence_comment=att.absence_comment,
            )
            db.add(absence)
            new_absence_notifications.append(absence)
            CommunicationService.send(
                db,
                channel="email",
                recipient_type="student",
                recipient_id=student.id,
                event_key="student_absent",
                created_by=current_user.id,
                context={
                    "student_name": student.full_name,
                    "group_name": group.name,
                    "lesson_date": att.lesson_date.isoformat(),
                    "lesson_time": start_t.strftime("%H:%M") if start_t else "",
                    "trainer_name": effective_trainer.full_name if effective_trainer else "",
                },
            )


@router.post("/attendance")
async def save_attendance(
    payload: LessonAttendanceSave,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Сохранить посещаемость по занятию. Тренер — только своей группы; admin/owner/sales — любой группы."""
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    _ensure_lessons_mark_attendance(current_user)
    _ensure_trainer_owns_group(current_user, group)

    if getattr(group, "start_date", None) and payload.lesson_date < group.start_date:
        raise HTTPException(
            status_code=400,
            detail="Дата урока не может быть раньше начала группы",
        )

    start_t: Optional[time] = None
    end_t: Optional[time] = None
    if getattr(payload, "start_time", None) and str(payload.start_time).strip():
        try:
            start_t = datetime.strptime(str(payload.start_time).strip(), "%H:%M").time()
        except ValueError:
            pass
    if getattr(payload, "end_time", None) and str(payload.end_time).strip():
        try:
            end_t = datetime.strptime(str(payload.end_time).strip(), "%H:%M").time()
        except ValueError:
            pass
    if start_t is None or end_t is None:
        weekday = payload.lesson_date.weekday()
        sched = (
            db.query(GroupSchedule)
            .filter(
                GroupSchedule.group_id == payload.group_id,
                GroupSchedule.day_of_week == weekday,
            )
            .order_by(GroupSchedule.start_time)
            .first()
        )
        if sched:
            start_t = start_t or sched.start_time
            end_t = end_t or sched.end_time
    if start_t is None:
        start_t = time(0, 0)
    if end_t is None:
        end_t = time(0, 0)
    new_absence_notifications: List[AbsenceFollowUp] = []

    # Фактический тренер для этого слота на момент сохранения посещаемости.
    slot_trainer_override = (
        db.query(LessonTrainerOverride)
        .filter(
            LessonTrainerOverride.group_id == payload.group_id,
            LessonTrainerOverride.lesson_date == payload.lesson_date,
            LessonTrainerOverride.start_time == start_t,
            LessonTrainerOverride.end_time == end_t,
        )
        .first()
    )
    effective_trainer_id = slot_trainer_override.trainer_id if slot_trainer_override else group.trainer_id

    for item in payload.attendances:
        att = _find_slot_attendance(db, payload.group_id, payload.lesson_date, item.student_id, start_t, end_t)
        previous_attended = att.attended if att else None
        late = getattr(item, "late", False) or False
        reason = getattr(item, "absence_reason", None) or None
        comment = getattr(item, "absence_comment", None) or None
        if att:
            att.attended = item.attended
            att.late = late
            att.absence_reason = reason
            att.absence_comment = comment
            att.lesson_start_time = start_t
            att.lesson_end_time = end_t
            # Не переписываем тренера, если он уже зафиксирован (история),
            # но заполняем, если поле ещё пустое.
            if getattr(att, "trainer_id", None) is None:
                att.trainer_id = effective_trainer_id
        else:
            att = LessonAttendance(
                group_id=payload.group_id,
                lesson_date=payload.lesson_date,
                student_id=item.student_id,
                attended=item.attended,
                late=late,
                absence_reason=reason,
                absence_comment=comment,
                lesson_start_time=start_t,
                lesson_end_time=end_t,
                trainer_id=effective_trainer_id,
            )
            db.add(att)
        if previous_attended is None or previous_attended != item.attended:
            log_student_activity(
                db,
                student_id=item.student_id,
                activity_type="lesson_attended" if item.attended else "lesson_missed",
                title="Посетил занятие" if item.attended else "Пропустил занятие",
                description=f"Группа: {group.name}. Дата: {payload.lesson_date}",
                created_by=current_user.id,
                payload_json={"group_id": group.id, "group_name": group.name, "lesson_date": payload.lesson_date.isoformat()},
            )
    db.commit()

    # Только записи этого слота: во второй урок того же дня списание первого не должно попадать.
    attendances_saved = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.lesson_date,
        LessonAttendance.lesson_start_time == start_t,
        LessonAttendance.lesson_end_time == end_t,
    ).all()
    is_individual = (getattr(group, "lesson_format", None) or "group").strip().lower() == "individual"
    default_hours = (getattr(group, "duration_minutes", None) or 60) / 60.0
    group_students_by_student_id = {
        gs.student_id: gs
        for gs in db.query(GroupStudent).filter(
            GroupStudent.group_id == group.id,
            GroupStudent.left_at.is_(None),
        ).all()
    }
    window_start, window_end = get_academic_window(payload.lesson_date)
    effective_trainer = db.query(User).filter(User.id == effective_trainer_id).first() if effective_trainer_id else None

    deduction_failures = []
    for att in attendances_saved:
        try:
            with db.begin_nested():
                _process_attendance_deduction(
                    db=db,
                    att=att,
                    group=group,
                    is_individual=is_individual,
                    default_hours=default_hours,
                    group_students_by_student_id=group_students_by_student_id,
                    window_start=window_start,
                    window_end=window_end,
                    start_t=start_t,
                    end_t=end_t,
                    effective_trainer=effective_trainer,
                    current_user=current_user,
                    new_absence_notifications=new_absence_notifications,
                )
        except Exception as e:
            # Изолируем сбой одного урока/ученика через SAVEPOINT: раньше исключение здесь
            # (например, при отправке уведомления) откатывало db.commit() ниже целиком —
            # посещаемость уже была сохранена отдельным commit'ом выше, а списание за урок
            # молча терялось для ВСЕХ учеников этой даты, не только для того, кто вызвал сбой.
            logger.exception(
                "Failed to process lesson deduction for lesson_attendance id=%s (student_id=%s, lesson_date=%s)",
                att.id, att.student_id, att.lesson_date,
            )
            deduction_failures.append({
                "student_id": att.student_id,
                "lesson_attendance_id": att.id,
                "error": str(e),
            })
    db.commit()
    log_action(
        db, current_user.id, "save_attendance", "lesson_attendance", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "count": len(payload.attendances)},
    )

    attended_student_ids = {
        att.student_id for att in attendances_saved
        if att.attended and (not att.absence_reason or att.absence_reason == "was")
    }
    for sid in attended_student_ids:
        try:
            with db.begin_nested():
                set_card_payment_dates_from_training_start(db, sid, payload.lesson_date)
                check_lesson_payment_threshold(db, sid)
        except Exception:
            logger.exception(
                "Failed to update student card period/payment dates for student_id=%s (lesson_date=%s)",
                sid, payload.lesson_date,
            )
    if attended_student_ids:
        db.commit()

    if deduction_failures:
        return {"ok": True, "deduction_failures": deduction_failures}
    return {"ok": True}


def _custom_lesson_to_response(db: Session, lesson: CustomLesson) -> CustomLessonResponse:
    trainer = db.query(User).filter(User.id == lesson.trainer_id).first()
    students_rows = (
        db.query(CustomLessonStudent, Student)
        .join(Student, Student.id == CustomLessonStudent.student_id)
        .filter(CustomLessonStudent.lesson_id == lesson.id)
        .all()
    )
    students = [
        {
            "id": cls.id,
            "student_id": cls.student_id,
            "student_name": get_student_display_name(db, s) if s else None,
            "planned_absence_id": cls.planned_absence_id,
            "attended": bool(getattr(cls, "attended", False)),
            "absence_reason": getattr(cls, "absence_reason", None),
            "absence_comment": getattr(cls, "absence_comment", None),
        }
        for cls, s in students_rows
    ]
    start_str = lesson.start_time.strftime("%H:%M") if lesson.start_time else ""
    end_str = lesson.end_time.strftime("%H:%M") if lesson.end_time else None
    return CustomLessonResponse(
        id=lesson.id,
        title=lesson.title,
        lesson_date=lesson.lesson_date,
        start_time=start_str,
        end_time=end_str,
        trainer_id=lesson.trainer_id,
        trainer_name=trainer.full_name if trainer else None,
        lesson_type=lesson.lesson_type.value if hasattr(lesson.lesson_type, "value") else str(lesson.lesson_type),
        comment=lesson.comment,
        students=students,
    )


@router.get("/custom-lessons", response_model=List[CustomLessonResponse])
async def list_trainer_custom_lessons(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    trainer_id: Optional[int] = Query(
        None,
        description="ID тренера. Для admin/owner/sales: можно ограничить выборку уроками конкретного тренера.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Список ручных уроков.

    - Для тренера: только его уроки.
    - Для admin/owner/sales: все уроки или по указанному trainer_id.
    """
    query = db.query(CustomLesson)
    effective_role = _ensure_lessons_access(current_user)
    if effective_role == UserRole.TRAINER:
        query = query.filter(CustomLesson.trainer_id == current_user.id)
    else:
        if trainer_id is not None:
            query = query.filter(CustomLesson.trainer_id == trainer_id)
    if date_from:
        query = query.filter(CustomLesson.lesson_date >= date_from)
    if date_to:
        query = query.filter(CustomLesson.lesson_date <= date_to)
    lessons = query.order_by(CustomLesson.lesson_date.desc(), CustomLesson.start_time.asc()).all()
    return [_custom_lesson_to_response(db, lesson) for lesson in lessons]


@router.post("/custom-lessons/attendance")
async def save_custom_lesson_attendance(
    payload: CustomLessonAttendancePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Посещаемость по ручному уроку (без группы). Тренер — только для своих уроков; методист/owner — для всех."""
    effective_role = _ensure_lessons_mark_attendance(current_user)

    lesson = db.query(CustomLesson).filter(CustomLesson.id == payload.lesson_id).first()
    if not lesson:
        raise HTTPException(status_code=404, detail="Урок не найден")
    if effective_role == UserRole.TRAINER and lesson.trainer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Не ваш урок")

    # Обновляем посещаемость по ученикам
    for item in payload.items:
        row = db.query(CustomLessonStudent).filter(
            CustomLessonStudent.id == item.lesson_student_id,
            CustomLessonStudent.lesson_id == payload.lesson_id,
        ).first()
        if not row:
            continue
        row.attended = item.attended
        row.absence_reason = (item.absence_reason or "").strip() or None
        row.absence_comment = (item.absence_comment or "").strip() or None

    # После обновления — закрываем пропуски для тех, кто был
    db.flush()
    rows = db.query(CustomLessonStudent).filter(
        CustomLessonStudent.lesson_id == payload.lesson_id,
        CustomLessonStudent.attended.is_(True),
    ).all()
    for row in rows:
        _close_absence_for_custom_lesson(db, lesson=lesson, lesson_student=row)

    db.commit()
    log_action(db, current_user.id, "save_attendance", "custom_lesson", payload.lesson_id, {"items": len(payload.items)})
    return {"ok": True}


@router.post("/add-student-to-lesson")
async def add_student_to_lesson(
    payload: AddStudentToLessonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Добавить ученика на урок вручную (создать запись посещаемости). Тренер — своя группа; admin/owner/sales — любая."""
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    _ensure_lessons_manage_roster(current_user)
    _ensure_trainer_owns_group(current_user, group)

    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    lesson_start_time = None
    lesson_end_time = None
    if payload.start_time or payload.end_time:
        try:
            if payload.start_time:
                lesson_start_time = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
            if payload.end_time:
                lesson_end_time = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")

    # Фактический тренер для этого слота (учитываем подмены).
    # Проверка «уже на уроке» — по этому слоту: во второй урок того же дня ученика можно добавить.
    if _find_slot_attendance(db, payload.group_id, payload.lesson_date, payload.student_id, lesson_start_time, lesson_end_time):
        raise HTTPException(status_code=400, detail="Student already on this lesson")

    slot_trainer_override = None
    if lesson_start_time is not None and lesson_end_time is not None:
        slot_trainer_override = (
            db.query(LessonTrainerOverride)
            .filter(
                LessonTrainerOverride.group_id == payload.group_id,
                LessonTrainerOverride.lesson_date == payload.lesson_date,
                LessonTrainerOverride.start_time == lesson_start_time,
                LessonTrainerOverride.end_time == lesson_end_time,
            )
            .first()
        )
    effective_trainer_id = slot_trainer_override.trainer_id if slot_trainer_override else group.trainer_id

    if lesson_start_time is not None and lesson_end_time is not None:
        # Явное добавление возвращает ученика в состав этого урока.
        db.query(LessonRosterExclusion).filter(
            LessonRosterExclusion.group_id == payload.group_id,
            LessonRosterExclusion.lesson_date == payload.lesson_date,
            LessonRosterExclusion.start_time == lesson_start_time,
            LessonRosterExclusion.end_time == lesson_end_time,
            LessonRosterExclusion.student_id == payload.student_id,
        ).delete(synchronize_session=False)
    db.add(LessonAttendance(
        group_id=payload.group_id,
        lesson_date=payload.lesson_date,
        student_id=payload.student_id,
        attended=True,
        late=False,
        lesson_start_time=lesson_start_time,
        lesson_end_time=lesson_end_time,
        trainer_id=effective_trainer_id,
    ))
    db.commit()
    log_action(
        db, current_user.id, "add_student", "lesson_attendance", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "student_id": payload.student_id},
    )
    return {"ok": True}


@router.post("/remove-student-from-lesson")
async def remove_student_from_lesson(
    payload: RemoveStudentFromLessonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Удалить ученика из урока. Только owner и admin."""
    _ensure_lessons_override(current_user)
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if not (payload.start_time and payload.end_time):
        raise HTTPException(status_code=400, detail="Укажите время урока")
    try:
        start_t = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
        end_t = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")
    attendances = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.lesson_date,
        LessonAttendance.student_id == payload.student_id,
        LessonAttendance.lesson_start_time == start_t,
        LessonAttendance.lesson_end_time == end_t,
    ).all()
    # Ученик без записи посещаемости всё равно может быть в составе группы: удаляем его через исключение.
    is_group_member = db.query(GroupStudent).filter(
        GroupStudent.group_id == payload.group_id,
        GroupStudent.student_id == payload.student_id,
        GroupStudent.left_at.is_(None),
    ).first() is not None
    if not attendances and not is_group_member:
        raise HTTPException(status_code=404, detail="Student not found on this lesson")
    for att in attendances:
        txs = db.query(StudentAccountTransaction).filter(
            StudentAccountTransaction.lesson_attendance_id == att.id,
        ).all()
        for tx in txs:
            amount = float(tx.amount or 0.0)
            if amount < 0:
                account = db.query(StudentAccount).filter(StudentAccount.id == tx.account_id).first()
                if account:
                    account.balance -= amount  # amount отрицательный — возвращаем на баланс
            tx.lesson_attendance_id = None
        db.query(AbsenceFollowUp).filter(AbsenceFollowUp.lesson_attendance_id == att.id).delete(
            synchronize_session=False
        )
        db.delete(att)
    already_excluded = db.query(LessonRosterExclusion).filter(
        LessonRosterExclusion.group_id == payload.group_id,
        LessonRosterExclusion.lesson_date == payload.lesson_date,
        LessonRosterExclusion.start_time == start_t,
        LessonRosterExclusion.end_time == end_t,
        LessonRosterExclusion.student_id == payload.student_id,
    ).first()
    if not already_excluded:
        db.add(LessonRosterExclusion(
            group_id=payload.group_id,
            lesson_date=payload.lesson_date,
            start_time=start_t,
            end_time=end_t,
            student_id=payload.student_id,
        ))
    db.commit()
    log_action(
        db, current_user.id, "remove_student", "lesson_attendance", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "student_id": payload.student_id},
    )
    return {"ok": True}


@router.post("/create-slot")
async def create_lesson_slot(
    payload: CreateLessonSlotPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Создать дополнительный слот урока для группы на указанную дату и время.

    Для тренера — только свои группы; для admin/owner/sales — любая активная группа.
    """
    group = db.query(Group).filter(Group.id == payload.group_id, Group.status == GroupStatus.ACTIVE).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if getattr(group, "start_date", None) and payload.lesson_date < group.start_date:
        raise HTTPException(
            status_code=400,
            detail="Дата урока не может быть раньше начала группы",
        )
    _ensure_lessons_schedule_manage(current_user)
    _ensure_trainer_owns_group(current_user, group)

    try:
        start_t = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
        end_t = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")

    if start_t >= end_t:
        raise HTTPException(status_code=400, detail="start_time must be before end_time")

    # Разовый слот — самостоятельная запись расписания. Посещаемость не создаём:
    # она появляется при сохранении отметок, а состав берётся из активных учеников группы.
    # Точный дубль (группа, дата, время) запрещаем; другое время в тот же день допустимо.
    if db.query(GroupLessonSlot).filter(
        GroupLessonSlot.group_id == payload.group_id,
        GroupLessonSlot.lesson_date == payload.lesson_date,
        GroupLessonSlot.start_time == start_t,
        GroupLessonSlot.end_time == end_t,
    ).first():
        raise HTTPException(status_code=400, detail="Урок с таким временем на эту дату уже есть")
    if db.query(GroupSchedule).filter(
        GroupSchedule.group_id == payload.group_id,
        GroupSchedule.day_of_week == payload.lesson_date.weekday(),
        GroupSchedule.start_time == start_t,
        GroupSchedule.end_time == end_t,
    ).first():
        raise HTTPException(status_code=400, detail="Такой урок уже есть в расписании группы на эту дату")

    db.add(GroupLessonSlot(
        group_id=payload.group_id,
        lesson_date=payload.lesson_date,
        start_time=start_t,
        end_time=end_t,
        created_by_id=current_user.id,
    ))
    db.commit()
    log_action(
        db, current_user.id, "create_slot", "group_lesson_slot", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "start_time": payload.start_time, "end_time": payload.end_time},
    )
    return {"ok": True}


@router.post("/move")
async def move_lesson(
    payload: MoveLessonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Перенос занятия группы с from_date на to_date. Только admin/owner/sales."""
    _ensure_lessons_schedule_manage(current_user)
    if payload.from_date == payload.to_date:
        raise HTTPException(status_code=400, detail="from_date and to_date must differ")
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    day_attendances = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.from_date,
    ).all()
    to_start: Optional[time] = None
    to_end: Optional[time] = None
    if payload.to_start_time or payload.to_end_time:
        try:
            if payload.to_start_time:
                to_start = datetime.strptime(payload.to_start_time.strip(), "%H:%M").time()
            if payload.to_end_time:
                to_end = datetime.strptime(payload.to_end_time.strip(), "%H:%M").time()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")

    from_weekday = payload.from_date.weekday()
    from_scheds = db.query(GroupSchedule).filter(
        GroupSchedule.group_id == payload.group_id,
        GroupSchedule.day_of_week == from_weekday,
    ).order_by(GroupSchedule.start_time).all()
    # Все слоты группы на дату переноса (регулярные, с посещаемостью и разовые).
    from_slot_keys = (
        {(a.lesson_start_time, a.lesson_end_time) for a in day_attendances
         if a.lesson_start_time is not None and a.lesson_end_time is not None}
        | {(s.start_time, s.end_time) for s in from_scheds}
        | {(ms.start_time, ms.end_time) for ms in db.query(GroupLessonSlot).filter(
            GroupLessonSlot.group_id == payload.group_id,
            GroupLessonSlot.lesson_date == payload.from_date,
        ).all()}
    )
    if payload.from_start_time and payload.from_end_time:
        try:
            from_start = datetime.strptime(payload.from_start_time.strip(), "%H:%M").time()
            from_end = datetime.strptime(payload.from_end_time.strip(), "%H:%M").time()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from_start_time/from_end_time; use HH:MM")
    elif len(from_slot_keys) == 1:
        from_start, from_end = next(iter(from_slot_keys))
    elif not from_slot_keys:
        raise HTTPException(status_code=400, detail="Provide from_start_time and from_end_time")
    else:
        raise HTTPException(
            status_code=400,
            detail="В этот день несколько уроков; укажите время переносимого занятия (from_start_time / from_end_time)",
        )

    # Если время на новую дату не задано — переносим в то же время.
    if to_start is None:
        to_start = from_start
    if to_end is None:
        to_end = from_end

    # Переносим только выбранный слот. Legacy-строки без времени учитываем, только если урок в этот день один.
    single_slot_day = len(from_slot_keys) <= 1
    attendances = [
        a for a in day_attendances
        if (a.lesson_start_time == from_start and a.lesson_end_time == from_end)
        or (single_slot_day and a.lesson_start_time is None and a.lesson_end_time is None)
    ]

    # Конфликт только с тем же временем на дату переноса: другой урок того же дня не мешает.
    target_taken = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.to_date,
        LessonAttendance.lesson_start_time == to_start,
        LessonAttendance.lesson_end_time == to_end,
    ).first() or db.query(GroupLessonSlot).filter(
        GroupLessonSlot.group_id == payload.group_id,
        GroupLessonSlot.lesson_date == payload.to_date,
        GroupLessonSlot.start_time == to_start,
        GroupLessonSlot.end_time == to_end,
    ).first()
    if target_taken:
        raise HTTPException(
            status_code=400,
            detail="У группы уже есть урок на эту дату и время; перенос невозможен",
        )

    # Перенос на время, которого нет в расписании, оформляем как разовый слот: он должен жить и после переноса.
    target_is_regular = db.query(GroupSchedule).filter(
        GroupSchedule.group_id == payload.group_id,
        GroupSchedule.day_of_week == payload.to_date.weekday(),
        GroupSchedule.start_time == to_start,
        GroupSchedule.end_time == to_end,
    ).first() is not None
    if not target_is_regular:
        db.add(GroupLessonSlot(
            group_id=payload.group_id,
            lesson_date=payload.to_date,
            start_time=to_start,
            end_time=to_end,
            created_by_id=current_user.id,
        ))

    existing_cancel = db.query(LessonCancellation).filter(
        LessonCancellation.group_id == payload.group_id,
        LessonCancellation.lesson_date == payload.from_date,
        LessonCancellation.start_time == from_start,
        LessonCancellation.end_time == from_end,
    ).first()
    if not existing_cancel:
        existing_cancel = LessonCancellation(
            group_id=payload.group_id,
            lesson_date=payload.from_date,
            start_time=from_start,
            end_time=from_end,
        )
        db.add(existing_cancel)
    # Сохраняем целевую дату/время, чтобы на старой дате понимать, куда перенесли урок.
    existing_cancel.moved_to_date = payload.to_date
    existing_cancel.moved_to_start_time = to_start
    existing_cancel.moved_to_end_time = to_end
    moved_student_ids = [a.student_id for a in attendances if getattr(a, "student_id", None)]

    if attendances:
        att_ids = [a.id for a in attendances]
        for att in attendances:
            att.lesson_date = payload.to_date
            if to_start is not None:
                att.lesson_start_time = to_start
            if to_end is not None:
                att.lesson_end_time = to_end
        for abs_follow in db.query(AbsenceFollowUp).filter(
            AbsenceFollowUp.lesson_attendance_id.in_(att_ids),
        ).all():
            abs_follow.lesson_date = payload.to_date
    else:
        students_in_group = db.query(GroupStudent).filter(
            GroupStudent.group_id == payload.group_id,
            GroupStudent.left_at.is_(None),
        ).all()
        restricted_map = _restricted_schedule_ids_map(db, [gs.id for gs in students_in_group])
        target_sched = None
        if to_start is not None and to_end is not None:
            target_sched = db.query(GroupSchedule).filter(
                GroupSchedule.group_id == payload.group_id,
                GroupSchedule.day_of_week == payload.to_date.weekday(),
                GroupSchedule.start_time == to_start,
                GroupSchedule.end_time == to_end,
            ).first()
        target_schedule_id = target_sched.id if target_sched else None
        students_in_group = [
            gs for gs in students_in_group
            if not _is_student_excluded_from_slot(gs, target_schedule_id, restricted_map)
        ]
        moved_student_ids = [gs.student_id for gs in students_in_group if getattr(gs, "student_id", None)]
        created = 0
        # Фактический тренер для нового слота (учитываем подмены на дату переноса, если они уже заданы).
        slot_trainer_override = None
        if to_start is not None and to_end is not None:
            slot_trainer_override = (
                db.query(LessonTrainerOverride)
                .filter(
                    LessonTrainerOverride.group_id == payload.group_id,
                    LessonTrainerOverride.lesson_date == payload.to_date,
                    LessonTrainerOverride.start_time == to_start,
                    LessonTrainerOverride.end_time == to_end,
                )
                .first()
            )
        effective_trainer_id = slot_trainer_override.trainer_id if slot_trainer_override else group.trainer_id
        for gs in students_in_group:
            if not gs.student_id:
                continue
            db.add(LessonAttendance(
                group_id=payload.group_id,
                lesson_date=payload.to_date,
                student_id=gs.student_id,
                attended=True,
                late=False,
                lesson_start_time=to_start,
                lesson_end_time=to_end,
                trainer_id=effective_trainer_id,
            ))
            created += 1
        _enqueue_lesson_change_notifications(
            db,
            student_ids=moved_student_ids,
            group=group,
            event_key="lesson_cancelled",
            lesson_date=payload.to_date,
            lesson_time_value=to_start,
            current_user=current_user,
        )
        db.commit()
        log_action(
            db, current_user.id, "move", "lesson", None,
            {"group_id": payload.group_id, "from_date": payload.from_date, "to_date": payload.to_date, "moved_count": created},
        )
        return {"ok": True, "moved_count": created}
    _enqueue_lesson_change_notifications(
        db,
        student_ids=moved_student_ids,
        group=group,
        event_key="lesson_cancelled",
        lesson_date=payload.to_date,
        lesson_time_value=to_start,
        current_user=current_user,
    )
    db.commit()
    log_action(
        db, current_user.id, "move", "lesson", None,
        {"group_id": payload.group_id, "from_date": payload.from_date, "to_date": payload.to_date, "moved_count": len(attendances)},
    )
    return {"ok": True, "moved_count": len(attendances)}


@router.post("/cancel")
async def cancel_lesson(
    payload: CancelLessonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Отменить занятие: слот не показывается на странице Уроки. Только admin/owner/sales."""
    _ensure_lessons_schedule_manage(current_user)
    try:
        start_t = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
        end_t = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    existing = db.query(LessonCancellation).filter(
        LessonCancellation.group_id == payload.group_id,
        LessonCancellation.lesson_date == payload.lesson_date,
        LessonCancellation.start_time == start_t,
        LessonCancellation.end_time == end_t,
    ).first()
    if not existing:
        db.add(LessonCancellation(
            group_id=payload.group_id,
            lesson_date=payload.lesson_date,
            start_time=start_t,
            end_time=end_t,
        ))
    attendances_to_delete = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.lesson_date,
        LessonAttendance.lesson_start_time == start_t,
        LessonAttendance.lesson_end_time == end_t,
    ).all()
    cancelled_student_ids = [a.student_id for a in attendances_to_delete if getattr(a, "student_id", None)]
    if not cancelled_student_ids:
        cancel_students_in_group = db.query(GroupStudent).filter(
            GroupStudent.group_id == payload.group_id,
            GroupStudent.left_at.is_(None),
        ).all()
        cancel_restricted_map = _restricted_schedule_ids_map(db, [gs.id for gs in cancel_students_in_group])
        cancel_sched = db.query(GroupSchedule).filter(
            GroupSchedule.group_id == payload.group_id,
            GroupSchedule.day_of_week == payload.lesson_date.weekday(),
            GroupSchedule.start_time == start_t,
            GroupSchedule.end_time == end_t,
        ).first()
        cancel_schedule_id = cancel_sched.id if cancel_sched else None
        cancelled_student_ids = [
            gs.student_id
            for gs in cancel_students_in_group
            if getattr(gs, "student_id", None)
            and not _is_student_excluded_from_slot(gs, cancel_schedule_id, cancel_restricted_map)
        ]
    att_ids = [a.id for a in attendances_to_delete]
    db.query(AbsenceFollowUp).filter(AbsenceFollowUp.lesson_attendance_id.in_(att_ids)).delete(synchronize_session=False)
    for a in attendances_to_delete:
        db.delete(a)
    _enqueue_lesson_change_notifications(
        db,
        student_ids=cancelled_student_ids,
        group=group,
        event_key="lesson_cancelled",
        lesson_date=payload.lesson_date,
        lesson_time_value=start_t,
        current_user=current_user,
    )
    db.commit()
    log_action(
        db, current_user.id, "cancel", "lesson", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date},
    )
    return {"ok": True}


def _ensure_restored_slot_fits_monthly_limit(
    db: Session,
    group: Group,
    cancellation: LessonCancellation,
    lesson_date: date,
    start_t: time,
    end_t: time,
) -> None:
    """Проверка перед восстановлением регулярного слота: после снятия отмены слот должен
    попасть в первые LESSONS_PER_MONTH занятий месяца, и ни одно уже проведённое занятие
    не должно выпасть за лимит (иначе в месяце окажется больше 8 видимых/засчитанных занятий)."""
    year, month = lesson_date.year, lesson_date.month
    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    month_cancellations = db.query(LessonCancellation).filter(
        LessonCancellation.group_id == group.id,
        LessonCancellation.lesson_date >= month_start,
        LessonCancellation.lesson_date <= month_end,
    ).all()
    remaining_cancellations = [c for c in month_cancellations if c.id != cancellation.id]
    is_individual = (getattr(group, "lesson_format", None) or "group").strip().lower() == "individual"
    allowed, _ = _first_n_slots_per_group_in_month(
        db,
        [group.id],
        year,
        month,
        remaining_cancellations,
        individual_group_ids={group.id} if is_individual else set(),
        group_start_dates={group.id: group.start_date} if group.start_date else {},
    )
    if (group.id, lesson_date, start_t, end_t) not in allowed:
        raise HTTPException(
            status_code=409,
            detail=f"Лимит {LESSONS_PER_MONTH} занятий в месяце уже занят: после восстановления это занятие не попадёт в расписание",
        )
    month_attendances = db.query(LessonAttendance).filter(
        LessonAttendance.group_id == group.id,
        LessonAttendance.lesson_date >= month_start,
        LessonAttendance.lesson_date <= month_end,
        LessonAttendance.lesson_start_time.isnot(None),
        LessonAttendance.lesson_end_time.isnot(None),
    ).all()
    displaced_dates = set()
    for att in month_attendances:
        key = (group.id, att.lesson_date, att.lesson_start_time, att.lesson_end_time)
        if key in allowed:
            continue
        is_scheduled = db.query(GroupSchedule).filter(
            GroupSchedule.group_id == group.id,
            GroupSchedule.day_of_week == att.lesson_date.weekday(),
            GroupSchedule.start_time == att.lesson_start_time,
            GroupSchedule.end_time == att.lesson_end_time,
        ).first() is not None
        if is_scheduled:
            displaced_dates.add(att.lesson_date)
    if displaced_dates:
        dates_label = ", ".join(sorted(d.strftime("%d.%m") for d in displaced_dates))
        raise HTTPException(
            status_code=409,
            detail=(
                f"Восстановление вытеснит уже проведённое занятие за лимит {LESSONS_PER_MONTH} в месяце "
                f"({dates_label}). Восстанавливать нельзя, пока лимит не освободится"
            ),
        )


@router.post("/restore")
async def restore_lesson(
    payload: RestoreLessonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Восстановить занятие, отменённое через /cancel. Перенесённое занятие (moved_to_date) так не восстанавливается.

    Регулярный слот: удаляется только LessonCancellation — генератор расписания (get_lessons_for_date)
    сам вернёт слот с учётом GroupStudentSchedule, training_start_date, членства и LessonTrainerOverride.
    Посещаемость и списания не создаются: списание происходит только при сохранении посещаемости.
    """
    _ensure_lessons_schedule_manage(current_user)
    try:
        start_t = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
        end_t = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    cancellation = db.query(LessonCancellation).filter(
        LessonCancellation.group_id == payload.group_id,
        LessonCancellation.lesson_date == payload.lesson_date,
        LessonCancellation.start_time == start_t,
        LessonCancellation.end_time == end_t,
    ).first()
    if not cancellation:
        raise HTTPException(status_code=404, detail="Отмена этого занятия не найдена (возможно, оно уже восстановлено)")
    if cancellation.moved_to_date is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Занятие перенесено на {cancellation.moved_to_date.strftime('%d.%m.%Y')}: "
                "восстановление обычной отмены для перенесённого занятия недоступно"
            ),
        )
    schedule = db.query(GroupSchedule).filter(
        GroupSchedule.group_id == payload.group_id,
        GroupSchedule.day_of_week == payload.lesson_date.weekday(),
        GroupSchedule.start_time == start_t,
        GroupSchedule.end_time == end_t,
    ).first()
    if schedule is None:
        # Разовый слот хранится в group_lesson_slots и при отмене не удаляется: восстановление = снятие отмены.
        # Посещаемость не создаём — она появится при сохранении отметок.
        if not db.query(GroupLessonSlot).filter(
            GroupLessonSlot.group_id == group.id,
            GroupLessonSlot.lesson_date == payload.lesson_date,
            GroupLessonSlot.start_time == start_t,
            GroupLessonSlot.end_time == end_t,
        ).first():
            raise HTTPException(status_code=404, detail="Разовый урок не найден; восстанавливать нечего")
    else:
        _ensure_restored_slot_fits_monthly_limit(db, group, cancellation, payload.lesson_date, start_t, end_t)
    db.delete(cancellation)
    db.commit()
    log_action(
        db, current_user.id, "restore", "lesson", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "custom_slot": schedule is None},
    )
    return {"ok": True}


@router.post("/set-trainer")
async def set_lesson_trainer(
    payload: SetLessonTrainerPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(auth.get_current_active_user),
):
    """Подменить преподавателя на конкретный урок. Тренер — своя группа; admin/owner/sales — любая."""
    _ensure_lessons_reassign_trainer(current_user)
    try:
        start_t = datetime.strptime(payload.start_time.strip(), "%H:%M").time()
        end_t = datetime.strptime(payload.end_time.strip(), "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid time format; use HH:MM")
    group = db.query(Group).filter(Group.id == payload.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    _ensure_trainer_owns_group(current_user, group)
    trainer = db.query(User).filter(User.id == payload.trainer_id, User.role == UserRole.TRAINER).first()
    if not trainer:
        raise HTTPException(status_code=404, detail="Trainer not found")
    existing = db.query(LessonTrainerOverride).filter(
        LessonTrainerOverride.group_id == payload.group_id,
        LessonTrainerOverride.lesson_date == payload.lesson_date,
        LessonTrainerOverride.start_time == start_t,
        LessonTrainerOverride.end_time == end_t,
    ).first()
    if existing:
        existing.trainer_id = payload.trainer_id
    else:
        db.add(LessonTrainerOverride(
            group_id=payload.group_id,
            lesson_date=payload.lesson_date,
            start_time=start_t,
            end_time=end_t,
            trainer_id=payload.trainer_id,
        ))
    # Обновляем trainer_id у уже созданных записей посещаемости для этого слота,
    # чтобы расчёты и история использовали нового тренера.
    db.query(LessonAttendance).filter(
        LessonAttendance.group_id == payload.group_id,
        LessonAttendance.lesson_date == payload.lesson_date,
        LessonAttendance.lesson_start_time == start_t,
        LessonAttendance.lesson_end_time == end_t,
    ).update({LessonAttendance.trainer_id: payload.trainer_id}, synchronize_session=False)
    db.commit()
    log_action(
        db, current_user.id, "set_trainer", "lesson", None,
        {"group_id": payload.group_id, "lesson_date": payload.lesson_date, "trainer_id": payload.trainer_id},
    )
    return {"ok": True}


