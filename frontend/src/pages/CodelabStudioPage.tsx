import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert, Box, Button, Card, CardActionArea, CardContent, Checkbox, Chip, CircularProgress, Dialog, DialogActions, DialogContent,
  DialogTitle, Divider, FormControlLabel, IconButton, List, ListItemText, Menu, MenuItem, Paper, Select,
  Snackbar, Stack, Tab, Table, TableBody, TableCell, TableHead, TableRow, Tabs, TextField, Typography, useMediaQuery,
} from '@mui/material';
import {
  Delete as DeleteIcon, DragIndicator as DragIndicatorIcon, ExpandLess as ExpandLessIcon,
  ExpandMore as ExpandMoreIcon, MoreVert as MoreVertIcon,
  Publish as PublishIcon, UnpublishedOutlined as UnpublishIcon, AttachFile as AttachFileIcon,
  CloudUpload as CloudUploadIcon,
} from '@mui/icons-material';
import { DndContext, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { SortableContext, arrayMove, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import Layout from '../components/Layout';
import NotesEditor from '../components/NotesEditor';
import { isInteractiveLecture, parseInteractiveLecture, validateLectureFields } from '../utils/interactiveLectureFormat';
import InteractiveLectureEditor, { newInteractiveSource, validateInteractiveMarkup } from '../components/InteractiveLectureEditor';
import VisualLecture, { importVisualLecture, isVisualLecture, MAX_VISUAL_LECTURE_BYTES } from '../components/VisualLecture';
import { useAuth } from '../contexts/AuthContext';
import { getEffectiveRole, hasPermission } from '../utils/permissions';
import {
  CODELAB_CHILD_STRUCTURAL_TYPE, CODELAB_STRUCTURAL_LABEL, CodelabCourse, CodelabCourseAnalytics,
  CodelabLearningItem, CodelabLoginEvent, CodelabProblemTest, CodelabProjectSubmission, CodelabProjectSubmissionReview,
  CodelabQuizQuestion, CodelabSnapAsset, CodelabSnapStep, CodelabStructuralType,
  CodelabSubmissionReview, CodelabSystemStatus, CodelabUser, CodelabCourseValidation,
  CodelabPackageImportPreview, codelabStudioApi as api,
} from '../services/codelabApi';

const CONTENT_TYPE_LABEL: Record<string, string> = {
  theory: 'Материал', task: 'Задача', oge_task: 'Задание ОГЭ', ege_task: 'Задание ЕГЭ', snap_task: 'Snap!', gdevelop_task: 'GDevelop', turtle_task: 'Черепашка', quiz: 'Тест', project: 'Проект',
};

// snap_task, gdevelop_task и turtle_task устроены одинаково (шаги слева,
// статичная панель редактора справа) — общий диалог и state, разные только подписи.
const STEP_TASK_LABEL: Record<string, string> = { snap_task: 'Snap-задание', gdevelop_task: 'GDevelop-задание', turtle_task: 'Задание Черепашка' };
const STEP_TASK_HINT: Record<string, string> = {
  snap_task: 'Snap! (snap.tirskix.space)', gdevelop_task: 'GDevelop (gdevelop.tirskix.space)',
  turtle_task: 'Черепашка (turtle.tirskix.space)',
};

const STRUCTURAL_TYPE_SET = new Set<string>(['module', 'submodule', 'topic', 'subtopic']);

function findNode(nodes: CodelabLearningItem[], id: number): CodelabLearningItem | null {
  for (const n of nodes) {
    if (n.id === id) return n;
    const found = findNode(n.children, id);
    if (found) return found;
  }
  return null;
}

// Переставляет siblings одного parent_id (null — корень курса) в порядке
// orderedIds, не трогая остальное дерево — для optimistic update локального
// state сразу после drag/move, до ответа backend (см. reorderSiblings).
function reorderChildrenOf(
  nodes: CodelabLearningItem[], parentId: number | null, orderedIds: number[],
): CodelabLearningItem[] {
  if (parentId === null) {
    const byId = new Map(nodes.map((n) => [n.id, n]));
    return orderedIds.map((id, i) => ({ ...(byId.get(id) as CodelabLearningItem), position: i }));
  }
  return nodes.map((n) => {
    if (n.id === parentId) {
      const byId = new Map(n.children.map((c) => [c.id, c]));
      return { ...n, children: orderedIds.map((id, i) => ({ ...(byId.get(id) as CodelabLearningItem), position: i })) };
    }
    return { ...n, children: reorderChildrenOf(n.children, parentId, orderedIds) };
  });
}

// Codelab-прокси отдаёт причину ошибки в response.data.detail (например,
// "Request failed with status code 404" — это generic axios e.message, а не
// то, что реально ответил Codelab); показываем detail, если он есть.
function errMsg(e: any): string {
  const detail = e?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail !== undefined) {
    try { return JSON.stringify(detail); } catch { return 'Ошибка API'; }
  }
  return typeof e?.message === 'string' ? e.message : 'Неизвестная ошибка';
}

/** Список siblings одного parent_id (null — корень курса) — своя пара
 * DndContext/SortableContext на каждый уровень дерева, т.к. drag разрешён
 * только внутри одного родителя (cross-parent move — отдельная будущая
 * задача, см. CodelabStudioPage audit). */
function SiblingsList({ items, depth, parentId, canManage, onReorder, onAddChild, onEdit, onArchive, onDelete, onConvertToSubmodule }: {
  items: CodelabLearningItem[];
  depth: number;
  parentId: number | null;
  canManage: boolean;
  onReorder: (parentId: number | null, orderedIds: number[]) => void;
  onAddChild: (parentId: number, type: string) => void;
  onEdit: (item: CodelabLearningItem) => void;
  onArchive: (item: CodelabLearningItem) => void;
  onDelete: (item: CodelabLearningItem) => void;
  onConvertToSubmodule: (item: CodelabLearningItem) => void;
}) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }));
  const ids = items.map((i) => i.id);

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = ids.indexOf(active.id as number);
    const newIndex = ids.indexOf(over.id as number);
    if (oldIndex < 0 || newIndex < 0) return;
    onReorder(parentId, arrayMove(ids, oldIndex, newIndex));
  };

  const moveBy = (index: number, delta: number) => {
    const newIndex = index + delta;
    if (newIndex < 0 || newIndex >= ids.length) return;
    onReorder(parentId, arrayMove(ids, index, newIndex));
  };

  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        {items.map((item, idx) => (
          <TreeItemRow
            key={item.id}
            item={item}
            depth={depth}
            canManage={canManage}
            isFirst={idx === 0}
            isLast={idx === items.length - 1}
            onMoveUp={() => moveBy(idx, -1)}
            onMoveDown={() => moveBy(idx, 1)}
            onReorder={onReorder}
            onAddChild={onAddChild}
            onEdit={onEdit}
            onArchive={onArchive}
            onDelete={onDelete}
            onConvertToSubmodule={onConvertToSubmodule}
          />
        ))}
      </SortableContext>
    </DndContext>
  );
}

/** Узел дерева курса — рекурсивный, с меню действий (добавить дочерний
 * узел/материал/задачу, редактировать, переместить выше/ниже, архивировать,
 * удалить). Иерархия жёсткая (Модуль → Подмодуль → Тема → Подтема,
 * app/services/tree_rules.py в Codelab) — дочерний структурный уровень для
 * узла вычисляется таблицей CODELAB_CHILD_STRUCTURAL_TYPE; контент
 * (материал/задача) можно добавить на любом структурном уровне, но не под
 * самим материалом/задачей. Drag — только за хэндл слева (не за всю строку,
 * иначе конфликтует с кликом по строке, который открывает редактирование). */
function TreeItemRow({ item, depth, canManage, isFirst, isLast, onAddChild, onEdit, onArchive, onDelete, onConvertToSubmodule, onMoveUp, onMoveDown, onReorder }: {
  item: CodelabLearningItem;
  depth: number;
  canManage: boolean;
  isFirst: boolean;
  isLast: boolean;
  onAddChild: (parentId: number, type: string) => void;
  onEdit: (item: CodelabLearningItem) => void;
  onArchive: (item: CodelabLearningItem) => void;
  onDelete: (item: CodelabLearningItem) => void;
  onConvertToSubmodule: (item: CodelabLearningItem) => void;
  onMoveUp: () => void;
  onMoveDown: () => void;
  onReorder: (parentId: number | null, orderedIds: number[]) => void;
}) {
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const isStructural = STRUCTURAL_TYPE_SET.has(item.type);
  const childStructType = isStructural ? CODELAB_CHILD_STRUCTURAL_TYPE[item.type as CodelabStructuralType] : null;
  const hasChildren = item.children.length > 0;
  // Методист начинает работу со свернутым деревом курса; нужную ветку можно
  // раскрыть стрелкой.
  const [open, setOpen] = useState(false);
  const close = () => setAnchorEl(null);
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: item.id, disabled: !canManage });

  return (
    <Box
      ref={setNodeRef}
      sx={{
        borderBottom: '1px solid', borderColor: 'divider', '&:last-child': { borderBottom: 0 },
        transform: CSS.Transform.toString(transform), transition, opacity: isDragging ? 0.5 : 1, bgcolor: 'background.paper',
      }}
    >
      <Stack direction="row" alignItems="center" spacing={1} sx={{ pl: 1.5 + depth * 3, pr: 1, py: 1, opacity: item.is_archived ? 0.5 : 1 }}>
        {canManage && (
          <Box {...attributes} {...listeners} sx={{ display: 'flex', cursor: 'grab', color: 'text.secondary', touchAction: 'none' }}>
            <DragIndicatorIcon fontSize="small" />
          </Box>
        )}
        <Stack
          direction="row" alignItems="center" spacing={1}
          onClick={() => onEdit(item)}
          sx={{ flex: 1, minWidth: 0, cursor: 'pointer', '&:hover .tree-item-title': { textDecoration: 'underline' } }}
        >
          <Chip
            size="small"
            label={isStructural ? CODELAB_STRUCTURAL_LABEL[item.type as CodelabStructuralType] : (CONTENT_TYPE_LABEL[item.type] || item.type)}
            color={isStructural ? 'primary' : 'default'}
            variant={isStructural ? 'filled' : 'outlined'}
          />
          <Typography className="tree-item-title" sx={{ flex: 1 }}>{item.title}</Typography>
        </Stack>
        {item.is_archived && <Chip size="small" label="в архиве" />}
        {hasChildren && (
          <IconButton size="small" onClick={() => setOpen((v) => !v)}>
            {open ? <ExpandLessIcon fontSize="small" /> : <ExpandMoreIcon fontSize="small" />}
          </IconButton>
        )}
        <IconButton size="small" onClick={(e) => setAnchorEl(e.currentTarget)}>
          <MoreVertIcon fontSize="small" />
        </IconButton>
        <Menu anchorEl={anchorEl} open={!!anchorEl} onClose={close}>
          {isStructural && childStructType && (
            <MenuItem onClick={() => { onAddChild(item.id, childStructType); close(); }}>
              + {CODELAB_STRUCTURAL_LABEL[childStructType]}
            </MenuItem>
          )}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'theory'); close(); }}>+ Материал</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'task'); close(); }}>+ Задача</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'snap_task'); close(); }}>+ Snap-задание</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'gdevelop_task'); close(); }}>+ GDevelop-задание</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'turtle_task'); close(); }}>+ Задание Черепашка</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'oge_task'); close(); }}>+ Задание ОГЭ</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'ege_task'); close(); }}>+ Задание ЕГЭ</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'quiz'); close(); }}>+ Тест</MenuItem>}
          {isStructural && <MenuItem onClick={() => { onAddChild(item.id, 'project'); close(); }}>+ Проект</MenuItem>}
          {isStructural && <Divider />}
          {canManage && item.type === 'module' && item.parent_id == null && <MenuItem onClick={() => { onConvertToSubmodule(item); close(); }}>Сделать подмодулем «13 задание»</MenuItem>}
          <MenuItem onClick={() => { onEdit(item); close(); }}>Редактировать</MenuItem>
          {canManage && <MenuItem disabled={isFirst} onClick={() => { onMoveUp(); close(); }}>Переместить выше</MenuItem>}
          {canManage && <MenuItem disabled={isLast} onClick={() => { onMoveDown(); close(); }}>Переместить ниже</MenuItem>}
          <MenuItem onClick={() => { onArchive(item); close(); }}>{item.is_archived ? 'Разархивировать' : 'Архивировать'}</MenuItem>
          <MenuItem onClick={() => { onDelete(item); close(); }} sx={{ color: 'error.main' }}>Удалить</MenuItem>
        </Menu>
      </Stack>
      {hasChildren && open && (
        <SiblingsList
          items={item.children}
          depth={depth + 1}
          parentId={item.id}
          canManage={canManage}
          onReorder={onReorder}
          onAddChild={onAddChild}
          onEdit={onEdit}
          onArchive={onArchive}
          onDelete={onDelete}
          onConvertToSubmodule={onConvertToSubmodule}
        />
      )}
    </Box>
  );
}

export type Toast = { msg: string; err?: boolean } | null;
type TabKey = 'courses' | 'submissions' | 'analytics' | 'status';

type TaskAttachment = { filename: string; url: string; contentType: string; size: number };

const escapeHtml = (value: string) => value.replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[char] || char));

function extractTaskAttachments(html: string): TaskAttachment[] {
  const result: TaskAttachment[] = [];
  const re = /<a[^>]+data-codelab-attachment="true"[^>]+href="([^"]+)"[^>]+data-filename="([^"]*)"[^>]+data-content-type="([^"]*)"[^>]+data-size="(\d+)"[^>]*>/gi;
  let match: RegExpExecArray | null;
  while ((match = re.exec(html))) {
    result.push({ url: match[1], filename: match[2], contentType: match[3], size: Number(match[4]) || 0 });
  }
  return result;
}

function withTaskAttachments(statement: string, attachments: TaskAttachment[]): string {
  const withoutBlock = statement.replace(/<div data-codelab-attachments="true">[\s\S]*?<\/div>/gi, '').trim();
  if (!attachments.length) return withoutBlock;
  const links = attachments.map((file) => (
    `<li><a data-codelab-attachment="true" href="${escapeHtml(file.url)}" ` +
    `data-filename="${escapeHtml(file.filename)}" data-content-type="${escapeHtml(file.contentType)}" ` +
    `data-size="${file.size}" target="_blank" rel="noreferrer">${escapeHtml(file.filename)}</a>` +
    ` <small>(${(file.size / 1024).toFixed(1)} КБ)</small></li>`
  )).join('');
  return `${withoutBlock}${withoutBlock ? '<p><br></p>' : ''}<div data-codelab-attachments="true"><p><strong>Файлы к заданию</strong></p><ul>${links}</ul></div>`;
}

