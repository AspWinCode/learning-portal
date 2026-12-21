from sqlalchemy import Column, Integer, BigInteger, String, Boolean, DateTime, Date, Time, ForeignKey, Text, Float, Numeric, Index, Enum as SQLEnum, JSON, UniqueConstraint, LargeBinary
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.types import TypeDecorator
import enum
import uuid
from typing import List, Optional
from app.database import Base

# При записи в PostgreSQL всегда отправляем lowercase (value), т.к. миграции создают enum с 'active', 'archived'.
# При чтении драйвер может вернуть 'ACTIVE' — нормализуем в TypeDecorator.


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OWNER = "owner"
    TRAINER = "trainer"
    PARENT = "parent"
    GUEST = "guest"
    SALES = "sales"
    SEO_MANAGER = "seo_manager"
    METHODIST = "methodist"
    DEVELOPER = "developer"
    MANAGER = "manager"


class SeoPageStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class StudentStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class GroupStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class ProgramStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class TopicStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class CharacteristicStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class AbonementStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class StudentProgramLinkStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class DiscountType(str, enum.Enum):
    NONE = "none"
    AMOUNT = "amount"
    PERCENT = "percent"

def _enum_values(enum_cls):
    """
    Persist Python Enum values (e.g. "admin") instead of names (e.g. "ADMIN").
    This must match Alembic migrations that created PostgreSQL enum types with lowercase values.
    """
    return [e.value for e in enum_cls]


def _lowercase_enum_type(enum_cls, size=20, use_uppercase_for_pg=False):
    """TypeDecorator: ╨┐╤А╨╕╨╖╨░╨┐╨╕╤Б╨╕╨▓╨╡╤Б╨╗╨╕╨╕╨╝╤П╨╕╨╜╨░╤З╨╡
    ╨┐╤А╨╕╤З╤В╨╡╨╜╨╕╨╕╨┐╤А╨╕╨╜╨╕╨╝╨░╨╡╤В╨╗╤О╨▒╨╛╨╣╤А╨╡╨│╨╕╤Б╤В╤А"""
    enum_map = {e.value.lower(): e for e in enum_cls}
    name_to_enum = {e.name.upper(): e for e in enum_cls}

    class _Type(TypeDecorator):
        impl = String(size)
        cache_ok = False

        def process_bind_param(self, value, dialect):
            if value is None:
                return None
            if isinstance(value, enum_cls):
                if use_uppercase_for_pg and dialect and dialect.name in ("postgresql", "postgres"):
                    return value.name  # ACTIVE
                return value.value  # active
            if isinstance(value, str):
                v = value.strip().lower() if value else None
                if v and v in enum_map:
                    e = enum_map[v]
                    if use_uppercase_for_pg and dialect and dialect.name in ("postgresql", "postgres"):
                        return e.name
                    return e.value
                return value
            return value

        def process_result_value(self, value, dialect):
            if value is None:
                return None
            if isinstance(value, str):
                v = value.strip()
                if v.lower() in enum_map:
                    return enum_map[v.lower()]
                if v.upper() in name_to_enum:
                    return name_to_enum[v.upper()]
            return value

    return _Type


_StudentStatusType = _lowercase_enum_type(StudentStatus, use_uppercase_for_pg=False)
_GroupStatusType = _lowercase_enum_type(GroupStatus, use_uppercase_for_pg=False)
_ProgramStatusType = _lowercase_enum_type(ProgramStatus, use_uppercase_for_pg=False)
_TopicStatusType = _lowercase_enum_type(TopicStatus, use_uppercase_for_pg=False)
_CharacteristicStatusType = _lowercase_enum_type(CharacteristicStatus, use_uppercase_for_pg=False)
_StudentProgramLinkStatusType = _lowercase_enum_type(StudentProgramLinkStatus, use_uppercase_for_pg=False)


class Person(Base):
    __tablename__ = "persons"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False, index=True)
    email = Column(String, nullable=True, index=True)
    phone_normalized = Column(String(32), nullable=True, index=True)
    role_hint = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    users = relationship("User", back_populates="person")
    leads = relationship("Lead", back_populates="person")
    student_cards = relationship("StudentCard", back_populates="person")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(SQLEnum(UserRole, name="userrole", values_callable=_enum_values), nullable=False)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True, index=True)
    custom_role_id = Column(Integer, ForeignKey("roles.id"), nullable=True, index=True)
    is_active = Column(Boolean, default=True)
    telegram_chat_id = Column(BigInteger, nullable=True, index=True)
    telegram_link_code = Column(String, nullable=True, index=True)
    telegram_link_code_expires_at = Column(DateTime(timezone=True), nullable=True)
    password_reset_code_hash = Column(String, nullable=True, index=True)
    password_reset_expires_at = Column(DateTime(timezone=True), nullable=True)
    invite_token_hash = Column(String, nullable=True, index=True)
    invite_token_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    trainer_rate = Column(Float, nullable=True)  # ставка за урок (групповой формат)
    trainer_rate_per_hour = Column(Float, nullable=True)  # ставка за час (индивидуальный формат)
    trainer_lessons = Column(Integer, nullable=True)
    # Профиль тренера (виден owner, admin, sales)
    phone = Column(String(32), nullable=True)
    phone_normalized = Column(String(32), nullable=True, index=True)
    phone_extra = Column(String(32), nullable=True)
    trainer_lesson_formats = Column(String(32), nullable=True)  # group | individual | both
    trainer_banks = Column(JSON, nullable=True)  # ["alfa","tinkoff","sberbank","vtb","ozon"]
    city = Column(String(64), nullable=True)
    trainer_telegram = Column(String(128), nullable=True)
    is_self_employed = Column(Boolean, default=False)
    is_ip = Column(Boolean, default=False)
    work_schedule = Column(Text, nullable=True)
    qualification = Column(Text, nullable=True)
    trainer_comment = Column(Text, nullable=True)
    extra_roles = Column(postgresql.ARRAY(String(32)), nullable=False, server_default='{}', default=list)
    # Дополнительные кастомные роли (помимо custom_role_id) — их права суммируются.
    extra_custom_role_ids = Column(postgresql.ARRAY(Integer), nullable=False, server_default='{}', default=list)

    # Relationships
    person = relationship("Person", back_populates="users", foreign_keys=[person_id])
    custom_role = relationship("Role", back_populates="users", foreign_keys=[custom_role_id])
    students = relationship("Student", back_populates="parent", foreign_keys="Student.parent_id")
    trainer_groups = relationship("Group", back_populates="trainer", foreign_keys="Group.trainer_id")
    program_trainers = relationship("ProgramTrainer", back_populates="trainer")
    grades = relationship("Grade", back_populates="trainer")
    characteristics = relationship("Characteristic", back_populates="trainer")

    @property
    def effective_role(self) -> UserRole:
        if self.custom_role and self.custom_role.is_active:
            return self.custom_role.base_role
        return self.role

    @property
    def custom_role_name(self) -> Optional[str]:
        if self.custom_role and self.custom_role.is_active:
            return self.custom_role.name
        return None

    @property
    def role_permissions(self) -> List[str]:
        if self.custom_role and self.custom_role.is_active and isinstance(self.custom_role.permissions, list):
            return [str(item) for item in self.custom_role.permissions]
        return []

    @property
    def extra_custom_roles(self) -> List["Role"]:
        """Загруженные объекты доп. кастомных ролей (заполняется в роутерах)."""
        return list(getattr(self, "_extra_custom_roles", None) or [])

    @property
    def extra_custom_role_names(self) -> List[str]:
        return [r.name for r in self.extra_custom_roles if getattr(r, "is_active", False)]

    @property
    def effective_permissions(self) -> List[str]:
        from app import auth

        return sorted(auth.get_user_permissions(self))


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    base_role = Column(SQLEnum(UserRole, name="userrole", values_callable=_enum_values), nullable=False)
    permissions = Column(JSON, nullable=False, default=list)
    is_system = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    users = relationship("User", back_populates="custom_role")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    parent_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    from_lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True, index=True)
    abonement_id = Column(Integer, ForeignKey("abonements.id"), nullable=True, index=True)
    discount_type = Column(
        SQLEnum(DiscountType, name="discounttype", values_callable=_enum_values),
        default=DiscountType.NONE,
        nullable=False,
    )
    discount_value = Column(Float, default=0.0, nullable=False)
    discount_valid_until = Column(Date, nullable=True)  # если задано — скидка разовая, действует только до этой даты
    status = Column(_StudentStatusType(), default=StudentStatus.ACTIVE)
    training_start_date = Column(Date, nullable=True)  # с этой даты ученик в уроках; от неё считаются оплата и напоминания
    # Профиль ученика (заполняется вручную или Excel-импортом)
    birth_date = Column(Date, nullable=True)
    phone = Column(String(32), nullable=True)
    email = Column(String, nullable=True)
    gender = Column(String(8), nullable=True)  # m / f
    on_grant = Column(Boolean, nullable=False, default=False, server_default="false")
    format_type = Column(String(16), nullable=True)  # group / individual
    city = Column(String(64), nullable=True)
    school = Column(String(255), nullable=True)
    grade = Column(String(16), nullable=True)
    parent_phone_2 = Column(String(32), nullable=True)
    has_max = Column(Boolean, nullable=False, default=False, server_default="false")  # есть ли MAX-мессенджер у родителя
    preferred_messenger = Column(String(16), nullable=True)  # max / sms
    comment = Column(Text, nullable=True)
    source = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # Момент последней архивации/реактивации (для исторической метрики "активные на месяц X");
    # NULL = статус не менялся с момента создания/до миграции (см. 0217_academy_monthly_metrics).
    archived_at = Column(DateTime(timezone=True), nullable=True)
    activated_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    parent = relationship("User", back_populates="students", foreign_keys=[parent_id])
    from_lead = relationship("Lead", foreign_keys=[from_lead_id])
    group_students = relationship("GroupStudent", back_populates="student")
    student_programs = relationship("StudentProgram", back_populates="student")
    lesson_attendances = relationship("LessonAttendance", back_populates="student", cascade="all, delete-orphan")
    # ╨Р╨║╤В╨╕╨▓╨╜╤Л╨╡╨╜╨░╨╖╨╜╨░╤З╨╡╨╜╨╕╤П╨┐╤А╨╛╨│╤А╨░╨╝╨╝╤Б╨╡╤А╨╕╨░╨╗╨╕╨╖╤Г╤О╤В╤Б╤П╨▓╤З╨╡╤А╨╡╨╖╨╜╨╕╨╢╨╡
    grades = relationship("Grade", back_populates="student")
    characteristics = relationship("Characteristic", back_populates="student")
    abonement = relationship("Abonement", back_populates="students")
    accounts = relationship("StudentAccount", back_populates="student", cascade="all, delete-orphan")

    @property
    def programs(self):
        """╨б╨┐╨╕╤Б╨╛╨║╨░╨║╤В╨╕╨▓╨╜╤Л╤Е╨┐╤А╨╛╨│╤А╨░╨╝╨╝╤Г╤З╨╡╨╜╨╕╨║╨░╨╜╨░╨╖╨╜╨░╤З╨╡╨╜╨╕╤П╤Б╨╛"""
        from app.models import StudentProgramLinkStatus
        direct_programs = [
            sp.program for sp in self.student_programs
            if getattr(sp, "status", StudentProgramLinkStatus.ACTIVE) == StudentProgramLinkStatus.ACTIVE
        ]
        # Открытые курсы Codelab являются источником программ для групповых
        # учеников. Индивидуальные ученики продолжают использовать ручные
        # назначения StudentProgram.
        is_group_student = self.format_type != "individual" and any(
            getattr(gs, "left_at", None) is None
            and getattr(getattr(gs, "group", None), "lesson_format", "group") != "individual"
            for gs in self.group_students
        )
        programs = [] if is_group_student else direct_programs
        if is_group_student:
            known_ids = {program.id for program in programs if program is not None}
            for access in self.course_access:
                item = getattr(access, "catalog_item", None)
                program = getattr(item, "program", None)
                if (
                    getattr(access, "status", None) == "active"
                    and getattr(item, "code", "").startswith("codelab-")
                    and getattr(item, "is_active", False)
                    and program is not None
                    and getattr(program, "status", ProgramStatus.ACTIVE) == ProgramStatus.ACTIVE
                    and program.id not in known_ids
                ):
                    programs.append(program)
                    known_ids.add(program.id)
        return programs

    credential = relationship("StudentCredential", back_populates="student", uselist=False, cascade="all, delete-orphan")
    course_access = relationship("StudentCourseAccess", back_populates="student", cascade="all, delete-orphan")
    course_progress = relationship("StudentCourseProgress", back_populates="student", cascade="all, delete-orphan")


class StudentCredential(Base):
    """Логин/пароль ученика для личного кабинета (независимо от аккаунта родителя)."""

    __tablename__ = "student_credentials"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    login = Column(String(64), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    student = relationship("Student", back_populates="credential")


class KodikStudentFeedback(Base):
    """Monthly answer to Kodik's student experience check-in."""

    __tablename__ = "kodik_student_feedback"
    __table_args__ = (UniqueConstraint("student_id", "period_label", name="uq_kodik_feedback_student_period"),)

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    period_label = Column(String(16), nullable=False, index=True)
    answer = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    student = relationship("Student")


class CourseCatalogItemKind(str, enum.Enum):
    INTERNAL = "internal"
    EXTERNAL = "external"


class CourseCatalogItem(Base):
    """Пункт витрины курсов в кабинете ученика (внутренний контент или внешний сервис вроде Кодэкс)."""

    __tablename__ = "course_catalog_items"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    cover_image_url = Column(String(512), nullable=True)
    kind = Column(SQLEnum(CourseCatalogItemKind, name="coursecatalogitemkind", values_callable=lambda e: [i.value for i in e]), nullable=False, default=CourseCatalogItemKind.EXTERNAL)
    external_url = Column(String(512), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    # Для Codelab курс автоматически связывается с программой LMS при публикации.
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="SET NULL"), nullable=True, index=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    access_grants = relationship("StudentCourseAccess", back_populates="catalog_item", cascade="all, delete-orphan")
    progress_records = relationship("StudentCourseProgress", back_populates="catalog_item", cascade="all, delete-orphan")
    program = relationship("Program", foreign_keys=[program_id])


class StudentCourseAccessStatus(str, enum.Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


class StudentCourseAccess(Base):
    """Выданный ученику доступ к пункту витрины курсов (выдаёт тренер/админ)."""

    __tablename__ = "student_course_access"
    __table_args__ = (
        UniqueConstraint("student_id", "catalog_item_id", name="uq_student_course_access"),
    )

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = Column(Integer, ForeignKey("course_catalog_items.id", ondelete="CASCADE"), nullable=False, index=True)
    granted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(SQLEnum(StudentCourseAccessStatus, name="studentcourseaccessstatus", values_callable=lambda e: [i.value for i in e]), nullable=False, default=StudentCourseAccessStatus.ACTIVE)
    granted_at = Column(DateTime(timezone=True), server_default=func.now())
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    # MGR-002: даты назначения — не проверяются автоматически нигде (нет
    # шедулера, который сам открывал/закрывал бы доступ по датам), это пока
    # только информационные поля для отчётов и ручного контроля менеджера.
    starts_at = Column(DateTime(timezone=True), nullable=True)
    deadline_at = Column(DateTime(timezone=True), nullable=True)
    closes_at = Column(DateTime(timezone=True), nullable=True)

    student = relationship("Student", back_populates="course_access")
    catalog_item = relationship("CourseCatalogItem", back_populates="access_grants")
    granted_by = relationship("User", foreign_keys=[granted_by_user_id])


class StudentCourseProgress(Base):
    """Прогресс ученика во внешнем курсе (последний снимок, перезаписывается при каждом синке)."""

    __tablename__ = "student_course_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "catalog_item_id", name="uq_student_course_progress"),
    )

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = Column(Integer, ForeignKey("course_catalog_items.id", ondelete="CASCADE"), nullable=False, index=True)
    cases_solved = Column(Integer, nullable=False, default=0)
    cases_total = Column(Integer, nullable=False, default=0)
    rank_name = Column(String(64), nullable=True)
    badges_count = Column(Integer, nullable=False, default=0)
    last_badge_name = Column(String(128), nullable=True)
    # Агрегат, не копия сдач: сколько проектов этого курса у ученика сейчас
    # в статусе "на доработку" на Codelab — обновляется из admin_review_project_submission
    # (routers/codelab.py) при каждом решении тренера, не из progress-sync.
    revision_required_count = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())

    student = relationship("Student", back_populates="course_progress")
    catalog_item = relationship("CourseCatalogItem", back_populates="progress_records")


class CourseContent(Base):
    """Учебный курс, создаётся методистом в Студии методиста."""

    __tablename__ = "course_contents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    is_published = Column(Boolean, nullable=False, default=False)
    sort_order = Column(Integer, nullable=False, default=0)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    lessons = relationship(
        "CourseLesson",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="CourseLesson.sort_order",
    )
    modules = relationship(
        "CourseModule",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="CourseModule.sort_order",
    )
    author = relationship("User", foreign_keys=[author_id])


