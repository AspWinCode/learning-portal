from typing import List, Optional

from pydantic import BaseModel, Field

# ─── Прогресс ученика на Codelab (методист/тренер/родитель) ────────────────────


class CodelabQuizQuestionProgress(BaseModel):
    title: str
    selected: list[str] = Field(default_factory=list)
    correct: list[str] = Field(default_factory=list)
    is_correct: bool


class CodelabQuizAttemptProgress(BaseModel):
    id: int
    created_at: str
    score: Optional[float] = None
    questions: list[CodelabQuizQuestionProgress] = Field(default_factory=list)


class CodelabInteractiveQuestionProgress(BaseModel):
    id: str
    title: str
    answer: Optional[str] = None
    last_checked_answer: Optional[str] = None
    last_error_answer: Optional[str] = None
    attempts: int = 0
    hints_used: int = 0
    is_correct: Optional[bool] = None


class CodelabInteractiveStageProgress(BaseModel):
    label: str
    completed: bool
    attempts: int = 0
    answer: Optional[str] = None
    last_error_answer: Optional[str] = None


class CodelabInteractiveProgress(BaseModel):
    updated_at: Optional[str] = None
    revision: Optional[str] = None
    practice_total: int = 0
    practice_passed: int = 0
    project_total: int = 0
    project_passed: int = 0
    stage_total: int = 0
    stages_completed: int = 0
    stages: list[CodelabInteractiveStageProgress] = Field(default_factory=list)
    questions: list[CodelabInteractiveQuestionProgress] = Field(default_factory=list)
    explanation: Optional[str] = None
    rubric_selected: list[str] = Field(default_factory=list)
    exam_score: Optional[float] = None
    exam_total: int = 0
    official: bool = False


class CodelabItemProgress(BaseModel):
    item_id: int
    title: str
    type: str
    completed: bool = False
    completed_at: Optional[str] = None
    parent_title: Optional[str] = None
    required: Optional[bool] = None
    attempts: int = 0
    step_checks: list[bool] = Field(default_factory=list)
    step_total: int = 0
    last_verdict: Optional[str] = None
    last_score: Optional[float] = None
    best_score: Optional[float] = None
    quiz_attempts: list[CodelabQuizAttemptProgress] = Field(default_factory=list)
    quiz_attempts_truncated: bool = False
    is_interactive_lecture: bool = False
    interactive_practice: Optional[CodelabInteractiveProgress] = None


class CodelabCourseProgress(BaseModel):
    course_id: int
    course_title: str
    tasks_solved: int = 0
    tasks_total: int = 0
    points: int = 0
    checklist_steps_total: int = 0
    checklist_steps_done: int = 0
    required_items_total: Optional[int] = None
    required_items_completed: Optional[int] = None
    graded_items_total: Optional[int] = None
    graded_items_completed: Optional[int] = None
    theory_total: Optional[int] = None
    theory_completed: Optional[int] = None
    native_quiz_total: Optional[int] = None
    native_quiz_attempted: Optional[int] = None
    topics_total: Optional[int] = None
    topics_completed: Optional[int] = None
    items: list[CodelabItemProgress] = Field(default_factory=list)

class CodelabSubmission(BaseModel):
    id: int
    task_title: str
    course_id: Optional[int] = None
    # Статусы Judge согласно ТЗ (JDG-004): Accepted, Wrong Answer,
    # Time Limit Exceeded, Memory Limit Exceeded, Runtime Error,
    # Compilation Error, Presentation Error, Security Violation, Internal Error.
    verdict: Optional[str] = None
    status: str
    created_at: str


class CodelabStudentProgress(BaseModel):
    started: bool = True
    scope_limited: bool = False
    scope_notice: Optional[str] = None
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