/** Студия методиста (создание/публикация курсов), кабинет преподавателя
 * (просмотр и оценка посылок), аналитика курса и эксплуатационный статус
 * (ADM-004, только admin/owner) — всё через прокси в Codelab, из своего
 * аккаунта портала, по образцу PixelForge/Kodex (см. README интеграции). */
export default function CodelabStudioPage() {
  const { user } = useAuth();
  const canManage = hasPermission(user, 'codelab.manage');
  const isAdmin = ['admin', 'owner'].includes(getEffectiveRole(user) || '');
  const canViewAnalytics = ['admin', 'owner', 'methodist'].includes(getEffectiveRole(user) || '');
  const [tab, setTab] = useState<TabKey>(canManage ? 'courses' : 'submissions');
  const [toast, setToast] = useState<Toast>(null);

  return (
    <Layout>
      <Box sx={{ p: 3, maxWidth: 1100, mx: 'auto' }}>
        <Typography variant="h5" sx={{ mb: 2 }}>Codelab</Typography>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2 }}>
          {canManage && <Tab value="courses" label="Курсы" />}
          <Tab value="submissions" label="Посылки учеников" />
          {canViewAnalytics && <Tab value="analytics" label="Аналитика" />}
          {isAdmin && <Tab value="status" label="Статус" />}
        </Tabs>
        {tab === 'courses' && canManage && <CoursesTab onToast={setToast} />}
        {tab === 'submissions' && <SubmissionsTab onToast={setToast} />}
        {tab === 'analytics' && canViewAnalytics && <AnalyticsTab onToast={setToast} />}
        {tab === 'status' && isAdmin && <StatusTab onToast={setToast} />}
      </Box>
      <Snackbar open={!!toast} autoHideDuration={4000} onClose={() => setToast(null)}>
        {toast ? <Alert severity={toast.err ? 'error' : 'success'}>{toast.msg}</Alert> : undefined}
      </Snackbar>
    </Layout>
  );
}

// ─────────────────────────── Курсы (методист) ───────────────────────────

interface NodeDialogState {
  type: string; // module|submodule|topic|subtopic|theory|task
  parentId: number | null;
  editing?: CodelabLearningItem; // задано — режим редактирования, иначе создание
}

