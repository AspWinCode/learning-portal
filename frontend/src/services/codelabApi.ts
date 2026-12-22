import { api } from './api/client';
import type { AuthoringSummary } from './kodexApi';

// ─── Прогресс ученика на Codelab (методист/тренер/родитель) ────────────────────

export interface CodelabQuizAttempt {
  id: number; created_at: string; score: number | null;
  questions: Array<{ title: string; selected: string[]; correct: string[]; is_correct: boolean }>;
}
export interface CodelabInteractiveProgress {
  updated_at?: string | null; revision?: string | null;
  practice_total: number; practice_passed: number; project_total: number; project_passed: number;
  stage_total: number; stages_completed: number;
  stages?: Array<{ label: string; completed: boolean; attempts: number; answer?: string | null; last_error_answer?: string | null }>;
  questions: Array<{ id: string; title: string; answer?: string | null; last_checked_answer?: string | null; last_error_answer?: string | null; attempts: number; hints_used: number; is_correct?: boolean | null }>;
  explanation?: string | null; rubric_selected: string[]; exam_score?: number | null; exam_total?: number; official?: false;
}
export interface CodelabItemProgress {
  item_id: number; title: string; type: string; completed: boolean; completed_at?: string | null;
  parent_title?: string | null; required?: boolean | null; attempts: number; step_checks: boolean[];
  step_total: number; last_verdict: string | null; last_score: number | null; best_score?: number | null;
  quiz_attempts?: CodelabQuizAttempt[]; quiz_attempts_truncated?: boolean;
  is_interactive_lecture?: boolean; interactive_practice?: CodelabInteractiveProgress | null;
}
export interface CodelabCourseProgress {
  course_id: number;
  course_title: string;
  tasks_solved: number;
  tasks_total: number;
  points: number;
  checklist_steps_total: number;
  checklist_steps_done: number;
  required_items_total?: number | null; required_items_completed?: number | null;
  graded_items_total?: number | null; graded_items_completed?: number | null;
  theory_total?: number | null; theory_completed?: number | null;
  native_quiz_total?: number | null; native_quiz_attempted?: number | null;
  topics_total?: number | null; topics_completed?: number | null;
  items?: CodelabItemProgress[];
}
export interface CodelabSubmission {
  id: number;
  task_title: string;
  course_id?: number | null;
  verdict: string | null;
  status: string;
  created_at: string;
}

export interface CodelabStudentProgress {
  started: boolean;
  scope_limited?: boolean; scope_notice?: string | null;
  points_total: number;
  rank_name: string | null;
  courses: CodelabCourseProgress[];
  recent_submissions: CodelabSubmission[];
  checklist_steps_total: number;
  checklist_steps_done: number;
}

export const getStudentCodelabProgress = (studentId: number): Promise<CodelabStudentProgress> =>
  api.get(`/codelab/students/${studentId}/progress`).then((r) => r.data);

// ─── Студия методиста / кабинет преподавателя — прокси в Codelab ──────────────
// Портал ничего не хранит, только прокидывает в /api/lms-admin/** Codelab.
// Поля намеренно `any`-подобные там, где Codelab сам валидирует форму —
// дублировать его схему здесь один в один не даёт защиты, только рассинхрон.

export interface CodelabCourse {
  id: number;
  slug: string | null;
  title: string;
  description: string | null;
  status: string;
  is_archived: boolean;
}

export interface CodelabDraftStatus {
  course_id: number;
  active_version_number: number | null;
  draft_version_number: number | null;
  has_unpublished_changes: boolean;
}

export interface CodelabValidationError {
  item_id: number | null;
  code: string;
  message: string;
}

export interface CodelabCourseValidation {
  valid: boolean;
  errors: CodelabValidationError[];
  warnings: CodelabValidationError[];
}

export interface CodelabPackageImportPreview {
  valid: boolean;
  course_title: string;
  module_title: string;
  nodes: number;
  lessons: number;
  lectures: number;
  quizzes: number;
  snap_tasks: number;
  assets: number;
  missing_assets: string[];
  errors: string[];
  warnings: string[];
}

export interface CodelabPackageImportResult {
  course_id: number;
  created_items: number;
  uploaded_assets: number;
  asset_urls: Record<string, string>;
  published: boolean;
}

