import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Alert, AppBar, Box, Button, Chip, CircularProgress, Container, Dialog, DialogActions,
  DialogContent, DialogTitle, FormControl, IconButton, InputLabel, MenuItem, Paper,
  Select, Stack, Tab, Tabs, TextField, Toolbar, Typography,
} from '@mui/material';
import { ArrowBack, Assignment, FolderOpen, Refresh } from '@mui/icons-material';
import { ownerWorkspaceApi } from '../services/api';
import type { OwnerWorkspaceProject, OwnerWorkspaceTask } from '../types';

const TASK_PAGE_SIZE = 50;
const ACTIVE_TASK_FILTER = '__active__';
const priorityColor = (p: string): 'default' | 'warning' | 'error' | 'info' => p === 'critical' ? 'error' : p === 'high' ? 'warning' : p === 'medium' ? 'info' : 'default';
const priorityLabel: Record<string, string> = { low: 'Низкий', medium: 'Средний', high: 'Высокий', critical: 'Критический' };
const taskStatusLabel: Record<string, string> = { new: 'Новая', in_progress: 'В работе', waiting: 'Ожидание', on_review: 'На проверке', completed: 'Завершена', cancelled: 'Отменена' };
const PROJECT_STATUS_TABS = [{ value: '', label: 'Все' }, { value: 'active', label: 'Активные' }, { value: 'completed', label: 'Завершённые' }, { value: 'archived', label: 'Архив' }];
const TASK_STATUS_TABS = [
  { value: '', label: 'Все' }, { value: ACTIVE_TASK_FILTER, label: 'Активные' }, { value: 'new', label: 'Новые' },
  { value: 'in_progress', label: 'В работе' }, { value: 'waiting', label: 'Ожидание' }, { value: 'on_review', label: 'На проверке' }, { value: 'completed', label: 'Завершённые' },
];
type TaskForm = { title: string; description: string; status: 'new' | 'in_progress' | 'waiting' | 'on_review' | 'completed' | 'cancelled'; priority: 'low' | 'medium' | 'high' | 'critical'; deadline_at: string };
const emptyTaskForm: TaskForm = { title: '', description: '', status: 'new', priority: 'medium', deadline_at: '' };
const toDateInput = (value?: string | null) => value ? value.slice(0, 10) : '';
const toDeadlinePayload = (value: string) => value ? `${value}T23:59:59` : null;

