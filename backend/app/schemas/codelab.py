from typing import List, Optional

from pydantic import BaseModel

# ─── Прогресс ученика на Codelab (методист/тренер/родитель) ────────────────────


class CodelabCourseProgress(BaseModel):
    course_id: int
    course_title: str
    tasks_solved: int = 0
    tasks_total: int = 0
    points: int = 0
    checklist_steps_total: int = 0
    checklist_steps_done: int = 0
    items: List[dict] = []


class CodelabSubmission(BaseModel):
    id: int
    task_title: str
    # Статусы Judge согласно ТЗ (JDG-004): Accepted, Wrong Answer,
    # Time Limit Exceeded, Memory Limit Exceeded, Runtime Error,
    # Compilation Error, Presentation Error, Security Violation, Internal Error.
    verdict: Optional[str] = None
    status: str
    created_at: str


class CodelabStudentProgress(BaseModel):
    started: bool = True
    points_total: int = 0
    rank_name: Optional[str] = None
    courses: List[CodelabCourseProgress] = []
    recent_submissions: List[CodelabSubmission] = []
    checklist_steps_total: int = 0
    checklist_steps_done: int = 0


# ─── Вебхук публикации курса — ведёт пункт витрины `codelab-<course_id>` ───────


class CodelabWebhookCourse(BaseModel):
    id: int
    slug: Optional[str] = None
    title: str
    description: Optional[str] = None
    status: Optional[str] = None


class CodelabCourseWebhook(BaseModel):
    event: str  # published | unpublished | deleted
    course: CodelabWebhookCourse


class CodelabWebhookSubmission(BaseModel):
    id: int
    course_id: int
    item_id: int
    attempt_number: int
    submitted_at: Optional[str] = None
    student_external_ref: str


class CodelabSubmissionWebhook(BaseModel):
    event: str  # project_submitted | project_resubmitted
    submission: CodelabWebhookSubmission


# ─── Студия методиста / кабинет преподавателя — проксирование admin-API Codelab ─
# Портал ничего не хранит, только прокидывает в /api/lms-admin/** Codelab
# (codelab_client.py). Поля намеренно нетипизированы построчно (dict) там, где
# Codelab и так уже валидирует форму запроса — дублировать его pydantic-схемы
# один в один здесь не даёт дополнительной защиты, только рассинхронизацию.


class CodelabCourseCreate(BaseModel):
    title: str
    slug: Optional[str] = None
    description: Optional[str] = None


class CodelabCourseUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None


class CodelabCourseArchiveIn(BaseModel):
    archived: bool


class CodelabGradeIn(BaseModel):
    score: float
    comment: str


class CodelabItemsReorderIn(BaseModel):
    parent_id: Optional[int] = None
    item_ids: List[int]


# ─── Проект с ручной проверкой (файлы ученика) ─────────────────────────────────


class CodelabProjectCommentIn(BaseModel):
    body: str


class CodelabProjectReviewIn(BaseModel):
    decision: str  # accepted | needs_revision
    score: Optional[float] = None
    comment: str