// 4 фиксированных структурных уровня — каждый следующий только внутри
// предыдущего (app/services/tree_rules.py в Codelab); контент лежит на любом
// из них или в корне курса.
export type CodelabStructuralType = 'module' | 'submodule' | 'topic' | 'subtopic';
export const CODELAB_STRUCTURAL_TYPES: CodelabStructuralType[] = ['module', 'submodule', 'topic', 'subtopic'];
export const CODELAB_STRUCTURAL_LABEL: Record<CodelabStructuralType, string> = {
  module: 'Модуль', submodule: 'Занятие', topic: 'Тема', subtopic: 'Подтема',
};
// Прямой дочерний структурный уровень для каждого — null у "module" (верхний уровень).
export const CODELAB_CHILD_STRUCTURAL_TYPE: Record<CodelabStructuralType, CodelabStructuralType | null> = {
  module: 'submodule', submodule: 'topic', topic: 'subtopic', subtopic: null,
};

// Этап Snap!-задания — слева листаются, панель Snap! справа статична (см. CoursePage в Codelab).
export interface CodelabSnapAsset {
  id: string;
  kind: 'sprite' | 'background';
  filename: string;
  url: string;
  content_type: string;
  size: number;
}

export interface CodelabSnapStep {
  title: string;
  content: string;
  assets?: CodelabSnapAsset[];
}

// Вопрос теста (type=quiz) — один тип, несколько правильных ответов (checkbox).
// Живёт прямо на элементе дерева, не в отдельном банке (без переиспользования
// между тестами — решение владельца продукта 2026-09-23).
export interface CodelabQuizOption {
  text: string;
  correct: boolean;
}

export interface CodelabQuizQuestion {
  text: string;
  options: CodelabQuizOption[];
  kind?: 'choice' | 'short_text';
  accepted_answers?: string[];
  case_sensitive?: boolean;
  ignore_spaces?: boolean;
}

export interface CodelabLearningItem {
  id: number;
  type: string;
  title: string;
  description: string | null;
  content: string | null;
  parent_id: number | null;
  is_required: boolean;
  weight: number;
  position: number;
  unlock_rules: Record<string, unknown>;
  problem_revision_id: number | null;
  is_archived: boolean;
  steps: CodelabSnapStep[] | null;
  quiz_questions: CodelabQuizQuestion[] | null;
  oge_answer?: { answer: string; checker?: string; accepted_answers?: string[]; case_sensitive?: boolean; ignore_spaces?: boolean; tolerance?: number | null; explanation?: string | null } | null;
  oge_max_attempts?: number | null;
  oge_allow_retry_after_success?: boolean;
  oge_show_result_immediately?: boolean;
  oge_show_correct_answer?: boolean;
  due_at: string | null; // только для type="project" — срок сдачи
  children: CodelabLearningItem[];
}

// ─── Проект с ручной проверкой (файлы ученика) ─────────────────────────────────

export interface CodelabProjectFileComment {
  id: number;
  author_id: number;
  author_full_name: string;
  body: string;
  created_at: string;
}

export interface CodelabProjectFile {
  id: number;
  original_filename: string;
  content_type: string;
  size: number;
  uploaded_at: string;
  comments: CodelabProjectFileComment[];
}

export interface CodelabProjectAttemptSummary {
  id: number;
  attempt_number: number;
  status: string;
  submitted_at: string | null;
  score: number | null;
}

export interface CodelabProjectSubmission {
  id: number;
  learning_item_id: number;
  attempt_number: number;
  status: 'draft' | 'submitted' | 'needs_revision' | 'accepted';
  submitted_at: string | null;
  reviewed_at: string | null;
  score: number | null;
  review_comment: string | null;
  due_at: string | null;
  is_overdue: boolean;
  files: CodelabProjectFile[];
  history: CodelabProjectAttemptSummary[];
}

export interface CodelabProjectSubmissionReview extends CodelabProjectSubmission {
  student_external_ref: string;
  student_full_name: string;
  item_title: string;
}

// Элемент сквозного списка /trainer/pending-reviews — та же сдача, с контекстом
// курса/проекта, чтобы можно было сразу открыть review-эндпоинты (которым нужны
// course_id + item_id). Ничего не хранится локально — чистая агрегация.
export interface CodelabPendingReview extends CodelabProjectSubmissionReview {
  course_id: number;
  course_title: string;
  item_id: number;
}

// Тесты — видимые ученику (примеры) и скрытые (только для проверки).
export interface CodelabProblemTest {
  input: string;
  expected: string;
  is_hidden: boolean;
}

export interface CodelabTask {
  id: number;
  title: string;
  statement: string;
  input_format: string | null;
  output_format: string | null;
  tests: CodelabProblemTest[];
}