const MobileOwnerWorkspacePage: React.FC = () => {
  const navigate = useNavigate();
  const [mainTab, setMainTab] = useState(0);
  const [projectStatus, setProjectStatus] = useState('');
  // Completed tasks remain available through the explicit "Завершённые" tab,
  // but the PWA opens on the actionable list to keep the mobile workspace focused.
  const [taskStatus, setTaskStatus] = useState(ACTIVE_TASK_FILTER);
  const [taskProjectId, setTaskProjectId] = useState<number>();
  const [taskOffset, setTaskOffset] = useState(0);
  const [allTasks, setAllTasks] = useState<OwnerWorkspaceTask[]>([]);
  const [taskTotal, setTaskTotal] = useState(0);
  const [hasMoreTasks, setHasMoreTasks] = useState(false);
  const [selectedTask, setSelectedTask] = useState<OwnerWorkspaceTask | null>(null);
  const [taskForm, setTaskForm] = useState<TaskForm>(emptyTaskForm);
  const [taskDialogLoading, setTaskDialogLoading] = useState(false);
  const [taskSaving, setTaskSaving] = useState(false);
  const [taskError, setTaskError] = useState<string | null>(null);

  const projectsQuery = useQuery({ queryKey: ['mobile-ow-projects', projectStatus], queryFn: () => ownerWorkspaceApi.listProjects(projectStatus ? { status_filter: projectStatus } : {}) });
  const tasksQuery = useQuery({
    queryKey: ['mobile-ow-tasks', taskStatus, taskProjectId, taskOffset],
    queryFn: async () => {
      const baseParams = { project_id: taskProjectId, sort_by: 'deadline_at' as const, sort_dir: 'asc' as const };
      if (!taskStatus) {
        return ownerWorkspaceApi.listTasks({ ...baseParams, limit: TASK_PAGE_SIZE, offset: taskOffset });
      }

      // Some production deployments returned an empty response for status_filter
      // even though the same tasks were present in the unfiltered response.
      // The mobile view therefore filters the bounded full list locally for
      // status tabs; this keeps the PWA usable while preserving API filtering
      // for the unfiltered/paginated view.
      const fullPage = await ownerWorkspaceApi.listTasks({ ...baseParams, limit: 500, offset: 0 });
      const matches = fullPage.items.filter((task) => taskStatus === ACTIVE_TASK_FILTER
        ? ['new', 'in_progress', 'waiting', 'on_review'].includes(task.status)
        : task.status === taskStatus);
      return {
        items: matches.slice(taskOffset, taskOffset + TASK_PAGE_SIZE),
        total: matches.length,
        limit: TASK_PAGE_SIZE,
        offset: taskOffset,
      };
    },
  });
  useEffect(() => {
    const page = tasksQuery.data;
    if (!page) return;
    setAllTasks((previous) => {
      if (taskOffset === 0) return page.items;
      const knownIds = new Set(previous.map((task) => task.id));
      return [...previous, ...page.items.filter((task) => !knownIds.has(task.id))];
    });
    setTaskTotal((previous) => taskOffset === 0 ? page.total : Math.max(previous, page.total));
    setHasMoreTasks(page.items.length > 0 && (taskOffset === 0 ? page.items.length < page.total : page.items.length === TASK_PAGE_SIZE));
  }, [tasksQuery.data, taskOffset]);

  const projects = (projectsQuery.data ?? []) as OwnerWorkspaceProject[];
  const selectedProject = useMemo(() => projects.find((project) => project.id === taskProjectId), [projects, taskProjectId]);
  const resetTaskList = () => { setTaskOffset(0); setAllTasks([]); setTaskTotal(0); setHasMoreTasks(false); };
  const handleTaskStatusChange = (_: React.SyntheticEvent, value: string) => { setTaskStatus(value); resetTaskList(); };
  const handleProjectClick = (project: OwnerWorkspaceProject) => { setTaskProjectId(project.id); setMainTab(1); resetTaskList(); };
  const clearProjectFilter = () => { setTaskProjectId(undefined); resetTaskList(); };
  const loadMoreTasks = () => { if (!tasksQuery.isFetching && hasMoreTasks) setTaskOffset((previous) => previous + TASK_PAGE_SIZE); };

  const openTask = async (task: OwnerWorkspaceTask) => {
    setSelectedTask(task);
    setTaskForm({ title: task.title, description: task.description ?? '', status: (task.status as TaskForm['status']) || 'new', priority: (task.priority as TaskForm['priority']) || 'medium', deadline_at: toDateInput(task.deadline_at) });
    setTaskError(null); setTaskDialogLoading(true);
    try {
      const fullTask = await ownerWorkspaceApi.getTask(task.id);
      setSelectedTask(fullTask);
      setTaskForm({ title: fullTask.title, description: fullTask.description ?? '', status: (fullTask.status as TaskForm['status']) || 'new', priority: (fullTask.priority as TaskForm['priority']) || 'medium', deadline_at: toDateInput(fullTask.deadline_at) });
    } catch { setTaskError('Не удалось загрузить актуальные данные. Можно сохранить данные из списка.'); }
    finally { setTaskDialogLoading(false); }
  };
  const closeTask = () => { if (!taskSaving) { setSelectedTask(null); setTaskError(null); } };
  const replaceTaskInList = (updatedTask: OwnerWorkspaceTask) => setAllTasks((previous) => previous.map((task) => task.id === updatedTask.id ? updatedTask : task));
  const saveTask = async () => {
    if (!selectedTask || !taskForm.title.trim()) return;
    setTaskSaving(true); setTaskError(null);
    try {
      const updatedTask = await ownerWorkspaceApi.updateTask(selectedTask.id, { title: taskForm.title.trim(), description: taskForm.description.trim() || null, status: taskForm.status, priority: taskForm.priority, deadline_at: toDeadlinePayload(taskForm.deadline_at) });
      replaceTaskInList(updatedTask); closeTask(); void tasksQuery.refetch();
    } catch { setTaskError('Не удалось сохранить задачу. Попробуйте ещё раз.'); }
    finally { setTaskSaving(false); }
  };
  const completeSelectedTask = async () => {
    if (!selectedTask) return;
    setTaskSaving(true); setTaskError(null);
    try {
      const result = await ownerWorkspaceApi.completeTask(selectedTask.id);
      replaceTaskInList(result.completed_task); setSelectedTask(result.completed_task); setTaskForm((previous) => ({ ...previous, status: 'completed' })); void tasksQuery.refetch();
    } catch { setTaskError('Не удалось завершить задачу. Попробуйте ещё раз.'); }
    finally { setTaskSaving(false); }
  };
  const refetchAll = () => { resetTaskList(); void projectsQuery.refetch(); void tasksQuery.refetch(); };

  return <Box sx={{ minHeight: '100vh', bgcolor: '#f6f8fb', pb: 'calc(24px + env(safe-area-inset-bottom))' }}>
    <AppBar position="sticky" color="inherit" elevation={0} sx={{ borderBottom: '1px solid rgba(15,23,42,0.08)' }}><Toolbar><IconButton edge="start" onClick={() => navigate('/mobile')} aria-label="Назад"><ArrowBack /></IconButton><Box sx={{ flex: 1, minWidth: 0, ml: 1 }}><Typography variant="subtitle1" fontWeight={900} noWrap>Таск трекер</Typography></Box><IconButton onClick={refetchAll} aria-label="Обновить"><Refresh /></IconButton></Toolbar><Tabs value={mainTab} onChange={(_, value) => setMainTab(value)} variant="fullWidth" sx={{ borderTop: '1px solid rgba(15,23,42,0.06)', minHeight: 40 }}><Tab label={`Проекты${projects.length ? ` (${projects.length})` : ''}`} sx={{ minHeight: 40, fontSize: '0.8rem' }} /><Tab label={`Задачи${taskTotal ? ` (${taskTotal})` : ''}`} sx={{ minHeight: 40, fontSize: '0.8rem' }} /></Tabs></AppBar>
    <Container maxWidth="sm" sx={{ pt: 1.5, px: { xs: 1.5, sm: 3 } }}>
      {mainTab === 0 ? <><Tabs value={projectStatus} onChange={(_, value) => setProjectStatus(value)} variant="scrollable" scrollButtons={false} sx={{ mb: 1.5, minHeight: 36, '& .MuiTab-root': { minHeight: 36, fontSize: '0.75rem', minWidth: 64 } }}>{PROJECT_STATUS_TABS.map((tab) => <Tab key={tab.value} label={tab.label} value={tab.value} />)}</Tabs>{projectsQuery.isLoading ? <Box sx={{ py: 6, display: 'flex', justifyContent: 'center' }}><CircularProgress /></Box> : projectsQuery.isError ? <Alert severity="error">Не удалось загрузить проекты</Alert> : projects.length === 0 ? <Alert severity="info">Нет проектов</Alert> : <Stack spacing={1}>{projects.map((project) => <Paper key={project.id} variant="outlined" component="button" type="button" onClick={() => handleProjectClick(project)} aria-label={`Открыть задачи проекта ${project.name}`} sx={{ p: 1.5, borderRadius: 2, width: '100%', textAlign: 'left', bgcolor: 'background.paper', cursor: 'pointer', '&:hover': { borderColor: 'primary.main' } }}><Stack direction="row" spacing={1.5} alignItems="flex-start"><Box sx={{ width: 38, height: 38, borderRadius: 1.5, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', bgcolor: 'primary.50', color: 'primary.main' }}><FolderOpen fontSize="small" /></Box><Box sx={{ flex: 1, minWidth: 0 }}><Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1}><Typography variant="body2" fontWeight={700} sx={{ flex: 1 }} noWrap>{project.name}</Typography><Chip size="small" label={project.status} variant="outlined" sx={{ flexShrink: 0, fontSize: '0.68rem' }} /></Stack><Stack direction="row" spacing={1} sx={{ mt: 0.5 }} useFlexGap flexWrap="wrap"><Typography variant="caption" color="text.secondary">Активных задач: {project.active_tasks_count}</Typography>{(project.overdue_tasks_count ?? 0) > 0 && <Typography variant="caption" color="error.main">Просрочено: {project.overdue_tasks_count}</Typography>}{project.owner_name && <Typography variant="caption" color="text.secondary" noWrap>{project.owner_name}</Typography>}</Stack>{project.deadline_at && <Typography variant="caption" color="text.secondary">Дедлайн: {new Date(project.deadline_at).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' })}</Typography>}</Box></Stack></Paper>)}</Stack>}</>
        : <><Tabs value={taskStatus} onChange={handleTaskStatusChange} variant="scrollable" scrollButtons={false} sx={{ mb: 1, minHeight: 36, '& .MuiTab-root': { minHeight: 36, fontSize: '0.75rem', minWidth: 64 } }}>{TASK_STATUS_TABS.map((tab) => <Tab key={tab.value} label={tab.label} value={tab.value} />)}</Tabs>{selectedProject && <Stack direction="row" spacing={0.75} alignItems="center" sx={{ mb: 1 }}><Chip size="small" label={`Проект: ${selectedProject.name}`} onDelete={clearProjectFilter} /><Typography variant="caption" color="text.secondary">Нажмите на задачу для открытия</Typography></Stack>}{!selectedProject && <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1 }}>Нажмите на карточку задачи для открытия и редактирования</Typography>}{tasksQuery.isLoading && taskOffset === 0 ? <Box sx={{ py: 6, display: 'flex', justifyContent: 'center' }}><CircularProgress /></Box> : tasksQuery.isError && allTasks.length === 0 ? <Alert severity="error">Не удалось загрузить задачи</Alert> : allTasks.length === 0 ? <Alert severity="info">Нет задач по выбранному фильтру</Alert> : <Stack spacing={1}>{allTasks.map((task) => { const isOverdue = Boolean(task.deadline_at && new Date(task.deadline_at) < new Date() && task.status !== 'completed' && task.status !== 'cancelled'); return <Paper key={task.id} variant="outlined" component="button" type="button" onClick={() => void openTask(task)} aria-label={`Открыть задачу ${task.title}`} sx={{ p: 1.5, borderRadius: 2, width: '100%', textAlign: 'left', bgcolor: 'background.paper', cursor: 'pointer', '&:hover': { borderColor: 'primary.main' } }}><Stack direction="row" spacing={1.5} alignItems="flex-start"><Box sx={{ width: 38, height: 38, borderRadius: 1.5, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', bgcolor: isOverdue ? 'error.50' : 'grey.100', color: isOverdue ? 'error.main' : 'text.secondary' }}><Assignment fontSize="small" /></Box><Box sx={{ flex: 1, minWidth: 0 }}><Typography variant="body2" fontWeight={700} noWrap>{task.title}</Typography><Stack direction="row" spacing={0.75} sx={{ mt: 0.5 }} useFlexGap flexWrap="wrap"><Chip size="small" label={taskStatusLabel[task.status] ?? task.status} variant="outlined" sx={{ height: 20, fontSize: '0.68rem' }} /><Chip size="small" label={priorityLabel[task.priority] ?? task.priority} color={priorityColor(task.priority)} variant="outlined" sx={{ height: 20, fontSize: '0.68rem' }} /></Stack>{task.deadline_at && <Typography variant="caption" color={isOverdue ? 'error.main' : 'text.secondary'} sx={{ display: 'block', mt: 0.25 }}>{isOverdue ? 'Просрочено: ' : 'Дедлайн: '}{new Date(task.deadline_at).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' })}</Typography>}</Box></Stack></Paper>; })}{hasMoreTasks && <Button variant="outlined" fullWidth onClick={loadMoreTasks} disabled={tasksQuery.isFetching} sx={{ mt: 0.5 }}>{tasksQuery.isFetching ? <CircularProgress size={20} /> : `Загрузить ещё (${Math.max(taskTotal - allTasks.length, 0)})`}</Button>}<Typography variant="caption" color="text.secondary" textAlign="center">Показано {allTasks.length} из {taskTotal}</Typography></Stack>}</>}
    </Container>
    <Dialog open={Boolean(selectedTask)} onClose={closeTask} fullWidth maxWidth="sm"><DialogTitle>Карточка задачи</DialogTitle><DialogContent dividers>{taskDialogLoading && <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}><CircularProgress size={18} /><Typography variant="caption">Загрузка актуальных данных…</Typography></Stack>}{taskError && <Alert severity="error" sx={{ mb: 1.5 }}>{taskError}</Alert>}<Stack spacing={1.5} sx={{ pt: 0.5 }}><TextField label="Название" value={taskForm.title} onChange={(event) => setTaskForm((previous) => ({ ...previous, title: event.target.value }))} required fullWidth /><TextField label="Описание" value={taskForm.description} onChange={(event) => setTaskForm((previous) => ({ ...previous, description: event.target.value }))} multiline minRows={3} fullWidth /><Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}><FormControl fullWidth><InputLabel>Статус</InputLabel><Select label="Статус" value={taskForm.status} onChange={(event) => setTaskForm((previous) => ({ ...previous, status: event.target.value as TaskForm['status'] }))}><MenuItem value="new">Новая</MenuItem><MenuItem value="in_progress">В работе</MenuItem><MenuItem value="waiting">Ожидание</MenuItem><MenuItem value="on_review">На проверке</MenuItem><MenuItem value="completed">Завершена</MenuItem><MenuItem value="cancelled">Отменена</MenuItem></Select></FormControl><FormControl fullWidth><InputLabel>Приоритет</InputLabel><Select label="Приоритет" value={taskForm.priority} onChange={(event) => setTaskForm((previous) => ({ ...previous, priority: event.target.value as TaskForm['priority'] }))}><MenuItem value="low">Низкий</MenuItem><MenuItem value="medium">Средний</MenuItem><MenuItem value="high">Высокий</MenuItem><MenuItem value="critical">Критический</MenuItem></Select></FormControl></Stack><TextField label="Дедлайн" type="date" value={taskForm.deadline_at} onChange={(event) => setTaskForm((previous) => ({ ...previous, deadline_at: event.target.value }))} InputLabelProps={{ shrink: true }} fullWidth /></Stack></DialogContent><DialogActions sx={{ flexWrap: 'wrap', gap: 1, px: 2, py: 1.5 }}>{selectedTask && selectedTask.status !== 'completed' && selectedTask.status !== 'cancelled' && <Button onClick={() => void completeSelectedTask()} disabled={taskSaving || taskDialogLoading} color="success">Завершить</Button>}<Box sx={{ flex: 1 }} /><Button onClick={closeTask} disabled={taskSaving}>Отмена</Button><Button onClick={() => void saveTask()} disabled={taskSaving || taskDialogLoading || !taskForm.title.trim()} variant="contained">{taskSaving ? <CircularProgress size={20} /> : 'Сохранить'}</Button></DialogActions></Dialog>
  </Box>;
};

export default MobileOwnerWorkspacePage;