class CourseModule(Base):
    """Модуль программы обучения курса (создаётся вручную или импортом из .docx)."""

    __tablename__ = "course_modules"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("course_contents.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    course = relationship("CourseContent", back_populates="modules")
    submodules = relationship(
        "CourseSubmodule",
        back_populates="module",
        cascade="all, delete-orphan",
        order_by="CourseSubmodule.sort_order",
    )
    topics = relationship(
        "CourseTopic",
        back_populates="module",
        cascade="all, delete-orphan",
        order_by="CourseTopic.sort_order",
    )


class CourseSubmodule(Base):
    """Подмодуль — необязательный уровень вложенности внутри модуля курса."""

    __tablename__ = "course_submodules"

    id = Column(Integer, primary_key=True, index=True)
    module_id = Column(Integer, ForeignKey("course_modules.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    module = relationship("CourseModule", back_populates="submodules")
    topics = relationship(
        "CourseTopic",
        back_populates="submodule",
        cascade="all, delete-orphan",
        order_by="CourseTopic.sort_order",
    )


class CourseTopic(Base):
    """Тема курса: крепится к модулю напрямую или через подмодуль."""

    __tablename__ = "course_topics"

    id = Column(Integer, primary_key=True, index=True)
    module_id = Column(Integer, ForeignKey("course_modules.id", ondelete="CASCADE"), nullable=False, index=True)
    submodule_id = Column(Integer, ForeignKey("course_submodules.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(256), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    module = relationship("CourseModule", back_populates="topics")
    submodule = relationship("CourseSubmodule", back_populates="topics")
    lessons = relationship(
        "CourseLesson",
        back_populates="topic",
        order_by="CourseLesson.sort_order",
    )


class CourseLesson(Base):
    """Урок внутри учебного курса: теория (лекция) и домашнее задание."""

    __tablename__ = "course_lessons"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("course_contents.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("course_topics.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(256), nullable=False)
    theory_md = Column(Text, nullable=True)
    homework_md = Column(Text, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_published = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    course = relationship("CourseContent", back_populates="lessons")
    topic = relationship("CourseTopic", back_populates="lessons")


class StudentAccountTransactionKind(str, enum.Enum):
    PAYMENT = "payment"
    LESSON_DEDUCTION = "lesson_deduction"
    EXTRA_LESSON_DEDUCTION = "extra_lesson_deduction"  # списание за доп. занятие (сверх 8)


class StudentAccount(Base):
    """Счет ученика: можно иметь несколько (группа, индивидуально и т.д.)."""
    __tablename__ = "student_accounts"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    balance = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    student = relationship("Student", back_populates="accounts")
    transactions = relationship(
        "StudentAccountTransaction",
        back_populates="account",
        order_by="StudentAccountTransaction.created_at.desc()",
        cascade="all, delete-orphan",
    )

    __table_args__ = (UniqueConstraint("student_id", "name", name="uq_student_accounts_student_name"),)


class StudentAccountTransaction(Base):
    """Операция по счету: пополнение или списание за занятие."""
    __tablename__ = "student_account_transactions"

    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("student_accounts.id"), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    kind = Column(
        SQLEnum(StudentAccountTransactionKind, values_callable=_enum_values, native_enum=False),
        nullable=False,
    )
    finance_account_id = Column(Integer, ForeignKey("finance_accounts.id"), nullable=True, index=True)
    finance_transaction_id = Column(Integer, ForeignKey("finance_transactions.id"), nullable=True, index=True)
    discount_type = Column(String(16), nullable=False, default="none")
    discount_value = Column(Float, nullable=False, default=0.0)
    note = Column(String, nullable=True)
    lesson_attendance_id = Column(Integer, ForeignKey("lesson_attendance.id"), nullable=True, index=True)
    # Иммутабельный снимок формата абонемента ученика на момент ЭТОГО платежа
    # (group | individual) — не пересчитывается при смене текущего абонемента ученика.
    # NULL = платёж до миграции 0217, формат для него восстанавливается approximate-фолбэком
    # на текущий абонемент (см. app.services.owner_dashboard).
    payment_format = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    account = relationship("StudentAccount", back_populates="transactions")
    finance_account = relationship("FinanceAccount", foreign_keys=[finance_account_id])
    finance_transaction = relationship("FinanceTransaction", foreign_keys=[finance_transaction_id])
    lesson_attendance = relationship("LessonAttendance", foreign_keys=[lesson_attendance_id], viewonly=True)

    @property
    def operation_date(self):
        """Дата, которую нужно показывать в карточке ученика.

        Списание относится к дате занятия, а не к моменту, когда его провели.
        Для оплаты created_at уже хранит дату операции из журнала.
        """
        if self.kind in {
            StudentAccountTransactionKind.LESSON_DEDUCTION,
            StudentAccountTransactionKind.EXTRA_LESSON_DEDUCTION,
        } and self.lesson_attendance is not None:
            return self.lesson_attendance.lesson_date
        return self.created_at.date() if self.created_at is not None else None


class Abonement(Base):
    __tablename__ = "abonements"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    price = Column(Float, default=0.0, nullable=False)
    lessons_count = Column(Integer, nullable=True)  # число занятий в абонементе (для расчёта списания за занятие); по умолчанию 8
    # Часов в комплекте абонемента — база для расчёта списания за групповое занятие
    # (цена / base_hours * длительность урока в часах). NULL = использовать дефолт 8 часов.
    base_hours = Column(Float, nullable=True)
    # Формат абонемента: индивидуальный, пакет, групповой (используется при создании счетов/счетов ученика)
    abonement_format = Column(String(32), nullable=True)  # individual | package | group
    discount_type = Column(
        SQLEnum(DiscountType, name="discounttype", values_callable=_enum_values),
        default=DiscountType.NONE,
        nullable=False
    )
    discount_value = Column(Float, default=0.0, nullable=False)
    status = Column(
        SQLEnum(AbonementStatus, name="abonementstatus", values_callable=_enum_values),
        default=AbonementStatus.ACTIVE,
        nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    students = relationship("Student", back_populates="abonement")


# --- Sales domain ---


class LeadStatus(str, enum.Enum):
    NEW = "new"
    CONTACTED = "contacted"
    NO_ANSWER = "no_answer"
    DEMO = "demo"
    INVOICE_SENT = "invoice_sent"
    WON = "won"
    LOST = "lost"
    # ╨Т╨╛╤А╨╛╨╜╨║╨░╨┐╤А╨╛╨┤╨░╨╢╨╜╨╛╨▓╨░╤П
    THINKING = "thinking"  # ╨Я╨╛╨┤╤Г╨╝╨░╤О╤В
    REFUSED = "refused"  # ╨Ю╤В╨║╨░╨╖╨░╨╗╤Б╤П
    TRIAL_SCHEDULED = "trial_scheduled"  # ╨Ч╨░╨┐╨╕╤Б╨░╨╗╤Б╤П╨╜╨░╨┐╤А╨╛╨▒╨╜╨╛╨╡
    MESSAGED = "messaged"
    LATER = "later"
    EVENT_REGISTERED = "event_registered"  #╨Ч╨░╨┐╨╕╤Б╨░╨╗╤Б╤П╨╜╨░╨╝╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╨╡
    DECIDED_IMMEDIATELY = "decided_immediately"  # ╨а╨╡╤И╨╕╨╗╨╖╨░╨╜╨╕╨╝╨░╤В╤М╤Б╤П╤Б╤А╨░╨╖╤Г


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True, index=True)
    contact_name = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    phone_normalized = Column(String(32), nullable=True, index=True)
    parent_full_name = Column(String, nullable=True)
    child_full_name = Column(String, nullable=True)
    parent_phone = Column(String, nullable=True)
    child_phone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    city = Column(String, nullable=True)
    ip_address = Column(String(45), nullable=True)
    ip_city = Column(String, nullable=True)
    school_name = Column(String, nullable=True, index=True)
    school_class = Column(String, nullable=True, index=True)
    outreach_at = Column(DateTime(timezone=True), nullable=True, index=True)
    outreach_minutes = Column(Integer, nullable=True)
    status = Column(
        SQLEnum(LeadStatus, name="leadstatus", values_callable=_enum_values),
        default=LeadStatus.NEW,
        nullable=False,
        index=True,
    )
    source = Column(String, nullable=True)
    communication_channel = Column(String, nullable=True)
    status_option_id = Column(Integer, ForeignKey("lead_statuses.id"), nullable=True, index=True)
    source_id = Column(Integer, ForeignKey("lead_sources.id"), nullable=True, index=True)
    referral_name = Column(String, nullable=True)
    tags = Column(JSON, nullable=True)
    abonement_id = Column(Integer, ForeignKey("abonements.id"), nullable=True, index=True)
    desired_slot = Column(String, nullable=True)
    comment = Column(Text, nullable=True)
    next_contact_at = Column(DateTime(timezone=True), nullable=True, index=True)
    no_answer_attempt = Column(Integer, nullable=True, index=True)  # 1, 2 ╨╕╨╗╨╕╨┤╨╗╤П╨║╨╛╨╗╨╛╨╜╨║╨╕╨Э╨╡╨┤╨╛╨╖╨▓╨╛╨╜
    pause_reason = Column(String, nullable=True)
    lost_reason = Column(String, nullable=True)
    questionnaire_filled = Column(Boolean, default=False, nullable=False, index=True)
    questionnaire_data = Column(JSON, nullable=True)  # полные данные из формы анкеты (свои поля для лидов из формы)
    converted_to_student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True)
    student_card_id = Column(Integer, ForeignKey("student_cards.id"), nullable=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id"), nullable=True, index=True)
    b2b_event_id = Column(Integer, ForeignKey("b2b_school_events.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # Воронка «Дожать на обучение» после мероприятия
    post_visit_stage = Column(String(64), nullable=True, index=True)
    post_visit_review = Column(Text, nullable=True)
    post_visit_project_date = Column(DateTime(timezone=True), nullable=True)
    max_user_id = Column(Integer, nullable=True, index=True)  # MAX мессенджер: user_id в платформе MAX
    last_contact_at = Column(DateTime(timezone=True), nullable=True, index=True)  # дата последнего контакта (звонок/недозвон/инфо)
    arrival_channel = Column(String(32), nullable=True, index=True)  # site/questionnaire/manual/game_jam/excel/other
    scheduled_event_type = Column(String(32), nullable=True)  # trial/game_jam/other_event/consultation
    thinking_reason = Column(String(32), nullable=True)  # child/parent/price/schedule/comparing/other
    campaign_event_id = Column(Integer, ForeignKey("campaign_events.id"), nullable=True, index=True)
    # Момент первого перехода в статус WON (конвертация в ученика). Выставляется один раз и
    # больше не трогается — в отличие от updated_at, который меняется при любом редактировании
    # лида. См. app.services.lead_conversion и 0217_academy_monthly_metrics.
    won_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    person = relationship("Person", back_populates="leads", foreign_keys=[person_id])
    owner = relationship("User")
    converted_to_student = relationship("Student", foreign_keys=[converted_to_student_id])
    student_card = relationship("StudentCard", foreign_keys=[student_card_id])
    abonement = relationship("Abonement")
    source_ref = relationship("LeadSource")
    status_option = relationship("LeadStatusOption")
    b2b_school = relationship("B2BSchool", back_populates="leads")
    b2b_event = relationship("B2BSchoolEvent", back_populates="leads", foreign_keys=[b2b_event_id])
    campaign_event = relationship("CampaignEvent", foreign_keys=[campaign_event_id])
    tasks = relationship("LeadTask", back_populates="lead", cascade="all, delete-orphan")
    invoices = relationship("Invoice", back_populates="lead", cascade="all, delete-orphan")
    communications = relationship("LeadCommunication", back_populates="lead", cascade="all, delete-orphan")


class AcademyMonthlySnapshot(Base):
    """Кэш закрытых месяцев для «Динамика Академии по месяцам» (owner dashboard).
    Source of truth остаётся в leads/student_account_transactions/students —
    снапшот можно пересчитать (rebuild) в любой момент, см.
    app.services.owner_dashboard.build_academy_monthly_metrics."""

    __tablename__ = "academy_monthly_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    month = Column(Date, nullable=False, unique=True, index=True)  # первое число месяца
    active_students = Column(Integer, nullable=False)
    leads_created = Column(Integer, nullable=False)
    won_leads = Column(Integer, nullable=False)
    lead_conversion_pct = Column(Float, nullable=False)
    payments_total = Column(Float, nullable=False)
    payments_group = Column(Float, nullable=False)
    payments_individual = Column(Float, nullable=False)
    paying_students = Column(Integer, nullable=False)
    payment_transactions = Column(Integer, nullable=False)
    average_check = Column(Float, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now())


class LeadTaskStatus(str, enum.Enum):
    OPEN = "open"
    DONE = "done"


class LeadTask(Base):
    __tablename__ = "lead_tasks"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("lead_task_templates.id"), nullable=True, index=True)
    status_option_id = Column(Integer, ForeignKey("lead_task_statuses.id"), nullable=True, index=True)
    due_at = Column(DateTime(timezone=True), nullable=True, index=True)
    status = Column(
        SQLEnum(LeadTaskStatus, name="leadtaskstatus", values_callable=_enum_values),
        default=LeadTaskStatus.OPEN,
        nullable=False,
        index=True,
    )
    note = Column(Text, nullable=True)
    channel = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    lead = relationship("Lead", back_populates="tasks")
    owner = relationship("User")
    template = relationship("LeadTaskTemplate")
    status_option = relationship("LeadTaskStatusOption")


class LeadSource(Base):
    __tablename__ = "lead_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class QuestionnaireAttempt(Base):
    """Незавершённая попытка заполнения публичной анкеты (не прошла валидацию или не отправилась)."""
    __tablename__ = "questionnaire_attempts"

    id = Column(Integer, primary_key=True, index=True)
    anketa_type = Column(String(64), nullable=False, index=True)
    reason = Column(String(255), nullable=True)
    payload = Column(JSON, nullable=True)
    dismissed = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class SmsMessage(Base):
    """История отправленных SMS через SMS Gateway (телефон с приложением)."""
    __tablename__ = "sms_messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    phone = Column(String(32), nullable=False, index=True)
    message = Column(Text, nullable=False)
    entity_type = Column(String(32), nullable=True, index=True)  # lead | event | task
    entity_id = Column(Integer, nullable=True, index=True)
    status = Column(String(16), nullable=False, default="pending", index=True)  # pending | scheduled | sent | failed | cancelled
    gateway_id = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Время запланированной отправки (UTC). Если NULL — отправляем сразу.
    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    creator = relationship("User")


class MaxMessage(Base):
    """История сообщений в мессенджер MAX (бот и личный аккаунт)."""
    __tablename__ = "max_messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True, index=True)
    max_user_id = Column(Integer, nullable=True, index=True)
    phone = Column(String(32), nullable=True, index=True)
    chat_id = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="pending", index=True)  # pending | scheduled | sent | failed | cancelled
    provider = Column(String(32), nullable=True)  # bot | greenapi | api_messenger
    gateway_message_id = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)  # отложенная отправка
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    lead = relationship("Lead")
    creator = relationship("User", foreign_keys=[created_by])


class GroupMessengerLink(Base):
    """Verified link between an LMS group and a chat in an official messenger API."""
    __tablename__ = "group_messenger_links"
    __table_args__ = (
        UniqueConstraint("group_id", "provider", name="uq_group_messenger_link_provider"),
        UniqueConstraint("provider", "external_chat_id", name="uq_group_messenger_link_chat"),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(32), nullable=False, server_default="max", index=True)
    external_chat_id = Column(String(64), nullable=False)
    external_chat_title = Column(String(512), nullable=True)
    is_active = Column(Boolean, nullable=False, server_default="true", index=True)
    connected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    connected_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    last_verification_status = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    group = relationship("Group", back_populates="messenger_links")
    connected_by = relationship("User", foreign_keys=[connected_by_user_id])


class MaxBroadcast(Base):
    __tablename__ = "max_broadcasts"

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(32), nullable=False, server_default="max")
    message = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, server_default="pending", index=True)
    total_targets = Column(Integer, nullable=False, server_default="0")
    success_count = Column(Integer, nullable=False, server_default="0")
    failed_count = Column(Integer, nullable=False, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    creator = relationship("User", foreign_keys=[created_by])
    targets = relationship("MaxBroadcastTarget", back_populates="broadcast", cascade="all, delete-orphan")


class MaxBroadcastTarget(Base):
    __tablename__ = "max_broadcast_targets"
    __table_args__ = (UniqueConstraint("broadcast_id", "group_id", name="uq_max_broadcast_target_group"),)

    id = Column(Integer, primary_key=True, index=True)
    broadcast_id = Column(Integer, ForeignKey("max_broadcasts.id", ondelete="CASCADE"), nullable=False, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    external_chat_id = Column(String(64), nullable=False)
    chat_title = Column(String(512), nullable=True)
    status = Column(String(16), nullable=False, server_default="pending", index=True)
    attempts = Column(Integer, nullable=False, server_default="0")
    last_error = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)

    broadcast = relationship("MaxBroadcast", back_populates="targets")
    group = relationship("Group")


class SmsTemplate(Base):
    """Шаблоны SMS для лидов, событий, задач (подстановки: {time}, {location}, {bot_link} и т.д.)."""
    __tablename__ = "sms_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(256), nullable=False, index=True)
    category = Column(String(64), nullable=True, index=True)
    event_key = Column(String(128), nullable=True, index=True)
    channel = Column(String(32), nullable=False, server_default="sms", index=True)
    subject = Column(String(255), nullable=True)
    text = Column(Text, nullable=False)
    active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CommunicationQueue(Base):
    __tablename__ = "communication_queue"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    recipient_type = Column(String(32), nullable=False, index=True)
    recipient_id = Column(Integer, nullable=False, index=True)
    channel = Column(String(32), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("sms_templates.id"), nullable=True, index=True)
    payload = Column(JSON, nullable=True)
    status = Column(String(16), nullable=False, server_default="pending", index=True)
    attempt_count = Column(Integer, nullable=False, server_default="0")
    last_attempt_at = Column(DateTime(timezone=True), nullable=True, index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True, index=True)
    error = Column(Text, nullable=True)
    dedupe_key = Column(String(255), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    template = relationship("SmsTemplate")
    creator = relationship("User", foreign_keys=[created_by])


class SalesCity(Base):
    __tablename__ = "sales_cities"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SalesSchool(Base):
    __tablename__ = "sales_schools"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    city = Column(String, nullable=True, index=True)
    director = Column(String, nullable=True)
    email = Column(String, nullable=True, index=True)
    address = Column(Text, nullable=True)
    phone = Column(String(64), nullable=True)
    website = Column(String, nullable=True)
    district = Column(String, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    contacts = relationship("SalesSchoolContact", back_populates="school", cascade="all, delete-orphan", order_by="SalesSchoolContact.id")


class SalesSchoolContact(Base):
    __tablename__ = "sales_school_contacts"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("sales_schools.id", ondelete="CASCADE"), nullable=False, index=True)
    full_name = Column(String, nullable=False)
    position = Column(String, nullable=True)
    phone = Column(String(64), nullable=True)
    phone_extra = Column(String(64), nullable=True)
    email = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    owner_workspace_contact_id = Column(Integer, ForeignKey("owner_workspace_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    school = relationship("SalesSchool", back_populates="contacts")


class SalesClass(Base):
    """Справочник классов (для лидов: 1, 2, 3, … 7А, 10Б и т.д.)."""
    __tablename__ = "sales_classes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AccountTemplate(Base):
    """Шаблон счёта для настройки Sales: название + формат (групповой/индивидуальный)."""
    __tablename__ = "account_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    format = Column(String(32), nullable=False)  # group | individual
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SalesInstruction(Base):
    __tablename__ = "sales_instructions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    created_by = relationship("User")


class SalesInstructionImage(Base):
    __tablename__ = "sales_instruction_images"

    id = Column(Integer, primary_key=True, index=True)
    data = Column(LargeBinary, nullable=False)
    content_type = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class StudentCard(Base):
    """Личная карточка ученика (sales/CRM). Видят: sales, admin, owner."""
    __tablename__ = "student_cards"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True, unique=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True, index=True)
    # Обучающийся (ФИО из карточки — используется для отображения везде, если карточка привязана)
    student_full_name = Column(String, nullable=False, index=True)
    birth_date = Column(Date, nullable=True)
    student_phone = Column(String, nullable=True)
    phone_normalized = Column(String(32), nullable=True, index=True)
    telegram = Column(String, nullable=True)
    gender = Column(String, nullable=True)  # м/ж или male/female
    on_grant = Column(Boolean, default=False, nullable=False)
    format_type = Column(String, nullable=True)  # group / individual
    city = Column(String, nullable=True)
    school = Column(String, nullable=True)
    grade = Column(String, nullable=True)
    # Заказчик
    parent_full_name = Column(String, nullable=True)
    parent_phone = Column(String, nullable=True)
    parent_phone_2 = Column(String, nullable=True)
    parent_telegram = Column(String, nullable=True)
    parent_email = Column(String, nullable=True)
    student_email = Column(String, nullable=True)
    preferred_messenger = Column(String, nullable=True)  # max / telegram / sms
    comment = Column(Text, nullable=True)
    source = Column(String, nullable=True)  # откуда пришел
    # Ссылка на оплату, которую может задать owner/admin и использовать менеджер
    payment_link = Column(String, nullable=True)
    # Только owner: абонемент и скидка
    abonement_id = Column(Integer, ForeignKey("abonements.id"), nullable=True, index=True)
    discount_type = Column(
        SQLEnum(DiscountType, name="discounttype", values_callable=_enum_values),
        default=DiscountType.NONE,
        nullable=False,
    )
    discount_value = Column(Float, default=0.0, nullable=False)
    discount_valid_until = Column(Date, nullable=True)  # зеркало Student.discount_valid_until
    learning_period_start = Column(Date, nullable=True)  # дата старта периода (ТЗ п.2.2)
    next_payment_date = Column(Date, nullable=True)  # дата следующей оплаты
    prepaid_periods = Column(Integer, default=0, nullable=False, server_default="0")  # оплачено вперёд периодов (родитель заплатил раньше срока)
    archived = Column(Boolean, default=False, nullable=False, index=True)
    # Жизненный цикл анкеты: draft (черновик), filled (готова к конверсии), converted (ученик создан), cancelled
    anketa_status = Column(String(32), default="converted", nullable=False, index=True)
    # При автозачислении из банка: если у родителя несколько детей, платёж пойдёт на счёт этого ученика
    primary_for_bank_payments = Column(Boolean, default=False, nullable=False)
    # Точное ФИО плательщика как в выписке Точка-банка (для точного матчинга вместо parent_full_name)
    tochka_payer_name = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    abonement = relationship("Abonement")
    person = relationship("Person", back_populates="student_cards", foreign_keys=[person_id])
    student = relationship("Student", backref="student_card")


class BankTransactionStatus(str, enum.Enum):
    NEW = "new"
    APPLIED = "applied"
    AMBIGUOUS = "ambiguous"
    NO_MATCH = "no_match"
    EXPENSE = "expense"  # расход (списание); категория в expense_category
    IGNORED = "ignored"


class BankTransaction(Base):
    """Операции из банка (Точка и др.): приход и расход; дедупликация по operation_id, матчинг по телефону для прихода."""
    __tablename__ = "bank_transactions"
    __table_args__ = (UniqueConstraint("operation_id", name="uq_bank_transactions_operation_id"),)
    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(String(256), nullable=False, unique=True, index=True)
    tochka_account_id = Column(String(64), nullable=True, index=True)
    amount = Column(Float, nullable=False)  # приход > 0, расход < 0
    payer_phone = Column(String(32), nullable=True, index=True)
    payer_name = Column(String(512), nullable=True)  # для расхода — контрагент/назначение
    payment_date = Column(String(32), nullable=True)  # каноническая дата YYYY-MM-DD (см. bank_identity)
    purpose = Column(String(512), nullable=True)  # назначение платежа: нужно для различения расходов
    status = Column(String(32), nullable=False, default=BankTransactionStatus.NEW.value, index=True)
    expense_category = Column(String(64), nullable=True, index=True)  # комиссия, типография, аренда и т.д.
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True)
    student_account_id = Column(Integer, ForeignKey("student_accounts.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class BankTransactionAlias(Base):
    """Внешний ID банковской операции (paymentId вебхука, transactionId выписки и т.д.).

    Одна реальная операция может прийти из разных источников с разными ID; все они
    указывают на одну BankTransaction. Source нужен для правила «один источник —
    одна операция» (см. app/services/bank_identity.py).
    """

    __tablename__ = "bank_transaction_aliases"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_bank_transaction_aliases_source_external"),)
    id = Column(Integer, primary_key=True, index=True)
    bank_transaction_id = Column(
        Integer, ForeignKey("bank_transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source = Column(String(32), nullable=False)
    external_id = Column(String(256), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PhonePaymentBinding(Base):
    """Ручная привязка: телефон плательщика из банка → родитель (user). Для автозачисления при следующих платежах."""
    __tablename__ = "phone_payment_bindings"
    __table_args__ = (UniqueConstraint("payer_phone_normalized", name="uq_phone_payment_bindings_phone"),)
    id = Column(Integer, primary_key=True, index=True)
    payer_phone_normalized = Column(String(32), nullable=False, unique=True, index=True)
    parent_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    parent = relationship("User", backref="phone_payment_bindings")


class TochkaAppliedPayment(Base):
    """Уже зачисленные платежи из Точка Банк — чтобы не дублировать при автоматическом импорте (legacy по ФИО)."""
    __tablename__ = "tochka_applied_payments"
    __table_args__ = (
        UniqueConstraint(
            "tochka_account_id", "payment_date", "amount", "payer_name",
            name="uq_tochka_applied_account_date_amount_payer",
        ),
    )
    id = Column(Integer, primary_key=True, index=True)
    tochka_account_id = Column(String(64), nullable=False, index=True)
    payment_date = Column(String(32), nullable=False)
    amount = Column(Float, nullable=False)
    payer_name = Column(String(512), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    student_account_id = Column(Integer, ForeignKey("student_accounts.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class FinanceAccountOwnerScope(str, enum.Enum):
    BUSINESS = "business"
    PERSONAL = "personal"
    MIXED = "mixed"


class FinanceAccount(Base):
    """Финансовый счёт (банк/карта) для единого финансового журнала."""

    __tablename__ = "finance_accounts"
    __table_args__ = (
        UniqueConstraint("code", name="uq_finance_accounts_code"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    owner_scope = Column(
        SQLEnum(FinanceAccountOwnerScope, name="financeaccountownerscope", values_callable=_enum_values),
        nullable=False,
        default=FinanceAccountOwnerScope.BUSINESS,
    )
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class FinanceTarget(Base):
    """Проект / логический кошелёк (academy, personal, leninets, gogol_mogol и т.п.)."""

    __tablename__ = "finance_targets"
    __table_args__ = (
        UniqueConstraint("code", name="uq_finance_targets_code"),
    )

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    is_personal = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class FinanceArticleDirection(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"


class FinanceArticleCostKind(str, enum.Enum):
    VARIABLE = "variable"
    FIXED = "fixed"
    NONE = "none"


class FinanceArticleScope(str, enum.Enum):
    ACADEMY = "academy"
    PERSONAL = "personal"
    ANY = "any"


class FinanceArticle(Base):
    """Единый справочник статей доходов/расходов (личные + академия)."""

    __tablename__ = "finance_articles"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(96), nullable=True, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id"), nullable=True, index=True)
    parent_id = Column(Integer, ForeignKey("finance_articles.id"), nullable=True, index=True)
    name = Column(String(256), nullable=False, index=True)
    direction = Column(
        SQLEnum(FinanceArticleDirection, name="financearticledirection", values_callable=_enum_values),
        nullable=False,
    )
    cost_kind = Column(
        SQLEnum(FinanceArticleCostKind, name="financearticlecostkind", values_callable=_enum_values),
        nullable=False,
        default=FinanceArticleCostKind.NONE,
    )
    scope = Column(
        SQLEnum(FinanceArticleScope, name="financearticlescope", values_callable=_enum_values),
        nullable=False,
        default=FinanceArticleScope.ANY,
    )
    color = Column(String(16), nullable=True)
    sort_order = Column(Integer, nullable=False, default=0, index=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    target = relationship("FinanceTarget", foreign_keys=[target_id])
    parent = relationship("FinanceArticle", remote_side=[id], backref="children")


class FinanceModel(Base):
    """Financial model for a target/project; owns article tree, budgets, metrics, and dashboard."""

    __tablename__ = "finance_models"
    __table_args__ = (
        UniqueConstraint("target_id", "name", name="uq_finance_models_target_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(256), nullable=False)
    template_key = Column(String(64), nullable=False, default="blank", index=True)
    currency = Column(String(8), nullable=False, default="RUB")
    period_type = Column(String(32), nullable=False, default="month")
    settings_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    target = relationship("FinanceTarget", foreign_keys=[target_id])


class FinanceModelTemplate(Base):
    __tablename__ = "finance_model_templates"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    articles_json = Column(JSON, nullable=False, default=list)
    metrics_json = Column(JSON, nullable=False, default=list)
    is_system = Column(Boolean, nullable=False, default=False)
    sort_order = Column(Integer, nullable=False, default=0, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class BudgetEntry(Base):
    __tablename__ = "budget_entries"
    __table_args__ = (
        UniqueConstraint("target_id", "article_id", "period", name="uq_budget_entries_target_article_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False, index=True)
    article_id = Column(Integer, ForeignKey("finance_articles.id", ondelete="CASCADE"), nullable=False, index=True)
    period = Column(String(7), nullable=False, index=True)
    amount_plan = Column(Numeric(14, 2), nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    target = relationship("FinanceTarget", foreign_keys=[target_id])
    article = relationship("FinanceArticle", foreign_keys=[article_id])


class BudgetRecurrence(Base):
    __tablename__ = "budget_recurrences"
    __table_args__ = (
        Index("ix_budget_recurrences_target_start", "target_id", "starts_on"),
    )

    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False)
    article_id = Column(Integer, ForeignKey("finance_articles.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String(120), nullable=False)
    starts_on = Column(Date, nullable=False)
    ends_before = Column(Date, nullable=True)
    amount = Column(Numeric(14, 2), nullable=False)

    article = relationship("FinanceArticle")


class BudgetCommitment(Base):
    __tablename__ = "budget_commitments"
    __table_args__ = (
        UniqueConstraint("transaction_id", name="uq_budget_commitments_transaction"),
        UniqueConstraint("recurrence_id", "due_date", name="uq_budget_commitments_occurrence"),
        Index("ix_budget_commitments_target_due", "target_id", "due_date"),
    )

    id = Column(Integer, primary_key=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False)
    article_id = Column(Integer, ForeignKey("finance_articles.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String(120), nullable=False)
    due_date = Column(Date, nullable=False)
    amount = Column(Numeric(14, 2), nullable=False)
    transaction_id = Column(Integer, ForeignKey("finance_transactions.id", ondelete="SET NULL"), nullable=True)

    recurrence_id = Column(Integer, ForeignKey("budget_recurrences.id", ondelete="RESTRICT"), nullable=True)
    skipped = Column(Boolean, nullable=False, default=False, server_default="false")

    article = relationship("FinanceArticle")
    transaction = relationship("FinanceTransaction")
    recurrence = relationship("BudgetRecurrence")


class MetricDefinition(Base):
    __tablename__ = "metric_definitions"

    id = Column(Integer, primary_key=True, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(256), nullable=False)
    formula = Column(Text, nullable=False)
    unit = Column(String(32), nullable=True)
    goal_value = Column(Float, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    target = relationship("FinanceTarget", foreign_keys=[target_id])


class DashboardWidget(Base):
    __tablename__ = "dashboard_widgets"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_id = Column(Integer, ForeignKey("metric_definitions.id", ondelete="CASCADE"), nullable=True, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id", ondelete="CASCADE"), nullable=True, index=True)
    widget_type = Column(String(32), nullable=False, default="number")
    period_type = Column(String(32), nullable=False, default="current_month")
    position_x = Column(Integer, nullable=False, default=0)
    position_y = Column(Integer, nullable=False, default=0)
    width = Column(Integer, nullable=False, default=1)
    title_override = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])
    metric = relationship("MetricDefinition", foreign_keys=[metric_id])
    target = relationship("FinanceTarget", foreign_keys=[target_id])


class FinanceTransactionDirection(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"
    TRANSFER = "transfer"


class FinanceTransactionStatus(str, enum.Enum):
    NEW = "new"
    CLASSIFIED = "classified"
    APPLIED = "applied"


class FinanceTransaction(Base):
    """Единый финансовый журнал (Unified Finance Ledger)."""

    __tablename__ = "finance_transactions"
    __table_args__ = (
        UniqueConstraint(
            "bank_source",
            "bank_operation_id",
            name="uq_finance_transactions_bank_source_operation_id",
        ),
        UniqueConstraint(
            "bank_source",
            "dedup_hash",
            name="uq_finance_transactions_bank_source_dedup_hash",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=True, index=True)
    amount = Column(Float, nullable=False)
    direction = Column(
        SQLEnum(FinanceTransactionDirection, name="financetransactiondirection", values_callable=_enum_values),
        nullable=False,
    )
    account_id = Column(Integer, ForeignKey("finance_accounts.id"), nullable=True, index=True)
    to_account_id = Column(Integer, ForeignKey("finance_accounts.id"), nullable=True, index=True)
    transfer_group_id = Column(String(64), nullable=True, index=True)

    counterparty_name = Column(String(512), nullable=True)
    counterparty_phone = Column(String(32), nullable=True, index=True)
    description_raw = Column(Text, nullable=True)

    bank_source = Column(String(32), nullable=True, index=True)
    bank_operation_id = Column(String(256), nullable=True, index=True)
    dedup_hash = Column(String(64), nullable=True, index=True)

    target_id = Column(Integer, ForeignKey("finance_targets.id"), nullable=True, index=True)
    article_id = Column(Integer, ForeignKey("finance_articles.id"), nullable=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=True, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="SET NULL"), nullable=True, index=True)

    status = Column(
        SQLEnum(FinanceTransactionStatus, name="financetransactionstatus", values_callable=_enum_values),
        nullable=False,
        default=FinanceTransactionStatus.NEW,
        index=True,
    )

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships for convenient joinedload in API
    account = relationship("FinanceAccount", foreign_keys=[account_id])
    to_account = relationship("FinanceAccount", foreign_keys=[to_account_id])
    target = relationship("FinanceTarget", foreign_keys=[target_id])
    article = relationship("FinanceArticle", foreign_keys=[article_id])
    trip = relationship("Trip", foreign_keys=[trip_id], back_populates="transactions")


class FinanceRecognitionMatchType(str, enum.Enum):
    CONTAINS = "contains"
    EQUALS = "equals"
    REGEX = "regex"


class FinanceRecognitionRule(Base):
    """Правила авто-классификации транзакций единого журнала."""

    __tablename__ = "finance_recognition_rules"

    id = Column(Integer, primary_key=True, index=True)
    pattern = Column(String(512), nullable=False)
    match_type = Column(
        SQLEnum(FinanceRecognitionMatchType, name="financerecognitionmatchtype", values_callable=_enum_values),
        nullable=False,
        default=FinanceRecognitionMatchType.CONTAINS,
    )
    priority = Column(Integer, nullable=False, default=0, index=True)
    target_id = Column(Integer, ForeignKey("finance_targets.id"), nullable=True, index=True)
    article_id = Column(Integer, ForeignKey("finance_articles.id"), nullable=True, index=True)
    direction_override = Column(
        SQLEnum(FinanceTransactionDirection, name="financerecognitiondirectionoverride", values_callable=_enum_values),
        nullable=True,
    )
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class LeadTaskTemplate(Base):
    __tablename__ = "lead_task_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LeadTaskStatusOption(Base):
    __tablename__ = "lead_task_statuses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    is_closed = Column(Boolean, default=False, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LeadStatusOption(Base):
    __tablename__ = "lead_statuses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    base_status = Column(String, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LeadInfoTemplate(Base):
    __tablename__ = "lead_info_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    body = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LeadCommunication(Base):
    __tablename__ = "lead_communications"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    sent_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("lead_info_templates.id"), nullable=True, index=True)
    channel = Column(String, nullable=False, default="messenger")
    message = Column(Text, nullable=False)
    pause_reason = Column(String, nullable=True)
    follow_up_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    lead = relationship("Lead", back_populates="communications")
    sender = relationship("User")
    template = relationship("LeadInfoTemplate")


class LeadActivity(Base):
    """Unified activity log for leads — powers the timeline."""
    __tablename__ = "lead_activities"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    type = Column(String(64), nullable=False, index=True)  # lead_created, call, message, task_created, task_done, invoice_created, invoice_paid, status_changed, comment_added
    title = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    channel = Column(String(64), nullable=True)  # sms, telegram, max, email, phone
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    payload_json = Column(JSON, nullable=True)
    status_effect_from = Column(String(64), nullable=True)
    status_effect_to = Column(String(64), nullable=True)
    related_task_id = Column(Integer, ForeignKey("lead_tasks.id"), nullable=True)
    related_invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=True)

    lead = relationship("Lead")
    creator = relationship("User")


class StudentActivityLog(Base):
    __tablename__ = "student_activity_log"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    type = Column(String(64), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    payload_json = Column(JSON, nullable=True)

    student = relationship("Student")
    creator = relationship("User")


class InvoiceStatus(str, enum.Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    abonement_id = Column(Integer, ForeignKey("abonements.id"), nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String, default="RUB", nullable=False)
    status = Column(
        SQLEnum(InvoiceStatus, name="invoicestatus", values_callable=_enum_values),
        default=InvoiceStatus.DRAFT,
        nullable=False,
        index=True,
    )
    email_to = Column(String, nullable=True)
    link = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    sent_at = Column(DateTime(timezone=True), nullable=True)
    paid_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    lead = relationship("Lead", back_populates="invoices")
    abonement = relationship("Abonement")


class EventStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class EventRegistrationStatus(str, enum.Enum):
    REGISTERED = "registered"
    CANCELLED = "cancelled"


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    starts_at = Column(DateTime(timezone=True), nullable=False, index=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    location = Column(String, nullable=True)
    capacity = Column(Integer, nullable=True)
    status = Column(
        SQLEnum(EventStatus, name="eventstatus", values_callable=_enum_values),
        default=EventStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    registrations = relationship("EventRegistration", back_populates="event", cascade="all, delete-orphan")
    creator = relationship("User")


class EventRegistration(Base):
    __tablename__ = "event_registrations"
    __table_args__ = (
        UniqueConstraint("event_id", "lead_id", name="uq_event_lead_registration"),
    )

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(
        SQLEnum(EventRegistrationStatus, name="eventregistrationstatus", values_callable=_enum_values),
        default=EventRegistrationStatus.REGISTERED,
        nullable=False,
        index=True,
    )
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    event = relationship("Event", back_populates="registrations")
    lead = relationship("Lead")
    owner = relationship("User")


class Group(Base):
    __tablename__ = "groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    direction = Column(String, nullable=True, index=True)  # first_step, specialist, expert, backend, frontend, oge, ege
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(_GroupStatusType(), default=GroupStatus.ACTIVE)
    # Продолжительность одного занятия группы в минутах; используется для расчёта списания
    # с лимита «8 занятий» (BASE_HOURS в trainer_lessons.py): часы = duration_minutes / 60.
    duration_minutes = Column(Integer, default=60, nullable=False, server_default="60")
    # Ставка за доп. юнит (сверх 8), когда extra_policy=paid; если NULL — берём price/8
    extra_rate_per_unit = Column(Float, nullable=True)
    # Переопределение ставки тренера конкретно для этой группы (за урок/за час);
    # если NULL — используется ставка тренера (User.trainer_rate / trainer_rate_per_hour).
    trainer_rate = Column(Float, nullable=True)
    trainer_rate_per_hour = Column(Float, nullable=True)
    # С какой даты группа считается работающей — уроки нельзя создавать раньше этой даты
    start_date = Column(Date, nullable=True)
    # group = групповой (лимит 8 занятий/юнитов), individual = индивидуальный (без лимита 8)
    lesson_format = Column(String(16), nullable=False, default="group", server_default="group")
    online_url = Column(String(1024), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    trainer = relationship("User", back_populates="trainer_groups", foreign_keys=[trainer_id])
    group_students = relationship("GroupStudent", back_populates="group")
    # ╨г╨┤╨╛╨▒╨╜╨░╤П╤Б╨▓╤П╨╖╤М"╨╝╨╜╨╛╨│╨╕╨╡╨║╨╛╨╝╨╜╨╛╨│╨╕╨╝" ╨┤╨╗╤П╤Б╨╡╤А╨╕╨░╨╗╨╕╨╖╨░╤Ж╨╕╨╕╨▓
    students = relationship("Student", secondary="group_students", viewonly=True)
    group_programs = relationship("GroupProgram", back_populates="group")
    group_schedules = relationship("GroupSchedule", back_populates="group", cascade="all, delete-orphan")
    lesson_attendances = relationship("LessonAttendance", back_populates="group", cascade="all, delete-orphan")
    # ╨г╨┤╨╛╨▒╨╜╨░╤П╤Б╨▓╤П╨╖╤М╨┤╨╗╤П╤Б╨╡╤А╨╕╨░╨╗╨╕╨╖╨░╤Ж╨╕╨╕╨╜╨░╨╖╨╜╨░╤З╨╡╨╜╨╜╤Л╤Е╨┐╤А╨╛╨│╤А╨░╨╝╨╝╨│╤А╤Г╨┐╨┐╤Л
    lesson_cancellations = relationship("LessonCancellation", back_populates="group", cascade="all, delete-orphan")
    lesson_trainer_overrides = relationship("LessonTrainerOverride", back_populates="group", cascade="all, delete-orphan")
    lesson_slot_extra_policies = relationship("LessonSlotExtraPolicy", back_populates="group", cascade="all, delete-orphan")
    group_lesson_slots = relationship("GroupLessonSlot", back_populates="group", cascade="all, delete-orphan")
    programs = relationship("Program", secondary="group_programs", viewonly=True)
    messenger_links = relationship("GroupMessengerLink", back_populates="group", cascade="all, delete-orphan")


class GroupTrainerRateHistory(Base):
    """Снапшот ставки группы на дату изменения — чтобы смена ставки не меняла задним
    числом уже посчитанные периоды. Расчёт за конкретный урок берёт последнюю запись
    с effective_from <= дата урока.

    trainer_id=NULL — ставка группы по умолчанию (основной тренер). Конкретный
    trainer_id — персональное переопределение для тренера, подменяющего в этой
    группе; не зависит от ставки основного и других подменяющих."""
    __tablename__ = "group_trainer_rate_history"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    rate_per_lesson = Column(Float, nullable=True)
    rate_per_hour = Column(Float, nullable=True)
    effective_from = Column(Date, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("Group")
    trainer = relationship("User")


class GroupStudent(Base):
    __tablename__ = "group_students"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    left_at = Column(DateTime(timezone=True), nullable=True)  # когда ученик вышел из группы; NULL = ещё в группе
    # Индивидуальная длительность занятия ученика в минутах; NULL = использовать group.duration_minutes
    custom_duration_minutes = Column(Integer, nullable=True)

    # Relationships
    group = relationship("Group", back_populates="group_students")
    student = relationship("Student", back_populates="group_students")
    restricted_schedules = relationship("GroupStudentSchedule", back_populates="group_student", cascade="all, delete-orphan")

    @property
    def schedule_ids(self) -> list:
        """ID слотов group_schedules, на которые ограничен ученик; [] = ходит на все слоты группы."""
        return [rs.group_schedule_id for rs in self.restricted_schedules]


class GroupSchedule(Base):
    """╨а╨░╤Б╨┐╨╕╤Б╨░╨╜╨╕╨╡╨╖╨░╨╜╤П╤В╨╕╨╣╨│╤А╤Г╨┐╨┐╤Л╨┤╨╡╨╜╤М╨╜╨╡╨┤╨╡╨╗╨╕╨╕╨▓╤А╨╡╨╝╤П╨Я╨╜╨Т╤Б"""
    __tablename__ = "group_schedules"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    day_of_week = Column(Integer, nullable=False)  # 0=Monday, 6=Sunday
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("Group", back_populates="group_schedules")


class GroupStudentSchedule(Base):
    """Ограничение ученика в группе конкретными слотами расписания (когда ученик ходит
    не на все дни группы, например 1 раз в неделю в группе, которая занимается 2 раза).
    Отсутствие записей для group_student_id = ученик ходит на все слоты группы (как раньше)."""
    __tablename__ = "group_student_schedules"
    __table_args__ = (UniqueConstraint("group_student_id", "group_schedule_id", name="uq_group_student_schedule"),)

    id = Column(Integer, primary_key=True, index=True)
    group_student_id = Column(Integer, ForeignKey("group_students.id", ondelete="CASCADE"), nullable=False, index=True)
    group_schedule_id = Column(Integer, ForeignKey("group_schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group_student = relationship("GroupStudent", back_populates="restricted_schedules")
    group_schedule = relationship("GroupSchedule")


# --- Проекты (канбан для admin/owner/sales): родители или ученики по этапам воронки ---
class Project(Base):
    """Проект: название, даты, описание; тип — родители или ученики; этапы (колонки канбана)."""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    description = Column(Text, nullable=True)
    entity_type = Column(String, nullable=False, index=True)  # "parent" | "student"
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    archived = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    created_by = relationship("User", foreign_keys=[created_by_id])
    stages = relationship("ProjectStage", back_populates="project", order_by="ProjectStage.position", cascade="all, delete-orphan")
    cards = relationship("ProjectCard", back_populates="project", cascade="all, delete-orphan")


class ProjectStage(Base):
    """Этап воронки (колонка канбана): название и порядок."""
    __tablename__ = "project_stages"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    position = Column(Integer, default=0, nullable=False)

    project = relationship("Project", back_populates="stages")
    cards = relationship("ProjectCard", back_populates="stage", cascade="all, delete-orphan", order_by="ProjectCard.position")


class ProjectCard(Base):
    """Карточка в канбане: привязка к родителю (user) или ученику (student)."""
    __tablename__ = "project_cards"
    __table_args__ = (UniqueConstraint("project_id", "entity_type", "entity_id", name="uq_project_card_entity"),)

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_id = Column(Integer, ForeignKey("project_stages.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String, nullable=False, index=True)  # "parent" | "student"
    entity_id = Column(Integer, nullable=False, index=True)  # user.id для parent, student.id для student
    position = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("Project", back_populates="cards")
    stage = relationship("ProjectStage", back_populates="cards")


class LessonAttendance(Base):
    """╨Я╨╛╤Б╨╡╤Й╨░╨╡╨╝╨╛╤Б╤В╤М╨║╤В╨╛╨▒╤Л╨╗╨╜╨░╨╖╨░╨╜╤П╤В╨╕╨╕╨│╤А╤Г╨┐╨┐╨░╨┤╨░╤В╨░"""
    __tablename__ = "lesson_attendance"
    # Одна запись на ученика в конкретном слоте: два урока группы в один день допустимы, если у них разное время.
    __table_args__ = (
        UniqueConstraint(
            "group_id", "lesson_date", "student_id", "lesson_start_time", "lesson_end_time",
            name="uq_lesson_attendance_group_date_student_slot",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    # Фактический тренер, который вёл занятие (для истории и расчётов).
    # Может отличаться от current group.trainer_id, если были подмены или смена тренера в середине месяца.
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    attended = Column(Boolean, default=True, nullable=False)
    late = Column(Boolean, default=False, nullable=False)  # опоздает / в пути
    call_result = Column(String(32), nullable=True)  # contacted | no_answer | cancelled | technical | messenger
    call_result_at = Column(DateTime(timezone=True), nullable=True)
    absence_reason = Column(String(64), nullable=True)  # was / not_was / sick / olympiad / event / other (ТЗ п.3.1)
    absence_comment = Column(Text, nullable=True)
    lesson_start_time = Column(Time, nullable=True)  # при переносе с изменением времени
    lesson_end_time = Column(Time, nullable=True)
    # Лимит 8 часов: сколько часов-эквивалентов списано как base (в пакете) и как extra (сверх пакета).
    # Дробные значения (напр. 1.5) — если длительность занятия не кратна часу.
    base_units_applied = Column(Float, nullable=True)
    extra_units_applied = Column(Float, nullable=True)
    # Урок-отработка, физически проведённый в другой группе/дате ради уже
    # зачтённого через неё пропуска (см. credit_makeup_for_absence) — не
    # учитывается в «Количество посещений», чтобы не задваивать урок.
    excluded_from_attendance_stats = Column(Boolean, default=False, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("Group", back_populates="lesson_attendances")
    student = relationship("Student", back_populates="lesson_attendances")
    trainer = relationship("User", foreign_keys=[trainer_id])


class TrainerLessonReview(Base):
    """Итог занятия, который тренер заполняет вручную по каждому ученику."""
    __tablename__ = "trainer_lesson_reviews"
    __table_args__ = (
        UniqueConstraint(
            "group_id", "lesson_date", "student_id", "start_time", "end_time",
            name="uq_trainer_lesson_review_slot_student",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    topic = Column(String(255), nullable=False)
    summary = Column(Text, nullable=True)
    grade = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LessonCancellation(Base):
    """Отмена или перенос занятия: слот (группа, дата, время) не показывается на странице Уроки."""
    __tablename__ = "lesson_cancellations"
    __table_args__ = (
        UniqueConstraint("group_id", "lesson_date", "start_time", "end_time", name="uq_lesson_cancellation_group_date_time"),
    )
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    # Целевая дата/время, если урок был перенесён (move_lesson).
    moved_to_date = Column(Date, nullable=True, index=True)
    moved_to_start_time = Column(Time, nullable=True)
    moved_to_end_time = Column(Time, nullable=True)

    group = relationship("Group", back_populates="lesson_cancellations")


class LessonTrainerOverride(Base):
    """Подмена преподавателя на конкретный урок (группа, дата, время)."""
    __tablename__ = "lesson_trainer_overrides"
    __table_args__ = (
        UniqueConstraint("group_id", "lesson_date", "start_time", "end_time", name="uq_lesson_trainer_override_group_date_time"),
    )
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    group = relationship("Group", back_populates="lesson_trainer_overrides")
    trainer = relationship("User", foreign_keys=[trainer_id])


class LessonSlotExtraPolicy(Base):
    """Режим доп. занятий (сверх 8) для слота: free (бесплатно) или paid (списание). Owner/admin/sales."""
    __tablename__ = "lesson_slot_extra_policy"
    __table_args__ = (
        UniqueConstraint("group_id", "lesson_date", "start_time", "end_time", name="uq_lesson_slot_extra_policy_slot"),
    )
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    extra_policy = Column(String(16), nullable=False, default="free", server_default="free")  # free | paid
    extra_rate_per_unit = Column(Float, nullable=True)  # если NULL — из группы или price/8

    group = relationship("Group", back_populates="lesson_slot_extra_policies")


class GroupLessonSlot(Base):
    """Разовый урок группы на конкретную дату и время (вне GroupSchedule).

    Сам по себе не создаёт посещаемость: состав учеников — активные ученики группы,
    LessonAttendance появляется только при сохранении посещаемости по слоту.
    Отмена/перенос/подмена тренера хранятся как для регулярных слотов (LessonCancellation,
    LessonTrainerOverride), поэтому отдельного статуса здесь нет.
    """
    __tablename__ = "group_lesson_slots"
    __table_args__ = (
        UniqueConstraint("group_id", "lesson_date", "start_time", "end_time", name="uq_group_lesson_slot"),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("Group", back_populates="group_lesson_slots")


class LessonRosterExclusion(Base):
    """Ученик, удалённый из конкретного урока (группа, дата, время).

    Состав слота = активные ученики группы минус эти исключения. Без записи здесь удалённый
    ученик снова появился бы в составе, потому что состав больше не выводится из посещаемости."""
    __tablename__ = "lesson_roster_exclusions"
    __table_args__ = (
        UniqueConstraint(
            "group_id", "lesson_date", "start_time", "end_time", "student_id",
            name="uq_lesson_roster_exclusion",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TrainerPeriodBonus(Base):
    """Премия тренеру за период для страницы «Расчёты». Owner."""
    __tablename__ = "trainer_period_bonuses"
    __table_args__ = (UniqueConstraint("trainer_id", "period", name="uq_trainer_period_bonus"),)

    id = Column(Integer, primary_key=True, index=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    period = Column(String(32), nullable=False, index=True)  # YYYY-MM or YYYY-MM-DD_YYYY-MM-DD
    bonus = Column(Float, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trainer = relationship("User", foreign_keys=[trainer_id])


class TrainerPayout(Base):
    """Табель выплаты тренеру за период: уроки/часы, ставки, премия, итог. Owner."""
    __tablename__ = "trainer_payouts"
    __table_args__ = (UniqueConstraint("trainer_id", "period", name="uq_trainer_payout_period"),)

    id = Column(Integer, primary_key=True, index=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    period = Column(String(32), nullable=False, index=True)  # YYYY-MM or YYYY-MM-DD_YYYY-MM-DD
    lessons_count = Column(Integer, nullable=False, default=0)
    hours_count = Column(Float, nullable=False, default=0)
    rate_per_lesson = Column(Float, nullable=True)
    rate_per_hour = Column(Float, nullable=True)
    base_payment = Column(Float, nullable=False, default=0)
    bonus = Column(Float, nullable=False, default=0)
    total = Column(Float, nullable=False, default=0)
    finance_transaction_id = Column(
        Integer, ForeignKey("finance_transactions.id", ondelete="SET NULL"), nullable=True
    )
    paid_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trainer = relationship("User", foreign_keys=[trainer_id])
    finance_transaction = relationship("FinanceTransaction", foreign_keys=[finance_transaction_id])


class CustomLessonType(str, enum.Enum):
    MAKEUP = "makeup"          # Отработка
    PAID_EXTRA = "paid_extra"  # Дополнительное платное
    FREE_TRIAL = "free_trial"  # Бесплатное / пробное


class CustomLesson(Base):
    """Ручной урок без группы (отработка / доп.урок / пробное занятие)."""
    __tablename__ = "custom_lessons"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    lesson_type = Column(
        SQLEnum(CustomLessonType, name="customlessontype", values_callable=_enum_values),
        default=CustomLessonType.MAKEUP,
        nullable=False,
        index=True,
    )
    comment = Column(Text, nullable=True)
    online_url = Column(String(1024), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    trainer = relationship("User", foreign_keys=[trainer_id])
    created_by = relationship("User", foreign_keys=[created_by_id])


class CustomLessonStudent(Base):
    """Участник ручного урока + настройки отработки / посещаемости."""
    __tablename__ = "custom_lesson_students"

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("custom_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    planned_absence_id = Column(Integer, ForeignKey("absence_follow_ups.id"), nullable=True, index=True)
    attended = Column(Boolean, default=False, nullable=False)
    absence_reason = Column(String(64), nullable=True)
    absence_comment = Column(Text, nullable=True)

    lesson = relationship("CustomLesson", backref="students")
    student = relationship("Student")
    planned_absence = relationship("AbsenceFollowUp", foreign_keys=[planned_absence_id])


class AbsenceFollowUpStage(str, enum.Enum):
    MISSED = "missed"           # Пропустил
    ASSIGNED = "assigned"       # Назначили отработку
    LINK_SENT = "link_sent"     # Отправили ссылку на отработку
    MADE_UP = "made_up"         # Отработал
    MISSED_MAKEUP = "missed_makeup"  # Пропустил отработку


class AbsenceFollowUp(Base):
    """Пропуск занятия: воронка для sales — Пропустил → Назначили → Отработал → Пропустил отработку."""
    __tablename__ = "absence_follow_ups"

    id = Column(Integer, primary_key=True, index=True)
    lesson_attendance_id = Column(Integer, ForeignKey("lesson_attendance.id"), nullable=False, unique=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    stage = Column(String, nullable=False, index=True, server_default="missed")  # missed / assigned / made_up / missed_makeup
    makeup_group_id = Column(Integer, ForeignKey("groups.id"), nullable=True, index=True)
    makeup_custom_lesson_id = Column(Integer, ForeignKey("custom_lessons.id"), nullable=True, index=True)
    makeup_lesson_date = Column(Date, nullable=True)
    absence_reason = Column(String(64), nullable=True)
    absence_comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    lesson_attendance = relationship("LessonAttendance")
    student = relationship("Student")
    group = relationship("Group", foreign_keys=[group_id])
    makeup_group = relationship("Group", foreign_keys=[makeup_group_id])
    makeup_custom_lesson = relationship("CustomLesson", foreign_keys=[makeup_custom_lesson_id])


class StudentFreeze(Base):
    """Заморозка абонемента по запросу родителя. Только owner ставит/снимает (ТЗ п.7)."""
    __tablename__ = "student_freezes"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    freeze_start = Column(Date, nullable=False)
    freeze_end = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student", backref="freezes")


class ProgramMakeupCompatibility(Base):
    """Матрица совместимости программ для отработок (ТЗ п.5.3). Конфигурируемо без переписывания кода."""
    __tablename__ = "program_makeup_compatibility"
    __table_args__ = (UniqueConstraint("source_program_id", "target_program_id", name="uq_makeup_compat_source_target"),)

    id = Column(Integer, primary_key=True, index=True)
    source_program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True)
    target_program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)

    source_program = relationship("Program", foreign_keys=[source_program_id])
    target_program = relationship("Program", foreign_keys=[target_program_id])


class Program(Base):
    __tablename__ = "programs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    version = Column(Integer, default=1)
    parent_program_id = Column(Integer, ForeignKey("programs.id"), nullable=True)
    # В PostgreSQL programs.status создан как native enum programstatus.
    # SQLEnum сохраняет корректный тип при создании программ из Codelab.
    status = Column(
        SQLEnum(ProgramStatus, name="programstatus", values_callable=_enum_values),
        default=ProgramStatus.ACTIVE,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    modules = relationship("Module", back_populates="program", cascade="all, delete-orphan")
    group_programs = relationship("GroupProgram", back_populates="program")
    student_programs = relationship("StudentProgram", back_populates="program")
    program_trainers = relationship("ProgramTrainer", back_populates="program")


class Module(Base):
    __tablename__ = "modules"

    id = Column(Integer, primary_key=True, index=True)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    name = Column(String, nullable=False)
    order = Column(Integer, default=0)
    status = Column(_ProgramStatusType(), default=ProgramStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    program = relationship("Program", back_populates="modules")
    topics = relationship("Topic", back_populates="module", cascade="all, delete-orphan")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    module_id = Column(Integer, ForeignKey("modules.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    project = Column(Text, nullable=True)  # Проект: что делаем в рамках темы
    final_result = Column(Text, nullable=True)  # ╨Ш╤В╨╛╨│╤В╨╡╨╝╤Л╨┤╨╗╤П╤Г╤З╨╡╨╜╨╕╨║╨░
    order = Column(Integer, default=0)
    status = Column(_TopicStatusType(), default=TopicStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    module = relationship("Module", back_populates="topics")
    grades = relationship("Grade", back_populates="topic")


class ProgramTrainer(Base):
    __tablename__ = "program_trainers"

    id = Column(Integer, primary_key=True, index=True)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    program = relationship("Program", back_populates="program_trainers")
    trainer = relationship("User", back_populates="program_trainers")


class GroupProgram(Base):
    __tablename__ = "group_programs"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    group = relationship("Group", back_populates="group_programs")
    program = relationship("Program", back_populates="group_programs")


class StudentProgram(Base):
    __tablename__ = "student_programs"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    program_id = Column(Integer, ForeignKey("programs.id"), nullable=False)
    status = Column(
        _StudentProgramLinkStatusType(),
        default=StudentProgramLinkStatus.ACTIVE,
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    student = relationship("Student", back_populates="student_programs")
    program = relationship("Program", back_populates="student_programs")


class Grade(Base):
    __tablename__ = "grades"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    grade = Column(Float, nullable=False)
    comment = Column(Text, nullable=True)
    date = Column(DateTime(timezone=True), nullable=False, default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    student = relationship("Student", back_populates="grades")
    topic = relationship("Topic", back_populates="grades")
    trainer = relationship("User", back_populates="grades")


class SubmissionReviewLog(Base):
    """Журнал решений тренера по работам учеников, присланным через внешние
    учебные системы (Codelab и т.п.). Сами присланные решения (код/файлы/ответ)
    хранятся во внешнем сервисе — здесь фиксируется только наша история проверки
    (кто, когда, какое решение принял, с каким комментарием), поскольку внешний
    сервис не гарантирует сохранение истории версий на своей стороне. Не путать с
    копией работы ученика — это журнал review-событий, не хранилище контента."""

    __tablename__ = "submission_review_logs"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(32), nullable=False, index=True)  # codelab | pixelforge | technolab
    external_submission_id = Column(String(128), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="SET NULL"), nullable=True, index=True)
    trainer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    decision = Column(String(32), nullable=False)  # accepted | needs_revision
    comment = Column(Text, nullable=True)
    attempt_number = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    student = relationship("Student", foreign_keys=[student_id])
    group = relationship("Group", foreign_keys=[group_id])
    trainer = relationship("User", foreign_keys=[trainer_id])


class Characteristic(Base):
    __tablename__ = "characteristics"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    month = Column(Integer, nullable=False)  # 1-12
    year = Column(Integer, nullable=False)
    data = Column(JSON, nullable=False)  # ╨Ф╨╕╨╜╨░╨╝╨╕╤З╨╡╤Б╨║╨╕╨╡╨┐╨╛╨╗╤П╤Д╨╛╤А╨╝╤Л
    status = Column(_CharacteristicStatusType(), default=CharacteristicStatus.DRAFT)
    admin_comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    published_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    student = relationship("Student", back_populates="characteristics")
    trainer = relationship("User", back_populates="characteristics")


class CharacteristicTemplate(Base):
    __tablename__ = "characteristic_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    fields = Column(JSON, nullable=False)  # ╨б╤Е╨╡╨╝╨░╨┐╨╛╨╗╨╡╨╣╤Д╨╛╤А╨╝╤Л
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ActionLog(Base):
    __tablename__ = "action_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action_type = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(Integer, nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User")


class MetricsSnapshot(Base):
    __tablename__ = "metrics_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    period_month = Column(Date, nullable=False, index=True)
    category = Column(String, nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("period_month", "category", name="uq_metrics_snapshot_period_category"),
    )


class AppSetting(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, index=True, nullable=False)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ParentQuestion(Base):
    __tablename__ = "parent_questions"

    id = Column(Integer, primary_key=True, index=True)
    parent_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    target_trainer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    topic = Column(String(255), nullable=True)
    message = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="new", server_default="new", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    parent_user = relationship("User", foreign_keys=[parent_user_id])
    student = relationship("Student", foreign_keys=[student_id])
    target_trainer = relationship("User", foreign_keys=[target_trainer_id])


class NpsResponse(Base):
    """Ответ родителя на опрос NPS («оцените от 0 до 10, порекомендуете ли нас»).
    Опрос показывается родителю не чаще раза в квартал — period_label вида
    "2026-Q3" используется для троттлинга (один ответ на родителя за квартал)."""

    __tablename__ = "nps_responses"
    __table_args__ = (
        UniqueConstraint("parent_id", "period_label", name="uq_nps_response_parent_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    period_label = Column(String(16), nullable=False, index=True)
    score = Column(Integer, nullable=False)  # 0..10
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    parent = relationship("User", foreign_keys=[parent_id])


# B2B Schools pipeline (conveyor stages for owner)
class B2BSchoolPipelineStage(str, enum.Enum):
    NEW = "new"
    FIND_CONTACTS = "find_contacts"
    FIRST_CONTACT = "first_contact"
    CONTACT_FOUND = "contact_found"
    LETTER_SENT = "letter_sent"
    MEETING_SCHEDULED = "meeting_scheduled"
    AGREEMENT = "agreement"
    MEETING_HELD = "meeting_held"
    PERMISSION_RECEIVED = "permission_received"
    EVENT_SCHEDULED = "event_scheduled"
    WALKTHROUGH_SCHEDULED = "walkthrough_scheduled"
    EVENT_DONE = "event_done"
    WALKTHROUGH_DONE = "walkthrough_done"
    LEADS_RECEIVED = "leads_received"
    THANK_YOU = "thank_you"
    SUPPORT_LETTER_REQUESTED = "support_letter_requested"
    SUPPORT_LETTER_RECEIVED = "support_letter_received"
    PARTNERS = "partners"
    REJECTED = "rejected"


class B2BSchoolFriendshipDegree(str, enum.Enum):
    UNKNOWN = "unknown"           # ╨╜╨╡╨╖╨╜╨░╨╡╨╝╨┤╤А╤Г╨│╨┤╤А╤Г╨│╨░
    INDIRECT = "indirect"         # ╨╖╨╜╨░╨╡╨╝╨║╨╛╤Б╨▓╨╡╨╜╨╜╨╛
    FRIENDS = "friends"           # ╨┤╤А╤Г╨╢╨╕╨╝
    ENEMIES = "enemies"           # ╨▓╤А╨░╨│╨╕


class B2BSchool(Base):
    __tablename__ = "b2b_schools"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    director = Column(String, nullable=True)
    email = Column(String, nullable=True, index=True)
    website = Column(String, nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String, nullable=True, index=True)
    district = Column(String(256), nullable=True)
    student_count = Column(Integer, nullable=True)
    friendship_degree = Column(String(32), nullable=True, index=True)  # B2BSchoolFriendshipDegree.value
    pipeline_stage = Column(
        String(32),
        nullable=False,
        default=B2BSchoolPipelineStage.NEW.value,
        index=True,
    )
    next_step = Column(Text, nullable=True)
    next_step_date = Column(Date, nullable=True, index=True)
    manager_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    source = Column(String(256), nullable=True)
    priority = Column(String(64), nullable=True)
    phone_school = Column(String(64), nullable=True)
    preference = Column(String(32), nullable=True)  # online, offline, any
    support_letter_status = Column(String(32), nullable=True)  # not_needed, requested, received, archive
    partnership = Column(JSON, nullable=True)  # checklist: {invited, agreement_sent, signed_school, signed_both, originals_received, icon_on_site, active_partner}
    comment = Column(Text, nullable=True)
    custom_fields = Column(JSON, nullable=True)
    event_dates = Column(JSON, nullable=True)
    meeting_scheduled_at = Column(DateTime(timezone=True), nullable=True)
    meeting_outcomes = Column(Text, nullable=True)
    walkthrough_scheduled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    manager = relationship("User", foreign_keys=[manager_id])
    leads = relationship("Lead", back_populates="b2b_school", foreign_keys="Lead.b2b_school_id")
    school_contacts = relationship("B2BSchoolContact", back_populates="school", cascade="all, delete-orphan")
    interactions = relationship("B2BSchoolInteraction", back_populates="school", cascade="all, delete-orphan")
    school_events = relationship("B2BSchoolEvent", back_populates="school", cascade="all, delete-orphan")
    school_campaigns = relationship("SchoolCampaign", back_populates="school", cascade="all, delete-orphan")
    documents = relationship("B2BDocument", back_populates="school", cascade="all, delete-orphan", order_by="B2BDocument.created_at.desc()")


class B2BSchoolInteractionType(str, enum.Enum):
    CALL = "call"
    LETTER = "letter"
    MEETING = "meeting"


class B2BSchoolInteraction(Base):
    __tablename__ = "b2b_school_interactions"

    id = Column(Integer, primary_key=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id"), nullable=False, index=True)
    type = Column(String(32), nullable=False)
    happened_at = Column(DateTime(timezone=True), nullable=False)
    summary = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    school = relationship("B2BSchool", back_populates="interactions")
    created_by = relationship("User", foreign_keys=[created_by_id])


class B2BSchoolEvent(Base):
    __tablename__ = "b2b_school_events"

    id = Column(Integer, primary_key=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id"), nullable=False, index=True)
    format = Column(String(32), nullable=False)  # offline, online, hybrid
    online_type = Column(String(32), nullable=True)  # webinar, olympiad, open_doors
    event_dates = Column(JSON, nullable=True)  # list of date strings
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    school = relationship("B2BSchool", back_populates="school_events")
    leads = relationship("Lead", back_populates="b2b_event", foreign_keys="Lead.b2b_event_id")


class B2BSchoolContact(Base):
    __tablename__ = "b2b_school_contacts"

    id = Column(Integer, primary_key=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id"), nullable=False, index=True)
    full_name = Column(String, nullable=False)
    position = Column(String, nullable=True)
    phone = Column(String, nullable=False)
    phone_extra = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    school = relationship("B2BSchool", back_populates="school_contacts")


class B2BDocument(Base):
    """Документы, прикреплённые к B2B-школе (соглашения, логотипы, письма поддержки)."""
    __tablename__ = "b2b_documents"

    id = Column(Integer, primary_key=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id"), nullable=False, index=True)
    # agreement / logo / support_letter / other
    type = Column(String(32), nullable=False)
    file_name = Column(String(256), nullable=False)
    # base64 data URL (data:<mime>;base64,<data>)
    file_data = Column(Text, nullable=False)
    file_size_kb = Column(Integer, nullable=True)
    mime_type = Column(String(128), nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    school = relationship("B2BSchool", back_populates="documents")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class B2BProject(Base):
    __tablename__ = "b2b_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    location = Column(String, nullable=True)
    main_city = Column(String, nullable=True, index=True)
    cities = Column(JSON, nullable=True)  # ╤Б╨┐╨╕╤Б╨╛╨║╨│╨╛╤А╨╛╨┤╨╛╨▓╨║╨╛╤В╨╛╤А╤Л╨╡╨▓╤Е╨╛╨┤╤П╤В╨▓╨┐╤А╨╛╨╡╨║╤В
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    archived = Column(Boolean, nullable=False, default=False, server_default="false", index=True)


# ╨Т╨╛╤А╨╛╨╜╨║╨╕╨┤╨╗╤П╤А╨╛╨╗╨╕╤В╨╕╨┐╤Л╨╕╤Н╤В╨░╨┐╤Л╨╖╨░╨┤╨░╨╜╤Л╨▓╨║╨╛╨┤╨╡
class CampaignDictionaryItem(Base):
    __tablename__ = "campaign_dictionary_items"
    __table_args__ = (
        UniqueConstraint("category", "value", name="uq_campaign_dictionary_category_value"),
    )

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(32), nullable=False, index=True)
    value = Column(String(64), nullable=False)
    label = Column(String(256), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, server_default="true", index=True)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Campaign(Base):
    __tablename__ = "campaigns"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(512), nullable=False)
    type = Column(String(32), nullable=False, index=True)
    format = Column(String(32), nullable=False)
    city = Column(String(256), nullable=True, index=True)
    region = Column(String(256), nullable=True)
    date_from = Column(Date, nullable=True)
    date_to = Column(Date, nullable=True)
    responsible_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(32), nullable=False, server_default="draft", index=True)
    mode = Column(String(32), nullable=False, server_default="city")
    is_game_jam = Column(Boolean, nullable=False, server_default="false", default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    responsible = relationship("User", foreign_keys=[responsible_id])
    school_campaigns = relationship("SchoolCampaign", back_populates="campaign", cascade="all, delete-orphan")
    campaign_events = relationship("CampaignEvent", back_populates="campaign", cascade="all, delete-orphan")
    stages = relationship(
        "CampaignStage",
        back_populates="campaign",
        cascade="all, delete-orphan",
        order_by="CampaignStage.position",
    )


class CampaignStage(Base):
    """Произвольный этап воронки кампании (заменяет хардкод стадий)."""

    __tablename__ = "campaign_stages"
    __table_args__ = (
        UniqueConstraint("campaign_id", "key", name="uq_campaign_stages_campaign_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(64), nullable=False)
    label = Column(String(256), nullable=False)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    is_terminal = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    campaign = relationship("Campaign", back_populates="stages")


class SchoolCampaign(Base):
    __tablename__ = "school_campaigns"
    id = Column(Integer, primary_key=True, index=True)
    b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    stage = Column(String(64), nullable=False, server_default="not_contacted", index=True)
    support_letter_status = Column(String(32), nullable=True)
    thank_you_sent = Column(Boolean, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    __table_args__ = (UniqueConstraint("b2b_school_id", "campaign_id", name="uq_school_campaigns_school_campaign"),)
    school = relationship("B2BSchool", back_populates="school_campaigns")
    campaign = relationship("Campaign", back_populates="school_campaigns")
    school_campaign_events = relationship("SchoolCampaignEvent", back_populates="school_campaign", cascade="all, delete-orphan")
    logs = relationship("SchoolCampaignLog", back_populates="school_campaign", cascade="all, delete-orphan", order_by="SchoolCampaignLog.created_at.desc()")


class SchoolCampaignLog(Base):
    __tablename__ = "school_campaign_logs"
    id = Column(Integer, primary_key=True, index=True)
    school_campaign_id = Column(Integer, ForeignKey("school_campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(32), nullable=False, server_default="call")  # call | note | meeting | email
    result = Column(String(64), nullable=True)
    text = Column(Text, nullable=True)
    follow_up_at = Column(DateTime(timezone=True), nullable=True)
    broadcast_id = Column(Integer, ForeignKey("email_broadcasts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    school_campaign = relationship("SchoolCampaign", back_populates="logs")
    created_by = relationship("User", foreign_keys=[created_by_id])
    broadcast = relationship("EmailBroadcast", foreign_keys=[broadcast_id])


class CampaignEventStatus(str, enum.Enum):
    PLANNED = "planned"
    DONE = "done"
    CANCELED = "canceled"


class CampaignEvent(Base):
    __tablename__ = "campaign_events"
    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    event_date = Column(Date, nullable=False, index=True)
    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    trainer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    location = Column(String(512), nullable=True)
    city = Column(String(256), nullable=True)
    status = Column(String(32), nullable=False, server_default=CampaignEventStatus.PLANNED.value, index=True)
    notes = Column(Text, nullable=True)
    host_b2b_school_id = Column(Integer, ForeignKey("b2b_schools.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    campaign = relationship("Campaign", back_populates="campaign_events")
    school_campaign_events = relationship("SchoolCampaignEvent", back_populates="campaign_event", cascade="all, delete-orphan")
    jam_stages = relationship(
        "CampaignEventStage",
        back_populates="campaign_event",
        cascade="all, delete-orphan",
        order_by="CampaignEventStage.position",
    )
    host_school = relationship("B2BSchool", foreign_keys=[host_b2b_school_id])
    trainer = relationship("User", foreign_keys=[trainer_id])


class CampaignEventStage(Base):
    """Этап внутреннего канбана джема (Game Jam mode)."""

    __tablename__ = "campaign_event_stages"
    __table_args__ = (
        UniqueConstraint("campaign_event_id", "key", name="uq_campaign_event_stages_event_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    campaign_event_id = Column(Integer, ForeignKey("campaign_events.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(64), nullable=False)
    label = Column(String(256), nullable=False)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    is_terminal = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    campaign_event = relationship("CampaignEvent", back_populates="jam_stages")


class InviteStatus(str, enum.Enum):
    NOT_INVITED = "not_invited"
    INVITED = "invited"
    AWAITING_REPLY = "awaiting_reply"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class ParticipationStatus(str, enum.Enum):
    NOT_PLANNED = "not_planned"
    PLANNED = "planned"
    CONFIRMED = "confirmed"
    PARTICIPATED = "participated"
    NO_SHOW = "no_show"
    DECLINED = "declined"


class HostStatus(str, enum.Enum):
    NOT_HOST = "not_host"
    HOST_PROPOSED = "host_proposed"
    HOST_CONFIRMED = "host_confirmed"
    HOSTED = "hosted"
    HOST_DECLINED = "host_declined"


class SchoolCampaignEvent(Base):
    __tablename__ = "school_campaign_events"
    id = Column(Integer, primary_key=True, index=True)
    campaign_event_id = Column(Integer, ForeignKey("campaign_events.id", ondelete="CASCADE"), nullable=False, index=True)
    school_campaign_id = Column(Integer, ForeignKey("school_campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    invite_status = Column(
        String(32), nullable=False, server_default=InviteStatus.NOT_INVITED.value, index=True
    )
    participation_status = Column(
        String(32), nullable=False, server_default=ParticipationStatus.NOT_PLANNED.value, index=True
    )
    participant_count = Column(Integer, nullable=True)
    host_status = Column(
        String(32), nullable=False, server_default=HostStatus.NOT_HOST.value, index=True
    )
    jam_stage = Column(String(64), nullable=True, index=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    __table_args__ = (
        UniqueConstraint("campaign_event_id", "school_campaign_id", name="uq_school_campaign_event_event_school"),
    )
    campaign_event = relationship("CampaignEvent", back_populates="school_campaign_events")
    school_campaign = relationship("SchoolCampaign", back_populates="school_campaign_events")


class TaskStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class TaskTemplate(Base):
    __tablename__ = "task_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(512), nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    repeat_enabled = Column(Boolean, nullable=False, server_default="false")
    repeat_frequency = Column(String(20), nullable=True)
    repeat_days = Column(JSON, nullable=True)
    repeat_end_type = Column(String(20), nullable=True)
    repeat_end_after_count = Column(Integer, nullable=True)
    repeat_end_until = Column(Date, nullable=True)

    subtasks = relationship("TaskTemplateSubtask", back_populates="template", cascade="all, delete-orphan")
    students = relationship("TaskTemplateStudent", back_populates="template", cascade="all, delete-orphan")


class TaskTemplateSubtask(Base):
    __tablename__ = "task_template_subtasks"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("task_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    text = Column(String(1024), nullable=False)
    order = Column(Integer, nullable=False, server_default="0")

    template = relationship("TaskTemplate", back_populates="subtasks")


class TaskTemplateStudent(Base):
    __tablename__ = "task_template_students"

    template_id = Column(Integer, ForeignKey("task_templates.id", ondelete="CASCADE"), primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)

    template = relationship("TaskTemplate", back_populates="students")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(512), nullable=False)
    description = Column(Text, nullable=True)
    template_id = Column(Integer, ForeignKey("task_templates.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(20), nullable=False, server_default="schools", index=True)  # schools | parents | leads
    status = Column(String(20), nullable=False, server_default="active", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    scheduled_for = Column(Date, nullable=True, index=True)  # дата показа в "Плане на сегодня"
    due_at = Column(DateTime(timezone=True), nullable=True, index=True)  # дедлайн (до 20:00 и т.д.)
    priority = Column(String(20), nullable=False, server_default="normal", index=True)  # low | normal | high
    pinned_today = Column(Boolean, nullable=False, server_default="false")  # вручную в плане на сегодня
    tags = Column(JSON, nullable=True)  # произвольные теги: makeup, payment, renewal, event_leads и т.п.
    task_kind = Column(String(64), nullable=True, index=True)  # payment_overdue и т.п.
    reminder_stage = Column(Integer, nullable=True)  # 1 | 2 для payment_overdue
    repeat_enabled = Column(Boolean, nullable=False, server_default="false")
    repeat_frequency = Column(String(20), nullable=True)
    repeat_days = Column(JSON, nullable=True)
    repeat_end_type = Column(String(20), nullable=True)
    repeat_end_after_count = Column(Integer, nullable=True)
    repeat_end_until = Column(Date, nullable=True)

    subtasks = relationship("TaskSubtask", back_populates="task", cascade="all, delete-orphan")
    students = relationship("TaskStudent", back_populates="task", cascade="all, delete-orphan")
    counters = relationship("TaskCounter", back_populates="task", cascade="all, delete-orphan")


class TaskSubtask(Base):
    __tablename__ = "task_subtasks"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    text = Column(String(1024), nullable=False)
    completed = Column(Boolean, nullable=False, server_default="false")
    order = Column(Integer, nullable=False, server_default="0")

    task = relationship("Task", back_populates="subtasks")


class TaskStudent(Base):
    __tablename__ = "task_students"

    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)

    task = relationship("Task", back_populates="students")


class TaskCounter(Base):
    __tablename__ = "task_counters"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    counter_key = Column(String(64), nullable=False)
    value = Column(Integer, nullable=False, server_default="0")

    task = relationship("Task", back_populates="counters")


# --- Owner workspace: projects, contacts, tasks, communications ---
class OwnerWorkspaceProject(Base):
    __tablename__ = "owner_workspace_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    # new | in_progress | on_review | completed | archived (legacy: active)
    status = Column(String(20), nullable=False, server_default="new", index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="SET NULL"), nullable=True, index=True)
    counterparty_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="SET NULL"), nullable=True, index=True)
    start_at = Column(DateTime(timezone=True), nullable=True)
    deadline_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    archived_at = Column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", foreign_keys=[owner_id])
    parent_project = relationship("OwnerWorkspaceProject", remote_side=[id], backref="subprojects")
    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[counterparty_id])
    documents = relationship("OwnerWorkspaceProjectDocument", back_populates="project", cascade="all, delete-orphan")


class OwnerWorkspaceProjectParticipant(Base):
    __tablename__ = "owner_workspace_project_participants"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_owner_workspace_project_participant"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # member | manager — менеджер может вести состав (кроме других менеджеров)
    role = Column(String(32), nullable=False, server_default="member")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("OwnerWorkspaceProject")
    user = relationship("User")


class OwnerWorkspaceCounterparty(Base):
    """Контрагент — юридическое лицо / ИП / физлицо как бизнес-субъект."""
    __tablename__ = "owner_workspace_counterparties"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(String(32), nullable=False, server_default="company")
    full_name = Column(String(255), nullable=False, index=True)
    phone = Column(String(64), nullable=True, index=True)
    email = Column(String(255), nullable=True, index=True)
    company = Column(String(255), nullable=True, index=True)
    position = Column(String(255), nullable=True)
    tags = Column(JSON, nullable=True)
    comment = Column(Text, nullable=True)
    source = Column(String(128), nullable=True)
    custom_fields = Column(JSON, nullable=True)
    linked_persons = Column(JSON, nullable=True)
    # Роль контрагента: клиент | лид | партнер | поставщик
    counterparty_role = Column(String(64), nullable=True)
    # Реквизиты
    inn               = Column(String(20),  nullable=True)
    kpp               = Column(String(20),  nullable=True)   # только юрлица
    ogrn              = Column(String(20),  nullable=True)   # ОГРН / ОГРНИП
    legal_address     = Column(Text,        nullable=True)
    actual_address    = Column(Text,        nullable=True)
    website           = Column(String(255), nullable=True)
    industry          = Column(String(255), nullable=True)
    # Банковские реквизиты
    bank_account      = Column(String(64),  nullable=True)
    bank_corr_account = Column(String(64),  nullable=True)
    bank_bik          = Column(String(20),  nullable=True)
    bank_name         = Column(String(255), nullable=True)
    bank_currency     = Column(String(10),  nullable=True)
    is_archived = Column(Boolean, nullable=False, server_default="false", index=True)
    archived_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    projects = relationship("OwnerWorkspaceProject", foreign_keys="OwnerWorkspaceProject.counterparty_id", back_populates="counterparty")


class OwnerWorkspaceContact(Base):
    """Простой контакт — физическое лицо из таск-трекера."""
    __tablename__ = "owner_workspace_contacts"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(String(32), nullable=False, server_default="individual")
    full_name = Column(String(255), nullable=False, index=True)
    phone = Column(String(64), nullable=True, index=True)
    email = Column(String(255), nullable=True, index=True)
    company = Column(String(255), nullable=True, index=True)
    position = Column(String(255), nullable=True)
    tags = Column(JSON, nullable=True)
    comment = Column(Text, nullable=True)
    source = Column(String(128), nullable=True)
    custom_fields = Column(JSON, nullable=True)
    linked_persons = Column(JSON, nullable=True)
    counterparty_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="SET NULL"), nullable=True, index=True)
    city = Column(String(255), nullable=True)
    responsible_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(32), nullable=False, server_default="new", index=True)
    folder_id = Column(Integer, ForeignKey("owner_workspace_contact_folders.id", ondelete="SET NULL"), nullable=True, index=True)
    google_resource_name = Column(Text, nullable=True, unique=True)
    google_etag = Column(Text, nullable=True)
    google_synced_at = Column(DateTime(timezone=True), nullable=True)
    deleted_in_google = Column(Boolean, nullable=False, server_default="false")
    is_archived = Column(Boolean, nullable=False, server_default="false", index=True)
    archived_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[counterparty_id])
    responsible = relationship("User", foreign_keys=[responsible_id])
    folder = relationship("OwnerWorkspaceContactFolder", foreign_keys=[folder_id])


class OwnerWorkspaceContactFolder(Base):
    """Плоская папка/группа для ручной организации контактов (одна папка на контакт)."""
    __tablename__ = "owner_workspace_contact_folders"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    color = Column(String(32), nullable=True)
    sort_order = Column(Integer, nullable=False, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class OwnerUsefulLinkFolder(Base):
    __tablename__ = "owner_useful_link_folders"

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(Integer, ForeignKey("owner_useful_link_folders.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    parent = relationship("OwnerUsefulLinkFolder", remote_side=[id], backref="children")
    links = relationship("OwnerUsefulLink", back_populates="folder")


class OwnerUsefulLink(Base):
    __tablename__ = "owner_useful_links"

    id = Column(Integer, primary_key=True, index=True)
    folder_id = Column(Integer, ForeignKey("owner_useful_link_folders.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    url = Column(Text, nullable=False)
    tags = Column(JSON, nullable=False, default=list)
    sort_order = Column(Integer, nullable=False, default=0)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    folder = relationship("OwnerUsefulLinkFolder", back_populates="links")
    created_by = relationship("User")


class OwnerWorkspaceProjectContact(Base):
    """Связь проект ↔ простой контакт."""
    __tablename__ = "owner_workspace_project_contacts"
    __table_args__ = (
        UniqueConstraint("project_id", "contact_id", name="uq_owner_workspace_project_contact"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id = Column(Integer, ForeignKey("owner_workspace_contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("OwnerWorkspaceProject")
    contact = relationship("OwnerWorkspaceContact")


class OwnerWorkspaceProjectCounterparty(Base):
    """Связь проект ↔ контрагент."""
    __tablename__ = "owner_workspace_project_counterparties"
    __table_args__ = (
        UniqueConstraint("project_id", "counterparty_id", name="uq_owner_workspace_project_counterparty"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    counterparty_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("OwnerWorkspaceProject")
    counterparty = relationship("OwnerWorkspaceCounterparty")


class OwnerWorkspaceCounterpartyDocument(Base):
    __tablename__ = "owner_workspace_counterparty_documents"
    __table_args__ = (
        UniqueConstraint("counterparty_id", "category", name="uq_owner_workspace_counterparty_document_counterparty_category"),
    )

    id = Column(Integer, primary_key=True, index=True)
    counterparty_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    size_bytes = Column(Integer, nullable=False, server_default="0")
    data = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    counterparty = relationship("OwnerWorkspaceCounterparty")


class OwnerWorkspaceProjectDocumentFolder(Base):
    """Folders for project documents."""
    __tablename__ = "owner_workspace_project_document_folders"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id = Column(Integer, ForeignKey("owner_workspace_project_document_folders.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    project = relationship("OwnerWorkspaceProject")
    parent = relationship("OwnerWorkspaceProjectDocumentFolder", remote_side=[id], backref="children")
    created_by = relationship("User", foreign_keys=[created_by_id])


class OwnerWorkspaceProjectDocument(Base):
    """Документы, прикреплённые к проекту (бинарные данные в БД)."""
    __tablename__ = "owner_workspace_project_documents"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    folder_id = Column(Integer, ForeignKey("owner_workspace_project_document_folders.id", ondelete="SET NULL"), nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    size_bytes = Column(Integer, nullable=False, server_default="0")
    data = Column(LargeBinary, nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    project = relationship("OwnerWorkspaceProject", back_populates="documents")
    folder = relationship("OwnerWorkspaceProjectDocumentFolder")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class OwnerWorkspaceTask(Base):
    __tablename__ = "owner_workspace_tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(512), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, server_default="new", index=True)  # new | in_progress | waiting | completed | cancelled
    priority = Column(String(20), nullable=False, server_default="medium", index=True)  # low | medium | high | critical
    deadline_at = Column(DateTime(timezone=True), nullable=True, index=True)
    start_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True, index=True)
    assignee_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    creator_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="SET NULL"), nullable=True, index=True)
    contact_id = Column(Integer, ForeignKey("owner_workspace_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    counterparty_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="SET NULL"), nullable=True, index=True)
    tags = Column(JSON, nullable=True)
    checklist = Column(JSON, nullable=True)
    attachments = Column(JSON, nullable=True)
    previous_task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    # Периодичность
    repeat_enabled = Column(Boolean, nullable=False, server_default="false")
    repeat_frequency = Column(String(20), nullable=True)   # daily | weekly | monthly | custom
    repeat_interval = Column(Integer, nullable=True)       # каждые N единиц (дней/недель/месяцев)
    repeat_days = Column(JSON, nullable=True)              # [0..6] — дни недели для weekly
    repeat_end_type = Column(String(20), nullable=True)    # never | after_count | until_date
    repeat_end_after_count = Column(Integer, nullable=True)
    repeat_end_until = Column(DateTime(timezone=True), nullable=True)
    repeat_count = Column(Integer, nullable=False, server_default="0")  # сколько раз уже повторилась
    # Трудозатраты
    effort_hours = Column(Integer, nullable=True)
    effort_minutes = Column(Integer, nullable=True)
    # Напоминание
    reminder_at = Column(DateTime(timezone=True), nullable=True, index=True)  # когда отправить напоминание
    reminder_sent = Column(Boolean, nullable=False, server_default="false")   # уже отправлено
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    assignee = relationship("User", foreign_keys=[assignee_id])
    creator = relationship("User", foreign_keys=[creator_id])
    project = relationship("OwnerWorkspaceProject")
    contact = relationship("OwnerWorkspaceContact", foreign_keys=[contact_id])
    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[counterparty_id])
    previous_task = relationship("OwnerWorkspaceTask", remote_side=[id], backref="next_tasks")


class OwnerWorkspaceTaskTemplate(Base):
    """Шаблон задачи таск-трекера. Хранит предустановленные поля для быстрого создания задач."""
    __tablename__ = "owner_workspace_task_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(512), nullable=False)            # название шаблона
    description = Column(Text, nullable=True)             # описание задачи
    priority = Column(String(20), nullable=True)          # low | medium | high | critical
    tags = Column(JSON, nullable=True)                    # ["tag1", "tag2"]
    checklist = Column(JSON, nullable=True)               # [{"text": "...", "done": false}]
    effort_hours = Column(Integer, nullable=True)         # оценка трудозатрат (часы)
    effort_minutes = Column(Integer, nullable=True)       # оценка трудозатрат (минуты)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])


class OwnerWorkspaceTaskWatcher(Base):
    """Наблюдатель задачи — получает уведомления об обновлениях, но не является исполнителем."""
    __tablename__ = "owner_workspace_task_watchers"

    task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    task = relationship("OwnerWorkspaceTask", backref="watchers")
    user = relationship("User")


class OwnerWorkspaceTaskComment(Base):
    __tablename__ = "owner_workspace_task_comments"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    task = relationship("OwnerWorkspaceTask")
    author = relationship("User")


class OwnerWorkspaceMessage(Base):
    __tablename__ = "owner_workspace_messages"

    id = Column(Integer, primary_key=True, index=True)
    contact_id = Column(Integer, ForeignKey("owner_workspace_counterparties.id", ondelete="CASCADE"), nullable=False, index=True)
    external_chat_id = Column(String(128), nullable=True, index=True)
    external_message_id = Column(String(128), nullable=True, index=True)
    direction = Column(String(16), nullable=False, server_default="incoming", index=True)  # incoming | outgoing
    text = Column(Text, nullable=False)
    attachments = Column(JSON, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True, index=True)
    received_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[contact_id])


class OwnerWorkspaceTaskMessage(Base):
    __tablename__ = "owner_workspace_task_messages"
    __table_args__ = (
        UniqueConstraint("task_id", "message_id", name="uq_owner_workspace_task_message"),
    )

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    message_id = Column(Integer, ForeignKey("owner_workspace_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    task = relationship("OwnerWorkspaceTask")
    message = relationship("OwnerWorkspaceMessage")


class OwnerWorkspaceMeeting(Base):
    __tablename__ = "owner_workspace_meetings"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    agenda = Column(Text, nullable=True)
    meeting_result = Column(Text, nullable=True)
    next_steps = Column(Text, nullable=True)
    meeting_date = Column(Date, nullable=False, index=True)
    meeting_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    status = Column(String(32), nullable=False, server_default="planned", index=True)
    responsible_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(Integer, ForeignKey("owner_workspace_projects.id", ondelete="SET NULL"), nullable=True, index=True)
    meeting_type = Column(String(32), nullable=False, server_default="online", index=True)
    address = Column(Text, nullable=True)
    online_url = Column(String(512), nullable=True)
    recurrence_type = Column(String(32), nullable=False, server_default="none")
    reminder_type = Column(String(32), nullable=True)
    previous_meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="SET NULL"), nullable=True, index=True)
    next_meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="SET NULL"), nullable=True, index=True)
    attachments = Column(JSON, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    closed_at = Column(DateTime(timezone=True), nullable=True)

    responsible_user = relationship("User", foreign_keys=[responsible_user_id])
    creator = relationship("User", foreign_keys=[created_by])
    project = relationship("OwnerWorkspaceProject")
    previous_meeting = relationship("OwnerWorkspaceMeeting", foreign_keys=[previous_meeting_id], remote_side=[id])
    next_meeting = relationship("OwnerWorkspaceMeeting", foreign_keys=[next_meeting_id], remote_side=[id])


class OwnerWorkspaceRecurringSlot(Base):
    __tablename__ = "owner_workspace_recurring_slots"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    recurrence_type = Column(String(32), nullable=False, server_default="weekly")
    weekdays = Column(JSON, nullable=False, server_default="[]")
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    is_active = Column(Boolean, nullable=False, server_default="true", index=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    creator = relationship("User", foreign_keys=[created_by])


class OwnerWorkspaceWorkZone(Base):
    __tablename__ = "owner_workspace_work_zones"

    id = Column(String(64), primary_key=True)
    name = Column(String(255), nullable=False)
    color = Column(String(32), nullable=False, server_default="#4F46E5")
    weekday = Column(Integer, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    creator = relationship("User", foreign_keys=[created_by])


class OwnerWorkspaceMeetingContact(Base):
    __tablename__ = "owner_workspace_meeting_contacts"
    __table_args__ = (
        UniqueConstraint("meeting_id", "contact_id", name="uq_owner_workspace_meeting_contact"),
    )

    id = Column(Integer, primary_key=True, index=True)
    meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id = Column(Integer, ForeignKey("owner_workspace_contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    meeting = relationship("OwnerWorkspaceMeeting")
    contact = relationship("OwnerWorkspaceContact")


class OwnerWorkspaceMeetingUser(Base):
    __tablename__ = "owner_workspace_meeting_users"
    __table_args__ = (
        UniqueConstraint("meeting_id", "user_id", name="uq_owner_workspace_meeting_user"),
    )

    id = Column(Integer, primary_key=True, index=True)
    meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    meeting = relationship("OwnerWorkspaceMeeting")
    user = relationship("User")


class OwnerWorkspaceMeetingTask(Base):
    __tablename__ = "owner_workspace_meeting_tasks"
    __table_args__ = (
        UniqueConstraint("meeting_id", "task_id", name="uq_owner_workspace_meeting_task"),
    )

    id = Column(Integer, primary_key=True, index=True)
    meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    meeting = relationship("OwnerWorkspaceMeeting")
    task = relationship("OwnerWorkspaceTask")


class OwnerWorkspaceMeetingReschedule(Base):
    __tablename__ = "owner_workspace_meeting_reschedules"

    id = Column(Integer, primary_key=True, index=True)
    meeting_id = Column(Integer, ForeignKey("owner_workspace_meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    old_date = Column(Date, nullable=False)
    old_time = Column(Time, nullable=False)
    new_date = Column(Date, nullable=False)
    new_time = Column(Time, nullable=False)
    reason = Column(Text, nullable=True)
    changed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    meeting = relationship("OwnerWorkspaceMeeting")
    user = relationship("User", foreign_keys=[changed_by])


class OwnerWorkspaceAuditLog(Base):
    __tablename__ = "owner_workspace_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(64), nullable=False, index=True)
    entity_id = Column(Integer, nullable=False, index=True)
    action_type = Column(String(64), nullable=False, index=True)
    old_value = Column(JSON, nullable=True)
    new_value = Column(JSON, nullable=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    author = relationship("User")


class OwnerWorkspaceNotification(Base):
    __tablename__ = "owner_workspace_notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_owner_workspace_notification_user_dedupe"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(64), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=True)
    task_id = Column(Integer, ForeignKey("owner_workspace_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    contact_id = Column(
        Integer,
        ForeignKey("owner_workspace_counterparties.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    dedupe_key = Column(String(160), nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)
    email_delivery_status = Column(String(24), nullable=False, server_default="disabled", index=True)
    email_last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    email_sent_at = Column(DateTime(timezone=True), nullable=True)
    email_attempts = Column(Integer, nullable=False, server_default="0")
    email_last_error = Column(Text, nullable=True)
    web_push_delivery_status = Column(String(24), nullable=False, server_default="disabled", index=True)
    web_push_last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    web_push_sent_at = Column(DateTime(timezone=True), nullable=True)
    web_push_attempts = Column(Integer, nullable=False, server_default="0")
    web_push_last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User")
    task = relationship("OwnerWorkspaceTask")
    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[contact_id])


class OwnerWorkspaceWebPushSubscription(Base):
    __tablename__ = "owner_workspace_web_push_subscriptions"
    __table_args__ = (
        UniqueConstraint("endpoint", name="uq_owner_workspace_web_push_subscription_endpoint"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint = Column(Text, nullable=False)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")


class OwnerWorkspaceConversationRead(Base):
    """До какого момента пользователь «дочитал» переписку с контактом (по created_at сообщений)."""

    __tablename__ = "owner_workspace_conversation_reads"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    contact_id = Column(
        Integer,
        ForeignKey("owner_workspace_counterparties.id", ondelete="CASCADE"),
        primary_key=True,
    )
    last_read_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")
    counterparty = relationship("OwnerWorkspaceCounterparty", foreign_keys=[contact_id])


class DiskItem(Base):
    __tablename__ = "disk_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    item_type = Column(String(16), nullable=False, index=True)  # folder | file
    parent_id = Column(Integer, ForeignKey("disk_items.id", ondelete="SET NULL"), nullable=True, index=True)
    storage_key = Column(String(255), nullable=True, unique=True, index=True)
    content_type = Column(String(128), nullable=True)
    size_bytes = Column(BigInteger, nullable=False, server_default="0")
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime(timezone=True), nullable=True, index=True)

    parent = relationship("DiskItem", remote_side=[id], backref="children")
    owner = relationship("User", foreign_keys=[owner_id])


class DiskFolderAccess(Base):
    """ACL-грант на папку диска: по конкретному пользователю или по роли.

    В отличие от AiWorkspaceAccess/SmmProjectAccess (там отсутствие строк = доступ
    открыт всем с базовым правом), здесь по умолчанию DENY: если для папки и всех
    её предков нет ни одной подходящей строки — не-admin/owner пользователь её не
    видит вовсе. Грант на папку действует на всё её поддерево (наследование),
    явного deny в первой версии нет."""

    __tablename__ = "disk_folder_access"

    id = Column(Integer, primary_key=True, index=True)
    folder_id = Column(Integer, ForeignKey("disk_items.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    role = Column(String(32), nullable=True, index=True)
    can_view = Column(Boolean, nullable=False, default=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    folder = relationship("DiskItem", foreign_keys=[folder_id])
    user = relationship("User", foreign_keys=[user_id])
    created_by = relationship("User", foreign_keys=[created_by_id])


class PasswordEntry(Base):
    __tablename__ = "password_entries"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    website_url = Column(Text, nullable=True)
    login = Column(String(255), nullable=True, index=True)
    encrypted_password = Column(Text, nullable=False)
    note = Column(Text, nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])


class NoteFolder(Base):
    __tablename__ = "note_folders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    parent_id = Column(Integer, ForeignKey("note_folders.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", foreign_keys=[user_id])


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    folder_id = Column(Integer, ForeignKey("note_folders.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(512), nullable=False, server_default="Без названия")
    content = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", foreign_keys=[user_id])


class SeoPage(Base):
    __tablename__ = "seo_pages"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), nullable=False, unique=True, index=True)
    status = Column(
        SQLEnum(SeoPageStatus, name="seopagestatus", values_callable=lambda e: [item.value for item in e]),
        nullable=False,
        server_default=SeoPageStatus.DRAFT.value,
        index=True,
    )
    h1 = Column(String(255), nullable=True)
    content = Column(Text, nullable=True)
    seo_title = Column(String(255), nullable=True)
    seo_description = Column(String(500), nullable=True)
    canonical = Column(String(500), nullable=True)
    robots = Column(String(100), nullable=True)
    og_title = Column(String(255), nullable=True)
    og_description = Column(String(500), nullable=True)
    og_image = Column(String(500), nullable=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    author = relationship("User", foreign_keys=[author_id])


class BlogPostStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class BlogCategory(Base):
    __tablename__ = "blog_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    posts = relationship("BlogPost", back_populates="category")


class BlogTag(Base):
    __tablename__ = "blog_tags"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    posts = relationship("BlogPost", secondary="blog_post_tags", back_populates="tags")


class BlogPostTag(Base):
    __tablename__ = "blog_post_tags"

    blog_post_id = Column(Integer, ForeignKey("blog_posts.id", ondelete="CASCADE"), primary_key=True)
    blog_tag_id = Column(Integer, ForeignKey("blog_tags.id", ondelete="CASCADE"), primary_key=True)


class BlogPost(Base):
    __tablename__ = "blog_posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), nullable=False, unique=True, index=True)
    status = Column(
        SQLEnum(BlogPostStatus, name="blogpoststatus", values_callable=lambda e: [item.value for item in e]),
        nullable=False,
        server_default=BlogPostStatus.DRAFT.value,
        index=True,
    )
    excerpt = Column(String(500), nullable=True)
    content = Column(Text, nullable=True)
    cover_image = Column(String(500), nullable=True)
    seo_title = Column(String(255), nullable=True)
    seo_description = Column(String(500), nullable=True)
    og_title = Column(String(255), nullable=True)
    og_description = Column(String(500), nullable=True)
    og_image = Column(String(500), nullable=True)
    canonical = Column(String(500), nullable=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    category_id = Column(Integer, ForeignKey("blog_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    author = relationship("User", foreign_keys=[author_id])
    category = relationship("BlogCategory", back_populates="posts")
    tags = relationship("BlogTag", secondary="blog_post_tags", back_populates="posts")


class SiteSettings(Base):
    """Singleton (id=1). Создаё��ся при первом PATCH."""

    __tablename__ = "site_settings"

    id = Column(Integer, primary_key=True, default=1)
    site_title = Column(String(255), nullable=True)
    site_description = Column(Text, nullable=True)
    contact_phone = Column(String(100), nullable=True)
    contact_email = Column(String(255), nullable=True)
    vk_url = Column(String(500), nullable=True)
    tg_url = Column(String(500), nullable=True)
    inst_url = Column(String(500), nullable=True)
    ga_measurement_id = Column(String(50), nullable=True)
    ym_counter_id = Column(String(20), nullable=True)
    vk_pixel_id = Column(String(100), nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SeoRedirect(Base):
    __tablename__ = "seo_redirects"

    id = Column(Integer, primary_key=True, index=True)
    from_path = Column(String(500), nullable=False, unique=True, index=True)
    to_url = Column(String(500), nullable=False)
    status_code = Column(Integer, nullable=False, default=301)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class MediaFile(Base):
    __tablename__ = "media_files"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False, unique=True, index=True)
    original_name = Column(String(500), nullable=False)
    size = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class CmsPage(Base):
    """Stores editable content for landing site pages as JSON blobs."""
    __tablename__ = "cms_pages"

    id = Column(Integer, primary_key=True)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    label = Column(String(255), nullable=False)
    content = Column(JSON, nullable=False, server_default="{}")
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CmsPageVersion(Base):
    """Version history for CMS pages — each save creates a draft row; publish promotes it."""
    __tablename__ = "cms_page_versions"

    id = Column(Integer, primary_key=True)
    page_id = Column(Integer, ForeignKey("cms_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(JSON, nullable=False, server_default="{}")
    status = Column(String(20), nullable=False, server_default="draft")  # "draft" | "published"
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)

    page = relationship("CmsPage", backref="versions")
    created_by = relationship("User", foreign_keys=[created_by_id])


class OwnerWorkspaceUserPreference(Base):
    """Персональные настройки UI задачника (JSON, merge при PATCH)."""

    __tablename__ = "owner_workspace_user_preferences"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    preferences = Column(JSON, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")


# Owner funnel constants (owner_funnels router)
OWNER_FUNNEL_SUPPORT_LETTERS = "support_letters"   # ╨Я╨╛╨╗╤Г╤З╨╕╤В╤М╨┐╨╕╤Б╤М╨╝╨░╨┐╨╛╨┤╨┤╨╡╤А╨╢╨║╨╕╨Я╨╛╨╗╤Г╤З╨╕╤В╤М╨┐╨╕╤Б╤М╨╝╨░╨┐╨╛╨┤╨┤╨╡╤А╨╢╨║╨╕
OWNER_FUNNEL_THANK_YOU_LETTERS = "thank_you_letters"  # ╨Я╨╕╤Б╤М╨╝╨░╨▒╨╗╨░╨│╨╛╨┤╨░╤А╨╜╨╛╤Б╤В╨╕
OWNER_FUNNEL_EVENTS = "events"  # ╨Ь╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╤П

# ╨н╤В╨░╨┐╤Л╨┐╨╛╤В╨╕╨┐╨░╨╝╨▓╨╛╤А╨╛╨╜╨╛╨║╨┤╨╗╤П╨С╨Ф╨┤╨╗╤П
OWNER_FUNNEL_STAGES = {
    OWNER_FUNNEL_SUPPORT_LETTERS: [
        ("new", "╨Э╨╛╨▓╨╛╨╡"),
        ("letter_created", "╨б╨╛╨╖╨┤╨░╨╗╨┐╨╕╤Б╤М╨╝╨╛"),
        ("letter_sent", "╨Ю╤В╨┐╤А╨░╨▓╨╕╨╗╨┐╨╕╤Б╤М╨╝╨╛"),
        ("letter_received", "╨Я╨╛╨╗╤Г╤З╨╕╨╗╨┐╨╕╤Б╤М╨╝╨╛"),
    ],
    OWNER_FUNNEL_THANK_YOU_LETTERS: [
        ("new", "╨Э╨╛╨▓╨╛╨╡"),
        ("thank_you_formed", "╨б╤Д╨╛╤А╨╝╨╕╤А╨╛╨▓╨░╨╗╨╕╨▒╨╗╨░╨│╨╛╨┤╨░╤А╨╜╨╛╤Б╤В╤М"),
        ("thank_you_sent", "╨Ю╤В╨┐╤А╨░╨▓╨╕╨╗╨╕╨▒╨╗╨░╨│╨╛╨┤╨░╤А╨╜╨╛╤Б╤В╤М"),
        ("school_received", "╨Я╨╛╨╗╤Г╤З╨╕╨╗╨░╤И╨║╨╛╨╗╨░"),
    ],
    OWNER_FUNNEL_EVENTS: [
        ("new", "╨Э╨╛╨▓╤Л╨╡"),
        ("contact_found", "╨Ъ╨╛╨╜╤В╨░╨║╤В╨╜╨░╨╣╨┤╨╡╨╜"),
        ("letter_sent", "╨Ю╤В╨┐╤А╨░╨▓╨╕╨╗╨╕╨┐╨╕╤Б╤М╨╝╨╛"),
        ("reply_received", "╨Я╨╛╨╗╤Г╤З╨╕╨╗╨╕╨╛╤В╨▓╨╡╤В╨╜╨╛╨╡╨┐╨╕╤Б╤М╨╝╨╛"),
        ("reached_by_phone", "╨Ф╨╛╨╖╨▓╨╛╨╜╨╕╨╗╨╕╤Б╤М"),
        ("not_reached", "╨Э╨╡╨┤╨╛╨╖╨▓╨╛╨╜╨╕╨╗╨╕╤Б╤М"),
        ("meeting_agreed", "╨Ф╨╛╨│╨╛╨▓╨╛╤А╨╕╨╗╨╕╤Б╤М╨╜╨░╨▓╤Б╤В╤А╨╡╤З╤Г"),
        ("agreement_sent", "╨Ю╤В╨┐╤А╨░╨▓╨╕╨╗╨╕╤Б╨╛╨│╨╗╨░╤И╨╡╨╜╨╕╨╡╨╜╨░╤Б╨╛╨│╨╗╨░╤Б╨╛╨▓╨░╨╜╨╕╨╡"),
        ("agreement_approved", "╨б╨╛╨│╨╗╨░╤Б╨╛╨▓╨░╨╗╨╕╤Б╨╛╨│╨╗╨░╤И╨╡╨╜╨╕╨╡"),
        ("agreement_signed", "╨Я╨╛╨┤╨┐╨╕╤Б╨░╨╗╨╕╤Б╨╛╨│╨╗╨░╤И╨╡╨╜╨╕╨╡"),
        ("trip_agreed", "╨Ф╨╛╨│╨╛╨▓╨╛╤А╨╕╨╗╨╕╤Б╤М╨╜╨░╨┐╨╛╤Е╨╛╨┤"),
        ("info_sent_to_parents", "╨Ю╤В╨┐╤А╨░╨▓╨╕╨╗╨╕╨╕╨╜╤Д╨╛╤А╨╝╨░╤Ж╨╕╤О╨▓╤З╨░╤В╤Л╤А╨╛╨┤╨╕╤В╨╡╨╗╨╡╨╣"),
        ("leads_collected", "╨б╨╛╨▒╤А╨░╨╗╨╕╨╗╨╕╨┤╨╛╨▓"),
        ("rejected", "╨Ю╤В╨║╨░╨╖╨░╨╗╨╕"),
    ],
}

# ╨н╤В╨░╨┐╤Л╨▓╨╛╤А╨╛╨╜╨║╨╕╨Ь╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╤П╗,╨┐╤А╨╕╨┐╨╡╤А╨╡╤Е╨╛╨┤╨╡╨╜╨░╨║╨╛╤В╨╛╤А╤Л╨╡╨┐╨╛╨║╨░╨╖╤Л╨▓╨░╨╡╤В╤Б╤П╨╕╤Б╨╛╤Е╤А╨░╨╜╤П╤О╤В╤Б╤П╨┤╨░╨╜╨╜╤Л╨╡╨▓
OWNER_FUNNEL_EVENTS_POPUP_STAGES = {
    "contact_found": ["contact_fio", "contact_phone", "contact_comment"],
    "reply_received": ["reply_comment"],
    "meeting_agreed": ["meeting_date"],
    "trip_agreed": ["trip_date"],
    "leads_collected": ["leads_count"],
}


class OwnerFunnelEvent(Base):
    """╨Ь╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╨╡╤Б╨░╨╝╨░╨▓╨╛╤А╨╛╨╜╨║╨░╨┤╨╛╤Б╨║╨░╤Б╤Н╤В╨░╨┐╨░╨╝╨╕╨Ъ╨░╤А╤В╨╛╤З╨║╨╕╨▓╨║╨╛╨╗╨╛╨╜╨║╨░╤Е╤Н╨╗╨╡╨╝╨╡╨╜╤В╤Л╤Б"""
    __tablename__ = "owner_funnel_events"

    id = Column(Integer, primary_key=True, index=True)
    event_name = Column(String(512), nullable=False)
    event_dates = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class OwnerFunnelItem(Base):
    """╨н╨╗╨╡╨╝╨╡╨╜╤В╨▓╨╛╤А╨╛╨╜╨║╨╕╨┐╨╕╤Б╤М╨╝╨░╨┐╨╛╨┤╨┤╨╡╤А╨╢╨║╨╕╨▒╨╗╨░╨│╨╛╨┤╨░╤А╨╜╨╛╤Б╤В╨╕╨┤╨╗╤П╨╝╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╨╣╨║╨░╤А╤В╨╛╤З╨║╨░╨▓╨╜╤Г╤В╤А╨╕╨▓╨╛╤А╨╛╨╜╨║╨╕╨╝╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╤П"""
    __tablename__ = "owner_funnel_items"

    id = Column(Integer, primary_key=True, index=True)
    funnel_type = Column(String(64), nullable=False, index=True)  # support_letters | thank_you_letters | events
    event_id = Column(Integer, ForeignKey("owner_funnel_events.id", ondelete="CASCADE"), nullable=True, index=True)  # ╤В╨╛╨╗╤М╨║╨╛╨┤╨╗╤П
    stage = Column(String(64), nullable=False, index=True)
    title = Column(String(512), nullable=True)
    comment = Column(Text, nullable=True)
    card_data = Column(JSON, nullable=True)  # ╨┤╨╗╤П╨║╨╛╨╜╤В╨░╨║╤В╨┤╨░╤В╤Л╤Н╤В╨░╨┐╨╛╨▓╨╕╤В╨┤╤Г╨╝╨╡╤А╨╛╨┐╤А╨╕╤П╤В╨╕╤П
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class TranscriptionStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


class Transcription(Base):
    __tablename__ = "transcriptions"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    storage_key = Column(String(255), nullable=False, unique=True)
    content_type = Column(String(128), nullable=True)
    size_bytes = Column(BigInteger, nullable=False, server_default="0")
    status = Column(
        SQLEnum(TranscriptionStatus, name="transcriptionstatus", values_callable=_enum_values),
        nullable=False,
        default=TranscriptionStatus.PENDING,
    )
    language = Column(String(16), nullable=True)
    text = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])


class EmailTemplate(Base):
    __tablename__ = "email_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    html_body = Column(Text, nullable=False)
    plain_body = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    created_by = relationship("User", foreign_keys=[created_by_id])


class EmailBroadcast(Base):
    __tablename__ = "email_broadcasts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    html_body = Column(Text, nullable=False)
    plain_body = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="draft", index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    total_recipients = Column(Integer, nullable=False, default=0)
    sent_count = Column(Integer, nullable=False, default=0)
    failed_count = Column(Integer, nullable=False, default=0)
    opened_count = Column(Integer, nullable=False, default=0)
    clicked_count = Column(Integer, nullable=False, default=0)

    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)

    created_by = relationship("User", foreign_keys=[created_by_id])
    campaign = relationship("Campaign", foreign_keys=[campaign_id])
    recipients = relationship("EmailBroadcastRecipient", back_populates="broadcast", cascade="all, delete-orphan")
    attachments = relationship("EmailBroadcastAttachment", back_populates="broadcast", cascade="all, delete-orphan")


class EmailBroadcastAttachment(Base):
    __tablename__ = "email_broadcast_attachments"

    id = Column(Integer, primary_key=True, index=True)
    broadcast_id = Column(Integer, ForeignKey("email_broadcasts.id", ondelete="CASCADE"), nullable=False, index=True)
    storage_key = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=True)
    size_bytes = Column(BigInteger, nullable=False, default=0)

    broadcast = relationship("EmailBroadcast", back_populates="attachments")


class EmailBroadcastRecipient(Base):
    __tablename__ = "email_broadcast_recipients"

    id = Column(Integer, primary_key=True, index=True)
    broadcast_id = Column(Integer, ForeignKey("email_broadcasts.id", ondelete="CASCADE"), nullable=False, index=True)
    school_id = Column(Integer, ForeignKey("b2b_schools.id", ondelete="SET NULL"), nullable=True, index=True)
    email = Column(String(255), nullable=False)
    school_name = Column(String(255), nullable=True)
    director_name = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    tracking_token = Column(String(64), nullable=False, unique=True, index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    opened_at = Column(DateTime(timezone=True), nullable=True)
    open_count = Column(Integer, nullable=False, default=0)
    clicked_at = Column(DateTime(timezone=True), nullable=True)
    click_count = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)

    broadcast = relationship("EmailBroadcast", back_populates="recipients")
    school = relationship("B2BSchool")


class KodexCaseStatus(str, enum.Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


class KodexCase(Base):
    """Дело (кейс) Кодэкс — создаётся методистом, решается учениками."""
    __tablename__ = "kodex_cases"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(64), nullable=False, unique=True, index=True)
    num = Column(String(32), nullable=True)
    title = Column(String(512), nullable=False)
    curator = Column(String(128), nullable=True)
    playable = Column(Boolean, nullable=False, default=False)
    rank = Column(Integer, nullable=False, default=1)
    difficulty = Column(Integer, nullable=False, default=1)
    reward_credits = Column(Integer, nullable=False, default=0)
    reward_rep = Column(Integer, nullable=False, default=0)
    goal = Column(Text, nullable=True)
    suspects = Column(Text, nullable=True)
    task = Column(Text, nullable=True)
    anno = Column(Text, nullable=True)
    # Narrative arrays stored as JSON
    briefing = Column(JSON, nullable=False, default=list)
    materials = Column(JSON, nullable=False, default=list)
    evidence = Column(JSON, nullable=False, default=list)
    hints = Column(JSON, nullable=False, default=dict)
    versions = Column(JSON, nullable=False, default=list)
    finale = Column(JSON, nullable=False, default=list)
    theory = Column(JSON, nullable=False, default=list)
    # Workflow
    status = Column(String(32), nullable=False, default="draft", index=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    created_by = relationship("User", foreign_keys=[created_by_id])


# ─────────────────────────────────────────────
# Agile-трекер IT-проектов
# ─────────────────────────────────────────────

class ItProject(Base):
    __tablename__ = "it_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    key = Column(String(10), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(20), default="active", nullable=False)
    visibility = Column(String(20), default="internal", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])
    members = relationship("ItProjectMember", back_populates="project", cascade="all, delete-orphan")
    epics = relationship("ItEpic", back_populates="project", cascade="all, delete-orphan", order_by="ItEpic.position")
    sprints = relationship("ItSprint", back_populates="project", cascade="all, delete-orphan")
    issues = relationship("ItIssue", back_populates="project", cascade="all, delete-orphan")


class ItProjectMember(Base):
    __tablename__ = "it_project_members"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("it_projects.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(20), default="member", nullable=False)
    joined_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("ItProject", back_populates="members")
    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_it_project_members"),)


class ItEpic(Base):
    __tablename__ = "it_epics"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("it_projects.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    color = Column(String(20), default="#7c3aed", nullable=False)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    status = Column(String(20), default="open", nullable=False)
    position = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("ItProject", back_populates="epics")
    issues = relationship("ItIssue", back_populates="epic")


class ItSprint(Base):
    __tablename__ = "it_sprints"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("it_projects.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    goal = Column(Text, nullable=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    status = Column(String(20), default="planning", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("ItProject", back_populates="sprints")
    issues = relationship("ItIssue", back_populates="sprint")


class ItIssue(Base):
    __tablename__ = "it_issues"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("it_projects.id"), nullable=False, index=True)
    epic_id = Column(Integer, ForeignKey("it_epics.id"), nullable=True, index=True)
    sprint_id = Column(Integer, ForeignKey("it_sprints.id"), nullable=True, index=True)
    number = Column(Integer, nullable=False)
    type = Column(String(20), default="task", nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), default="todo", nullable=False)
    priority = Column(String(20), default="medium", nullable=False)
    story_points = Column(Integer, nullable=True)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    due_date = Column(Date, nullable=True)
    labels = Column(JSON, nullable=True)
    position = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("ItProject", back_populates="issues")
    epic = relationship("ItEpic", back_populates="issues")
    sprint = relationship("ItSprint", back_populates="issues")
    assignee = relationship("User", foreign_keys=[assignee_id])
    reporter = relationship("User", foreign_keys=[reporter_id])
    checklist = relationship(
        "ItChecklistItem", back_populates="issue",
        cascade="all, delete-orphan",
        order_by="ItChecklistItem.order",
    )
    comments = relationship(
        "ItIssueComment", back_populates="issue",
        cascade="all, delete-orphan",
    )

    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_it_issues_project_number"),)


class ItChecklistItem(Base):
    __tablename__ = "it_checklist_items"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("it_issues.id"), nullable=False, index=True)
    text = Column(String(500), nullable=False)
    completed = Column(Boolean, default=False, nullable=False)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    order = Column(Integer, default=0, nullable=False)

    issue = relationship("ItIssue", back_populates="checklist")
    assignee = relationship("User", foreign_keys=[assignee_id])


class ItIssueComment(Base):
    __tablename__ = "it_issue_comments"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("it_issues.id"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    issue = relationship("ItIssue", back_populates="comments")
    author = relationship("User", foreign_keys=[author_id])


class AgileRoleAccess(Base):
    __tablename__ = "agile_role_access"

    id = Column(Integer, primary_key=True, index=True)
    role = Column(String(30), unique=True, nullable=False, index=True)
    enabled = Column(Boolean, default=False, nullable=False)
    access_level = Column(String(20), default="access", nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    updated_by = relationship("User", foreign_keys=[updated_by_id])


# ── Travel Module ─────────────────────────────────────────────────────────────

class TripStatus(str, enum.Enum):
    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"


class Trip(Base):
    """Поездка (Travel Module) — привязывается к owner, транзакции журнала ссылаются на неё через trip_id."""

    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    country = Column(String(128), nullable=True)
    city = Column(String(128), nullable=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    base_currency = Column(String(3), nullable=False, default="RUB")
    local_currency = Column(String(3), nullable=False, default="THB")
    status = Column(
        SQLEnum(TripStatus, name="tripstatus", values_callable=_enum_values),
        nullable=False,
        default=TripStatus.PLANNED,
        index=True,
    )
    notes = Column(Text, nullable=True)
    cash_alert_threshold = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])
    transactions = relationship("FinanceTransaction", foreign_keys="FinanceTransaction.trip_id", back_populates="trip")
    expenses = relationship("TripExpense", back_populates="trip", cascade="all, delete-orphan")
    cash_exchanges = relationship("TripCashExchange", back_populates="trip", cascade="all, delete-orphan")
    budgets = relationship("TripBudget", back_populates="trip", cascade="all, delete-orphan")
    itinerary_items = relationship("TripItineraryItem", back_populates="trip", cascade="all, delete-orphan")
    checklist_items = relationship("TripChecklistItem", back_populates="trip", cascade="all, delete-orphan")
    shares = relationship("TripShare", back_populates="trip", cascade="all, delete-orphan", foreign_keys="TripShare.trip_id")


class TripExpense(Base):
    """Трата в поездке с учётом локальной валюты и курса обмена."""

    __tablename__ = "trip_expenses"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(50), nullable=False, default="other")
    description = Column(String(512), nullable=True)
    amount_local = Column(Float, nullable=False)
    local_currency = Column(String(3), nullable=False)
    exchange_rate = Column(Float, nullable=False)
    amount_base = Column(Float, nullable=False)
    base_currency = Column(String(3), nullable=False)
    occurred_at = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    photo_url = Column(String(1024), nullable=True)
    place_name = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trip = relationship("Trip", back_populates="expenses")


class TripCashExchange(Base):
    """Операция обмена наличных в поездке (базовая валюта → местная валюта)."""

    __tablename__ = "trip_cash_exchanges"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_base = Column(Float, nullable=False)
    base_currency = Column(String(3), nullable=False)
    exchange_rate = Column(Float, nullable=False)
    amount_local = Column(Float, nullable=False)
    local_currency = Column(String(3), nullable=False)
    occurred_at = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trip = relationship("Trip", back_populates="cash_exchanges")


class TripBudget(Base):
    """Бюджет поездки по категории (или общий при category='total')."""

    __tablename__ = "trip_budgets"
    __table_args__ = (
        UniqueConstraint("trip_id", "category", name="uq_trip_budgets_trip_category"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(50), nullable=False, default="total")
    amount_local = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    trip = relationship("Trip", back_populates="budgets")


class TripItineraryItem(Base):
    """Пункт плана дня в поездке. Может быть конвертирован в реальную трату."""

    __tablename__ = "trip_itinerary_items"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    day_date = Column(Date, nullable=False, index=True)
    time_of_day = Column(String(10), nullable=True)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(50), nullable=False, default="other")
    estimated_cost = Column(Float, nullable=True)
    actual_expense_id = Column(Integer, ForeignKey("trip_expenses.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="planned")
    notes = Column(Text, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trip = relationship("Trip", back_populates="itinerary_items")
    actual_expense = relationship("TripExpense", foreign_keys=[actual_expense_id])


class TripChecklistItem(Base):
    """Пункт чеклиста документов/сборов для поездки."""

    __tablename__ = "trip_checklist_items"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(50), nullable=False, default="other")
    title = Column(String(256), nullable=False)
    is_done = Column(Boolean, nullable=False, default=False)
    sort_order = Column(Integer, nullable=False, default=0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trip = relationship("Trip", back_populates="checklist_items")


class TripShare(Base):
    """Доступ к поездке для другого пользователя."""

    __tablename__ = "trip_shares"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    shared_with_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    can_edit = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    trip = relationship("Trip", back_populates="shares")
    shared_with = relationship("User", foreign_keys=[shared_with_id])


# ─────────────────────────────────────────────────────────────────────────────
# ИИ-консультант академии (модуль academy_ai)
# Аудит бизнеса + база знаний + библиотека экспертизы + консультации + генерация
# контента. См. memory/academy_ai_service.md.
# ─────────────────────────────────────────────────────────────────────────────


class AcademyKbEntryKind(str, enum.Enum):
    FACT = "fact"
    AUDIT_ANSWER = "audit_answer"
    NOTE = "note"
    LINK = "link"
    MEDIA = "media"
    DOCUMENT = "document"


class AcademyKbEntry(Base):
    """Запись базы знаний академии. Версионируется: при изменении факта создаётся
    новая запись, старая помечается superseded_by_id (история «как менялась
    академия во времени»)."""

    __tablename__ = "academy_kb_entries"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(32), nullable=False, default=AcademyKbEntryKind.FACT.value, index=True)
    section = Column(String(64), nullable=True, index=True)  # ниша/финансы/маркетинг/продажи/клиенты/команда
    title = Column(String(256), nullable=False)
    body_text = Column(Text, nullable=True)
    meta = Column(JSON, nullable=True)
    ai_description = Column(Text, nullable=True)  # авто-описание медиа/ссылки от ИИ
    tags = Column(JSON, nullable=True)  # список строк
    storage_key = Column(String(512), nullable=True)  # ключ в disk-хранилище (media/document)
    source_url = Column(String(1024), nullable=True)  # для kind=link
    direction = Column(String(32), nullable=True, index=True)  # программирование/ОГЭ/ЕГЭ
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    superseded_by_id = Column(Integer, ForeignKey("academy_kb_entries.id", ondelete="SET NULL"), nullable=True)
    valid_from = Column(DateTime(timezone=True), server_default=func.now())
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    chunks = relationship("AcademyKbChunk", back_populates="entry", cascade="all, delete-orphan")


class AcademyKbChunk(Base):
    """Смысловой фрагмент записи БЗ для retrieval. Колонка embedding добавляется
    отдельной миграцией на этапе смыслового поиска (pgvector)."""

    __tablename__ = "academy_kb_chunks"

    id = Column(Integer, primary_key=True, index=True)
    entry_id = Column(Integer, ForeignKey("academy_kb_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    ord = Column(Integer, nullable=False, default=0)
    text = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    entry = relationship("AcademyKbEntry", back_populates="chunks")


class AcademyAuditSessionStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class AcademyAuditSession(Base):
    __tablename__ = "academy_audit_sessions"

    id = Column(Integer, primary_key=True, index=True)
    status = Column(String(32), nullable=False, default=AcademyAuditSessionStatus.IN_PROGRESS.value, index=True)
    kind = Column(String(32), nullable=False, default="initial")  # initial/quarterly/follow_up
    started_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    answers = relationship("AcademyAuditAnswer", back_populates="session", cascade="all, delete-orphan")


class AcademyAuditQuestion(Base):
    """Справочник вопросов аудита (сидируется миграцией, дополняется в UI)."""

    __tablename__ = "academy_audit_questions"

    id = Column(Integer, primary_key=True, index=True)
    section = Column(String(64), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    hint = Column(Text, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AcademyAuditAnswer(Base):
    __tablename__ = "academy_audit_answers"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("academy_audit_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("academy_audit_questions.id", ondelete="SET NULL"), nullable=True, index=True)
    section = Column(String(64), nullable=True, index=True)
    answer_text = Column(Text, nullable=True)
    structured = Column(JSON, nullable=True)
    kb_entry_id = Column(Integer, ForeignKey("academy_kb_entries.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    session = relationship("AcademyAuditSession", back_populates="answers")


class AcademyExpertiseSource(Base):
    """Источник экспертизы (книга/статья/курс) — методология, не привязанная к
    конкретной академии. status=disabled исключает источник из выдачи (модерация)."""

    __tablename__ = "academy_expertise_sources"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(512), nullable=False)
    type = Column(String(32), nullable=False, default="book")  # book/article/course/method
    status = Column(String(16), nullable=False, default="active", index=True)  # active/disabled
    origin_url = Column(String(1024), nullable=True)
    storage_key = Column(String(512), nullable=True)
    ai_description = Column(Text, nullable=True)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    chunks = relationship("AcademyExpertiseChunk", back_populates="source", cascade="all, delete-orphan")


class AcademyExpertiseChunk(Base):
    __tablename__ = "academy_expertise_chunks"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("academy_expertise_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    ord = Column(Integer, nullable=False, default=0)
    text = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    source = relationship("AcademyExpertiseSource", back_populates="chunks")


class AcademyDialog(Base):
    __tablename__ = "academy_dialogs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(256), nullable=True)
    kind = Column(String(32), nullable=False, default="consult")  # consult/generate
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    messages = relationship(
        "AcademyMessage", back_populates="dialog", cascade="all, delete-orphan", order_by="AcademyMessage.id"
    )


class AcademyMessage(Base):
    __tablename__ = "academy_messages"

    id = Column(Integer, primary_key=True, index=True)
    dialog_id = Column(Integer, ForeignKey("academy_dialogs.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)  # user/assistant/system
    content = Column(Text, nullable=False)
    used_sources = Column(JSON, nullable=True)  # {kb: [...], expertise: [...], lms: [...]}
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    dialog = relationship("AcademyDialog", back_populates="messages")


class AcademyContentDraftStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


class AcademyContentDraft(Base):
    """Черновик сгенерированного контента. Система НИКОГДА не публикует сама —
    только очередь черновиков для проверки человеком."""

    __tablename__ = "academy_content_drafts"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(32), nullable=False, default="post")  # post/summary/image_prompt/newsletter/script
    status = Column(String(16), nullable=False, default=AcademyContentDraftStatus.DRAFT.value, index=True)
    title = Column(String(256), nullable=True)
    body = Column(Text, nullable=True)
    image_prompt = Column(Text, nullable=True)
    image_storage_key = Column(String(512), nullable=True)
    based_on = Column(JSON, nullable=True)  # ссылки на KB-записи / LMS-факты
    direction = Column(String(32), nullable=True, index=True)
    feedback_note = Column(Text, nullable=True)
    schedule_rule_id = Column(Integer, ForeignKey("academy_schedule_rules.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AcademyScheduleRule(Base):
    """Правило регулярной генерации постов (этап планировщика)."""

    __tablename__ = "academy_schedule_rules"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(256), nullable=False)
    cadence = Column(String(64), nullable=False, default="0 9 * * 1,3,5")  # cron
    topics = Column(JSON, nullable=True)
    proportions = Column(JSON, nullable=True)  # {"программирование": 0.5, "ОГЭ": 0.25, "ЕГЭ": 0.25}
    tone = Column(JSON, nullable=True)  # {"voice": "...", "length": "...", "emoji": true}
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AcademyInsight(Base):
    """Проактивная подсказка консультанта владельцу: устаревший аудит, пробел в
    базе знаний, накопившиеся черновики и т.п. Дедуп по dedup_key среди открытых."""

    __tablename__ = "academy_insights"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(48), nullable=False, index=True)
    dedup_key = Column(String(128), nullable=False, index=True)
    severity = Column(String(16), nullable=False, default="info")  # info/warn
    title = Column(String(256), nullable=False)
    body = Column(Text, nullable=True)
    meta = Column(JSON, nullable=True)
    status = Column(String(16), nullable=False, default="open", index=True)  # open/dismissed/resolved
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class AcademyBusinessProfile(Base):
    """Профиль бизнеса академии — структурированный контекст (миссия, ЦА, УТП,
    цены, тон голоса, конкуренты), который консультант и генератор контента
    подмешивают в системный промпт ЦЕЛИКОМ и ВСЕГДА (не через retrieval), в
    отличие от базы знаний/экспертизы. Практически singleton: одна действующая
    запись (первая по id), редактируется владельцем через настройки модуля."""

    __tablename__ = "academy_business_profile"

    id = Column(Integer, primary_key=True, index=True)
    mission = Column(Text, nullable=True)
    target_audience = Column(Text, nullable=True)
    usp = Column(Text, nullable=True)
    pricing_policy = Column(Text, nullable=True)
    tone_of_voice = Column(Text, nullable=True)
    competitors = Column(Text, nullable=True)
    key_facts = Column(Text, nullable=True)
    brand_visual_style = Column(Text, nullable=True)  # палитра/стиль иллюстраций/чего избегать — для консистентности картинок
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AcademyContentExample(Base):
    """Банк образцовых текстов, которые владелец отметил как «удачный пример
    нашего стиля» (реальный опубликованный пост, письмо и т.п.). Используется
    как few-shot при генерации нового контента — эталон тона, ритма и длины
    фраз, а НЕ источник фактов (факты по-прежнему берутся из профиля/БЗ/LMS)."""

    __tablename__ = "academy_content_examples"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(32), nullable=False, default="post", index=True)  # post/summary/image_prompt/newsletter/script
    direction = Column(String(32), nullable=True, index=True)
    title = Column(String(256), nullable=True)
    body = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AiGatewayCallLog(Base):
    """Учёт расхода токенов и централизованное логирование вызовов AI Tunnel."""

    __tablename__ = "ai_gateway_call_logs"

    id = Column(Integer, primary_key=True, index=True)
    feature = Column(String(64), nullable=False, index=True)  # academy_consult/academy_generate/task_breakdown/...
    provider = Column(String(64), nullable=True)
    model = Column(String(128), nullable=True)
    purpose = Column(String(32), nullable=True)  # text/vision/image/embed
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    cost_usd = Column(Numeric(12, 6), nullable=True)
    status = Column(String(16), nullable=False, default="ok")  # ok/error
    error = Column(Text, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ── AI Studio (многонаправленная платформа над ai_gateway) ────────────────
# Academy AI (academy_kb_*, academy_dialogs, academy_content_drafts, ...) не
# трогаем и не мигрируем — у него свой контур выше. AI Studio — generic слой
# для новых направлений (КодАрена и далее); workspace "academy" заведён здесь
# только как запись-витрина для общего селектора направлений во фронтенде.

class AiWorkspace(Base):
    """Направление AI Studio (Академия/КодАрена/...). Задаёт контекст для
    промпта (brand_context, system_prompt, tone_of_voice), а не провайдера —
    ai_gateway остаётся общим для всех направлений."""

    __tablename__ = "ai_workspaces"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)  # academy/kodarena/lego/...
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    system_prompt = Column(Text, nullable=True)
    tone_of_voice = Column(Text, nullable=True)
    audience_description = Column(Text, nullable=True)
    brand_context = Column(JSON, nullable=True)  # структурированный бренд-профиль (см. BRAND_CONTEXT_FIELDS)
    default_language = Column(String(16), nullable=False, default="ru")
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    knowledge_items = relationship("AiKnowledgeItem", back_populates="workspace", cascade="all, delete-orphan")


class AiWorkspaceAccess(Base):
    """Доступ к конкретному направлению: по пользователю или по роли. Если для
    направления вообще нет строк — оно открыто любому с ai_studio.access
    (не блокируем доступ до того, как owner явно настроит ограничения)."""

    __tablename__ = "ai_workspace_access"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("ai_workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    role = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AiKnowledgeItem(Base):
    """База знаний направления. Изоляция между направлениями обязательна —
    КодАрена никогда не видит knowledge items Академии и наоборот."""

    __tablename__ = "ai_knowledge_items"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("ai_workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    content = Column(Text, nullable=False)
    source_type = Column(String(32), nullable=False, default="manual")  # manual/document/website/post/event/faq/instruction
    source_url = Column(String(1024), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    workspace = relationship("AiWorkspace", back_populates="knowledge_items")


class AiDialog(Base):
    """Диалог «спроси ИИ проанализировать направление» — консультационный
    режим AI Studio (генерация постов для публикации сюда не входит, это
    отдельный модуль SMM-проекты). Контекст диалога — бренд-профиль и база
    знаний направления (AiWorkspace/AiKnowledgeItem), без знаний SMM-проектов."""

    __tablename__ = "ai_dialogs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("ai_workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    messages = relationship("AiMessage", back_populates="dialog", cascade="all, delete-orphan", order_by="AiMessage.id")


class AiMessage(Base):
    __tablename__ = "ai_messages"

    id = Column(Integer, primary_key=True, index=True)
    dialog_id = Column(Integer, ForeignKey("ai_dialogs.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)  # user/assistant
    content = Column(Text, nullable=False)
    used_knowledge = Column(JSON, nullable=True)  # заголовки использованных knowledge items — для прозрачности источников
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    dialog = relationship("AiDialog", back_populates="messages")


# ── SMM-проекты (автопостинг) ──────────────────────────────────────────────
# Отдельный модуль от AI Studio: Project — независимая сущность (не привязана
# к AiWorkspace/Академии/КодАрене). Owner создаёт проект, загружает контекст,
# настраивает каналы публикации и контент-план с периодичностью — после чего
# система генерирует и публикует материалы автоматически (approve плана =
# явное действие человека, включающее автоматизацию; сама публикация дальше
# идёт по расписанию без дополнительного клика — см. services/smm_projects).

class SmmProject(Base):
    __tablename__ = "smm_projects"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    system_prompt = Column(Text, nullable=True)
    tone_of_voice = Column(Text, nullable=True)
    audience_description = Column(Text, nullable=True)
    brand_context = Column(JSON, nullable=True)
    content_scope = Column(String(24), nullable=False, default="project_only", server_default="project_only")
    default_language = Column(String(16), nullable=False, default="ru")
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    knowledge_items = relationship("SmmKnowledgeItem", back_populates="project", cascade="all, delete-orphan")
    templates = relationship("SmmContentTemplate", back_populates="project", cascade="all, delete-orphan")
    content_plans = relationship("SmmContentPlan", back_populates="project", cascade="all, delete-orphan")


class SmmProjectAccess(Base):
    __tablename__ = "smm_project_access"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    role = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SmmKnowledgeItem(Base):
    """Фактура проекта (о компании/продукте/мероприятиях), которую подмешивает
    генератор контента. Изоляция между проектами — фильтр project_id везде."""

    __tablename__ = "smm_knowledge_items"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    content = Column(Text, nullable=False)
    source_type = Column(String(32), nullable=False, default="manual")
    source_url = Column(String(1024), nullable=True)
    storage_key = Column(String(512), nullable=True)
    original_filename = Column(String(256), nullable=True)
    content_type = Column(String(128), nullable=True)
    visual_role = Column(String(24), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("SmmProject", back_populates="knowledge_items")


class SmmContentTemplate(Base):
    __tablename__ = "smm_content_templates"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(64), nullable=False, index=True)
    name = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    prompt_template = Column(Text, nullable=False)
    input_schema_json = Column(JSON, nullable=True)
    output_format = Column(String(16), nullable=False, default="json")
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("SmmProject", back_populates="templates")

    __table_args__ = (UniqueConstraint("project_id", "code", name="uq_smm_content_templates_project_code"),)


class SmmChannelConfig(Base):
    """Настройка канала публикации проекта. secret_encrypted — JSON-блоб
    (токен + идентификаторы назначения: group_id/chat_id/account_id/username),
    зашифрован тем же Fernet-ключом, что и Passwords vault (app.services.
    password_vault_crypto) — секреты не хранятся в открытом виде."""

    __tablename__ = "smm_channel_configs"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(32), nullable=False)
    secret_encrypted = Column(Text, nullable=True)
    is_enabled = Column(Boolean, nullable=False, default=True)
    # configured (secret_encrypted заполнен) != verified (реальный API-чек прошёл).
    # UI не должен показывать "подключён", пока verified не True — см.
    # services/smm_projects/channels.verify_channel().
    verified = Column(Boolean, nullable=False, default=False)
    verification_error = Column(Text, nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (UniqueConstraint("project_id", "channel", name="uq_smm_channel_configs_project_channel"),)


class SmmContentPlan(Base):
    """Месячный редакционный план проекта."""

    __tablename__ = "smm_content_plans"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(256), nullable=False)
    date_from = Column(Date, nullable=False, index=True)
    date_to = Column(Date, nullable=False, index=True)
    objective = Column(Text, nullable=True)
    audience = Column(Text, nullable=True)
    channels = Column(JSON, nullable=True)
    formats = Column(JSON, nullable=True)
    genres = Column(JSON, nullable=True)
    news_items = Column(JSON, nullable=True)
    posts_per_week = Column(Integer, nullable=False, default=3)
    status = Column(String(16), nullable=False, default="draft", index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    project = relationship("SmmProject", back_populates="content_plans")
    items = relationship("SmmContentPlanItem", back_populates="plan", cascade="all, delete-orphan", order_by="SmmContentPlanItem.publish_date, SmmContentPlanItem.position")


class SmmContentPlanItem(Base):
    """Одна строка контент-плана; материал создаётся отдельно после согласования."""

    __tablename__ = "smm_content_plan_items"

    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("smm_content_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    publish_date = Column(Date, nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0)
    rubric = Column(String(256), nullable=True)
    title = Column(String(256), nullable=False)
    brief = Column(Text, nullable=True)
    retention_mechanic = Column(Text, nullable=True)
    genre = Column(String(128), nullable=True)
    content_format = Column(String(128), nullable=False, default="post")
    channel = Column(String(32), nullable=True)
    status = Column(String(16), nullable=False, default="planned", index=True)
    generated_content_id = Column(Integer, ForeignKey("smm_content.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    plan = relationship("SmmContentPlan", back_populates="items")


class SmmContentStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    ARCHIVED = "archived"


class SmmContent(Base):
    """Сгенерированный материал проекта. AI не публикует напрямую из generate()
    — только через SmmPublication (вручную или из периодического плана)."""

    __tablename__ = "smm_content"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("smm_content_templates.id", ondelete="SET NULL"), nullable=True, index=True)
    plan_item_id = Column(Integer, ForeignKey("smm_content_plan_items.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_content_id = Column(Integer, ForeignKey("smm_content.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(256), nullable=True)
    input_json = Column(JSON, nullable=True)
    prompt_text = Column(Text, nullable=True)
    output_text = Column(Text, nullable=True)
    output_json = Column(JSON, nullable=True)
    provider = Column(String(64), nullable=True)
    model = Column(String(128), nullable=True)
    status = Column(String(16), nullable=False, default=SmmContentStatus.DRAFT.value, index=True)
    is_favorite = Column(Boolean, nullable=False, default=False)
    tags = Column(JSON, nullable=True)
    channel = Column(String(32), nullable=True)
    group_key = Column(String(64), nullable=True, index=True)
    selected_asset_id = Column(Integer, ForeignKey("smm_content_assets.id", ondelete="SET NULL"), nullable=True)
    auto_generated = Column(Boolean, nullable=False, default=False)  # создано планом автоматически, а не вручную
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class SmmContentAsset(Base):
    __tablename__ = "smm_content_assets"

    id = Column(Integer, primary_key=True, index=True)
    content_id = Column(Integer, ForeignKey("smm_content.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_type = Column(String(32), nullable=False, default="image")
    prompt = Column(Text, nullable=True)
    provider = Column(String(64), nullable=True)
    model = Column(String(128), nullable=True)
    url = Column(String(1024), nullable=True)
    storage_key = Column(String(512), nullable=True)
    meta = Column(JSON, nullable=True)
    is_selected = Column(Boolean, nullable=False, default=False, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SmmPublicationStatus(str, enum.Enum):
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    PUBLISHING = "publishing"
    SUCCESS = "success"
    FEED_READY = "feed_ready"
    ERROR = "error"
    CANCELLED = "cancelled"


class SmmPublication(Base):
    """Одна неизменяемая попытка/план доставки материала в канал — состояние
    машины автопубликации (ручной или по плану)."""

    __tablename__ = "smm_publications"

    id = Column(Integer, primary_key=True, index=True)
    content_id = Column(Integer, ForeignKey("smm_content.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(32), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("smm_content_assets.id", ondelete="SET NULL"), nullable=True)
    text_snapshot = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default=SmmPublicationStatus.APPROVED.value, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    approved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    requested_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    external_id = Column(String(256), nullable=True)
    external_url = Column(String(1024), nullable=True)
    metrics_json = Column(JSON, nullable=True)
    metrics_updated_at = Column(DateTime(timezone=True), nullable=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    idempotency_key = Column(String(128), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class SmmPublishLog(Base):
    """Аудит публикаций — пишется при каждой попытке (успех/ошибка), в т.ч.
    автоматических из плана."""

    __tablename__ = "smm_publish_logs"

    id = Column(Integer, primary_key=True, index=True)
    content_id = Column(Integer, ForeignKey("smm_content.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="error")
    external_id = Column(String(256), nullable=True)
    external_url = Column(String(1024), nullable=True)
    error = Column(Text, nullable=True)
    published_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ── Умные таблицы (Smart Tables) ──────────────────────────────────────
# Phase 1: ядро грида + персистенция. См. docs/smart-tables-architecture.md.
# UI/AI не пишут в cells напрямую — только через OperationExecutor
# (app/services/smart_tables/executor.py), который ведёт operation log
# с инвертированными операциями для undo.

class SmartTableWorkbook(Base):
    __tablename__ = "smart_table_workbooks"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])
    members = relationship("SmartTableMember", back_populates="workbook", cascade="all, delete-orphan")
    sheets = relationship(
        "SmartTableSheet", back_populates="workbook", cascade="all, delete-orphan", order_by="SmartTableSheet.position"
    )


class SmartTableMember(Base):
    __tablename__ = "smart_table_members"

    workbook_id = Column(Integer, ForeignKey("smart_table_workbooks.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    role = Column(String(20), nullable=False, default="viewer")  # owner|editor|viewer

    workbook = relationship("SmartTableWorkbook", back_populates="members")
    user = relationship("User")


class SmartTableSheet(Base):
    __tablename__ = "smart_table_sheets"

    id = Column(Integer, primary_key=True, index=True)
    workbook_id = Column(Integer, ForeignKey("smart_table_workbooks.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    position = Column(Float, nullable=False)
    frozen_rows = Column(Integer, nullable=False, default=0)
    frozen_columns = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    workbook = relationship("SmartTableWorkbook", back_populates="sheets")
    columns_ = relationship(
        "SmartTableColumn", back_populates="sheet", cascade="all, delete-orphan", order_by="SmartTableColumn.position"
    )
    rows = relationship(
        "SmartTableRow", back_populates="sheet", cascade="all, delete-orphan", order_by="SmartTableRow.position"
    )


class SmartTableColumn(Base):
    __tablename__ = "smart_table_columns"

    id = Column(Integer, primary_key=True, index=True)
    sheet_id = Column(Integer, ForeignKey("smart_table_sheets.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    position = Column(Float, nullable=False)
    type = Column(String(20), nullable=False, default="text")
    width = Column(Integer, nullable=False, default=160)
    config = Column(JSON, nullable=False, default=dict)

    sheet = relationship("SmartTableSheet", back_populates="columns_")


class SmartTableRow(Base):
    __tablename__ = "smart_table_rows"

    id = Column(Integer, primary_key=True, index=True)
    sheet_id = Column(Integer, ForeignKey("smart_table_sheets.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Float, nullable=False)
    height = Column(Integer, nullable=False, default=32)
    cells_snapshot = Column(JSON, nullable=False, default=dict)  # {columnId: computedValue} — быстрое чтение грида

    sheet = relationship("SmartTableSheet", back_populates="rows")
    cells = relationship("SmartTableCell", back_populates="row", cascade="all, delete-orphan")


class SmartTableCell(Base):
    __tablename__ = "smart_table_cells"
    __table_args__ = (UniqueConstraint("row_id", "column_id", name="uq_smart_table_cell_row_column"),)

    id = Column(Integer, primary_key=True, index=True)
    row_id = Column(Integer, ForeignKey("smart_table_rows.id", ondelete="CASCADE"), nullable=False, index=True)
    column_id = Column(Integer, ForeignKey("smart_table_columns.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_value = Column(Text, nullable=True)
    formula = Column(Text, nullable=True)
    computed_value = Column(JSON, nullable=True)
    cell_metadata = Column("metadata", JSON, nullable=False, default=dict)
    formatting = Column(JSON, nullable=False, default=dict)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    row = relationship("SmartTableRow", back_populates="cells")
    column = relationship("SmartTableColumn")


class SmartTableOperationLog(Base):
    __tablename__ = "smart_table_operation_log"

    id = Column(Integer, primary_key=True, index=True)
    sheet_id = Column(Integer, ForeignKey("smart_table_sheets.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    operation = Column(JSON, nullable=False)
    inverse_operation = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    sheet = relationship("SmartTableSheet")
    user = relationship("User")


# ── LEGO — Ленинец (изолированный bounded context) ───────────────────────────
# Не связан с Student / Group / Program / LessonAttendance Академии.
# Общие сущности: User (тренер), finance_targets / finance_transactions, audit (action_log).
# Статусы хранятся строками (без нативных enum), чтобы не плодить DDL-типы.

LEGO_STUDENT_ACTIVE = "active"
LEGO_STUDENT_ARCHIVED = "archived"
LEGO_LESSON_PLANNED = "planned"
LEGO_LESSON_COMPLETED = "completed"
LEGO_LESSON_CANCELLED = "cancelled"
LEGO_LESSON_REGULAR = "regular"
LEGO_LESSON_MAKEUP = "makeup"
LEGO_PERIOD_MONTHLY = "monthly"
LEGO_TARGET_CODE = "leninets"


class LegoStudent(Base):
    """Ребёнок LEGO-направления. Не является Student Академии."""

    __tablename__ = "lego_students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(256), nullable=False, index=True)
    birth_date = Column(Date, nullable=True)
    parent_name = Column(String(256), nullable=True)
    parent_phone = Column(String(32), nullable=True, index=True)
    secondary_phone = Column(String(32), nullable=True)
    comment = Column(Text, nullable=True)
    start_date = Column(Date, nullable=False)
    status = Column(String(16), nullable=False, default=LEGO_STUDENT_ACTIVE, index=True)

    # Платёжный план (monthly на первом этапе).
    payment_amount = Column(Numeric(12, 2), nullable=True)
    payment_period = Column(String(16), nullable=False, default=LEGO_PERIOD_MONTHLY)
    payment_active = Column(Boolean, nullable=False, default=True, index=True)
    paid_until = Column(Date, nullable=True)
    next_payment_date = Column(Date, nullable=True, index=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class LegoGroup(Base):
    __tablename__ = "lego_groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    location = Column(String(128), nullable=False, default="Ленинец")  # устарело: см. branch_id
    branch_id = Column(Integer, ForeignKey("lego_branches.id"), nullable=True, index=True)
    weekday = Column(Integer, nullable=True)  # 0 = понедельник
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    status = Column(String(16), nullable=False, default=LEGO_STUDENT_ACTIVE, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    trainer = relationship("User", foreign_keys=[trainer_id])
    branch = relationship("LegoBranch")


class LegoGroupStudent(Base):
    __tablename__ = "lego_group_students"

    id = Column(Integer, primary_key=True, index=True)
    lego_group_id = Column(Integer, ForeignKey("lego_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lego_student_id = Column(Integer, ForeignKey("lego_students.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = Column(Date, nullable=False)
    left_at = Column(Date, nullable=True)

    group = relationship("LegoGroup")
    student = relationship("LegoStudent")


class LegoLesson(Base):
    """Конкретное занятие. Существует независимо от количества детей и посещаемости."""

    __tablename__ = "lego_lessons"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("lego_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    trainer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(16), nullable=False, default=LEGO_LESSON_PLANNED, index=True)
    lesson_type = Column(String(16), nullable=False, default=LEGO_LESSON_REGULAR, server_default=LEGO_LESSON_REGULAR, index=True)
    comment = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("LegoGroup")
    trainer = relationship("User", foreign_keys=[trainer_id])


class LegoAttendance(Base):
    __tablename__ = "lego_attendance"
    __table_args__ = (
        UniqueConstraint("lesson_id", "student_id", name="uq_lego_attendance_lesson_student"),
    )

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("lego_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("lego_students.id", ondelete="CASCADE"), nullable=False, index=True)
    attended = Column(Boolean, nullable=False, default=False)
    comment = Column(Text, nullable=True)
    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    marked_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    lesson = relationship("LegoLesson")
    student = relationship("LegoStudent")


class LegoPayment(Base):
    __tablename__ = "lego_payments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("lego_students.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("lego_events.id"), nullable=True, index=True)  # разовая оплата мастер-класса
    amount = Column(Numeric(12, 2), nullable=False)
    payment_date = Column(Date, nullable=False, index=True)
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    paid_until = Column(Date, nullable=True)
    finance_transaction_id = Column(Integer, ForeignKey("finance_transactions.id"), nullable=True, unique=True)
    # Защита от двойного проведения при повторной отправке одного и того же запроса.
    idempotency_key = Column(String(128), nullable=True, unique=True)
    comment = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("LegoStudent")
    finance_transaction = relationship("FinanceTransaction")


class LegoBranch(Base):
    """Филиал LEGO. Каждый филиал пишет доходы в свой finance target."""

    __tablename__ = "lego_branches"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(256), nullable=False)
    finance_target_id = Column(Integer, ForeignKey("finance_targets.id"), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    finance_target = relationship("FinanceTarget")


class LegoEvent(Base):
    """Разовый мастер-класс: дата, цена, вместимость. Не группа и не курс."""

    __tablename__ = "lego_events"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("lego_branches.id"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    event_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    price = Column(Numeric(12, 2), nullable=True)
    capacity = Column(Integer, nullable=True)
    status = Column(String(16), nullable=False, default=LEGO_LESSON_PLANNED, index=True)
    comment = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    branch = relationship("LegoBranch")


class LegoEventRegistration(Base):
    __tablename__ = "lego_event_registrations"
    __table_args__ = (
        UniqueConstraint("event_id", "student_id", name="uq_lego_event_registration"),
    )

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("lego_events.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("lego_students.id", ondelete="CASCADE"), nullable=False, index=True)
    attended = Column(Boolean, nullable=False, default=False)
    paid = Column(Boolean, nullable=False, default=False)
    payment_id = Column(Integer, ForeignKey("lego_payments.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    event = relationship("LegoEvent")
    student = relationship("LegoStudent")


class AccountingProfile(Base):
    __tablename__ = "accounting_profiles"
    ens = Column(JSON)
    __table_args__ = (UniqueConstraint("owner_id", "inn", "year", name="uq_accounting_profile_year"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    inn = Column(String(12), nullable=False)
    year = Column(Integer, nullable=False)
    settings = Column(JSON, nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    last_check = Column(Date, nullable=True)


class AccountingTask(Base):
    __tablename__ = "accounting_tasks"
    enp = Column(JSON)
    __table_args__ = (UniqueConstraint("profile_id", "code", name="uq_accounting_task_code"),)

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("accounting_profiles.id"), nullable=False)
    code = Column(String(100), nullable=False)
    title = Column(String(180), nullable=False)
    kind = Column(String(16), nullable=False)
    channel = Column(String(16), nullable=False)
    due = Column(Date, nullable=False, index=True)
    reason = Column(Text, nullable=False)
    state = Column(String(16), nullable=False, default="open")
    amount = Column(Numeric(16, 2))
    revision = Column(Integer, nullable=False, default=1)
    active = Column(Boolean, nullable=False, default=True)


class AccountingEvent(Base):
    __tablename__ = "accounting_events"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("accounting_tasks.id"), nullable=False, index=True)
    state = Column(String(16), nullable=False)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    file_type = Column(String(4))
    content = Column(LargeBinary)


class BookVoucher(Base):
    """Append-only source documents. Money in lines is integer kopecks."""
    __tablename__ = "book_vouchers"
    __table_args__ = (
        UniqueConstraint("profile_id", "request_key", name="uq_book_request"),
        UniqueConstraint("reverses_id", name="uq_book_reversal"),
    )

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("accounting_profiles.id"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    request_key = Column(String(72), nullable=False)
    kind = Column(String(16), nullable=False)
    day = Column(Date, nullable=False)
    number = Column(String(120), nullable=False)
    memo = Column(Text, nullable=False)
    party = Column(String(200), nullable=False)
    project = Column(String(180), nullable=False)
    lines = Column(JSON, nullable=False)
    source = Column(JSON)
    reverses_id = Column(Integer, ForeignKey("book_vouchers.id"))
    attached_type = Column(String(4))
    attachment = Column(LargeBinary)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class BookPackage(Base):
    """An immutable preparation snapshot, never proof of submission."""
    __tablename__ = "book_packages"
    __table_args__ = (UniqueConstraint("task_id", "digest", name="uq_book_package"),)

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("accounting_tasks.id"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    digest = Column(String(64), nullable=False)
    workbook = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

class BookFeed(Base):
    """Server-enrolled, verified bank account scope. Never inferred from a form INN alone."""
    __tablename__ = "book_feeds"
    profile_id = Column(Integer, ForeignKey("accounting_profiles.id"), primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    identity = Column(String(64), nullable=False, unique=True)
    mask = Column(String(4), nullable=False)
    checked = Column(DateTime(timezone=True))
    rules = Column(JSON)
    attempted = Column(DateTime(timezone=True))
    error = Column(String(32))
    through = Column(Date)
    revision = Column(Integer, nullable=False, default=0)


class BookMovement(Base):
    __tablename__ = "book_movements"
    __table_args__ = (
        UniqueConstraint("profile_id","transaction_key",name="uq_book_bank_transaction"),
        UniqueConstraint("profile_id","payment_key",name="uq_book_bank_payment"),
    )
    id = Column(Integer,primary_key=True)
    profile_id = Column(Integer, ForeignKey("book_feeds.profile_id"), nullable=False)
    transaction_key = Column(String(64),nullable=False)
    payment_key = Column(String(64))
    data = Column(JSON,nullable=False)


class SmmObservation(Base):
    __tablename__ = "smm_observations"

    project_id = Column(Integer, ForeignKey("smm_projects.id", ondelete="CASCADE"), primary_key=True)
    channel = Column(String(32), primary_key=True)
    source = Column(String(128), primary_key=True)
    external_id = Column(String(256), primary_key=True)
    published_at = Column(DateTime(timezone=True), nullable=False)
    metrics_updated_at = Column(DateTime(timezone=True), nullable=False)
    metrics_json = Column(JSON, nullable=False)
    history = Column(JSON, nullable=False, default=dict)

    @property
    def external_url(self):
        if self.channel == "telegram":
            return f"https://t.me/{self.source}/{self.external_id}"
        return None