export interface CodelabSubmissionReview {
  submission_id: number;
  student_external_ref: string;
  student_full_name: string;
  item_title: string;
  code: string;
  status: string;
  verdict: string | null;
  score: number | null;
  manual_score_override: number | null;
  manual_comment: string | null;
  created_at: string;
  history?: Array<Record<string, unknown>>;
}

export interface CodelabTrainerSubmission extends CodelabSubmissionReview {
  submission_type: 'task' | 'project';
  course_id: number;
  course_title: string;
  item_id: number | null;
  item_title: string;
  submission_id: number;
  student_external_ref: string;
  student_full_name: string;
  group_id: number | null;
  group_name: string | null;
  attempt_number?: number;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  review_comment?: string | null;
  is_overdue?: boolean;
  files?: CodelabProjectFile[];
}

export interface CodelabSystemStatus {
  generated_at: string;
  queue: {
    queued_count: number;
    running_count: number;
    oldest_queued_age_seconds: number | null;
    worker_likely_stalled: boolean;
  };
  errors: { system_errors_last_24h: number };
  storage: { uploads_size_bytes: number; disk_free_bytes: number; disk_total_bytes: number };
}

export interface CodelabCourseOverview {
  course_id: number;
  enrolled_count: number;
  completed_count: number;
  completion_percent: number;
  avg_score: number;
  median_score: number;
  total_attempts: number;
  overdue_count: number;
}

export interface CodelabTaskDifficulty {
  item_id: number;
  title: string;
  attempts_total: number;
  students_attempted: number;
  students_solved: number;
  students_not_attempted: number;
  failure_rate_percent: number;
  avg_attempts_to_solve: number | null;
  most_common_failure_verdict: string | null;
}

export interface CodelabCourseAnalytics {
  generated_at: string;
  overview: CodelabCourseOverview;
  tasks: CodelabTaskDifficulty[];
  stuck_students: CodelabStuckStudent[];
  ege_tasks: Array<{ item_id: number; title: string; students_attempted: number; correct_count: number; incorrect_count: number; correct_rate_percent: number; avg_attempts: number | null; last_attempt_at: string | null }>;
  ege_overview: { total_tasks: number; solved_tasks: number; avg_correct_rate_percent: number; total_attempts: number };
}

export interface CodelabStuckStudent {
  user_id: number;
  student_external_ref: string;
  student_full_name: string;
  checklist_steps_total: number;
  checklist_steps_done: number;
  failed_attempts: number;
  overdue: boolean;
  last_activity_at: string | null;
  reason: string;
}

export interface CodelabStudentReminder {
  student_id: number;
  sent_at: string;
}

export interface CodelabUser {
  id: number;
  external_ref: string;
  full_name: string;
  role: string;
  is_blocked: boolean;
  last_login_at: string | null;
}

export interface CodelabLoginEvent {
  created_at: string;
}

const B = '/codelab/admin';