function CoursesTab({ onToast }: { onToast: (t: Toast) => void }) {
  const narrowEditor = useMediaQuery('(max-width:599px)');
  const { user } = useAuth();
  const canManage = hasPermission(user, 'codelab.manage');
  const [courses, setCourses] = useState<CodelabCourse[]>([]);
  const [selected, setSelected] = useState<CodelabCourse | null>(null);
  const [tree, setTree] = useState<CodelabLearningItem[]>([]);
  const [draftStatus, setDraftStatus] = useState<{ has_unpublished_changes: boolean } | null>(null);
  const [validation, setValidation] = useState<CodelabCourseValidation | null>(null);
  const [reorderBusy, setReorderBusy] = useState(false);
  const [archiveRequiredBusy, setArchiveRequiredBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [packageImportOpen, setPackageImportOpen] = useState(false);
  const [packageFile, setPackageFile] = useState<File | null>(null);
  const [packageAssets, setPackageAssets] = useState<File[]>([]);
  const [packagePreview, setPackagePreview] = useState<CodelabPackageImportPreview | null>(null);
  const [packageImportLoading, setPackageImportLoading] = useState(false);
  const [examImportOpen, setExamImportOpen] = useState(false);
  const [examImportFile, setExamImportFile] = useState<File | null>(null);
  const [examImportPreview, setExamImportPreview] = useState<any>(null);
  const [examImportBusy, setExamImportBusy] = useState(false);
  const [nodeDialog, setNodeDialog] = useState<NodeDialogState | null>(null);
  const [nodeTitle, setNodeTitle] = useState('');
  const [nodeContent, setNodeContent] = useState('');
  const [interactiveImportError, setInteractiveImportError] = useState('');
  const [interactiveSourceMode, setInteractiveSourceMode] = useState(false);
  const [ogeAnswer, setOgeAnswer] = useState('');
  const [ogeChecker, setOgeChecker] = useState('number');
  const [ogeAcceptedAnswers, setOgeAcceptedAnswers] = useState('');
  const [ogeTolerance, setOgeTolerance] = useState('');
  const [ogeCaseSensitive, setOgeCaseSensitive] = useState(false);
  const [ogeIgnoreSpaces, setOgeIgnoreSpaces] = useState(true);
  const [ogeExplanation, setOgeExplanation] = useState('');
  const [ogeMaxAttempts, setOgeMaxAttempts] = useState('');
  const [ogeAllowRetryAfterSuccess, setOgeAllowRetryAfterSuccess] = useState(true);
  const [ogeShowResultImmediately, setOgeShowResultImmediately] = useState(true);
  const [ogeShowCorrectAnswer, setOgeShowCorrectAnswer] = useState(false);
  const [ogeAttachments, setOgeAttachments] = useState<TaskAttachment[]>([]);
  const [ogeAttachmentLoading, setOgeAttachmentLoading] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<CodelabLearningItem | null>(null);
  const [showArchivedCourses, setShowArchivedCourses] = useState(false);
  const [courseMenuAnchor, setCourseMenuAnchor] = useState<{ el: HTMLElement; course: CodelabCourse } | null>(null);
  const [editCourse, setEditCourse] = useState<CodelabCourse | null>(null);
  const [editCourseTitle, setEditCourseTitle] = useState('');
  const [editCourseDescription, setEditCourseDescription] = useState('');
  const [deleteCourseTarget, setDeleteCourseTarget] = useState<CodelabCourse | null>(null);

  // Задача: условие (rich-text), формат ввода/вывода, тесты (видимые ученику —
  // примеры, скрытые — только для проверки решения).
  const [taskStatement, setTaskStatement] = useState('');
  const [taskInputFormat, setTaskInputFormat] = useState('');
  const [taskOutputFormat, setTaskOutputFormat] = useState('');
  const [taskTests, setTaskTests] = useState<CodelabProblemTest[]>([{ input: '', expected: '', is_hidden: false }]);
  const [taskAttachments, setTaskAttachments] = useState<TaskAttachment[]>([]);
  const [taskAttachmentLoading, setTaskAttachmentLoading] = useState(false);
  const [taskLoading, setTaskLoading] = useState(false);
  // /tree теперь lean (см. codelabApi.getTree) — при открытии существующего
  // элемента на редактирование content/steps/quiz_questions/oge_answer
  // дозапрашиваются отдельно; гейтит Save, чтобы не сохранить пустые поля
  // поверх настоящего контента, пока запрос ещё не вернулся.
  const [itemDetailLoading, setItemDetailLoading] = useState(false);

  // Snap!-задание: пошаговая инструкция слева (см. CoursePage в Codelab),
  // панель snap.tirskix.space справа — одна на весь элемент, шагами не управляется.
  const [snapSteps, setSnapSteps] = useState<CodelabSnapStep[]>([{ title: '', content: '' }]);
  const [snapAssetLoading, setSnapAssetLoading] = useState(false);

  // Тест: один тип вопроса — несколько правильных ответов (checkbox), список
  // вопросов принадлежит только этому тесту (без банка, без переиспользования).
  const [quizQuestions, setQuizQuestions] = useState<CodelabQuizQuestion[]>([
    { text: '', options: [{ text: '', correct: false }, { text: '', correct: false }] },
  ]);
  const [quizImportOpen, setQuizImportOpen] = useState(false);
  const [quizImportText, setQuizImportText] = useState('');

  // Проект (type=project): содержимое — те же rich-text инструкции, что у
  // материала (nodeContent), плюс необязательный срок сдачи.
  const [projectDueAt, setProjectDueAt] = useState('');

  const loadCourses = () => api.listCourses().then(setCourses).catch((e) => onToast({ msg: errMsg(e), err: true }));

  useEffect(() => { loadCourses(); }, []);

  const selectCourse = async (c: CodelabCourse) => {
    setSelected(c);
    setLoading(true);
    try {
      const [nextTree, nextDraftStatus, nextValidation] = await Promise.all([api.getTree(c.id), api.getDraftStatus(c.id), api.getValidation(c.id)]);
      setTree(nextTree);
      setDraftStatus(nextDraftStatus);
      setValidation(nextValidation);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setLoading(false);
    }
  };

  const refresh = () => { if (selected) selectCourse(selected); };

  const convertModuleToSubmodule = async (item: CodelabLearningItem) => {
    if (!selected) return;
    const parent = tree.find((candidate) => candidate.type === 'module' && candidate.title.trim().toLowerCase() === '13 задание');
    if (!parent || parent.id === item.id) {
      onToast({ msg: 'Не найден корневой модуль «13 задание»', err: true });
      return;
    }
    try {
      await api.updateItem(item.id, { type: 'submodule', parent_id: parent.id });
      onToast({ msg: `«${item.title}» перемещён в «13 задание»` });
      refresh();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const closePackageImport = () => {
    setPackageImportOpen(false);
    setPackageFile(null);
    setPackageAssets([]);
    setPackagePreview(null);
  };

  const previewPackage = async () => {
    if (!selected || !packageFile) return;
    setPackageImportLoading(true);
    try {
      setPackagePreview(await api.previewImportPackage(selected.id, packageFile, packageAssets));
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setPackageImportLoading(false);
    }
  };

  const importPackage = async () => {
    if (!selected || !packageFile || !packagePreview?.valid) return;
    setPackageImportLoading(true);
    try {
      const result = await api.importPackage(selected.id, packageFile, packageAssets, false);
      onToast({ msg: `Импортировано элементов: ${result.created_items}, ассетов: ${result.uploaded_assets}` });
      closePackageImport();
      await selectCourse(selected);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setPackageImportLoading(false);
    }
  };

  const previewExamImport = async () => {
    if (!selected || !examImportFile) return;
    setExamImportBusy(true);
    try { setExamImportPreview(await api.previewImportTasks(selected.id, examImportFile, 'ege_task')); }
    catch (e: any) { onToast({ msg: errMsg(e), err: true }); }
    finally { setExamImportBusy(false); }
  };
  const runExamImport = async () => {
    if (!selected || !examImportFile || !examImportPreview || examImportPreview.error_count) return;
    setExamImportBusy(true);
    try {
      const result = await api.importTasks(selected.id, examImportFile, 'ege_task');
      onToast({ msg: `Импортировано заданий ЕГЭ: ${result.created}` });
      setExamImportOpen(false); setExamImportFile(null); setExamImportPreview(null);
      await selectCourse(selected);
    } catch (e: any) { onToast({ msg: errMsg(e), err: true }); }
    finally { setExamImportBusy(false); }
  };

  const restoreDraft = async () => {
    if (!selected) return;
    try {
      await api.restoreDraft(selected.id);
      onToast({ msg: 'Черновик восстановлен из опубликованной версии' });
      await selectCourse(selected);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const createCourse = async () => {
    try {
      const course = await api.createCourse({ title: newTitle });
      setCreateOpen(false);
      setNewTitle('');
      onToast({ msg: 'Курс создан' });
      await loadCourses();
      selectCourse(course);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const openCreate = (parentId: number | null, type: string) => {
    setNodeDialog({ parentId, type });
    setNodeTitle('');
    setNodeContent('');
    setInteractiveSourceMode(false);
    setInteractiveImportError('');
    setOgeAnswer('');
    setOgeChecker('number'); setOgeAcceptedAnswers(''); setOgeTolerance(''); setOgeCaseSensitive(false);
    setOgeIgnoreSpaces(true); setOgeExplanation(''); setOgeMaxAttempts(''); setOgeAllowRetryAfterSuccess(true);
    setOgeShowResultImmediately(true); setOgeShowCorrectAnswer(false);
    setOgeAttachments([]);
    setTaskStatement('');
    setTaskInputFormat('');
    setTaskOutputFormat('');
    setTaskTests([{ input: '', expected: '', is_hidden: false }]);
    setTaskAttachments([]);
    setSnapSteps([{ title: '', content: '', assets: [] }]);
    setQuizQuestions([{ text: '', options: [{ text: '', correct: false }, { text: '', correct: false }] }]);
    setQuizImportOpen(false);
    setQuizImportText('');
    setProjectDueAt('');
  };

  const openEdit = (item: CodelabLearningItem) => {
    setNodeDialog({ parentId: item.parent_id, type: item.type, editing: item });
    setNodeTitle(item.title);
    setNodeContent(item.content || '');
    setInteractiveSourceMode(isInteractiveLecture(item.content));
    setInteractiveImportError('');
    setOgeAnswer(item.oge_answer?.answer || '');
    setOgeChecker(item.oge_answer?.checker || 'number');
    setOgeAcceptedAnswers((item.oge_answer?.accepted_answers || []).join('\n'));
    setOgeTolerance(item.oge_answer?.tolerance == null ? '' : String(item.oge_answer.tolerance));
    setOgeCaseSensitive(!!item.oge_answer?.case_sensitive);
    setOgeIgnoreSpaces(item.oge_answer?.ignore_spaces ?? true);
    setOgeExplanation(item.oge_answer?.explanation || '');
    setOgeMaxAttempts(item.oge_max_attempts == null ? '' : String(item.oge_max_attempts));
    setOgeAllowRetryAfterSuccess(item.oge_allow_retry_after_success ?? true);
    setOgeShowResultImmediately(item.oge_show_result_immediately ?? true);
    setOgeShowCorrectAnswer(item.oge_show_correct_answer ?? false);
    if (['oge_task', 'ege_task'].includes(item.type)) setOgeAttachments(extractTaskAttachments(item.content || ''));
    if (item.type === 'task' && item.problem_revision_id) {
      setTaskLoading(true);
      api.getTask(item.problem_revision_id)
        .then((task) => {
          setTaskStatement(task.statement || '');
          setTaskAttachments(extractTaskAttachments(task.statement || ''));
          setTaskInputFormat(task.input_format || '');
          setTaskOutputFormat(task.output_format || '');
          setTaskTests(task.tests.length > 0 ? task.tests : [{ input: '', expected: '', is_hidden: false }]);
        })
        .catch((e: any) => onToast({ msg: errMsg(e), err: true }))
        .finally(() => setTaskLoading(false));
    }
    if (item.type === 'snap_task' || item.type === 'gdevelop_task' || item.type === 'turtle_task') {
      setSnapSteps(item.steps && item.steps.length > 0 ? item.steps : [{ title: '', content: '' }]);
    }
    if (item.type === 'quiz') {
      setQuizQuestions(
        item.quiz_questions && item.quiz_questions.length > 0
          ? item.quiz_questions
          : [{ text: '', options: [{ text: '', correct: false }, { text: '', correct: false }] }],
      );
    }
    if (item.type === 'project') {
      setProjectDueAt(item.due_at ? item.due_at.slice(0, 16) : '');
    }

    setItemDetailLoading(true);
    api.getItem(item.id).then((full) => {
      setNodeContent(full.content || '');
      setInteractiveSourceMode(isInteractiveLecture(full.content));
      setOgeAnswer(full.oge_answer?.answer || '');
      setOgeChecker(full.oge_answer?.checker || 'number');
      setOgeAcceptedAnswers((full.oge_answer?.accepted_answers || []).join('\n'));
      setOgeTolerance(full.oge_answer?.tolerance == null ? '' : String(full.oge_answer.tolerance));
      setOgeCaseSensitive(!!full.oge_answer?.case_sensitive);
      setOgeIgnoreSpaces(full.oge_answer?.ignore_spaces ?? true);
      setOgeExplanation(full.oge_answer?.explanation || '');
      if (['oge_task', 'ege_task'].includes(full.type)) setOgeAttachments(extractTaskAttachments(full.content || ''));
      if (full.type === 'snap_task' || full.type === 'gdevelop_task' || full.type === 'turtle_task') {
        setSnapSteps(full.steps && full.steps.length > 0 ? full.steps : [{ title: '', content: '' }]);
      }
      if (full.type === 'quiz') {
        setQuizQuestions(
          full.quiz_questions && full.quiz_questions.length > 0
            ? full.quiz_questions
            : [{ text: '', options: [{ text: '', correct: false }, { text: '', correct: false }] }],
        );
      }
    }).catch((e: any) => {
      onToast({ msg: errMsg(e), err: true });
      setNodeDialog(null);
    }).finally(() => setItemDetailLoading(false));
  };

  const addTestRow = () => setTaskTests((prev) => [...prev, { input: '', expected: '', is_hidden: false }]);
  const removeTestRow = (i: number) => setTaskTests((prev) => prev.filter((_, idx) => idx !== i));
  const updateTestRow = (i: number, patch: Partial<CodelabProblemTest>) =>
    setTaskTests((prev) => prev.map((t, idx) => (idx === i ? { ...t, ...patch } : t)));

  const addStepRow = () => setSnapSteps((prev) => [...prev, { title: '', content: '', assets: [] }]);
  const removeStepRow = (i: number) => setSnapSteps((prev) => prev.filter((_, idx) => idx !== i));
  const updateStepRow = (i: number, patch: Partial<CodelabSnapStep>) =>
    setSnapSteps((prev) => prev.map((s, idx) => (idx === i ? { ...s, ...patch } : s)));

  const uploadSnapAsset = async (stepIndex: number, kind: CodelabSnapAsset['kind'], event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setSnapAssetLoading(true);
    try {
      const uploaded = await api.uploadFile(file);
      const asset: CodelabSnapAsset = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        kind,
        filename: file.name,
        url: uploaded.url,
        content_type: uploaded.content_type || file.type || 'application/octet-stream',
        size: uploaded.size || file.size,
      };
      const current = snapSteps[stepIndex];
      updateStepRow(stepIndex, { assets: [...(current.assets || []), asset] });
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setSnapAssetLoading(false);
    }
  };

  const removeSnapAsset = (stepIndex: number, assetId: string) => {
    const current = snapSteps[stepIndex];
    updateStepRow(stepIndex, { assets: (current.assets || []).filter((asset) => asset.id !== assetId) });
  };

  const addQuestionRow = () =>
    setQuizQuestions((prev) => [...prev, { text: '', options: [{ text: '', correct: false }, { text: '', correct: false }] }]);
  const removeQuestionRow = (qi: number) => setQuizQuestions((prev) => prev.filter((_, idx) => idx !== qi));
  const updateQuestionText = (qi: number, text: string) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, text } : q)));
  const addOptionRow = (qi: number) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, options: [...q.options, { text: '', correct: false }] } : q)));
  const removeOptionRow = (qi: number, oi: number) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, options: q.options.filter((_, j) => j !== oi) } : q)));
  const updateOptionText = (qi: number, oi: number, text: string) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, options: q.options.map((o, j) => (j === oi ? { ...o, text } : o)) } : q)));
  const toggleOptionCorrect = (qi: number, oi: number) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, options: q.options.map((o, j) => (j === oi ? { ...o, correct: !o.correct } : o)) } : q)));
  const updateQuestionKind = (qi: number, kind: 'choice' | 'short_text') =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, kind } : q)));
  const updateAcceptedAnswers = (qi: number, value: string) =>
    setQuizQuestions((prev) => prev.map((q, idx) => (idx === qi ? { ...q, accepted_answers: value.split(/\r?\n/).map((v) => v.trim()).filter(Boolean) } : q)));

  // Импорт вопросов из вставленного текста: вопросы разделены пустой строкой,
  // внутри вопроса первая строка — текст вопроса, следующие — варианты;
  // правильный вариант помечается [x], (x) или * в начале строки.
  const parseQuizImportText = (raw: string): CodelabQuizQuestion[] => {
    const blocks = raw.split(/\r?\n\s*\r?\n/).map((b) => b.trim()).filter(Boolean);
    const questions: CodelabQuizQuestion[] = [];
    for (const block of blocks) {
      const lines = block.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      if (lines.length < 2) continue;
      const [questionLine, ...optionLines] = lines;
      const text = questionLine.replace(/^(?:вопрос\s*)?\d+[.):]\s*/i, '');
      const options = optionLines.map((line) => {
        const m = /^(\[[ xXхХ]?\]|\([xXхХ ]?\)|[*+-])\s*/.exec(line);
        let correct = false;
        let cleaned = line;
        if (m) {
          correct = /[xXхХ*]/.test(m[0]);
          cleaned = line.slice(m[0].length).trim();
        }
        return { text: cleaned, correct };
      });
      if (options.length >= 2) questions.push({ text, options });
    }
    return questions;
  };

  const applyQuizImport = () => {
    const parsed = parseQuizImportText(quizImportText);
    if (parsed.length === 0) {
      onToast({ msg: 'Не удалось распознать ни одного вопроса — проверьте формат', err: true });
      return;
    }
    setQuizQuestions((prev) => {
      const existing = prev.filter((q) => q.text.trim() || q.options.some((o) => o.text.trim()));
      return [...existing, ...parsed];
    });
    setQuizImportOpen(false);
    setQuizImportText('');
    onToast({ msg: `Добавлено вопросов: ${parsed.length}` });
  };

  const siblingCount = (parentId: number | null): number => {
    const siblings = parentId === null ? tree : findNode(tree, parentId)?.children ?? [];
    return siblings.length;
  };

  const saveNode = async () => {
    let preparedContent = nodeContent;
    if (nodeDialog?.type === 'theory' && isVisualLecture(nodeContent)) {
      try { preparedContent = importVisualLecture(nodeContent); }
      catch (error) { setInteractiveImportError(error instanceof Error ? error.message : 'Неверная HTML-лекция'); return; }
    }
    if (nodeDialog?.type === 'theory' && (interactiveSourceMode || isInteractiveLecture(nodeContent))) {
      try { if(new TextEncoder().encode(nodeContent).length>8_000_000)throw new Error('Размер интерактивного урока превышает 8 МБ.'); const lesson=parseInteractiveLecture(nodeContent);validateLectureFields(lesson);validateInteractiveMarkup(lesson); } catch (error) { setInteractiveImportError(error instanceof Error ? error.message : 'Неверный интерактивный формат'); return; }
    }
    setInteractiveImportError('');
    if (!selected || !nodeDialog) return;
    try {
      if (nodeDialog.type === 'task') {
        const payload = {
          title: nodeTitle,
          statement: taskStatement,
          input_format: taskInputFormat.trim() || null,
          output_format: taskOutputFormat.trim() || null,
          tests: taskTests
            .filter((t) => t.input.trim() || t.expected.trim())
            .map((t) => ({ input: t.input, expected: t.expected, is_hidden: t.is_hidden })),
          // Codelab по умолчанию сравнивает вывод байт-в-байт (checker="exact"),
          // если не передать это поле явно — а print() в Python всегда добавляет
          // "\n", которого нет в "Ожидаемом выводе", введённом методистом. Без
          // этого любое решение получало Wrong Answer.
          checker: 'trimmed',
        };
        payload.statement = withTaskAttachments(taskStatement, taskAttachments);
        if (nodeDialog.editing) {
          if (nodeDialog.editing.problem_revision_id) {
            await api.updateTask(nodeDialog.editing.problem_revision_id, payload);
          }
          await api.updateItem(nodeDialog.editing.id, { title: nodeTitle });
          onToast({ msg: 'Задача обновлена' });
        } else {
          const task = await api.createTask(selected.id, payload);
          await api.createItem(selected.id, {
            type: 'task', title: nodeTitle, problem_revision_id: task.id,
            parent_id: nodeDialog.parentId, position: siblingCount(nodeDialog.parentId),
          });
          onToast({ msg: 'Задача добавлена' });
        }
      } else if (nodeDialog.type === 'snap_task' || nodeDialog.type === 'gdevelop_task' || nodeDialog.type === 'turtle_task') {
        const stepTaskLabel = STEP_TASK_LABEL[nodeDialog.type];
        const steps = snapSteps.filter((s) => s.title.trim() || s.content.trim());
        if (nodeDialog.editing) {
          await api.updateItem(nodeDialog.editing.id, { title: nodeTitle, steps });
          onToast({ msg: `${stepTaskLabel} обновлено` });
        } else {
          await api.createItem(selected.id, {
            type: nodeDialog.type, title: nodeTitle, steps,
            parent_id: nodeDialog.parentId, position: siblingCount(nodeDialog.parentId),
          });
          onToast({ msg: `${stepTaskLabel} добавлено` });
        }
      } else if (nodeDialog.type === 'quiz') {
        const questions = quizQuestions
          .filter((q) => q.text.trim())
          .map((q) => ({
            text: q.text,
            kind: q.kind || 'choice',
            options: (q.kind || 'choice') === 'short_text' ? [] : q.options.filter((o) => o.text.trim()),
            accepted_answers: q.kind === 'short_text' ? (q.accepted_answers || []) : [],
            case_sensitive: q.case_sensitive || false,
            ignore_spaces: q.ignore_spaces !== false,
          }));
        if (nodeDialog.editing) {
          await api.updateItem(nodeDialog.editing.id, { title: nodeTitle, quiz_questions: questions });
          onToast({ msg: 'Тест обновлён' });
        } else {
          await api.createItem(selected.id, {
            type: 'quiz', title: nodeTitle, quiz_questions: questions,
            parent_id: nodeDialog.parentId, position: siblingCount(nodeDialog.parentId),
          });
          onToast({ msg: 'Тест добавлен' });
        }
      } else if (['oge_task', 'ege_task'].includes(nodeDialog.type)) {
        const accepted_answers = ogeAcceptedAnswers.split(/[,\n]/).map((value) => value.trim()).filter(Boolean);
        const patch = {
          title: nodeTitle, content: withTaskAttachments(nodeContent, ogeAttachments),
          oge_answer: { checker: ogeChecker, answer: ogeAnswer.trim(), accepted_answers, case_sensitive: ogeCaseSensitive,
            ignore_spaces: ogeIgnoreSpaces, tolerance: ogeTolerance ? Number(ogeTolerance) : null, explanation: ogeExplanation.trim() || null },
          oge_max_attempts: ogeMaxAttempts ? Number(ogeMaxAttempts) : null,
          oge_allow_retry_after_success: ogeAllowRetryAfterSuccess,
          oge_show_result_immediately: ogeShowResultImmediately,
          oge_show_correct_answer: ogeShowCorrectAnswer,
        };
        if (nodeDialog.editing) {
          await api.updateItem(nodeDialog.editing.id, patch);
          onToast({ msg: 'Задание ОГЭ обновлено' });
        } else {
          await api.createItem(selected.id, {
            type: nodeDialog.type, ...patch,
            parent_id: nodeDialog.parentId, position: siblingCount(nodeDialog.parentId),
          });
          onToast({ msg: 'Задание ОГЭ добавлено' });
        }
      } else if (nodeDialog.type === 'project') {
        const patch = { title: nodeTitle, content: nodeContent, due_at: projectDueAt || null };
        if (nodeDialog.editing) {
          await api.updateItem(nodeDialog.editing.id, patch);
          onToast({ msg: 'Проект обновлён' });
        } else {
          await api.createItem(selected.id, {
            type: 'project', ...patch,
            parent_id: nodeDialog.parentId, position: siblingCount(nodeDialog.parentId),
          });
          onToast({ msg: 'Проект добавлен' });
        }
      } else if (nodeDialog.editing) {
        const patch: Record<string, unknown> = { title: nodeTitle };
        if (nodeDialog.type === 'theory') patch.content = preparedContent;
        await api.updateItem(nodeDialog.editing.id, patch);
        onToast({ msg: 'Сохранено' });
      } else {
        await api.createItem(selected.id, {
          type: nodeDialog.type,
          title: nodeTitle,
          content: nodeDialog.type === 'theory' ? preparedContent : undefined,
          parent_id: nodeDialog.parentId,
          position: siblingCount(nodeDialog.parentId),
        });
        onToast({ msg: 'Добавлено' });
      }
      setNodeDialog(null);
      refresh();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  // Optimistic reorder: сразу переставляем локальный tree, зовём backend
  // (атомарность не гарантирована — Codelab не даёт batch-эндпоинта, backend
  // шлёт PUT по одному item, см. audit в задаче), при ошибке откатываем на
  // снимок до drag и показываем Snackbar. При успехе backend возвращает
  // актуальное дерево — используем его вместо отдельного refresh().
  const reorderSiblings = async (parentId: number | null, orderedIds: number[]) => {
    if (!selected || reorderBusy) return;
    const prevTree = tree;
    setTree((t) => reorderChildrenOf(t, parentId, orderedIds));
    setReorderBusy(true);
    try {
      const updated = await api.reorderItems(selected.id, parentId, orderedIds);
      setTree(updated);
    } catch (e: any) {
      setTree(prevTree);
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setReorderBusy(false);
    }
  };

  const toggleArchive = async (item: CodelabLearningItem) => {
    try {
      await api.archiveItem(item.id, !item.is_archived);
      onToast({ msg: item.is_archived ? 'Разархивировано' : 'Архивировано' });
      refresh();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const makeArchivedOptional = async (itemId: number) => {
    const item = findNode(tree, itemId);
    if (!selected || !canManage || archiveRequiredBusy || loading || !item?.is_archived || !item.is_required) return;
    setArchiveRequiredBusy(true);
    try {
      await api.updateItem(itemId, { is_required: false }, false);
      onToast({ msg: 'Обязательность снята. Материал остаётся в архиве.' });
      await selectCourse(selected);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setArchiveRequiredBusy(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteItem(deleteTarget.id);
      onToast({ msg: 'Удалено' });
      setDeleteTarget(null);
      refresh();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const openEditCourse = (c: CodelabCourse) => {
    setEditCourse(c);
    setEditCourseTitle(c.title);
    setEditCourseDescription(c.description || '');
  };

  const saveEditCourse = async () => {
    if (!editCourse) return;
    try {
      const updated = await api.updateCourse(editCourse.id, { title: editCourseTitle, description: editCourseDescription });
      onToast({ msg: 'Курс обновлён' });
      setEditCourse(null);
      if (selected?.id === updated.id) setSelected(updated);
      await loadCourses();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const toggleArchiveCourse = async (c: CodelabCourse) => {
    try {
      const updated = await api.archiveCourse(c.id, !c.is_archived);
      onToast({ msg: c.is_archived ? 'Курс разархивирован' : 'Курс архивирован' });
      if (selected?.id === updated.id) setSelected(updated);
      await loadCourses();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const confirmDeleteCourse = async () => {
    if (!deleteCourseTarget) return;
    try {
      await api.deleteCourse(deleteCourseTarget.id);
      onToast({ msg: 'Курс удалён' });
      if (selected?.id === deleteCourseTarget.id) { setSelected(null); setTree([]); }
      setDeleteCourseTarget(null);
      await loadCourses();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const publish = async () => {
    if (!selected) return;
    try {
      const updated = await api.publishCourse(selected.id);
      onToast({ msg: 'Курс опубликован' });
      // Codelab коммитит черновик при публикации, узлы дерева (и их id)
      // пересоздаются — обязательно перезагружаем дерево, иначе в UI
      // остаются id старого черновика и следующее "+ Материал" падает
      // с "Родительский элемент не найден в черновике этого курса".
      await selectCourse(updated);
      await loadCourses();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const unpublish = async () => {
    if (!selected) return;
    try {
      const updated = await api.unpublishCourse(selected.id);
      onToast({ msg: 'Курс снят с публикации' });
      await selectCourse(updated);
      await loadCourses();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  return (
    <Stack spacing={3}>
      <Box>
        <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1.5 }}>
          <Typography variant="subtitle2">Курсы</Typography>
          <Stack direction="row" spacing={1} alignItems="center">
            {courses.some((c) => c.is_archived) && (
              <FormControlLabel
                control={<Checkbox size="small" checked={showArchivedCourses} onChange={(e) => setShowArchivedCourses(e.target.checked)} />}
                label={<Typography variant="body2">Показывать архивные</Typography>}
              />
            )}
            <Button size="small" onClick={() => setCreateOpen(true)}>+ Новый</Button>
          </Stack>
        </Stack>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
          {courses.filter((c) => showArchivedCourses || !c.is_archived).map((c) => (
            <Card
              key={c.id}
              variant="outlined"
              sx={{
                width: 220,
                borderColor: selected?.id === c.id ? 'primary.main' : undefined,
                borderWidth: selected?.id === c.id ? 2 : 1,
                opacity: c.is_archived ? 0.55 : 1,
                position: 'relative',
              }}
            >
              <IconButton
                size="small"
                onClick={(e) => setCourseMenuAnchor({ el: e.currentTarget, course: c })}
                sx={{ position: 'absolute', top: 4, right: 4, zIndex: 1 }}
              >
                <MoreVertIcon fontSize="small" />
              </IconButton>
              <CardActionArea onClick={() => selectCourse(c)} sx={{ height: '100%' }}>
                <CardContent>
                  <Typography variant="subtitle1" noWrap title={c.title} sx={{ mb: 1, pr: 3 }}>{c.title}</Typography>
                  <Stack direction="row" spacing={0.5}>
                    <Chip size="small" label={c.status} color={c.status === 'published' ? 'success' : 'default'} />
                    {c.is_archived && <Chip size="small" label="в архиве" />}
                  </Stack>
                </CardContent>
              </CardActionArea>
            </Card>
          ))}
          <Card
            variant="outlined"
            sx={{ width: 220, borderStyle: 'dashed', display: 'flex' }}
          >
            <CardActionArea onClick={() => setCreateOpen(true)} sx={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', py: 3 }}>
              <Typography color="text.secondary">+ Новый курс</Typography>
            </CardActionArea>
          </Card>
        </Stack>
      </Box>

      <Menu anchorEl={courseMenuAnchor?.el} open={!!courseMenuAnchor} onClose={() => setCourseMenuAnchor(null)}>
        <MenuItem onClick={() => { openEditCourse(courseMenuAnchor!.course); setCourseMenuAnchor(null); }}>Редактировать</MenuItem>
        <MenuItem onClick={() => { toggleArchiveCourse(courseMenuAnchor!.course); setCourseMenuAnchor(null); }}>
          {courseMenuAnchor?.course.is_archived ? 'Разархивировать' : 'Архивировать'}
        </MenuItem>
        <MenuItem
          onClick={() => { setDeleteCourseTarget(courseMenuAnchor!.course); setCourseMenuAnchor(null); }}
          disabled={courseMenuAnchor?.course.status !== 'draft'}
          sx={{ color: 'error.main' }}
        >
          Удалить{courseMenuAnchor && courseMenuAnchor.course.status !== 'draft' ? ' (курс публиковался)' : ''}
        </MenuItem>
      </Menu>

      <Dialog open={!!editCourse} onClose={() => setEditCourse(null)} fullWidth maxWidth="sm">
        <DialogTitle>Редактирование курса</DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Название" value={editCourseTitle} onChange={(e) => setEditCourseTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />
          <TextField fullWidth multiline minRows={3} label="Описание" value={editCourseDescription} onChange={(e) => setEditCourseDescription(e.target.value)} />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditCourse(null)}>Отмена</Button>
          <Button variant="contained" disabled={!editCourseTitle.trim()} onClick={saveEditCourse}>Сохранить</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={!!deleteCourseTarget} onClose={() => setDeleteCourseTarget(null)}>
        <DialogTitle>Удалить курс «{deleteCourseTarget?.title}»?</DialogTitle>
        <DialogContent>
          <Typography color="text.secondary">
            Безвозвратно удалятся всё дерево курса, задачи и черновик. Отменить нельзя.
            Доступно только для курсов, которые ни разу не публиковались — иначе используйте архивацию.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteCourseTarget(null)}>Отмена</Button>
          <Button color="error" variant="contained" onClick={confirmDeleteCourse}>Удалить</Button>
        </DialogActions>
      </Dialog>

      <Box sx={{ flex: 1, minWidth: 0 }}>
        {!selected && <Typography color="text.secondary">Выберите курс сверху или создайте новый.</Typography>}
        {selected && (
          <>
            <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
              <Typography variant="h6">{selected.title}</Typography>
              <Stack direction="row" spacing={1}>
                <Button size="small" variant="outlined" onClick={() => setExamImportOpen(true)}>Импорт заданий ЕГЭ CSV</Button>
                <Button size="small" variant="outlined" startIcon={<CloudUploadIcon />} onClick={() => setPackageImportOpen(true)}>
                  Импорт пакета
                </Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'module')}>+ Модуль</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'theory')}>+ Материал</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'task')}>+ Задача</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'snap_task')}>+ Snap-задание</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'gdevelop_task')}>+ GDevelop-задание</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'turtle_task')}>+ Задание Черепашка</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'quiz')}>+ Тест</Button>
                <Button size="small" variant="outlined" onClick={() => openCreate(null, 'project')}>+ Проект</Button>
                {draftStatus?.has_unpublished_changes || selected.status !== 'published' ? (
                  <Button size="small" variant="contained" startIcon={<PublishIcon />} onClick={publish}>Опубликовать</Button>
                ) : (
                  <Button size="small" startIcon={<UnpublishIcon />} onClick={unpublish}>Снять с публикации</Button>
                )}
              </Stack>
            </Stack>

            {draftStatus?.has_unpublished_changes && (
              <Alert severity="info" sx={{ mb: 2 }}>
                Есть неопубликованные изменения. Ученики увидят их после нажатия «Опубликовать».
              </Alert>
            )}
            {validation && !validation.valid && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 0.5 }}>Публикация заблокирована — исправьте ошибки:</Typography>
                <Stack component="ul" spacing={0.25} sx={{ m: 0, pl: 2.5 }}>
                  {validation.errors.map((issue) => {
                    const item = issue.item_id == null ? undefined : findNode(tree, issue.item_id);
                    const canResolve = canManage && issue.code === 'ARCHIVED_REQUIRED_ITEM' && item?.is_archived && item.is_required;
                    return (
                      <li key={`${issue.code}-${issue.item_id}-${issue.message}`}>
                        <Typography variant="body2">{issue.message}</Typography>
                        {canResolve && <Button size="small" variant="outlined" color="warning" sx={{ mt: 0.5, mb: 0.5 }}
                          disabled={archiveRequiredBusy || loading} onClick={() => makeArchivedOptional(item.id)}>
                          Снять обязательность (оставить в архиве)
                        </Button>}
                      </li>
                    );
                  })}
                </Stack>
              </Alert>
            )}

            {loading ? <CircularProgress size={24} /> : (
              <Paper variant="outlined">
                <SiblingsList
                  items={tree}
                  depth={0}
                  parentId={null}
                  canManage={canManage}
                  onReorder={reorderSiblings}
                  onAddChild={openCreate} onEdit={openEdit} onArchive={toggleArchive} onDelete={setDeleteTarget}
                  onConvertToSubmodule={convertModuleToSubmodule}
                />
                {tree.length === 0 && (
                  <Stack spacing={1} sx={{ p: 2 }}>
                    <Typography variant="caption" color="text.secondary">В черновике пока пусто.</Typography>
                    {selected.status === 'published' && (
                      <Button size="small" variant="outlined" onClick={restoreDraft} sx={{ alignSelf: 'flex-start' }}>
                        Восстановить черновик из опубликованной версии
                      </Button>
                    )}
                  </Stack>
                )}
              </Paper>
            )}
          </>
        )}
      </Box>

      <Dialog open={createOpen} onClose={() => setCreateOpen(false)}>
        <DialogTitle>Новый курс</DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Название" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} sx={{ mt: 1 }} />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCreateOpen(false)}>Отмена</Button>
          <Button variant="contained" disabled={!newTitle.trim()} onClick={createCourse}>Создать</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={packageImportOpen} onClose={packageImportLoading ? undefined : closePackageImport} fullWidth maxWidth="md">
        <DialogTitle>Импорт модуля из JSON</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Выберите JSON-пакет и все ассеты из asset_manifest. Сначала выполняется preview, затем пакет создаётся в черновике выбранного курса.
          </Typography>
          <Stack spacing={2}>
            <Button component="label" variant="outlined" disabled={packageImportLoading}>
              {packageFile ? `Пакет: ${packageFile.name}` : 'Выбрать JSON-пакет'}
              <input hidden type="file" accept=".json,application/json" onChange={(event) => {
                setPackageFile(event.target.files?.[0] || null);
                setPackagePreview(null);
                event.target.value = '';
              }} />
            </Button>
            <Button component="label" variant="outlined" disabled={packageImportLoading}>
              {packageAssets.length ? `Ассетов выбрано: ${packageAssets.length}` : 'Выбрать ассеты (PNG/JPG/GIF/WEBP)'}
              <input hidden type="file" multiple accept=".png,.jpg,.jpeg,.gif,.webp" onChange={(event) => {
                setPackageAssets(Array.from(event.target.files || []));
                setPackagePreview(null);
                event.target.value = '';
              }} />
            </Button>
            <Button component="label" variant="text" disabled={packageImportLoading}>
              Выбрать папку ассетов
              <input hidden type="file" multiple accept=".png,.jpg,.jpeg,.gif,.webp" {...({ webkitdirectory: '', directory: '' } as any)} onChange={(event) => {
                setPackageAssets(Array.from(event.target.files || []).filter((file) => /\.(png|jpe?g|gif|webp)$/i.test(file.name)));
                setPackagePreview(null);
                event.target.value = '';
              }} />
            </Button>
            {packagePreview && (
              <Alert severity={packagePreview.valid ? 'success' : 'error'}>
                <Typography variant="subtitle2">{packagePreview.valid ? 'Пакет готов к импорту' : 'Пакет требует исправлений'}</Typography>
                <Typography variant="body2">
                  Узлов: {packagePreview.nodes}; уроков: {packagePreview.lessons}; лекций: {packagePreview.lectures}; тестов: {packagePreview.quizzes}; Snap-заданий: {packagePreview.snap_tasks}; ассетов: {packagePreview.assets}.
                </Typography>
                {!!packagePreview.missing_assets.length && <Typography variant="body2">Не найдены ассеты: {packagePreview.missing_assets.join(', ')}</Typography>}
                {!!packagePreview.errors.length && <Typography variant="body2">Ошибки: {packagePreview.errors.join('; ')}</Typography>}
                {!!packagePreview.warnings.length && <Typography variant="body2">Предупреждения: {packagePreview.warnings.join('; ')}</Typography>}
              </Alert>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={closePackageImport} disabled={packageImportLoading}>Отмена</Button>
          <Button variant="outlined" onClick={previewPackage} disabled={!packageFile || packageImportLoading}>
            {packageImportLoading ? <CircularProgress size={18} /> : 'Проверить'}
          </Button>
          <Button variant="contained" onClick={importPackage} disabled={!packagePreview?.valid || packageImportLoading}>
            Создать черновик
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={examImportOpen} onClose={examImportBusy ? undefined : () => { setExamImportOpen(false); setExamImportPreview(null); }} fullWidth maxWidth="sm">
        <DialogTitle>Импорт заданий ЕГЭ</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Загрузите CSV с колонками title;content;answer;checker;module. Сначала проверьте строки, затем создайте задания в черновике.</Typography>
          <Button component="label" variant="outlined" disabled={examImportBusy}>
            {examImportFile?.name || 'Выбрать CSV'}
            <input hidden type="file" accept=".csv,text/csv" onChange={(e) => { setExamImportFile(e.target.files?.[0] || null); setExamImportPreview(null); e.target.value = ''; }} />
          </Button>
          {examImportPreview && <Alert sx={{ mt: 2 }} severity={examImportPreview.error_count ? 'error' : 'success'}>
            Строк: {examImportPreview.rows?.length}; готовы: {examImportPreview.valid_count}; ошибки: {examImportPreview.error_count}; дубликаты: {examImportPreview.duplicate_count}
            {!!examImportPreview.rows?.some((row: any) => row.errors?.length) && <Typography variant="body2">{examImportPreview.rows.filter((row: any) => row.errors?.length).map((row: any) => `Строка ${row.line}: ${row.errors.join(', ')}`).join('; ')}</Typography>}
          </Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setExamImportOpen(false)} disabled={examImportBusy}>Отмена</Button>
          <Button onClick={previewExamImport} disabled={!examImportFile || examImportBusy}>{examImportBusy ? <CircularProgress size={18} /> : 'Проверить'}</Button>
          <Button variant="contained" onClick={runExamImport} disabled={!examImportPreview || !!examImportPreview.error_count || examImportBusy}>Создать черновик</Button>
        </DialogActions>
      </Dialog>

      <Dialog
        open={!!nodeDialog && nodeDialog.type !== 'task' && nodeDialog.type !== 'snap_task' && nodeDialog.type !== 'gdevelop_task' && nodeDialog.type !== 'turtle_task' && nodeDialog.type !== 'quiz' && nodeDialog.type !== 'oge_task' && nodeDialog.type !== 'ege_task'}
        onClose={() => setNodeDialog(null)} fullWidth
        maxWidth={nodeDialog?.type === 'theory' && (interactiveSourceMode || isVisualLecture(nodeContent)) ? 'lg' : nodeDialog?.type === 'theory' || nodeDialog?.type === 'project' ? 'md' : 'sm'}
        fullScreen={narrowEditor && nodeDialog?.type === 'theory' && (interactiveSourceMode || isVisualLecture(nodeContent))}
      >
        <DialogTitle>
          {nodeDialog?.editing ? 'Редактирование' : STRUCTURAL_TYPE_SET.has(nodeDialog?.type || '')
            ? `Новый узел «${CODELAB_STRUCTURAL_LABEL[nodeDialog?.type as CodelabStructuralType]}»`
            : nodeDialog?.type === 'project' ? 'Новый проект' : 'Новый материал'}
        </DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Заголовок" value={nodeTitle} onChange={(e) => setNodeTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />
          {nodeDialog?.type === 'theory' && (
            <Stack spacing={1} sx={{ mb: 2 }}>
              <Box component={interactiveSourceMode || isInteractiveLecture(nodeContent) ? 'details' : 'div'} sx={{ minWidth: 0 }}>
                {(interactiveSourceMode || isInteractiveLecture(nodeContent)) && <Typography component="summary" variant="body2" color="text.secondary" sx={{ cursor: 'pointer' }}>Дополнительные действия: импорт и экспорт</Typography>}
                <Typography variant="caption" color="text.secondary">Интерактивный материал: загрузите файл .clesson с поддерживаемыми заданиями и встроенными растровыми иллюстрациями. Произвольный JavaScript не выполняется. Для отдельной теории с фирменным оформлением используйте импорт HTML-лекции.</Typography>
              <Stack direction="row" flexWrap="wrap" gap={1} sx={{ mt: 1 }}>
                <Button component="label" variant="outlined" disabled={itemDetailLoading}>Импорт .clesson
                  <input hidden type="file" accept=".clesson,.txt,application/json,text/plain" onChange={async e => {
                    const file=e.target.files?.[0]; e.target.value=''; if(!file)return;
                    try{
                      if(file.size>8_000_000)throw new Error('Файл больше 8 МБ');
                      const source=await file.text();validateInteractiveMarkup(parseInteractiveLecture(source));
                      if(nodeContent.trim() && !window.confirm('Заменить текущий материал подготовленным интерактивным уроком?'))return;
                      setNodeContent(source);setInteractiveSourceMode(true);setInteractiveImportError('');
                    }catch(error){setInteractiveImportError(error instanceof Error?error.message:'Не удалось прочитать файл');}
                  }}/>
                </Button>
                <Button component="label" variant="outlined" disabled={itemDetailLoading}>Импорт HTML-лекции
                  <input hidden type="file" accept=".html,.htm,text/html" aria-label="Выбрать файл HTML-лекции" onChange={async e => {
                    const file=e.target.files?.[0]; e.target.value=''; if(!file)return;
                    try {
                      if(!/\.html?$/i.test(file.name)) throw new Error('Выберите HTML-файл (.html или .htm).');
                      if(file.size>MAX_VISUAL_LECTURE_BYTES) throw new Error('HTML-лекция превышает 4 МБ.');
                      const prepared=importVisualLecture(await file.text());
                      if(nodeContent.trim() && !window.confirm('Заменить текущий материал визуальной HTML-лекцией?')) return;
                      setInteractiveSourceMode(false);setNodeContent(prepared);setInteractiveImportError('');
                    } catch(error) {setInteractiveImportError(error instanceof Error?error.message:'Не удалось прочитать HTML-файл');}
                  }}/>
                </Button>
                {!interactiveSourceMode && !isInteractiveLecture(nodeContent) && <Button variant="outlined" disabled={itemDetailLoading} onClick={()=>{
                  if(nodeContent.trim()&&!window.confirm('Заменить текущий текст новой интерактивной лекцией?'))return;
                  setNodeContent(newInteractiveSource());setInteractiveSourceMode(true);setInteractiveImportError('');
                }}>Создать интерактивную лекцию</Button>}
                {(interactiveSourceMode || isInteractiveLecture(nodeContent)) && <Button onClick={()=>{
                  const objectUrl=URL.createObjectURL(new Blob([nodeContent],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=objectUrl;a.download='interactive-lesson.clesson';a.click();setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
                }}>Скачать исходник</Button>}
              {(interactiveSourceMode || isInteractiveLecture(nodeContent)) && <Button color="warning" onClick={()=>{if(window.confirm('Заменить интерактивный исходник обычным пустым материалом?')){setInteractiveSourceMode(false);setNodeContent('');setInteractiveImportError('');}}}>Перейти к обычному материалу</Button>}
              </Stack>
              </Box>
              {!!interactiveImportError&&<Alert severity="error">{interactiveImportError}</Alert>}
              {isVisualLecture(nodeContent)&&!itemDetailLoading&&<>
                <Alert severity="info">Визуальная HTML-лекция. Предпросмотр использует фирменное оформление; неподдерживаемые стили, скрипты и внешние ресурсы не сохраняются. Чтобы изменить материал, импортируйте обновлённый HTML-файл.</Alert>
                <Box sx={{display:'flex',justifyContent:'flex-end'}}><Button color="warning" onClick={()=>{if(window.confirm('Заменить HTML-лекцию обычным пустым материалом?')){setInteractiveSourceMode(false);setNodeContent('');setInteractiveImportError('');}}}>Перейти к обычному материалу</Button></Box>
                <VisualLecture content={nodeContent}/>
              </> }
              {(interactiveSourceMode || isInteractiveLecture(nodeContent))&&<>
                {!itemDetailLoading&&<InteractiveLectureEditor source={nodeContent} onChange={v=>{setNodeContent(v);setInteractiveImportError('');}}/>}
              </>}
            </Stack>
          )}
          {(nodeDialog?.type === 'project' || (nodeDialog?.type === 'theory' && !interactiveSourceMode && !isInteractiveLecture(nodeContent) && !isVisualLecture(nodeContent))) && (
            <NotesEditor
              value={nodeContent}
              onChange={setNodeContent}
              placeholder={nodeDialog?.type === 'project' ? 'Условие проекта — что сдать, требования к файлам…' : 'Текст лекции — форматирование, изображения (вставьте через Ctrl+V), видео, ссылки…'}
              onUploadImage={async (file) => (await api.uploadFile(file)).url}
            />
          )}
          {nodeDialog?.type === 'project' && (
            <TextField
              fullWidth type="datetime-local" label="Срок сдачи (необязательно)" InputLabelProps={{ shrink: true }}
              value={projectDueAt} onChange={(e) => setProjectDueAt(e.target.value)} sx={{ mt: 2 }}
            />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNodeDialog(null)}>Отмена</Button>
          <Button variant="contained" disabled={!nodeTitle.trim() || itemDetailLoading} onClick={saveNode}>{nodeDialog?.editing ? 'Сохранить' : 'Добавить'}</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={['oge_task', 'ege_task'].includes(nodeDialog?.type || '')} onClose={() => setNodeDialog(null)} fullWidth maxWidth="md">
        <DialogTitle>{nodeDialog?.editing ? `Редактирование задания ${nodeDialog.type === 'ege_task' ? 'ЕГЭ' : 'ОГЭ'}` : `Новое задание ${nodeDialog?.type === 'ege_task' ? 'ЕГЭ' : 'ОГЭ'}`}</DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Название" value={nodeTitle} onChange={(e) => setNodeTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Ученик увидит условие и поле для ответа. Ответ хранится отдельно и автоматически проверяется.
          </Typography>
          <NotesEditor
            value={nodeContent}
            onChange={setNodeContent}
            placeholder="Условие задания ОГЭ — форматирование, изображения, формулы…"
            onUploadImage={async (file) => (await api.uploadFile(file)).url}
          />
          <Stack spacing={1} sx={{ mt: 2 }}>
            <Typography variant="subtitle2">Файлы к заданию ОГЭ</Typography>
            <input
              type="file" multiple disabled={ogeAttachmentLoading}
              aria-label="Прикрепить файл к заданию ОГЭ"
              onChange={async (event) => {
                const files = Array.from(event.target.files || []);
                if (!files.length) return;
                setOgeAttachmentLoading(true);
                try {
                  const uploaded = await Promise.all(files.map(async (file) => ({
                    ...(await api.uploadTaskAttachment(file)),
                    filename: file.name, contentType: file.type || 'application/octet-stream', size: file.size,
                  })));
                  setOgeAttachments((prev) => [...prev, ...uploaded]);
                } catch (e: any) {
                  onToast({ msg: errMsg(e), err: true });
                } finally {
                  setOgeAttachmentLoading(false);
                  event.target.value = '';
                }
              }}
            />
            {!!ogeAttachments.length && (
              <Stack spacing={0.5}>
                {ogeAttachments.map((file) => (
                  <Stack key={`${file.url}-${file.filename}`} direction="row" alignItems="center" spacing={1}>
                    <AttachFileIcon fontSize="small" color="action" />
                    <Typography variant="body2" sx={{ flex: 1 }}>{file.filename}</Typography>
                    <IconButton size="small" onClick={() => setOgeAttachments((prev) => prev.filter((item) => item.url !== file.url))}>
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </Stack>
                ))}
              </Stack>
            )}
            <Typography variant="caption" color="text.secondary">
              Word, PowerPoint, Excel, PDF, RAR, ZIP и другие файлы.
            </Typography>
          </Stack>
          <TextField
            fullWidth required label="Правильный ответ" value={ogeAnswer}
            onChange={(e) => setOgeAnswer(e.target.value)}
            helperText="Ответ хранится на сервере и не показывается ученику. Можно использовать точку или запятую."
            sx={{ mt: 2 }}
          />
          <Stack spacing={1} sx={{ mt: 2 }}>
            <TextField select fullWidth label="Тип проверки" value={ogeChecker} onChange={(e) => setOgeChecker(e.target.value)}>
              <MenuItem value="number">Число</MenuItem><MenuItem value="integer">Целое число</MenuItem>
              <MenuItem value="decimal">Десятичное число с погрешностью</MenuItem><MenuItem value="text">Текст</MenuItem>
              <MenuItem value="boolean">Да / нет</MenuItem><MenuItem value="custom">Точное совпадение</MenuItem>
            </TextField>
            <TextField fullWidth multiline minRows={2} label="Допустимые варианты ответа" value={ogeAcceptedAnswers}
              onChange={(e) => setOgeAcceptedAnswers(e.target.value)} helperText="По одному варианту в строке или через запятую" />
            {(ogeChecker === 'decimal' || ogeChecker === 'number') && <TextField fullWidth type="number" label="Погрешность" value={ogeTolerance}
              onChange={(e) => setOgeTolerance(e.target.value)} helperText="Оставьте пустым для точного сравнения" />}
            {(ogeChecker === 'text' || ogeChecker === 'custom') && <FormControlLabel control={<Checkbox checked={ogeCaseSensitive} onChange={(e) => setOgeCaseSensitive(e.target.checked)} />} label="Учитывать регистр" />}
            <FormControlLabel control={<Checkbox checked={ogeIgnoreSpaces} onChange={(e) => setOgeIgnoreSpaces(e.target.checked)} />} label="Игнорировать пробелы по краям" />
            <TextField fullWidth multiline minRows={2} label="Объяснение ответа (необязательно)" value={ogeExplanation}
              onChange={(e) => setOgeExplanation(e.target.value)} />
            <TextField fullWidth type="number" label="Максимум попыток" value={ogeMaxAttempts}
              onChange={(e) => setOgeMaxAttempts(e.target.value)} helperText="Пусто — без ограничения" />
            <FormControlLabel control={<Checkbox checked={ogeAllowRetryAfterSuccess} onChange={(e) => setOgeAllowRetryAfterSuccess(e.target.checked)} />} label="Разрешать повторную попытку после верного ответа" />
            <FormControlLabel control={<Checkbox checked={ogeShowResultImmediately} onChange={(e) => setOgeShowResultImmediately(e.target.checked)} />} label="Показывать результат сразу" />
            <FormControlLabel control={<Checkbox checked={ogeShowCorrectAnswer} onChange={(e) => setOgeShowCorrectAnswer(e.target.checked)} />} label="Показывать правильный ответ при проверке" />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNodeDialog(null)}>Отмена</Button>
          <Button variant="contained" disabled={!nodeTitle.trim() || !nodeContent.trim() || !ogeAnswer.trim() || itemDetailLoading} onClick={saveNode}>
            {nodeDialog?.editing ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={nodeDialog?.type === 'task'} onClose={() => setNodeDialog(null)} fullWidth maxWidth="md">
        <DialogTitle>{nodeDialog?.editing ? 'Редактирование задачи' : 'Новая задача (Python, stdin/stdout)'}</DialogTitle>
        <DialogContent>
          {taskLoading ? <CircularProgress size={24} sx={{ mt: 2 }} /> : (
            <>
              <TextField autoFocus fullWidth label="Название" value={nodeTitle} onChange={(e) => setNodeTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />

              <Typography variant="subtitle2" sx={{ mb: 1 }}>Условие задачи</Typography>
              <NotesEditor
                value={taskStatement}
                onChange={setTaskStatement}
                placeholder="Условие задачи — форматирование, изображения (Ctrl+V), видео, ссылки…"
                onUploadImage={async (file) => (await api.uploadFile(file)).url}
              />

              <Stack spacing={1} sx={{ mt: 2 }}>
                <Typography variant="subtitle2">Файлы к заданию</Typography>
                <input
                    type="file" multiple disabled={taskAttachmentLoading}
                    aria-label="Прикрепить файл к заданию"
                    onChange={async (event) => {
                      const files = Array.from(event.target.files || []);
                      if (!files.length) return;
                      setTaskAttachmentLoading(true);
                      try {
                        const uploaded = await Promise.all(files.map(async (file) => ({
                          ...(await api.uploadTaskAttachment(file)),
                          filename: file.name, contentType: file.type || 'application/octet-stream', size: file.size,
                        })));
                        setTaskAttachments((prev) => [...prev, ...uploaded]);
                      } catch (e: any) {
                        onToast({ msg: errMsg(e), err: true });
                      } finally {
                        setTaskAttachmentLoading(false);
                        event.target.value = '';
                      }
                    }}
                />
                {!!taskAttachments.length && (
                  <Stack spacing={0.5}>
                    {taskAttachments.map((file) => (
                      <Stack key={`${file.url}-${file.filename}`} direction="row" alignItems="center" spacing={1}>
                        <AttachFileIcon fontSize="small" color="action" />
                        <Typography variant="body2" sx={{ flex: 1 }}>{file.filename}</Typography>
                        <IconButton size="small" onClick={() => setTaskAttachments((prev) => prev.filter((item) => item.url !== file.url))}>
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Stack>
                    ))}
                  </Stack>
                )}
                <Typography variant="caption" color="text.secondary">
                  Можно прикреплять Word, PowerPoint, Excel, PDF, архивы и другие файлы.
                </Typography>
              </Stack>

              <Stack direction="row" spacing={2} sx={{ mt: 2 }}>
                <TextField fullWidth label="Формат ввода" value={taskInputFormat} onChange={(e) => setTaskInputFormat(e.target.value)} />
                <TextField fullWidth label="Формат вывода" value={taskOutputFormat} onChange={(e) => setTaskOutputFormat(e.target.value)} />
              </Stack>

              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mt: 3, mb: 1 }}>
                <Typography variant="subtitle2">Тесты</Typography>
                <Button size="small" onClick={addTestRow}>+ Добавить тест</Button>
              </Stack>
              <Stack spacing={1.5}>
                {taskTests.map((t, i) => (
                  <Paper key={i} variant="outlined" sx={{ p: 1.5 }}>
                    <Stack direction="row" spacing={1.5}>
                      <TextField
                        fullWidth multiline minRows={2} label={`Вход #${i + 1}`}
                        value={t.input} onChange={(e) => updateTestRow(i, { input: e.target.value })}
                      />
                      <TextField
                        fullWidth multiline minRows={2} label="Ожидаемый вывод"
                        value={t.expected} onChange={(e) => updateTestRow(i, { expected: e.target.value })}
                      />
                    </Stack>
                    <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mt: 0.5 }}>
                      <FormControlLabel
                        control={<Checkbox size="small" checked={!t.is_hidden} onChange={(e) => updateTestRow(i, { is_hidden: !e.target.checked })} />}
                        label={<Typography variant="body2">Виден ученику (пример)</Typography>}
                      />
                      <IconButton size="small" onClick={() => removeTestRow(i)} disabled={taskTests.length === 1}>
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </Stack>
                  </Paper>
                ))}
              </Stack>
            </>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNodeDialog(null)}>Отмена</Button>
          <Button variant="contained" disabled={!nodeTitle.trim() || taskLoading} onClick={saveNode}>
            {nodeDialog?.editing ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog
        open={nodeDialog?.type === 'snap_task' || nodeDialog?.type === 'gdevelop_task' || nodeDialog?.type === 'turtle_task'}
        onClose={() => setNodeDialog(null)} fullWidth maxWidth="md"
      >
        <DialogTitle>
          {nodeDialog && (nodeDialog.editing ? `Редактирование ${STEP_TASK_LABEL[nodeDialog.type]}` : `Новое ${STEP_TASK_LABEL[nodeDialog.type]}`)}
        </DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Название" value={nodeTitle} onChange={(e) => setNodeTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Ученик увидит инструкцию слева, а справа — постоянную панель {nodeDialog && STEP_TASK_HINT[nodeDialog.type]}, которая
            не перезагружается при переходе между этапами. Этапы ниже — то, что листается слева.
          </Typography>

          <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
            <Typography variant="subtitle2">Этапы</Typography>
            <Button size="small" onClick={addStepRow}>+ Добавить этап</Button>
          </Stack>
          <Stack spacing={2}>
            {snapSteps.map((s, i) => (
              <Paper key={i} variant="outlined" sx={{ p: 1.5 }}>
                <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
                  <TextField
                    fullWidth size="small" label={`Заголовок этапа ${i + 1}`}
                    value={s.title} onChange={(e) => updateStepRow(i, { title: e.target.value })}
                  />
                  <IconButton size="small" onClick={() => removeStepRow(i)} disabled={snapSteps.length === 1}>
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Stack>
                <NotesEditor
                  value={s.content}
                  onChange={(v) => updateStepRow(i, { content: v })}
                  placeholder="Текст этапа — форматирование, изображения (Ctrl+V), видео, ссылки…"
                  onUploadImage={async (file) => (await api.uploadFile(file)).url}
                />
                <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1 }}>
                  <Button component="label" size="small" variant="outlined" disabled={snapAssetLoading} startIcon={<AttachFileIcon />}>
                    Добавить спрайт
                    <input hidden type="file" accept=".png,.jpg,.jpeg,.gif,.webp,image/png,image/jpeg,image/gif,image/webp"
                      onChange={(e) => uploadSnapAsset(i, 'sprite', e)} />
                  </Button>
                  <Button component="label" size="small" variant="outlined" disabled={snapAssetLoading}>
                    Добавить фон
                    <input hidden type="file" accept=".png,.jpg,.jpeg,.gif,.webp,image/png,image/jpeg,image/gif,image/webp"
                      onChange={(e) => uploadSnapAsset(i, 'background', e)} />
                  </Button>
                </Stack>
                {!!s.assets?.length && (
                  <Stack spacing={0.5} sx={{ mt: 1 }}>
                    {s.assets.map((asset) => (
                      <Stack key={asset.id} direction="row" spacing={1} alignItems="center">
                        <Typography variant="body2" sx={{ flex: 1 }}>
                          {asset.kind === 'sprite' ? 'Спрайт' : 'Фон'}: {asset.filename}
                        </Typography>
                        <IconButton size="small" onClick={() => removeSnapAsset(i, asset.id)} aria-label="Удалить материал">
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Stack>
                    ))}
                  </Stack>
                )}
              </Paper>
            ))}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNodeDialog(null)}>Отмена</Button>
          <Button variant="contained" disabled={!nodeTitle.trim() || itemDetailLoading} onClick={saveNode}>
            {nodeDialog?.editing ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={nodeDialog?.type === 'quiz'} onClose={() => setNodeDialog(null)} fullWidth maxWidth="md">
        <DialogTitle>{nodeDialog?.editing ? 'Редактирование теста' : 'Новый тест'}</DialogTitle>
        <DialogContent>
          <TextField autoFocus fullWidth label="Название" value={nodeTitle} onChange={(e) => setNodeTitle(e.target.value)} sx={{ mt: 1, mb: 2 }} />
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Один тип вопроса — несколько правильных ответов (отметьте галочкой один или несколько
            вариантов). Балл ученика — процент вопросов, отвеченных полностью верно.
          </Typography>

          <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
            <Typography variant="subtitle2">Вопросы</Typography>
            <Stack direction="row" spacing={1}>
              <Button size="small" onClick={() => setQuizImportOpen(true)}>Импорт из текста</Button>
              <Button size="small" onClick={addQuestionRow}>+ Добавить вопрос</Button>
            </Stack>
          </Stack>
          <Stack spacing={2}>
            {quizQuestions.map((q, qi) => (
              <Paper key={qi} variant="outlined" sx={{ p: 1.5 }}>
                <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
                  <TextField
                    fullWidth size="small" label={`Вопрос ${qi + 1}`}
                    value={q.text} onChange={(e) => updateQuestionText(qi, e.target.value)}
                  />
                  <TextField
                    select size="small" label="Тип" value={q.kind || 'choice'}
                    onChange={(e) => updateQuestionKind(qi, e.target.value as 'choice' | 'short_text')}
                    SelectProps={{ native: true }} sx={{ minWidth: 150 }}
                  >
                    <option value="choice">Варианты</option>
                    <option value="short_text">Короткий ответ</option>
                  </TextField>
                  <IconButton size="small" onClick={() => removeQuestionRow(qi)} disabled={quizQuestions.length === 1}>
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Stack>
                {q.kind === 'short_text' ? (
                  <Stack spacing={1} sx={{ pl: 2 }}>
                    <TextField
                      fullWidth multiline minRows={2} size="small"
                      label="Допустимые ответы — по одному на строке"
                      value={(q.accepted_answers || []).join('\n')}
                      onChange={(e) => updateAcceptedAnswers(qi, e.target.value)}
                    />
                    <Typography variant="caption" color="text.secondary">
                      По умолчанию регистр и пробелы не учитываются.
                    </Typography>
                  </Stack>
                ) : (
                  <Stack spacing={1} sx={{ pl: 2 }}>
                    {q.options.map((o, oi) => (
                      <Stack key={oi} direction="row" spacing={1} alignItems="center">
                        <FormControlLabel
                          sx={{ m: 0 }}
                          control={<Checkbox size="small" checked={o.correct} onChange={() => toggleOptionCorrect(qi, oi)} />}
                          label=""
                        />
                        <TextField
                          fullWidth size="small" label={`Вариант ${oi + 1}`}
                          value={o.text} onChange={(e) => updateOptionText(qi, oi, e.target.value)}
                        />
                        <IconButton size="small" onClick={() => removeOptionRow(qi, oi)} disabled={q.options.length <= 2}>
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Stack>
                    ))}
                    <Button size="small" onClick={() => addOptionRow(qi)} sx={{ alignSelf: 'flex-start' }}>+ Вариант</Button>
                  </Stack>
                )}
              </Paper>
            ))}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNodeDialog(null)}>Отмена</Button>
          <Button variant="contained" disabled={!nodeTitle.trim() || itemDetailLoading} onClick={saveNode}>
            {nodeDialog?.editing ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={quizImportOpen} onClose={() => setQuizImportOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>Импорт вопросов из текста</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Вопросы разделяйте пустой строкой. Первая строка блока — текст вопроса, следующие —
            варианты ответа, по одному на строке. Правильный вариант отметьте в начале строки
            символом <code>[x]</code> или <code>*</code>. Импортированные вопросы добавятся к уже
            заполненным в форме.
          </Typography>
          <Paper variant="outlined" sx={{ p: 1.5, mb: 2, bgcolor: 'action.hover' }}>
            <Typography variant="caption" component="pre" sx={{ m: 0, whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}>
{`Сколько будет 2 + 2?
[ ] 3
[x] 4
[ ] 5

Какие из чисел чётные?
[x] 2
[ ] 3
[x] 4`}
            </Typography>
          </Paper>
          <TextField
            autoFocus fullWidth multiline minRows={10} placeholder="Вставьте сюда текст вопросов…"
            value={quizImportText} onChange={(e) => setQuizImportText(e.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setQuizImportOpen(false)}>Отмена</Button>
          <Button variant="contained" disabled={!quizImportText.trim()} onClick={applyQuizImport}>Импортировать</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={!!deleteTarget} onClose={() => setDeleteTarget(null)}>
        <DialogTitle>Удалить «{deleteTarget?.title}»?</DialogTitle>
        <DialogContent>
          <Typography color="text.secondary">
            Вместе с этим узлом безвозвратно удалятся все вложенные материалы, задачи и подпункты. Отменить нельзя.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteTarget(null)}>Отмена</Button>
          <Button variant="contained" color="error" onClick={confirmDelete}>Удалить</Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}

export const PROJECT_STATUS_LABEL: Record<string, string> = {
  draft: 'Черновик', submitted: 'Ждёт проверки', needs_revision: 'На доработке', accepted: 'Принято',
};

function collectProjectItems(nodes: CodelabLearningItem[]): CodelabLearningItem[] {
  return nodes.flatMap((n) => [...(n.type === 'project' ? [n] : []), ...collectProjectItems(n.children)]);
}

// ────────────────────── Проекты (файлы ученика, ручная проверка) ──────────────

export function ProjectReviewDialog({ courseId, itemId, submissionId, onClose, onSaved, onToast }: {
  courseId: number; itemId: number; submissionId: number;
  onClose: () => void; onSaved: () => void; onToast: (t: Toast) => void;
}) {
  const [detail, setDetail] = useState<CodelabProjectSubmission | null>(null);
  const [score, setScore] = useState('');
  const [comment, setComment] = useState('');
  const [commentDrafts, setCommentDrafts] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState(false);

  const load = () => api.getProjectSubmission(courseId, itemId, submissionId).then(setDetail).catch((e) => onToast({ msg: errMsg(e), err: true }));

  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [submissionId]);

  const addComment = async (fileId: number) => {
    const body = (commentDrafts[fileId] || '').trim();
    if (!body) return;
    try {
      await api.commentProjectFile(courseId, itemId, submissionId, fileId, body);
      setCommentDrafts((prev) => ({ ...prev, [fileId]: '' }));
      load();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const review = async (decision: 'accepted' | 'needs_revision') => {
    if (!comment.trim()) { onToast({ msg: 'Комментарий обязателен', err: true }); return; }
    if (decision === 'accepted' && score === '') { onToast({ msg: 'При принятии нужно поставить оценку', err: true }); return; }
    setSaving(true);
    try {
      await api.reviewProjectSubmission(courseId, itemId, submissionId, decision, score === '' ? null : Number(score), comment);
      onToast({ msg: decision === 'accepted' ? 'Работа принята' : 'Отправлено на доработку' });
      onSaved();
      onClose();
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setSaving(false);
    }
  };

  const canReview = detail?.status === 'submitted';

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Проверка проекта{detail ? ` — попытка ${detail.attempt_number}` : ''}</DialogTitle>
      <DialogContent>
        {!detail ? <CircularProgress size={24} /> : (
          <Stack spacing={2}>
            <Stack direction="row" spacing={1}>
              <Chip size="small" label={PROJECT_STATUS_LABEL[detail.status] || detail.status} />
              {detail.is_overdue && <Chip size="small" color="error" label="Просрочено" />}
            </Stack>

            <Stack spacing={1.5}>
              {detail.files.map((f) => (
                <Paper key={f.id} variant="outlined" sx={{ p: 1.5 }}>
                  <Stack direction="row" justifyContent="space-between" alignItems="center">
                    <Typography variant="body2">{f.original_filename} <Typography component="span" variant="caption" color="text.secondary">({(f.size / 1024).toFixed(1)} КБ)</Typography></Typography>
                    <Button size="small" onClick={() => api.downloadProjectFile(courseId, itemId, submissionId, f.id).catch((e: any) => onToast({ msg: errMsg(e), err: true }))}>
                      Скачать
                    </Button>
                  </Stack>
                  {f.comments.length > 0 && (
                    <Stack spacing={0.5} sx={{ mt: 1 }}>
                      {f.comments.map((c) => (
                        <Typography key={c.id} variant="body2" color="text.secondary"><b>{c.author_full_name}:</b> {c.body}</Typography>
                      ))}
                    </Stack>
                  )}
                  <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
                    <TextField
                      size="small" fullWidth placeholder="Комментарий к файлу"
                      value={commentDrafts[f.id] || ''}
                      onChange={(e) => setCommentDrafts((prev) => ({ ...prev, [f.id]: e.target.value }))}
                    />
                    <Button size="small" onClick={() => addComment(f.id)}>Отправить</Button>
                  </Stack>
                </Paper>
              ))}
              {detail.files.length === 0 && <Typography variant="body2" color="text.secondary">Файлов нет.</Typography>}
            </Stack>

            {detail.history.length > 0 && (
              <Box>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>Предыдущие попытки</Typography>
                <Stack spacing={0.5}>
                  {detail.history.map((h) => (
                    <Typography key={h.id} variant="body2" color="text.secondary">
                      Попытка {h.attempt_number} — {PROJECT_STATUS_LABEL[h.status] || h.status}{h.score !== null ? ` · ${h.score}` : ''}
                    </Typography>
                  ))}
                </Stack>
              </Box>
            )}

            {canReview ? (
              <Box>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>Решение</Typography>
                <Stack direction="row" spacing={2}>
                  <TextField size="small" type="number" label="Оценка" value={score} onChange={(e) => setScore(e.target.value)} sx={{ width: 120 }} />
                  <TextField size="small" fullWidth label="Комментарий (обязателен)" value={comment} onChange={(e) => setComment(e.target.value)} />
                </Stack>
              </Box>
            ) : (
              detail.review_comment && (
                <Box>
                  <Typography variant="subtitle2">Комментарий тренера</Typography>
                  <Typography variant="body2" color="text.secondary">{detail.review_comment}{detail.score !== null ? ` · Оценка: ${detail.score}` : ''}</Typography>
                </Box>
              )
            )}
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Закрыть</Button>
        {canReview && (
          <>
            <Button color="warning" disabled={saving} onClick={() => review('needs_revision')}>На доработку</Button>
            <Button variant="contained" disabled={saving} onClick={() => review('accepted')}>Принять</Button>
          </>
        )}
      </DialogActions>
    </Dialog>
  );
}

function ProjectsPanel({ courseId, onToast }: { courseId: number; onToast: (t: Toast) => void }) {
  const [items, setItems] = useState<CodelabLearningItem[]>([]);
  const [itemId, setItemId] = useState<number | ''>('');
  const [rows, setRows] = useState<CodelabProjectSubmissionReview[]>([]);
  const [loading, setLoading] = useState(false);
  const [reviewingId, setReviewingId] = useState<number | null>(null);

  useEffect(() => {
    api.getTree(courseId).then((t) => setItems(collectProjectItems(t))).catch((e) => onToast({ msg: errMsg(e), err: true }));
    setItemId('');
    setRows([]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  const loadRows = async (id: number) => {
    setLoading(true);
    try {
      setRows(await api.listProjectSubmissions(courseId, id));
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setLoading(false);
    }
  };

  const remind = async (submissionId: number) => {
    try {
      await api.remindProjectSubmission(courseId, itemId as number, submissionId);
      onToast({ msg: 'Напоминание отправлено' });
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  return (
    <Box>
      <Select
        size="small" displayEmpty value={itemId}
        onChange={(e) => { const id = e.target.value as number; setItemId(id); loadRows(id); }}
        sx={{ minWidth: 260, mb: 2 }}
      >
        <MenuItem value="" disabled>Выберите проект</MenuItem>
        {items.map((i) => <MenuItem key={i.id} value={i.id}>{i.title}</MenuItem>)}
        {items.length === 0 && <MenuItem value="" disabled>В курсе нет проектов</MenuItem>}
      </Select>

      {loading ? <CircularProgress size={24} /> : itemId && (
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Ученик</TableCell>
              <TableCell>Статус</TableCell>
              <TableCell>Попытка</TableCell>
              <TableCell>Оценка</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={`${r.student_external_ref}-${r.id}`}>
                <TableCell>{r.student_full_name}</TableCell>
                <TableCell>
                  <Stack direction="row" spacing={0.5} alignItems="center">
                    <Chip size="small" label={PROJECT_STATUS_LABEL[r.status] || r.status} />
                    {r.is_overdue && <Chip size="small" color="error" label="просрочено" />}
                  </Stack>
                </TableCell>
                <TableCell>{r.attempt_number}</TableCell>
                <TableCell>{r.score ?? '—'}</TableCell>
                <TableCell>
                  <Stack direction="row" spacing={1}>
                    <Button size="small" onClick={() => setReviewingId(r.id)}>Открыть</Button>
                    {(r.status === 'draft' || r.status === 'needs_revision') && (
                      <Button size="small" onClick={() => remind(r.id)}>Напомнить</Button>
                    )}
                  </Stack>
                </TableCell>
              </TableRow>
            ))}
            {rows.length === 0 && (
              <TableRow><TableCell colSpan={5}><Typography variant="caption" color="text.secondary">На этот проект пока никто не зачислен</Typography></TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      )}

      {reviewingId && itemId && (
        <ProjectReviewDialog
          courseId={courseId} itemId={itemId as number} submissionId={reviewingId}
          onClose={() => setReviewingId(null)}
          onSaved={() => loadRows(itemId as number)}
          onToast={onToast}
        />
      )}
    </Box>
  );
}

// ────────────────────── Посылки учеников (преподаватель) ──────────────────────

function SubmissionsTab({ onToast }: { onToast: (t: Toast) => void }) {
  const { user } = useAuth();
  const canRerun = hasPermission(user, 'codelab.manage'); // TASK-007 — авторское действие, не тренеру
  const [mode, setMode] = useState<'tasks' | 'projects'>('tasks');
  const [courses, setCourses] = useState<CodelabCourse[]>([]);
  const [courseId, setCourseId] = useState<number | ''>('');
  const [submissions, setSubmissions] = useState<CodelabSubmissionReview[]>([]);
  const [loading, setLoading] = useState(false);
  const [grading, setGrading] = useState<CodelabSubmissionReview | null>(null);
  const [gradeScore, setGradeScore] = useState('');
  const [gradeComment, setGradeComment] = useState('');
  const [selected, setSelected] = useState<Set<number>>(new Set());

  useEffect(() => {
    api.listCourses()
      .then((cs) => setCourses(cs.filter((c) => c.status === 'published')))
      .catch((e) => onToast({ msg: errMsg(e), err: true }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadSubmissions = async (id: number) => {
    setLoading(true);
    setSelected(new Set());
    try {
      setSubmissions(await api.listSubmissions(id));
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setLoading(false);
    }
  };

  const toggleSelected = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const rerunSelected = async () => {
    if (!courseId || selected.size === 0) return;
    try {
      const res = await api.rerunSubmissions(courseId, Array.from(selected));
      onToast({ msg: `Поставлено в очередь: ${res.requeued}` });
      loadSubmissions(courseId);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  const submitGrade = async () => {
    if (!grading || !courseId) return;
    try {
      await api.gradeSubmission(courseId, grading.submission_id, Number(gradeScore), gradeComment);
      onToast({ msg: 'Оценка сохранена' });
      setGrading(null);
      if (courseId) loadSubmissions(courseId);
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    }
  };

  return (
    <Box>
      <Tabs value={mode} onChange={(_, v) => setMode(v)} sx={{ mb: 2 }}>
        <Tab value="tasks" label="Задачи" />
        <Tab value="projects" label="Проекты" />
      </Tabs>

      <Select
        size="small"
        displayEmpty
        value={courseId}
        onChange={(e) => {
          const id = e.target.value as number;
          setCourseId(id);
          if (mode === 'tasks') loadSubmissions(id);
        }}
        sx={{ minWidth: 260, mb: 2 }}
      >
        <MenuItem value="" disabled>Выберите опубликованный курс</MenuItem>
        {courses.map((c) => <MenuItem key={c.id} value={c.id}>{c.title}</MenuItem>)}
      </Select>

      {mode === 'projects' && courseId && <ProjectsPanel courseId={courseId} onToast={onToast} />}

      {mode === 'tasks' && canRerun && courseId && (
        <Button
          size="small"
          variant="outlined"
          disabled={selected.size === 0}
          onClick={rerunSelected}
          sx={{ ml: 2, mb: 2 }}
        >
          Перепроверить выбранные ({selected.size})
        </Button>
      )}

      {mode === 'tasks' && (loading ? <CircularProgress size={24} /> : courseId && (
        <Table size="small">
          <TableHead>
            <TableRow>
              {canRerun && <TableCell padding="checkbox" />}
              <TableCell>Ученик</TableCell>
              <TableCell>Задача</TableCell>
              <TableCell>Статус</TableCell>
              <TableCell>Балл</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {submissions.map((s) => (
              <TableRow key={s.submission_id}>
                {canRerun && (
                  <TableCell padding="checkbox">
                    <Checkbox size="small" checked={selected.has(s.submission_id)} onChange={() => toggleSelected(s.submission_id)} />
                  </TableCell>
                )}
                <TableCell>{s.student_full_name}</TableCell>
                <TableCell>{s.item_title}</TableCell>
                <TableCell>{s.verdict || s.status}</TableCell>
                <TableCell>
                  {s.manual_score_override !== null ? `${s.manual_score_override} (ручная)` : s.score ?? '—'}
                  {s.manual_comment && (
                    <Typography variant="caption" color="text.secondary" display="block">{s.manual_comment}</Typography>
                  )}
                </TableCell>
                <TableCell>
                  <Button size="small" onClick={() => { setGrading(s); setGradeScore(String(s.score ?? '')); setGradeComment(''); }}>
                    Оценить
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {submissions.length === 0 && (
              <TableRow><TableCell colSpan={canRerun ? 6 : 5}><Typography variant="caption" color="text.secondary">Посылок пока нет</Typography></TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      ))}

      <Dialog open={!!grading} onClose={() => setGrading(null)} fullWidth maxWidth="sm">
        <DialogTitle>Ручная оценка — {grading?.student_full_name}</DialogTitle>
        <DialogContent>
          <Paper variant="outlined" sx={{ p: 1.5, mb: 2, maxHeight: 200, overflow: 'auto' }}>
            <Typography component="pre" variant="body2" sx={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace' }}>
              {grading?.code}
            </Typography>
          </Paper>
          <TextField
            fullWidth type="number" label="Балл" value={gradeScore} onChange={(e) => setGradeScore(e.target.value)} sx={{ mb: 2 }}
          />
          <TextField
            fullWidth multiline rows={3} label="Комментарий (обязателен)" value={gradeComment}
            onChange={(e) => setGradeComment(e.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setGrading(null)}>Отмена</Button>
          <Button variant="contained" disabled={!gradeComment.trim() || gradeScore === ''} onClick={submitGrade}>Сохранить</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

// ─────────────────────────── Аналитика (ANA-001/002/005) ───────────────────────

function AnalyticsTab({ onToast }: { onToast: (t: Toast) => void }) {
  const navigate = useNavigate();
  const [courses, setCourses] = useState<CodelabCourse[]>([]);
  const [courseId, setCourseId] = useState<number | ''>('');
  const [data, setData] = useState<CodelabCourseAnalytics | null>(null);
  const [loading, setLoading] = useState(false);
  const [remindingStudentId, setRemindingStudentId] = useState<number | null>(null);
  const [riskFilter, setRiskFilter] = useState<'all' | 'checklist' | 'failed' | 'overdue'>('all');
  const [riskSort, setRiskSort] = useState<'urgent' | 'activity'>('urgent');
  const [reminderSentAt, setReminderSentAt] = useState<Record<number, string>>({});

  useEffect(() => {
    api.listCourses()
      .then((cs) => setCourses(cs.filter((c) => c.status === 'published')))
      .catch((e) => onToast({ msg: errMsg(e), err: true }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const load = async (id: number) => {
    setCourseId(id);
    setLoading(true);
    try {
      const [analytics, reminders] = await Promise.all([
        api.getAnalytics(id),
        api.listCourseStudentReminders(id).catch(() => []),
      ]);
      setData(analytics);
      setReminderSentAt(Object.fromEntries(reminders.map((reminder) => [reminder.student_id, reminder.sent_at])));
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setLoading(false);
    }
  };

  const remindStudent = async (studentId: number, reason: string) => {
    if (courseId === '') return;
    const previousSentAt = reminderSentAt[studentId];
    if (previousSentAt && !window.confirm('Напоминание уже отправлялось. Отправить его повторно?')) return;
    setRemindingStudentId(studentId);
    try {
      await api.remindCourseStudent(courseId, studentId, reason);
      setReminderSentAt((current) => ({ ...current, [studentId]: new Date().toISOString() }));
      onToast({ msg: 'Напоминание отправлено' });
    } catch (e: any) {
      onToast({ msg: errMsg(e), err: true });
    } finally {
      setRemindingStudentId(null);
    }
  };

  const openStudentCard = (externalRef: string) => {
    const match = externalRef.match(/^lp-student-(\d+)$/);
    if (match) navigate(`/students?detail=${match[1]}`);
    else onToast({ msg: 'Не удалось определить карточку ученика', err: true });
  };

  const riskStudents = data?.stuck_students
    .filter((student) => riskFilter === 'all'
      || (riskFilter === 'checklist' && student.checklist_steps_done < student.checklist_steps_total)
      || (riskFilter === 'failed' && student.failed_attempts >= 2)
      || (riskFilter === 'overdue' && student.overdue))
    .sort((a, b) => riskSort === 'urgent'
      ? Number(b.overdue) - Number(a.overdue) || b.failed_attempts - a.failed_attempts || a.student_full_name.localeCompare(b.student_full_name)
      : (b.last_activity_at || '').localeCompare(a.last_activity_at || '')) ?? [];

  const exportRiskCsv = () => {
    if (!riskStudents.length) return;
    const escape = (value: string | number | boolean | null) => `"${String(value ?? '').replace(/"/g, '""')}"`;
    const lines = [
      ['Ученик', 'Сигнал', 'Чек-листы', 'Неудачные попытки', 'Просрочено', 'Последняя активность'],
      ...riskStudents.map((student) => [
        student.student_full_name,
        student.reason,
        `${student.checklist_steps_done}/${student.checklist_steps_total}`,
        student.failed_attempts,
        student.overdue ? 'да' : 'нет',
        student.last_activity_at ? new Date(student.last_activity_at).toLocaleString('ru-RU') : 'нет данных',
      ]),
    ].map((row) => row.map(escape).join(';'));
    const blob = new Blob([`\uFEFF${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'codelab-risk-students.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Box>
      <Select
        size="small"
        displayEmpty
        value={courseId}
        onChange={(e) => load(e.target.value as number)}
        sx={{ minWidth: 260, mb: 2 }}
      >
        <MenuItem value="" disabled>Выберите опубликованный курс</MenuItem>
        {courses.map((c) => <MenuItem key={c.id} value={c.id}>{c.title}</MenuItem>)}
      </Select>

      {loading && <CircularProgress size={24} />}

      {data && !loading && (
        <>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 2 }}>
            Данные на {new Date(data.generated_at).toLocaleString('ru-RU')}
          </Typography>

          <Stack direction="row" spacing={2} flexWrap="wrap" sx={{ mb: 3 }}>
            {[
              ['Зачислено', data.overview.enrolled_count],
              ['Завершили', `${data.overview.completed_count} (${data.overview.completion_percent}%)`],
              ['Средний балл', data.overview.avg_score],
              ['Медианный балл', data.overview.median_score],
              ['Всего попыток', data.overview.total_attempts],
              ['Просрочено', data.overview.overdue_count],
            ].map(([label, value]) => (
              <Paper key={label as string} variant="outlined" sx={{ p: 1.5, minWidth: 140 }}>
                <Typography variant="caption" color="text.secondary">{label}</Typography>
                <Typography variant="h6">{value}</Typography>
              </Paper>
            ))}
          </Stack>

          <Typography variant="subtitle2" sx={{ mb: 1 }}>Рейтинг задач по сложности</Typography>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Задача</TableCell>
                <TableCell>Пытались</TableCell>
                <TableCell>Решили</TableCell>
                <TableCell>Отказались</TableCell>
                <TableCell>Доля ошибок</TableCell>
                <TableCell>Ср. попыток до решения</TableCell>
                <TableCell>Частая ошибка</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.tasks.map((t) => (
                <TableRow key={t.item_id}>
                  <TableCell>{t.title}</TableCell>
                  <TableCell>{t.students_attempted}</TableCell>
                  <TableCell>{t.students_solved}</TableCell>
                  <TableCell>{t.students_not_attempted}</TableCell>
                  <TableCell>{t.failure_rate_percent}%</TableCell>
                  <TableCell>{t.avg_attempts_to_solve ?? '—'}</TableCell>
                  <TableCell>{t.most_common_failure_verdict ?? '—'}</TableCell>
                </TableRow>
              ))}
              {data.tasks.length === 0 && (
                <TableRow><TableCell colSpan={7}><Typography variant="caption" color="text.secondary">Нет задач или посылок</Typography></TableCell></TableRow>
              )}
            </TableBody>
          </Table>

          <Typography variant="subtitle2" sx={{ mt: 3, mb: 1 }}>Задания ЕГЭ: {data.ege_overview?.total_tasks ?? 0}; попыток: {data.ege_overview?.total_attempts ?? 0}; средняя доля верных ответов: {data.ege_overview?.avg_correct_rate_percent ?? 0}%</Typography>
          <Table size="small">
            <TableHead><TableRow><TableCell>Задание</TableCell><TableCell>Пытались</TableCell><TableCell>Верно</TableCell><TableCell>Неверно</TableCell><TableCell>Доля верных ответов</TableCell><TableCell>Ср. попыток</TableCell></TableRow></TableHead>
            <TableBody>
              {(data.ege_tasks || []).map((task) => <TableRow key={task.item_id}><TableCell>{task.title}</TableCell><TableCell>{task.students_attempted}</TableCell><TableCell>{task.correct_count}</TableCell><TableCell>{task.incorrect_count}</TableCell><TableCell>{task.correct_rate_percent}%</TableCell><TableCell>{task.avg_attempts ?? '—'}</TableCell></TableRow>)}
              {!data.ege_tasks?.length && <TableRow><TableCell colSpan={6}><Typography variant="caption" color="text.secondary">Пока нет заданий ЕГЭ или попыток</Typography></TableCell></TableRow>}
            </TableBody>
          </Table>

          <Typography variant="subtitle2" sx={{ mt: 3, mb: 1 }}>Ученики, которым нужна помощь</Typography>
          <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mb: 1 }}>
            <Select size="small" value={riskFilter} onChange={(e) => setRiskFilter(e.target.value as typeof riskFilter)}>
              <MenuItem value="all">Все сигналы</MenuItem>
              <MenuItem value="checklist">Незавершённые чек-листы</MenuItem>
              <MenuItem value="failed">Повторные ошибки</MenuItem>
              <MenuItem value="overdue">Просрочено</MenuItem>
            </Select>
            <Select size="small" value={riskSort} onChange={(e) => setRiskSort(e.target.value as typeof riskSort)}>
              <MenuItem value="urgent">Сначала срочные</MenuItem>
              <MenuItem value="activity">По последней активности</MenuItem>
            </Select>
            <Button size="small" variant="outlined" onClick={exportRiskCsv} disabled={!riskStudents.length}>Выгрузить CSV</Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Ученик</TableCell>
                <TableCell>Сигнал</TableCell>
                <TableCell>Последняя активность</TableCell>
                <TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {riskStudents.map((student) => (
                <TableRow key={student.user_id}>
                  <TableCell>
                    <Button size="small" onClick={() => openStudentCard(student.student_external_ref)}>
                      {student.student_full_name}
                    </Button>
                  </TableCell>
                  <TableCell>{student.reason}</TableCell>
                  <TableCell>{student.last_activity_at ? new Date(student.last_activity_at).toLocaleString('ru-RU') : 'нет данных'}</TableCell>
                  <TableCell align="right">
                    <Button size="small" onClick={() => remindStudent(student.user_id, student.reason)} disabled={remindingStudentId === student.user_id}>
                      {remindingStudentId === student.user_id ? 'Отправляем…' : reminderSentAt[student.user_id] ? `Повторить (${new Date(reminderSentAt[student.user_id]).toLocaleDateString('ru-RU')})` : 'Напомнить'}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {riskStudents.length === 0 && (
                <TableRow><TableCell colSpan={4}><Typography variant="caption" color="text.secondary">Явных сигналов риска нет</Typography></TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </>
      )}
    </Box>
  );
}

// ─────────────────────────── Статус (ADM-004, admin/owner) ─────────────────────

function formatBytes(bytes: number): string {
  const gb = bytes / (1024 ** 3);
  if (gb >= 1) return `${gb.toFixed(1)} ГБ`;
  return `${(bytes / (1024 ** 2)).toFixed(1)} МБ`;
}

function StatusTab({ onToast }: { onToast: (t: Toast) => void }) {
  const [status, setStatus] = useState<CodelabSystemStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api.getSystemStatus()
      .then(setStatus)
      .catch((e) => onToast({ msg: errMsg(e), err: true }))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading) return <CircularProgress size={24} />;
  if (!status) return null;

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="caption" color="text.secondary">
          Данные на {new Date(status.generated_at).toLocaleString('ru-RU')}
        </Typography>
        <Button size="small" onClick={load}>Обновить</Button>
      </Stack>

      {status.queue.worker_likely_stalled && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Самая старая посылка в очереди ждёт больше 5 минут — похоже, воркер (`python -m app.worker`) не запущен или завис.
        </Alert>
      )}
      {status.errors.system_errors_last_24h > 0 && (
        <Alert severity="error" sx={{ mb: 2 }}>
          Системных ошибок проверки за 24 часа: {status.errors.system_errors_last_24h}.
        </Alert>
      )}

      <Stack direction="row" spacing={2} flexWrap="wrap">
        {[
          ['В очереди', status.queue.queued_count],
          ['Выполняется', status.queue.running_count],
          ['Ожидание самой старой (сек)', status.queue.oldest_queued_age_seconds ?? '—'],
          ['Ошибок за 24ч', status.errors.system_errors_last_24h],
          ['Загрузки на диске', formatBytes(status.storage.uploads_size_bytes)],
          ['Свободно места', formatBytes(status.storage.disk_free_bytes)],
        ].map(([label, value]) => (
          <Paper key={label as string} variant="outlined" sx={{ p: 1.5, minWidth: 160 }}>
            <Typography variant="caption" color="text.secondary">{label}</Typography>
            <Typography variant="h6">{value}</Typography>
          </Paper>
        ))}
      </Stack>

      <Divider sx={{ my: 3 }} />
      <UsersPanel onToast={onToast} />
    </Box>
  );
}

// ─────────────────────────── Пользователи Codelab (IAM-004, admin/owner) ────

function UsersPanel({ onToast }: { onToast: (t: Toast) => void }) {
  const [q, setQ] = useState('');
  const [users, setUsers] = useState<CodelabUser[]>([]);
  const [loading, setLoading] = useState(false);
  const [historyFor, setHistoryFor] = useState<CodelabUser | null>(null);
  const [history, setHistory] = useState<CodelabLoginEvent[]>([]);

  const search = () => {
    setLoading(true);
    api.listUsers(q || undefined)
      .then(setUsers)
      .catch((e) => onToast({ msg: errMsg(e), err: true }))
      .finally(() => setLoading(false));
  };

  useEffect(() => { search(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleBlocked = (u: CodelabUser) => {
    api.setUserBlocked(u.id, !u.is_blocked)
      .then((updated) => {
        setUsers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
        onToast({ msg: updated.is_blocked ? 'Аккаунт заблокирован' : 'Аккаунт разблокирован' });
      })
      .catch((e) => onToast({ msg: errMsg(e), err: true }));
  };

  const terminateSessions = (u: CodelabUser) => {
    api.terminateUserSessions(u.id)
      .then(() => onToast({ msg: 'Активные сессии завершены' }))
      .catch((e) => onToast({ msg: errMsg(e), err: true }));
  };

  const openHistory = (u: CodelabUser) => {
    setHistoryFor(u);
    api.getUserLoginHistory(u.id)
      .then(setHistory)
      .catch((e) => onToast({ msg: errMsg(e), err: true }));
  };

  return (
    <Box>
      <Typography variant="subtitle1" sx={{ mb: 1 }}>Пользователи Codelab</Typography>
      <Stack direction="row" spacing={1} sx={{ mb: 2 }}>
        <TextField
          size="small" placeholder="Поиск по имени или external_ref" value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && search()}
        />
        <Button size="small" onClick={search}>Найти</Button>
      </Stack>
      {loading ? <CircularProgress size={24} /> : (
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Имя</TableCell>
              <TableCell>Роль</TableCell>
              <TableCell>Последний вход</TableCell>
              <TableCell>Статус</TableCell>
              <TableCell align="right">Действия</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {users.map((u) => (
              <TableRow key={u.id}>
                <TableCell>{u.full_name}</TableCell>
                <TableCell>{u.role}</TableCell>
                <TableCell>{u.last_login_at ? new Date(u.last_login_at).toLocaleString('ru-RU') : '—'}</TableCell>
                <TableCell>{u.is_blocked ? <Chip size="small" color="error" label="Заблокирован" /> : <Chip size="small" label="Активен" />}</TableCell>
                <TableCell align="right">
                  <Button size="small" onClick={() => openHistory(u)}>История входов</Button>
                  <Button size="small" onClick={() => terminateSessions(u)}>Завершить сессии</Button>
                  <Button size="small" color={u.is_blocked ? 'success' : 'error'} onClick={() => toggleBlocked(u)}>
                    {u.is_blocked ? 'Разблокировать' : 'Заблокировать'}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <Dialog open={!!historyFor} onClose={() => setHistoryFor(null)} maxWidth="xs" fullWidth>
        <DialogTitle>История входов — {historyFor?.full_name}</DialogTitle>
        <DialogContent>
          {history.length === 0 ? (
            <Typography color="text.secondary">Входов не зафиксировано.</Typography>
          ) : (
            <List dense>
              {history.map((h, i) => (
                <ListItemText key={i} primary={new Date(h.created_at).toLocaleString('ru-RU')} />
              ))}
            </List>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setHistoryFor(null)}>Закрыть</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