export const codelabStudioApi = {
  previewImportTasks: async (courseId: number, file: File, taskType: 'oge_task' | 'ege_task') => {
    const form = new FormData(); form.append('file', file);
    return (await api.post(`${B}/courses/${courseId}/import-tasks/preview`, form, { params: { task_type: taskType }, headers: { 'Content-Type': 'multipart/form-data' } })).data;
  },
  importTasks: async (courseId: number, file: File, taskType: 'oge_task' | 'ege_task') => {
    const form = new FormData(); form.append('file', file);
    return (await api.post(`${B}/courses/${courseId}/import-tasks`, form, { params: { task_type: taskType }, headers: { 'Content-Type': 'multipart/form-data' } })).data;
  },
  listCourses: (): Promise<CodelabCourse[]> => api.get(`${B}/courses`).then((r) => r.data),
  createCourse: (p: { title: string; slug?: string; description?: string }): Promise<CodelabCourse> =>
    api.post(`${B}/courses`, p).then((r) => r.data),
  updateCourse: (courseId: number, p: { title?: string; slug?: string; description?: string }): Promise<CodelabCourse> =>
    api.put(`${B}/courses/${courseId}`, p).then((r) => r.data),
  archiveCourse: (courseId: number, archived: boolean): Promise<CodelabCourse> =>
    api.put(`${B}/courses/${courseId}/archive`, { archived }).then((r) => r.data),
  deleteCourse: (courseId: number): Promise<void> => api.delete(`${B}/courses/${courseId}`).then(() => undefined),
  createTask: (courseId: number, p: Record<string, unknown>): Promise<CodelabTask> =>
    api.post(`${B}/courses/${courseId}/tasks`, p).then((r) => r.data),
  getTask: (taskId: number): Promise<CodelabTask> => api.get(`${B}/tasks/${taskId}`).then((r) => r.data),
  updateTask: (taskId: number, p: Record<string, unknown>, publish = false): Promise<CodelabTask> =>
    api.put(`${B}/tasks/${taskId}`, p, { params: { publish } }).then((r) => r.data),
  createItem: (courseId: number, p: Record<string, unknown>, publish = false): Promise<CodelabLearningItem> =>
    api.post(`${B}/courses/${courseId}/items`, p, { params: { publish } }).then((r) => r.data),
  updateItem: (itemId: number, p: Record<string, unknown>, publish = false): Promise<CodelabLearningItem> =>
    api.put(`${B}/items/${itemId}`, p, { params: { publish } }).then((r) => r.data),
  deleteItem: (itemId: number, publish = false): Promise<void> => api.delete(`${B}/items/${itemId}`, { params: { publish } }).then(() => undefined),
  archiveItem: (itemId: number, archived: boolean, publish = false): Promise<CodelabLearningItem> =>
    api.put(`${B}/items/${itemId}/archive`, { archived }, { params: { publish } }).then((r) => r.data),
  getTree: (courseId: number): Promise<CodelabLearningItem[]> => api.get(`${B}/courses/${courseId}/tree`).then((r) => r.data),
  // /tree отдаёт лёгкие узлы без content/steps/quiz_questions/oge_answer —
  // полный элемент (для диалога редактирования) только отсюда.
  getItem: (itemId: number): Promise<CodelabLearningItem> => api.get(`${B}/items/${itemId}`).then((r) => r.data),
  reorderItems: (courseId: number, parentId: number | null, itemIds: number[], publish = false): Promise<CodelabLearningItem[]> =>
    api.put(`${B}/courses/${courseId}/items/reorder`, { parent_id: parentId, item_ids: itemIds }, { params: { publish } }).then((r) => r.data),
  getDraftStatus: (courseId: number): Promise<CodelabDraftStatus> => api.get(`${B}/courses/${courseId}/draft-status`).then((r) => r.data),
  restoreDraft: (courseId: number): Promise<CodelabDraftStatus> => api.post(`${B}/courses/${courseId}/restore-draft`).then((r) => r.data),
  getValidation: (courseId: number): Promise<CodelabCourseValidation> => api.get(`${B}/courses/${courseId}/validation`).then((r) => r.data),
  publishCourse: (courseId: number): Promise<CodelabCourse> => api.post(`${B}/courses/${courseId}/publish`).then((r) => r.data),
  unpublishCourse: (courseId: number): Promise<CodelabCourse> => api.post(`${B}/courses/${courseId}/unpublish`).then((r) => r.data),
  previewImportPackage: (courseId: number, packageFile: File, assetFiles: File[]): Promise<CodelabPackageImportPreview> => {
    const form = new FormData();
    form.append('package', packageFile);
    assetFiles.forEach((file) => form.append('assets', file));
    return api.post(`${B}/courses/${courseId}/import-package/preview`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    }).then((r) => r.data);
  },
  importPackage: (courseId: number, packageFile: File, assetFiles: File[], publish = false): Promise<CodelabPackageImportResult> => {
    const form = new FormData();
    form.append('package', packageFile);
    assetFiles.forEach((file) => form.append('assets', file));
    return api.post(`${B}/courses/${courseId}/import-package`, form, {
      params: { publish },
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    }).then((r) => r.data);
  },

  listSubmissions: (courseId: number): Promise<CodelabSubmissionReview[]> =>
    api.get(`${B}/courses/${courseId}/submissions`).then((r) => r.data),
  gradeSubmission: (courseId: number, submissionId: number, score: number, comment: string) =>
    api.put(`${B}/courses/${courseId}/submissions/${submissionId}/grade`, { score, comment }).then((r) => r.data),
  rerunSubmissions: (courseId: number, submissionIds: number[]): Promise<{ requeued: number }> =>
    api.post(`${B}/courses/${courseId}/submissions/rerun`, { submission_ids: submissionIds }).then((r) => r.data),
  getAnalytics: (courseId: number): Promise<CodelabCourseAnalytics> =>
    api.get(`${B}/courses/${courseId}/analytics`).then((r) => r.data),
  getSystemStatus: (): Promise<CodelabSystemStatus> => api.get(`${B}/status`).then((r) => r.data),

  listProjectSubmissions: (courseId: number, itemId: number): Promise<CodelabProjectSubmissionReview[]> =>
    api.get(`${B}/courses/${courseId}/projects/${itemId}/submissions`).then((r) => r.data),
  getProjectSubmission: (courseId: number, itemId: number, submissionId: number): Promise<CodelabProjectSubmission> =>
    api.get(`${B}/courses/${courseId}/projects/${itemId}/submissions/${submissionId}`).then((r) => r.data),
  commentProjectFile: (courseId: number, itemId: number, submissionId: number, fileId: number, body: string): Promise<CodelabProjectFileComment> =>
    api.post(`${B}/courses/${courseId}/projects/${itemId}/submissions/${submissionId}/files/${fileId}/comments`, { body }).then((r) => r.data),
  reviewProjectSubmission: (
    courseId: number, itemId: number, submissionId: number,
    decision: 'accepted' | 'needs_revision', score: number | null, comment: string,
  ): Promise<CodelabProjectSubmission> =>
    api.put(`${B}/courses/${courseId}/projects/${itemId}/submissions/${submissionId}/review`, { decision, score, comment }).then((r) => r.data),
  remindProjectSubmission: (courseId: number, itemId: number, submissionId: number): Promise<void> =>
    api.post(`${B}/courses/${courseId}/projects/${itemId}/submissions/${submissionId}/remind`).then(() => undefined),
  remindCourseStudent: (courseId: number, studentId: number, reason: string): Promise<void> =>
    api.post(`${B}/courses/${courseId}/students/${studentId}/remind`, { reason }).then(() => undefined),
  listCourseStudentReminders: (courseId: number): Promise<CodelabStudentReminder[]> =>
    api.get(`${B}/courses/${courseId}/student-reminders`).then((r) => r.data),
  listPendingReviews: (): Promise<CodelabPendingReview[]> =>
    api.get('/codelab/trainer/pending-reviews').then((r) => r.data),
  listTrainerSubmissions: (): Promise<CodelabTrainerSubmission[]> =>
    api.get('/codelab/trainer/submissions').then((r) => r.data),
  // Bearer-токен идёт заголовком (см. api/client.ts), не cookie — обычная
  // <a href="..."> ссылка на этот эндпоинт получила бы 401, поэтому качаем
  // через axios (responseType: 'blob') и триггерим сохранение сами.
  downloadProjectFile: async (courseId: number, itemId: number, submissionId: number, fileId: number): Promise<void> => {
    const response = await api.get(
      `${B}/courses/${courseId}/projects/${itemId}/submissions/${submissionId}/files/${fileId}/download`,
      { responseType: 'blob' },
    );
    const disposition = String(response.headers['content-disposition'] || '');
    const match = disposition.match(/filename\*=UTF-8''([^;]+)|filename="([^"]+)"/);
    const filename = match ? decodeURIComponent(match[1] || match[2] || 'file') : 'file';
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },

  listUsers: (q?: string): Promise<CodelabUser[]> =>
    api.get(`${B}/users`, { params: q ? { q } : undefined }).then((r) => r.data),
  setUserBlocked: (userId: number, blocked: boolean): Promise<CodelabUser> =>
    api.put(`${B}/users/${userId}/block`, { blocked }).then((r) => r.data),
  terminateUserSessions: (userId: number): Promise<CodelabUser> =>
    api.post(`${B}/users/${userId}/terminate-sessions`).then((r) => r.data),
  getUserLoginHistory: (userId: number): Promise<CodelabLoginEvent[]> =>
    api.get(`${B}/users/${userId}/login-history`).then((r) => r.data),

  uploadFile: (file: File): Promise<{ url: string; content_type: string; size: number }> => {
    const form = new FormData();
    form.append('file', file);
    return api.post(`${B}/uploads`, form).then((r) => r.data);
  },
  uploadTaskAttachment: (file: File): Promise<{ url: string }> => {
    const form = new FormData();
    form.append('file', file);
    return api.post(`${B}/uploads`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then((r) => r.data);
  },

  // Для карточки на MethodistHubPage — статусов "на ревью"/"правки" у Codelab нет, всегда 0.
  authoringSummary: async (): Promise<AuthoringSummary> => {
    const courses = await api.get(`${B}/courses`).then((r) => r.data as CodelabCourse[]);
    const active = courses.filter((c) => c.status === 'published').length;
    const draft = courses.filter((c) => c.status !== 'published' && c.status !== 'archived').length;
    return { direction: 'codelab', total: active + draft, active, in_review: 0, changes_requested: 0, draft };
  },
};
